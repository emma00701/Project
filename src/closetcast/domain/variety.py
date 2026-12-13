"""Variety: which items were worn recently (U3 BR-VA1; US-3.6). Pure.

The worn log is read as dated entries, because the window ends the day *before* the
target day: entries on the target day or later never count.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta

RECENT_WINDOW_DAYS = 3


def window_start(day: date, window_days: int = RECENT_WINDOW_DAYS) -> date:
    return day - timedelta(days=window_days)


def recently_worn(
    entries: Iterable[tuple[date, int]], day: date, window_days: int = RECENT_WINDOW_DAYS
) -> frozenset[int]:
    """Items with a worn entry dated ``day - window_days`` to ``day - 1`` (inclusive)."""
    start = window_start(day, window_days)
    return frozenset(item_id for worn_on, item_id in entries if start <= worn_on < day)
