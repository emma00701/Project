"""Sample plans until U3 and U4 store real ones (PlanUsage, PlanNeedsSource)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date

from closetcast.domain.models import DayNeeds, PlanKind, PlanRef, WeatherNeedKind

TRIP = PlanRef(kind=PlanKind.TRIP, id=1, label="Boston trip")
WEDDING = PlanRef(kind=PlanKind.OCCASION, id=3, label="Friend's <b>wedding</b>")


@dataclass
class FakePlans:
    used: set[int] = field(default_factory=set)
    needs: list[DayNeeds] = field(default_factory=list)

    def is_item_used(self, item_id: int) -> bool:
        return item_id in self.used

    def upcoming_needs(self, today: date) -> Sequence[DayNeeds]:
        return self.needs


def rainy_days(days: Iterable[date], plan: PlanRef = TRIP) -> list[DayNeeds]:
    return [DayNeeds(plan=plan, day=day, weather=WeatherNeedKind.RAIN_LAYER) for day in days]
