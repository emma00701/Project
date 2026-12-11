"""Properties of the ownership guardrail (PBT-03 invariants; US-9.2)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from closetcast.domain.errors import OutfitValidationError
from closetcast.domain.models import ClosetItem, Outfit
from closetcast.domain.outfits import outfit_problems, owned_ids, validate_outfit
from tests.strategies.domain import closets

ids = st.integers(min_value=1, max_value=2_000)


@given(data=st.data(), closet=closets(min_size=1))
def test_owned_unique_outfits_always_pass(data: st.DataObject, closet: list[ClosetItem]) -> None:
    owned = sorted(owned_ids(closet))
    if not owned:
        return
    chosen = data.draw(st.lists(st.sampled_from(owned), min_size=1, max_size=10, unique=True))
    outfit = Outfit(item_ids=chosen, explanation="x")
    assert validate_outfit(outfit, owned) is outfit


@given(closet=closets(), item_ids=st.lists(ids, min_size=1, max_size=10))
def test_passes_iff_every_id_owned_and_unique(
    closet: list[ClosetItem], item_ids: list[int]
) -> None:
    owned = owned_ids(closet)
    outfit = Outfit(item_ids=item_ids, explanation="x")
    should_pass = set(item_ids) <= owned and len(set(item_ids)) == len(item_ids)
    if should_pass:
        validate_outfit(outfit, owned)
    else:
        with pytest.raises(OutfitValidationError) as exc:
            validate_outfit(outfit, owned)
        assert exc.value.problems == outfit_problems(outfit, owned)


@given(closet=closets())
def test_deleted_items_are_never_owned(closet: list[ClosetItem]) -> None:
    owned = owned_ids(closet)
    assert all(i.id not in owned for i in closet if i.deleted)
    assert all(i.id in owned for i in closet if not i.deleted)


@given(closet=closets(), item_ids=st.lists(ids, min_size=1, max_size=10), data=st.data())
def test_order_does_not_matter(
    closet: list[ClosetItem], item_ids: list[int], data: st.DataObject
) -> None:
    """Commutativity: any permutation of the IDs gives the same verdict and problems."""
    owned = owned_ids(closet)
    shuffled = data.draw(st.permutations(item_ids))
    a = outfit_problems(Outfit(item_ids=item_ids, explanation="x"), owned)
    b = outfit_problems(Outfit(item_ids=list(shuffled), explanation="x"), owned)
    assert a == b
