"""``tag_photo`` job: photo to closet item (business-logic-model 1, BR-T).

An unusable answer is asked for once more. Temporary and blocked AI errors leave the
photo pending, and the job runner waits or pauses. Any other error marks the photo as
failed, so a photo is never left pending behind a finished job.
"""

from __future__ import annotations

import asyncio
import logging

from pydantic import BaseModel, ConfigDict, Field

from closetcast.agent.llm import LLMClient
from closetcast.db.photos import PhotoFiles, PhotoRepository
from closetcast.domain.errors import ClosetCastError, LLMOutputInvalidError, TaggingFailedError
from closetcast.domain.jobs import classify
from closetcast.domain.models import ErrorClass, Job, PhotoStatus, TaggingResult
from closetcast.jobs.runner import Progress
from closetcast.tools.tagging import tag_photo

logger = logging.getLogger(__name__)


class TagPhotoPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    photo_id: int = Field(gt=0)


class TaggingService:
    def __init__(self, photos: PhotoRepository, files: PhotoFiles, llm: LLMClient) -> None:
        self._photos = photos
        self._files = files
        self._llm = llm

    async def tag(self, job: Job, payload: TagPhotoPayload, progress: Progress) -> str | None:
        """Job handler. Returns the new item's ID, if there is one."""
        photo = self._photos.get(payload.photo_id)
        if photo is None or photo.status is not PhotoStatus.PENDING:
            return None  # BR-T7: nothing to do, and no AI call
        try:
            result = await self._ask(photo.id, photo.photo_ref)
            return await self._save(photo.id, result)
        except Exception as exc:
            code = exc.code if isinstance(exc, ClosetCastError) else "INTERNAL_ERROR"
            if classify(code) is ErrorClass.PERMANENT:
                self._photos.fail(photo.id, "TAGGING_FAILED")
                self._log(photo.id, "failed")
            raise

    async def _ask(self, photo_id: int, photo_ref: str | None) -> TaggingResult:
        jpeg = await asyncio.to_thread(self._files.read, photo_ref)
        if jpeg is None:
            raise TaggingFailedError(internal="photo file missing")
        try:
            return await tag_photo(self._llm, jpeg)
        except LLMOutputInvalidError:
            logger.info("tagging: second try", extra={"photo_id": photo_id})
        try:
            return await tag_photo(self._llm, jpeg)
        except LLMOutputInvalidError:
            raise TaggingFailedError(internal="two unusable answers") from None

    async def _save(self, photo_id: int, result: TaggingResult) -> str | None:
        if result.tags is None:
            released = self._photos.finish_not_clothing(photo_id)
            await asyncio.to_thread(self._files.delete, released)
            self._log(photo_id, "not_clothing")
            return None
        item_id = self._photos.finish_tagged(photo_id, result.tags)
        self._log(photo_id, "tagged" if item_id is not None else "already finished")
        return str(item_id) if item_id is not None else None

    @staticmethod
    def _log(photo_id: int, result: str) -> None:
        logger.info("photo tagging", extra={"photo_id": photo_id, "result": result})
