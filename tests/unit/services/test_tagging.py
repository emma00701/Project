"""The tag_photo job with a fake AI (BR-T; U2-R1)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import pytest
from pydantic import BaseModel

from closetcast.agent.llm import ImagePart
from closetcast.db.closet import ClosetRepository
from closetcast.db.jobs import JobRepository
from closetcast.db.photos import PhotoFiles, PhotoRepository
from closetcast.db.session import Database
from closetcast.domain.errors import (
    LLMAuthFailedError,
    LLMOutputInvalidError,
    LLMUnavailableError,
)
from closetcast.domain.models import (
    Job,
    JobState,
    JobType,
    ModelRole,
    PhotoStatus,
    PhotoUpload,
    TaggingResult,
)
from closetcast.jobs.runner import JobRunner
from closetcast.services.tagging import TaggingService, TagPhotoPayload
from tests.fakes.llm import FakeLLMClient
from tests.support.closet import make_tags
from tests.support.fixed import FixedClock, FixedRandom
from tests.support.images import picture

BATCH = "e" * 32
NAME = "f" * 32 + ".jpg"
CLOTHING = TaggingResult(is_clothing=True, tags=make_tags())
UNUSABLE = LLMOutputInvalidError(internal="tags.category")


@dataclass
class Setup:
    photos: PhotoRepository
    closet: ClosetRepository
    files: PhotoFiles
    llm: FakeLLMClient
    runner: JobRunner
    jobs: JobRepository
    clock: FixedClock

    def upload(self, *, with_file: bool = True) -> tuple[int, int]:
        self.photos.claim_batch(BATCH)
        if with_file:
            self.files.directory.mkdir(exist_ok=True)
            (self.files.directory / NAME).write_bytes(picture())
        photo = self.photos.add_photo(BATCH, 1, NAME)
        return photo.id, self.enqueue(photo.id)

    def enqueue(self, photo_id: int) -> int:
        job = self.runner.enqueue(JobType.TAG_PHOTO, {"photo_id": photo_id})
        self.photos.set_job(photo_id, job.id)
        return job.id

    async def run(self, *answers: BaseModel | Exception) -> tuple[PhotoUpload, Job]:
        photo_id, job_id = self.upload()
        self.llm.structured_script.extend(answers)
        await self.runner.drain()
        return self.state(photo_id, job_id)

    def state(self, photo_id: int, job_id: int) -> tuple[PhotoUpload, Job]:
        photo, job = self.photos.get(photo_id), self.jobs.get(job_id)
        assert photo is not None and job is not None
        return photo, job


@pytest.fixture
def setup(database: Database, clock: FixedClock, tmp_path: Path) -> Setup:
    photos, jobs = PhotoRepository(database, clock), JobRepository(database, clock)
    files, llm = PhotoFiles(tmp_path / "photos"), FakeLLMClient()
    runner = JobRunner(jobs, clock, FixedRandom(), {JobType.TAG_PHOTO: 3})
    service = TaggingService(photos, files, llm)
    runner.register(JobType.TAG_PHOTO, TagPhotoPayload, service.tag)
    return Setup(photos, ClosetRepository(database, clock), files, llm, runner, jobs, clock)


async def test_clothing_becomes_an_item(setup: Setup) -> None:
    photo, job = await setup.run(CLOTHING)
    assert photo.status is PhotoStatus.TAGGED
    assert (job.state, job.result_ref) == (JobState.SUCCEEDED, str(photo.item_id))
    (item,) = setup.closet.all_items()
    assert item.id == photo.item_id and not item.reviewed
    ((role, system, parts),) = setup.llm.structured_calls
    assert role is ModelRole.FAST and "is_clothing" in system
    assert [p.data for p in parts if isinstance(p, ImagePart)] == [picture()]


async def test_not_clothing_deletes_the_file(setup: Setup) -> None:
    photo, job = await setup.run(TaggingResult(is_clothing=False))
    assert photo.status is PhotoStatus.NOT_CLOTHING and job.state is JobState.SUCCEEDED
    assert list(setup.files.directory.iterdir()) == []
    assert setup.closet.all_items() == []


async def test_one_unusable_answer_is_asked_again(
    setup: Setup, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    photo, job = await setup.run(UNUSABLE, CLOTHING)
    assert photo.status is PhotoStatus.TAGGED and job.state is JobState.SUCCEEDED
    first, second = setup.llm.structured_calls
    assert first == second  # the same request; the bad answer is not sent back
    assert "tagging: second try" in caplog.text


async def test_two_unusable_answers_fail_the_photo(setup: Setup) -> None:
    photo, job = await setup.run(UNUSABLE, UNUSABLE)
    assert (photo.status, photo.error_code) == (PhotoStatus.FAILED, "TAGGING_FAILED")
    assert (job.state, job.last_error_code) == (JobState.FAILED, "TAGGING_FAILED")
    # Retry: a new job for this photo only
    assert setup.photos.retry(photo.id)
    new_job = setup.enqueue(photo.id)
    setup.llm.structured_script.append(CLOTHING)
    await setup.runner.drain()
    photo, _ = setup.state(photo.id, new_job)
    assert photo.status is PhotoStatus.TAGGED


@pytest.mark.parametrize("answers", [[LLMUnavailableError()], [UNUSABLE, LLMUnavailableError()]])
async def test_outage_leaves_the_photo_waiting(setup: Setup, answers: list[Exception]) -> None:
    photo, job = await setup.run(*answers)
    assert photo.status is PhotoStatus.PENDING
    assert job.state is JobState.WAITING_RETRY and job.next_attempt_at is not None
    setup.clock.advance(60)
    setup.llm.structured_script.append(CLOTHING)
    await setup.runner.drain()
    photo, job = setup.state(photo.id, job.id)
    assert photo.status is PhotoStatus.TAGGED and job.state is JobState.SUCCEEDED


async def test_rejected_key_pauses_until_resumed(setup: Setup) -> None:
    photo, job = await setup.run(LLMAuthFailedError())
    assert photo.status is PhotoStatus.PENDING and job.blocked
    setup.llm.structured_script.append(CLOTHING)
    assert setup.runner.resume_blocked() == 1
    await setup.runner.drain()
    assert setup.state(photo.id, job.id)[0].status is PhotoStatus.TAGGED


async def test_missing_file_fails_without_an_ai_call(setup: Setup) -> None:
    photo_id, job_id = setup.upload(with_file=False)
    await setup.runner.drain()
    photo, job = setup.state(photo_id, job_id)
    assert photo.status is PhotoStatus.FAILED and job.state is JobState.FAILED
    assert setup.llm.structured_calls == []


async def test_unexpected_error_never_leaves_a_pending_photo(setup: Setup) -> None:
    photo, job = await setup.run(RuntimeError("boom"))
    assert photo.status is PhotoStatus.FAILED
    assert (job.state, job.last_error_code) == (JobState.FAILED, "INTERNAL_ERROR")


async def test_second_job_for_a_finished_photo_does_nothing(setup: Setup) -> None:
    photo, _ = await setup.run(CLOTHING)
    setup.enqueue(photo.id)
    setup.enqueue(999)
    await setup.runner.drain()
    assert len(setup.llm.structured_calls) == 1
    assert len(setup.closet.all_items()) == 1
