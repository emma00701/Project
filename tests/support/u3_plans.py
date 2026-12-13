"""Deterministic U3 sample plans and a build helper for repository and service tests."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime

from closetcast.domain.models import (
    ConfirmedEvent,
    DailyPlan,
    DailyWeather,
    DayNeeds,
    DressCodeGuidance,
    EventSetting,
    Freshness,
    GeoLocation,
    GuidanceSource,
    GuideType,
    OccasionPlan,
    PlanKind,
    PlanRef,
    SavedOutfit,
    TemperatureSensitivity,
    WeatherSource,
)
from closetcast.domain.weather_rules import weather_needs

FETCHED = datetime(2026, 12, 13, 21, 40, tzinfo=UTC)
ITHACA = GeoLocation(
    name="Ithaca",
    region="New York",
    country="United States",
    latitude=42.44,
    longitude=-76.5,
    freshness=Freshness(fetched_at=FETCHED),
)


def weather_on(day: date, high: float = 18, low: float = 13, rain: int = 10) -> DailyWeather:
    return DailyWeather(
        day=day,
        temp_max_c=high,
        temp_min_c=low,
        precipitation_probability=rain,
        source=WeatherSource.FORECAST,
        freshness=Freshness(fetched_at=FETCHED),
    )


def outfit(item_ids: Sequence[int]) -> SavedOutfit:
    return SavedOutfit(item_ids=tuple(item_ids), explanation="Mild day, so a light outfit.")


def sample_daily(
    day: date, primary: Sequence[int] = (1, 2, 3), alternative: Sequence[int] | None = (1, 4, 3)
) -> DailyPlan:
    weather = weather_on(day)
    return DailyPlan(
        id=1,
        day=day,
        location=ITHACA,
        weather=weather,
        weather_needs=weather_needs(weather, TemperatureSensitivity.NORMAL),
        primary=outfit(primary),
        alternative=outfit(alternative) if alternative is not None else None,
        no_alternative_reason=None if alternative is not None else "Only one outfit fits.",
        needs=DayNeeds(plan=PlanRef(kind=PlanKind.DAILY, id=1, label="Daily outfit"), day=day),
        created_at=FETCHED,
        updated_at=FETCHED,
    )


def sample_occasion(
    event_date: date, items: Sequence[int] = (1, 2, 3), title: str = "Friend's wedding"
) -> OccasionPlan:
    weather = weather_on(event_date)
    return OccasionPlan(
        id=1,
        event=ConfirmedEvent(
            description="My friend's wedding.",
            title=title,
            event_date=event_date,
            setting=EventSetting.INDOOR,
            guide_type=GuideType.COCKTAIL,
        ),
        location=ITHACA,
        weather=weather,
        weather_needs=weather_needs(weather, TemperatureSensitivity.NORMAL),
        guidance=DressCodeGuidance(
            source=GuidanceSource.CURATED, type=GuideType.COCKTAIL, name="Cocktail", level=4
        ),
        outfit=outfit(items),
        needs=DayNeeds(
            plan=PlanRef(kind=PlanKind.OCCASION, id=1, label=title), day=event_date, formality=4
        ),
        created_at=FETCHED,
        updated_at=FETCHED,
    )


def builder[P: (DailyPlan, OccasionPlan)](plan: P) -> Callable[[int], P]:
    """A build function that names the plan with the ID the repository gives it."""

    def build(plan_id: int) -> P:
        ref = plan.needs.plan.model_copy(update={"id": plan_id})
        needs = plan.needs.model_copy(update={"plan": ref})
        return plan.model_copy(update={"id": plan_id, "needs": needs})

    return build
