"""Startup cleanup for photos (nfr-design-patterns 3). Running it twice changes nothing.

Runs after interrupted jobs are re-queued and before the job runner starts. A failing
step is logged and skipped, so the app always starts.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import timedelta

from closetcast.db.photos import PhotoFiles, PhotoRepository
from closetcast.domain.clock import Clock

logger = logging.getLogger(__name__)

RECORD_AGE = timedelta(days=30)  # BR-T10
FILE_AGE = timedelta(hours=24)


class ClosetCleanup:
    def __init__(
        self,
        photos: PhotoRepository,
        files: PhotoFiles,
        enqueue_tagging: Callable[[int], None],
        clock: Clock,
    ) -> None:
        self._photos = photos
        self._files = files
        self._enqueue_tagging = enqueue_tagging
        self._clock = clock

    def run(self) -> dict[str, int]:
        """Number of changes per step."""
        steps: dict[str, Callable[[], int]] = {
            "batches_closed": self._photos.close_receiving,
            "jobs_created": self._enqueue_waiting,
            "records_deleted": self._purge_records,
            "files_deleted": self._delete_unused_files,
        }
        counts: dict[str, int] = {}
        for name, step in steps.items():
            try:
                counts[name] = step()
            except Exception:
                logger.exception("closet cleanup step failed", extra={"step": name})
        logger.info("closet cleanup", extra=counts)
        return counts

    def _enqueue_waiting(self) -> int:
        waiting = self._photos.pending_without_job()
        for photo_id in waiting:
            self._enqueue_tagging(photo_id)
        return len(waiting)

    def _purge_records(self) -> int:
        return self._photos.purge_finished(self._clock.now() - RECORD_AGE)

    def _delete_unused_files(self) -> int:
        unused_before = self._clock.now() - FILE_AGE
        in_use = self._photos.files_in_use()
        if in_use is None:
            # An empty database next to existing photos may mean the file was lost or
            # replaced: keep the photos.
            kept = len(self._files.unused((), unused_before))
            if kept:
                logger.warning("photos kept: the database has no closet", extra={"count": kept})
            return 0
        return sum(self._files.delete(name) for name in self._files.unused(in_use, unused_before))
