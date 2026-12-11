"""Stateful PBT: job runner + repository against a model, with a fake clock (PBT-06)."""

from __future__ import annotations

import asyncio
import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule

from closetcast.db.jobs import JobRepository
from closetcast.domain.jobs import after_failure
from closetcast.domain.models import JobState, JobType
from closetcast.jobs.runner import JobRunner
from tests.support.db import make_db
from tests.support.fixed import FixedClock, FixedRandom
from tests.unit.jobs.helpers import LIMITS, DemoPayload, Recorder

outcome = st.sampled_from(
    [
        "ok",
        "LLM_UNAVAILABLE",
        "WEATHER_UNAVAILABLE",
        "LLM_QUOTA_EXHAUSTED",
        "LLM_AUTH_FAILED",
        "TAGGING_FAILED",
        "crash",
    ]
)
RNG_FRACTION = 0.5


@dataclass
class ModelJob:
    type: JobType
    outcomes: list[str]
    invocations: int = 0
    state: JobState = JobState.QUEUED
    failed_attempts: int = 0
    next_attempt_at: datetime | None = None


class RunnerMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self.tmp = Path(tempfile.mkdtemp(prefix="cc-runner-"))
        self.db = make_db(self.tmp)
        self.clock = FixedClock()
        self.repo = JobRepository(self.db, self.clock)
        self.recorder = Recorder()
        self.loop = asyncio.new_event_loop()
        self.runner = JobRunner(self.repo, self.clock, FixedRandom(RNG_FRACTION), LIMITS)
        self.runner.register(JobType.TAG_PHOTO, DemoPayload, self.recorder.handler)
        self.runner.register(JobType.PLAN_TRIP, DemoPayload, self.recorder.handler)
        self.model: dict[int, ModelJob] = {}

    def teardown(self) -> None:
        self.loop.close()
        self.db.dispose()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _runnable(self, job: ModelJob) -> bool:
        return job.state is JobState.QUEUED or (
            job.state is JobState.WAITING_RETRY
            and job.next_attempt_at is not None
            and job.next_attempt_at <= self.clock.now()
        )

    @rule(job_type=st.sampled_from(list(JobType)), outcomes=st.lists(outcome, max_size=4))
    def enqueue(self, job_type: JobType, outcomes: list[str]) -> None:
        job = self.runner.enqueue(job_type, {"outcomes": outcomes})
        self.model[job.id] = ModelJob(job_type, outcomes)

    @rule()
    def run_due_jobs(self) -> None:
        due = [i for i, j in self.model.items() if self._runnable(j)]
        self.loop.run_until_complete(self.runner.drain())
        now = self.clock.now()
        for job_id in due:
            job = self.model[job_id]
            result = job.outcomes[job.invocations] if job.invocations < len(job.outcomes) else "ok"
            job.invocations += 1
            if result == "ok":
                job.state, job.next_attempt_at = JobState.SUCCEEDED, None
                continue
            code = "INTERNAL_ERROR" if result == "crash" else result
            out = after_failure(job.type, job.failed_attempts, code, now, FixedRandom(RNG_FRACTION))
            job.state, job.failed_attempts, job.next_attempt_at = (
                out.state,
                out.failed_attempts,
                out.next_attempt_at,
            )

    @rule(seconds=st.sampled_from([5, 10, 15, 20, 60, 900, 3600]))
    def advance(self, seconds: int) -> None:
        self.clock.advance(seconds)

    @rule()
    def resume(self) -> None:
        self.runner.resume_blocked()
        for job in self.model.values():
            if job.state is JobState.WAITING_RETRY and job.next_attempt_at is None:
                job.state = JobState.QUEUED

    @invariant()
    def matches_model(self) -> None:
        for job_id, expected in self.model.items():
            stored = self.repo.get(job_id)
            assert stored is not None
            assert stored.state is expected.state, (job_id, stored.state, expected.state)
            assert stored.failed_attempts == expected.failed_attempts
            assert stored.next_attempt_at == expected.next_attempt_at
            assert self.recorder.invocations.get(job_id, 0) == expected.invocations
            if stored.type is JobType.PLAN_TRIP:
                assert stored.failed_attempts <= 3

    @invariant()
    def concurrency_respected(self) -> None:
        for job_type, limit in LIMITS.items():
            assert self.recorder.max_active.get(job_type, 0) <= limit


# Fewer examples than the profile: each example builds its own SQLite database.
RunnerMachine.TestCase.settings = settings(max_examples=40, stateful_step_count=25)
TestRunnerStateful = RunnerMachine.TestCase
