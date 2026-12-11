"""Deterministic clock and random source for tests."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta


@dataclass
class FixedClock:
    current: datetime = field(default_factory=lambda: datetime(2026, 12, 11, 12, 0, tzinfo=UTC))
    local_today: date | None = None

    def now(self) -> datetime:
        return self.current

    def today(self) -> date:
        return self.local_today or self.current.date()

    def advance(self, seconds: float) -> None:
        self.current += timedelta(seconds=seconds)


@dataclass
class FixedRandom:
    """``uniform`` returns the point at ``fraction`` of the way from a to b."""

    fraction: float = 0.5

    def uniform(self, a: float, b: float) -> float:
        return a + (b - a) * self.fraction
