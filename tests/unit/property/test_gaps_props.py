"""Properties of the gap finder (BR-P, BR-M)."""

from __future__ import annotations

import random

from hypothesis import given
from hypothesis import strategies as st

from closetcast.domain.gaps import describe_gap, detect_gaps
from closetcast.domain.models import (
    Category,
    ClosetItem,
    DailyWeather,
    DayNeeds,
    Gap,
    GapItem,
    GapSuggestion,
    GapType,
    Outfit,
    TemperatureSensitivity,
    WeatherNeedKind,
    WeatherNeeds,
)
from closetcast.domain.weather_rules import check_weather_fit, weather_needs
from closetcast.tools.search_links import build_search_link
from tests.strategies.closet import day_needs, tagged_closets
from tests.strategies.domain import daily_weathers, sensitivities
from tests.support.closet import make_item

needs_lists = st.lists(day_needs(), max_size=8)


def _best(items: list[ClosetItem], category: Category) -> int:
    return max((i.formality for i in items if i.category is category and not i.deleted), default=0)


@given(needs=needs_lists, items=tagged_closets())
def test_a_need_is_covered_exactly_when_it_is_unmet(
    needs: list[DayNeeds], items: list[ClosetItem]
) -> None:
    """Judge each day by hand, without the module's own helpers."""
    gaps = detect_gaps(needs, items)
    top, bottom, dress, shoes = (
        _best(items, c) for c in (Category.TOP, Category.BOTTOM, Category.DRESS, Category.SHOES)
    )
    outer = [i for i in items if i.category is Category.OUTERWEAR and not i.deleted]
    for need in needs:
        covering = {
            (g.type, g.item)
            for g in gaps
            if any(c.plan == need.plan and c.day == need.day for c in g.covers)
            and (g.type is not GapType.FORMALITY or g.formality == need.formality)
        }
        level = max(1, (need.formality or 1) - 1)
        shoes_gap = any(item is GapItem.SHOES for _, item in covering)
        body_gap = any(
            item in (GapItem.TOP, GapItem.BOTTOM, GapItem.FORMAL_OUTFIT) for _, item in covering
        )
        same_day = [n for n in needs if (n.plan, n.day) == (need.plan, need.day)]
        if len(same_day) == 1:
            assert shoes_gap == (shoes < level)
            assert body_gap == (dress < level and (top < level or bottom < level))
        if need.weather is not None:
            fits = [
                i
                for i in outer
                if (i.warmth <= 2 or "light" not in need.weather.value)
                and (i.rain_suitable or "rain" not in need.weather.value)
            ]
            assert ((GapType.WEATHER, GapItem(need.weather.value)) in covering) == (not fits)


def _kind(needs: WeatherNeeds) -> WeatherNeedKind | None:
    """BR-P2, written out from the rule text."""
    if needs.rain_layer_required:
        return (
            WeatherNeedKind.LIGHT_RAIN_LAYER
            if needs.light_layer_only
            else WeatherNeedKind.RAIN_LAYER
        )
    if needs.light_layer_only:
        return WeatherNeedKind.LIGHT_LAYER
    return WeatherNeedKind.OUTERWEAR if needs.outerwear_required else None


@given(
    weather=daily_weathers(),
    sensitivity=sensitivities,
    items=tagged_closets(),
    template=day_needs(),
)
def test_weather_gaps_equal_u1_unmet_needs(
    weather: DailyWeather,
    sensitivity: TemperatureSensitivity,
    items: list[ClosetItem],
    template: DayNeeds,
) -> None:
    kind = _kind(weather_needs(weather, sensitivity))
    gaps = detect_gaps([template.model_copy(update={"weather": kind})], items)
    bare = Outfit(item_ids=[10_000], explanation="no outerwear")
    unmet = check_weather_fit(bare, items, weather, sensitivity).unmet_needs
    assert [g.item.value for g in gaps if g.type is GapType.WEATHER] == [u.value for u in unmet]


def _item_for(gap: Gap) -> ClosetItem:
    if gap.type is GapType.WEATHER:
        return make_item(900, warmth=1, rain_suitable=True)
    category = "dress" if gap.item is GapItem.FORMAL_OUTFIT else gap.item.value
    return make_item(900, category=category, formality=5)


@given(needs=needs_lists.filter(bool), items=tagged_closets())
def test_buying_the_item_removes_the_gap(needs: list[DayNeeds], items: list[ClosetItem]) -> None:
    for gap in detect_gaps(needs, items):
        after = detect_gaps(needs, [*items, _item_for(gap)])
        assert (gap.type, gap.item, gap.formality) not in {
            (g.type, g.item, g.formality) for g in after
        }


@given(needs=needs_lists, items=tagged_closets(), seed=st.randoms(use_true_random=False))
def test_input_order_does_not_matter(
    needs: list[DayNeeds], items: list[ClosetItem], seed: random.Random
) -> None:
    expected = detect_gaps(needs, items)
    shuffled_needs, shuffled_items = list(needs), list(items)
    seed.shuffle(shuffled_needs)
    seed.shuffle(shuffled_items)
    assert detect_gaps(shuffled_needs, shuffled_items) == expected
    assert detect_gaps([*needs, *needs], items) == expected  # repeated needs merge


@given(needs=needs_lists, items=tagged_closets())
def test_gap_order_and_text(needs: list[DayNeeds], items: list[ClosetItem]) -> None:
    gaps = detect_gaps(needs, items)
    counts = [len(g.covers) for g in gaps]
    assert counts == sorted(counts, reverse=True)
    for gap in gaps:
        assert len(set(gap.covers)) == len(gap.covers)
        assert [c.day for c in gap.covers] == sorted(c.day for c in gap.covers)
        text = describe_gap(gap, items)
        assert text.title and text.reason and text.covers
        assert "SECRETPLAN" not in text.title + " ".join(text.search_attributes)
        suggestion = GapSuggestion(
            gap=gap,
            title=text.title,
            attributes=(*text.search_attributes, text.color_hint),
            reason=text.reason,
            covers_text=text.covers,
            search_url=build_search_link(text.title, text.search_attributes),
        )
        assert GapSuggestion.model_validate_json(suggestion.model_dump_json()) == suggestion
