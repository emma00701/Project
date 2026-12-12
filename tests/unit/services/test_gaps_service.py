"""GapService with sample plans (BR-M3, BR-M4, BR-X)."""

from __future__ import annotations

from datetime import date

from closetcast.db.closet import ClosetRepository
from closetcast.db.session import Database
from closetcast.services.gaps import GapService
from closetcast.services.plan_sources import PlanSources
from tests.fakes.plans import TRIP, WEDDING, FakePlans, rainy_days
from tests.support.closet import make_tags
from tests.support.fixed import FixedClock

TODAY = date(2026, 12, 11)


def test_upcoming_uses_current_closet_and_all_sources(
    database: Database, clock: FixedClock
) -> None:
    closet, plans = ClosetRepository(database, clock), PlanSources()
    service = GapService(closet, plans, clock)
    assert service.upcoming().has_plans is False
    for category in ("top", "bottom", "shoes"):
        closet.add_manual(make_tags(category=category, primary_color="red"))
    plans.add_needs(FakePlans(needs=rainy_days([date(2026, 12, 10)])))
    assert service.upcoming().has_plans is False  # yesterday doesn't count
    plans.add_needs(FakePlans(needs=rainy_days([TODAY, date(2026, 12, 12)])))
    plans.add_needs(FakePlans(needs=rainy_days([date(2026, 12, 20)], WEDDING)))
    (suggestion,) = service.upcoming().suggestions
    assert suggestion.title == "Rain jacket"
    assert suggestion.reason == "Rain is likely on 3 days and you own no rain layer"
    assert TRIP.label in suggestion.covers_text and WEDDING.label in suggestion.covers_text
    assert suggestion.attributes[-1].startswith("neutral color")
    assert suggestion.search_url == (
        "https://www.google.com/search?q=Rain+jacket+waterproof+packable"
    )
    closet.add_manual(make_tags())  # buying a rain jacket removes the gap
    report = service.upcoming()
    assert report.has_plans and report.suggestions == []


def test_item_is_used_if_any_source_uses_it() -> None:
    plans = PlanSources()
    assert not plans.is_item_used(1)
    plans.add_usage(FakePlans(used={1}))
    plans.add_usage(FakePlans(used={2}))
    assert plans.is_item_used(1) and plans.is_item_used(2) and not plans.is_item_used(3)
