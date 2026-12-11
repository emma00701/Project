"""Forecast-or-typical weather rules (BR-F; D5; Q11, Q12, CQ6). Pure functions."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from closetcast.domain.errors import FieldProblem, ValidationFailedError
from closetcast.domain.models import DailyWeather, TypicalWeatherReason, WeatherSource

FORECAST_HORIZON_DAYS = 16  # today through today + 15 (BR-F3)
TYPICAL_YEARS = 5
WINDOW_HALF_WIDTH_DAYS = 3
RAIN_DAY_MM = 1.0


def check_target_day(day: date, today: date) -> None:
    """Dates before today are rejected (BR-F2)."""
    if day < today:
        raise ValidationFailedError(
            fields=[FieldProblem(field="date", problem="must be today or later")]
        )


def in_forecast_horizon(day: date, today: date) -> bool:
    return today <= day <= today + timedelta(days=FORECAST_HORIZON_DAYS - 1)


def _same_date_in_year(day: date, year: int) -> date:
    try:
        return day.replace(year=year)
    except ValueError:  # 29 February in a non-leap year
        return date(year, 2, 28)


def typical_window_dates(day: date) -> list[date]:
    """Days from 3 before to 3 after the same date in each of the 5 previous years (BR-F5)."""
    dates: list[date] = []
    for year in range(day.year - TYPICAL_YEARS, day.year):
        center = _same_date_in_year(day, year)
        dates.extend(
            center + timedelta(days=offset)
            for offset in range(-WINDOW_HALF_WIDTH_DAYS, WINDOW_HALF_WIDTH_DAYS + 1)
        )
    return dates


@dataclass(frozen=True)
class ArchiveDay:
    temp_max_c: float | None
    temp_min_c: float | None
    precipitation_mm: float | None


@dataclass(frozen=True)
class TypicalValues:
    temp_max_c: float
    temp_min_c: float
    precipitation_probability: int | None


def aggregate_typical(days: Sequence[ArchiveDay]) -> TypicalValues | None:
    """Means of daily max and min; rain probability = % of days with >= 1 mm (BR-F6).

    Days with missing data are skipped. Returns None if no day has temperature data.
    """
    temps = [
        (d.temp_max_c, d.temp_min_c)
        for d in days
        if d.temp_max_c is not None and d.temp_min_c is not None
    ]
    if not temps:
        return None
    high = round(sum(t[0] for t in temps) / len(temps), 1)
    low = round(sum(t[1] for t in temps) / len(temps), 1)
    low = min(low, high)  # guards against inconsistent upstream rows
    rain = [d.precipitation_mm for d in days if d.precipitation_mm is not None]
    probability = (
        round(100 * sum(1 for mm in rain if mm >= RAIN_DAY_MM) / len(rain)) if rain else None
    )
    return TypicalValues(temp_max_c=high, temp_min_c=low, precipitation_probability=probability)


def weather_label(weather: DailyWeather) -> str:
    """User-facing source label (BR-F8), with the stale-data suffix (CQ4)."""
    if weather.source is WeatherSource.FORECAST:
        label = "Forecast"
    elif weather.typical_reason is TypicalWeatherReason.BEYOND_FORECAST_HORIZON:
        label = "Typical weather: the date is more than 16 days away"
    else:
        label = "Typical weather: the forecast is unavailable right now"
    if weather.freshness.stale:
        fetched = weather.freshness.fetched_at
        label += f" (cached data from {fetched.day} {fetched:%b %Y}; may be outdated)"
    return label
