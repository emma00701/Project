"""Storage round trips, filters in SQL and paging (PBT-02, PBT-04, PBT-05)."""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from closetcast.db.closet import ClosetRepository
from closetcast.db.profile import ProfileRepository
from closetcast.db.session import Database
from closetcast.domain.closet import filter_items, page_order, tags_of
from closetcast.domain.models import ClosetFilters, ItemTags, Rating, StyleProfile
from tests.strategies.closet import closet_filters, item_tags, profiles, ratings_over
from tests.support.closet import make_tags
from tests.support.db import make_db
from tests.support.fixed import FixedClock


@contextmanager
def temporary_db() -> Iterator[Database]:
    folder = Path(tempfile.mkdtemp(prefix="cc-closet-"))
    db = make_db(folder)
    try:
        yield db
    finally:
        db.dispose()
        shutil.rmtree(folder, ignore_errors=True)


@given(tags=item_tags(), edited=item_tags())
def test_saved_tags_read_back_equal(tags: ItemTags, edited: ItemTags) -> None:
    with temporary_db() as db:
        repo = ClosetRepository(db, FixedClock())
        item = repo.add_manual(tags)
        stored = repo.get(item.id)
        assert stored is not None and tags_of(stored) == tags
        repo.save_tags(item.id, edited)
        stored = repo.get(item.id)
        assert stored is not None and tags_of(stored) == edited


@given(
    closet=st.lists(st.tuples(item_tags(), st.booleans(), st.integers(0, 2)), max_size=12),
    filters=closet_filters(),
    size=st.integers(1, 5),
)
def test_pages_hold_every_match_once_in_order(
    closet: list[tuple[ItemTags, bool, int]], filters: ClosetFilters, size: int
) -> None:
    with temporary_db() as db:
        clock = FixedClock()
        repo = ClosetRepository(db, clock)
        for tags, deleted, wait in closet:
            item = repo.add_manual(tags)
            if deleted:
                repo.delete(item.id, keep_photo=False)
            clock.advance(wait)
        first = repo.page(filters, 1, size)
        paged = [i for n in range(1, first.pages + 1) for i in repo.page(filters, n, size).items]
        # the pure rules are the oracle for the SQL version
        assert paged == page_order(filter_items(repo.all_items(include_deleted=True), filters))
        assert first.total == len(paged)


@given(profile=profiles(), ratings=ratings_over([1, 2, 3, 4], max_size=5))
def test_profile_and_ratings_read_back_equal(profile: StyleProfile, ratings: list[Rating]) -> None:
    with temporary_db() as db:
        repo = ProfileRepository(db, FixedClock())
        repo.save_profile(profile)
        assert repo.get_profile() == profile
        for rating in ratings:
            repo.save_rating(rating)
            repo.save_rating(rating)  # saving twice equals saving once
        by_key = {r.outfit_key: r for r in ratings}
        assert {r.outfit_key: r for r in repo.ratings()} == by_key
        assert len(repo.ratings()) == len(by_key)


@given(entries=st.lists(st.tuples(st.integers(0, 4), st.integers(1, 3)), max_size=8))
def test_logging_worn_twice_equals_once(entries: list[tuple[int, int]]) -> None:
    start = date(2026, 12, 1)
    with temporary_db() as db:
        repo, closet = ProfileRepository(db, FixedClock()), ClosetRepository(db, FixedClock())
        for _ in range(3):
            closet.add_manual(make_tags())
        for day, item in [*entries, *entries]:
            repo.log_worn(start + timedelta(days=day), [item])
        for since in range(6):
            expected = {item for day, item in entries if day >= since}
            assert repo.worn_since(start + timedelta(days=since)) == expected
