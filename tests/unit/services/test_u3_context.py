"""Engine with no tools, the context fallback, and the 20 weather scenarios.

U3-M3 (empty tool set), U3-SC3 (fallback), U3-Q1 part 1 (NFR-Q.2, automated).
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from closetcast.agent.engine import AgentEngine
from closetcast.agent.prompts.u3 import U3_USE_CASES
from closetcast.agent.tools_registry import ToolRegistry
from closetcast.domain.models import (
    Category,
    ClosetItem,
    DailyOutput,
    DailyWeather,
    Freshness,
    OutfitChoice,
    PlanningContext,
    TemperatureSensitivity,
    WeatherSource,
)
from closetcast.domain.outfit_checks import DailyChecks, DayFacts, daily_problems
from closetcast.domain.weather_rules import check_weather_fit
from closetcast.services import u3_context
from closetcast.services.u3_context import limit_per_category
from tests.fakes.llm import FakeLLMClient, final
from tests.strategies.u3 import item

DAY = date(2026, 12, 14)


async def test_the_engine_runs_with_no_tools() -> None:
    """U3-M3: no tool declarations are sent; the answer is validated as usual."""
    registry = ToolRegistry()
    llm = FakeLLMClient(
        script=[
            final(
                DailyOutput(
                    primary=OutfitChoice(item_ids=[1], explanation="e", exceptions=[]),
                    no_alternative_reason="r",
                )
            )
        ]
    )
    engine = AgentEngine(llm, registry)
    daily = U3_USE_CASES[0]
    result = await engine.run(daily, PlanningContext(today=DAY), "", lambda _: [])
    assert result.tool_calls == 0 and not result.partial
    assert llm.turns[0].tools == []


def test_every_u3_use_case_has_no_tools() -> None:
    assert {c.name for c in U3_USE_CASES} == {
        "daily",
        "occasion",
        "refine_daily",
        "refine_occasion",
    }
    assert all(c.allowed_tools == frozenset() for c in U3_USE_CASES)


def test_the_per_category_fallback_keeps_ranking_and_is_off() -> None:
    items = [item(n, Category.TOP if n % 2 else Category.BOTTOM) for n in range(1, 101)]
    kept = limit_per_category(items, 25)
    assert len(kept) == 50 and kept == [i for i in items if i in kept]
    assert [i.id for i in kept[:4]] == [1, 2, 3, 4]
    assert u3_context.LIMIT_CONTEXT_PER_CATEGORY is False


# ----------------------------------------------------------- 20 weather scenarios
# Hot, cold, rain and light-layer-only days, each with and without suitable items; for
# the normal and "runs warm" sensitivities (U3-Q1 part 1). For each, every crafted
# outfit that breaks a weather rule is refused by the validator, and a rule-following
# outfit (when the closet allows one) is accepted.


def weather(high: float, low: float, rain: int | None) -> DailyWeather:
    return DailyWeather(
        day=DAY,
        temp_max_c=high,
        temp_min_c=low,
        precipitation_probability=rain,
        source=WeatherSource.FORECAST,
        freshness=Freshness(fetched_at=datetime(2026, 12, 13, tzinfo=UTC)),
    )


BASE = [item(1, Category.TOP), item(2, Category.BOTTOM), item(3, Category.SHOES)]
COAT = item(10, Category.OUTERWEAR, warmth=4)
RAIN_COAT = item(11, Category.OUTERWEAR, warmth=4, rain=True)
LIGHT = item(12, Category.OUTERWEAR, warmth=1)
LIGHT_RAIN = item(13, Category.OUTERWEAR, warmth=2, rain=True)
NORMAL, WARM = TemperatureSensitivity.NORMAL, TemperatureSensitivity.RUNS_WARM

# (name, weather, sensitivity, outerwear owned, outerwear that should be worn or None)
SCENARIOS: list[tuple[str, DailyWeather, TemperatureSensitivity, list[ClosetItem], int | None]] = [
    ("hot, coat owned", weather(32, 22, 0), NORMAL, [COAT], None),
    ("hot, nothing owned", weather(32, 22, 0), NORMAL, [], None),
    ("hot for runs warm, coat owned", weather(25, 18, 0), WARM, [COAT], None),
    ("hot for runs warm, light owned", weather(25, 18, 0), WARM, [LIGHT], None),
    ("cold, coat owned", weather(8, 2, 0), NORMAL, [COAT], 10),
    ("cold, only light owned", weather(8, 2, 0), NORMAL, [LIGHT], 12),
    ("cold, nothing owned", weather(8, 2, 0), NORMAL, [], None),
    ("cold for runs warm, coat owned", weather(12, 8, 0), WARM, [COAT], 10),
    ("rain, rain coat owned", weather(16, 13, 80), NORMAL, [COAT, RAIN_COAT], 11),
    ("rain, no rain layer owned", weather(16, 13, 80), NORMAL, [COAT], None),
    ("rain, light rain owned", weather(16, 13, 60), NORMAL, [LIGHT_RAIN], 13),
    ("rain at the threshold, nothing owned", weather(16, 13, 60), NORMAL, [], None),
    ("just below the rain threshold", weather(20, 14, 59), NORMAL, [COAT], None),
    ("cool morning hot day, light owned", weather(29, 10, 0), NORMAL, [COAT, LIGHT], 12),
    ("cool morning hot day, only coat", weather(29, 10, 0), NORMAL, [COAT], None),
    ("hot and rainy, light rain owned", weather(30, 20, 70), NORMAL, [RAIN_COAT, LIGHT_RAIN], 13),
    ("hot and rainy, only rain coat", weather(30, 20, 70), NORMAL, [RAIN_COAT], None),
    ("mild and dry, coat owned", weather(20, 14, 10), NORMAL, [COAT], None),
    ("rain unknown, mild", weather(20, 14, None), NORMAL, [LIGHT], None),
    ("cold and rainy, both owned", weather(9, 3, 90), NORMAL, [COAT, RAIN_COAT], 11),
]  # fmt: skip


def test_there_are_twenty_scenarios() -> None:
    assert len(SCENARIOS) == 20


@pytest.mark.parametrize(
    ("weather_day", "sensitivity", "outer", "expected"),
    [s[1:] for s in SCENARIOS],
    ids=[s[0] for s in SCENARIOS],
)
def test_weather_scenario(
    weather_day: DailyWeather,
    sensitivity: TemperatureSensitivity,
    outer: list[ClosetItem],
    expected: int | None,
) -> None:
    closet = BASE + outer
    checks = DailyChecks(DayFacts(closet, weather_day, sensitivity))

    def output(*extra: int) -> DailyOutput:
        choice = OutfitChoice(item_ids=[1, 2, 3, *extra], explanation="e", exceptions=[])
        return DailyOutput(primary=choice, no_alternative_reason="r")

    # Every outfit the validator accepts satisfies U1's weather rules.
    for extra in [(), *((o.id,) for o in outer)]:
        candidate = output(*extra)
        accepted = daily_problems(candidate, checks) == []
        fit = check_weather_fit(candidate.primary.as_outfit(), closet, weather_day, sensitivity)
        if accepted:
            assert fit.violations == []
    # The expected outfit is accepted.
    good = output(expected) if expected is not None else output()
    assert daily_problems(good, checks) == []
