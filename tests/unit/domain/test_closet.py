"""Item tags, descriptions and filters (BR-I, BR-Q)."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from closetcast.domain.closet import filter_items, page_order, tags_of
from closetcast.domain.models import (
    ClosetFilters,
    ClosetItem,
    Color,
    ItemTags,
    Season,
    TaggingResult,
)
from tests.support.closet import make_item, make_tags


def test_description_examples() -> None:
    assert make_tags().description == "navy solid rain jacket"
    tags = make_tags(
        category="top",
        subcategory=None,
        primary_color="light_blue",
        secondary_color="white",
        pattern="striped",
    )
    assert tags.description == "light blue and white striped top"
    assert make_tags(pattern="other", subcategory="scarf").description == "navy patterned scarf"


def test_core_item_without_tags_has_a_description() -> None:
    item = ClosetItem(id=1, category="top", warmth=1, rain_suitable=False, formality=1)
    assert item.description == "top"


def test_normalization() -> None:
    tags = make_tags(
        subcategory="  rain \t jacket ",
        secondary_color="navy",
        seasons=["winter", "spring", "winter"],
    )
    assert tags.subcategory == "rain jacket"
    assert tags.secondary_color is None
    assert tags.seasons == (Season.SPRING, Season.WINTER)
    assert make_tags(subcategory="   ").subcategory is None
    assert make_tags(subcategory="men’s t-shirt").subcategory == "men's t-shirt"


@pytest.mark.parametrize(
    "bad",
    [
        {"subcategory": "x" * 41},
        {"subcategory": "<script>"},
        {"subcategory": "a;b"},
        {"category": "hat"},
        {"primary_color": "teal"},
        {"pattern": "dots"},
        {"formality": 0},
        {"formality": 6},
        {"warmth": 6},
        {"seasons": []},
        {"brand": "x"},
    ],
)
def test_invalid_tags_are_rejected(bad: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        make_tags(**bad)


def test_tagging_result_needs_tags_exactly_for_clothing() -> None:
    assert TaggingResult(is_clothing=False).tags is None
    assert TaggingResult(is_clothing=True, tags=make_tags()).tags is not None
    with pytest.raises(ValidationError):
        TaggingResult(is_clothing=True)
    with pytest.raises(ValidationError):
        TaggingResult(is_clothing=False, tags=make_tags())


def test_tags_of_item() -> None:
    tags: ItemTags = make_tags(secondary_color="white")
    assert tags_of(make_item(3, secondary_color="white")) == tags


def test_filters_combine() -> None:
    items = [
        make_item(1, category="top", primary_color="red", secondary_color="navy", formality=2),
        make_item(2, category="top", primary_color="green", formality=4),
        make_item(3, category="shoes", primary_color="navy", formality=4, rain_suitable=False),
        make_item(4, category="shoes", primary_color="navy", deleted=True),
    ]

    def ids(**filters: Any) -> list[int]:
        return [i.id for i in filter_items(items, ClosetFilters(**filters))]

    assert ids() == [1, 2, 3]  # deleted items never appear
    assert ids(categories=["top", "shoes"]) == [1, 2, 3]
    assert ids(colors=[Color.NAVY]) == [1, 3]  # primary or secondary
    assert ids(categories=["top"], colors=["navy"]) == [1]
    assert ids(formality_min=3) == [2, 3]
    assert ids(formality_max=3) == [1]
    assert ids(warmth_min=4) == [] and ids(warmth_max=2) == []
    assert ids(seasons=["summer"]) == []
    assert ids(rain_suitable=True) == [1, 2]
    assert ids(rain_suitable=False) == [1, 2, 3]


def test_filter_range_must_be_ordered() -> None:
    with pytest.raises(ValidationError):
        ClosetFilters(formality_min=4, formality_max=2)


def test_page_order_is_newest_first_then_higher_id() -> None:
    items = [make_item(1, day=1), make_item(2, day=3), make_item(3, day=1)]
    assert [i.id for i in page_order(items)] == [2, 3, 1]
