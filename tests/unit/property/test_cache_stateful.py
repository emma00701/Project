"""Stateful PBT for CacheRepository against a dictionary model (PBT-06; BR-C)."""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule

from closetcast.db.cache import STALE_GRACE, TTL, CacheRepository
from closetcast.domain.models import CacheKind
from tests.support.db import make_db
from tests.support.fixed import FixedClock

kinds = st.sampled_from(list(CacheKind))
keys = st.sampled_from(["a", "b", "paris", "48.85,2.35,2026-12-12"])
values = st.dictionaries(st.sampled_from(["t", "p", "n"]), st.integers(-50, 50), max_size=3)
steps = st.sampled_from([1, 60, 3 * 3600, 86_400, 30 * 86_400, 200 * 86_400, 365 * 86_400]).map(
    lambda s: timedelta(seconds=s)
)


@dataclass
class Entry:
    value: dict[str, Any]
    fetched_at: datetime
    expires_at: datetime


class CacheMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self.tmp = Path(tempfile.mkdtemp(prefix="cc-cache-"))
        self.db = make_db(self.tmp)
        self.clock = FixedClock()
        self.repo = CacheRepository(self.db, self.clock)
        self.model: dict[tuple[CacheKind, str], Entry] = {}

    def teardown(self) -> None:
        self.db.dispose()
        shutil.rmtree(self.tmp, ignore_errors=True)

    @rule(kind=kinds, key=keys, value=values, twice=st.booleans())
    def put(self, kind: CacheKind, key: str, value: dict[str, Any], twice: bool) -> None:
        self.repo.put(kind, key, value)
        if twice:  # idempotence: putting the same value twice equals putting it once
            self.repo.put(kind, key, value)
        now = self.clock.now()
        self.model[(kind, key)] = Entry(value, now, now + TTL[kind])

    @rule(step=steps)
    def advance(self, step: timedelta) -> None:
        self.clock.advance(step.total_seconds())

    @rule(kind=kinds, key=keys)
    def get(self, kind: CacheKind, key: str) -> None:
        hit = self.repo.get(kind, key)
        entry = self.model.get((kind, key))
        now = self.clock.now()
        if entry is None:
            assert hit is None
        elif now < entry.expires_at:
            assert hit is not None and not hit.stale
            assert hit.value == entry.value and hit.fetched_at == entry.fetched_at
        elif kind is not CacheKind.FORECAST and now < entry.expires_at + STALE_GRACE:
            assert hit is not None and hit.stale and hit.value == entry.value
        else:
            assert hit is None

    @rule()
    def purge(self) -> None:
        removed = self.repo.purge_expired()
        cutoff = self.clock.now() - STALE_GRACE
        expected = [k for k, e in self.model.items() if e.expires_at <= cutoff]
        for k in expected:
            del self.model[k]
        assert removed == len(expected)

    @invariant()
    def same_size(self) -> None:
        assert self.repo.count() == len(self.model)


CacheMachine.TestCase.settings = settings(
    max_examples=50, stateful_step_count=30
)  # each example builds a database
TestCacheStateful = CacheMachine.TestCase
