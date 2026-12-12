"""Shared domain models (domain-entities.md). Shared contract: additive changes only."""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Annotated, Any, Literal, NamedTuple, Self

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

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


# U2: closet, profile and gaps


class Color(StrEnum):
    """Fixed order, also used to break ties."""

    BLACK = "black"
    WHITE = "white"
    GREY = "grey"
    NAVY = "navy"
    BLUE = "blue"
    LIGHT_BLUE = "light_blue"
    GREEN = "green"
    OLIVE = "olive"
    RED = "red"
    BURGUNDY = "burgundy"
    PINK = "pink"
    PURPLE = "purple"
    YELLOW = "yellow"
    ORANGE = "orange"
    BROWN = "brown"
    BEIGE = "beige"


NEUTRAL_COLORS = frozenset(
    {Color.BLACK, Color.WHITE, Color.GREY, Color.NAVY, Color.BROWN, Color.BEIGE}
)


class Pattern(StrEnum):
    SOLID = "solid"
    STRIPED = "striped"
    CHECKED = "checked"
    FLORAL = "floral"
    GRAPHIC = "graphic"
    OTHER = "other"


class Season(StrEnum):
    SPRING = "spring"
    SUMMER = "summer"
    FALL = "fall"
    WINTER = "winter"


class StyleTag(StrEnum):
    CASUAL = "casual"
    SMART_CASUAL = "smart_casual"
    BUSINESS = "business"
    SPORTY = "sporty"
    STREETWEAR = "streetwear"
    MINIMALIST = "minimalist"
    CLASSIC = "classic"
    BOHO = "boho"


class PhotoStatus(StrEnum):
    PENDING = "pending"
    TAGGED = "tagged"
    NOT_CLOTHING = "not_clothing"
    FAILED = "failed"


class ItemSource(StrEnum):
    PHOTO = "photo"
    MANUAL = "manual"


class ChangeAction(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    DELETED = "deleted"


class ChangeActor(StrEnum):
    AI = "ai"
    USER = "user"


class RatingValue(StrEnum):
    UP = "up"
    DOWN = "down"


class GapType(StrEnum):
    """Declaration order is the priority order of BR-M2."""

    MISSING_CATEGORY = "missing_category"
    WEATHER = "weather"
    FORMALITY = "formality"


class GapItem(StrEnum):
    TOP = "top"
    BOTTOM = "bottom"
    SHOES = "shoes"
    OUTERWEAR = "outerwear"
    LIGHT_LAYER = "light_layer"
    RAIN_LAYER = "rain_layer"
    LIGHT_RAIN_LAYER = "light_rain_layer"
    FORMAL_OUTFIT = "formal_outfit"


class PlanKind(StrEnum):
    DAILY = "daily"
    OCCASION = "occasion"
    TRIP = "trip"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def _in_order[E: StrEnum](values: tuple[E, ...]) -> tuple[E, ...]:
    """A set of enum values in one fixed order, so equal sets compare and store equally."""
    if not values:
        return ()
    order = list(type(values[0]))
    return tuple(sorted(set(values), key=order.index))


# Sets of enum values. Stored as tuples, because the AI's output schema has no "unique" rule.
CategorySet = Annotated[tuple[Category, ...], AfterValidator(_in_order)]
ColorSet = Annotated[tuple[Color, ...], AfterValidator(_in_order)]
SeasonSet = Annotated[tuple[Season, ...], AfterValidator(_in_order)]
StyleSet = Annotated[tuple[StyleTag, ...], AfterValidator(_in_order)]

MAX_SUBCATEGORY = 40
_SUBCATEGORY_EXTRA = " -'&/"


def _clean_subcategory(value: str | None) -> str | None:
    """BR-I2: trim and collapse spaces; blank means absent; limited characters."""
    if value is None:
        return None
    text = " ".join(value.replace("\u2019", "'").split())
    if not text:
        return None
    if len(text) > MAX_SUBCATEGORY:
        raise ValueError(f"use at most {MAX_SUBCATEGORY} characters")
    if not all(ch.isalnum() or ch in _SUBCATEGORY_EXTRA for ch in text):
        raise ValueError("use only letters, digits, spaces and - ' & /")
    return text


Subcategory = Annotated[str | None, AfterValidator(_clean_subcategory)]


def _describe(
    category: Category,
    subcategory: str | None,
    primary: Color | None,
    secondary: Color | None,
    pattern: Pattern | None,
) -> str:
    """BR-I6, for example "navy solid rain jacket"."""
    parts: list[str] = []
    if primary is not None:
        parts.append(primary.value.replace("_", " "))
    if secondary is not None:
        parts.append(f"and {secondary.value.replace('_', ' ')}")
    if pattern is not None:
        parts.append("patterned" if pattern is Pattern.OTHER else pattern.value)
    parts.append(subcategory or category.value)
    return " ".join(parts)


# ------------------------------------------------------------------ closet and outfit


class ItemTags(_Model):
    """The editable fields of an item. AI answers, manual items and edits all use this."""

    category: Category
    subcategory: Subcategory = Field(
        default=None,
        description="Short garment name such as 't-shirt' or 'rain jacket', at most "
        "40 characters; letters, digits, spaces, hyphens, apostrophes, & and / only",
    )
    primary_color: Color
    secondary_color: Color | None = None
    pattern: Pattern
    formality: int = Field(
        ge=1,
        le=5,
        description="1 very casual, 2 casual, 3 smart casual, 4 business or cocktail, 5 formal",
    )
    warmth: int = Field(
        ge=1, le=5, description="1 very light, 2 light, 3 medium, 4 warm, 5 very warm"
    )
    seasons: Annotated[tuple[Season, ...], Field(min_length=1), AfterValidator(_in_order)]
    rain_suitable: bool

    @field_validator("secondary_color")
    @classmethod
    def _different_colors(cls, value: Color | None, info: ValidationInfo) -> Color | None:
        return None if value == info.data.get("primary_color") else value

    @property
    def description(self) -> str:
        return _describe(
            self.category,
            self.subcategory,
            self.primary_color,
            self.secondary_color,
            self.pattern,
        )


class ClosetItem(_Model):
    """Core closet fields fixed by U1 (Q1). U2 added the remaining tag fields.

    The added fields are optional here so U1 code stays valid. Every stored item has the
    required ones, because items are only created from ``ItemTags``.
    """

    id: int = Field(gt=0)
    category: Category
    warmth: int = Field(ge=1, le=5)
    rain_suitable: bool
    formality: int = Field(ge=1, le=5)
    deleted: bool = False
    subcategory: Subcategory = None
    primary_color: Color | None = None
    secondary_color: Color | None = None
    pattern: Pattern | None = None
    seasons: SeasonSet = ()
    photo_ref: str | None = None
    source: ItemSource = ItemSource.MANUAL
    reviewed: bool = True
    created_at: AwareDatetime | None = None
    updated_at: AwareDatetime | None = None

    @property
    def description(self) -> str:
        return _describe(
            self.category,
            self.subcategory,
            self.primary_color,
            self.secondary_color,
            self.pattern,
        )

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


# ------------------------------------------------------------- U2: photos and tagging

BatchId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]


class TaggingResult(_Model):
    """The AI's answer for one photo. ``tags`` is present exactly for clothing."""

    is_clothing: bool
    tags: ItemTags | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.is_clothing != (self.tags is not None):
            raise ValueError("tags are required exactly when is_clothing is true")
        return self


class PhotoUpload(_Model):
    id: int = Field(gt=0)
    batch_id: BatchId
    position: int = Field(ge=1, le=20)
    photo_ref: str | None = None
    status: PhotoStatus = PhotoStatus.PENDING
    job_id: int | None = None  # None only between saving the photo and enqueuing its job
    item_id: int | None = None
    error_code: str | None = None
    dismissed: bool = False
    created_at: AwareDatetime

    @model_validator(mode="after")
    def _check(self) -> Self:
        if (self.item_id is not None) != (self.status is PhotoStatus.TAGGED):
            raise ValueError("item_id is set exactly when tagged")
        if (self.error_code is not None) != (self.status is PhotoStatus.FAILED):
            raise ValueError("error_code is set exactly when failed")
        return self


class RejectedFile(_Model):
    """``file_name`` is shown once in the response; it is never stored or logged."""

    position: int = Field(ge=1, le=20)
    file_name: str | None = None
    code: str


class UploadBatch(_Model):
    batch_id: BatchId
    ready: bool
    rejected: tuple[RejectedFile, ...] = ()
    created_at: AwareDatetime


class BatchUploadResult(_Model):
    batch_id: BatchId
    repeated: bool = False
    accepted: tuple[int, ...] = ()
    rejected: tuple[RejectedFile, ...] = ()


class PhotoTile(_Model):
    photo_id: int
    status: PhotoStatus
    display_status: str
    error_code: str | None = None
    item_id: int | None = None
    item_description: str | None = None
    can_retry: bool = False


class BatchStatus(_Model):
    batch_id: BatchId
    tiles: tuple[PhotoTile, ...]
    rejected: tuple[RejectedFile, ...] = ()
    finished: bool


class ItemChange(_Model):
    """One change-log entry (FR-1.8)."""

    id: int = Field(gt=0)
    item_id: int = Field(gt=0)
    action: ChangeAction
    actor: ChangeActor
    at: AwareDatetime
    before: ItemTags | None = None
    after: ItemTags | None = None


Level = Annotated[int, Field(ge=1, le=5)]


class ClosetFilters(_Model):
    """BR-Q1. An empty or absent filter sets no limit."""

    categories: CategorySet = ()
    colors: ColorSet = Field(default=(), description="Matches primary or secondary color")
    seasons: SeasonSet = ()
    formality_min: Level | None = None
    formality_max: Level | None = None
    warmth_min: Level | None = None
    warmth_max: Level | None = None
    rain_suitable: bool | None = Field(
        default=None, description="true keeps only rain-suitable items; otherwise no limit"
    )

    @model_validator(mode="after")
    def _check(self) -> Self:
        for name in ("formality", "warmth"):
            low, high = getattr(self, f"{name}_min"), getattr(self, f"{name}_max")
            if low is not None and high is not None and low > high:
                raise ValueError(f"the lowest {name} must not be above the highest")
        return self


# ------------------------------------------------- U2: profile, ratings and preferences


class _ProfileFields(_Model):
    styles: StyleSet = ()
    avoid_colors: ColorSet = ()
    comfort_rules: Annotated[str, Field(max_length=500), AfterValidator(str.strip)] = ""
    sensitivity: TemperatureSensitivity = TemperatureSensitivity.NORMAL
    unit: TemperatureUnit = TemperatureUnit.FAHRENHEIT


class ProfileInput(_ProfileFields):
    """What the profile form sends. The city is looked up before it is saved."""

    home_city: str = Field(min_length=1, max_length=100)


class StyleProfile(_ProfileFields):
    home_city: GeoLocation | None = None
    home_city_input: str | None = Field(default=None, max_length=100)

    @property
    def complete(self) -> bool:
        return self.home_city is not None


def _sorted_unique(ids: tuple[int, ...]) -> tuple[int, ...]:
    return tuple(sorted(set(ids)))


ItemId = Annotated[int, Field(gt=0, le=2**62)]
OutfitKey = Annotated[
    tuple[ItemId, ...], Field(min_length=1, max_length=10), AfterValidator(_sorted_unique)
]


def _blank_is_none(value: str | None) -> str | None:
    return (value.strip() or None) if value is not None else None


class RatingInput(_Model):
    item_ids: OutfitKey
    value: RatingValue
    comment: Annotated[str | None, Field(max_length=2000), AfterValidator(_blank_is_none)] = None


class Rating(_Model):
    outfit_key: OutfitKey
    value: RatingValue
    comment: str | None = Field(default=None, max_length=2000)
    rated_at: AwareDatetime


class ItemPair(NamedTuple):
    """Two different item IDs, smaller first."""

    low: int
    high: int


class RatedComment(_Model):
    value: RatingValue
    comment: str = Field(max_length=300)
    outfit: tuple[str, ...]
    rated_on: date


class DislikedPair(_Model):
    item_ids: tuple[int, int]
    descriptions: tuple[str, str]


class StyleProfileView(_ProfileFields):
    """What the agent sees (BR-Y). The city has no coordinates."""

    home_city: str | None = None
    recent_comments: tuple[RatedComment, ...] = Field(default=(), max_length=10)
    disliked_pairs: tuple[DislikedPair, ...] = Field(default=(), max_length=20)


class ClosetItemSummary(_Model):
    id: int
    description: str
    category: Category
    warmth: int
    formality: int
    rain_suitable: bool
    seasons: SeasonSet
    recently_worn: bool
    avoided_color: bool


class ClosetSearchResult(_Model):
    items: tuple[ClosetItemSummary, ...]
    disliked_pairs: tuple[tuple[int, int], ...] = ()
    omitted: int = Field(default=0, ge=0)


# ------------------------------------------------------------------------- U2: gaps


class PlanRef(_Model):
    kind: PlanKind
    id: int = Field(gt=0)
    label: str = Field(min_length=1, max_length=100)


class DayNeeds(_Model):
    """What one day of a plan requires, whether or not it is owned (BR-P2)."""

    plan: PlanRef
    day: date
    weather: WeatherNeedKind | None = None
    formality: Level | None = None


class PlanDay(_Model):
    plan: PlanRef
    day: date


class Gap(_Model):
    type: GapType
    item: GapItem
    formality: Level | None = None
    covers: tuple[PlanDay, ...] = Field(min_length=1)


class GapSuggestion(_Model):
    gap: Gap
    title: str
    attributes: tuple[str, ...]
    reason: str
    covers_text: str
    search_url: str


# -------------------------------------------------------------------------- health


class HealthStatus(_Model):
    status: Literal["ok", "degraded"]
    database: Literal["ok", "error"]
    llm_configured: bool
    job_runner: Literal["running", "stopped"]
    queued_jobs: int = Field(ge=0)
