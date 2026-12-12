"""Small builders for closet tests. Defaults describe a navy rain jacket."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from closetcast.domain.models import ClosetItem, ItemTags, Rating, RatingValue


def make_tags(**changes: Any) -> ItemTags:
    values: dict[str, Any] = {
        "category": "outerwear",
        "subcategory": "rain jacket",
        "primary_color": "navy",
        "pattern": "solid",
        "formality": 2,
        "warmth": 3,
        "seasons": ["spring", "fall"],
        "rain_suitable": True,
    }
    return ItemTags.model_validate(values | changes)


def make_item(item_id: int, *, deleted: bool = False, day: int = 1, **changes: Any) -> ClosetItem:
    at = datetime(2026, 12, day, tzinfo=UTC)
    return ClosetItem(
        id=item_id,
        deleted=deleted,
        created_at=at,
        updated_at=at,
        **make_tags(**changes).model_dump(),
    )


def make_rating(ids: tuple[int, ...], up: bool, comment: str | None = None, day: int = 1) -> Rating:
    return Rating(
        outfit_key=ids,
        value=RatingValue.UP if up else RatingValue.DOWN,
        comment=comment,
        rated_at=datetime(2026, 12, day, tzinfo=UTC),
    )
