"""Privacy-notice acknowledgement (BR-N3, BR-N4)."""

from __future__ import annotations

from closetcast.db.profile import ProfileRepository
from closetcast.db.session import Database
from tests.support.fixed import FixedClock


def test_acknowledgement_is_per_version_and_idempotent(
    database: Database, clock: FixedClock
) -> None:
    repo = ProfileRepository(database, clock)
    assert not repo.notice_acknowledged(1)
    assert repo.notice_acknowledgement(1) is None
    first = repo.acknowledge_notice(1)
    assert repo.notice_acknowledged(1)
    assert repo.notice_acknowledgement(1) == first
    assert first.acknowledged_at == clock.now()
    clock.advance(3600)
    again = repo.acknowledge_notice(1)
    assert again == first  # unchanged time (BR-N3)
    assert not repo.notice_acknowledged(2)  # a new version needs a new acknowledgement (BR-N4)
