"""Read-only, dated view of U2's worn log for U3's variety rule (U3 BR-VA1).

U2's ``ProfileRepository.worn_since(day)`` returns item IDs without dates, so it can't
leave out entries on the target day itself. This reads the same ``worn_entries`` table
with dates. It never writes; U2's ``mark_worn`` stays the only writer, and no U2
interface changes.
"""

from __future__ import annotations

from datetime import date

from sqlmodel import col, select

from closetcast.db.session import Database
from closetcast.db.tables import WornEntryRow


class WornLog:
    def __init__(self, db: Database) -> None:
        self._db = db

    def entries(self, start: date, end: date) -> list[tuple[date, int]]:
        """Entries dated ``start`` to ``end`` (inclusive), as (day, item ID)."""
        with self._db.session_scope() as session:
            query = select(WornEntryRow).where(
                col(WornEntryRow.day) >= start, col(WornEntryRow.day) <= end
            )
            return [(row.day, row.item_id) for row in session.exec(query)]
