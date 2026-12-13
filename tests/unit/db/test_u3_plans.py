"""PlanRepository and the dated worn log by example (U3 BR-PL, BR-DL6, BR-OC5; NFR design 4, 5)."""

from __future__ import annotations

import json
from datetime import date, timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from sqlmodel import select

from closetcast.db.closet import ClosetRepository
from closetcast.db.plans import FORMAT_VERSION, PlanRepository
from closetcast.db.profile import ProfileRepository
from closetcast.db.session import Database
from closetcast.db.tables import DailyPlanRow, OccasionPlanRow, PlanItemRow, PlanNeedsRow
from closetcast.db.worn_log import WornLog
from closetcast.domain.errors import PlanNotFoundError
from closetcast.domain.models import DailyPlan, PlanKind, UnreadablePlan
from tests.strategies.u3 import daily_plans
from tests.support.closet import make_tags
from tests.support.fixed import FixedClock
from tests.support.u3_plans import builder, sample_daily, sample_occasion

DAY = date(2026, 12, 14)


@pytest.fixture
def repo(database: Database, clock: FixedClock) -> PlanRepository:
    return PlanRepository(database, clock)


def test_daily_plan_round_trip_and_index(repo: PlanRepository, database: Database) -> None:
    plan = sample_daily(DAY)
    saved = repo.save_daily(DAY, builder(plan))
    assert saved.id > 0 and saved.needs.plan.id == saved.id
    assert repo.get_daily(DAY) == saved
    assert repo.get_daily(DAY + timedelta(1)) is None
    for item_id in saved.primary.item_ids:
        assert repo.is_item_used(item_id)
    assert repo.upcoming_needs(DAY) == [saved.needs]
    assert repo.upcoming_needs(DAY + timedelta(1)) == []


def test_replacing_a_daily_plan_keeps_its_id_and_leaves_only_the_new_one(
    repo: PlanRepository, clock: FixedClock, database: Database
) -> None:
    first = repo.save_daily(DAY, builder(sample_daily(DAY)))
    clock.advance(60)
    second = repo.save_daily(DAY, builder(sample_daily(DAY, primary=[999], alternative=None)))
    assert second.id == first.id and second.created_at == first.created_at
    assert second.updated_at > first.updated_at
    assert repo.get_daily(DAY) == second
    assert repo.is_item_used(999)
    with database.session_scope() as session:
        items = {r.item_id for r in session.exec(select(PlanItemRow))}
        assert items == {999}
        assert len(list(session.exec(select(DailyPlanRow)))) == 1


def test_a_failing_build_saves_nothing(repo: PlanRepository) -> None:
    saved = repo.save_daily(DAY, builder(sample_daily(DAY)))

    def boom(plan_id: int) -> DailyPlan:
        raise RuntimeError("gap finder failed")

    with pytest.raises(RuntimeError):
        repo.save_daily(DAY, boom)
    assert repo.get_daily(DAY) == saved
    with pytest.raises(RuntimeError):
        repo.save_daily(DAY + timedelta(1), boom)
    assert repo.get_daily(DAY + timedelta(1)) is None


def test_occasion_create_replace_and_not_found(repo: PlanRepository, clock: FixedClock) -> None:
    plan = sample_occasion(DAY)
    created = repo.create_occasion(DAY, plan.event.title, builder(plan))
    assert repo.get_occasion(created.id) == created
    clock.advance(60)
    revised = repo.replace_occasion(created.id, builder(sample_occasion(DAY, items=[777])))
    assert revised.id == created.id and revised.created_at == created.created_at
    assert repo.is_item_used(777)
    assert repo.get_occasion(9999) is None
    with pytest.raises(PlanNotFoundError):
        repo.replace_occasion(9999, builder(plan))


def _corrupt(database: Database, table: type, plan_id: int, **changes: object) -> None:
    with database.session_scope() as session:
        row = session.get(table, plan_id)
        for name, value in changes.items():
            setattr(row, name, value)
        session.add(row)


@pytest.mark.parametrize(
    "changes",
    [{"content": {"not": "a plan"}}, {"format_version": FORMAT_VERSION + 1}],
)
def test_unreadable_plans_never_crash(
    repo: PlanRepository,
    database: Database,
    changes: dict[str, object],
    caplog: pytest.LogCaptureFixture,
) -> None:
    daily = repo.save_daily(DAY, builder(sample_daily(DAY)))
    plan = sample_occasion(DAY)
    occasion = repo.create_occasion(DAY, plan.event.title, builder(plan))
    _corrupt(database, DailyPlanRow, daily.id, **changes)
    _corrupt(database, OccasionPlanRow, occasion.id, **changes)

    assert repo.get_daily(DAY) == UnreadablePlan(kind=PlanKind.DAILY, id=daily.id, day=DAY)
    unreadable = repo.get_occasion(occasion.id)
    assert isinstance(unreadable, UnreadablePlan) and unreadable.title == plan.event.title
    [summary] = repo.list_occasions(DAY)
    assert (summary.title, summary.event_date, summary.readable) == (plan.event.title, DAY, False)
    assert repo.is_item_used(daily.primary.item_ids[0])  # the index still works
    assert len(repo.upcoming_needs(DAY)) == 2
    assert "not" not in caplog.text and plan.event.title not in caplog.text


def test_unreadable_needs_are_skipped(repo: PlanRepository, database: Database) -> None:
    saved = repo.save_daily(DAY, builder(sample_daily(DAY)))
    with database.session_scope() as session:
        row = session.exec(select(PlanNeedsRow)).one()
        row.needs = {"broken": True}
        session.add(row)
    assert repo.upcoming_needs(DAY) == []
    assert repo.get_daily(DAY) == saved  # the plan itself is still readable


def test_stored_content_is_plain_json_with_a_format_version(
    repo: PlanRepository, database: Database
) -> None:
    saved = repo.save_daily(DAY, builder(sample_daily(DAY)))
    with database.session_scope() as session:
        row = session.exec(select(DailyPlanRow)).one()
        assert row.format_version == FORMAT_VERSION
        assert DailyPlan.model_validate_json(json.dumps(row.content)) == saved


def test_worn_log_entries_are_dated(database: Database, clock: FixedClock) -> None:
    closet = ClosetRepository(database, clock)
    a, b, c = (closet.add_manual(make_tags()).id for _ in range(3))
    profiles = ProfileRepository(database, clock)
    profiles.log_worn(DAY - timedelta(3), [a, b])
    profiles.log_worn(DAY, [c])
    log = WornLog(database)
    assert sorted(log.entries(DAY - timedelta(3), DAY - timedelta(1))) == [
        (DAY - timedelta(3), a),
        (DAY - timedelta(3), b),
    ]
    assert log.entries(DAY, DAY) == [(DAY, c)]


@settings(max_examples=10)
@given(st.data())
def test_last_save_wins(data: st.DataObject) -> None:
    """Two saves for one date: the later one is what stays (no lock; U3 NFR design 4)."""
    import shutil
    import tempfile
    from pathlib import Path

    from tests.support.db import make_db

    folder = Path(tempfile.mkdtemp(prefix="cc-plans-"))
    db = make_db(folder)
    try:
        repo = PlanRepository(db, FixedClock())
        a = data.draw(daily_plans(day=DAY))
        b = data.draw(daily_plans(day=DAY))
        repo.save_daily(DAY, builder(a))
        last = repo.save_daily(DAY, builder(b))
        assert repo.get_daily(DAY) == last
    finally:
        db.dispose()
        shutil.rmtree(folder, ignore_errors=True)
