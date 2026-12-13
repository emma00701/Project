"""Formality against an event's dress-code level (U3 BR-FO1 to BR-FO5; U2 BR-P5). Pure.

Core items (tops, the bottom or dress, shoes, outerwear) may be at most one level below
the guidance level. A lower item is allowed only when nothing owned for that part meets
the level and it is the most formal owned item for that part (BR-FO3).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from closetcast.domain.gaps import FORMALITY_TOLERANCE
from closetcast.domain.models import Category, ClosetItem


class Part(StrEnum):
    BODY = "body"
    SHOES = "shoes"
    OUTERWEAR = "outerwear"


_PART = {
    Category.TOP: Part.BODY,
    Category.BOTTOM: Part.BODY,
    Category.DRESS: Part.BODY,
    Category.SHOES: Part.SHOES,
    Category.OUTERWEAR: Part.OUTERWEAR,
}


@dataclass(frozen=True)
class FormalityIssue:
    item_id: int
    part: Part
    formality: int
    allowed: bool

    def __str__(self) -> str:
        return (
            f"BELOW_DRESS_CODE: item {self.item_id} (formality {self.formality}) is too "
            f"casual, and the closet has a more formal choice for the {self.part.value}"
        )


@dataclass(frozen=True)
class FormalityResult:
    level: int
    issues: list[FormalityIssue] = field(default_factory=list)

    @property
    def problems(self) -> list[FormalityIssue]:
        """Issues not allowed by BR-FO3."""
        return [issue for issue in self.issues if not issue.allowed]

    @property
    def below_dress_code(self) -> bool:
        """BR-FO4, BR-RF4: any core item below the tolerance."""
        return bool(self.issues)


def _best(owned: Sequence[ClosetItem], category: Category) -> int:
    return max((i.formality for i in owned if i.category is category), default=0)


def formality_issues(
    item_ids: Iterable[int], items: Iterable[ClosetItem], level: int
) -> FormalityResult:
    closet = list(items)
    by_id = {item.id: item for item in closet}
    owned = [item for item in closet if not item.deleted]
    enough = level - FORMALITY_TOLERANCE

    best = {category: _best(owned, category) for category in _PART}
    body_option = best[Category.DRESS] >= enough or (
        best[Category.TOP] >= enough and best[Category.BOTTOM] >= enough
    )
    part_met = {
        Part.BODY: body_option,
        Part.SHOES: best[Category.SHOES] >= enough,
        Part.OUTERWEAR: best[Category.OUTERWEAR] >= enough,
    }

    issues: list[FormalityIssue] = []
    for item_id in dict.fromkeys(item_ids):
        item = by_id.get(item_id)
        if item is None or item.category not in _PART or item.formality >= enough:
            continue
        part = _PART[item.category]
        allowed = not part_met[part] and item.formality >= best[item.category]
        issues.append(FormalityIssue(item.id, part, item.formality, allowed))
    return FormalityResult(level=level, issues=issues)
