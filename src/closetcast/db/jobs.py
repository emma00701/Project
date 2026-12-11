"""Job repository (AD-4; business-logic-model section 3).

Every transition is a compare-and-set on the current state, inside one short session,
so final states (``succeeded``, ``failed``) never change and a job is claimed once.
Retry policy (attempt counting, backoff) is decided by ``closetcast.domain.jobs``; this
repository only stores the result.
"""

from __future__ import annotations

from collections.abc import Collection
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import and_, delete, func, or_, update
from sqlmodel import col, select

from closetcast.db.session import Database
from closetcast.db.tables import JobRow
from closetcast.domain.clock import Clock
from closetcast.domain.jobs import MAX_ATTEMPTS, FailureOutcome
from closetcast.domain.models import Job, JobState, JobType

FINISHED_RETENTION = timedelta(days=30)  # U1-A2
FINAL_STATES = (JobState.SUCCEEDED.value, JobState.FAILED.value)


def _to_job(row: JobRow) -> Job:
    assert row.id is not None
    return Job(
        id=row.id,
        type=JobType(row.type),
        state=JobState(row.state),
        payload=dict(row.payload),
        failed_attempts=row.failed_attempts,
        max_attempts=row.max_attempts,
        next_attempt_at=row.next_attempt_at,
        last_error_code=row.last_error_code,
        progress=row.progress,
        result_ref=row.result_ref,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class JobRepository:
    def __init__(self, db: Database, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    # ---------------------------------------------------------------- create/read

    def create(self, job_type: JobType, payload: dict[str, Any]) -> Job:
        now = self._clock.now()
        row = JobRow(
            type=job_type.value,
            state=JobState.QUEUED.value,
            payload=payload,
            max_attempts=MAX_ATTEMPTS[job_type],
            created_at=now,
            updated_at=now,
        )
        with self._db.session_scope() as session:
            session.add(row)
            session.flush()
            return _to_job(row)

    def get(self, job_id: int) -> Job | None:
        with self._db.session_scope() as session:
            row = session.get(JobRow, job_id)
            return _to_job(row) if row is not None else None

    # ---------------------------------------------------------------- transitions

    def claim_next(
        self, now: datetime | None = None, types: Collection[JobType] | None = None
    ) -> Job | None:
        """Oldest runnable job (queued, or waiting_retry that is due) → ``running``.

        Blocked jobs (waiting_retry with no next-attempt time) are never claimed.
        """
        now = now or self._clock.now()
        runnable = or_(
            col(JobRow.state) == JobState.QUEUED.value,
            and_(
                col(JobRow.state) == JobState.WAITING_RETRY.value,
                col(JobRow.next_attempt_at).is_not(None),
                col(JobRow.next_attempt_at) <= now,
            ),
        )
        with self._db.session_scope() as session:
            for _ in range(5):  # another worker may win the race; try the next one
                query = select(JobRow).where(runnable)
                if types is not None:
                    query = query.where(col(JobRow.type).in_([t.value for t in types]))
                row = session.exec(query.order_by(col(JobRow.id)).limit(1)).first()
                if row is None:
                    return None
                claimed = session.execute(
                    update(JobRow)
                    .where(col(JobRow.id) == row.id, col(JobRow.state) == row.state)
                    .values(state=JobState.RUNNING.value, next_attempt_at=None, updated_at=now)
                )
                if claimed.rowcount == 1:  # type: ignore[attr-defined]
                    session.refresh(row)
                    return _to_job(row)
                session.expire_all()
        return None

    def _update_running(self, job_id: int, **values: Any) -> bool:
        values["updated_at"] = self._clock.now()
        with self._db.session_scope() as session:
            result = session.execute(
                update(JobRow)
                .where(col(JobRow.id) == job_id, col(JobRow.state) == JobState.RUNNING.value)
                .values(**values)
            )
            return bool(result.rowcount == 1)  # type: ignore[attr-defined]

    def update_progress(self, job_id: int, progress: int) -> bool:
        return self._update_running(job_id, progress=max(0, min(100, progress)))

    def complete(self, job_id: int, result_ref: str | None = None) -> bool:
        return self._update_running(
            job_id,
            state=JobState.SUCCEEDED.value,
            progress=100,
            result_ref=result_ref,
            next_attempt_at=None,
        )

    def fail(self, job_id: int, code: str, failed_attempts: int) -> bool:
        return self._update_running(
            job_id,
            state=JobState.FAILED.value,
            last_error_code=code,
            failed_attempts=failed_attempts,
            next_attempt_at=None,
        )

    def schedule_retry(
        self,
        job_id: int,
        code: str,
        next_attempt_at: datetime | None,
        failed_attempts: int,
    ) -> bool:
        """``waiting_retry``; ``next_attempt_at=None`` means blocked (CQ9 = B)."""
        return self._update_running(
            job_id,
            state=JobState.WAITING_RETRY.value,
            last_error_code=code,
            next_attempt_at=next_attempt_at,
            failed_attempts=failed_attempts,
        )

    def apply_failure(self, job_id: int, outcome: FailureOutcome) -> bool:
        """Store the outcome computed by ``domain.jobs.after_failure``."""
        if outcome.state is JobState.FAILED:
            return self.fail(job_id, outcome.last_error_code, outcome.failed_attempts)
        return self.schedule_retry(
            job_id, outcome.last_error_code, outcome.next_attempt_at, outcome.failed_attempts
        )

    def resume_blocked(self) -> int:
        """Resume trigger (BR-D4): blocked jobs go back to ``queued``."""
        with self._db.session_scope() as session:
            result = session.execute(
                update(JobRow)
                .where(
                    col(JobRow.state) == JobState.WAITING_RETRY.value,
                    col(JobRow.next_attempt_at).is_(None),
                )
                .values(state=JobState.QUEUED.value, updated_at=self._clock.now())
            )
            return int(result.rowcount or 0)  # type: ignore[attr-defined]

    def requeue_running(self) -> int:
        """At startup: ``running`` jobs go back to ``queued``; attempts unchanged (Q18)."""
        with self._db.session_scope() as session:
            result = session.execute(
                update(JobRow)
                .where(col(JobRow.state) == JobState.RUNNING.value)
                .values(state=JobState.QUEUED.value, updated_at=self._clock.now())
            )
            return int(result.rowcount or 0)  # type: ignore[attr-defined]

    # ---------------------------------------------------------------- reporting

    def counts(self) -> dict[JobState, int]:
        with self._db.session_scope() as session:
            rows = session.execute(
                select(JobRow.state, func.count()).group_by(col(JobRow.state))
            ).all()
        result = dict.fromkeys(JobState, 0)
        for state, n in rows:
            result[JobState(state)] = int(n)
        return result

    def next_due_at(self) -> datetime | None:
        """Earliest scheduled retry time, for the runner's wake-up."""
        with self._db.session_scope() as session:
            return session.exec(
                select(func.min(JobRow.next_attempt_at)).where(
                    col(JobRow.state) == JobState.WAITING_RETRY.value
                )
            ).first()

    def purge_finished(self, now: datetime | None = None) -> int:
        """Startup cleanup (U1-A2): finished jobs older than 30 days."""
        cutoff = (now or self._clock.now()) - FINISHED_RETENTION
        with self._db.session_scope() as session:
            result = session.execute(
                delete(JobRow).where(
                    col(JobRow.state).in_(FINAL_STATES), col(JobRow.updated_at) < cutoff
                )
            )
            return int(result.rowcount or 0)  # type: ignore[attr-defined]
