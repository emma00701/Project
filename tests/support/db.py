"""Temporary SQLite database for repository tests."""

from __future__ import annotations

from pathlib import Path

from closetcast.db.session import Database


def make_db(directory: Path) -> Database:
    db = Database(directory / "closetcast-test.db")
    db.create_tables()
    return db
