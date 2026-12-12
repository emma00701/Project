"""Startup cleanup, its safety limits and crash recovery (BR-T9, BR-T10)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from closetcast.container import AppContainer
from closetcast.db.photos import PhotoRepository
from closetcast.domain.models import ClosetFilters, PhotoStatus, TaggingResult
from tests.fakes.llm import FakeLLMClient
from tests.support.app import FakeFile, make_container, set_age
from tests.support.closet import make_tags
from tests.support.fixed import FixedClock
from tests.support.images import picture

CODE = "a" * 32
CLOTHING = TaggingResult(is_clothing=True, tags=make_tags())
OLD, NEW, FOREIGN = "1" * 32 + ".jpg", "2" * 32 + ".jpg", "holiday.jpg"


def start(tmp_path: Path, clock: FixedClock, llm: FakeLLMClient | None = None) -> AppContainer:
    app = make_container(tmp_path, llm, clock)
    app.privacy.acknowledge()
    return app


def add_files(app: AppContainer, clock: FixedClock) -> Path:
    folder = app.settings.data_dir / "photos"
    folder.mkdir(exist_ok=True)
    for name in (OLD, NEW, FOREIGN):
        (folder / name).write_bytes(b"x")
        set_age(folder / name, clock, timedelta(hours=1 if name == NEW else 25))
    (folder / ("3" * 32 + ".jpg")).mkdir()  # a folder with a photo-like name
    return folder


async def test_only_old_unused_app_photos_are_deleted(tmp_path: Path) -> None:
    clock = FixedClock()
    llm = FakeLLMClient(structured_script=[CLOTHING])
    app = start(tmp_path, clock, llm)
    await app.closet.upload_batch(CODE, [FakeFile(picture()), FakeFile(picture())])
    await app.runner.drain()  # one tagged; the script is empty for the other, so it fails
    folder = add_files(app, clock)
    for path in folder.glob("*.jpg"):
        if path.name not in (NEW,):
            set_age(path, clock, timedelta(days=2))
    before = {p.name for p in folder.iterdir()}
    assert app.closet_cleanup.run()["files_deleted"] == 1
    assert {p.name for p in folder.iterdir()} == before - {OLD}
    assert set(app.closet_cleanup.run().values()) == {0}  # running twice changes nothing
    (item,) = app.closet.page(ClosetFilters()).items
    assert app.closet.item_image(item.id).is_file()
    await app.aclose()


async def test_empty_database_never_deletes_photos(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    clock = FixedClock()
    app = start(tmp_path, clock)
    folder = add_files(app, clock)
    assert app.closet_cleanup.run()["files_deleted"] == 0
    assert (folder / OLD).exists()
    assert "photos kept" in caplog.text
    await app.aclose()


async def test_stop_during_upload_and_before_the_job_is_saved(tmp_path: Path) -> None:
    clock = FixedClock()
    llm = FakeLLMClient(structured_script=[CLOTHING])
    app = start(tmp_path, clock, llm)
    # The state after a crash: batch still receiving, photo saved, no job.
    photos = PhotoRepository(app.db, clock)
    photos.claim_batch(CODE)
    folder = tmp_path / "photos"
    folder.mkdir()
    (folder / OLD).write_bytes(picture())
    photo = photos.add_photo(CODE, 1, OLD)
    await app.aclose()

    app = start(tmp_path, clock, llm)
    assert not app.closet.batch_status(CODE).finished
    counts = app.closet_cleanup.run()
    assert (counts["batches_closed"], counts["jobs_created"]) == (1, 1)
    assert app.closet_cleanup.run()["jobs_created"] == 0
    await app.runner.drain()
    stored = PhotoRepository(app.db, clock).get(photo.id)
    assert stored is not None and stored.status is PhotoStatus.TAGGED
    assert app.closet.batch_status(CODE).finished
    await app.aclose()


async def test_old_records_are_purged(tmp_path: Path) -> None:
    clock = FixedClock()
    app = start(tmp_path, clock, FakeLLMClient(structured_script=[CLOTHING]))
    await app.closet.upload_batch(CODE, [FakeFile(picture())])
    await app.runner.drain()
    clock.advance(timedelta(days=31).total_seconds())
    counts = app.closet_cleanup.run()
    assert (counts["records_deleted"], counts["files_deleted"]) == (1, 0)
    assert PhotoRepository(app.db, clock).get_batch(CODE) is None
    assert app.closet.page(ClosetFilters()).total == 1
    await app.aclose()


async def test_a_failing_step_does_not_stop_the_app(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    app = start(tmp_path, FixedClock())

    def broken(_: PhotoRepository) -> int:
        raise RuntimeError("locked")

    monkeypatch.setattr(PhotoRepository, "close_receiving", broken)
    counts = app.closet_cleanup.run()
    assert "batches_closed" not in counts and counts["jobs_created"] == 0
    assert "closet cleanup step failed" in caplog.text
    await app.aclose()
