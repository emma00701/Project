"""Unit conversion properties (PBT-02 round trip, PBT-03 invariants)."""

from __future__ import annotations

import math

from hypothesis import given
from hypothesis import strategies as st

from closetcast.domain.models import TemperatureUnit
from closetcast.domain.units import c_to_f, display_value, f_to_c, round_half_away_from_zero

temps = st.floats(min_value=-90, max_value=60, allow_nan=False)


@given(c=temps)
def test_round_trip(c: float) -> None:
    assert math.isclose(f_to_c(c_to_f(c)), c, abs_tol=1e-9)


@given(x=st.floats(min_value=-1e6, max_value=1e6, allow_nan=False))
def test_rounding_is_symmetric_and_close(x: float) -> None:
    r = round_half_away_from_zero(x)
    assert abs(r - x) <= 0.5
    assert round_half_away_from_zero(-x) == -r


@given(c=temps, unit=st.sampled_from(list(TemperatureUnit)))
def test_display_is_close_to_converted_value(c: float, unit: TemperatureUnit) -> None:
    exact = c if unit is TemperatureUnit.CELSIUS else c_to_f(c)
    assert abs(display_value(c, unit) - exact) <= 0.5 + 1e-9


@given(a=temps, b=temps)
def test_display_is_monotonic(a: float, b: float) -> None:
    lo, hi = sorted((a, b))
    for unit in TemperatureUnit:
        assert display_value(lo, unit) <= display_value(hi, unit)
