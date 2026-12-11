"""Cache repository (BR-C1 to BR-C7; NFR-P.2).

``get`` returns a fresh entry, or an expired one less than 1 year past expiry marked
``stale`` (never for forecasts). Callers use a stale hit only after the upstream service
has failed (BR-C3). Writing the same key again replaces the entry (BR-C6).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, func
from sqlmodel import col, select

from closetcast.db.session import Database
from closetcast.db.tables import CacheEntryRow
from closetcast.domain.clock import Clock
from closetcast.domain.models import CacheHit, CacheKind

TTL: dict[CacheKind, timedelta] = {
    CacheKind.FORECAST: timedelta(hours=3),
    CacheKind.HISTORICAL: timedelta(days=30),
    CacheKind.GEOCODING: timedelta(days=30),
    CacheKind.PLACES: timedelta(days=30),
}
STALE_GRACE = timedelta(days=365)  # CQ5 = B: expired entries usable for under 1 year
MAX_KEY_LENGTH = 300


class CacheRepository:
    def __init__(self, db: Database, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    def get(self, kind: CacheKind, key: str, now: datetime | None = None) -> CacheHit | None:
        now = now or self._clock.now()
        with self._db.session_scope() as session:
            row = session.get(CacheEntryRow, (kind.value, key))
            if row is None:
                return None
            fetched_at, expires_at, value = row.fetched_at, row.expires_at, dict(row.value)
        if now < expires_at:
            return CacheHit(value=value, fetched_at=fetched_at, stale=False)
        if kind is CacheKind.FORECAST or now >= expires_at + STALE_GRACE:
            return None  # BR-C3, BR-C4: treated as missing
        return CacheHit(value=value, fetched_at=fetched_at, stale=True)

    def put(
        self,
        kind: CacheKind,
        key: str,
        value: dict[str, Any],
        ttl: timedelta | None = None,
    ) -> None:
        """Store a valid parsed value (BR-C5). Replaces any entry with the same key."""
        if not key or len(key) > MAX_KEY_LENGTH:
            raise ValueError("cache key must be 1 to 300 characters")
        now = self._clock.now()
        with self._db.session_scope() as session:
            expires_at = now + (ttl if ttl is not None else TTL[kind])
            row = session.get(CacheEntryRow, (kind.value, key))
            if row is None:
                row = CacheEntryRow(
                    kind=kind.value, key=key, value=value, fetched_at=now, expires_at=expires_at
                )
            else:
                row.value, row.fetched_at, row.expires_at = value, now, expires_at
            session.add(row)

    def purge_expired(self, now: datetime | None = None) -> int:
        """Startup cleanup (U1-A2): delete entries 1 year or more past expiry."""
        now = now or self._clock.now()
        cutoff = now - STALE_GRACE
        with self._db.session_scope() as session:
            result = session.execute(
                delete(CacheEntryRow).where(col(CacheEntryRow.expires_at) <= cutoff)
            )
            return int(result.rowcount or 0)  # type: ignore[attr-defined]

    def count(self) -> int:
        with self._db.session_scope() as session:
            return int(session.exec(select(func.count()).select_from(CacheEntryRow)).one())
