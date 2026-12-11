"""Serialization round trips for every shared model (PBT-02)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel

from closetcast.domain.models import (
    AgentResult,
    CacheHit,
    ClosetItem,
    DailyWeather,
    DayWeatherNeeds,
    Freshness,
    GeoLocation,
    HealthStatus,
    Job,
    JobState,
    JobStatus,
    JobType,
    NoticeAcknowledgement,
    Outfit,
    PlanningContext,
    TemperatureSensitivity,
    ToolCall,
    ToolError,
    ToolResult,
    WeatherFitResult,
)
from closetcast.domain.weather_rules import check_weather_fit, weather_needs
from tests.strategies.domain import (
    aware_datetimes,
    closet_items,
    closets,
    daily_weathers,
    dates,
    freshness,
    geo_locations,
    sensitivities,
)

short_text = st.text(min_size=1, max_size=40)
json_values = st.recursive(
    st.none() | st.booleans() | st.integers(-1000, 1000) | st.text(max_size=20),
    lambda inner: (
        st.lists(inner, max_size=3) | st.dictionaries(st.text(max_size=5), inner, max_size=3)
    ),
    max_leaves=10,
)
json_objects = st.dictionaries(st.text(max_size=10), json_values, max_size=4)


def assert_round_trip(model: BaseModel) -> None:
    assert type(model).model_validate_json(model.model_dump_json()) == model


@st.composite
def outfits(draw: st.DrawFn) -> Outfit:
    return Outfit(
        item_ids=draw(st.lists(st.integers(1, 1000), min_size=1, max_size=10)),
        explanation=draw(st.text(min_size=1, max_size=200)),
    )


@st.composite
def jobs(draw: st.DrawFn) -> Job:
    state = draw(st.sampled_from(list(JobState)))
    next_at = (
        draw(st.one_of(st.none(), aware_datetimes)) if state is JobState.WAITING_RETRY else None
    )
    created: datetime = draw(aware_datetimes)
    return Job(
        id=draw(st.integers(1, 10**6)),
        type=draw(st.sampled_from(list(JobType))),
        state=state,
        payload=draw(json_objects),
        failed_attempts=draw(st.integers(0, 50)),
        max_attempts=draw(st.one_of(st.none(), st.integers(1, 5))),
        next_attempt_at=next_at,
        last_error_code=draw(st.one_of(st.none(), st.just("LLM_UNAVAILABLE"))),
        progress=draw(st.integers(0, 100)),
        result_ref=draw(st.one_of(st.none(), short_text)),
        created_at=created,
        updated_at=created,
    )


@st.composite
def tool_results(draw: st.DrawFn) -> ToolResult:
    if draw(st.booleans()):
        return ToolResult(call_id=draw(short_text), ok=True, data=draw(json_objects))
    error = ToolError(code=draw(st.just("WEATHER_UNAVAILABLE")), message=draw(short_text))
    return ToolResult(call_id=draw(short_text), ok=False, error=error)


@st.composite
def fit_results(draw: st.DrawFn) -> WeatherFitResult:
    closet = draw(closets(min_size=1, max_size=8))
    chosen = draw(st.lists(st.sampled_from([i.id for i in closet]), min_size=1, max_size=5))
    return check_weather_fit(
        Outfit(item_ids=chosen, explanation="x"),
        closet,
        draw(daily_weathers()),
        draw(sensitivities),
    )


@st.composite
def planning_contexts(draw: st.DrawFn) -> PlanningContext:
    weather = draw(st.lists(daily_weathers(), max_size=3))
    sensitivity: TemperatureSensitivity = draw(sensitivities)
    return PlanningContext(
        today=draw(dates),
        locations=draw(st.lists(geo_locations(), max_size=2)),
        weather=weather,
        weather_needs=[
            DayWeatherNeeds(day=w.day, needs=weather_needs(w, sensitivity)) for w in weather
        ],
        closet=draw(closets(max_size=5)),
        profile_summary=draw(st.one_of(st.none(), short_text)),
        labels=draw(st.lists(short_text, max_size=3)),
    )


models: st.SearchStrategy[Any] = st.one_of(
    closet_items(),
    outfits(),
    freshness(),
    geo_locations(),
    daily_weathers(),
    fit_results(),
    planning_contexts(),
    st.builds(ToolCall, call_id=short_text, name=short_text, raw_arguments=st.text(max_size=50)),
    tool_results(),
    jobs(),
    jobs().map(JobStatus.from_job),
    st.builds(CacheHit, value=json_objects, fetched_at=aware_datetimes, stale=st.booleans()),
    st.builds(NoticeAcknowledgement, version=st.integers(1, 9), acknowledged_at=aware_datetimes),
    st.builds(
        HealthStatus,
        status=st.sampled_from(["ok", "degraded"]),
        database=st.sampled_from(["ok", "error"]),
        llm_configured=st.booleans(),
        job_runner=st.sampled_from(["running", "stopped"]),
        queued_jobs=st.integers(0, 100),
    ),
)


@given(model=models)
def test_every_shared_model_round_trips(model: BaseModel) -> None:
    assert_round_trip(model)


@given(outfit=outfits(), calls=st.integers(0, 8), partial=st.booleans())
def test_agent_result_round_trip(outfit: Outfit, calls: int, partial: bool) -> None:
    result = AgentResult[Outfit](
        output=outfit, tool_calls=calls, partial=partial, note="n" if partial else None
    )
    assert AgentResult[Outfit].model_validate_json(result.model_dump_json()) == result


@given(item=closet_items(), weather=daily_weathers(), location=geo_locations())
def test_core_models_round_trip(
    item: ClosetItem, weather: DailyWeather, location: GeoLocation
) -> None:
    for model in (item, weather, location, Freshness(fetched_at=weather.freshness.fetched_at)):
        assert_round_trip(model)
