"""Gap suggestions for plans and for the gaps page (EPIC-7). No AI is called (BR-X1)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from closetcast.db.closet import ClosetRepository
from closetcast.domain.clock import Clock
from closetcast.domain.gaps import describe_gap, detect_gaps
from closetcast.domain.models import DayNeeds, GapSuggestion
from closetcast.services.plan_sources import PlanSources
from closetcast.tools.search_links import build_search_link


@dataclass(frozen=True)
class GapReport:
    has_plans: bool
    suggestions: list[GapSuggestion]


class GapService:
    def __init__(self, closet: ClosetRepository, plans: PlanSources, clock: Clock) -> None:
        self._closet = closet
        self._plans = plans
        self._clock = clock

    def find(self, needs: Sequence[DayNeeds]) -> list[GapSuggestion]:
        """For U3 and U4 while planning: save the result with the plan (BR-M4)."""
        if not needs:
            return []
        items = self._closet.all_items()
        suggestions = []
        for gap in detect_gaps(needs, items):
            text = describe_gap(gap, items)
            suggestions.append(
                GapSuggestion(
                    gap=gap,
                    title=text.title,
                    attributes=(*text.search_attributes, text.color_hint),
                    reason=text.reason,
                    covers_text=text.covers,
                    search_url=build_search_link(text.title, text.search_attributes),
                )
            )
        return suggestions

    def upcoming(self) -> GapReport:
        """For the gaps page: worked out from the current closet each time (BR-M4)."""
        needs = self._plans.upcoming_needs(self._clock.today())
        return GapReport(has_plans=bool(needs), suggestions=self.find(needs))
