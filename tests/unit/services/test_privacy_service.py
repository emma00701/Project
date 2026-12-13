"""Privacy-notice gate (BR-N2 to BR-N5)."""

from __future__ import annotations

import pytest

from closetcast.db.profile import ProfileRepository
from closetcast.db.session import Database
from closetcast.domain.errors import PrivacyNoticeRequiredError
from closetcast.domain.models import PrivacyNotice
from closetcast.services.privacy import PrivacyService
from tests.support.fixed import FixedClock


def test_gate_acknowledge_and_version_bump(database: Database, clock: FixedClock) -> None:
    profiles = ProfileRepository(database, clock)
    service = PrivacyService(profiles)
    assert not service.is_acknowledged()
    with pytest.raises(PrivacyNoticeRequiredError) as exc:
        service.require_acknowledged()
    assert exc.value.status == 409
    first = service.acknowledge()
    service.require_acknowledged()
    assert service.acknowledge() == first  # idempotent
    bumped = PrivacyService(
        profiles, PrivacyNotice(version=service.notice.version + 1, items_sent=("x",))
    )
    assert not bumped.is_acknowledged()  # BR-N4


def test_return_path() -> None:
    assert PrivacyService.return_path("/closet") == "/closet"
    assert PrivacyService.return_path("https://evil.example") == "/"
