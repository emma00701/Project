"""Injectable clock and random source, so time- and jitter-dependent rules are testable."""

from __future__ import annotations

import random
from datetime import UTC, date, datetime
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime:
        """Current time, timezone-aware (UTC)."""
        ...

    def today(self) -> date:
        """Local date of the computer running ClosetCast (BR-F1)."""
        ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(tz=UTC)

    def today(self) -> date:
        return date.today()


class RandomSource(Protocol):
    def uniform(self, a: float, b: float) -> float: ...


class SystemRandom:
    def __init__(self) -> None:
        self._rng = random.Random()

    def uniform(self, a: float, b: float) -> float:
        return self._rng.uniform(a, b)
