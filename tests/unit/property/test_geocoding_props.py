"""Geocoding input and qualifier properties (PBT-03)."""

from __future__ import annotations

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from closetcast.domain.errors import ValidationFailedError
from closetcast.domain.geocoding_rules import (
    GeoCandidate,
    cache_key,
    normalize_city_input,
    select_result,
    split_query,
)

words = st.text(alphabet=st.characters(categories=["L"]), min_size=1, max_size=15)
city_text = st.text(alphabet=st.sampled_from("abcXYZéü ,.'-"), max_size=120)
candidates = st.builds(
    GeoCandidate,
    name=words,
    region=st.one_of(st.none(), words),
    country=words,
    latitude=st.just(0.0),
    longitude=st.just(0.0),
)


@given(text=city_text)
def test_normalize_is_idempotent_or_rejects(text: str) -> None:
    try:
        once = normalize_city_input(text)
    except ValidationFailedError:
        return
    assert normalize_city_input(once) == once
    assert once == once.strip() and "  " not in once
    assert cache_key(once) == cache_key(cache_key(once))


@given(text=st.text(min_size=101, max_size=200, alphabet="ab"))
def test_too_long_is_rejected(text: str) -> None:
    with pytest.raises(ValidationFailedError):
        normalize_city_input(text)


@given(name=words, qualifier=words)
def test_split_query_round_trip(name: str, qualifier: str) -> None:
    assert split_query(f"{name}, {qualifier}") == (name, qualifier)


@given(cands=st.lists(candidates, min_size=1, max_size=8), data=st.data())
def test_selected_candidate_matches_qualifier(
    cands: list[GeoCandidate], data: st.DataObject
) -> None:
    target = data.draw(st.sampled_from(cands))
    qualifier = target.country[: data.draw(st.integers(1, len(target.country)))]
    assume(qualifier.strip())
    chosen = select_result(cands, qualifier)
    assert chosen is not None
    fields = [f for f in (chosen.region, chosen.country) if f]
    assert any(f.casefold().startswith(qualifier.casefold()) for f in fields)
    assert cands.index(chosen) <= cands.index(target)


@given(cands=st.lists(candidates, max_size=8))
def test_no_qualifier_picks_top(cands: list[GeoCandidate]) -> None:
    assert select_result(cands, None) == (cands[0] if cands else None)
