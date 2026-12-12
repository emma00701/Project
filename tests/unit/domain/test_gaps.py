"""Gap finder: the worked examples and the rule tables (BR-P, BR-M, BR-X)."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from closetcast.domain.gaps import describe_gap, detect_gaps
from closetcast.domain.models import (
    ClosetItem,
    DayNeeds,
    Gap,
    GapItem,
    GapType,
    PlanKind,
    PlanRef,
    WeatherNeedKind,
)
from tests.support.closet import make_item

WEDDING = PlanRef(kind=PlanKind.OCCASION, id=3, label="Friend's wedding")
TRIP = PlanRef(kind=PlanKind.TRIP, id=1, label="Boston trip")


def need(day: int = 20, plan: PlanRef = WEDDING, **kw: Any) -> DayNeeds:
    return DayNeeds(plan=plan, day=date(2026, 12, day), **kw)


def closet(**levels: int) -> list[ClosetItem]:
    return [
        make_item(n, category=c, formality=level)
        for n, (c, level) in enumerate(levels.items(), start=1)
    ]


def found(gaps: list[Gap]) -> list[tuple[str, str, int | None]]:
    return [(g.type.value, g.item.value, g.formality) for g in gaps]


BASICS = {"top": 2, "bottom": 2, "shoes": 2}


def test_black_tie_needs_one_formal_outfit() -> None:
    gaps = detect_gaps([need(formality=5)], closet(dress=2, top=3, bottom=3, shoes=4))
    assert found(gaps) == [("formality", "formal_outfit", 5)]


def test_cocktail_dress_covers_top_and_bottom() -> None:
    gaps = detect_gaps([need(formality=4)], closet(dress=4, shoes=2))
    assert found(gaps) == [("formality", "shoes", 4)]


def test_rain_on_four_days_comes_before_one_formal_day() -> None:
    needs = [need(d, TRIP, weather="rain_layer") for d in (21, 22, 23, 24)]
    needs.append(need(22, TRIP, weather="rain_layer", formality=5))
    gaps = detect_gaps(needs, closet(top=3, bottom=3, shoes=4))
    assert found(gaps) == [("weather", "rain_layer", None), ("formality", "formal_outfit", 5)]
    assert len(gaps[0].covers) == 4  # the same plan-day counts once


def test_missing_shoes_with_a_dress() -> None:
    assert found(detect_gaps([need()], closet(dress=1))) == [("missing_category", "shoes", None)]


def test_missing_category_carries_the_highest_level_and_no_second_gap() -> None:
    gaps = detect_gaps([need(20, formality=3), need(21, formality=5), need(22)], [])
    assert found(gaps) == [
        ("missing_category", "bottom", 5),
        ("missing_category", "shoes", 5),
        ("missing_category", "top", 5),
    ]


def test_only_the_bottom_is_too_casual() -> None:
    gaps = detect_gaps([need(formality=4)], closet(top=3, bottom=1, shoes=3))
    assert found(gaps) == [("formality", "bottom", 4)]


def test_casual_dress_without_top_or_bottom_is_a_formality_gap() -> None:
    gaps = detect_gaps([need(formality=5)], closet(dress=1, shoes=5))
    assert found(gaps) == [("formality", "formal_outfit", 5)]


def test_different_levels_stay_separate() -> None:
    gaps = detect_gaps([need(20, formality=4), need(21, formality=5)], closet(**BASICS))
    assert ("formality", "formal_outfit", 4) in found(gaps)
    assert ("formality", "formal_outfit", 5) in found(gaps)


@pytest.mark.parametrize(
    ("kind", "warmth", "rain", "met"),
    [
        ("outerwear", 5, False, True),
        ("outerwear", 1, False, True),
        ("light_layer", 2, False, True),
        ("light_layer", 3, False, False),
        ("rain_layer", 5, True, True),
        ("rain_layer", 1, False, False),
        ("light_rain_layer", 2, True, True),
        ("light_rain_layer", 3, True, False),
        ("light_rain_layer", 2, False, False),
    ],
)
def test_weather_needs(kind: str, warmth: int, rain: bool, met: bool) -> None:
    items = closet(**BASICS)
    items.append(make_item(9, warmth=warmth, rain_suitable=rain))
    gaps = detect_gaps([need(weather=WeatherNeedKind(kind))], items)
    assert found(gaps) == ([] if met else [("weather", kind, None)])


def test_deleted_items_do_not_count() -> None:
    items = [*closet(**BASICS), make_item(9, deleted=True)]
    assert found(detect_gaps([need(weather="rain_layer")], items)) == [
        ("weather", "rain_layer", None)
    ]


def test_suggestion_text() -> None:
    items = [*closet(**BASICS), make_item(8, category="top", primary_color="white")]
    needs = [need(d, TRIP, weather="rain_layer") for d in (21, 22)] + [need(weather="rain_layer")]
    (gap,) = detect_gaps(needs, items)
    text = describe_gap(gap, items)
    assert text.title == "Rain jacket"
    assert text.search_attributes == ("waterproof", "packable")
    assert text.color_hint == "neutral color to match your navy and white items"
    assert text.reason == "Rain is likely on 3 days and you own no rain layer"
    assert text.covers == "Friend's wedding (Dec 20), Boston trip (Dec 21, Dec 22)"


def test_color_hint_without_neutral_items() -> None:
    (gap, *_) = detect_gaps([need()], [])
    hint = describe_gap(gap, [make_item(1, primary_color="red")]).color_hint
    assert hint == "neutral color such as black, grey or navy"


@pytest.mark.parametrize(
    ("gap_type", "item", "level", "title", "attributes"),
    [
        ("missing_category", "shoes", None, "Shoes", ("comfortable for walking",)),
        ("formality", "shoes", 5, "Shoes", ("formal",)),
        ("missing_category", "top", None, "Top", ()),
        ("formality", "bottom", 4, "Bottoms", ("business or cocktail",)),
        ("formality", "formal_outfit", 3, "Suit or smart dress", ("smart casual",)),
        (
            "formality",
            "formal_outfit",
            5,
            "Dark formal suit, tuxedo or formal dress",
            ("formal",),
        ),
        (
            "weather",
            "light_rain_layer",
            None,
            "Light rain jacket",
            ("waterproof", "lightweight", "packable"),
        ),
    ],
)
def test_text_table(
    gap_type: str, item: str, level: int | None, title: str, attributes: tuple[str, ...]
) -> None:
    gap = Gap(
        type=GapType(gap_type),
        item=GapItem(item),
        formality=level,
        covers=({"plan": WEDDING, "day": date(2026, 12, 20)},),
    )
    text = describe_gap(gap, [])
    assert (text.title, text.search_attributes) == (title, attributes)
    assert "1 day" in text.reason and "1 days" not in text.reason
