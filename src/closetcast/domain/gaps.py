"""Gap finder: compare what plans need with what is owned (BR-P, BR-M, BR-X). No AI."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date

from closetcast.domain.closet import FORMALITY_LABELS, label
from closetcast.domain.models import (
    NEUTRAL_COLORS,
    Category,
    ClosetItem,
    Color,
    DayNeeds,
    Gap,
    GapItem,
    GapType,
    PlanDay,
    WeatherNeedKind,
)

FORMALITY_TOLERANCE = 1  # one level below the need is still fine (BR-P5)

_BODY = ((Category.TOP, GapItem.TOP), (Category.BOTTOM, GapItem.BOTTOM))


def _meets_weather(item: ClosetItem, need: WeatherNeedKind) -> bool:
    """BR-P3; the same rule as U1's BR-W10."""
    if need is WeatherNeedKind.OUTERWEAR:
        return item.category is Category.OUTERWEAR
    if need is WeatherNeedKind.LIGHT_LAYER:
        return item.is_light_layer
    if need is WeatherNeedKind.RAIN_LAYER:
        return item.is_rain_layer
    return item.is_light_layer and item.is_rain_layer


def _day_gaps(need: DayNeeds, items: Sequence[ClosetItem]) -> list[tuple[GapType, GapItem]]:
    found: list[tuple[GapType, GapItem]] = []
    if need.weather is not None and not any(_meets_weather(i, need.weather) for i in items):
        found.append((GapType.WEATHER, GapItem(need.weather.value)))

    best: dict[Category, int] = {}  # most formal owned item per category
    for item in items:
        best[item.category] = max(item.formality, best.get(item.category, 0))
    dress = best.get(Category.DRESS)
    enough = (need.formality or 0) - FORMALITY_TOLERANCE

    if Category.SHOES not in best:
        found.append((GapType.MISSING_CATEGORY, GapItem.SHOES))
    elif best[Category.SHOES] < enough:
        found.append((GapType.FORMALITY, GapItem.SHOES))

    if dress is not None and dress >= enough:
        return found  # the dress covers top and bottom
    too_casual: list[GapItem] = []
    for category, key in _BODY:
        level = best.get(category)
        if level is None and dress is None:
            found.append((GapType.MISSING_CATEGORY, key))
        elif level is None or level < enough:
            # Without a top, an owned but too casual dress is what counts here.
            too_casual.append(key)
    if len(too_casual) == len(_BODY):
        found.append((GapType.FORMALITY, GapItem.FORMAL_OUTFIT))  # BR-P6
    else:
        found.extend((GapType.FORMALITY, key) for key in too_casual)
    return found


def _plan_day_order(covered: PlanDay) -> tuple[date, str, int, str]:
    return covered.day, covered.plan.kind.value, covered.plan.id, covered.plan.label


def detect_gaps(needs: Iterable[DayNeeds], items: Iterable[ClosetItem]) -> list[Gap]:
    """Gaps in priority order (BR-P1 to BR-P7, BR-M1, BR-M2). Deleted items don't count."""
    owned = [item for item in items if not item.deleted]
    covers: dict[tuple[GapType, GapItem, int | None], set[PlanDay]] = {}
    levels: dict[tuple[GapType, GapItem, int | None], int] = {}
    for need in needs:
        for gap_type, key in _day_gaps(need, owned):
            level = need.formality if gap_type is GapType.FORMALITY else None
            merged = (gap_type, key, level)
            covers.setdefault(merged, set()).add(PlanDay(plan=need.plan, day=need.day))
            if gap_type is not GapType.WEATHER and need.formality is not None:
                levels[merged] = max(need.formality, levels.get(merged, 0))  # BR-P7
    gaps = [
        Gap(
            type=merged[0],
            item=merged[1],
            formality=levels.get(merged),
            covers=tuple(sorted(days, key=_plan_day_order)),
        )
        for merged, days in covers.items()
    ]
    type_order = list(GapType)
    return sorted(
        gaps,
        key=lambda g: (
            -len(g.covers),
            type_order.index(g.type),
            g.covers[0].day,
            g.item.value,
            -(g.formality or 0),
        ),
    )


# ------------------------------------------------------------------ suggestion text


@dataclass(frozen=True)
class GapText:
    title: str
    search_attributes: tuple[str, ...]  # template words only: safe for a web search (BR-X4)
    color_hint: str
    reason: str
    covers: str


_WEATHER_TEXT: dict[GapItem, tuple[str, tuple[str, ...], str, str]] = {
    # item: (title, attributes, what the weather does, what is missing)
    GapItem.RAIN_LAYER: (
        "Rain jacket",
        ("waterproof", "packable"),
        "Rain is likely",
        "no rain layer",
    ),
    GapItem.LIGHT_RAIN_LAYER: (
        "Light rain jacket",
        ("waterproof", "lightweight", "packable"),
        "Rain is likely in warm weather",
        "no light rain layer",
    ),
    GapItem.LIGHT_LAYER: (
        "Light jacket or cardigan",
        ("lightweight", "easy to layer"),
        "It starts cool and turns warm",
        "no light layer",
    ),
    GapItem.OUTERWEAR: (
        "Warm jacket or coat",
        ("warm", "fits over layers"),
        "It will be cold",
        "no outerwear",
    ),
}
_GARMENT_TEXT: dict[GapItem, tuple[str, str]] = {
    GapItem.SHOES: ("Shoes", "shoes"),
    GapItem.TOP: ("Top", "top"),
    GapItem.BOTTOM: ("Bottoms", "bottoms"),
}


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def format_day(day: date) -> str:
    return f"{day:%b} {day.day}"


def covers_text(covers: Sequence[PlanDay]) -> str:
    """For example "Friend's wedding (Dec 20), Boston trip (Dec 22, Dec 23)"."""
    plans: dict[tuple[str, int], tuple[str, list[str]]] = {}
    for covered in covers:
        key = (covered.plan.kind.value, covered.plan.id)
        plans.setdefault(key, (covered.plan.label, []))[1].append(format_day(covered.day))
    return ", ".join(f"{name} ({', '.join(days)})" for name, days in plans.values())


def color_hint(items: Iterable[ClosetItem]) -> str:
    """BR-X2: the one or two most common neutral primary colors in the closet."""
    counts = Counter(
        i.primary_color for i in items if not i.deleted and i.primary_color in NEUTRAL_COLORS
    )
    order = list(Color)
    common = sorted(
        (c for c in counts if c is not None), key=lambda c: (-counts[c], order.index(c))
    )[:2]
    if not common:
        return "neutral color such as black, grey or navy"
    return f"neutral color to match your {' and '.join(label(c.value) for c in common)} items"


def describe_gap(gap: Gap, items: Iterable[ClosetItem]) -> GapText:
    days = _count(len({covered.day for covered in gap.covers}), "day")
    level = FORMALITY_LABELS[gap.formality] if gap.formality is not None else None
    attributes: tuple[str, ...]
    if gap.item in _WEATHER_TEXT:
        title, attributes, weather, missing = _WEATHER_TEXT[gap.item]
        reason = f"{weather} on {days} and you own {missing}"
    elif gap.item is GapItem.FORMAL_OUTFIT:
        title = "Suit or smart dress"
        if gap.formality == 5:
            title = "Dark formal suit, tuxedo or formal dress"
        attributes = (level,) if level else ()
        reason = f"You need a {level} outfit on {days} and your clothes are too casual"
    else:
        title, noun = _GARMENT_TEXT[gap.item]
        attributes = (level,) if level else ()
        if not level and gap.item is GapItem.SHOES:
            attributes = ("comfortable for walking",)
        if gap.type is GapType.MISSING_CATEGORY:
            reason = f"You have plans on {days} and own no {noun}"
        else:
            reason = f"You need {level} {noun} on {days} and yours are too casual"
    return GapText(title, attributes, color_hint(items), reason, covers_text(gap.covers))
