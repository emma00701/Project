"""Forecast-or-typical examples (BR-F; D5)."""

from __future__ import annotations

from datetime import date

import pytest

from closetcast.domain.errors import ValidationFailedError
from closetcast.domain.models import TypicalWeatherReason
from closetcast.domain.typical_weather import (
    ArchiveDay,
    aggregate_typical,
    check_target_day,
    in_forecast_horizon,
    typical_window_dates,
    weather_label,
)
from tests.unit.domain.helpers import day

TODAY = date(2026, 12, 11)


def test_past_dates_are_rejected() -> None:
    with pytest.raises(ValidationFailedError) as exc:
        check_target_day(date(2026, 12, 10), TODAY)
    assert exc.value.fields[0].field == "date"
    check_target_day(TODAY, TODAY)


@pytest.mark.parametrize(("offset", "inside"), [(0, True), (15, True), (16, False)])
def test_forecast_horizon(offset: int, inside: bool) -> None:
    assert in_forecast_horizon(date.fromordinal(TODAY.toordinal() + offset), TODAY) is inside


def test_window_has_35_days_over_5_previous_years() -> None:
    dates = typical_window_dates(date(2027, 7, 4))
    assert len(dates) == 35
    assert {d.year for d in dates} == {2022, 2023, 2024, 2025, 2026}
    assert date(2022, 7, 1) in dates and date(2026, 7, 7) in dates


def test_window_for_29_february_uses_28_february() -> None:
    dates = typical_window_dates(date(2028, 2, 29))
    assert date(2027, 2, 28) in dates  # centre in a non-leap year
    assert date(2024, 2, 29) in dates  # leap year keeps the real date


def test_aggregate_typical_means_and_rain_share() -> None:
    days = [
        ArchiveDay(20.0, 10.0, 0.0),
        ArchiveDay(22.0, 12.0, 1.0),
        ArchiveDay(None, 11.0, 5.0),  # skipped for temperatures
        ArchiveDay(24.0, 14.0, None),  # skipped for rain
    ]
    values = aggregate_typical(days)
    assert values is not None
    assert values.temp_max_c == 22.0
    assert values.temp_min_c == 12.0
    assert values.precipitation_probability == 67  # 2 of 3 days >= 1 mm


def test_aggregate_typical_without_data() -> None:
    assert aggregate_typical([]) is None
    assert aggregate_typical([ArchiveDay(None, None, 3.0)]) is None
    only_temps = aggregate_typical([ArchiveDay(5.0, 1.0, None)])
    assert only_temps is not None and only_temps.precipitation_probability is None


def test_weather_labels() -> None:
    assert weather_label(day(1, 5)) == "Forecast"
    beyond = day(1, 5, typical=TypicalWeatherReason.BEYOND_FORECAST_HORIZON)
    assert weather_label(beyond) == "Typical weather: the date is more than 16 days away"
    unavailable = day(1, 5, typical=TypicalWeatherReason.FORECAST_UNAVAILABLE, stale=True)
    assert weather_label(unavailable) == (
        "Typical weather: the forecast is unavailable right now"
        " (cached data from 11 Dec 2026; may be outdated)"
    )
