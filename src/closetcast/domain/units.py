"""Temperature units (BR-U; NFR-U.4). Rules always use stored Celsius values."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from closetcast.domain.models import TemperatureUnit


def c_to_f(c: float) -> float:
    return c * 9 / 5 + 32


def f_to_c(f: float) -> float:
    return (f - 32) * 5 / 9


def round_half_away_from_zero(value: float) -> int:
    """2.5 -> 3 and -2.5 -> -3 (Decimal's ROUND_HALF_UP rounds away from zero)."""
    return int(Decimal(repr(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def display_value(celsius: float, unit: TemperatureUnit) -> int:
    converted = celsius if unit is TemperatureUnit.CELSIUS else c_to_f(celsius)
    return round_half_away_from_zero(converted)


def format_temperature(celsius: float, unit: TemperatureUnit) -> str:
    symbol = "°C" if unit is TemperatureUnit.CELSIUS else "°F"
    return f"{display_value(celsius, unit)} {symbol}"
