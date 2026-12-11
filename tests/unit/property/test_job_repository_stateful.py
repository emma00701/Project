"""Stateful PBT for JobRepository and the retry policy (PBT-06; section 3)."""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

from closetcast.db.jobs import JobRepository
from closetcast.domain.jobs import after_failure
from closetcast.domain.models import JobState, JobType
from tests.support.db import make_db
from tests.support.fixed import FixedClock, FixedRandom

codes = st.sampled_from(
    [
        "LLM_UNAVAILABLE",
        "WEATHER_UNAVAILABLE",
        "LLM_QUOTA_EXHAUSTED",
        "LLM_AUTH_FAILED",
        "LLM_OUTPUT_INVALID",
        "TAGGING_FAILED",
    ]
)
FINAL = (JobState.SUCCEEDED, JobState.FAILED)


@dataclass
class ModelJob:
    type: JobType
    state: JobState
    failed_attempts: int = 0
    next_attempt_at: datetime | None = None


class JobMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self.tmp = Path(tempfile.mkdtemp(prefix="cc-jobs-"))
        self.db = make_db(self.tmp)
        self.clock = FixedClock()
        self.repo = JobRepository(self.db, self.clock)
        self.model: dict[int, ModelJob] = {}
        self.finished: dict[int, JobState] = {}

    def teardown(self) -> None:
        self.db.dispose()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _runnable(self, job: ModelJob) -> bool:
        return job.state is JobState.QUEUED or (
            job.state is JobState.WAITING_RETRY
            and job.next_attempt_at is not None
            and job.next_attempt_at <= self.clock.now()
        )

    def _running(self) -> list[int]:
        return [i for i, j in self.model.items() if j.state is JobState.RUNNING]

    @rule(job_type=st.sampled_from(list(JobType)))
    def enqueue(self, job_type: JobType) -> None:
        job = self.repo.create(job_type, {})
        self.model[job.id] = ModelJob(job_type, JobState.QUEUED)

    @rule()
    def claim(self) -> None:
        expected = min((i for i, j in self.model.items() if self._runnable(j)), default=None)
        claimed = self.repo.claim_next()
        if expected is None:
            assert claimed is None
            return
        assert claimed is not None and claimed.id == expected
        job = self.model[expected]
        blocked = job.state is JobState.WAITING_RETRY and job.next_attempt_at is None
        assert not blocked  # blocked jobs are never claimed
        job.state, job.next_attempt_at = JobState.RUNNING, None

    @precondition(lambda self: bool(self._running()))
    @rule(data=st.data())
    def succeed(self, data: st.DataObject) -> None:
        job_id = data.draw(st.sampled_from(self._running()))
        assert self.repo.complete(job_id)
        self.model[job_id].state = JobState.SUCCEEDED
        self.finished[job_id] = JobState.SUCCEEDED

    @precondition(lambda self: bool(self._running()))
    @rule(data=st.data(), code=codes, fraction=st.floats(0, 1))
    def fail(self, data: st.DataObject, code: str, fraction: float) -> None:
        job_id = data.draw(st.sampled_from(self._running()))
        job = self.model[job_id]
        outcome = after_failure(
            job.type, job.failed_attempts, code, self.clock.now(), FixedRandom(fraction)
        )
        assert self.repo.apply_failure(job_id, outcome)
        job.state = outcome.state
        job.failed_attempts = outcome.failed_attempts
        job.next_attempt_at = outcome.next_attempt_at
        if job.state is JobState.FAILED:
            self.finished[job_id] = JobState.FAILED

    @precondition(lambda self: bool(self.finished))
    @rule(data=st.data())
    def try_to_change_final(self, data: st.DataObject) -> None:
        job_id = data.draw(st.sampled_from(sorted(self.finished)))
        assert not self.repo.complete(job_id)
        assert not self.repo.fail(job_id, "INTERNAL_ERROR", 9)
        assert not self.repo.schedule_retry(job_id, "LLM_UNAVAILABLE", None, 9)

    @rule(seconds=st.sampled_from([1, 10, 20, 60, 900, 3600]))
    def advance(self, seconds: int) -> None:
        self.clock.advance(seconds)

    @rule()
    def resume(self) -> None:
        resumed = self.repo.resume_blocked()
        blocked = [
            j
            for j in self.model.values()
            if j.state is JobState.WAITING_RETRY and j.next_attempt_at is None
        ]
        assert resumed == len(blocked)
        for j in blocked:
            j.state = JobState.QUEUED

    @rule()
    def restart(self) -> None:
        running = self._running()
        assert self.repo.requeue_running() == len(running)
        for i in running:
            self.model[i].state = JobState.QUEUED

    @invariant()
    def matches_model(self) -> None:
        for job_id, expected in self.model.items():
            stored = self.repo.get(job_id)
            assert stored is not None
            assert stored.state is expected.state
            assert stored.failed_attempts == expected.failed_attempts
            assert stored.next_attempt_at == expected.next_attempt_at
            if stored.type is JobType.PLAN_TRIP:
                assert stored.failed_attempts <= 3
        for job_id, state in self.finished.items():
            assert self.model[job_id].state is state


JobMachine.TestCase.settings = settings(
    max_examples=50, stateful_step_count=30
)  # each example builds a database
TestJobRepositoryStateful = JobMachine.TestCase
