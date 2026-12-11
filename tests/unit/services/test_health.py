"""Health check (BR-H1 to BR-H4)."""

from __future__ import annotations

from closetcast.db.jobs import JobRepository
from closetcast.db.session import Database
from closetcast.domain.models import JobType
from closetcast.services.health import HealthService
from tests.support.fixed import FixedClock


def test_ok_without_key(database: Database, clock: FixedClock) -> None:
    jobs = JobRepository(database, clock)
    jobs.create(JobType.TAG_PHOTO, {})
    health = HealthService(database, jobs, llm_configured=False, runner_running=lambda: True)
    status = health.check()
    assert status.status == "ok" and status.database == "ok"
    assert not status.llm_configured  # BR-H2: no key is not degraded
    assert status.queued_jobs == 1
    assert HealthService.http_status(status) == 200
    dumped = status.model_dump_json()
    assert "closetcast" not in dumped.lower() and "/" not in dumped  # no paths (BR-H4)


def test_degraded_when_runner_stopped(database: Database, clock: FixedClock) -> None:
    health = HealthService(database, JobRepository(database, clock), True, lambda: False)
    status = health.check()
    assert status.status == "degraded" and status.job_runner == "stopped"
    assert HealthService.http_status(status) == 503


def test_degraded_when_database_fails(database: Database, clock: FixedClock) -> None:
    jobs = JobRepository(database, clock)
    health = HealthService(database, jobs, True, lambda: True)
    database.ping = lambda: False  # type: ignore[method-assign]
    status = health.check()
    assert status.status == "degraded" and status.database == "error"
