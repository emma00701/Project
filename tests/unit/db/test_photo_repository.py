"""Photo batches, states and cleanup queries (BR-PU, BR-T)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from closetcast.db.closet import ClosetRepository
from closetcast.db.jobs import JobRepository
from closetcast.db.photos import PhotoRepository
from closetcast.db.session import Database
from closetcast.domain.models import (
    ChangeActor,
    ItemSource,
    JobType,
    PhotoStatus,
    RejectedFile,
)
from tests.support.closet import make_tags
from tests.support.db import make_db
from tests.support.fixed import FixedClock

BATCH = "b" * 32


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock()


@pytest.fixture
def db(tmp_path: Path) -> Database:
    return make_db(tmp_path)


@pytest.fixture
def photos(db: Database, clock: FixedClock) -> PhotoRepository:
    repo = PhotoRepository(db, clock)
    assert repo.claim_batch(BATCH)
    return repo


def test_code_can_be_claimed_once(photos: PhotoRepository) -> None:
    assert not photos.claim_batch(BATCH)
    batch = photos.get_batch(BATCH)
    assert batch is not None and not batch.ready
    photos.finish_batch(BATCH, [RejectedFile(position=2, file_name="me.gif", code="INVALID_IMAGE")])
    batch = photos.get_batch(BATCH)
    assert batch is not None and batch.ready
    assert batch.rejected == (RejectedFile(position=2, code="INVALID_IMAGE"),)  # no name kept
    assert photos.get_batch("c" * 32) is None


def test_tagged_photo_creates_one_unreviewed_item(
    db: Database, photos: PhotoRepository, clock: FixedClock
) -> None:
    photo = photos.add_photo(BATCH, 1, "p.jpg")
    item_id = photos.finish_tagged(photo.id, make_tags())
    assert item_id is not None
    closet = ClosetRepository(db, clock)
    item = closet.get(item_id)
    assert item is not None
    assert (item.source, item.reviewed, item.photo_ref) == (ItemSource.PHOTO, False, "p.jpg")
    assert closet.changes(item_id)[0].actor is ChangeActor.AI
    stored = photos.get(photo.id)
    assert stored is not None and (stored.status, stored.item_id) == (PhotoStatus.TAGGED, item_id)
    # running the job again changes nothing (BR-T7)
    assert photos.finish_tagged(photo.id, make_tags()) is None
    assert photos.finish_not_clothing(photo.id) is None
    assert not photos.fail(photo.id, "TAGGING_FAILED")
    assert not photos.retry(photo.id)
    assert photos.dismiss(photo.id) is None
    assert len(closet.all_items()) == 1


def test_not_clothing_releases_the_file(photos: PhotoRepository) -> None:
    photo = photos.add_photo(BATCH, 1, "p.jpg")
    assert photos.finish_not_clothing(photo.id) == "p.jpg"
    stored = photos.get(photo.id)
    assert stored is not None and stored.photo_ref is None
    assert photos.open_batches() == [BATCH]
    assert photos.dismiss(photo.id) is None  # no file left
    assert photos.files_in_use() == set()


def test_failed_photo_can_be_retried_or_dismissed_once(photos: PhotoRepository) -> None:
    photo = photos.add_photo(BATCH, 1, "p.jpg")
    photos.finish_batch(BATCH, [])
    assert photos.fail(photo.id, "TAGGING_FAILED")
    assert photos.retry(photo.id) and not photos.retry(photo.id)
    assert photos.dismiss(photo.id) is None  # pending photos can't be dismissed
    assert photos.fail(photo.id, "TAGGING_FAILED")
    assert photos.dismiss(photo.id) == "p.jpg"
    assert photos.dismiss(photo.id) is None
    assert not photos.retry(photo.id)
    assert photos.open_batches() == []


def test_pending_without_job(db: Database, photos: PhotoRepository, clock: FixedClock) -> None:
    jobs = JobRepository(db, clock)
    ids = [photos.add_photo(BATCH, n, f"{n}.jpg").id for n in range(1, 5)]
    active, finished = (jobs.create(JobType.TAG_PHOTO, {}) for _ in range(2))
    photos.set_job(ids[0], active.id)
    photos.set_job(ids[1], finished.id)
    photos.set_job(ids[2], 999)  # the job record no longer exists
    claimed = {job.id for job in (jobs.claim_next(), jobs.claim_next()) if job}
    assert claimed == {active.id, finished.id}
    jobs.complete(finished.id)
    assert photos.pending_without_job() == ids[1:]


def test_purge_keeps_failed_and_recent_records(photos: PhotoRepository, clock: FixedClock) -> None:
    old = [photos.add_photo(BATCH, n, f"{n}.jpg").id for n in range(1, 5)]
    photos.finish_tagged(old[0], make_tags())
    photos.finish_not_clothing(old[1])
    photos.fail(old[2], "TAGGING_FAILED")
    photos.fail(old[3], "TAGGING_FAILED")
    photos.dismiss(old[3])
    clock.advance(timedelta(days=31).total_seconds())
    photos.claim_batch("c" * 32)
    recent = photos.add_photo("c" * 32, 1, "new.jpg").id
    photos.finish_tagged(recent, make_tags())
    cutoff = clock.now() - timedelta(days=30)
    assert photos.purge_finished(cutoff) == 3
    assert photos.purge_finished(cutoff) == 0
    assert photos.get(old[2]) is not None and photos.get(recent) is not None
    assert photos.get_batch(BATCH) is not None  # still holds the failed photo
    photos.dismiss(old[2])
    assert photos.purge_finished(cutoff) == 1
    assert photos.get_batch(BATCH) is None
    # the item's own reference keeps its file in use
    assert photos.files_in_use() == {"1.jpg", "new.jpg"}


def test_files_in_use_is_none_without_any_record(tmp_path: Path, clock: FixedClock) -> None:
    (tmp_path / "other").mkdir()
    assert PhotoRepository(make_db(tmp_path / "other"), clock).files_in_use() is None


def test_interrupted_batch_is_closed(photos: PhotoRepository) -> None:
    assert photos.open_batches() == [BATCH]
    assert photos.close_receiving() == 1
    assert photos.close_receiving() == 0
    assert photos.open_batches() == []
