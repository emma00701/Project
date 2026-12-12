"""Contracts that U3 and U4 implement over their saved plans (logical-components 3).

Several sources can be registered. An item counts as used if any source uses it, and the
needs of all sources are combined. Until U3 and U4 register theirs, there are no plans.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import Protocol

from closetcast.domain.models import DayNeeds


class PlanUsage(Protocol):
    def is_item_used(self, item_id: int) -> bool:
        """Does a saved plan show this item?"""
        ...


class PlanNeedsSource(Protocol):
    def upcoming_needs(self, today: date) -> Sequence[DayNeeds]:
        """Needs of every saved plan-day dated ``today`` or later."""
        ...


class PlanSources:
    def __init__(self) -> None:
        self._usage: list[PlanUsage] = []
        self._needs: list[PlanNeedsSource] = []

    def add_usage(self, source: PlanUsage) -> None:
        self._usage.append(source)

    def add_needs(self, source: PlanNeedsSource) -> None:
        self._needs.append(source)

    def is_item_used(self, item_id: int) -> bool:
        return any(source.is_item_used(item_id) for source in self._usage)

    def upcoming_needs(self, today: date) -> list[DayNeeds]:
        """BR-M3: past days never count, even if a source returns them."""
        return [n for source in self._needs for n in source.upcoming_needs(today) if n.day >= today]
