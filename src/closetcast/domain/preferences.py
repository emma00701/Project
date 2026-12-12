"""Ratings as item-pair preferences, ranking and the agent's profile view (BR-R, BR-K, BR-Y)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import combinations

from closetcast.domain.models import (
    ClosetItem,
    Color,
    DislikedPair,
    ItemPair,
    RatedComment,
    Rating,
    RatingValue,
    StyleProfile,
    StyleProfileView,
)

MAX_COMMENTS = 10
MAX_COMMENT_CHARS = 300
MAX_DISLIKED_PAIRS = 20


@dataclass(frozen=True)
class Preferences:
    pair_scores: Mapping[ItemPair, int] = field(default_factory=dict)
    avoid_colors: frozenset[Color] = frozenset()


def pair_scores(ratings: Iterable[Rating]) -> dict[ItemPair, int]:
    """BR-R3, BR-R4: +1 or -1 for every pair of each rated outfit. Zero scores are left out."""
    scores: Counter[ItemPair] = Counter()
    for rating in ratings:
        change = 1 if rating.value is RatingValue.UP else -1
        for low, high in combinations(sorted(set(rating.outfit_key)), 2):
            scores[ItemPair(low, high)] += change
    return {pair: score for pair, score in scores.items() if score != 0}


def has_avoided_color(item: ClosetItem, avoid: Collection[Color]) -> bool:
    return item.primary_color in avoid or item.secondary_color in avoid


def rank_items(
    items: Iterable[ClosetItem],
    preferences: Preferences,
    recently_worn: Collection[int] = (),
) -> list[ClosetItem]:
    """Order items by the BR-K keys. Items are never added or removed (BR-R6)."""
    pool = list(items)
    ids = {item.id for item in pool}
    disliked: Counter[int] = Counter()
    liked: Counter[int] = Counter()
    for pair, score in preferences.pair_scores.items():
        if pair.low in ids and pair.high in ids:  # BR-K1
            (disliked if score < 0 else liked).update(pair)
    worn = set(recently_worn)
    return sorted(
        pool,
        key=lambda i: (
            i.id in worn,
            has_avoided_color(i, preferences.avoid_colors),
            disliked[i.id],
            -liked[i.id],
            i.id,
        ),
    )


def disliked_pairs(scores: Mapping[ItemPair, int], ids: Collection[int]) -> list[ItemPair]:
    """Disliked pairs whose two items are both in ``ids``: lowest score first, then IDs."""
    wanted = set(ids)
    found = [p for p, s in scores.items() if s < 0 and p.low in wanted and p.high in wanted]
    return sorted(found, key=lambda p: (scores[p], p))


def build_profile_view(
    profile: StyleProfile, ratings: Sequence[Rating], items: Iterable[ClosetItem]
) -> StyleProfileView:
    """BR-Y. ``items`` includes deleted ones, so old comments still name their clothes."""
    by_id = {item.id: item for item in items}
    active = [item.id for item in by_id.values() if not item.deleted]
    newest = sorted(ratings, key=lambda r: (r.rated_at, r.outfit_key), reverse=True)
    commented = [(r, r.comment) for r in newest if r.comment][:MAX_COMMENTS]
    pairs = disliked_pairs(pair_scores(ratings), active)[:MAX_DISLIKED_PAIRS]
    return StyleProfileView(
        styles=profile.styles,
        avoid_colors=profile.avoid_colors,
        comfort_rules=profile.comfort_rules,
        sensitivity=profile.sensitivity,
        unit=profile.unit,
        home_city=profile.home_city.display_name if profile.home_city else None,
        recent_comments=tuple(
            RatedComment(
                value=rating.value,
                comment=comment[:MAX_COMMENT_CHARS],
                outfit=tuple(by_id[i].description for i in rating.outfit_key if i in by_id),
                rated_on=rating.rated_at.date(),
            )
            for rating, comment in commented
        ),
        disliked_pairs=tuple(
            DislikedPair(
                item_ids=(p.low, p.high),
                descriptions=(by_id[p.low].description, by_id[p.high].description),
            )
            for p in pairs
        ),
    )
