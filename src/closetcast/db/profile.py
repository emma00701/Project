"""Profile repository: privacy-notice acknowledgement only in U1 (BR-N3, BR-N4).

U2 adds the style-profile, rating and worn-log methods to this class.
"""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError

from closetcast.db.session import Database
from closetcast.db.tables import NoticeAcknowledgementRow
from closetcast.domain.clock import Clock
from closetcast.domain.models import NoticeAcknowledgement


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
