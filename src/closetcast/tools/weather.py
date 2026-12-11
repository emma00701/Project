"""Weather: forecast or typical weather, with cache and fallbacks (business-logic-model 4).

Forecasts and archive data come from Open-Meteo. Expired forecasts are never used;
typical weather may fall back to a stale entry less than 1 year past expiry (BR-C3).
``get_weather`` is also exposed to the agent as a read-only tool (``GetWeatherArgs``).
"""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
from collections.abc import Awaitable, Callable
from datetime import date
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from closetcast.db.cache import CacheRepository
from closetcast.domain.clock import Clock
from closetcast.domain.errors import WeatherUnavailableError
from closetcast.domain.models import (
    CacheKind,
    DailyWeather,
    Freshness,
    GeoLocation,
    TypicalWeatherReason,
    WeatherSource,
)
from closetcast.domain.typical_weather import (
    ArchiveDay,
    aggregate_typical,
    check_target_day,
    in_forecast_horizon,
    typical_window_dates,
    weather_label,
)
from closetcast.tools.http import Sleep, UpstreamError, get_json

logger = logging.getLogger(__name__)

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"


class _Values(BaseModel):
    """Cached shape for forecast and typical values."""

    model_config = ConfigDict(extra="forbid")

    temp_max_c: float = Field(ge=-90, le=60)
    temp_min_c: float = Field(ge=-90, le=60)
    precipitation_probability: int | None = Field(default=None, ge=0, le=100)


def location_key(latitude: float, longitude: float, day: date) -> str:
    """BR-C2: coordinates rounded to 2 decimals plus the target date."""
    return f"{latitude:.2f},{longitude:.2f},{day.isoformat()}"


def _daily(payload: Any, *fields: str) -> dict[str, list[Any]]:
    daily = payload.get("daily") if isinstance(payload, dict) else None
    if not isinstance(daily, dict):
        raise UpstreamError("weather", "unexpected payload", retryable=False)
    out: dict[str, list[Any]] = {}
    for name in ("time", *fields):
        column = daily.get(name)
        if not isinstance(column, list):
            raise UpstreamError("weather", "unexpected payload", retryable=False)
        out[name] = column
    if len({len(c) for c in out.values()}) != 1:
        raise UpstreamError("weather", "unexpected payload", retryable=False)
    return out


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


class WeatherService:
    def __init__(
        self, client: httpx.AsyncClient, cache: CacheRepository, sleep: Sleep | None = None
    ) -> None:
        self._client = client
        self._cache = cache
        self._sleep: Sleep = sleep or asyncio.sleep

    # ------------------------------------------------------------------ cache

    def _cached(self, kind: CacheKind, key: str) -> tuple[_Values, Freshness] | None:
        hit = self._cache.get(kind, key)
        if hit is None:
            return None
        try:
            values = _Values.model_validate(hit.value)
        except ValidationError:
            return None  # invalid entries count as missing
        return values, Freshness(fetched_at=hit.fetched_at, stale=hit.stale)

    def _store(self, kind: CacheKind, key: str, values: _Values) -> Freshness:
        self._cache.put(kind, key, values.model_dump())
        cached = self._cached(kind, key)
        assert cached is not None
        return cached[1]

    @staticmethod
    def _weather(
        day: date,
        values: _Values,
        freshness: Freshness,
        reason: TypicalWeatherReason | None,
    ) -> DailyWeather:
        return DailyWeather(
            day=day,
            temp_max_c=values.temp_max_c,
            temp_min_c=min(values.temp_min_c, values.temp_max_c),
            precipitation_probability=values.precipitation_probability,
            source=WeatherSource.FORECAST if reason is None else WeatherSource.HISTORICAL_AVERAGE,
            typical_reason=reason,
            freshness=freshness,
        )

    # ------------------------------------------------------------------ forecast

    async def get_forecast(self, latitude: float, longitude: float, day: date) -> DailyWeather:
        """Fresh cache, else the forecast service. Raises WEATHER_UNAVAILABLE."""
        key = location_key(latitude, longitude, day)
        cached = self._cached(CacheKind.FORECAST, key)  # never stale for forecasts
        if cached is not None:
            return self._weather(day, *cached, reason=None)
        try:
            payload = await get_json(
                self._client,
                "forecast",
                FORECAST_URL,
                {
                    "latitude": round(latitude, 4),
                    "longitude": round(longitude, 4),
                    "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                    "timezone": "auto",
                    "start_date": day.isoformat(),
                    "end_date": day.isoformat(),
                },
                sleep=self._sleep,
            )
            daily = _daily(
                payload,
                "temperature_2m_max",
                "temperature_2m_min",
                "precipitation_probability_max",
            )
            if day.isoformat() not in daily["time"]:
                raise UpstreamError("forecast", "date missing", retryable=False)
            i = daily["time"].index(day.isoformat())
            high = _number(daily["temperature_2m_max"][i])
            low = _number(daily["temperature_2m_min"][i])
            if high is None or low is None:
                raise UpstreamError("forecast", "no temperature data", retryable=False)
            probability = _number(daily["precipitation_probability_max"][i])
            values = _Values(
                temp_max_c=high,
                temp_min_c=low,
                precipitation_probability=None if probability is None else round(probability),
            )
        except (UpstreamError, ValidationError) as exc:
            logger.warning("forecast failed", extra={"reason": getattr(exc, "reason", "invalid")})
            raise WeatherUnavailableError(internal="forecast") from None
        freshness = self._store(CacheKind.FORECAST, key, values)
        return self._weather(day, values, freshness, reason=None)

    # ------------------------------------------------------------------ typical

    async def get_typical_weather(
        self,
        latitude: float,
        longitude: float,
        day: date,
        reason: TypicalWeatherReason,
    ) -> DailyWeather:
        """Fresh cache, else the archive, else stale cache, else WEATHER_UNAVAILABLE."""
        key = location_key(latitude, longitude, day)
        cached = self._cached(CacheKind.HISTORICAL, key)
        if cached is not None and not cached[1].stale:
            return self._weather(day, *cached, reason=reason)
        window = typical_window_dates(day)
        wanted = {d.isoformat() for d in window}
        try:
            payload = await get_json(
                self._client,
                "archive",
                ARCHIVE_URL,
                {
                    "latitude": round(latitude, 4),
                    "longitude": round(longitude, 4),
                    "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
                    "timezone": "auto",
                    "start_date": min(window).isoformat(),
                    "end_date": max(window).isoformat(),
                },
                sleep=self._sleep,
            )
            daily = _daily(payload, "temperature_2m_max", "temperature_2m_min", "precipitation_sum")
            days = [
                ArchiveDay(
                    _number(daily["temperature_2m_max"][i]),
                    _number(daily["temperature_2m_min"][i]),
                    _number(daily["precipitation_sum"][i]),
                )
                for i, t in enumerate(daily["time"])
                if t in wanted
            ]
            typical = aggregate_typical(days)
            if typical is None:
                raise UpstreamError("archive", "no temperature data", retryable=False)
            values = _Values(
                temp_max_c=typical.temp_max_c,
                temp_min_c=typical.temp_min_c,
                precipitation_probability=typical.precipitation_probability,
            )
        except (UpstreamError, ValidationError) as exc:
            logger.warning("archive failed", extra={"reason": getattr(exc, "reason", "invalid")})
            if cached is not None:
                return self._weather(day, *cached, reason=reason)  # stale (BR-C3)
            raise WeatherUnavailableError(internal="archive") from None
        freshness = self._store(CacheKind.HISTORICAL, key, values)
        return self._weather(day, values, freshness, reason=reason)

    # ------------------------------------------------------------------ combined

    async def get_weather(self, location: GeoLocation, day: date, today: date) -> DailyWeather:
        """Forecast within 16 days, otherwise (or when it fails) typical weather."""
        return await self.weather_at(location.latitude, location.longitude, day, today)

    async def weather_at(
        self, latitude: float, longitude: float, day: date, today: date
    ) -> DailyWeather:
        check_target_day(day, today)
        if in_forecast_horizon(day, today):
            try:
                return await self.get_forecast(latitude, longitude, day)
            except WeatherUnavailableError:
                reason = TypicalWeatherReason.FORECAST_UNAVAILABLE
        else:
            reason = TypicalWeatherReason.BEYOND_FORECAST_HORIZON
        return await self.get_typical_weather(latitude, longitude, day, reason)


# ---------------------------------------------------------------------- agent tool


class GetWeatherArgs(BaseModel):
    """Arguments the agent may pass to ``get_weather`` (strict; unknown fields rejected)."""

    model_config = ConfigDict(extra="forbid")

    latitude: float = Field(ge=-90, le=90, description="Latitude from the planning context")
    longitude: float = Field(ge=-180, le=180, description="Longitude from the planning context")
    date: dt.date = Field(description="Day to check, YYYY-MM-DD, today or later")


class WeatherToolResult(BaseModel):
    weather: DailyWeather
    label: str


GET_WEATHER_DESCRIPTION = (
    "Get the forecast (within 16 days) or typical weather for one day at a location "
    "from the planning context. Read-only."
)


def make_weather_tool(
    service: WeatherService, clock: Clock
) -> Callable[[GetWeatherArgs], Awaitable[WeatherToolResult]]:
    async def get_weather_tool(args: GetWeatherArgs) -> WeatherToolResult:
        weather = await service.weather_at(args.latitude, args.longitude, args.date, clock.today())
        return WeatherToolResult(weather=weather, label=weather_label(weather))

    return get_weather_tool
