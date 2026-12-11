"""Health check (LC18; BR-H1 to BR-H4). No external calls; no key, versions or paths."""

from __future__ import annotations

from collections.abc import Callable

from closetcast.db.jobs import JobRepository
from closetcast.db.session import Database
from closetcast.domain.models import HealthStatus, JobState


class HealthService:
    def __init__(
        self,
        db: Database,
        jobs: JobRepository,
        llm_configured: bool,
        runner_running: Callable[[], bool],
    ) -> None:
        self._db = db
        self._jobs = jobs
        self._llm_configured = llm_configured
        self._runner_running = runner_running

    def check(self) -> HealthStatus:
        database_ok = self._db.ping()
        queued = 0
        if database_ok:
            try:
                counts = self._jobs.counts()
                queued = counts[JobState.QUEUED] + counts[JobState.WAITING_RETRY]
            except Exception:
                database_ok = False
        running = self._runner_running()
        return HealthStatus(
            status="ok" if database_ok and running else "degraded",
            database="ok" if database_ok else "error",
            llm_configured=self._llm_configured,
            job_runner="running" if running else "stopped",
            queued_jobs=queued,
        )

    @staticmethod
    def http_status(health: HealthStatus) -> int:
        return 200 if health.status == "ok" else 503
