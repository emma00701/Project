"""Geocoding with cache and stale fallback (BR-G, BR-C)."""

from __future__ import annotations

from datetime import timedelta

import httpx
import pytest
import respx

from closetcast.db.cache import CacheRepository
from closetcast.domain.errors import (
    CityNotFoundError,
    GeocodingUnavailableError,
    ValidationFailedError,
)
from closetcast.tools.geocoding import GEOCODING_URL, Geocoder
from tests.support.fixed import FixedClock
from tests.unit.tools.conftest import SleepRecorder

RESULTS = {
    "results": [
        {
            "name": "Portland",
            "latitude": 45.52,
            "longitude": -122.68,
            "country": "United States",
            "admin1": "Oregon",
        },
        {
            "name": "Portland",
            "latitude": 43.66,
            "longitude": -70.26,
            "country": "United States",
            "admin1": "Maine",
        },
    ]
}


@pytest.fixture
def geocoder(client: httpx.AsyncClient, cache: CacheRepository, sleep: SleepRecorder) -> Geocoder:
    return Geocoder(client, cache, sleep)


@respx.mock
async def test_top_result_and_qualifier(geocoder: Geocoder) -> None:
    route = respx.get(GEOCODING_URL).mock(return_value=httpx.Response(200, json=RESULTS))
    top = await geocoder.geocode("  Portland ")
    maine = await geocoder.geocode("Portland, maine")
    assert top.region == "Oregon" and maine.region == "Maine"
    assert maine.display_name.startswith("Portland")
    assert route.calls[0].request.url.params["name"] == "Portland"
    assert route.calls[1].request.url.params["name"] == "Portland"


@respx.mock
async def test_cache_hit_avoids_the_service(geocoder: Geocoder) -> None:
    route = respx.get(GEOCODING_URL).mock(return_value=httpx.Response(200, json=RESULTS))
    first = await geocoder.geocode("Portland")
    second = await geocoder.geocode("portland")
    assert route.call_count == 1
    assert second.latitude == first.latitude and not second.freshness.stale


@respx.mock
async def test_not_found_is_not_cached(geocoder: Geocoder, cache: CacheRepository) -> None:
    respx.get(GEOCODING_URL).mock(return_value=httpx.Response(200, json={}))
    with pytest.raises(CityNotFoundError):
        await geocoder.geocode("Atlantis")
    with pytest.raises(CityNotFoundError):
        await geocoder.geocode("Portland, Narnia")
    assert cache.count() == 0


@respx.mock
async def test_failure_without_cache(geocoder: Geocoder) -> None:
    respx.get(GEOCODING_URL).mock(return_value=httpx.Response(503))
    with pytest.raises(GeocodingUnavailableError):
        await geocoder.geocode("Lima")


@respx.mock
async def test_failure_with_expired_cache_uses_stale(geocoder: Geocoder, clock: FixedClock) -> None:
    route = respx.get(GEOCODING_URL)
    route.mock(return_value=httpx.Response(200, json=RESULTS))
    await geocoder.geocode("Portland")
    clock.advance(timedelta(days=40).total_seconds())
    route.mock(return_value=httpx.Response(500))
    stale = await geocoder.geocode("Portland")
    assert stale.freshness.stale and stale.region == "Oregon"


@respx.mock
async def test_invalid_input_never_calls_the_service(geocoder: Geocoder) -> None:
    route = respx.get(GEOCODING_URL)
    with pytest.raises(ValidationFailedError):
        await geocoder.geocode("<script>")
    assert route.call_count == 0


@respx.mock
async def test_malformed_results_are_skipped(geocoder: Geocoder) -> None:
    respx.get(GEOCODING_URL).mock(
        return_value=httpx.Response(
            200, json={"results": [{"name": "X"}, {**RESULTS["results"][0], "latitude": 999}]}
        )
    )
    with pytest.raises(CityNotFoundError):
        await geocoder.geocode("Portland")
