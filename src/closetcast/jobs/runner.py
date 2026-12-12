"""In-process job runner (LC14; AD-4, US-9.3; business-logic-model 3).

- Handlers are registered per job type with a payload model; payloads are validated
  on enqueue and again on claim (an invalid payload fails with ``INTERNAL_ERROR``).
- ``enqueue`` wakes the runner at once; it also checks every second for due retries.
- Per-type concurrency limits (``tag_photo`` 3, ``plan_trip`` 1).
- Failures go through ``domain.jobs.after_failure`` (error class, attempts, backoff).
- Shutdown: stop claiming, wait up to 5 s, cancel the rest. Cancelled jobs stay
  ``running`` and are re-queued at the next startup (``requeue_running``).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from closetcast.db.jobs import JobRepository
from closetcast.domain.clock import Clock, RandomSource
from closetcast.domain.errors import ClosetCastError, ValidationFailedError
from closetcast.domain.jobs import after_failure
from closetcast.domain.models import Job, JobState, JobType
from closetcast.logging_config import log_context

logger = logging.getLogger(__name__)

POLL_INTERVAL_S = 1.0
SHUTDOWN_GRACE_S = 5.0

Progress = Callable[[int], object]
Handler = Callable[[Job, Any, Progress], Awaitable[str | None]]


@dataclass(frozen=True)
class _Registration:
    payload_model: type[BaseModel]
    handler: Handler


class JobRunner:
    def __init__(
        self,
        repo: JobRepository,
        clock: Clock,
        rng: RandomSource,
        concurrency: Mapping[JobType, int],
        *,
        poll_interval_s: float = POLL_INTERVAL_S,
        shutdown_grace_s: float = SHUTDOWN_GRACE_S,
    ) -> None:
        self._repo = repo
        self._clock = clock
        self._rng = rng
        self._limits = dict(concurrency)
        self._poll_interval_s = poll_interval_s
        self._shutdown_grace_s = shutdown_grace_s
        self._handlers: dict[JobType, _Registration] = {}
        self._active: dict[JobType, int] = dict.fromkeys(JobType, 0)
        self._tasks: set[asyncio.Task[None]] = set()
        self._wake = asyncio.Event()
        self._loop_task: asyncio.Task[None] | None = None
        self._stopping = False

    # ------------------------------------------------------------------ setup

    def register(self, job_type: JobType, payload_model: type[BaseModel], handler: Handler) -> None:
        if job_type in self._handlers:
            raise ValueError(f"handler already registered for {job_type}")
        self._handlers[job_type] = _Registration(payload_model, handler)

    @property
    def running(self) -> bool:
        return self._loop_task is not None and not self._loop_task.done()

    # ------------------------------------------------------------------ public API

    def enqueue(self, job_type: JobType, payload: Mapping[str, Any]) -> Job:
        """Validate the payload, store the job as ``queued`` and wake the runner."""
        registration = self._handlers.get(job_type)
        if registration is None:
            raise ValueError(f"no handler registered for {job_type}")
        try:
            valid = registration.payload_model.model_validate(dict(payload))
        except ValidationError:
            raise ValidationFailedError(internal=f"invalid {job_type} payload") from None
        job = self._repo.create(job_type, valid.model_dump(mode="json"))
        self._wake.set()
        return job

    def resume_blocked(self) -> int:
        """Resume trigger (BR-D4): blocked jobs go back to ``queued``."""
        resumed = self._repo.resume_blocked()
        if resumed:
            logger.info("jobs resumed", extra={"count": resumed})
            self._wake.set()
        return resumed

    async def start(self) -> None:
        if self.running:
            return
        self._stopping = False
        self._loop_task = asyncio.create_task(self._loop(), name="job-runner")

    async def stop(self) -> None:
        self._stopping = True
        self._wake.set()
        if self._loop_task is not None:
            await self._loop_task
            self._loop_task = None
        if self._tasks:
            _, pending = await asyncio.wait(set(self._tasks), timeout=self._shutdown_grace_s)
            for task in pending:
                task.cancel()
            if pending:
                logger.warning("jobs cancelled at shutdown", extra={"count": len(pending)})
                await asyncio.gather(*pending, return_exceptions=True)

    # ------------------------------------------------------------------ dispatch

    async def _loop(self) -> None:
        while not self._stopping:
            self.dispatch()
            self._wake.clear()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), self._poll_interval_s)

    def dispatch(self) -> int:
        """Claim runnable jobs while slots are free; start a task for each."""
        started = 0
        for job_type in JobType:
            if job_type not in self._handlers:
                continue
            while not self._stopping and self._active[job_type] < self._limits.get(job_type, 1):
                job = self._repo.claim_next(types=[job_type])
                if job is None:
                    break
                self._active[job_type] += 1
                task = asyncio.create_task(self._run(job), name=f"job-{job.id}")
                self._tasks.add(task)
                task.add_done_callback(self._tasks.discard)
                started += 1
        return started

    async def drain(self) -> None:
        """Run until nothing is runnable at the current clock time (tests, shutdown)."""
        while True:
            self.dispatch()
            if not self._tasks:
                return
            await asyncio.gather(*list(self._tasks), return_exceptions=True)
            # gather() returns at once if every task is done already. Without a pause here,
            # the callbacks that empty ``_tasks`` never run and this loop never ends.
            await asyncio.sleep(0)

    # ------------------------------------------------------------------ execution

    async def _run(self, job: Job) -> None:
        with log_context(job_id=job.id):
            try:
                await self._execute(job)
            finally:
                self._active[job.type] -= 1
                self._wake.set()

    async def _execute(self, job: Job) -> None:
        registration = self._handlers[job.type]
        try:
            payload = registration.payload_model.model_validate(job.payload)
        except ValidationError:
            logger.error("invalid job payload at claim", extra={"job_type": job.type.value})
            self._fail(job, "INTERNAL_ERROR")
            return
        logger.info(
            "job started", extra={"job_type": job.type.value, "attempt": job.failed_attempts + 1}
        )
        try:
            result_ref = await registration.handler(
                job, payload, lambda p: self._repo.update_progress(job.id, p)
            )
        except asyncio.CancelledError:
            raise  # stays running; re-queued at the next startup
        except ClosetCastError as exc:
            self._fail(job, exc.code)
            return
        except Exception:
            logger.exception("job handler crashed", extra={"job_type": job.type.value})
            self._fail(job, "INTERNAL_ERROR")
            return
        self._repo.complete(job.id, result_ref)
        logger.info("job finished", extra={"job_type": job.type.value, "result": "ok"})

    def _fail(self, job: Job, code: str) -> None:
        outcome = after_failure(job.type, job.failed_attempts, code, self._clock.now(), self._rng)
        self._repo.apply_failure(job.id, outcome)
        logger.warning(
            "job failed",
            extra={
                "job_type": job.type.value,
                "result": code,
                "state": outcome.state.value,
                "failed_attempts": outcome.failed_attempts,
                "blocked": outcome.state is JobState.WAITING_RETRY
                and outcome.next_attempt_at is None,
            },
        )
