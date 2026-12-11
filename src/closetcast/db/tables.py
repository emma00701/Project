"""U1 database tables (JobRow, CacheEntryRow, NoticeAcknowledgementRow).

Later units add their tables to the same ``SQLModel.metadata``. Timestamps are stored
as UTC and always read back timezone-aware (``UTCDateTime``).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Column, Index, String
from sqlalchemy.engine import Dialect
from sqlalchemy.types import DateTime, TypeDecorator
from sqlmodel import Field, SQLModel


class UTCDateTime(TypeDecorator[datetime]):
    """Store aware datetimes as naive UTC; return them aware (UTC)."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetimes are not stored")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC)


def _utc_column(*, nullable: bool = False, index: bool = False) -> Any:
    return Field(sa_column=Column(UTCDateTime(), nullable=nullable, index=index))


class JobRow(SQLModel, table=True):
    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_state_next", "state", "next_attempt_at"),)

    id: int | None = Field(default=None, primary_key=True)
    type: str = Field(sa_column=Column(String(30), nullable=False))
    state: str = Field(sa_column=Column(String(20), nullable=False))
    payload: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    failed_attempts: int = 0
    max_attempts: int | None = None
    next_attempt_at: datetime | None = _utc_column(nullable=True)
    last_error_code: str | None = Field(default=None, max_length=50)
    progress: int = 0
    result_ref: str | None = Field(default=None, max_length=100)
    created_at: datetime = _utc_column()
    updated_at: datetime = _utc_column(index=True)


class CacheEntryRow(SQLModel, table=True):
    __tablename__ = "cache_entries"

    kind: str = Field(sa_column=Column(String(20), primary_key=True))
    key: str = Field(sa_column=Column(String(300), primary_key=True))
    value: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    fetched_at: datetime = _utc_column()
    expires_at: datetime = _utc_column(index=True)


class NoticeAcknowledgementRow(SQLModel, table=True):
    __tablename__ = "notice_acknowledgements"

    version: int = Field(primary_key=True)
    acknowledged_at: datetime = _utc_column()
