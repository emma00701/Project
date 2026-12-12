"""Profile repository: privacy notice (BR-N3, BR-N4), style profile, ratings and worn log."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date

from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.exc import IntegrityError
from sqlmodel import col, select

from closetcast.db.session import Database
from closetcast.db.tables import (
    NoticeAcknowledgementRow,
    RatingRow,
    StyleProfileRow,
    WornEntryRow,
)
from closetcast.domain.clock import Clock
from closetcast.domain.models import (
    NoticeAcknowledgement,
    OutfitKey,
    Rating,
    RatingValue,
    StyleProfile,
)

PROFILE_ID = 1  # one profile per installation


def _key_text(key: OutfitKey) -> str:
    return ",".join(str(i) for i in key)


def _to_rating(row: RatingRow) -> Rating:
    return Rating(
        outfit_key=tuple(int(part) for part in row.outfit_key.split(",")),
        value=RatingValue(row.value),
        comment=row.comment,
        rated_at=row.rated_at,
    )


class ProfileRepository:
    def __init__(self, db: Database, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    def notice_acknowledged(self, version: int) -> bool:
        """True only if this exact version was acknowledged (BR-N4)."""
        with self._db.session_scope() as session:
            return session.get(NoticeAcknowledgementRow, version) is not None

    def notice_acknowledgement(self, version: int) -> NoticeAcknowledgement | None:
        with self._db.session_scope() as session:
            row = session.get(NoticeAcknowledgementRow, version)
            if row is None:
                return None
            return NoticeAcknowledgement(version=row.version, acknowledged_at=row.acknowledged_at)

    def acknowledge_notice(self, version: int) -> NoticeAcknowledgement:
        """Store the version and time. Acknowledging again changes nothing (BR-N3)."""
        try:
            with self._db.session_scope() as session:
                row = session.get(NoticeAcknowledgementRow, version)
                if row is None:
                    row = NoticeAcknowledgementRow(
                        version=version, acknowledged_at=self._clock.now()
                    )
                    session.add(row)
                    session.flush()
                return NoticeAcknowledgement(
                    version=row.version, acknowledged_at=row.acknowledged_at
                )
        except IntegrityError:  # a concurrent request stored it first: keep that one
            with self._db.session_scope() as session:
                existing = session.get(NoticeAcknowledgementRow, version)
                assert existing is not None
                return NoticeAcknowledgement(
                    version=existing.version, acknowledged_at=existing.acknowledged_at
                )

    # ------------------------------------------------------------------ style profile

    def get_profile(self) -> StyleProfile:
        """The saved profile, or the defaults if none was saved yet (BR-S1)."""
        with self._db.session_scope() as session:
            row = session.get(StyleProfileRow, PROFILE_ID)
            return StyleProfile.model_validate(row.data) if row is not None else StyleProfile()

    def save_profile(self, profile: StyleProfile) -> None:
        values = {"data": profile.model_dump(mode="json"), "updated_at": self._clock.now()}
        with self._db.session_scope() as session:
            session.execute(
                insert(StyleProfileRow)
                .values(id=PROFILE_ID, **values)
                .on_conflict_do_update(index_elements=["id"], set_=values)
            )

    # ------------------------------------------------------------------ ratings

    def save_rating(self, rating: Rating) -> None:
        """One current rating per outfit; a new one replaces it (BR-R1)."""
        values = {
            "value": rating.value.value,
            "comment": rating.comment,
            "rated_at": rating.rated_at,
        }
        with self._db.session_scope() as session:
            session.execute(
                insert(RatingRow)
                .values(outfit_key=_key_text(rating.outfit_key), **values)
                .on_conflict_do_update(index_elements=["outfit_key"], set_=values)
            )

    def rating_for(self, key: OutfitKey) -> Rating | None:
        with self._db.session_scope() as session:
            row = session.get(RatingRow, _key_text(key))
            return _to_rating(row) if row is not None else None

    def ratings(self) -> list[Rating]:
        with self._db.session_scope() as session:
            return [_to_rating(r) for r in session.exec(select(RatingRow))]

    # ------------------------------------------------------------------ worn log

    def log_worn(self, day: date, item_ids: Iterable[int]) -> None:
        """At most one entry per item and day (BR-R7)."""
        rows = [{"day": day, "item_id": i} for i in sorted(set(item_ids))]
        if not rows:
            return
        with self._db.session_scope() as session:
            session.execute(insert(WornEntryRow).values(rows).on_conflict_do_nothing())

    def worn_since(self, day: date) -> set[int]:
        """Items worn on ``day`` or later."""
        with self._db.session_scope() as session:
            query = select(WornEntryRow.item_id).where(col(WornEntryRow.day) >= day)
            return set(session.exec(query))
