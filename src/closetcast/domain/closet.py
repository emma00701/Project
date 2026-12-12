"""Closet rules: labels, tags of an item, filters and the closet page order (BR-I, BR-Q)."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime

from closetcast.domain.models import ClosetFilters, ClosetItem, ItemTags

FORMALITY_LABELS: dict[int, str] = {
    1: "very casual",
    2: "casual",
    3: "smart casual",
    4: "business or cocktail",
    5: "formal",
}
WARMTH_LABELS: dict[int, str] = {
    1: "very light",
    2: "light",
    3: "medium",
    4: "warm",
    5: "very warm",
}

_EARLIEST = datetime.min.replace(tzinfo=UTC)


def label(value: str) -> str:
    """Words for an enum value: ``light_blue`` is shown as "light blue"."""
    return value.replace("_", " ")


def tags_of(item: ClosetItem) -> ItemTags:
    """The editable tags of a stored item. Stored items always have the required ones."""
    return ItemTags.model_validate({name: getattr(item, name) for name in ItemTags.model_fields})


def matches(item: ClosetItem, filters: ClosetFilters) -> bool:
    """BR-Q1, BR-Q2: filters combine with AND, the values inside one filter with OR."""
    if item.deleted:
        return False
    if filters.categories and item.category not in filters.categories:
        return False
    if filters.colors and not {item.primary_color, item.secondary_color} & set(filters.colors):
        return False
    if filters.seasons and not set(item.seasons) & set(filters.seasons):
        return False
    if filters.formality_min is not None and item.formality < filters.formality_min:
        return False
    if filters.formality_max is not None and item.formality > filters.formality_max:
        return False
    if filters.warmth_min is not None and item.warmth < filters.warmth_min:
        return False
    if filters.warmth_max is not None and item.warmth > filters.warmth_max:
        return False
    return not filters.rain_suitable or item.rain_suitable


def filter_items(items: Iterable[ClosetItem], filters: ClosetFilters) -> list[ClosetItem]:
    return [item for item in items if matches(item, filters)]


def page_order(items: Iterable[ClosetItem]) -> list[ClosetItem]:
    """BR-Q3: newest first, then higher ID first."""
    return sorted(items, key=lambda i: (i.created_at or _EARLIEST, i.id), reverse=True)
