"""Database engine pragmas, timestamps and short sessions (LC15)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import StatementError
from sqlmodel import select

from closetcast.db.session import Database
from closetcast.db.tables import CacheEntryRow, JobRow


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = Database(tmp_path / "sub" / "test.db")
    database.create_tables()
    yield database
    database.dispose()


def test_pragmas(db: Database) -> None:
    with db.engine.connect() as conn:
        assert conn.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert conn.execute(text("PRAGMA busy_timeout")).scalar() == 5000
        assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1


def test_tables_created(db: Database) -> None:
    with db.engine.connect() as conn:
        names = {row[0] for row in conn.execute(text("SELECT name FROM sqlite_master"))}
    assert {"jobs", "cache_entries", "notice_acknowledgements"} <= names


def test_timestamps_round_trip_as_aware_utc(db: Database) -> None:
    eastern = timezone(timedelta(hours=-5))
    when = datetime(2026, 12, 11, 7, 0, tzinfo=eastern)
    with db.session_scope() as session:
        session.add(
            CacheEntryRow(
                kind="geocoding",
                key="paris",
                value={"a": 1},
                fetched_at=when,
                expires_at=when + timedelta(days=30),
            )
        )
    with db.session_scope() as session:
        row = session.exec(select(CacheEntryRow)).one()
    assert row.fetched_at == when
    assert row.fetched_at.tzinfo is UTC
    assert row.value == {"a": 1}


def test_naive_datetimes_are_refused(db: Database) -> None:
    with pytest.raises(StatementError, match="naive"), db.session_scope() as session:
        session.add(
            JobRow(
                type="tag_photo",
                state="queued",
                payload={},
                created_at=datetime(2026, 1, 1),
                updated_at=datetime(2026, 1, 1),
            )
        )


def test_session_scope_rolls_back_on_error(db: Database) -> None:
    now = datetime.now(tz=UTC)
    with pytest.raises(RuntimeError), db.session_scope() as session:
        session.add(
            JobRow(type="tag_photo", state="queued", payload={}, created_at=now, updated_at=now)
        )
        session.flush()
        raise RuntimeError("fail")
    with db.session_scope() as session:
        assert session.exec(select(JobRow)).all() == []


def test_ping(db: Database) -> None:
    assert db.ping()
    db.dispose()
