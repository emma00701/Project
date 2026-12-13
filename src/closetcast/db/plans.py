"""Saved daily and occasion plans (U3 BR-PL, BR-DL6, BR-OC5; U3 NFR design 4 and 5).

Each plan is stored as its model's JSON with a format version. ``plan_items`` and
``plan_needs`` are kept in step in the same transaction, and answer U2's
``PlanUsage.is_item_used`` and ``PlanNeedsSource.upcoming_needs`` without reading any
content. A plan whose content can't be read comes back as ``UnreadablePlan``; nothing
here raises for it, deletes it, or shows its raw JSON.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterable
from datetime import date, datetime

from pydantic import ValidationError
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlmodel import Session, col, select

from closetcast.db.session import Database
from closetcast.db.tables import DailyPlanRow, OccasionPlanRow, PlanItemRow, PlanNeedsRow
from closetcast.domain.clock import Clock
from closetcast.domain.errors import PlanNotFoundError
from closetcast.domain.models import (
    DailyPlan,
    DayNeeds,
    OccasionPlan,
    OccasionSummary,
    PlanKind,
    UnreadablePlan,
)

logger = logging.getLogger(__name__)

FORMAT_VERSION = 1
DAILY_LABEL = "Daily outfit"  # gap cards add the date: "Daily outfit (Dec 14)"
_SAVE_ATTEMPTS = 2  # one retry if another tab saved the same date at the same moment

DailyBuilder = Callable[[int], DailyPlan]
OccasionBuilder = Callable[[int], OccasionPlan]


def _content(plan: DailyPlan | OccasionPlan) -> dict[str, object]:
    data: dict[str, object] = json.loads(plan.model_dump_json())
    return data


def _daily_items(plan: DailyPlan) -> set[int]:
    shown = set(plan.primary.item_ids)
    if plan.alternative is not None:
        shown |= set(plan.alternative.item_ids)
    return shown


def _replace_index(
    session: Session,
    kind: PlanKind,
    plan_id: int,
    item_ids: Iterable[int],
    needs: Iterable[DayNeeds],
) -> None:
    session.execute(
        delete(PlanItemRow).where(
            col(PlanItemRow.plan_kind) == kind.value, col(PlanItemRow.plan_id) == plan_id
        )
    )
    session.execute(
        delete(PlanNeedsRow).where(
            col(PlanNeedsRow.plan_kind) == kind.value, col(PlanNeedsRow.plan_id) == plan_id
        )
    )
    for item_id in sorted(set(item_ids)):
        session.add(PlanItemRow(plan_kind=kind.value, plan_id=plan_id, item_id=item_id))
    for need in needs:
        session.add(
            PlanNeedsRow(
                plan_kind=kind.value,
                plan_id=plan_id,
                day=need.day,
                needs=json.loads(need.model_dump_json()),
            )
        )


class PlanRepository:
    """Implements U2's ``PlanUsage`` and ``PlanNeedsSource`` with their exact signatures."""

    def __init__(self, db: Database, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    # ------------------------------------------------------------------- reading

    @staticmethod
    def _unreadable(kind: PlanKind, plan_id: int, day: date, title: str | None) -> UnreadablePlan:
        logger.warning("saved plan unreadable", extra={"plan_kind": kind.value, "plan_id": plan_id})
        return UnreadablePlan(kind=kind, id=plan_id, day=day, title=title)

    def _read_daily(self, row: DailyPlanRow) -> DailyPlan | UnreadablePlan:
        assert row.id is not None
        if row.format_version == FORMAT_VERSION:
            try:
                plan = DailyPlan.model_validate_json(json.dumps(row.content))
                if plan.id == row.id and plan.day == row.day:
                    return plan
            except ValidationError:
                pass
        return self._unreadable(PlanKind.DAILY, row.id, row.day, None)

    def _read_occasion(self, row: OccasionPlanRow) -> OccasionPlan | UnreadablePlan:
        assert row.id is not None
        if row.format_version == FORMAT_VERSION:
            try:
                plan = OccasionPlan.model_validate_json(json.dumps(row.content))
                if plan.id == row.id and plan.event_date == row.event_date:
                    return plan
            except ValidationError:
                pass
        return self._unreadable(PlanKind.OCCASION, row.id, row.event_date, row.title)

    def get_daily(self, day: date) -> DailyPlan | UnreadablePlan | None:
        with self._db.session_scope() as session:
            row = session.exec(select(DailyPlanRow).where(DailyPlanRow.day == day)).first()
        return self._read_daily(row) if row is not None else None

    def get_occasion(self, plan_id: int) -> OccasionPlan | UnreadablePlan | None:
        with self._db.session_scope() as session:
            row = session.get(OccasionPlanRow, plan_id)
        return self._read_occasion(row) if row is not None else None

    def list_occasions(self, today: date) -> list[OccasionSummary]:
        """Upcoming soonest first, then past most recent first (BR-OC5)."""
        with self._db.session_scope() as session:
            rows = list(session.exec(select(OccasionPlanRow)))
        summaries = []
        for row in rows:
            plan = self._read_occasion(row)
            readable = isinstance(plan, OccasionPlan)
            assert row.id is not None
            summaries.append(
                OccasionSummary(
                    id=row.id,
                    title=row.title,
                    event_date=row.event_date,
                    city=plan.location.display_name if isinstance(plan, OccasionPlan) else None,
                    guidance_name=plan.guidance.name if isinstance(plan, OccasionPlan) else None,
                    upcoming=row.event_date >= today,
                    readable=readable,
                )
            )
        upcoming = sorted((s for s in summaries if s.upcoming), key=lambda s: (s.event_date, s.id))
        past = sorted(
            (s for s in summaries if not s.upcoming),
            key=lambda s: (s.event_date, s.id),
            reverse=True,
        )
        return upcoming + past

    # ------------------------------------------------------------------- saving

    def save_daily(self, day: date, build: DailyBuilder) -> DailyPlan:
        """Insert or replace the plan for ``day`` in one transaction (BR-DL6, BR-PL1).

        ``build(plan_id)`` makes the plan once the ID is known, so its needs and gaps
        name it; it may read other tables but must not write. If it raises, nothing is
        saved. Replacing keeps the ID and ``created_at``.
        """
        for attempt in range(_SAVE_ATTEMPTS):
            try:
                return self._save_daily_once(day, build)
            except (IntegrityError, OperationalError):
                if attempt + 1 == _SAVE_ATTEMPTS:
                    raise
        raise AssertionError("unreachable")

    def _save_daily_once(self, day: date, build: DailyBuilder) -> DailyPlan:
        now = self._clock.now()
        with self._db.session_scope() as session:
            row = session.exec(select(DailyPlanRow).where(DailyPlanRow.day == day)).first()
            if row is None:
                row = DailyPlanRow(
                    day=day,
                    format_version=FORMAT_VERSION,
                    content={},
                    created_at=now,
                    updated_at=now,
                )
                session.add(row)
                session.flush()
            assert row.id is not None
            plan = build(row.id).model_copy(
                update={"id": row.id, "created_at": row.created_at, "updated_at": now}
            )
            if plan.day != day:
                raise ValueError("the plan's day must match the day it is saved under")
            row.format_version = FORMAT_VERSION
            row.content = _content(plan)
            row.updated_at = now
            session.add(row)
            _replace_index(session, PlanKind.DAILY, row.id, _daily_items(plan), [plan.needs])
        return plan

    def create_occasion(self, event_date: date, title: str, build: OccasionBuilder) -> OccasionPlan:
        now = self._clock.now()
        with self._db.session_scope() as session:
            row = OccasionPlanRow(
                event_date=event_date,
                title=title,
                format_version=FORMAT_VERSION,
                content={},
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            session.flush()
            assert row.id is not None
            plan = self._finish_occasion(session, row, build, now)
        return plan

    def replace_occasion(self, plan_id: int, build: OccasionBuilder) -> OccasionPlan:
        """Refinement: same ID, event and created time; ``PLAN_NOT_FOUND`` if missing."""
        now = self._clock.now()
        with self._db.session_scope() as session:
            row = session.get(OccasionPlanRow, plan_id)
            if row is None:
                raise PlanNotFoundError()
            plan = self._finish_occasion(session, row, build, now)
        return plan

    @staticmethod
    def _finish_occasion(
        session: Session, row: OccasionPlanRow, build: OccasionBuilder, now: datetime
    ) -> OccasionPlan:
        assert row.id is not None
        plan = build(row.id).model_copy(
            update={"id": row.id, "created_at": row.created_at, "updated_at": now}
        )
        if plan.event_date != row.event_date:
            raise ValueError("the plan's event date must match its row")
        row.title = plan.event.title
        row.format_version = FORMAT_VERSION
        row.content = _content(plan)
        row.updated_at = now
        session.add(row)
        _replace_index(session, PlanKind.OCCASION, row.id, plan.outfit.item_ids, [plan.needs])
        return plan

    # ------------------------------------------------------------- U2 contracts

    def is_item_used(self, item_id: int) -> bool:
        """Any saved daily or occasion plan, past or future, shows the item (BR-PL2)."""
        with self._db.session_scope() as session:
            query = select(PlanItemRow.plan_id).where(col(PlanItemRow.item_id) == item_id)
            return session.exec(query.limit(1)).first() is not None

    def upcoming_needs(self, today: date) -> list[DayNeeds]:
        """Stored needs of plan-days dated ``today`` or later (BR-PL4)."""
        with self._db.session_scope() as session:
            query = (
                select(PlanNeedsRow)
                .where(col(PlanNeedsRow.day) >= today)
                .order_by(
                    col(PlanNeedsRow.day), col(PlanNeedsRow.plan_kind), col(PlanNeedsRow.plan_id)
                )
            )
            rows = list(session.exec(query))
        needs = []
        for row in rows:
            try:
                needs.append(DayNeeds.model_validate_json(json.dumps(row.needs)))
            except ValidationError:
                logger.warning(
                    "saved plan needs unreadable",
                    extra={"plan_kind": row.plan_kind, "plan_id": row.plan_id},
                )
        return needs
