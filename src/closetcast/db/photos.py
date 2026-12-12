"""Photo repository: upload batches and photo states (BR-PU, BR-T).

A status only changes if it still has the expected value (compare and set), so a job
that runs twice can't create two items. Methods that release a photo return its file
name; the caller deletes the file after the change is saved.

``PhotoFiles`` is the folder with the photo files themselves.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Collection, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import and_, delete, or_, update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from closetcast.db.closet import insert_item
from closetcast.db.jobs import FINAL_STATES
from closetcast.db.session import Database
from closetcast.db.tables import ClosetItemRow, JobRow, PhotoUploadRow, UploadBatchRow
from closetcast.domain.clock import Clock
from closetcast.domain.models import (
    ItemSource,
    ItemTags,
    PhotoStatus,
    PhotoUpload,
    RejectedFile,
    UploadBatch,
)

logger = logging.getLogger(__name__)

_PHOTO_NAME_RE = re.compile(r"[0-9a-f]{32}\.jpg")

RECEIVING = "receiving"
READY = "ready"

_PENDING = PhotoStatus.PENDING.value
_FAILED = PhotoStatus.FAILED.value
_NOT_CLOTHING = PhotoStatus.NOT_CLOTHING.value
_TAGGED = PhotoStatus.TAGGED.value


def _to_photo(row: PhotoUploadRow) -> PhotoUpload:
    assert row.id is not None
    return PhotoUpload(
        id=row.id,
        batch_id=row.batch_id,
        position=row.position,
        photo_ref=row.photo_ref,
        status=PhotoStatus(row.status),
        job_id=row.job_id,
        item_id=row.item_id,
        error_code=row.error_code,
        dismissed=row.dismissed,
        created_at=row.created_at,
    )


def _change(session: Session, photo_id: int, *conditions: Any, **values: Any) -> bool:
    result = session.execute(
        update(PhotoUploadRow)
        .where(col(PhotoUploadRow.id) == photo_id, *conditions)
        .values(**values)
    )
    return bool(result.rowcount == 1)  # type: ignore[attr-defined]


class PhotoFiles:
    """Only touches files named like the app's own photos, directly in its folder."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory

    def path(self, name: str | None) -> Path | None:
        """The file, or None if the name isn't ours or the file doesn't exist."""
        if name is None or not _PHOTO_NAME_RE.fullmatch(name):
            return None
        path = self.directory / name
        return path if path.is_file() and not path.is_symlink() else None

    def read(self, name: str | None) -> bytes | None:
        path = self.path(name)
        try:
            return path.read_bytes() if path is not None else None
        except OSError:
            return None

    def delete(self, name: str | None) -> bool:
        """Delete the file if it is there. A problem is logged, never raised."""
        path = self.path(name)
        if path is None:
            return False
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("photo file not deleted", extra={"reason": type(exc).__name__})
            return False
        return True

    def unused(self, in_use: Collection[str], older_than: datetime) -> list[str]:
        """The app's photos from before ``older_than`` that no record points to."""
        if not self.directory.is_dir():
            return []
        found = []
        for entry in self.directory.iterdir():
            if entry.name in in_use or self.path(entry.name) is None:
                continue
            if entry.stat().st_mtime < older_than.timestamp():
                found.append(entry.name)
        return sorted(found)


class PhotoRepository:
    def __init__(self, db: Database, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    # ------------------------------------------------------------------ batches

    def claim_batch(self, batch_id: str) -> bool:
        """True for the first request with this one-time code, False after that (BR-PU7)."""
        try:
            with self._db.session_scope() as session:
                session.add(
                    UploadBatchRow(batch_id=batch_id, state=RECEIVING, created_at=self._clock.now())
                )
            return True
        except IntegrityError:
            return False

    def finish_batch(self, batch_id: str, rejected: Sequence[RejectedFile]) -> None:
        """Mark the batch ready. Only positions and codes are kept, never file names."""
        kept = [{"position": r.position, "code": r.code} for r in rejected]
        with self._db.session_scope() as session:
            session.execute(
                update(UploadBatchRow)
                .where(col(UploadBatchRow.batch_id) == batch_id)
                .values(state=READY, rejected=kept)
            )

    def get_batch(self, batch_id: str) -> UploadBatch | None:
        with self._db.session_scope() as session:
            row = session.get(UploadBatchRow, batch_id)
            if row is None:
                return None
            return UploadBatch(
                batch_id=row.batch_id,
                ready=row.state == READY,
                rejected=tuple(RejectedFile.model_validate(r) for r in row.rejected),
                created_at=row.created_at,
            )

    def open_batches(self) -> list[str]:
        """Batches that still need the user's attention or the AI, newest first."""
        waiting = and_(
            col(PhotoUploadRow.status).in_([_PENDING, _FAILED, _NOT_CLOTHING]),
            col(PhotoUploadRow.dismissed).is_(False),
        )
        with self._db.session_scope() as session:
            rows = session.exec(
                select(UploadBatchRow.batch_id)
                .where(
                    or_(
                        col(UploadBatchRow.state) == RECEIVING,
                        col(UploadBatchRow.batch_id).in_(
                            select(PhotoUploadRow.batch_id).where(waiting)
                        ),
                    )
                )
                .order_by(col(UploadBatchRow.created_at).desc(), col(UploadBatchRow.batch_id))
            )
            return list(rows)

    # ------------------------------------------------------------------ photos

    def add_photo(self, batch_id: str, position: int, photo_ref: str) -> PhotoUpload:
        row = PhotoUploadRow(
            batch_id=batch_id,
            position=position,
            photo_ref=photo_ref,
            status=_PENDING,
            created_at=self._clock.now(),
        )
        with self._db.session_scope() as session:
            session.add(row)
            session.flush()
            return _to_photo(row)

    def set_job(self, photo_id: int, job_id: int) -> None:
        with self._db.session_scope() as session:
            _change(session, photo_id, job_id=job_id)

    def get(self, photo_id: int) -> PhotoUpload | None:
        with self._db.session_scope() as session:
            row = session.get(PhotoUploadRow, photo_id)
            return _to_photo(row) if row is not None else None

    def photos_of(self, batch_id: str) -> list[PhotoUpload]:
        with self._db.session_scope() as session:
            rows = session.exec(
                select(PhotoUploadRow)
                .where(col(PhotoUploadRow.batch_id) == batch_id)
                .order_by(col(PhotoUploadRow.position))
            )
            return [_to_photo(row) for row in rows]

    # ------------------------------------------------------------------ status changes

    def finish_tagged(self, photo_id: int, tags: ItemTags) -> int | None:
        """Create the item, mark the photo and write the log together (BR-T3).

        Returns the new item's ID, or None if the photo is no longer pending (BR-T7).
        """
        pending = col(PhotoUploadRow.status) == _PENDING
        with self._db.session_scope() as session:
            if not _change(session, photo_id, pending, status=_TAGGED):
                return None
            row = session.get_one(PhotoUploadRow, photo_id)
            item = insert_item(
                session,
                tags,
                source=ItemSource.PHOTO,
                now=self._clock.now(),
                photo_ref=row.photo_ref,
            )
            row.item_id = item.id
            session.add(row)
            return item.id

    def finish_not_clothing(self, photo_id: int) -> str | None:
        """BR-T4. Returns the file to delete, or None if nothing changed."""
        pending = col(PhotoUploadRow.status) == _PENDING
        with self._db.session_scope() as session:
            if not _change(session, photo_id, pending, status=_NOT_CLOTHING):
                return None
            return self._release_photo(session, photo_id)

    def fail(self, photo_id: int, code: str) -> bool:
        with self._db.session_scope() as session:
            pending = col(PhotoUploadRow.status) == _PENDING
            return _change(session, photo_id, pending, status=_FAILED, error_code=code)

    def retry(self, photo_id: int) -> bool:
        """``failed`` back to ``pending``; False for any other photo (BR-T1)."""
        with self._db.session_scope() as session:
            return _change(
                session,
                photo_id,
                col(PhotoUploadRow.status) == _FAILED,
                col(PhotoUploadRow.dismissed).is_(False),
                status=_PENDING,
                error_code=None,
                job_id=None,
            )

    def dismiss(self, photo_id: int) -> str | None:
        """BR-T8. Returns the file to delete, if there is one."""
        with self._db.session_scope() as session:
            changed = _change(
                session,
                photo_id,
                col(PhotoUploadRow.status).in_([_FAILED, _NOT_CLOTHING]),
                col(PhotoUploadRow.dismissed).is_(False),
                dismissed=True,
            )
            return self._release_photo(session, photo_id) if changed else None

    @staticmethod
    def _release_photo(session: Session, photo_id: int) -> str | None:
        row = session.get_one(PhotoUploadRow, photo_id)
        name, row.photo_ref = row.photo_ref, None
        session.add(row)
        return name

    # ------------------------------------------------------------------ startup cleanup

    def close_receiving(self) -> int:
        """Batches interrupted by a stop become ready with the photos they have."""
        with self._db.session_scope() as session:
            result = session.execute(
                update(UploadBatchRow)
                .where(col(UploadBatchRow.state) == RECEIVING)
                .values(state=READY)
            )
            return int(result.rowcount or 0)  # type: ignore[attr-defined]

    def pending_without_job(self) -> list[int]:
        """Pending photos whose job is missing or already finished (BR-T9)."""
        active = select(JobRow.id).where(col(JobRow.state).not_in(FINAL_STATES))
        with self._db.session_scope() as session:
            rows = session.exec(
                select(PhotoUploadRow.id)
                .where(
                    col(PhotoUploadRow.status) == _PENDING,
                    or_(
                        col(PhotoUploadRow.job_id).is_(None),
                        col(PhotoUploadRow.job_id).not_in(active),
                    ),
                )
                .order_by(col(PhotoUploadRow.id))
            )
            return [i for i in rows if i is not None]

    def purge_finished(self, cutoff: datetime) -> int:
        """Delete finished or dismissed records from before ``cutoff``, then old empty
        batches (BR-T10). Failed photos that were not dismissed stay."""
        with self._db.session_scope() as session:
            photos = session.execute(
                delete(PhotoUploadRow).where(
                    col(PhotoUploadRow.created_at) < cutoff,
                    or_(
                        col(PhotoUploadRow.status).in_([_TAGGED, _NOT_CLOTHING]),
                        col(PhotoUploadRow.dismissed).is_(True),
                    ),
                )
            )
            session.execute(
                delete(UploadBatchRow).where(
                    col(UploadBatchRow.created_at) < cutoff,
                    col(UploadBatchRow.batch_id).not_in(select(PhotoUploadRow.batch_id)),
                )
            )
            return int(photos.rowcount or 0)  # type: ignore[attr-defined]

    def files_in_use(self) -> set[str] | None:
        """Photo files that a record points to. None if there are no records at all."""
        with self._db.session_scope() as session:
            items = list(session.exec(select(ClosetItemRow.photo_ref)))
            photos = list(session.exec(select(PhotoUploadRow.photo_ref)))
            if not items and not photos:
                return None
            return {name for name in [*items, *photos] if name is not None}
