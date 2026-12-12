"""Pair scores, ranking and the agent's profile view (BR-R, BR-K, BR-Y)."""

from __future__ import annotations

from closetcast.domain.models import Color, ItemPair, StyleProfile
from closetcast.domain.preferences import (
    Preferences,
    build_profile_view,
    disliked_pairs,
    pair_scores,
    rank_items,
)
from tests.support.closet import make_item, make_rating


def test_pair_scores_sum_over_outfits() -> None:
    ratings = [
        make_rating((1, 2, 3), up=True),
        make_rating((1, 2), up=False),
        make_rating((1, 3), up=True),
        make_rating((4,), up=False),
    ]
    assert pair_scores(ratings) == {ItemPair(1, 3): 2, ItemPair(2, 3): 1}


def test_rank_keys_in_order() -> None:
    items = [
        make_item(1),  # recently worn
        make_item(2, primary_color="red", secondary_color="orange"),  # avoided color
        make_item(3),  # disliked with 4
        make_item(4),  # disliked with 3, liked with 5
        make_item(5),  # liked with 4
        make_item(6),
    ]
    prefs = Preferences(
        pair_scores={ItemPair(3, 4): -5, ItemPair(4, 5): 1}, avoid_colors=frozenset({Color.ORANGE})
    )
    assert [i.id for i in rank_items(items, prefs, {1})] == [5, 6, 4, 3, 2, 1]


def test_pairs_outside_the_ranked_items_do_not_count() -> None:
    prefs = Preferences(pair_scores={ItemPair(1, 99): -3})
    assert [i.id for i in rank_items([make_item(2), make_item(1)], prefs)] == [1, 2]


def test_disliked_pairs_order() -> None:
    scores = {ItemPair(1, 2): -1, ItemPair(1, 3): -2, ItemPair(2, 3): 1, ItemPair(3, 9): -9}
    assert disliked_pairs(scores, {1, 2, 3}) == [ItemPair(1, 3), ItemPair(1, 2)]


def test_profile_view() -> None:
    items = [make_item(1), make_item(2, subcategory="boots", category="shoes")]
    items.append(make_item(3, subcategory="old coat", deleted=True))
    ratings = [
        make_rating((1, 2), up=False, comment="x" * 400, day=2),
        make_rating((1, 3), up=False, comment="too heavy", day=3),
        make_rating((2,), up=True, day=4),
    ]
    view = build_profile_view(StyleProfile(comfort_rules="no heels"), ratings, items)
    assert view.home_city is None
    assert view.comfort_rules == "no heels"
    assert [c.comment for c in view.recent_comments] == ["too heavy", "x" * 300]
    assert view.recent_comments[0].outfit == ("navy solid rain jacket", "navy solid old coat")
    # the pair with the deleted item is left out (BR-R5)
    assert [p.item_ids for p in view.disliked_pairs] == [(1, 2)]
    assert view.disliked_pairs[0].descriptions == ("navy solid rain jacket", "navy solid boots")
