"""Database tables: U1 (jobs, cache, privacy notice), U2 (closet, photos, profile), U3 (plans).

Later units add their tables to the same ``SQLModel.metadata``. Timestamps are stored
as UTC and always read back timezone-aware (``UTCDateTime``).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import JSON, Column, Date, Index, String, Text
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


# ------------------------------------------------------------------ U2: closet and photos


class ClosetItemRow(SQLModel, table=True):
    """Deleted items stay here, so saved plans can still name them (FR-1.7)."""

    __tablename__ = "closet_items"
    __table_args__ = (Index("ix_closet_items_page", "deleted", "created_at", "id"),)

    id: int | None = Field(default=None, primary_key=True)
    category: str = Field(sa_column=Column(String(20), nullable=False))
    subcategory: str | None = Field(default=None, max_length=40)
    primary_color: str = Field(sa_column=Column(String(20), nullable=False))
    secondary_color: str | None = Field(default=None, max_length=20)
    pattern: str = Field(sa_column=Column(String(20), nullable=False))
    formality: int
    warmth: int
    seasons: str = Field(sa_column=Column(String(50), nullable=False))  # ",spring,fall,"
    rain_suitable: bool
    photo_ref: str | None = Field(default=None, max_length=50)
    source: str = Field(sa_column=Column(String(10), nullable=False))
    reviewed: bool
    deleted: bool = False
    created_at: datetime = _utc_column()
    updated_at: datetime = _utc_column()


class ItemChangeRow(SQLModel, table=True):
    """Change log (FR-1.8). Rows are only ever added."""

    __tablename__ = "item_changes"

    id: int | None = Field(default=None, primary_key=True)
    item_id: int = Field(foreign_key="closet_items.id", index=True)
    action: str = Field(sa_column=Column(String(10), nullable=False))
    actor: str = Field(sa_column=Column(String(10), nullable=False))
    at: datetime = _utc_column()
    before: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON(none_as_null=True)))
    after: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON(none_as_null=True)))


class UploadBatchRow(SQLModel, table=True):
    __tablename__ = "upload_batches"

    batch_id: str = Field(sa_column=Column(String(32), primary_key=True))
    state: str = Field(sa_column=Column(String(10), nullable=False))  # receiving or ready
    rejected: list[Any] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    created_at: datetime = _utc_column()


class PhotoUploadRow(SQLModel, table=True):
    __tablename__ = "photo_uploads"

    id: int | None = Field(default=None, primary_key=True)
    batch_id: str = Field(foreign_key="upload_batches.batch_id", index=True)
    position: int
    photo_ref: str | None = Field(default=None, max_length=50)
    status: str = Field(sa_column=Column(String(20), nullable=False, index=True))
    job_id: int | None = None
    item_id: int | None = Field(default=None, foreign_key="closet_items.id", index=True)
    error_code: str | None = Field(default=None, max_length=50)
    dismissed: bool = False
    created_at: datetime = _utc_column()


# ------------------------------------------------------------------ U2: profile and ratings


class StyleProfileRow(SQLModel, table=True):
    """One row (id 1). ``data`` is a ``StyleProfile``, validated when read."""

    __tablename__ = "style_profile"

    id: int = Field(primary_key=True)
    data: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    updated_at: datetime = _utc_column()


class RatingRow(SQLModel, table=True):
    __tablename__ = "ratings"

    outfit_key: str = Field(sa_column=Column(String(250), primary_key=True))  # "3,8,15"
    value: str = Field(sa_column=Column(String(10), nullable=False))
    comment: str | None = Field(default=None, sa_column=Column(Text))
    rated_at: datetime = _utc_column()


class WornEntryRow(SQLModel, table=True):
    __tablename__ = "worn_entries"

    day: date = Field(primary_key=True)
    item_id: int = Field(primary_key=True, foreign_key="closet_items.id")


# ------------------------------------------------------------------ U3: daily and occasion plans
# U3 NFR design 4. ``content`` is the plan model as JSON, checked when read; the index
# tables answer U2's PlanUsage and PlanNeedsSource without reading any content.


class DailyPlanRow(SQLModel, table=True):
    __tablename__ = "daily_plans"

    id: int | None = Field(default=None, primary_key=True)
    day: date = Field(sa_column=Column(Date, nullable=False, unique=True))
    format_version: int
    content: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    created_at: datetime = _utc_column()
    updated_at: datetime = _utc_column()


class OccasionPlanRow(SQLModel, table=True):
    """``event_date`` and ``title`` are columns, so lists work even if ``content`` can't be read."""

    __tablename__ = "occasion_plans"

    id: int | None = Field(default=None, primary_key=True)
    event_date: date = Field(sa_column=Column(Date, nullable=False, index=True))
    title: str = Field(sa_column=Column(String(100), nullable=False))
    format_version: int
    content: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    created_at: datetime = _utc_column()
    updated_at: datetime = _utc_column()


class PlanItemRow(SQLModel, table=True):
    """Every item shown in any outfit of a plan (U2 PlanUsage)."""

    __tablename__ = "plan_items"
    __table_args__ = (Index("ix_plan_items_item", "item_id"),)

    plan_kind: str = Field(sa_column=Column(String(10), primary_key=True))
    plan_id: int = Field(primary_key=True)
    item_id: int = Field(primary_key=True)


class PlanNeedsRow(SQLModel, table=True):
    """The stored ``DayNeeds`` of each plan-day (U2 PlanNeedsSource)."""

    __tablename__ = "plan_needs"

    plan_kind: str = Field(sa_column=Column(String(10), primary_key=True))
    plan_id: int = Field(primary_key=True)
    day: date = Field(sa_column=Column(Date, primary_key=True, index=True))
    needs: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
