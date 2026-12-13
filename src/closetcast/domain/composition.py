"""Outfit composition (U3 BR-CO1 to BR-CO11; D8; Q1 to Q3). Pure functions.

Items are judged by their stored category, never reclassified (BR-CO10). IDs not found
in ``items`` are skipped; ownership is ``validate_outfit``'s job (BR-CO8).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum

from closetcast.domain.models import Category, ClosetItem, MissingCategory

MAX_TOPS = 2
MAX_ACCESSORIES = 3


class CompositionCode(StrEnum):
    BOTTOM_AND_DRESS = "BOTTOM_AND_DRESS"
    TOO_MANY_BOTTOMS = "TOO_MANY_BOTTOMS"
    TOO_MANY_DRESSES = "TOO_MANY_DRESSES"
    TOO_MANY_TOPS = "TOO_MANY_TOPS"
    TOO_MANY_SHOES = "TOO_MANY_SHOES"
    TOO_MANY_OUTERWEAR = "TOO_MANY_OUTERWEAR"
    TOO_MANY_ACCESSORIES = "TOO_MANY_ACCESSORIES"
    MISSING_TOP = "MISSING_TOP"
    MISSING_BODY = "MISSING_BODY"
    MISSING_SHOES = "MISSING_SHOES"
    OUTERWEAR_NOT_NEEDED = "OUTERWEAR_NOT_NEEDED"


@dataclass(frozen=True)
class OutfitNeeds:
    """What the day allows (BR-CO4).

    ``weather_requires_outerwear``: U1's ``WeatherNeeds.outerwear_required``.
    ``light_layer_allowed``: the guide's ``jacket_allowed`` or the place-of-worship
    allowance (BR-CO11). A permission only, never a requirement.
    """

    weather_requires_outerwear: bool
    light_layer_allowed: bool = False


@dataclass(frozen=True)
class CompositionIssue:
    code: CompositionCode
    message: str  # for the agent and logs only; item IDs, never user text

    def __str__(self) -> str:
        return f"{self.code.value}: {self.message}"


def _worn(item_ids: Iterable[int], items: Iterable[ClosetItem]) -> list[ClosetItem]:
    by_id = {item.id: item for item in items}
    return [by_id[i] for i in dict.fromkeys(item_ids) if i in by_id]


def _ids(items: Iterable[ClosetItem], category: Category) -> list[int]:
    return sorted(item.id for item in items if item.category is category)


def _owned(items: Iterable[ClosetItem]) -> set[Category]:
    return {item.category for item in items if not item.deleted}


def _is_dress_outfit(counts: Counter[Category]) -> bool:
    return counts[Category.DRESS] > 0 and counts[Category.BOTTOM] == 0


def check_composition(
    item_ids: Sequence[int], items: Iterable[ClosetItem], needs: OutfitNeeds
) -> list[CompositionIssue]:
    """Every composition issue of the outfit, all reported together (BR-CO1 to BR-CO6)."""
    closet = list(items)
    worn = _worn(item_ids, closet)
    counts = Counter(item.category for item in worn)
    owned = _owned(closet)
    issues: list[CompositionIssue] = []

    def add(code: CompositionCode, message: str) -> None:
        issues.append(CompositionIssue(code, message))

    bottoms, dresses = counts[Category.BOTTOM], counts[Category.DRESS]
    if bottoms and dresses:
        add(
            CompositionCode.BOTTOM_AND_DRESS,
            f"use a bottom or a dress, not both: {_ids(worn, Category.BOTTOM)} and "
            f"{_ids(worn, Category.DRESS)}",
        )
    if bottoms > 1:
        add(CompositionCode.TOO_MANY_BOTTOMS, f"one bottom only: {_ids(worn, Category.BOTTOM)}")
    if dresses > 1:
        add(CompositionCode.TOO_MANY_DRESSES, f"one dress only: {_ids(worn, Category.DRESS)}")
    if counts[Category.TOP] > MAX_TOPS:
        add(CompositionCode.TOO_MANY_TOPS, f"at most 2 tops: {_ids(worn, Category.TOP)}")
    if counts[Category.SHOES] > 1:
        add(CompositionCode.TOO_MANY_SHOES, f"one pair of shoes: {_ids(worn, Category.SHOES)}")
    if counts[Category.ACCESSORY] > MAX_ACCESSORIES:
        add(
            CompositionCode.TOO_MANY_ACCESSORIES,
            f"at most 3 accessories: {_ids(worn, Category.ACCESSORY)}",
        )

    outerwear = [item for item in worn if item.category is Category.OUTERWEAR]
    if len(outerwear) > 1:
        add(
            CompositionCode.TOO_MANY_OUTERWEAR,
            f"at most one outerwear: {_ids(worn, Category.OUTERWEAR)}",
        )
    if outerwear and not needs.weather_requires_outerwear:
        if not needs.light_layer_allowed:
            add(
                CompositionCode.OUTERWEAR_NOT_NEEDED,
                f"the weather doesn't need outerwear: {_ids(outerwear, Category.OUTERWEAR)}",
            )
        else:
            heavy = sorted(item.id for item in outerwear if not item.is_light_layer)
            if heavy:
                add(
                    CompositionCode.OUTERWEAR_NOT_NEEDED,
                    f"only a light layer (warmth 1 to 2) is allowed today: {heavy}",
                )

    if counts[Category.SHOES] == 0 and Category.SHOES in owned:
        add(CompositionCode.MISSING_SHOES, "add a pair of shoes from the closet")
    if bottoms == 0 and dresses == 0 and owned & {Category.BOTTOM, Category.DRESS}:
        add(CompositionCode.MISSING_BODY, "add a bottom or a dress from the closet")
    if not _is_dress_outfit(counts) and counts[Category.TOP] == 0 and Category.TOP in owned:
        add(CompositionCode.MISSING_TOP, "add a top from the closet")
    return issues


def missing_categories(
    item_ids: Sequence[int], items: Iterable[ClosetItem]
) -> list[MissingCategory]:
    """Required kinds the outfit lacks because the closet has none (BR-CO7; Q3)."""
    closet = list(items)
    counts = Counter(item.category for item in _worn(item_ids, closet))
    owned = _owned(closet)
    missing: list[MissingCategory] = []
    if counts[Category.TOP] == 0 and not _is_dress_outfit(counts) and Category.TOP not in owned:
        missing.append(MissingCategory.TOP)
    no_body = counts[Category.BOTTOM] == 0 and counts[Category.DRESS] == 0
    if no_body and not owned & {Category.BOTTOM, Category.DRESS}:
        missing.append(MissingCategory.BODY)
    if counts[Category.SHOES] == 0 and Category.SHOES not in owned:
        missing.append(MissingCategory.SHOES)
    return missing


CORE_CATEGORIES = frozenset({Category.TOP, Category.BOTTOM, Category.DRESS, Category.SHOES})


def core_items(item_ids: Iterable[int], items: Iterable[ClosetItem]) -> frozenset[int]:
    """The tops, bottom or dress, and shoes of an outfit (BR-AL2)."""
    return frozenset(i.id for i in _worn(item_ids, items) if i.category in CORE_CATEGORIES)


def alternative_differs(
    primary: Iterable[int], alternative: Iterable[int], items: Iterable[ClosetItem]
) -> bool:
    """BR-AL2: changing only accessories or outerwear is not a different outfit."""
    closet = list(items)
    return core_items(primary, closet) != core_items(alternative, closet)
