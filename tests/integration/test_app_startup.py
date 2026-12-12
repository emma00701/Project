"""Startup and shutdown (logical-components 2)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from closetcast.db.cache import CacheRepository
from closetcast.db.jobs import JobRepository
from closetcast.db.session import Database
from closetcast.domain.models import CacheKind, JobState, JobType
from closetcast.main import run
from tests.integration.support import build_client
from tests.support.fixed import FixedClock
from tests.support.settings import make_settings


def test_starts_without_key_and_docs_are_off(tmp_path: Path) -> None:
    with build_client(tmp_path) as client:
        assert client.get("/health").json()["llm_configured"] is False
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404


def test_docs_only_in_debug(tmp_path: Path) -> None:
    with build_client(tmp_path, debug=True) as client:
        assert client.get("/docs").status_code == 200


def test_startup_requeues_running_and_purges_old_rows(tmp_path: Path) -> None:
    old_clock = FixedClock()
    db = Database(make_settings(tmp_path).database_path)  # the app's own database file
    db.create_tables()
    jobs = JobRepository(db, old_clock)
    cache = CacheRepository(db, old_clock)
    finished = jobs.create(JobType.TAG_PHOTO, {})
    jobs.claim_next()
    jobs.complete(finished.id)
    cache.put(CacheKind.GEOCODING, "old", {"v": 1})
    old_clock.advance(timedelta(days=400).total_seconds())
    running = jobs.create(JobType.PLAN_TRIP, {})  # no handler yet, so it stays queued
    jobs.claim_next()
    cache.put(CacheKind.GEOCODING, "new", {"v": 2})
    db.dispose()

    with build_client(tmp_path, clock=old_clock) as client:
        repo = client.app.state.container.jobs  # type: ignore[attr-defined]
        assert repo.get(finished.id) is None  # finished > 30 days ago: purged
        restarted = repo.get(running.id)
        assert restarted is not None and restarted.state is JobState.QUEUED
        new_cache = client.app.state.container.cache  # type: ignore[attr-defined]
        assert new_cache.count() == 1  # the entry 1 year past expiry was purged


def test_invalid_trusted_origin_stops_startup(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)  # no .env here
    monkeypatch.setenv("TRUSTED_ORIGIN", "https://*.app.github.dev")
    with pytest.raises(SystemExit) as exc:
        run()
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "TRUSTED_ORIGIN" in err and "*.app.github.dev" not in err
