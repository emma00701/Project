"""Unit conversion and display rounding (BR-U)."""

from __future__ import annotations

import pytest

from closetcast.domain.models import TemperatureUnit
from closetcast.domain.units import (
    c_to_f,
    display_value,
    f_to_c,
    format_temperature,
    round_half_away_from_zero,
)


def test_known_conversions() -> None:
    assert c_to_f(0) == 32
    assert c_to_f(100) == 212
    assert f_to_c(-40) == -40


@pytest.mark.parametrize(("value", "rounded"), [(2.5, 3), (-2.5, -3), (2.4, 2), (-0.4, 0)])
def test_round_half_away_from_zero(value: float, rounded: int) -> None:
    assert round_half_away_from_zero(value) == rounded


def test_display_and_format() -> None:
    assert display_value(21.5, TemperatureUnit.CELSIUS) == 22
    assert display_value(21.5, TemperatureUnit.FAHRENHEIT) == 71  # 70.7
    assert format_temperature(9.0, TemperatureUnit.CELSIUS) == "9 °C"
    assert format_temperature(9.0, TemperatureUnit.FAHRENHEIT) == "48 °F"
