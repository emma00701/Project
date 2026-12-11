"""JobRepository examples (business-logic-model section 3)."""

from __future__ import annotations

from datetime import timedelta

import pytest

from closetcast.db.jobs import JobRepository
from closetcast.db.session import Database
from closetcast.domain.jobs import after_failure
from closetcast.domain.models import JobState, JobType
from tests.support.fixed import FixedClock, FixedRandom

TAG, PLAN = JobType.TAG_PHOTO, JobType.PLAN_TRIP


@pytest.fixture
def jobs(database: Database, clock: FixedClock) -> JobRepository:
    return JobRepository(database, clock)


def test_create(jobs: JobRepository, clock: FixedClock) -> None:
    tag = jobs.create(TAG, {"item_id": 4})
    plan = jobs.create(PLAN, {"trip_id": 1})
    assert tag.state is JobState.QUEUED and tag.max_attempts is None
    assert plan.max_attempts == 3
    assert tag.payload == {"item_id": 4}
    assert tag.created_at == clock.now()
    assert jobs.get(tag.id) == tag
    assert jobs.get(999) is None


def test_claim_is_fifo_and_once(jobs: JobRepository) -> None:
    first = jobs.create(TAG, {})
    second = jobs.create(TAG, {})
    claimed = jobs.claim_next()
    assert claimed is not None and claimed.id == first.id
    assert claimed.state is JobState.RUNNING
    again = jobs.claim_next()
    assert again is not None and again.id == second.id
    assert jobs.claim_next() is None


def test_claim_by_type(jobs: JobRepository) -> None:
    jobs.create(TAG, {})
    plan = jobs.create(PLAN, {})
    claimed = jobs.claim_next(types=[PLAN])
    assert claimed is not None and claimed.id == plan.id
    assert jobs.claim_next(types=[PLAN]) is None


def test_waiting_retry_is_claimed_only_when_due(jobs: JobRepository, clock: FixedClock) -> None:
    job = jobs.create(TAG, {})
    jobs.claim_next()
    jobs.schedule_retry(job.id, "LLM_UNAVAILABLE", clock.now() + timedelta(seconds=15), 1)
    stored = jobs.get(job.id)
    assert stored is not None and stored.state is JobState.WAITING_RETRY
    assert jobs.next_due_at() == clock.now() + timedelta(seconds=15)
    assert jobs.claim_next() is None
    clock.advance(15)
    claimed = jobs.claim_next()
    assert claimed is not None and claimed.id == job.id
    assert claimed.next_attempt_at is None and claimed.failed_attempts == 1


def test_blocked_job_is_never_claimed_until_resumed(jobs: JobRepository, clock: FixedClock) -> None:
    job = jobs.create(TAG, {})
    jobs.claim_next()
    jobs.schedule_retry(job.id, "LLM_QUOTA_EXHAUSTED", None, 0)
    stored = jobs.get(job.id)
    assert stored is not None and stored.blocked
    clock.advance(10**6)
    assert jobs.claim_next() is None
    assert jobs.resume_blocked() == 1
    resumed = jobs.get(job.id)
    assert resumed is not None and resumed.state is JobState.QUEUED
    assert resumed.last_error_code == "LLM_QUOTA_EXHAUSTED"


def test_final_states_never_change(jobs: JobRepository) -> None:
    job = jobs.create(TAG, {})
    jobs.claim_next()
    assert jobs.complete(job.id, "item:4")
    assert not jobs.fail(job.id, "TAGGING_FAILED", 1)
    assert not jobs.schedule_retry(job.id, "LLM_UNAVAILABLE", None, 1)
    assert not jobs.update_progress(job.id, 10)
    assert jobs.requeue_running() == 0
    done = jobs.get(job.id)
    assert done is not None
    assert done.state is JobState.SUCCEEDED and done.progress == 100
    assert done.result_ref == "item:4"


def test_transitions_require_running(jobs: JobRepository) -> None:
    job = jobs.create(TAG, {})
    assert not jobs.complete(job.id)
    assert not jobs.fail(job.id, "X", 1)


def test_progress_is_clamped(jobs: JobRepository) -> None:
    job = jobs.create(TAG, {})
    jobs.claim_next()
    assert jobs.update_progress(job.id, 150)
    stored = jobs.get(job.id)
    assert stored is not None and stored.progress == 100


def test_apply_failure(jobs: JobRepository, clock: FixedClock) -> None:
    job = jobs.create(PLAN, {})
    for expected_wait in (10, 20):
        claimed = jobs.claim_next()
        assert claimed is not None
        outcome = after_failure(
            PLAN, claimed.failed_attempts, "WEATHER_UNAVAILABLE", clock.now(), FixedRandom()
        )
        assert jobs.apply_failure(job.id, outcome)
        stored = jobs.get(job.id)
        assert stored is not None
        assert stored.next_attempt_at == clock.now() + timedelta(seconds=expected_wait)
        clock.advance(expected_wait)
    claimed = jobs.claim_next()
    assert claimed is not None
    outcome = after_failure(
        PLAN, claimed.failed_attempts, "WEATHER_UNAVAILABLE", clock.now(), FixedRandom()
    )
    jobs.apply_failure(job.id, outcome)
    final = jobs.get(job.id)
    assert final is not None and final.state is JobState.FAILED and final.failed_attempts == 3


def test_requeue_running_keeps_attempts(jobs: JobRepository) -> None:
    job = jobs.create(TAG, {})
    jobs.claim_next()
    jobs.schedule_retry(job.id, "LLM_UNAVAILABLE", None, 2)
    jobs.resume_blocked()
    jobs.claim_next()
    assert jobs.requeue_running() == 1
    stored = jobs.get(job.id)
    assert stored is not None and stored.state is JobState.QUEUED and stored.failed_attempts == 2


def test_counts(jobs: JobRepository) -> None:
    jobs.create(TAG, {})
    jobs.create(TAG, {})
    jobs.claim_next()
    counts = jobs.counts()
    assert counts[JobState.QUEUED] == 1 and counts[JobState.RUNNING] == 1
    assert counts[JobState.FAILED] == 0


def test_purge_finished(jobs: JobRepository, clock: FixedClock) -> None:
    old = jobs.create(TAG, {})
    jobs.claim_next()
    jobs.complete(old.id)
    still_running = jobs.create(TAG, {})
    clock.advance(timedelta(days=31).total_seconds())
    recent = jobs.create(TAG, {})
    jobs.claim_next(types=[TAG])  # claims still_running (older id)
    jobs.claim_next()
    jobs.fail(recent.id, "TAGGING_FAILED", 1)
    assert jobs.purge_finished() == 1
    assert jobs.get(old.id) is None
    assert jobs.get(still_running.id) is not None and jobs.get(recent.id) is not None
