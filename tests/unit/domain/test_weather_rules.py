"""Weather rule examples, including boundaries (BR-W; NFR-Q.2)."""

from __future__ import annotations

import pytest

from closetcast.domain.models import (
    Category,
    Outfit,
    TemperatureSensitivity,
    TemperatureUnit,
    WeatherNeedKind,
    WeatherViolationCode,
)
from closetcast.domain.weather_rules import check_weather_fit, weather_needs
from tests.unit.domain.helpers import day, item

NORMAL = TemperatureSensitivity.NORMAL
COLD = TemperatureSensitivity.RUNS_COLD
WARM = TemperatureSensitivity.RUNS_WARM

TOP = item(1, Category.TOP)
COAT = item(2, Category.OUTERWEAR, warmth=4)
LIGHT = item(3, Category.OUTERWEAR, warmth=1)
RAIN_COAT = item(4, Category.OUTERWEAR, warmth=3, rain=True)
LIGHT_RAIN = item(5, Category.OUTERWEAR, warmth=2, rain=True)


def outfit(*ids: int) -> Outfit:
    return Outfit(item_ids=list(ids), explanation="test")


def codes(result: object) -> list[WeatherViolationCode]:
    return [v.code for v in result.violations]  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    ("sensitivity", "low", "expected"),
    [
        (NORMAL, 11.9, True),
        (NORMAL, 12.0, False),  # "below" is strict
        (COLD, 14.9, True),
        (COLD, 15.0, False),
        (WARM, 8.9, True),
        (WARM, 9.0, False),
    ],
)
def test_outerwear_threshold_boundaries(
    sensitivity: TemperatureSensitivity, low: float, expected: bool
) -> None:
    assert weather_needs(day(low, 20.0), sensitivity).outerwear_required is expected


@pytest.mark.parametrize(("sensitivity", "limit"), [(NORMAL, 27.0), (COLD, 27.0), (WARM, 24.0)])
def test_coat_limits(sensitivity: TemperatureSensitivity, limit: float) -> None:
    at = check_weather_fit(outfit(1, 2), [TOP, COAT], day(limit - 10, limit), sensitivity)
    above = check_weather_fit(outfit(1, 2), [TOP, COAT], day(limit - 10, limit + 0.1), sensitivity)
    assert WeatherViolationCode.COAT_TOO_WARM not in codes(at)
    assert codes(above) == [WeatherViolationCode.COAT_TOO_WARM]


@pytest.mark.parametrize(("rain", "required"), [(59, False), (60, True), (None, False)])
def test_rain_threshold(rain: int | None, required: bool) -> None:
    assert weather_needs(day(20, 25, rain), NORMAL).rain_layer_required is required


def test_unknown_rain_chance_is_noted() -> None:
    result = check_weather_fit(outfit(1), [TOP], day(20, 25, None), NORMAL)
    assert result.ok
    assert "Rain chance unknown" in result.notes


def test_mild_dry_day_needs_nothing() -> None:
    result = check_weather_fit(outfit(1), [TOP, COAT], day(15, 22), NORMAL)
    assert result.ok and not result.unmet_needs and not result.notes


def test_cold_day_without_outerwear_is_violation_when_closet_has_one() -> None:
    result = check_weather_fit(outfit(1), [TOP, COAT], day(5, 10), NORMAL)
    assert codes(result) == [WeatherViolationCode.MISSING_OUTERWEAR]
    assert "[2]" in result.violations[0].message


def test_cold_day_with_coat_passes() -> None:
    assert check_weather_fit(outfit(1, 2), [TOP, COAT], day(5, 10), NORMAL).ok


def test_cold_day_with_empty_outerwear_closet_is_unmet_need() -> None:
    result = check_weather_fit(outfit(1), [TOP], day(5, 10), NORMAL, TemperatureUnit.FAHRENHEIT)
    assert result.ok
    assert result.unmet_needs == [WeatherNeedKind.OUTERWEAR]
    assert result.notes == ["Cold day (low 41 °F): you have no outerwear for it"]


def test_rainy_day_needs_rain_suitable_outerwear() -> None:
    closet = [TOP, COAT, RAIN_COAT]
    wrong = check_weather_fit(outfit(1, 2), closet, day(15, 20, 80), NORMAL)
    right = check_weather_fit(outfit(1, 4), closet, day(15, 20, 80), NORMAL)
    assert codes(wrong) == [WeatherViolationCode.MISSING_RAIN_LAYER]
    assert right.ok


def test_rainy_day_without_rain_layer_is_unmet() -> None:
    result = check_weather_fit(outfit(1, 2), [TOP, COAT], day(15, 20, 70), NORMAL)
    assert result.ok
    assert result.unmet_needs == [WeatherNeedKind.RAIN_LAYER]
    assert result.notes == ["70% chance of rain: you have no rain layer"]


def test_hot_rainy_day_needs_light_rain_layer_and_coat_rule_wins() -> None:
    closet = [TOP, RAIN_COAT, LIGHT_RAIN]
    weather = day(20, 30, 90)
    with_coat = check_weather_fit(outfit(1, 4), closet, weather, NORMAL)
    with_light = check_weather_fit(outfit(1, 5), closet, weather, NORMAL)
    assert WeatherViolationCode.COAT_TOO_WARM in codes(with_coat)
    assert with_light.ok


def test_hot_rainy_day_with_only_rain_coat_is_unmet_light_rain_layer() -> None:
    result = check_weather_fit(outfit(1), [TOP, RAIN_COAT], day(20, 30, 90), NORMAL)
    assert result.ok
    assert result.unmet_needs == [WeatherNeedKind.LIGHT_RAIN_LAYER]
    assert result.notes == ["90% chance of rain: you have no light rain layer"]


def test_cool_morning_hot_afternoon_needs_light_layer() -> None:
    needs = weather_needs(day(8, 28), NORMAL)
    assert needs.outerwear_required and needs.light_layer_only
    result = check_weather_fit(outfit(1), [TOP, COAT], day(8, 28), NORMAL)
    assert result.unmet_needs == [WeatherNeedKind.LIGHT_LAYER]
    assert result.notes == ["Cool morning (8 °C): you have no light layer for it"]
    assert check_weather_fit(outfit(1, 3), [TOP, COAT, LIGHT], day(8, 28), NORMAL).ok


def test_deleted_items_are_ignored() -> None:
    deleted_coat = item(2, Category.OUTERWEAR, warmth=4, deleted=True)
    result = check_weather_fit(outfit(1, 2), [TOP, deleted_coat], day(5, 10), NORMAL)
    assert result.unmet_needs == [WeatherNeedKind.OUTERWEAR]


def test_coat_limit_never_above_27() -> None:
    for sensitivity in TemperatureSensitivity:
        assert weather_needs(day(0, 1), sensitivity).coat_limit_c <= 27.0
