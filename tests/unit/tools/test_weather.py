"""Weather resolution: forecast, typical fallback, stale cache (business-logic-model 4)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import httpx
import pytest
import respx

from closetcast.agent.tools_registry import ToolRegistry
from closetcast.db.cache import CacheRepository
from closetcast.domain.errors import ValidationFailedError, WeatherUnavailableError
from closetcast.domain.models import (
    Freshness,
    GeoLocation,
    ToolCall,
    TypicalWeatherReason,
    WeatherSource,
)
from closetcast.tools.weather import (
    ARCHIVE_URL,
    FORECAST_URL,
    GET_WEATHER_DESCRIPTION,
    GetWeatherArgs,
    WeatherService,
    make_weather_tool,
)
from tests.support.fixed import FixedClock
from tests.unit.tools.conftest import SleepRecorder

TODAY = date(2026, 12, 11)
SOON = date(2026, 12, 13)
FAR = date(2027, 3, 1)


@pytest.fixture
def location(clock: FixedClock) -> GeoLocation:
    return GeoLocation(
        name="Ithaca",
        region="New York",
        country="United States",
        latitude=42.44,
        longitude=-76.5,
        freshness=Freshness(fetched_at=clock.now()),
    )


@pytest.fixture
def service(
    client: httpx.AsyncClient, cache: CacheRepository, sleep: SleepRecorder
) -> WeatherService:
    return WeatherService(client, cache, sleep)


def forecast_body(day: date, high: Any = 8.4, low: Any = -1.2, rain: Any = 70) -> dict[str, Any]:
    return {
        "daily": {
            "time": [day.isoformat()],
            "temperature_2m_max": [high],
            "temperature_2m_min": [low],
            "precipitation_probability_max": [rain],
        }
    }


def archive_body(day: date, high: float = 5.0, low: float = -3.0) -> dict[str, Any]:
    start = date(day.year - 5, day.month, day.day) - timedelta(days=3)
    days = [start + timedelta(days=i) for i in range(5 * 366 + 7)]
    return {
        "daily": {
            "time": [d.isoformat() for d in days],
            "temperature_2m_max": [high] * len(days),
            "temperature_2m_min": [low] * len(days),
            "precipitation_sum": [2.0 if i % 2 else 0.0 for i in range(len(days))],
        }
    }


@respx.mock
async def test_forecast_within_horizon_and_cached(
    service: WeatherService, location: GeoLocation
) -> None:
    route = respx.get(FORECAST_URL).mock(return_value=httpx.Response(200, json=forecast_body(SOON)))
    w = await service.get_weather(location, SOON, TODAY)
    assert w.source is WeatherSource.FORECAST and w.typical_reason is None
    assert (w.temp_max_c, w.temp_min_c, w.precipitation_probability) == (8.4, -1.2, 70)
    params = route.calls[0].request.url.params
    assert params["start_date"] == params["end_date"] == "2026-12-13"
    again = await service.get_weather(location, SOON, TODAY)
    assert route.call_count == 1 and again == w


@respx.mock
async def test_forecast_failure_falls_back_to_typical(
    service: WeatherService, location: GeoLocation
) -> None:
    respx.get(FORECAST_URL).mock(return_value=httpx.Response(500))
    archive = respx.get(ARCHIVE_URL).mock(return_value=httpx.Response(200, json=archive_body(SOON)))
    w = await service.get_weather(location, SOON, TODAY)
    assert w.source is WeatherSource.HISTORICAL_AVERAGE
    assert w.typical_reason is TypicalWeatherReason.FORECAST_UNAVAILABLE
    assert (w.temp_max_c, w.temp_min_c) == (5.0, -3.0)
    assert w.precipitation_probability is not None and 40 <= w.precipitation_probability <= 60
    params = archive.calls[0].request.url.params
    assert params["start_date"] == "2021-12-10" and params["end_date"] == "2025-12-16"


@respx.mock
async def test_missing_forecast_values_fall_back(
    service: WeatherService, location: GeoLocation
) -> None:
    respx.get(FORECAST_URL).mock(
        return_value=httpx.Response(200, json=forecast_body(SOON, high=None))
    )
    respx.get(ARCHIVE_URL).mock(return_value=httpx.Response(200, json=archive_body(SOON)))
    w = await service.get_weather(location, SOON, TODAY)
    assert w.typical_reason is TypicalWeatherReason.FORECAST_UNAVAILABLE


@respx.mock
async def test_beyond_horizon_uses_typical_without_forecast_call(
    service: WeatherService, location: GeoLocation
) -> None:
    forecast = respx.get(FORECAST_URL)
    respx.get(ARCHIVE_URL).mock(return_value=httpx.Response(200, json=archive_body(FAR)))
    w = await service.get_weather(location, FAR, TODAY)
    assert w.typical_reason is TypicalWeatherReason.BEYOND_FORECAST_HORIZON
    assert forecast.call_count == 0


@respx.mock
async def test_stale_typical_when_archive_fails(
    service: WeatherService, location: GeoLocation, clock: FixedClock
) -> None:
    archive = respx.get(ARCHIVE_URL)
    archive.mock(return_value=httpx.Response(200, json=archive_body(FAR)))
    await service.get_weather(location, FAR, TODAY)
    clock.advance(timedelta(days=31).total_seconds())
    archive.mock(return_value=httpx.Response(503))
    w = await service.get_weather(location, FAR, TODAY)
    assert w.freshness.stale and w.temp_max_c == 5.0


@respx.mock
async def test_unavailable_without_cache(service: WeatherService, location: GeoLocation) -> None:
    respx.get(FORECAST_URL).mock(return_value=httpx.Response(500))
    respx.get(ARCHIVE_URL).mock(return_value=httpx.Response(500))
    with pytest.raises(WeatherUnavailableError):
        await service.get_weather(location, SOON, TODAY)


@respx.mock
async def test_expired_forecast_is_never_used(
    service: WeatherService, location: GeoLocation, clock: FixedClock
) -> None:
    respx.get(FORECAST_URL).mock(return_value=httpx.Response(200, json=forecast_body(SOON)))
    await service.get_weather(location, SOON, TODAY)
    clock.advance(4 * 3600)
    respx.get(FORECAST_URL).mock(return_value=httpx.Response(500))
    respx.get(ARCHIVE_URL).mock(return_value=httpx.Response(500))
    with pytest.raises(WeatherUnavailableError):
        await service.get_weather(location, SOON, TODAY)


async def test_past_dates_rejected(service: WeatherService, location: GeoLocation) -> None:
    with pytest.raises(ValidationFailedError):
        await service.get_weather(location, TODAY - timedelta(days=1), TODAY)


@respx.mock
async def test_weather_tool_through_registry(service: WeatherService) -> None:
    respx.get(FORECAST_URL).mock(return_value=httpx.Response(200, json=forecast_body(SOON)))
    registry = ToolRegistry()
    clock = FixedClock()
    registry.register(
        "get_weather", GetWeatherArgs, make_weather_tool(service, clock), GET_WEATHER_DESCRIPTION
    )
    call = ToolCall(
        call_id="c",
        name="get_weather",
        raw_arguments='{"latitude": 42.44, "longitude": -76.5, "date": "2026-12-13"}',
    )
    result = await registry.execute(call, {"get_weather"})
    assert result.ok and isinstance(result.data, dict)
    assert result.data["label"] == "Forecast"
    bad = ToolCall(
        call_id="d",
        name="get_weather",
        raw_arguments='{"latitude": 420, "longitude": 0, "date": "2026-12-13"}',
    )
    rejected = await registry.execute(bad, {"get_weather"})
    assert rejected.error is not None and rejected.error.code == "INVALID_TOOL_ARGUMENTS"
    past = ToolCall(
        call_id="e",
        name="get_weather",
        raw_arguments='{"latitude": 1, "longitude": 1, "date": "2020-01-01"}',
    )
    past_result = await registry.execute(past, {"get_weather"})
    assert past_result.error is not None and past_result.error.code == "VALIDATION_ERROR"
