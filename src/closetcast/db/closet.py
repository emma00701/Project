"""Closet repository: items, paging and the change log (BR-I, BR-Q).

Every change and its log entry are saved in one transaction. Updates lock the row with
their first statement, so the logged "before" values are always the real ones.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import func, or_, update
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import Session, col, select

from closetcast.db.session import Database
from closetcast.db.tables import ClosetItemRow, ItemChangeRow, PhotoUploadRow
from closetcast.domain.clock import Clock
from closetcast.domain.closet import tags_of
from closetcast.domain.models import (
    Category,
    ChangeAction,
    ChangeActor,
    ClosetFilters,
    ClosetItem,
    Color,
    ItemChange,
    ItemSource,
    ItemTags,
    Pattern,
    Season,
)

PAGE_SIZE = 60  # BR-Q5


@dataclass(frozen=True)
class ClosetPage:
    items: list[ClosetItem]
    total: int
    page: int
    pages: int


def _to_item(row: ClosetItemRow) -> ClosetItem:
    assert row.id is not None
    return ClosetItem(
        id=row.id,
        category=Category(row.category),
        subcategory=row.subcategory,
        primary_color=Color(row.primary_color),
        secondary_color=Color(row.secondary_color) if row.secondary_color else None,
        pattern=Pattern(row.pattern),
        formality=row.formality,
        warmth=row.warmth,
        seasons=tuple(Season(s) for s in row.seasons.strip(",").split(",")),
        rain_suitable=row.rain_suitable,
        photo_ref=row.photo_ref,
        source=ItemSource(row.source),
        reviewed=row.reviewed,
        deleted=row.deleted,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _tag_columns(tags: ItemTags) -> dict[str, Any]:
    values = tags.model_dump(mode="json")
    values["seasons"] = f",{','.join(tags.seasons)},"  # commas at both ends allow LIKE
    return values


def _log(
    session: Session,
    item_id: int,
    action: ChangeAction,
    actor: ChangeActor,
    at: datetime,
    before: ItemTags | None,
    after: ItemTags | None,
) -> None:
    session.add(
        ItemChangeRow(
            item_id=item_id,
            action=action.value,
            actor=actor.value,
            at=at,
            before=before.model_dump(mode="json") if before else None,
            after=after.model_dump(mode="json") if after else None,
        )
    )


def insert_item(
    session: Session,
    tags: ItemTags,
    *,
    source: ItemSource,
    now: datetime,
    photo_ref: str | None = None,
) -> ClosetItem:
    """Create an item and its log entry inside the caller's transaction."""
    manual = source is ItemSource.MANUAL
    row = ClosetItemRow(
        **_tag_columns(tags),
        photo_ref=photo_ref,
        source=source.value,
        reviewed=manual,
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    session.flush()
    assert row.id is not None
    actor = ChangeActor.USER if manual else ChangeActor.AI
    _log(session, row.id, ChangeAction.CREATED, actor, now, None, tags)
    return _to_item(row)


def _conditions(filters: ClosetFilters) -> list[ColumnElement[bool]]:
    """The same rules as ``domain.closet.matches``, as SQL."""
    row = ClosetItemRow
    found: list[ColumnElement[bool]] = [col(row.deleted).is_(False)]
    if filters.categories:
        found.append(col(row.category).in_([c.value for c in filters.categories]))
    if filters.colors:
        values = [c.value for c in filters.colors]
        found.append(or_(col(row.primary_color).in_(values), col(row.secondary_color).in_(values)))
    if filters.seasons:
        found.append(or_(*(col(row.seasons).contains(f",{s.value},") for s in filters.seasons)))
    if filters.formality_min is not None:
        found.append(col(row.formality) >= filters.formality_min)
    if filters.formality_max is not None:
        found.append(col(row.formality) <= filters.formality_max)
    if filters.warmth_min is not None:
        found.append(col(row.warmth) >= filters.warmth_min)
    if filters.warmth_max is not None:
        found.append(col(row.warmth) <= filters.warmth_max)
    if filters.rain_suitable:
        found.append(col(row.rain_suitable).is_(True))
    return found


class ClosetRepository:
    def __init__(self, db: Database, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    # ------------------------------------------------------------------ read

    def get(self, item_id: int, *, include_deleted: bool = False) -> ClosetItem | None:
        with self._db.session_scope() as session:
            row = session.get(ClosetItemRow, item_id)
            if row is None or (row.deleted and not include_deleted):
                return None
            return _to_item(row)

    def all_items(self, *, include_deleted: bool = False) -> list[ClosetItem]:
        query = select(ClosetItemRow).order_by(col(ClosetItemRow.id))
        if not include_deleted:
            query = query.where(col(ClosetItemRow.deleted).is_(False))
        with self._db.session_scope() as session:
            return [_to_item(row) for row in session.exec(query)]

    def is_empty(self) -> bool:
        with self._db.session_scope() as session:
            query = select(ClosetItemRow.id).where(col(ClosetItemRow.deleted).is_(False))
            return session.exec(query.limit(1)).first() is None

    def missing_ids(self, ids: Iterable[int]) -> set[int]:
        """IDs that were never in the closet. Deleted items count as existing (BR-R2)."""
        wanted = set(ids)
        with self._db.session_scope() as session:
            query = select(ClosetItemRow.id).where(col(ClosetItemRow.id).in_(wanted))
            return wanted - {i for i in session.exec(query) if i is not None}

    def page(self, filters: ClosetFilters, page: int = 1, size: int = PAGE_SIZE) -> ClosetPage:
        """BR-Q3, BR-Q5. A page number past the end gives the last page."""
        conditions = _conditions(filters)
        with self._db.session_scope() as session:
            count = select(func.count()).select_from(ClosetItemRow).where(*conditions)
            total = int(session.exec(count).one())
            pages = max(1, -(-total // size))
            number = min(max(1, page), pages)
            rows = session.exec(
                select(ClosetItemRow)
                .where(*conditions)
                .order_by(col(ClosetItemRow.created_at).desc(), col(ClosetItemRow.id).desc())
                .offset((number - 1) * size)
                .limit(size)
            )
            return ClosetPage([_to_item(row) for row in rows], total, number, pages)

    def changes(self, item_id: int) -> list[ItemChange]:
        with self._db.session_scope() as session:
            rows = session.exec(
                select(ItemChangeRow)
                .where(col(ItemChangeRow.item_id) == item_id)
                .order_by(col(ItemChangeRow.id))
            )
            return [
                ItemChange(
                    id=row.id or 0,
                    item_id=row.item_id,
                    action=ChangeAction(row.action),
                    actor=ChangeActor(row.actor),
                    at=row.at,
                    before=ItemTags.model_validate(row.before) if row.before else None,
                    after=ItemTags.model_validate(row.after) if row.after else None,
                )
                for row in rows
            ]

    # ------------------------------------------------------------------ change

    def add_manual(self, tags: ItemTags) -> ClosetItem:
        with self._db.session_scope() as session:
            return insert_item(session, tags, source=ItemSource.MANUAL, now=self._clock.now())

    def save_tags(self, item_id: int, tags: ItemTags | None) -> ClosetItem | None:
        """Save tags, or only confirm them when ``tags`` is None. Both mark the item as
        reviewed (BR-I3). Logs only a real change (BR-I4). None if the item is gone."""
        now = self._clock.now()
        with self._db.session_scope() as session:
            locked = session.execute(
                update(ClosetItemRow)
                .where(col(ClosetItemRow.id) == item_id, col(ClosetItemRow.deleted).is_(False))
                .values(reviewed=True)
            )
            if locked.rowcount != 1:  # type: ignore[attr-defined]
                return None
            row = session.get_one(ClosetItemRow, item_id)
            before = tags_of(_to_item(row))
            if tags is not None and tags != before:
                for name, value in _tag_columns(tags).items():
                    setattr(row, name, value)
                row.updated_at = now
                session.add(row)
                _log(session, item_id, ChangeAction.UPDATED, ChangeActor.USER, now, before, tags)
                session.flush()
            return _to_item(row)

    def delete(self, item_id: int, *, keep_photo: bool) -> ClosetItem | None:
        """Mark the item deleted (BR-I7). Returns it with its old photo name, or None if gone.

        Unless ``keep_photo``, the records stop pointing to the photo, so the caller can
        delete the file afterwards (BR-I8).
        """
        now = self._clock.now()
        with self._db.session_scope() as session:
            marked = session.execute(
                update(ClosetItemRow)
                .where(col(ClosetItemRow.id) == item_id, col(ClosetItemRow.deleted).is_(False))
                .values(deleted=True, updated_at=now)
            )
            if marked.rowcount != 1:  # type: ignore[attr-defined]
                return None
            row = session.get_one(ClosetItemRow, item_id)
            item = _to_item(row)
            _log(
                session,
                item_id,
                ChangeAction.DELETED,
                ChangeActor.USER,
                now,
                tags_of(item),
                None,
            )
            if not keep_photo:
                row.photo_ref = None
                session.add(row)
                session.execute(
                    update(PhotoUploadRow)
                    .where(col(PhotoUploadRow.item_id) == item_id)
                    .values(photo_ref=None)
                )
            return item
