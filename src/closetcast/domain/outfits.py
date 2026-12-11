"""Outfit ownership guardrail (BR-V; US-9.2). Security-critical: fail closed."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from closetcast.domain.errors import OutfitValidationError
from closetcast.domain.models import ClosetItem, Outfit


def owned_ids(items: Iterable[ClosetItem]) -> set[int]:
    """IDs that may appear in an outfit: existing, non-deleted closet items (BR-V1)."""
    return {item.id for item in items if not item.deleted}


def outfit_problems(outfit: Outfit, closet_item_ids: Iterable[int]) -> list[str]:
    """Every ownership problem in the outfit, all reported together (BR-V3).

    ``closet_item_ids`` must contain only non-deleted items (see ``owned_ids``).
    """
    owned = set(closet_item_ids)
    problems: list[str] = []
    unknown = sorted({item_id for item_id in outfit.item_ids if item_id not in owned})
    if unknown:
        problems.append(f"UNKNOWN_CLOSET_ITEM: items not in the closet: {unknown}")
    counts = Counter(outfit.item_ids)
    repeated = sorted(item_id for item_id, n in counts.items() if n > 1)
    if repeated:
        problems.append(f"DUPLICATE_CLOSET_ITEM: items listed more than once: {repeated}")
    return problems


def validate_outfit(outfit: Outfit, closet_item_ids: Iterable[int]) -> Outfit:
    """Return the outfit if every ID is owned and unique; otherwise raise.

    The raised error's ``problems`` lists every issue (BR-V3). Details are for the
    agent and logs only (BR-V6).
    """
    problems = outfit_problems(outfit, closet_item_ids)
    if problems:
        code = (
            "UNKNOWN_CLOSET_ITEM"
            if problems[0].startswith("UNKNOWN_CLOSET_ITEM")
            else "DUPLICATE_CLOSET_ITEM"
        )
        raise OutfitValidationError(problems, code=code)
    return outfit
