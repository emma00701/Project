"""Stateful tests for photo states and for the closet with its change log (PBT-06)."""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

from closetcast.db.closet import ClosetRepository
from closetcast.db.jobs import JobRepository
from closetcast.db.photos import PhotoRepository
from closetcast.domain.closet import tags_of
from closetcast.domain.models import ChangeAction, ItemTags, JobType, PhotoStatus
from tests.strategies.closet import item_tags
from tests.support.closet import make_tags
from tests.support.db import make_db
from tests.support.fixed import FixedClock

BATCH = "d" * 32


class _DbMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self.tmp = Path(tempfile.mkdtemp(prefix="cc-stateful-"))
        self.db = make_db(self.tmp)
        self.clock = FixedClock()

    def teardown(self) -> None:
        self.db.dispose()
        shutil.rmtree(self.tmp, ignore_errors=True)


@dataclass
class ModelPhoto:
    status: PhotoStatus = PhotoStatus.PENDING
    dismissed: bool = False
    has_file: bool = True
    job: str | None = None  # None, "active" or "finished"


class PhotoMachine(_DbMachine):
    """Each rule is one saved step, so stopping between any two rules is a crash."""

    def __init__(self) -> None:
        super().__init__()
        self.photos = PhotoRepository(self.db, self.clock)
        self.jobs = JobRepository(self.db, self.clock)
        self.closet = ClosetRepository(self.db, self.clock)
        self.model: dict[int, ModelPhoto] = {}
        self.photos.claim_batch(BATCH)

    def _pick(self, data: st.DataObject) -> tuple[int, ModelPhoto]:
        photo_id = data.draw(st.sampled_from(sorted(self.model)))
        return photo_id, self.model[photo_id]

    @precondition(lambda self: len(self.model) < 20)
    @rule()
    def add(self) -> None:
        position = len(self.model) + 1
        photo = self.photos.add_photo(BATCH, position, f"{position}.jpg")
        self.model[photo.id] = ModelPhoto()

    @precondition(lambda self: self.model)
    @rule(data=st.data(), finished=st.booleans())
    def give_job(self, data: st.DataObject, finished: bool) -> None:
        photo_id, expected = self._pick(data)
        job = self.jobs.create(JobType.TAG_PHOTO, {"photo_id": photo_id})
        self.photos.set_job(photo_id, job.id)
        if finished:
            while (claimed := self.jobs.claim_next()) is not None and claimed.id != job.id:
                pass
            assert self.jobs.complete(job.id)
        expected.job = "finished" if finished else "active"

    @precondition(lambda self: self.model)
    @rule(data=st.data())
    def tag(self, data: st.DataObject) -> None:
        photo_id, expected = self._pick(data)
        item_id = self.photos.finish_tagged(photo_id, make_tags())
        assert (item_id is not None) == (expected.status is PhotoStatus.PENDING)
        if item_id is not None:
            expected.status = PhotoStatus.TAGGED

    @precondition(lambda self: self.model)
    @rule(data=st.data())
    def not_clothing(self, data: st.DataObject) -> None:
        photo_id, expected = self._pick(data)
        released = self.photos.finish_not_clothing(photo_id)
        assert (released is not None) == (expected.status is PhotoStatus.PENDING)
        if released is not None:
            expected.status, expected.has_file = PhotoStatus.NOT_CLOTHING, False

    @precondition(lambda self: self.model)
    @rule(data=st.data())
    def fail(self, data: st.DataObject) -> None:
        photo_id, expected = self._pick(data)
        changed = self.photos.fail(photo_id, "TAGGING_FAILED")
        assert changed == (expected.status is PhotoStatus.PENDING)
        if changed:
            expected.status = PhotoStatus.FAILED

    @precondition(lambda self: self.model)
    @rule(data=st.data())
    def retry(self, data: st.DataObject) -> None:
        photo_id, expected = self._pick(data)
        changed = self.photos.retry(photo_id)
        assert changed == (expected.status is PhotoStatus.FAILED and not expected.dismissed)
        if changed:
            expected.status, expected.job = PhotoStatus.PENDING, None

    @precondition(lambda self: self.model)
    @rule(data=st.data())
    def dismiss(self, data: st.DataObject) -> None:
        photo_id, expected = self._pick(data)
        released = self.photos.dismiss(photo_id)
        allowed = expected.status in (PhotoStatus.FAILED, PhotoStatus.NOT_CLOTHING)
        assert (released is not None) == (allowed and not expected.dismissed and expected.has_file)
        if allowed and not expected.dismissed:
            expected.dismissed, expected.has_file = True, False

    @rule()
    def restart(self) -> None:
        self.photos.close_receiving()
        waiting = [
            i
            for i, p in self.model.items()
            if p.status is PhotoStatus.PENDING and p.job != "active"
        ]
        assert self.photos.pending_without_job() == waiting
        for photo_id in waiting:
            self.photos.set_job(photo_id, self.jobs.create(JobType.TAG_PHOTO, {}).id)
            self.model[photo_id].job = "active"
        assert self.photos.pending_without_job() == []

    @invariant()
    def matches_model(self) -> None:
        tagged = 0
        for photo_id, expected in self.model.items():
            stored = self.photos.get(photo_id)
            assert stored is not None
            assert (stored.status, stored.dismissed) == (expected.status, expected.dismissed)
            assert (stored.photo_ref is not None) == expected.has_file
            tagged += expected.status is PhotoStatus.TAGGED
        assert len(self.closet.all_items()) == tagged  # never two items for one photo


class ClosetMachine(_DbMachine):
    def __init__(self) -> None:
        super().__init__()
        self.closet = ClosetRepository(self.db, self.clock)
        self.active: dict[int, ItemTags] = {}
        self.deleted: set[int] = set()
        self.log_length: dict[int, int] = {}

    @rule(tags=item_tags())
    def add(self, tags: ItemTags) -> None:
        item = self.closet.add_manual(tags)
        assert item.id not in self.log_length
        self.active[item.id] = tags
        self.log_length[item.id] = 1

    @precondition(lambda self: self.log_length)
    @rule(data=st.data(), tags=item_tags(), same=st.booleans())
    def edit(self, data: st.DataObject, tags: ItemTags, same: bool) -> None:
        item_id = data.draw(st.sampled_from(sorted(self.log_length)))
        new = self.active.get(item_id, tags) if same else tags
        result = self.closet.save_tags(item_id, new)
        assert (result is None) == (item_id in self.deleted)
        if result is not None:
            self.log_length[item_id] += new != self.active[item_id]
            self.active[item_id] = new

    @precondition(lambda self: self.log_length)
    @rule(data=st.data(), keep=st.booleans())
    def delete(self, data: st.DataObject, keep: bool) -> None:
        item_id = data.draw(st.sampled_from(sorted(self.log_length)))
        result = self.closet.delete(item_id, keep_photo=keep)
        assert (result is None) == (item_id in self.deleted)
        if result is not None:
            del self.active[item_id]
            self.deleted.add(item_id)
            self.log_length[item_id] += 1

    @invariant()
    def matches_model_and_log(self) -> None:
        assert {i.id: tags_of(i) for i in self.closet.all_items()} == self.active
        for item_id, length in self.log_length.items():
            changes = self.closet.changes(item_id)
            assert len(changes) == length
            replayed: ItemTags | None = None
            for change in changes:
                assert change.before == replayed
                replayed = None if change.action is ChangeAction.DELETED else change.after
            assert replayed == self.active.get(item_id)


TestPhotoStates = PhotoMachine.TestCase
TestPhotoStates.settings = settings(max_examples=40, stateful_step_count=25, deadline=None)
TestClosetLog = ClosetMachine.TestCase
TestClosetLog.settings = settings(max_examples=40, stateful_step_count=20, deadline=None)
