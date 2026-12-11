"""Model validation rules (domain-entities.md)."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from pydantic import ValidationError

from closetcast.domain.models import (
    AgentResult,
    Category,
    ClosetItem,
    DailyWeather,
    Freshness,
    Job,
    JobState,
    JobStatus,
    JobType,
    Outfit,
    ToolError,
    ToolResult,
    TypicalWeatherReason,
    WeatherSource,
)
from tests.unit.domain.helpers import FETCHED, item

NOW = datetime(2026, 12, 11, tzinfo=UTC)


def test_item_kinds() -> None:
    coat = item(1, Category.OUTERWEAR, warmth=3)
    light = item(2, Category.OUTERWEAR, warmth=2, rain=True)
    top = item(3, Category.TOP, warmth=5, rain=True)
    assert coat.is_coat and not coat.is_light_layer
    assert light.is_light_layer and light.is_rain_layer and not light.is_coat
    assert not (top.is_coat or top.is_light_layer or top.is_rain_layer)


def test_models_are_frozen_and_strict() -> None:
    coat = item(1)
    with pytest.raises(ValidationError):
        coat.warmth = 3  # type: ignore[misc]  # frozen
    with pytest.raises(ValidationError):
        ClosetItem.model_validate({**coat.model_dump(), "colour": "red"})  # extra forbidden
    with pytest.raises(ValidationError):
        item(0)
    with pytest.raises(ValidationError):
        item(1, warmth=6)


def test_outfit_limits() -> None:
    with pytest.raises(ValidationError):
        Outfit(item_ids=[], explanation="x")
    with pytest.raises(ValidationError):
        Outfit(item_ids=list(range(1, 12)), explanation="x")
    with pytest.raises(ValidationError):
        Outfit(item_ids=[1], explanation="x" * 1001)


def _weather(**overrides: object) -> DailyWeather:
    data: dict[str, object] = {
        "day": date(2026, 12, 12),
        "temp_max_c": 10.0,
        "temp_min_c": 5.0,
        "source": WeatherSource.FORECAST,
        "freshness": FETCHED,
    }
    data.update(overrides)
    return DailyWeather.model_validate(data)


def test_daily_weather_rules() -> None:
    _weather()
    with pytest.raises(ValidationError):
        _weather(temp_min_c=11.0)
    with pytest.raises(ValidationError):
        _weather(source=WeatherSource.HISTORICAL_AVERAGE)
    with pytest.raises(ValidationError):
        _weather(typical_reason=TypicalWeatherReason.FORECAST_UNAVAILABLE)
    with pytest.raises(ValidationError):
        Freshness(fetched_at=datetime(2026, 12, 11))  # naive datetimes rejected


def test_tool_result_requires_error_iff_failed() -> None:
    ToolResult(call_id="a", ok=True, data={})
    ToolResult(call_id="a", ok=False, error=ToolError(code="X", message="m"))
    with pytest.raises(ValidationError):
        ToolResult(call_id="a", ok=False)
    with pytest.raises(ValidationError):
        ToolResult(call_id="a", ok=True, error=ToolError(code="X", message="m"))


def test_agent_result_partial_needs_note() -> None:
    with pytest.raises(ValidationError):
        AgentResult[Outfit](
            output=Outfit(item_ids=[1], explanation="x"), partial=True, tool_calls=8
        )
    with pytest.raises(ValidationError):
        AgentResult[Outfit](output=Outfit(item_ids=[1], explanation="x"), tool_calls=9)


def _job(state: JobState, next_at: datetime | None = None) -> Job:
    return Job(
        id=1,
        type=JobType.TAG_PHOTO,
        state=state,
        payload={},
        failed_attempts=0,
        next_attempt_at=next_at,
        created_at=NOW,
        updated_at=NOW,
    )


def test_job_next_attempt_only_when_waiting() -> None:
    with pytest.raises(ValidationError):
        _job(JobState.QUEUED, NOW)
    assert _job(JobState.WAITING_RETRY).blocked
    assert not _job(JobState.WAITING_RETRY, NOW).blocked


@pytest.mark.parametrize(
    ("state", "next_at", "label", "final"),
    [
        (JobState.QUEUED, None, "queued", False),
        (JobState.RUNNING, None, "working", False),
        (JobState.WAITING_RETRY, NOW, "waiting for AI", False),
        (JobState.WAITING_RETRY, None, "AI paused", False),
        (JobState.SUCCEEDED, None, "done", True),
        (JobState.FAILED, None, "failed", True),
    ],
)
def test_job_status_display(
    state: JobState, next_at: datetime | None, label: str, final: bool
) -> None:
    status = JobStatus.from_job(_job(state, next_at))
    assert status.display_status == label
    assert status.final is final
