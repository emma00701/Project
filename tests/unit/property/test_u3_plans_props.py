"""PlanRepository properties (PBT-02 round trip, PBT-04 idempotence, PBT-05 oracle, PBT-06
stateful; U3 business-logic-model section 8)."""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.stateful import Bundle, RuleBasedStateMachine, invariant, rule
from sqlmodel import select

from closetcast.db.plans import PlanRepository
from closetcast.db.session import Database
from closetcast.db.tables import DailyPlanRow, PlanItemRow, PlanNeedsRow
from closetcast.domain.models import DailyPlan, OccasionPlan
from tests.strategies.u3 import daily_plans, occasion_plans
from tests.support.db import make_db
from tests.support.fixed import FixedClock
from tests.support.u3_plans import builder, sample_daily, sample_occasion

TODAY = date(2026, 12, 13)
days = st.integers(-5, 20).map(lambda n: TODAY + timedelta(days=n))
item_sets = st.lists(st.integers(1, 12), min_size=1, max_size=5, unique=True)


@contextmanager
def temporary_db() -> Iterator[Database]:
    folder = Path(tempfile.mkdtemp(prefix="cc-plans-"))
    db = make_db(folder)
    try:
        yield db
    finally:
        db.dispose()
        shutil.rmtree(folder, ignore_errors=True)


def _index_rows(db: Database) -> tuple[list[tuple[str, int, int]], int, int]:
    with db.session_scope() as session:
        items = sorted(
            (r.plan_kind, r.plan_id, r.item_id) for r in session.exec(select(PlanItemRow))
        )
        needs = len(list(session.exec(select(PlanNeedsRow))))
        plans = len(list(session.exec(select(DailyPlanRow))))
    return items, needs, plans


@settings(max_examples=25)
@given(daily_plans())
def test_daily_plans_read_back_equal_and_saving_twice_equals_once(plan: DailyPlan) -> None:
    with temporary_db() as db:
        repo = PlanRepository(db, FixedClock())
        once = repo.save_daily(plan.day, builder(plan))
        assert repo.get_daily(plan.day) == once
        after_once = _index_rows(db)
        twice = repo.save_daily(plan.day, builder(plan))
        assert twice == once  # the fixed clock gives the same timestamps
        assert _index_rows(db) == after_once


@settings(max_examples=25)
@given(daily_plans(day=TODAY), daily_plans(day=TODAY))
def test_saving_b_after_a_for_a_date_leaves_only_b(a: DailyPlan, b: DailyPlan) -> None:
    with temporary_db() as db:
        repo = PlanRepository(db, FixedClock())
        repo.save_daily(TODAY, builder(a))
        saved_b = repo.save_daily(TODAY, builder(b))
        assert repo.get_daily(TODAY) == saved_b
        items, needs, plans = _index_rows(db)
        expected = set(b.primary.item_ids) | set(b.alternative.item_ids if b.alternative else ())
        assert {i for _, _, i in items} == expected
        assert (needs, plans) == (1, 1)


@settings(max_examples=25)
@given(st.lists(st.tuples(days, occasion_plans()), max_size=6))
def test_occasions_read_back_and_list_upcoming_then_past(
    events: list[tuple[date, OccasionPlan]],
) -> None:
    with temporary_db() as db:
        repo = PlanRepository(db, FixedClock())
        saved = []
        for day, plan in events:
            event = plan.event.model_copy(update={"event_date": day})
            needs = plan.needs.model_copy(update={"day": day})
            source = plan.model_copy(update={"event": event, "needs": needs})
            created = repo.create_occasion(day, event.title, builder(source))
            assert repo.get_occasion(created.id) == created
            saved.append(created)
        listed = repo.list_occasions(TODAY)
        upcoming = sorted(
            (p for p in saved if p.event_date >= TODAY), key=lambda p: (p.event_date, p.id)
        )
        past = sorted(
            (p for p in saved if p.event_date < TODAY),
            key=lambda p: (p.event_date, p.id),
            reverse=True,
        )
        assert [s.id for s in listed] == [p.id for p in upcoming + past]
        assert all(s.upcoming is (s.event_date >= TODAY) for s in listed)


@settings(max_examples=25)
@given(st.lists(st.tuples(st.booleans(), days), max_size=8), days)
def test_upcoming_needs_are_exactly_those_dated_today_or_later(
    plans: list[tuple[bool, date]], today: date
) -> None:
    with temporary_db() as db:
        repo = PlanRepository(db, FixedClock())
        stored = {}
        for is_daily, day in plans:
            if is_daily:
                saved_daily = repo.save_daily(day, builder(sample_daily(day)))
                stored[("daily", saved_daily.id)] = saved_daily.needs
            else:
                saved_occasion = repo.create_occasion(day, "Event", builder(sample_occasion(day)))
                stored[("occasion", saved_occasion.id)] = saved_occasion.needs
        expected = sorted(
            (n for n in stored.values() if n.day >= today),
            key=lambda n: (n.day, n.plan.kind.value, n.plan.id),
        )
        result = repo.upcoming_needs(today)
        assert result == expected
        assert all(n.day >= today for n in result)


class PlanUsageMachine(RuleBasedStateMachine):
    """``is_item_used`` matches a simple model of what every saved plan shows (BR-PL2)."""

    occasions = Bundle("occasions")

    def __init__(self) -> None:
        super().__init__()
        self.folder = Path(tempfile.mkdtemp(prefix="cc-usage-"))
        self.db = make_db(self.folder)
        self.repo = PlanRepository(self.db, FixedClock())
        self.shown: dict[tuple[str, object], set[int]] = {}

    @rule(day=days, primary=item_sets, alternative=st.one_of(st.none(), item_sets))
    def save_daily(self, day: date, primary: list[int], alternative: list[int] | None) -> None:
        self.repo.save_daily(day, builder(sample_daily(day, primary, alternative)))
        self.shown[("daily", day)] = set(primary) | set(alternative or ())

    @rule(target=occasions, day=days, items=item_sets)
    def create_occasion(self, day: date, items: list[int]) -> int:
        plan = self.repo.create_occasion(day, "Event", builder(sample_occasion(day, items)))
        self.shown[("occasion", plan.id)] = set(items)
        return plan.id

    @rule(plan_id=occasions, items=item_sets)
    def refine_occasion(self, plan_id: int, items: list[int]) -> None:
        current = self.repo.get_occasion(plan_id)
        assert isinstance(current, OccasionPlan)
        revised = sample_occasion(current.event_date, items)
        self.repo.replace_occasion(plan_id, builder(revised))
        self.shown[("occasion", plan_id)] = set(items)

    @invariant()
    def usage_matches_the_model(self) -> None:
        used = set().union(*self.shown.values()) if self.shown else set()
        for item_id in range(1, 13):
            assert self.repo.is_item_used(item_id) is (item_id in used)

    def teardown(self) -> None:
        self.db.dispose()
        shutil.rmtree(self.folder, ignore_errors=True)


PlanUsageMachine.TestCase.settings = settings(max_examples=20, stateful_step_count=12)
test_plan_usage_stateful = PlanUsageMachine.TestCase
