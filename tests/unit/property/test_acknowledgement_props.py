"""Privacy-notice acknowledgement is idempotent per version (PBT-03; BR-N3, BR-N4)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from closetcast.db.profile import ProfileRepository
from tests.support.db import make_db
from tests.support.fixed import FixedClock


@settings(max_examples=30)
@given(versions=st.lists(st.integers(1, 5), max_size=10), probe=st.integers(1, 5))
def test_acknowledging_is_idempotent(versions: list[int], probe: int) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        db = make_db(Path(tmp))
        try:
            clock = FixedClock()
            repo = ProfileRepository(db, clock)
            first_seen: dict[int, object] = {}
            for v in versions:
                ack = repo.acknowledge_notice(v)
                first_seen.setdefault(v, ack)
                assert ack == first_seen[v]
                clock.advance(60)
            assert repo.notice_acknowledged(probe) is (probe in first_seen)
        finally:
            db.dispose()
