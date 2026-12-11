"""Job policy properties: backoff bounds and transition invariants (PBT-03)."""

from __future__ import annotations

from datetime import datetime, timedelta

from hypothesis import given
from hypothesis import strategies as st

from closetcast.domain.errors import CATALOG
from closetcast.domain.jobs import (
    MAX_ATTEMPTS,
    after_failure,
    backoff_delay,
    classify,
)
from closetcast.domain.models import ErrorClass, JobState, JobType
from tests.strategies.domain import aware_datetimes
from tests.support.fixed import FixedRandom

attempts = st.integers(min_value=0, max_value=1_000)
fractions = st.floats(min_value=0, max_value=1)
job_types = st.sampled_from(list(JobType))
codes = st.sampled_from(sorted(CATALOG))


@given(n=st.integers(min_value=1, max_value=10_000), f=fractions)
def test_tag_photo_backoff_bounds(n: int, f: float) -> None:
    delay = backoff_delay(JobType.TAG_PHOTO, n, FixedRandom(f)).total_seconds()
    assert 15 * 0.8 - 1e-6 <= delay <= 15 * 60 * 1.2 + 1e-6


@given(n=st.integers(min_value=1, max_value=60))
def test_tag_photo_backoff_never_shrinks(n: int) -> None:
    rng = FixedRandom(0.5)
    assert backoff_delay(JobType.TAG_PHOTO, n, rng) <= backoff_delay(JobType.TAG_PHOTO, n + 1, rng)


@given(t=job_types, n=attempts, code=codes, now=aware_datetimes, f=fractions)
def test_after_failure_invariants(t: JobType, n: int, code: str, now: datetime, f: float) -> None:
    out = after_failure(t, n, code, now, FixedRandom(f))
    assert out.last_error_code == code
    assert out.state in (JobState.WAITING_RETRY, JobState.FAILED)
    if out.state is JobState.FAILED:
        assert out.next_attempt_at is None
    blocked_pause = t is JobType.TAG_PHOTO and classify(code) is ErrorClass.BLOCKED
    assert out.failed_attempts == (n if blocked_pause else n + 1)
    if out.next_attempt_at is not None:
        assert out.state is JobState.WAITING_RETRY
        assert now < out.next_attempt_at <= now + timedelta(minutes=18)
    if classify(code) is ErrorClass.PERMANENT:
        assert out.state is JobState.FAILED
    limit = MAX_ATTEMPTS[t]
    if limit is not None:
        assert out.failed_attempts <= max(limit, n + 1)
        if out.state is JobState.WAITING_RETRY:
            assert out.failed_attempts < limit
    else:
        if classify(code) is not ErrorClass.PERMANENT:
            assert out.state is JobState.WAITING_RETRY
