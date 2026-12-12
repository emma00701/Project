"""Job runner examples (US-9.3; business-logic-model 3)."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest

from closetcast.db.jobs import JobRepository
from closetcast.db.session import Database
from closetcast.domain.errors import ValidationFailedError
from closetcast.domain.models import JobState, JobType
from closetcast.jobs.runner import JobRunner
from tests.support.db import make_db
from tests.support.fixed import FixedClock, FixedRandom
from tests.unit.jobs.helpers import LIMITS, DemoPayload, Recorder

TAG, PLAN = JobType.TAG_PHOTO, JobType.PLAN_TRIP


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    db = make_db(tmp_path)
    yield db
    db.dispose()


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock()


@pytest.fixture
def repo(database: Database, clock: FixedClock) -> JobRepository:
    return JobRepository(database, clock)


@pytest.fixture
def recorder() -> Recorder:
    return Recorder()


@pytest.fixture
def runner(repo: JobRepository, clock: FixedClock, recorder: Recorder) -> JobRunner:
    r = JobRunner(
        repo, clock, FixedRandom(0.5), LIMITS, poll_interval_s=0.01, shutdown_grace_s=0.05
    )
    r.register(TAG, DemoPayload, recorder.handler)
    r.register(PLAN, DemoPayload, recorder.handler)
    return r


def state(repo: JobRepository, job_id: int) -> JobState:
    job = repo.get(job_id)
    assert job is not None
    return job.state


async def test_success(runner: JobRunner, repo: JobRepository) -> None:
    job = runner.enqueue(TAG, {})
    await runner.drain()
    done = repo.get(job.id)
    assert done is not None and done.state is JobState.SUCCEEDED
    assert done.result_ref == f"result:{job.id}" and done.progress == 100


async def test_drain_ends_when_a_job_has_just_finished(runner: JobRunner) -> None:
    """The task is done, but the callback that removes it has not run yet."""
    task = asyncio.create_task(asyncio.sleep(0))
    await task
    runner._tasks.add(task)
    asyncio.get_running_loop().call_soon(runner._tasks.discard, task)
    await runner.drain()
    assert runner._tasks == set()


def test_enqueue_validates_payload(runner: JobRunner) -> None:
    with pytest.raises(ValidationFailedError):
        runner.enqueue(TAG, {"unknown": 1})


async def test_invalid_payload_at_claim_fails(runner: JobRunner, repo: JobRepository) -> None:
    job = repo.create(TAG, {"outcomes": "not-a-list"})
    await runner.drain()
    stored = repo.get(job.id)
    assert stored is not None and stored.state is JobState.FAILED
    assert stored.last_error_code == "INTERNAL_ERROR"


async def test_temporary_failure_retries_after_backoff(
    runner: JobRunner, repo: JobRepository, clock: FixedClock, recorder: Recorder
) -> None:
    job = runner.enqueue(TAG, {"outcomes": ["LLM_UNAVAILABLE", "ok"]})
    await runner.drain()
    waiting = repo.get(job.id)
    assert waiting is not None and waiting.state is JobState.WAITING_RETRY
    assert waiting.next_attempt_at == clock.now() + timedelta(seconds=15)
    await runner.drain()
    assert recorder.invocations[job.id] == 1  # not due yet
    clock.advance(15)
    await runner.drain()
    assert state(repo, job.id) is JobState.SUCCEEDED


async def test_blocked_pause_and_resume(
    runner: JobRunner, repo: JobRepository, clock: FixedClock
) -> None:
    job = runner.enqueue(TAG, {"outcomes": ["LLM_QUOTA_EXHAUSTED", "ok"]})
    await runner.drain()
    paused = repo.get(job.id)
    assert paused is not None and paused.blocked and paused.failed_attempts == 0
    clock.advance(10_000)
    await runner.drain()
    assert state(repo, job.id) is JobState.WAITING_RETRY
    assert runner.resume_blocked() == 1
    await runner.drain()
    assert state(repo, job.id) is JobState.SUCCEEDED


async def test_plan_trip_three_attempts(
    runner: JobRunner, repo: JobRepository, clock: FixedClock
) -> None:
    job = runner.enqueue(PLAN, {"outcomes": ["WEATHER_UNAVAILABLE"] * 5})
    for wait in (10, 20):
        await runner.drain()
        clock.advance(wait)
    await runner.drain()
    final = repo.get(job.id)
    assert final is not None and final.state is JobState.FAILED and final.failed_attempts == 3


async def test_plan_trip_blocked_fails_at_once(runner: JobRunner, repo: JobRepository) -> None:
    job = runner.enqueue(PLAN, {"outcomes": ["LLM_AUTH_FAILED"]})
    await runner.drain()
    final = repo.get(job.id)
    assert final is not None and final.state is JobState.FAILED
    assert final.last_error_code == "LLM_AUTH_FAILED"


async def test_crash_is_internal_error(runner: JobRunner, repo: JobRepository) -> None:
    job = runner.enqueue(TAG, {"outcomes": ["crash"]})
    await runner.drain()
    final = repo.get(job.id)
    assert final is not None and final.state is JobState.FAILED
    assert final.last_error_code == "INTERNAL_ERROR"


async def test_concurrency_limits(runner: JobRunner, recorder: Recorder) -> None:
    for _ in range(7):
        runner.enqueue(TAG, {"delay_s": 0.01})
    for _ in range(3):
        runner.enqueue(PLAN, {"delay_s": 0.01})
    await runner.drain()
    assert recorder.max_active[TAG] == 3
    assert recorder.max_active[PLAN] == 1


async def test_background_loop_wakes_on_enqueue(runner: JobRunner, repo: JobRepository) -> None:
    await runner.start()
    assert runner.running
    job = runner.enqueue(TAG, {})
    for _ in range(100):
        if state(repo, job.id) is JobState.SUCCEEDED:
            break
        await asyncio.sleep(0.01)
    await runner.stop()
    assert state(repo, job.id) is JobState.SUCCEEDED
    assert not runner.running


async def test_shutdown_cancels_slow_jobs_and_restart_requeues(
    runner: JobRunner, repo: JobRepository
) -> None:
    await runner.start()
    job = runner.enqueue(TAG, {"delay_s": 10})
    for _ in range(100):
        if state(repo, job.id) is JobState.RUNNING:
            break
        await asyncio.sleep(0.01)
    await runner.stop()
    assert state(repo, job.id) is JobState.RUNNING  # left for the next startup
    assert repo.requeue_running() == 1
    restarted = repo.get(job.id)
    assert restarted is not None and restarted.state is JobState.QUEUED
    assert restarted.failed_attempts == 0


def test_register_rules(runner: JobRunner, recorder: Recorder) -> None:
    with pytest.raises(ValueError):
        runner.register(TAG, DemoPayload, recorder.handler)


async def test_enqueue_without_handler(repo: JobRepository, clock: FixedClock) -> None:
    bare = JobRunner(repo, clock, FixedRandom(), LIMITS)
    with pytest.raises(ValueError):
        bare.enqueue(TAG, {})
