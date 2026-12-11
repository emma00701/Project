"""Weather rules for outfits (BR-W; NFR-Q.2, D8; Q8-Q10, CQ1-CQ3).

Pure functions. Comparisons use stored Celsius values (BR-W6): "below" and "above"
are strict.
"""

from __future__ import annotations

from collections.abc import Iterable

from closetcast.domain.models import (
    Category,
    ClosetItem,
    DailyWeather,
    Outfit,
    TemperatureSensitivity,
    TemperatureUnit,
    WeatherFitResult,
    WeatherNeedKind,
    WeatherNeeds,
    WeatherViolation,
    WeatherViolationCode,
)
from closetcast.domain.units import format_temperature

# sensitivity -> (outerwear needed when the low is below, no coat when the high is above)
THRESHOLDS_C: dict[TemperatureSensitivity, tuple[float, float]] = {
    TemperatureSensitivity.RUNS_COLD: (15.0, 27.0),
    TemperatureSensitivity.NORMAL: (12.0, 27.0),
    TemperatureSensitivity.RUNS_WARM: (9.0, 24.0),
}
MAX_COAT_LIMIT_C = 27.0  # NFR-Q.2: the coat limit never moves above 27 °C (CQ1)
RAIN_PROBABILITY_THRESHOLD = 60  # percent (BR-W2)


def weather_needs(weather: DailyWeather, sensitivity: TemperatureSensitivity) -> WeatherNeeds:
    """Derive what the day requires (BR-W2 to BR-W5)."""
    outerwear_threshold, coat_limit = THRESHOLDS_C[sensitivity]
    probability = weather.precipitation_probability
    rain_required = probability is not None and probability >= RAIN_PROBABILITY_THRESHOLD
    outerwear_required = weather.temp_min_c < outerwear_threshold or rain_required
    light_layer_only = outerwear_required and weather.temp_max_c > coat_limit
    return WeatherNeeds(
        outerwear_required=outerwear_required,
        rain_layer_required=rain_required,
        light_layer_only=light_layer_only,
        outerwear_threshold_c=outerwear_threshold,
        coat_limit_c=coat_limit,
    )


def _satisfies(item: ClosetItem, needs: WeatherNeeds) -> bool:
    """Does this item meet every active outerwear condition (BR-W8)?"""
    if item.category is not Category.OUTERWEAR:
        return False
    if needs.rain_layer_required and not item.rain_suitable:
        return False
    return not (needs.light_layer_only and not item.is_light_layer)


def _unmet_kind(needs: WeatherNeeds) -> WeatherNeedKind:
    if needs.rain_layer_required:
        if needs.light_layer_only:
            return WeatherNeedKind.LIGHT_RAIN_LAYER
        return WeatherNeedKind.RAIN_LAYER
    return WeatherNeedKind.LIGHT_LAYER if needs.light_layer_only else WeatherNeedKind.OUTERWEAR


def _unmet_note(kind: WeatherNeedKind, weather: DailyWeather, unit: TemperatureUnit) -> str:
    low = format_temperature(weather.temp_min_c, unit)
    if kind in (WeatherNeedKind.RAIN_LAYER, WeatherNeedKind.LIGHT_RAIN_LAYER):
        light = "light " if kind is WeatherNeedKind.LIGHT_RAIN_LAYER else ""
        return f"{weather.precipitation_probability}% chance of rain: you have no {light}rain layer"
    if kind is WeatherNeedKind.LIGHT_LAYER:
        return f"Cool morning ({low}): you have no light layer for it"
    return f"Cold day (low {low}): you have no outerwear for it"


def check_weather_fit(
    outfit: Outfit,
    items: Iterable[ClosetItem],
    weather: DailyWeather,
    sensitivity: TemperatureSensitivity,
    unit: TemperatureUnit = TemperatureUnit.CELSIUS,
) -> WeatherFitResult:
    """Check an outfit against the day's weather (BR-W7 to BR-W13).

    ``items`` is the closet. Deleted items are ignored. IDs not found in the closet are
    ignored here; ownership is ``validate_outfit``'s job.
    """
    needs = weather_needs(weather, sensitivity)
    closet = {item.id: item for item in items if not item.deleted}
    worn = [closet[i] for i in dict.fromkeys(outfit.item_ids) if i in closet]

    violations: list[WeatherViolation] = []
    unmet: list[WeatherNeedKind] = []
    notes: list[str] = []

    if weather.precipitation_probability is None:
        notes.append("Rain chance unknown")

    hot = weather.temp_max_c > needs.coat_limit_c
    if hot and any(item.is_coat for item in worn):
        violations.append(
            WeatherViolation(
                code=WeatherViolationCode.COAT_TOO_WARM,
                message=(
                    f"The high is above {needs.coat_limit_c:g} °C, so no coat "
                    "(outerwear with warmth 3 or more) may be worn"
                ),
            )
        )

    if needs.outerwear_required and not any(_satisfies(item, needs) for item in worn):
        candidates = sorted(i.id for i in closet.values() if _satisfies(i, needs))
        if candidates:
            code = (
                WeatherViolationCode.MISSING_RAIN_LAYER
                if needs.rain_layer_required
                else WeatherViolationCode.MISSING_OUTERWEAR
            )
            violations.append(
                WeatherViolation(
                    code=code,
                    message=f"The day needs {_unmet_kind(needs).value.replace('_', ' ')}; "
                    f"suitable closet items: {candidates}",
                )
            )
        else:
            kind = _unmet_kind(needs)
            unmet.append(kind)
            notes.append(_unmet_note(kind, weather, unit))

    return WeatherFitResult(violations=violations, unmet_needs=unmet, notes=notes)
