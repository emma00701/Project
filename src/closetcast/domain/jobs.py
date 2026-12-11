"""Job error classes, per-type policy, backoff and transitions (business-logic-model section 3).

Pure functions; the job runner and repository apply the results.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from closetcast.domain.clock import RandomSource
from closetcast.domain.models import ErrorClass, JobState, JobType

TEMPORARY_CODES = frozenset({"LLM_UNAVAILABLE", "GEOCODING_UNAVAILABLE", "WEATHER_UNAVAILABLE"})
BLOCKED_CODES = frozenset({"LLM_NOT_CONFIGURED", "LLM_AUTH_FAILED", "LLM_QUOTA_EXHAUSTED"})

MAX_ATTEMPTS: dict[JobType, int | None] = {
    JobType.TAG_PHOTO: None,  # no limit while failures are temporary (CQ7)
    JobType.PLAN_TRIP: 3,  # 3 attempts in total (CQ11)
}

TAG_PHOTO_BASE_S = 15.0
TAG_PHOTO_CAP_S = 15 * 60.0
TAG_PHOTO_JITTER = 0.2
PLAN_TRIP_DELAYS_S = (10.0, 20.0)


def classify(code: str) -> ErrorClass:
    if code in TEMPORARY_CODES:
        return ErrorClass.TEMPORARY
    if code in BLOCKED_CODES:
        return ErrorClass.BLOCKED
    return ErrorClass.PERMANENT


def backoff_delay(job_type: JobType, failed_attempts: int, rng: RandomSource) -> timedelta:
    """Delay before the next attempt after ``failed_attempts`` (>= 1) failures (U1-R7)."""
    n = max(1, failed_attempts)
    if job_type is JobType.PLAN_TRIP:
        return timedelta(seconds=PLAN_TRIP_DELAYS_S[min(n, len(PLAN_TRIP_DELAYS_S)) - 1])
    base = min(TAG_PHOTO_BASE_S * 2 ** min(n - 1, 30), TAG_PHOTO_CAP_S)
    factor = rng.uniform(1 - TAG_PHOTO_JITTER, 1 + TAG_PHOTO_JITTER)
    return timedelta(seconds=base * factor)


@dataclass(frozen=True)
class FailureOutcome:
    state: JobState
    failed_attempts: int
    next_attempt_at: datetime | None
    last_error_code: str


def after_failure(
    job_type: JobType,
    failed_attempts: int,
    code: str,
    now: datetime,
    rng: RandomSource,
) -> FailureOutcome:
    """Next state after a failed attempt (business-logic-model section 3 table)."""
    error_class = classify(code)
    if error_class is ErrorClass.BLOCKED and job_type is JobType.TAG_PHOTO:
        # paused until a resume trigger; attempts unchanged (CQ8, CQ9 = B)
        return FailureOutcome(JobState.WAITING_RETRY, failed_attempts, None, code)
    attempts = failed_attempts + 1
    if error_class is not ErrorClass.TEMPORARY:
        return FailureOutcome(JobState.FAILED, attempts, None, code)
    limit = MAX_ATTEMPTS[job_type]
    if limit is not None and attempts >= limit:
        return FailureOutcome(JobState.FAILED, attempts, None, code)
    return FailureOutcome(
        JobState.WAITING_RETRY, attempts, now + backoff_delay(job_type, attempts, rng), code
    )
