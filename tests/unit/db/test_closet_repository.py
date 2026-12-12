"""Closet storage: change log, deletion and paging (BR-I, BR-Q)."""

from __future__ import annotations

from pathlib import Path

import pytest

from closetcast.db.closet import ClosetRepository
from closetcast.db.photos import PhotoRepository
from closetcast.domain.models import (
    ChangeAction,
    ChangeActor,
    ClosetFilters,
    ItemSource,
)
from tests.support.closet import make_tags
from tests.support.db import make_db
from tests.support.fixed import FixedClock


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock()


@pytest.fixture
def repo(tmp_path: Path, clock: FixedClock) -> ClosetRepository:
    return ClosetRepository(make_db(tmp_path), clock)


def test_manual_item(repo: ClosetRepository, clock: FixedClock) -> None:
    item = repo.add_manual(make_tags(secondary_color="white"))
    assert item.source is ItemSource.MANUAL and item.reviewed and item.photo_ref is None
    assert item.created_at == item.updated_at == clock.now()
    assert repo.get(item.id) == item
    (change,) = repo.changes(item.id)
    assert (change.action, change.actor) == (ChangeAction.CREATED, ChangeActor.USER)
    assert change.before is None and change.after == make_tags(secondary_color="white")


def test_save_tags_logs_only_real_changes(repo: ClosetRepository, clock: FixedClock) -> None:
    item = repo.add_manual(make_tags())
    clock.advance(60)
    same = repo.save_tags(item.id, make_tags())
    assert same is not None and same.updated_at == item.created_at
    assert len(repo.changes(item.id)) == 1
    changed = repo.save_tags(item.id, make_tags(warmth=5))
    assert changed is not None and changed.warmth == 5 and changed.updated_at == clock.now()
    last = repo.changes(item.id)[-1]
    assert last.action is ChangeAction.UPDATED
    assert last.before == make_tags() and last.after == make_tags(warmth=5)


def test_deleted_item_is_gone_but_kept_for_plans(repo: ClosetRepository) -> None:
    item = repo.add_manual(make_tags())
    assert not repo.is_empty()
    deleted = repo.delete(item.id, keep_photo=False)
    assert deleted is not None and deleted.deleted
    assert repo.is_empty() and repo.all_items() == [] and repo.get(item.id) is None
    assert repo.page(ClosetFilters()).total == 0
    kept = repo.get(item.id, include_deleted=True)
    assert kept is not None and kept.deleted
    assert repo.changes(item.id)[-1].action is ChangeAction.DELETED
    # a second delete or an edit changes nothing (BR-I9)
    assert repo.delete(item.id, keep_photo=False) is None
    assert repo.save_tags(item.id, make_tags(warmth=1)) is None
    assert len(repo.changes(item.id)) == 2


@pytest.mark.parametrize("keep", [True, False])
def test_photo_reference_on_delete(tmp_path: Path, clock: FixedClock, keep: bool) -> None:
    db = make_db(tmp_path)
    repo, photos = ClosetRepository(db, clock), PhotoRepository(db, clock)
    photos.claim_batch("a" * 32)
    photo = photos.add_photo("a" * 32, 1, "one.jpg")
    item_id = photos.finish_tagged(photo.id, make_tags())
    assert item_id is not None
    before = repo.delete(item_id, keep_photo=keep)
    assert before is not None and before.photo_ref == "one.jpg"
    assert photos.files_in_use() == ({"one.jpg"} if keep else set())


def test_paging(repo: ClosetRepository, clock: FixedClock) -> None:
    ids = []
    for n in range(7):
        ids.append(repo.add_manual(make_tags(warmth=1 + n % 2)).id)
        clock.advance(n % 3)  # some items share a creation time
    first = repo.page(ClosetFilters(), 1, size=3)
    assert (first.total, first.pages, first.page) == (7, 3, 1)
    assert [i.id for i in first.items] == ids[::-1][:3]
    past_end = repo.page(ClosetFilters(), 99, size=3)
    assert past_end.page == 3 and [i.id for i in past_end.items] == [ids[0]]
    assert repo.page(ClosetFilters(warmth_max=1), 1, size=3).total == 4
    none = repo.page(ClosetFilters(warmth_min=5), 1)
    assert (none.total, none.pages, none.items) == (0, 1, [])


def test_missing_ids(repo: ClosetRepository) -> None:
    item = repo.add_manual(make_tags())
    repo.delete(item.id, keep_photo=False)
    assert repo.missing_ids([item.id, 99]) == {99}
