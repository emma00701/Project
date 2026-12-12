"""Closet service: photo uploads, tiles and item changes (EPIC-1; BR-PU, BR-T, BR-I).

Order for files: write the file before its record, and drop the record's reference before
deleting the file. A crash can leave an extra file, but never a record without its photo.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from closetcast.db.closet import ClosetPage, ClosetRepository
from closetcast.db.jobs import JobRepository
from closetcast.db.photos import PhotoFiles, PhotoRepository
from closetcast.domain.closet import tags_of
from closetcast.domain.errors import (
    BatchTooLargeError,
    FieldProblem,
    ItemNotFoundError,
    PhotoNotFoundError,
    UploadRejectedError,
    ValidationFailedError,
)
from closetcast.domain.models import (
    BatchStatus,
    BatchUploadResult,
    ClosetFilters,
    ClosetItem,
    ItemTags,
    JobStatus,
    JobType,
    PhotoStatus,
    PhotoTile,
    PhotoUpload,
    RejectedFile,
)
from closetcast.jobs.runner import JobRunner
from closetcast.security.uploads import MAX_IMAGE_BYTES, validate_and_store_image
from closetcast.services.ai_status import AIStatusService
from closetcast.services.plan_sources import PlanSources
from closetcast.services.privacy import PrivacyService

logger = logging.getLogger(__name__)

MAX_BATCH_FILES = 20
MAX_SHOWN_NAME = 100
_CODE_RE = re.compile(r"[0-9a-f]{32}")


class IncomingFile(Protocol):
    """The part of Starlette's ``UploadFile`` that is used."""

    @property
    def filename(self) -> str | None: ...

    async def read(self, size: int = -1) -> bytes: ...


class ClosetService:
    def __init__(
        self,
        closet: ClosetRepository,
        photos: PhotoRepository,
        files: PhotoFiles,
        jobs: JobRepository,
        runner: JobRunner,
        privacy: PrivacyService,
        ai_status: AIStatusService,
        plans: PlanSources,
    ) -> None:
        self._closet = closet
        self._photos = photos
        self._files = files
        self._jobs = jobs
        self._runner = runner
        self._privacy = privacy
        self._ai_status = ai_status
        self._plans = plans

    # ------------------------------------------------------------------ upload

    def require_ai_allowed(self) -> None:
        """BR-PU1. Routes also call this before they read the uploaded files."""
        self._privacy.require_acknowledged()
        self._ai_status.require_configured()

    async def upload_batch(self, batch_id: str, files: Sequence[IncomingFile]) -> BatchUploadResult:
        self.require_ai_allowed()
        if len(files) > MAX_BATCH_FILES:
            raise BatchTooLargeError()
        if not files:
            raise ValidationFailedError(
                fields=[FieldProblem(field="photos", problem="Choose at least one photo.")]
            )
        if not _CODE_RE.fullmatch(batch_id):
            raise ValidationFailedError(
                fields=[FieldProblem(field="upload_code", problem="Reload the page and try again.")]
            )
        if not self._photos.claim_batch(batch_id):  # BR-PU7: sent twice, processed once
            return self._first_result(batch_id)

        started = time.monotonic()
        accepted: list[int] = []
        rejected: list[RejectedFile] = []
        try:
            for position, file in enumerate(files, start=1):
                try:
                    accepted.append(await self._accept(batch_id, position, file))
                except UploadRejectedError as exc:
                    name = (file.filename or "")[:MAX_SHOWN_NAME] or None
                    rejected.append(RejectedFile(position=position, file_name=name, code=exc.code))
        finally:
            self._photos.finish_batch(batch_id, rejected)
            logger.info(
                "photo upload",
                extra={
                    "batch_id": batch_id,
                    "accepted": len(accepted),
                    "rejected": dict(Counter(r.code for r in rejected)),
                    "latency_ms": round((time.monotonic() - started) * 1000),
                },
            )
        return BatchUploadResult(
            batch_id=batch_id, accepted=tuple(accepted), rejected=tuple(rejected)
        )

    def _first_result(self, batch_id: str) -> BatchUploadResult:
        batch = self._photos.get_batch(batch_id)
        return BatchUploadResult(
            batch_id=batch_id,
            repeated=True,
            accepted=tuple(p.id for p in self._photos.photos_of(batch_id)),
            rejected=batch.rejected if batch else (),
        )

    async def _accept(self, batch_id: str, position: int, file: IncomingFile) -> int:
        data = await file.read(MAX_IMAGE_BYTES + 1)
        stored = await asyncio.to_thread(validate_and_store_image, data, self._files.directory)
        try:
            photo = self._photos.add_photo(batch_id, position, stored.filename)
        except Exception:
            self._files.delete(stored.filename)  # BR-PU6
            raise
        self.enqueue_tagging(photo.id)
        return photo.id

    def enqueue_tagging(self, photo_id: int) -> None:
        job = self._runner.enqueue(JobType.TAG_PHOTO, {"photo_id": photo_id})
        self._photos.set_job(photo_id, job.id)

    # ------------------------------------------------------------------ tiles

    def open_batches(self) -> list[BatchStatus]:
        """Uploads that still need attention, for the closet page."""
        return [self.batch_status(batch_id) for batch_id in self._photos.open_batches()]

    def batch_status(self, batch_id: str) -> BatchStatus:
        batch = self._photos.get_batch(batch_id) if _CODE_RE.fullmatch(batch_id) else None
        if batch is None:
            raise PhotoNotFoundError()
        photos = [p for p in self._photos.photos_of(batch_id) if not p.dismissed]
        tiles = [tile for photo in photos if (tile := self._tile(photo)) is not None]
        pending = any(tile.status is PhotoStatus.PENDING for tile in tiles)
        return BatchStatus(
            batch_id=batch_id,
            tiles=tuple(tiles),
            rejected=batch.rejected,
            finished=batch.ready and not pending,
        )

    def _tile(self, photo: PhotoUpload) -> PhotoTile | None:
        description = None
        shown = photo.status.value.replace("_", " ")
        if photo.status is PhotoStatus.PENDING:
            job = self._jobs.get(photo.job_id) if photo.job_id is not None else None
            status = JobStatus.from_job(job) if job is not None else None
            shown = "queued" if status is None else status.display_status
            if status is not None and status.final:  # the photo is about to be updated
                shown = "working"
        elif photo.item_id is not None:
            item = self._closet.get(photo.item_id)
            if item is None:
                return None  # the item was deleted again
            description = item.description
        return PhotoTile(
            photo_id=photo.id,
            status=photo.status,
            display_status=shown,
            error_code=photo.error_code,
            item_id=photo.item_id,
            item_description=description,
            can_retry=photo.status is PhotoStatus.FAILED,
        )

    def retry(self, photo_id: int) -> str:
        """BR-T6. Returns the batch ID. Retrying a photo that didn't fail does nothing."""
        self.require_ai_allowed()
        photo = self._open_photo(photo_id)
        if self._photos.retry(photo_id):
            self.enqueue_tagging(photo_id)
        return photo.batch_id

    def dismiss(self, photo_id: int) -> str:
        """BR-T8. Returns the batch ID. Dismissing twice changes nothing."""
        photo = self._photos.get(photo_id)
        if photo is None:
            raise PhotoNotFoundError()
        self._files.delete(self._photos.dismiss(photo_id))
        return photo.batch_id

    def _open_photo(self, photo_id: int) -> PhotoUpload:
        photo = self._photos.get(photo_id)
        if photo is None or photo.dismissed:
            raise PhotoNotFoundError()
        return photo

    # ------------------------------------------------------------------ photo files

    def upload_image(self, photo_id: int) -> Path:
        return self._image(self._open_photo(photo_id).photo_ref)

    def item_image(self, item_id: int) -> Path:
        """Also for deleted items, because saved plans still show them (BR-I8)."""
        item = self._closet.get(item_id, include_deleted=True)
        if item is None:
            raise ItemNotFoundError()
        return self._image(item.photo_ref)

    def _image(self, photo_ref: str | None) -> Path:
        path = self._files.path(photo_ref)
        if path is None:
            raise PhotoNotFoundError()
        return path

    # ------------------------------------------------------------------ items

    def page(self, filters: ClosetFilters, page: int = 1) -> ClosetPage:
        return self._closet.page(filters, page)

    def is_empty(self) -> bool:
        return self._closet.is_empty()

    def get_item(self, item_id: int) -> ClosetItem:
        item = self._closet.get(item_id)
        if item is None:
            raise ItemNotFoundError()
        return item

    def add_manual(self, tags: ItemTags) -> ClosetItem:
        item = self._closet.add_manual(tags)
        self._log_change(item.id, "created")
        return item

    def update_tags(self, item_id: int, tags: ItemTags) -> ClosetItem:
        before = tags_of(self.get_item(item_id))
        item = self._closet.save_tags(item_id, tags)
        if item is None:
            raise ItemNotFoundError()
        changed = [n for n in ItemTags.model_fields if getattr(before, n) != getattr(tags, n)]
        if changed:
            self._log_change(item_id, "updated", changed)
        return item

    def confirm_tags(self, item_id: int) -> ClosetItem:
        """ "Tags look right": only removes the review badge (BR-I3)."""
        item = self._closet.save_tags(item_id, None)
        if item is None:
            raise ItemNotFoundError()
        return item

    def delete_item(self, item_id: int) -> None:
        """BR-I7, BR-I8. The photo stays if a saved plan shows the item."""
        keep = self._plans.is_item_used(item_id)
        item = self._closet.delete(item_id, keep_photo=keep)
        if item is None:
            raise ItemNotFoundError()
        if not keep:
            self._files.delete(item.photo_ref)
        self._log_change(item_id, "deleted")

    @staticmethod
    def _log_change(item_id: int, action: str, fields: Sequence[str] = ()) -> None:
        logger.info(
            "closet item", extra={"item_id": item_id, "action": action, "fields": list(fields)}
        )
