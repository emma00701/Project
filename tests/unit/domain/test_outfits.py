"""Outfit ownership guardrail examples (BR-V; US-9.2)."""

from __future__ import annotations

import pytest

from closetcast.domain.errors import OutfitValidationError
from closetcast.domain.models import Outfit
from closetcast.domain.outfits import outfit_problems, owned_ids, validate_outfit
from tests.unit.domain.helpers import item


def outfit(*ids: int) -> Outfit:
    return Outfit(item_ids=list(ids), explanation="test")


def test_owned_ids_excludes_deleted_items() -> None:
    assert owned_ids([item(1), item(2, deleted=True), item(3)]) == {1, 3}


def test_valid_outfit_is_returned_unchanged() -> None:
    o = outfit(1, 3)
    assert validate_outfit(o, {1, 2, 3}) is o


def test_unknown_item_is_rejected() -> None:
    with pytest.raises(OutfitValidationError) as exc:
        validate_outfit(outfit(1, 99), {1, 2})
    assert exc.value.code == "UNKNOWN_CLOSET_ITEM"
    assert "99" in exc.value.problems[0]


def test_deleted_item_counts_as_unknown() -> None:
    ids = owned_ids([item(1), item(2, deleted=True)])
    with pytest.raises(OutfitValidationError) as exc:
        validate_outfit(outfit(1, 2), ids)
    assert exc.value.code == "UNKNOWN_CLOSET_ITEM"


def test_duplicate_item_is_rejected() -> None:
    with pytest.raises(OutfitValidationError) as exc:
        validate_outfit(outfit(1, 1), {1})
    assert exc.value.code == "DUPLICATE_CLOSET_ITEM"


def test_all_problems_are_reported_together() -> None:
    problems = outfit_problems(outfit(1, 1, 7), {1})
    assert len(problems) == 2
    assert problems[0].startswith("UNKNOWN_CLOSET_ITEM")
    assert problems[1].startswith("DUPLICATE_CLOSET_ITEM")


def test_empty_closet_rejects_everything() -> None:
    with pytest.raises(OutfitValidationError):
        validate_outfit(outfit(1), set())


def test_internal_detail_is_not_the_user_message() -> None:
    with pytest.raises(OutfitValidationError) as exc:
        validate_outfit(outfit(42), {1})
    assert "42" not in exc.value.message
    assert exc.value.internal is not None and "42" in exc.value.internal
