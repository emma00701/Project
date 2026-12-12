"""Profile storage: privacy notice (BR-N3, BR-N4), profile, ratings and worn log."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from closetcast.db.closet import ClosetRepository
from closetcast.db.profile import ProfileRepository
from closetcast.db.session import Database
from closetcast.domain.models import StyleProfile, TemperatureUnit
from tests.support.closet import make_rating, make_tags
from tests.support.db import make_db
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


# ------------------------------------------------------------------ U2: profile, ratings, worn


def test_profile_defaults_then_saved(tmp_path: Path) -> None:
    repo = ProfileRepository(make_db(tmp_path), FixedClock())
    assert repo.get_profile() == StyleProfile()
    assert repo.get_profile().unit is TemperatureUnit.FAHRENHEIT
    repo.save_profile(StyleProfile(comfort_rules="no heels"))
    repo.save_profile(StyleProfile(comfort_rules="no wool"))
    assert repo.get_profile().comfort_rules == "no wool"


def test_rating_replaces_the_previous_one(tmp_path: Path) -> None:
    repo = ProfileRepository(make_db(tmp_path), FixedClock())
    repo.save_rating(make_rating((3, 1), up=True, comment="nice"))
    repo.save_rating(make_rating((1, 3), up=False, day=2))
    assert repo.ratings() == [make_rating((1, 3), up=False, day=2)]
    assert repo.rating_for((1, 3)) == repo.ratings()[0]
    assert repo.rating_for((1, 2)) is None


def test_worn_log_stores_one_entry_per_day(tmp_path: Path) -> None:
    db = make_db(tmp_path)
    repo, closet = ProfileRepository(db, FixedClock()), ClosetRepository(db, FixedClock())
    a, b = (closet.add_manual(make_tags()).id for _ in range(2))
    repo.log_worn(date(2026, 12, 1), [])
    repo.log_worn(date(2026, 12, 1), [a, a, b])
    repo.log_worn(date(2026, 12, 1), [a])
    repo.log_worn(date(2026, 12, 3), [a])
    assert repo.worn_since(date(2026, 12, 1)) == {a, b}
    assert repo.worn_since(date(2026, 12, 2)) == {a}
    assert repo.worn_since(date(2026, 12, 4)) == set()
