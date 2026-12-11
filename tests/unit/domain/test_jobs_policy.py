"""Job error classes, backoff and transitions (business-logic-model section 3)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from closetcast.domain.jobs import after_failure, backoff_delay, classify
from closetcast.domain.models import ErrorClass, JobState, JobType
from tests.support.fixed import FixedRandom

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
MID = FixedRandom(0.5)  # no jitter


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("LLM_UNAVAILABLE", ErrorClass.TEMPORARY),
        ("WEATHER_UNAVAILABLE", ErrorClass.TEMPORARY),
        ("LLM_AUTH_FAILED", ErrorClass.BLOCKED),
        ("LLM_QUOTA_EXHAUSTED", ErrorClass.BLOCKED),
        ("LLM_NOT_CONFIGURED", ErrorClass.BLOCKED),
        ("LLM_OUTPUT_INVALID", ErrorClass.PERMANENT),
        ("TAGGING_FAILED", ErrorClass.PERMANENT),
    ],
)
def test_classify(code: str, expected: ErrorClass) -> None:
    assert classify(code) is expected


def test_tag_photo_backoff_doubles_to_cap() -> None:
    seconds = [backoff_delay(JobType.TAG_PHOTO, n, MID).total_seconds() for n in range(1, 10)]
    assert seconds[:4] == [15, 30, 60, 120]
    assert seconds[-1] == 900


def test_tag_photo_jitter_bounds() -> None:
    low = backoff_delay(JobType.TAG_PHOTO, 1, FixedRandom(0.0)).total_seconds()
    high = backoff_delay(JobType.TAG_PHOTO, 1, FixedRandom(1.0)).total_seconds()
    assert low == pytest.approx(12.0) and high == pytest.approx(18.0)


def test_plan_trip_delays() -> None:
    assert backoff_delay(JobType.PLAN_TRIP, 1, MID) == timedelta(seconds=10)
    assert backoff_delay(JobType.PLAN_TRIP, 2, MID) == timedelta(seconds=20)


def test_tag_photo_temporary_failure_waits() -> None:
    out = after_failure(JobType.TAG_PHOTO, 0, "LLM_UNAVAILABLE", NOW, MID)
    assert out.state is JobState.WAITING_RETRY
    assert out.failed_attempts == 1
    assert out.next_attempt_at == NOW + timedelta(seconds=15)


def test_tag_photo_never_runs_out_of_temporary_attempts() -> None:
    out = after_failure(JobType.TAG_PHOTO, 500, "LLM_UNAVAILABLE", NOW, MID)
    assert out.state is JobState.WAITING_RETRY
    assert out.next_attempt_at == NOW + timedelta(minutes=15)


def test_tag_photo_blocked_pauses_without_time_or_attempt() -> None:
    out = after_failure(JobType.TAG_PHOTO, 2, "LLM_QUOTA_EXHAUSTED", NOW, MID)
    assert out.state is JobState.WAITING_RETRY
    assert out.next_attempt_at is None
    assert out.failed_attempts == 2


def test_tag_photo_permanent_fails() -> None:
    out = after_failure(JobType.TAG_PHOTO, 0, "TAGGING_FAILED", NOW, MID)
    assert out.state is JobState.FAILED and out.failed_attempts == 1


def test_plan_trip_three_attempts_then_fails() -> None:
    first = after_failure(JobType.PLAN_TRIP, 0, "WEATHER_UNAVAILABLE", NOW, MID)
    second = after_failure(JobType.PLAN_TRIP, 1, "WEATHER_UNAVAILABLE", NOW, MID)
    third = after_failure(JobType.PLAN_TRIP, 2, "WEATHER_UNAVAILABLE", NOW, MID)
    assert first.next_attempt_at == NOW + timedelta(seconds=10)
    assert second.next_attempt_at == NOW + timedelta(seconds=20)
    assert third.state is JobState.FAILED and third.failed_attempts == 3


def test_plan_trip_blocked_fails_at_once() -> None:
    out = after_failure(JobType.PLAN_TRIP, 0, "LLM_AUTH_FAILED", NOW, MID)
    assert out.state is JobState.FAILED and out.last_error_code == "LLM_AUTH_FAILED"
