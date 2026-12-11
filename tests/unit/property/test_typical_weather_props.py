"""Typical-weather properties (PBT-03)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from closetcast.domain.models import DailyWeather, TypicalWeatherReason, WeatherSource
from closetcast.domain.typical_weather import (
    FORECAST_HORIZON_DAYS,
    ArchiveDay,
    aggregate_typical,
    in_forecast_horizon,
    typical_window_dates,
    weather_label,
)
from tests.strategies.domain import dates, today_and_day

maybe_temp = st.one_of(st.none(), st.integers(-300, 450).map(lambda t: t / 10))
archive_days = st.builds(
    ArchiveDay,
    temp_max_c=maybe_temp,
    temp_min_c=maybe_temp,
    precipitation_mm=st.one_of(st.none(), st.floats(0, 200, allow_nan=False)),
)


@given(day=dates)
def test_window_shape(day: date) -> None:
    window = typical_window_dates(day)
    assert len(window) == 35
    assert {d.year for d in window} >= set(range(day.year - 5, day.year - 1))
    assert all(d < day for d in window)


@given(pair=today_and_day())
def test_horizon_is_16_days(pair: tuple[date, date]) -> None:
    today, day = pair
    expected = (day - today) < timedelta(days=FORECAST_HORIZON_DAYS)
    assert in_forecast_horizon(day, today) is expected


@given(days=st.lists(archive_days, max_size=40))
def test_aggregate_bounds(days: list[ArchiveDay]) -> None:
    values = aggregate_typical(days)
    complete = [d for d in days if d.temp_max_c is not None and d.temp_min_c is not None]
    if not complete:
        assert values is None
        return
    assert values is not None
    assert values.temp_min_c <= values.temp_max_c
    highs = [d.temp_max_c for d in complete]
    assert min(highs) - 0.05 <= values.temp_max_c <= max(highs) + 0.05  # type: ignore[type-var,operator]
    rain_days = [d for d in days if d.precipitation_mm is not None]
    if rain_days:
        assert values.precipitation_probability is not None
        assert 0 <= values.precipitation_probability <= 100
    else:
        assert values.precipitation_probability is None


@given(
    source=st.sampled_from(list(WeatherSource)),
    reason=st.one_of(st.none(), st.sampled_from(list(TypicalWeatherReason))),
    low=st.integers(-300, 450),
    high=st.integers(-300, 450),
)
def test_source_reason_invariant(
    source: WeatherSource, reason: TypicalWeatherReason | None, low: int, high: int
) -> None:
    """A reason is present exactly for typical weather, and min <= max (BR-F8)."""
    valid = (reason is not None) == (source is WeatherSource.HISTORICAL_AVERAGE) and low <= high
    data = {
        "day": date(2027, 1, 1),
        "temp_min_c": low / 10,
        "temp_max_c": high / 10,
        "source": source,
        "typical_reason": reason,
        "freshness": {"fetched_at": "2026-12-11T00:00:00Z"},
    }
    if valid:
        weather = DailyWeather.model_validate(data)
        assert weather_label(weather).startswith("Forecast" if reason is None else "Typical")
    else:
        with pytest.raises(ValidationError):
            DailyWeather.model_validate(data)
