"""Privacy gate: allowed iff the current version is acknowledged (PBT-03; BR-N2, BR-N4)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from closetcast.db.profile import ProfileRepository
from closetcast.domain.errors import PrivacyNoticeRequiredError
from closetcast.domain.models import PrivacyNotice
from closetcast.services.privacy import PrivacyService
from tests.support.db import make_db
from tests.support.fixed import FixedClock


@settings(max_examples=30)
@given(acknowledged=st.sets(st.integers(1, 5), max_size=5), current=st.integers(1, 5))
def test_allowed_iff_current_version_acknowledged(acknowledged: set[int], current: int) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        db = make_db(Path(tmp))
        try:
            profiles = ProfileRepository(db, FixedClock())
            for version in acknowledged:
                profiles.acknowledge_notice(version)
            service = PrivacyService(profiles, PrivacyNotice(version=current, items_sent=("x",)))
            try:
                service.require_acknowledged()
                allowed = True
            except PrivacyNoticeRequiredError:
                allowed = False
            assert allowed is (current in acknowledged)
        finally:
            db.dispose()
