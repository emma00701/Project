"""Shared domain models (domain-entities.md). Shared contract: additive changes only."""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Any, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

# --------------------------------------------------------------------------- enums


class Category(StrEnum):
    TOP = "top"
    BOTTOM = "bottom"
    DRESS = "dress"  # includes one-piece garments such as jumpsuits and overalls
    OUTERWEAR = "outerwear"
    SHOES = "shoes"
    ACCESSORY = "accessory"


class TemperatureSensitivity(StrEnum):
    RUNS_COLD = "runs_cold"
    NORMAL = "normal"
    RUNS_WARM = "runs_warm"


class TemperatureUnit(StrEnum):
    CELSIUS = "celsius"
    FAHRENHEIT = "fahrenheit"


class WeatherSource(StrEnum):
    FORECAST = "forecast"
    HISTORICAL_AVERAGE = "historical_average"


class TypicalWeatherReason(StrEnum):
    BEYOND_FORECAST_HORIZON = "beyond_forecast_horizon"
    FORECAST_UNAVAILABLE = "forecast_unavailable"


class WeatherNeedKind(StrEnum):
    OUTERWEAR = "outerwear"
    LIGHT_LAYER = "light_layer"
    RAIN_LAYER = "rain_layer"
    LIGHT_RAIN_LAYER = "light_rain_layer"


class WeatherViolationCode(StrEnum):
    COAT_TOO_WARM = "COAT_TOO_WARM"
    MISSING_OUTERWEAR = "MISSING_OUTERWEAR"
    MISSING_RAIN_LAYER = "MISSING_RAIN_LAYER"


class ModelRole(StrEnum):
    FAST = "fast"
    AGENT = "agent"


class JobType(StrEnum):
    TAG_PHOTO = "tag_photo"
    PLAN_TRIP = "plan_trip"


class JobState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    WAITING_RETRY = "waiting_retry"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ErrorClass(StrEnum):
    TEMPORARY = "temporary"
    BLOCKED = "blocked"
    PERMANENT = "permanent"


class CacheKind(StrEnum):
    FORECAST = "forecast"
    HISTORICAL = "historical"
    GEOCODING = "geocoding"
    PLACES = "places"


class AIStatus(StrEnum):
    AVAILABLE = "available"
    NOT_CONFIGURED = "not_configured"
    PAUSED_AUTH = "paused_auth"
    PAUSED_QUOTA = "paused_quota"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# ------------------------------------------------------------------ closet and outfit


class ClosetItem(_Model):
    """Core closet fields fixed by U1 (Q1). U2 adds the remaining tag fields."""

    id: int = Field(gt=0)
    category: Category
    warmth: int = Field(ge=1, le=5)
    rain_suitable: bool
    formality: int = Field(ge=1, le=5)
    deleted: bool = False

    @property
    def is_coat(self) -> bool:
        return self.category is Category.OUTERWEAR and self.warmth >= 3

    @property
    def is_light_layer(self) -> bool:
        return self.category is Category.OUTERWEAR and self.warmth <= 2

    @property
    def is_rain_layer(self) -> bool:
        return self.category is Category.OUTERWEAR and self.rain_suitable


class Outfit(_Model):
    item_ids: list[int] = Field(min_length=1, max_length=10)
    explanation: str = Field(min_length=1, max_length=1000)


# ------------------------------------------------------------ location and weather


class Freshness(_Model):
    fetched_at: AwareDatetime
    stale: bool = False


class GeoLocation(_Model):
    name: str = Field(min_length=1, max_length=100)
    region: str | None = Field(default=None, max_length=100)
    country: str = Field(min_length=1, max_length=100)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    freshness: Freshness

    @property
    def display_name(self) -> str:
        parts = [self.name, self.region, self.country]
        return ", ".join(p for p in parts if p)


class DailyWeather(_Model):
    day: date
    temp_max_c: float = Field(ge=-90, le=60)
    temp_min_c: float = Field(ge=-90, le=60)
    precipitation_probability: int | None = Field(default=None, ge=0, le=100)
    source: WeatherSource
    typical_reason: TypicalWeatherReason | None = None
    freshness: Freshness

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.temp_min_c > self.temp_max_c:
            raise ValueError("temp_min_c must not exceed temp_max_c")
        if self.source is WeatherSource.HISTORICAL_AVERAGE and self.typical_reason is None:
            raise ValueError("typical_reason is required for historical_average")
        if self.source is WeatherSource.FORECAST and self.typical_reason is not None:
            raise ValueError("typical_reason must be absent for forecast")
        return self


class WeatherNeeds(_Model):
    outerwear_required: bool
    rain_layer_required: bool
    light_layer_only: bool
    outerwear_threshold_c: float
    coat_limit_c: float


class WeatherViolation(_Model):
    code: WeatherViolationCode
    message: str


class WeatherFitResult(_Model):
    violations: list[WeatherViolation] = Field(default_factory=list)
    unmet_needs: list[WeatherNeedKind] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.violations


class DayWeatherNeeds(_Model):
    day: date
    needs: WeatherNeeds


# --------------------------------------------------------------------------- agent


class PlanningContext(BaseModel):
    """Pre-gathered context (AD-1). Units may subclass to add fields."""

    model_config = ConfigDict(extra="forbid")

    today: date
    locations: list[GeoLocation] = Field(default_factory=list)
    weather: list[DailyWeather] = Field(default_factory=list)
    weather_needs: list[DayWeatherNeeds] = Field(default_factory=list)
    closet: list[ClosetItem] = Field(default_factory=list)
    profile_summary: str | None = None
    labels: list[str] = Field(default_factory=list)


class ToolCall(_Model):
    call_id: str = Field(min_length=1, max_length=200)
    name: str = Field(min_length=1, max_length=200)
    raw_arguments: str


class ToolError(_Model):
    code: str
    message: str = Field(max_length=200)


class ToolResult(_Model):
    call_id: str
    ok: bool
    data: dict[str, Any] | list[Any] | None = None
    error: ToolError | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.ok and self.error is not None:
            raise ValueError("ok results carry no error")
        if not self.ok and self.error is None:
            raise ValueError("failed results need an error")
        return self


FALLBACK_PARTIAL_NOTE = "This plan is incomplete because the request needed too many steps."


class AgentResult[T](BaseModel):
    model_config = ConfigDict(frozen=True)

    output: T
    partial: bool = False
    note: str | None = Field(default=None, max_length=500)
    tool_calls: int = Field(ge=0, le=8)
    validation_retry_used: bool = False

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.partial and not self.note:
            raise ValueError("partial results need a note")
        return self


# ---------------------------------------------------------------------------- jobs


class Job(_Model):
    id: int = Field(gt=0)
    type: JobType
    state: JobState
    payload: dict[str, Any]
    failed_attempts: int = Field(ge=0)
    max_attempts: int | None = Field(default=None, gt=0)
    next_attempt_at: AwareDatetime | None = None
    last_error_code: str | None = None
    progress: int = Field(default=0, ge=0, le=100)
    result_ref: str | None = None
    created_at: AwareDatetime
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.next_attempt_at is not None and self.state is not JobState.WAITING_RETRY:
            raise ValueError("next_attempt_at is only set in waiting_retry")
        return self

    @property
    def blocked(self) -> bool:
        return self.state is JobState.WAITING_RETRY and self.next_attempt_at is None


DisplayStatus = Literal["queued", "working", "waiting for AI", "AI paused", "done", "failed"]


def display_status(state: JobState, next_attempt_at: object | None) -> DisplayStatus:
    if state is JobState.QUEUED:
        return "queued"
    if state is JobState.RUNNING:
        return "working"
    if state is JobState.WAITING_RETRY:
        return "waiting for AI" if next_attempt_at is not None else "AI paused"
    if state is JobState.SUCCEEDED:
        return "done"
    return "failed"


class JobStatus(_Model):
    id: int
    type: JobType
    state: JobState
    progress: int
    display_status: DisplayStatus
    last_error_code: str | None = None
    result_ref: str | None = None

    @property
    def final(self) -> bool:
        return self.state in (JobState.SUCCEEDED, JobState.FAILED)

    @classmethod
    def from_job(cls, job: Job) -> JobStatus:
        return cls(
            id=job.id,
            type=job.type,
            state=job.state,
            progress=job.progress,
            display_status=display_status(job.state, job.next_attempt_at),
            last_error_code=job.last_error_code,
            result_ref=job.result_ref,
        )


# ---------------------------------------------------------------- cache and notice


class CacheHit(_Model):
    value: dict[str, Any]
    fetched_at: AwareDatetime
    stale: bool


class PrivacyNotice(_Model):
    version: int = Field(ge=1)
    items_sent: tuple[str, ...]


class NoticeAcknowledgement(_Model):
    version: int = Field(ge=1)
    acknowledged_at: AwareDatetime


# -------------------------------------------------------------------------- health


class HealthStatus(_Model):
    status: Literal["ok", "degraded"]
    database: Literal["ok", "error"]
    llm_configured: bool
    job_runner: Literal["running", "stopped"]
    queued_jobs: int = Field(ge=0)
