"""Weather rule properties: oracle, monotonicity, limits, exactly one outcome (PBT-02/03)."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from closetcast.domain.models import (
    Category,
    ClosetItem,
    DailyWeather,
    Outfit,
    TemperatureSensitivity,
    WeatherViolationCode,
)
from closetcast.domain.weather_rules import MAX_COAT_LIMIT_C, check_weather_fit, weather_needs
from tests.strategies.domain import closets, daily_weathers, sensitivities

Case = tuple[list[ClosetItem], Outfit, DailyWeather, TemperatureSensitivity]
MISSING = (WeatherViolationCode.MISSING_OUTERWEAR, WeatherViolationCode.MISSING_RAIN_LAYER)

# Independent oracle, written from business-rules.md BR-W2 to BR-W5 (not from the code).
ORACLE = {"runs_cold": (15.0, 27.0), "normal": (12.0, 27.0), "runs_warm": (9.0, 24.0)}


def oracle_needs(w: DailyWeather, s: TemperatureSensitivity) -> tuple[bool, bool, bool]:
    threshold, limit = ORACLE[s.value]
    rain = (w.precipitation_probability or 0) >= 60
    outer = w.temp_min_c < threshold or rain
    return outer, rain, outer and w.temp_max_c > limit


def oracle_ok_item(i: ClosetItem, w: DailyWeather, s: TemperatureSensitivity) -> bool:
    _, rain, light_only = oracle_needs(w, s)
    return (
        i.category == "outerwear"
        and (i.rain_suitable or not rain)
        and (i.warmth <= 2 or not light_only)
    )


@st.composite
def scenario(draw: st.DrawFn) -> Case:
    closet = draw(closets(min_size=1, max_size=15))
    ids = [i.id for i in closet]
    chosen = draw(st.lists(st.sampled_from(ids), min_size=1, max_size=10, unique=True))
    return (
        closet,
        Outfit(item_ids=chosen, explanation="x"),
        draw(daily_weathers()),
        draw(sensitivities),
    )


@given(w=daily_weathers(), s=sensitivities)
def test_needs_match_oracle(w: DailyWeather, s: TemperatureSensitivity) -> None:
    needs = weather_needs(w, s)
    assert (
        needs.outerwear_required,
        needs.rain_layer_required,
        needs.light_layer_only,
    ) == oracle_needs(w, s)


@given(w=daily_weathers(), s=sensitivities)
def test_coat_limit_never_above_27(w: DailyWeather, s: TemperatureSensitivity) -> None:
    assert weather_needs(w, s).coat_limit_c <= MAX_COAT_LIMIT_C


@given(w=daily_weathers(), s=sensitivities, drop=st.integers(min_value=1, max_value=100))
def test_colder_never_needs_less(w: DailyWeather, s: TemperatureSensitivity, drop: int) -> None:
    colder = w.model_copy(update={"temp_min_c": w.temp_min_c - drop / 10})
    if weather_needs(w, s).outerwear_required:
        assert weather_needs(colder, s).outerwear_required


@given(w=daily_weathers())
def test_runs_cold_needs_at_least_what_normal_needs_and_normal_at_least_runs_warm(
    w: DailyWeather,
) -> None:
    cold, normal, warm = (
        weather_needs(w, s).outerwear_required
        for s in (
            TemperatureSensitivity.RUNS_COLD,
            TemperatureSensitivity.NORMAL,
            TemperatureSensitivity.RUNS_WARM,
        )
    )
    assert cold >= normal >= warm


@given(scenario())
def test_coat_too_warm_iff_hot_and_coat_worn(
    case: Case,
) -> None:
    closet, outfit, w, s = case
    by_id = {i.id: i for i in closet if not i.deleted}
    worn = [by_id[i] for i in outfit.item_ids if i in by_id]
    result = check_weather_fit(outfit, closet, w, s)
    expected = w.temp_max_c > ORACLE[s.value][1] and any(
        i.category == "outerwear" and i.warmth >= 3 for i in worn
    )
    got = WeatherViolationCode.COAT_TOO_WARM in [v.code for v in result.violations]
    assert got is expected


@given(scenario())
def test_outerwear_need_has_exactly_one_outcome(
    case: Case,
) -> None:
    """Satisfied by the outfit, a MISSING_* violation, or an unmet need: exactly one."""
    closet, outfit, w, s = case
    result = check_weather_fit(outfit, closet, w, s)
    missing = [v for v in result.violations if v.code in MISSING]
    if not oracle_needs(w, s)[0]:
        assert not missing and not result.unmet_needs
        return
    active = [i for i in closet if not i.deleted]
    worn_ok = any(oracle_ok_item(i, w, s) for i in active if i.id in set(outfit.item_ids))
    closet_ok = any(oracle_ok_item(i, w, s) for i in active)
    outcomes = [worn_ok, bool(missing), bool(result.unmet_needs)]
    assert sum(outcomes) == 1
    assert bool(result.unmet_needs) == (not closet_ok)  # unmet only if the closet lacks one
    assert len(result.unmet_needs) <= 1
    if result.unmet_needs:
        assert any("you have no" in n for n in result.notes)


@given(scenario())
def test_result_is_ok_iff_no_violations(
    case: Case,
) -> None:
    closet, outfit, w, s = case
    result = check_weather_fit(outfit, closet, w, s)
    assert result.ok == (not result.violations)
    assert ("Rain chance unknown" in result.notes) == (w.precipitation_probability is None)


def test_category_values_used_by_oracle() -> None:
    assert Category.OUTERWEAR.value == "outerwear"
