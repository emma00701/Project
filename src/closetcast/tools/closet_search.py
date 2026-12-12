"""Agent tool ``search_closet``: ranked owned items (BR-K; FR-2.3, FR-9.1). Read-only."""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Awaitable, Callable
from datetime import timedelta

from closetcast.db.closet import ClosetRepository
from closetcast.db.profile import ProfileRepository
from closetcast.domain.clock import Clock
from closetcast.domain.closet import filter_items
from closetcast.domain.errors import ClosetEmptyError
from closetcast.domain.models import (
    Category,
    ClosetFilters,
    ClosetItem,
    ClosetItemSummary,
    ClosetSearchResult,
)
from closetcast.domain.preferences import (
    Preferences,
    disliked_pairs,
    has_avoided_color,
    pair_scores,
    rank_items,
)

MAX_PER_CATEGORY = 10  # BR-K3
RECENT_DAYS = 3  # A3: items worn in the last 3 days rank lower

SEARCH_CLOSET_DESCRIPTION = (
    "Search the user's own clothes. Returns at most 10 items per category, best matches "
    "for the user first, and the number of matches left out. Do not combine two items "
    "listed together in disliked_pairs. Use the filters to look for something specific."
)


class ClosetSearch:
    def __init__(self, closet: ClosetRepository, profiles: ProfileRepository, clock: Clock) -> None:
        self._closet = closet
        self._profiles = profiles
        self._clock = clock

    def _rank(self, filters: ClosetFilters) -> tuple[list[ClosetItem], Preferences, frozenset[int]]:
        items = self._closet.all_items()
        if not items:
            raise ClosetEmptyError()
        preferences = Preferences(
            pair_scores=pair_scores(self._profiles.ratings()),
            avoid_colors=frozenset(self._profiles.get_profile().avoid_colors),
        )
        since = self._clock.today() - timedelta(days=RECENT_DAYS)
        worn = frozenset(self._profiles.worn_since(since))
        return rank_items(filter_items(items, filters), preferences, worn), preferences, worn

    def ranked(self, filters: ClosetFilters | None = None) -> list[ClosetItem]:
        """Every match, best first. Raises CLOSET_EMPTY."""
        return self._rank(filters or ClosetFilters())[0]

    def search(self, filters: ClosetFilters) -> ClosetSearchResult:
        """BR-K3 to BR-K5. No match gives an empty result, not an error."""
        ranked, preferences, worn = self._rank(filters)
        kept: list[ClosetItem] = []
        per_category: Counter[Category] = Counter()
        for item in ranked:
            if per_category[item.category] < MAX_PER_CATEGORY:
                per_category[item.category] += 1
                kept.append(item)
        pairs = disliked_pairs(preferences.pair_scores, {item.id for item in kept})
        return ClosetSearchResult(
            items=tuple(
                ClosetItemSummary(
                    id=item.id,
                    description=item.description,
                    category=item.category,
                    warmth=item.warmth,
                    formality=item.formality,
                    rain_suitable=item.rain_suitable,
                    seasons=item.seasons,
                    recently_worn=item.id in worn,
                    avoided_color=has_avoided_color(item, preferences.avoid_colors),
                )
                for item in kept
            ),
            disliked_pairs=tuple((p.low, p.high) for p in pairs),
            omitted=len(ranked) - len(kept),
        )


def make_closet_search_tool(
    search: ClosetSearch,
) -> Callable[[ClosetFilters], Awaitable[ClosetSearchResult]]:
    async def run(args: ClosetFilters) -> ClosetSearchResult:
        return await asyncio.to_thread(search.search, args)

    return run
