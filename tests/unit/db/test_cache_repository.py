"""CacheRepository examples (BR-C1 to BR-C6)."""

from __future__ import annotations

from datetime import timedelta

import pytest

from closetcast.db.cache import CacheRepository
from closetcast.db.session import Database
from closetcast.domain.models import CacheKind
from tests.support.fixed import FixedClock


@pytest.fixture
def cache(database: Database, clock: FixedClock) -> CacheRepository:
    return CacheRepository(database, clock)


def test_miss(cache: CacheRepository) -> None:
    assert cache.get(CacheKind.GEOCODING, "paris") is None


def test_fresh_hit(cache: CacheRepository, clock: FixedClock) -> None:
    cache.put(CacheKind.GEOCODING, "paris", {"lat": 48.85})
    hit = cache.get(CacheKind.GEOCODING, "paris")
    assert hit is not None and not hit.stale
    assert hit.value == {"lat": 48.85}
    assert hit.fetched_at == clock.now()


def test_kinds_are_separate(cache: CacheRepository) -> None:
    cache.put(CacheKind.GEOCODING, "k", {"a": 1})
    assert cache.get(CacheKind.PLACES, "k") is None


def test_forecast_expires_after_3_hours_and_is_never_stale(
    cache: CacheRepository, clock: FixedClock
) -> None:
    cache.put(CacheKind.FORECAST, "48.85,2.35,2026-12-12", {"t": 1})
    clock.advance(3 * 3600 - 1)
    assert cache.get(CacheKind.FORECAST, "48.85,2.35,2026-12-12") is not None
    clock.advance(1)
    assert cache.get(CacheKind.FORECAST, "48.85,2.35,2026-12-12") is None


@pytest.mark.parametrize("kind", [CacheKind.HISTORICAL, CacheKind.GEOCODING, CacheKind.PLACES])
def test_other_kinds_go_stale_then_missing(
    cache: CacheRepository, clock: FixedClock, kind: CacheKind
) -> None:
    cache.put(kind, "k", {"v": 1})
    clock.advance(timedelta(days=30).total_seconds() - 1)
    fresh = cache.get(kind, "k")
    assert fresh is not None and not fresh.stale
    clock.advance(1)
    stale = cache.get(kind, "k")
    assert stale is not None and stale.stale
    clock.advance(timedelta(days=365).total_seconds() - 1)
    assert cache.get(kind, "k") is not None
    clock.advance(1)
    assert cache.get(kind, "k") is None  # 1 year past expiry counts as missing (BR-C4)


def test_put_replaces(cache: CacheRepository, clock: FixedClock) -> None:
    cache.put(CacheKind.GEOCODING, "k", {"v": 1})
    clock.advance(60)
    cache.put(CacheKind.GEOCODING, "k", {"v": 2})
    hit = cache.get(CacheKind.GEOCODING, "k")
    assert hit is not None and hit.value == {"v": 2} and hit.fetched_at == clock.now()
    assert cache.count() == 1


def test_custom_ttl(cache: CacheRepository, clock: FixedClock) -> None:
    cache.put(CacheKind.PLACES, "k", {"v": 1}, ttl=timedelta(minutes=5))
    clock.advance(300)
    hit = cache.get(CacheKind.PLACES, "k")
    assert hit is not None and hit.stale


@pytest.mark.parametrize("key", ["", "x" * 301])
def test_invalid_keys(cache: CacheRepository, key: str) -> None:
    with pytest.raises(ValueError):
        cache.put(CacheKind.GEOCODING, key, {})


def test_purge_removes_only_entries_a_year_past_expiry(
    cache: CacheRepository, clock: FixedClock
) -> None:
    cache.put(CacheKind.GEOCODING, "old", {"v": 1})
    clock.advance(timedelta(days=200).total_seconds())
    cache.put(CacheKind.GEOCODING, "newer", {"v": 2})
    clock.advance(timedelta(days=200).total_seconds())
    # "old" expired 370 days ago; "newer" 170 days ago
    assert cache.purge_expired() == 1
    assert cache.count() == 1
    assert cache.get(CacheKind.GEOCODING, "newer") is not None
