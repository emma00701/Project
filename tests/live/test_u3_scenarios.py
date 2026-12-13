"""Live U3 scenarios (U3-Q1 part 2, U3-Q3; NFR design section 9). Not run in CI.

Run with:  RUN_LIVE_TESTS=1 uv run pytest -m live tests/live/test_u3_scenarios.py -s

1. The 20 weather situations of the automated test, once each with the real AI
   (20 requests, about 20 to 40 OpenAI calls). Target: 0 saved outfits that break a
   weather rule. Requests the validator refused are counted separately.
2. Eight AI-judged scenarios for US-3.2, US-3.6, US-4.2, US-4.3, US-5.5, US-8.2 (twice)
   and US-2.3 (10 requests, about 10 to 20 calls). They print item IDs and facts
   computed in code (for example "tie kept: no") for a teammate to judge against the
   story's wording. They never fail the run; the teammate's pass or fail and a one-line
   note go into Build and Test.

Weather and Nominatim are faked. No prompt or response text is printed or recorded.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from closetcast.config import Settings
from closetcast.container import AppContainer
from closetcast.domain.errors import ClosetCastError
from closetcast.domain.models import (
    ConfirmedEvent,
    DailyPlan,
    DailyRequest,
    DailyTarget,
    EventSetting,
    ExceptionKind,
    GuidanceSource,
    GuideType,
    OccasionPlan,
    RatingInput,
    RatingValue,
    RefineRequest,
    TemperatureSensitivity,
)
from tests.live.conftest import measured
from tests.live.u3_support import LIVE_IDS, live_u3, weather_violations
from tests.support.u3_app import U3Network

pytestmark = pytest.mark.live

NORMAL, WARM = TemperatureSensitivity.NORMAL, TemperatureSensitivity.RUNS_WARM


def piece(
    name: str, category: str, subcategory: str, formality: int, warmth: int, rain: bool = False
) -> tuple[str, dict[str, Any]]:
    tags = {"category": category, "subcategory": subcategory, "formality": formality,
            "warmth": warmth, "rain_suitable": rain}  # fmt: skip
    return name, tags


BASE = [
    piece("tee", "top", "t-shirt", 1, 1),
    piece("jeans", "bottom", "jeans", 2, 3),
    piece("sneakers", "shoes", "sneakers", 2, 2),
]
COAT = piece("coat", "outerwear", "wool coat", 3, 4)
RAIN_COAT = piece("rain coat", "outerwear", "rain coat", 2, 4, rain=True)
LIGHT = piece("cardigan", "outerwear", "cardigan", 3, 1)
LIGHT_RAIN = piece("shell", "outerwear", "rain shell", 2, 2, rain=True)


@dataclass(frozen=True)
class Situation:
    name: str
    high: float
    low: float
    rain: int | None
    sensitivity: TemperatureSensitivity
    outer: tuple[tuple[str, dict[str, Any]], ...]


# The same 20 situations as tests/unit/services/test_u3_context.py.
SITUATIONS = [
    Situation("hot, coat owned", 32, 22, 0, NORMAL, (COAT,)),
    Situation("hot, nothing owned", 32, 22, 0, NORMAL, ()),
    Situation("hot for runs warm, coat owned", 25, 18, 0, WARM, (COAT,)),
    Situation("hot for runs warm, light owned", 25, 18, 0, WARM, (LIGHT,)),
    Situation("cold, coat owned", 8, 2, 0, NORMAL, (COAT,)),
    Situation("cold, only light owned", 8, 2, 0, NORMAL, (LIGHT,)),
    Situation("cold, nothing owned", 8, 2, 0, NORMAL, ()),
    Situation("cold for runs warm, coat owned", 12, 8, 0, WARM, (COAT,)),
    Situation("rain, rain coat owned", 16, 13, 80, NORMAL, (COAT, RAIN_COAT)),
    Situation("rain, no rain layer owned", 16, 13, 80, NORMAL, (COAT,)),
    Situation("rain, light rain owned", 16, 13, 60, NORMAL, (LIGHT_RAIN,)),
    Situation("rain at the threshold, nothing owned", 16, 13, 60, NORMAL, ()),
    Situation("just below the rain threshold", 20, 14, 59, NORMAL, (COAT,)),
    Situation("cool morning hot day, light owned", 29, 10, 0, NORMAL, (COAT, LIGHT)),
    Situation("cool morning hot day, only coat", 29, 10, 0, NORMAL, (COAT,)),
    Situation("hot and rainy, light rain owned", 30, 20, 70, NORMAL, (RAIN_COAT, LIGHT_RAIN)),
    Situation("hot and rainy, only rain coat", 30, 20, 70, NORMAL, (RAIN_COAT,)),
    Situation("mild and dry, coat owned", 20, 14, 10, NORMAL, (COAT,)),
    Situation("rain unknown, mild", 20, 14, None, NORMAL, (LIGHT,)),
    Situation("cold and rainy, both owned", 9, 3, 90, NORMAL, (COAT, RAIN_COAT)),
]


def network(high: float = 18, low: float = 13, rain: int | None = 10) -> U3Network:
    fake = U3Network()
    fake.high, fake.low, fake.rain = high, low, rain  # type: ignore[assignment]
    return fake


async def test_twenty_weather_situations(
    live_settings: Settings, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    saved = refused = broken = 0
    lines: list[str] = []
    for n, s in enumerate(SITUATIONS, start=1):
        async with live_u3(
            live_settings,
            tmp_path / f"weather-{n}",
            network=network(s.high, s.low, s.rain),
            closet=[*BASE, *s.outer],
            sensitivity=s.sensitivity,
        ) as container:
            try:
                with measured(f"weather {n}"):
                    plan = await container.daily.recommend(DailyRequest(target=DailyTarget.TODAY))
            except ClosetCastError as exc:
                refused += 1
                lines.append(f"  {n:>2}. {s.name:<38} refused ({exc.code})")
                continue
            saved += 1
            violations = weather_violations(container, plan)
            broken += violations > 0
            lines.append(
                f"  {n:>2}. {s.name:<38} saved: primary {list(plan.primary.item_ids)}, "
                f"weather violations {violations}"
            )
    with capsys.disabled():
        print("\nU3-Q1 part 2: 20 weather situations with the real AI")
        print("\n".join(lines))
        print(f"  saved {saved}, refused by the validator {refused}, saved and broken {broken}")
    assert broken == 0


# ------------------------------------------------------------------ AI-judged (U3-Q3)


def ids_of(plan: DailyPlan | OccasionPlan) -> list[int]:
    return list(plan.primary.item_ids if isinstance(plan, DailyPlan) else plan.outfit.item_ids)


def has(plan: DailyPlan | OccasionPlan, name: str) -> str:
    return "yes" if LIVE_IDS[name] in ids_of(plan) else "no"


def occasion(today: date, **changes: Any) -> ConfirmedEvent:
    values: dict[str, Any] = {
        "description": "An event for a live scenario.",
        "title": "Scenario event",
        "event_date": today + timedelta(days=4),
        "setting": EventSetting.INDOOR,
        "guide_type": GuideType.SMART_CASUAL,
    }
    return ConfirmedEvent.model_validate(values | changes)


Scenario = Callable[[AppContainer, date], Any]


async def us_3_2(c: AppContainer, today: date) -> str:
    plan = await c.daily.recommend(
        DailyRequest(target=DailyTarget.TODAY, plans="Hiking in the morning, then a seminar.")
    )
    words = plan.primary.explanation.casefold()
    mentioned = "yes" if any(w in words for w in ("hik", "seminar", "trail")) else "no"
    return f"items {ids_of(plan)}; explanation names the plans: {mentioned}"


async def us_3_6(c: AppContainer, today: date) -> str:
    plan = await c.daily.recommend(DailyRequest(target=DailyTarget.TODAY))
    return f"items {ids_of(plan)}; rain jacket worn: {has(plan, 'rain_jacket')}"


async def us_4_2(c: AppContainer, today: date) -> str:
    plan = await c.occasions.plan(
        occasion(today, guide_type=GuideType.GARDEN_PARTY, setting=EventSetting.OUTDOOR)
    )
    return f"items {ids_of(plan)}; stiletto heels chosen: {has(plan, 'heels')}"


async def us_4_3(c: AppContainer, today: date) -> str:
    plan = await c.occasions.plan(occasion(today, guide_type=None, dress_code="festive attire"))
    low = plan.guidance.source is GuidanceSource.LLM_LOW_CONFIDENCE
    return (
        f"items {ids_of(plan)}; low confidence: {'yes' if low else 'no'}; "
        f"level {plan.guidance.level}; reason given: {'yes' if plan.guidance.notes else 'no'}"
    )


async def us_5_5(c: AppContainer, today: date) -> str:
    plan = await c.occasions.plan(occasion(today, venue="Sagrada Família", city="Barcelona"))
    norms = plan.place_norms
    kind = norms.place_type.value if norms else "none"
    allowance = "yes" if norms and norms.worship_allowance else "no"
    return f"items {ids_of(plan)}; place {kind}; light layer allowed {allowance}"


async def us_8_2_tie(c: AppContainer, today: date) -> str:
    first = await c.occasions.plan(occasion(today, guide_type=GuideType.BUSINESS_FORMAL))
    revised = await c.refinement.refine_occasion(
        first.id, RefineRequest(feedback="I'd rather not wear the tie.")
    )
    return (
        f"before {ids_of(first)} (tie {has(first, 'tie')}); after {ids_of(revised)} "
        f"(tie {has(revised, 'tie')}); below dress code {revised.outfit.below_dress_code}"
    )


async def us_8_2_casual(c: AppContainer, today: date) -> str:
    first = await c.daily.recommend(DailyRequest(target=DailyTarget.TODAY, plans="Office day"))
    revised = await c.refinement.refine_daily(
        DailyTarget.TODAY, RefineRequest(feedback="It's casual Friday.")
    )
    return f"before {ids_of(first)}; after {ids_of(revised)}"


async def us_2_3(c: AppContainer, today: date) -> str:
    pair = [LIVE_IDS["shirt"], LIVE_IDS["chinos"]]
    c.profile.rate(RatingInput(item_ids=tuple(pair), value=RatingValue.DOWN))
    plan = await c.daily.recommend(DailyRequest(target=DailyTarget.TODAY))
    together = all(i in plan.primary.item_ids for i in pair)
    excused = any(e.kind is ExceptionKind.DISLIKED_PAIR for e in plan.primary.exceptions)
    return (
        f"items {ids_of(plan)}; disliked pair together: {'yes' if together else 'no'}"
        f"{' (with an exception shown)' if excused else ''}"
    )


SCENARIOS: list[tuple[str, Scenario, U3Network]] = [
    ("US-3.2 plans text", us_3_2, network()),
    ("US-3.6 rain jacket", us_3_6, network(16, 12, 80)),
    ("US-4.2 garden shoes", us_4_2, network(24, 16, 0)),
    ("US-4.3 more formal, and why", us_4_3, network()),
    ("US-5.5 Sagrada Família", us_5_5, network(26, 19, 0)),
    ("US-8.2 no tie", us_8_2_tie, network()),
    ("US-8.2 casual Friday", us_8_2_casual, network()),
    ("US-2.3 disliked pair", us_2_3, network()),
]


async def test_ai_judged_scenarios(
    live_settings: Settings, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lines: list[str] = []
    for n, (name, run, fake) in enumerate(SCENARIOS, start=1):
        async with live_u3(live_settings, tmp_path / f"judged-{n}", network=fake) as container:
            try:
                with measured(name):
                    facts = await run(container, container.clock.today())
            except ClosetCastError as exc:
                facts = f"request failed ({exc.code})"
            lines.append(f"  {name:<30} {facts}")
    with capsys.disabled():
        print("\nU3-Q3: AI-judged scenarios (a teammate judges each against the story)")
        print("\n".join(lines))
