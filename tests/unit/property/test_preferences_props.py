"""Properties of pair scores, ranking and the profile view (BR-R, BR-K, BR-Y)."""

from __future__ import annotations

import random
from itertools import combinations

from hypothesis import given
from hypothesis import strategies as st

from closetcast.domain.models import ClosetItem, ItemPair, Rating, RatingValue, StyleProfile
from closetcast.domain.preferences import (
    Preferences,
    build_profile_view,
    disliked_pairs,
    pair_scores,
    rank_items,
)
from tests.strategies.closet import profiles, ratings_over, tagged_closets

IDS = list(range(1, 9))


@given(ratings=ratings_over(IDS), seed=st.randoms(use_true_random=False))
def test_pair_scores_match_a_simple_count(ratings: list[Rating], seed: random.Random) -> None:
    expected = {}
    for low, high in combinations(IDS, 2):
        both = [r for r in ratings if low in r.outfit_key and high in r.outfit_key]
        ups = sum(r.value is RatingValue.UP for r in both)
        if 2 * ups != len(both):
            expected[ItemPair(low, high)] = 2 * ups - len(both)
    assert pair_scores(ratings) == expected
    shuffled = list(ratings)
    seed.shuffle(shuffled)
    assert pair_scores(shuffled) == expected


@st.composite
def ranking_cases(draw: st.DrawFn) -> tuple[list[ClosetItem], Preferences, set[int]]:
    items = draw(tagged_closets(allow_deleted=False))
    ids = [i.id for i in items]
    ratings = draw(ratings_over([*ids, 999] if ids else []))
    avoid = draw(profiles()).avoid_colors
    worn = draw(st.sets(st.sampled_from(ids))) if ids else set()
    return items, Preferences(pair_scores(ratings), frozenset(avoid)), worn


@given(case=ranking_cases(), seed=st.randoms(use_true_random=False))
def test_ranking_keeps_items_and_ignores_input_order(
    case: tuple[list[ClosetItem], Preferences, set[int]], seed: random.Random
) -> None:
    items, prefs, worn = case
    ranked = rank_items(items, prefs, worn)
    assert sorted(i.id for i in ranked) == sorted(i.id for i in items)
    shuffled = list(items)
    seed.shuffle(shuffled)
    assert rank_items(shuffled, prefs, worn) == ranked
    assert rank_items(ranked, prefs, worn) == ranked


@given(case=ranking_cases())
def test_more_disliked_pairs_never_rank_first(
    case: tuple[list[ClosetItem], Preferences, set[int]],
) -> None:
    items, prefs, worn = case
    ranked = rank_items(items, prefs, worn)
    ids = {i.id for i in items}

    def count(item_id: int) -> int:
        return sum(item_id in p for p in disliked_pairs(prefs.pair_scores, ids))

    def group(item: ClosetItem) -> tuple[bool, bool]:
        avoided = {item.primary_color, item.secondary_color} & prefs.avoid_colors
        return item.id in worn, bool(avoided)

    for first, second in combinations(ranked, 2):
        assert group(first) <= group(second)
        if group(first) == group(second):
            assert count(first.id) <= count(second.id)


@given(profile=profiles(), data=st.data())
def test_profile_view_limits(profile: StyleProfile, data: st.DataObject) -> None:
    items = data.draw(tagged_closets(min_size=1))
    ratings = data.draw(ratings_over([i.id for i in items], max_size=25))
    view = build_profile_view(profile, ratings, items)
    assert len(view.recent_comments) == min(10, sum(bool(r.comment) for r in ratings))
    assert all(len(c.comment) <= 300 for c in view.recent_comments)
    dates = [c.rated_on for c in view.recent_comments]
    assert dates == sorted(dates, reverse=True)
    active = {i.id for i in items if not i.deleted}
    scores = pair_scores(ratings)
    assert len(view.disliked_pairs) <= 20
    for pair in view.disliked_pairs:
        assert set(pair.item_ids) <= active
        assert scores[ItemPair(*pair.item_ids)] < 0
    assert "latitude" not in view.model_dump_json()
