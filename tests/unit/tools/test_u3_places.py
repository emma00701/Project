"""Venue lookup: mapping, cache, limiter, no retry, stale fallback (U3 BR-PN; NFR design 6)."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
import respx

from closetcast.db.cache import TTL, CacheRepository
from closetcast.domain.models import CacheKind, PlaceConfidence, PlaceType
from closetcast.tools.http import MinIntervalLimiter
from closetcast.tools.places import (
    NOMINATIM_INTERVAL_S,
    NOMINATIM_URL,
    PlaceArgs,
    PlaceLookup,
    PlacesUnavailableError,
    make_place_tool,
    place_cache_key,
)
from tests.support.fixed import FixedClock
from tests.unit.tools.conftest import SleepRecorder

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "nominatim"


def fixture(name: str) -> object:
    return json.loads((FIXTURES / f"{name}.json").read_text("utf-8"))


@pytest.fixture
def places(
    client: httpx.AsyncClient, cache: CacheRepository, clock: FixedClock, sleep: SleepRecorder
) -> PlaceLookup:
    return PlaceLookup(client, cache, MinIntervalLimiter(NOMINATIM_INTERVAL_S, clock, sleep))


@pytest.mark.parametrize(
    ("name", "expected", "confidence"),
    [
        ("sagrada_familia", PlaceType.PLACE_OF_WORSHIP, PlaceConfidence.HIGH),
        ("restaurant", PlaceType.RESTAURANT_BAR, PlaceConfidence.HIGH),
        ("park", PlaceType.PARK_OUTDOORS, PlaceConfidence.HIGH),
    ],
)
@respx.mock
async def test_recorded_results_map_to_place_types(
    places: PlaceLookup, name: str, expected: PlaceType, confidence: PlaceConfidence
) -> None:
    respx.get(NOMINATIM_URL).mock(return_value=httpx.Response(200, json=fixture(name)))
    info = await places.lookup_place("Somewhere", "Barcelona")
    assert info is not None
    assert (info.place_type, info.confidence) == (expected, confidence)


@respx.mock
async def test_the_query_goes_only_to_nominatim_with_encoded_parameters(
    places: PlaceLookup,
) -> None:
    route = respx.get(NOMINATIM_URL).mock(
        return_value=httpx.Response(200, json=fixture("sagrada_familia"))
    )
    info = await places.lookup_place("Sagrada Família & <b>", "Barcelona/../x?y=1")
    assert info is not None and info.display_name.startswith("Basílica de la Sagrada Família")
    request = route.calls[0].request
    assert request.url.host == "nominatim.openstreetmap.org"
    assert request.url.path == "/search"
    assert dict(request.url.params) == {
        "q": "Sagrada Família & <b>, Barcelona/../x?y=1",
        "format": "jsonv2",
        "limit": "1",
        "extratags": "1",
    }


@respx.mock
async def test_not_found_is_cached_and_returns_none(
    places: PlaceLookup, cache: CacheRepository
) -> None:
    route = respx.get(NOMINATIM_URL).mock(return_value=httpx.Response(200, json=[]))
    assert await places.lookup_place("Bob's backyard", "Ithaca") is None
    assert await places.lookup_place("  BOB'S   backyard ", "ithaca ") is None
    assert route.call_count == 1  # the second answer came from the cache
    hit = cache.get(CacheKind.PLACES, place_cache_key("Bob's backyard", "Ithaca"))
    assert hit is not None and hit.value == {"found": False, "place": None}


@respx.mock
async def test_fresh_cache_hits_skip_the_limiter(places: PlaceLookup, sleep: SleepRecorder) -> None:
    respx.get(NOMINATIM_URL).mock(return_value=httpx.Response(200, json=fixture("park")))
    for _ in range(3):
        await places.lookup_place("Example Lake Park", "Ithaca")
    assert sleep.calls == []


@respx.mock
async def test_requests_are_spaced_one_second_apart(
    places: PlaceLookup, sleep: SleepRecorder
) -> None:
    respx.get(NOMINATIM_URL).mock(return_value=httpx.Response(200, json=fixture("park")))
    await places.lookup_place("Park one", "Ithaca")
    await places.lookup_place("Park two", "Ithaca")
    assert sleep.calls == [pytest.approx(NOMINATIM_INTERVAL_S)]


@pytest.mark.parametrize(
    "failure",
    [httpx.Response(503), httpx.Response(429), httpx.TimeoutException("slow")],
)
@respx.mock
async def test_one_request_no_retry_then_unavailable(
    places: PlaceLookup, failure: httpx.Response | Exception
) -> None:
    route = respx.get(NOMINATIM_URL)
    if isinstance(failure, httpx.Response):
        route.mock(return_value=failure)
    else:
        route.mock(side_effect=failure)
    with pytest.raises(PlacesUnavailableError) as exc:
        await places.lookup_place("Sagrada Família", "Barcelona")
    assert exc.value.code == "PLACES_UNAVAILABLE"
    assert route.call_count == 1


@respx.mock
async def test_expired_entry_is_used_when_the_service_fails(
    places: PlaceLookup, clock: FixedClock
) -> None:
    route = respx.get(NOMINATIM_URL).mock(
        return_value=httpx.Response(200, json=fixture("sagrada_familia"))
    )
    await places.lookup("Sagrada Família", "Barcelona")
    clock.advance((TTL[CacheKind.PLACES] + timedelta(days=1)).total_seconds())
    route.mock(return_value=httpx.Response(503))
    result = await places.lookup("Sagrada Família", "Barcelona")
    assert result.stale is True
    assert result.info is not None and result.info.place_type is PlaceType.PLACE_OF_WORSHIP


@respx.mock
async def test_unexpected_payload_is_unavailable(places: PlaceLookup) -> None:
    respx.get(NOMINATIM_URL).mock(return_value=httpx.Response(200, json={"error": "x"}))
    with pytest.raises(PlacesUnavailableError):
        await places.lookup_place("Somewhere", "Ithaca")


@respx.mock
async def test_place_tool_for_u4(places: PlaceLookup) -> None:
    respx.get(NOMINATIM_URL).mock(return_value=httpx.Response(200, json=fixture("restaurant")))
    result = await make_place_tool(places)(PlaceArgs(name="Example Bistro", city="Ithaca"))
    assert result.place is not None and result.place.place_type is PlaceType.RESTAURANT_BAR


async def test_nothing_about_the_venue_is_logged(
    places: PlaceLookup, caplog: pytest.LogCaptureFixture
) -> None:
    with respx.mock:
        respx.get(NOMINATIM_URL).mock(return_value=httpx.Response(500))
        with pytest.raises(PlacesUnavailableError):
            await places.lookup_place("SECRETVENUE", "SECRETCITY")
    assert "SECRETVENUE" not in caplog.text and "SECRETCITY" not in caplog.text
