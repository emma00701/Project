"""Uploads, tiles, retry, dismiss and item changes (BR-PU, BR-T, BR-I)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest

from closetcast.container import AppContainer
from closetcast.db.photos import PhotoRepository
from closetcast.domain.errors import (
    BatchTooLargeError,
    ItemNotFoundError,
    LLMAuthFailedError,
    LLMNotConfiguredError,
    LLMOutputInvalidError,
    LLMUnavailableError,
    PhotoNotFoundError,
    PrivacyNoticeRequiredError,
    ValidationFailedError,
)
from closetcast.domain.models import ClosetFilters, JobType, PhotoStatus, TaggingResult
from tests.fakes.llm import FakeLLMClient
from tests.fakes.plans import FakePlans
from tests.support.app import FakeFile, make_container
from tests.support.closet import make_tags
from tests.support.images import picture

CODE = "a" * 32
CLOTHING = TaggingResult(is_clothing=True, tags=make_tags())
UNUSABLE = LLMOutputInvalidError()


@pytest.fixture
def llm() -> FakeLLMClient:
    return FakeLLMClient()


@pytest.fixture
async def app(tmp_path: Path, llm: FakeLLMClient) -> AsyncIterator[AppContainer]:
    container = make_container(tmp_path, llm)
    container.privacy.acknowledge()
    yield container
    await container.aclose()


def stored(app: AppContainer) -> list[Path]:
    return sorted((app.settings.data_dir / "photos").glob("*"))


def files(count: int) -> list[FakeFile]:
    return [FakeFile(picture()) for _ in range(count)]


async def test_upload_needs_the_notice_and_a_configured_ai(tmp_path: Path) -> None:
    app = make_container(tmp_path, openai_api_key=None)
    with pytest.raises(PrivacyNoticeRequiredError):
        await app.closet.upload_batch(CODE, files(1))
    app.privacy.acknowledge()
    with pytest.raises(LLMNotConfiguredError):
        await app.closet.upload_batch(CODE, files(1))
    assert stored(app) == []
    await app.aclose()


async def test_batch_size_and_code_rules(app: AppContainer) -> None:
    with pytest.raises(BatchTooLargeError):
        await app.closet.upload_batch(CODE, files(21))
    with pytest.raises(ValidationFailedError):
        await app.closet.upload_batch(CODE, [])
    for code in ("", "A" * 32, "a" * 31, "../" + "a" * 29):
        with pytest.raises(ValidationFailedError):
            await app.closet.upload_batch(code, files(1))
    assert stored(app) == []
    assert len((await app.closet.upload_batch(CODE, files(20))).accepted) == 20


async def test_bad_files_do_not_stop_the_others(
    app: AppContainer, llm: FakeLLMClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    batch = [
        FakeFile(picture()),
        FakeFile(b"not a picture", "secret-name.jpg"),
        FakeFile(b"x" * (10 * 1024 * 1024 + 1), "big.jpg"),
        FakeFile(picture(image_format="PNG"), "ok.png"),
    ]
    result = await app.closet.upload_batch(CODE, batch)
    assert len(result.accepted) == 2 and not result.repeated
    assert [(r.position, r.file_name, r.code) for r in result.rejected] == [
        (2, "secret-name.jpg", "INVALID_IMAGE"),
        (3, "big.jpg", "IMAGE_TOO_LARGE"),
    ]
    assert len(stored(app)) == 2
    status = app.closet.batch_status(CODE)
    assert [t.display_status for t in status.tiles] == ["queued", "queued"]
    assert all(r.file_name is None for r in status.rejected)  # names are never stored
    assert not status.finished
    assert all("secret-name" not in str(vars(r)) for r in caplog.records)
    llm.structured_script += [CLOTHING, CLOTHING]
    await app.runner.drain()
    status = app.closet.batch_status(CODE)
    assert status.finished
    assert [t.item_description for t in status.tiles] == ["navy solid rain jacket"] * 2


async def test_same_code_twice_is_processed_once(app: AppContainer) -> None:
    first = await app.closet.upload_batch(CODE, [*files(2), FakeFile(b"no")])
    again = files(3)
    second = await app.closet.upload_batch(CODE, again)
    assert second.repeated and second.accepted == first.accepted
    assert [r.position for r in second.rejected] == [3]
    assert [f.reads for f in again] == [0, 0, 0]
    assert len(stored(app)) == 2


async def test_unsaved_record_leaves_no_file(
    app: AppContainer, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: Any) -> None:
        raise RuntimeError("disk full")

    monkeypatch.setattr(PhotoRepository, "add_photo", broken)
    with pytest.raises(RuntimeError):
        await app.closet.upload_batch(CODE, files(2))
    assert stored(app) == []
    assert app.closet.batch_status(CODE).finished  # the page doesn't wait forever


async def test_tile_statuses(app: AppContainer, llm: FakeLLMClient) -> None:
    # one at a time, so each photo gets the answer at its own position
    app.runner._limits = {JobType.TAG_PHOTO: 1}
    await app.closet.upload_batch(CODE, files(3))
    llm.structured_script += [
        LLMUnavailableError(),
        LLMAuthFailedError(),
        TaggingResult(is_clothing=False),
    ]
    await app.runner.drain()
    tiles = app.closet.batch_status(CODE).tiles
    assert [t.display_status for t in tiles] == ["waiting for AI", "AI paused", "not clothing"]
    assert not any(t.can_retry for t in tiles)


async def test_retry_and_dismiss(app: AppContainer, llm: FakeLLMClient) -> None:
    (photo_id,) = (await app.closet.upload_batch(CODE, files(1))).accepted
    assert app.closet.upload_image(photo_id) == stored(app)[0]
    llm.structured_script += [UNUSABLE, UNUSABLE]
    await app.runner.drain()
    (tile,) = app.closet.batch_status(CODE).tiles
    assert tile.can_retry and tile.error_code == "TAGGING_FAILED"
    assert [b.batch_id for b in app.closet.open_batches()] == [CODE]

    assert app.closet.retry(photo_id) == CODE
    assert app.closet.retry(photo_id) == CODE  # a double-click creates no second job
    llm.structured_script += [UNUSABLE, UNUSABLE]
    await app.runner.drain()
    assert llm.structured_script == []

    assert app.closet.dismiss(photo_id) == CODE
    assert app.closet.dismiss(photo_id) == CODE
    assert stored(app) == [] and app.closet.open_batches() == []
    assert app.closet.batch_status(CODE).tiles == ()
    with pytest.raises(PhotoNotFoundError):
        app.closet.retry(photo_id)
    with pytest.raises(PhotoNotFoundError):
        app.closet.upload_image(photo_id)


def test_unknown_ids(app: AppContainer) -> None:
    for call in (app.closet.retry, app.closet.dismiss, app.closet.upload_image):
        with pytest.raises(PhotoNotFoundError):
            call(5)
    for code in ("b" * 32, "nonsense"):
        with pytest.raises(PhotoNotFoundError):
            app.closet.batch_status(code)
    for change in (
        app.closet.get_item,
        app.closet.confirm_tags,
        app.closet.delete_item,
        app.closet.item_image,
        lambda i: app.closet.update_tags(i, make_tags()),
    ):
        with pytest.raises(ItemNotFoundError):
            change(5)


async def test_review_then_edit(
    app: AppContainer, llm: FakeLLMClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    await app.closet.upload_batch(CODE, files(2))
    llm.structured_script += [CLOTHING, CLOTHING]
    await app.runner.drain()
    second, first = app.closet.page(ClosetFilters()).items
    assert not first.reviewed
    assert app.closet.confirm_tags(first.id).reviewed
    edited = app.closet.update_tags(second.id, make_tags(subcategory="parka", warmth=5))
    assert edited.reviewed and edited.description == "navy solid parka"
    changes = [vars(r) for r in caplog.records if r.message == "closet item"]
    assert [(c["action"], c["fields"]) for c in changes] == [("updated", ["subcategory", "warmth"])]
    assert "parka" not in str(changes)  # names of fields only, never values


@pytest.mark.parametrize("used", [False, True])
async def test_delete_keeps_the_photo_only_for_saved_plans(
    app: AppContainer, llm: FakeLLMClient, used: bool
) -> None:
    await app.closet.upload_batch(CODE, files(1))
    llm.structured_script.append(CLOTHING)
    await app.runner.drain()
    (item,) = app.closet.page(ClosetFilters()).items
    app.plans.add_usage(FakePlans(used={item.id} if used else set()))
    app.closet.delete_item(item.id)
    assert app.closet.is_empty()
    assert len(stored(app)) == int(used)
    assert app.closet.batch_status(CODE).tiles == ()  # no tile for a deleted item
    if used:
        assert app.closet.item_image(item.id) == stored(app)[0]
    else:
        with pytest.raises(PhotoNotFoundError):
            app.closet.item_image(item.id)
    with pytest.raises(ItemNotFoundError):
        app.closet.delete_item(item.id)


async def test_tagging_after_dismissal_changes_nothing(
    app: AppContainer, llm: FakeLLMClient
) -> None:
    (photo_id,) = (await app.closet.upload_batch(CODE, files(1))).accepted
    app.closet.dismiss(photo_id)  # still pending: can't be dismissed yet
    llm.structured_script.append(CLOTHING)
    await app.runner.drain()
    (tile,) = app.closet.batch_status(CODE).tiles
    assert tile.status is PhotoStatus.TAGGED
