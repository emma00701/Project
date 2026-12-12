"""Properties of U2 models, normalization and filters (PBT-02 to PBT-05)."""

from __future__ import annotations

from typing import Any

from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel

from closetcast.domain.closet import filter_items, page_order
from closetcast.domain.models import ClosetFilters, ClosetItem, ItemTags, TaggingResult
from tests.strategies.closet import (
    closet_filters,
    colors,
    day_needs,
    item_tags,
    profiles,
    ratings_over,
    tagged_closets,
    tagged_items,
)


@given(
    value=st.one_of(
        item_tags(),
        tagged_items(1),
        profiles(),
        ratings_over([1, 2, 3], max_size=1).filter(bool).map(lambda r: r[0]),
        day_needs(),
        closet_filters(),
        item_tags().map(lambda t: TaggingResult(is_clothing=True, tags=t)),
    )
)
def test_models_survive_json(value: BaseModel) -> None:
    assert type(value).model_validate_json(value.model_dump_json()) == value


@given(tags=item_tags())
def test_normalizing_twice_changes_nothing(tags: ItemTags) -> None:
    assert ItemTags.model_validate(tags.model_dump(mode="json")) == tags


@given(tags=item_tags())
def test_normalized_tags(tags: ItemTags) -> None:
    assert tags.secondary_color != tags.primary_color
    assert list(tags.seasons) == sorted(set(tags.seasons), key=list(type(tags.seasons[0])).index)
    if tags.subcategory is not None:
        assert 1 <= len(tags.subcategory) <= 40
        assert tags.subcategory == " ".join(tags.subcategory.split())
        assert all(c.isalnum() or c in " -'&/" for c in tags.subcategory)


def _naive(item: ClosetItem, f: ClosetFilters) -> bool:
    checks = [
        not item.deleted,
        not f.categories or item.category in f.categories,
        not f.colors or item.primary_color in f.colors or item.secondary_color in f.colors,
        not f.seasons or any(s in f.seasons for s in item.seasons),
        (f.formality_min or 1) <= item.formality <= (f.formality_max or 5),
        (f.warmth_min or 1) <= item.warmth <= (f.warmth_max or 5),
        item.rain_suitable or not f.rain_suitable,
    ]
    return all(checks)


@given(items=tagged_closets(), filters=closet_filters())
def test_filters_equal_a_plain_check(items: list[ClosetItem], filters: ClosetFilters) -> None:
    assert filter_items(items, filters) == [i for i in items if _naive(i, filters)]


@given(items=tagged_closets(), filters=closet_filters(), color=colors)
def test_adding_a_filter_never_adds_items(
    items: list[ClosetItem], filters: ClosetFilters, color: Any
) -> None:
    looser = filters.model_copy(update={"colors": ()})
    stricter = filters.model_copy(update={"colors": (color,)})
    kept = {i.id for i in filter_items(items, stricter)}
    assert kept <= {i.id for i in filter_items(items, looser)}


@given(items=tagged_closets())
def test_page_order_keeps_every_item_and_is_stable(items: list[ClosetItem]) -> None:
    ordered = page_order(items)
    assert sorted(i.id for i in ordered) == sorted(i.id for i in items)
    assert page_order(reversed(ordered)) == ordered
