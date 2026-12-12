"""Context builder, U1 part (business-logic-model 5 step 2)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import date, timedelta

import httpx
import pytest
import respx

from closetcast.db.cache import CacheRepository
from closetcast.db.closet import ClosetRepository
from closetcast.db.profile import ProfileRepository
from closetcast.db.session import Database
from closetcast.domain.errors import ClosetEmptyError, ValidationFailedError
from closetcast.domain.models import Category, ClosetItem, TemperatureSensitivity
from closetcast.services.context_builder import ContextBuilder
from closetcast.tools.closet_search import ClosetSearch
from closetcast.tools.geocoding import GEOCODING_URL, Geocoder
from closetcast.tools.http import create_http_client
from closetcast.tools.style_profile import StyleProfileReader
from closetcast.tools.weather import ARCHIVE_URL, FORECAST_URL, WeatherService
from tests.support.closet import make_tags
from tests.support.fixed import FixedClock

TODAY = date(2026, 12, 11)
GEO = {
    "results": [
        {
            "name": "Ithaca",
            "latitude": 42.44,
            "longitude": -76.5,
            "country": "United States",
            "admin1": "New York",
        }
    ]
}


async def _sleep(_: float) -> None:
    return None


@pytest.fixture
async def builder(database: Database, clock: FixedClock) -> AsyncIterator[ContextBuilder]:
    client = create_http_client()
    cache = CacheRepository(database, clock)
    yield ContextBuilder(
        Geocoder(client, cache, _sleep), WeatherService(client, cache, _sleep), clock
    )
    await client.aclose()


def forecast_route(request: httpx.Request) -> httpx.Response:
    day = request.url.params["start_date"]
    return httpx.Response(
        200,
        json={
            "daily": {
                "time": [day],
                "temperature_2m_max": [10.0],
                "temperature_2m_min": [4.0],
                "precipitation_probability_max": [80],
            }
        },
    )


def archive_route(request: httpx.Request) -> httpx.Response:
    start = date.fromisoformat(request.url.params["start_date"])
    end = date.fromisoformat(request.url.params["end_date"])
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    return httpx.Response(
        200,
        json={
            "daily": {
                "time": [d.isoformat() for d in days],
                "temperature_2m_max": [28.0] * len(days),
                "temperature_2m_min": [20.0] * len(days),
                "precipitation_sum": [0.0] * len(days),
            }
        },
    )


@respx.mock
async def test_build_context(builder: ContextBuilder) -> None:
    respx.get(GEOCODING_URL).mock(return_value=httpx.Response(200, json=GEO))
    respx.get(FORECAST_URL).mock(side_effect=forecast_route)
    respx.get(ARCHIVE_URL).mock(side_effect=archive_route)
    days = [TODAY + timedelta(days=2), date(2027, 6, 1), TODAY + timedelta(days=2)]
    closet = [
        ClosetItem(id=1, category=Category.TOP, warmth=1, rain_suitable=False, formality=2),
        ClosetItem(
            id=2, category=Category.TOP, warmth=1, rain_suitable=False, formality=2, deleted=True
        ),
    ]
    context = await builder.build("Ithaca", days, TemperatureSensitivity.NORMAL, closet=closet)
    assert context.today == TODAY
    assert context.locations[0].display_name.startswith("Ithaca")
    assert [w.day for w in context.weather] == sorted(set(days))  # de-duplicated, ordered
    forecast_needs, typical_needs = (n.needs for n in context.weather_needs)
    assert forecast_needs.outerwear_required and forecast_needs.rain_layer_required
    assert not typical_needs.outerwear_required
    assert context.labels == ["2027-06-01: Typical weather: the date is more than 16 days away"]
    assert [i.id for i in context.closet] == [1]


async def test_past_day_fails_before_any_call(builder: ContextBuilder) -> None:
    with respx.mock(assert_all_called=False) as mock:
        geo = mock.get(GEOCODING_URL).mock(return_value=httpx.Response(200, json=GEO))
        location = await builder.resolve_location("Ithaca")
        weather = mock.get(FORECAST_URL)
        with pytest.raises(ValidationFailedError):
            await builder.weather_for_days(
                location, [TODAY - timedelta(days=1)], TemperatureSensitivity.NORMAL
            )
        assert geo.call_count == 1 and weather.call_count == 0


async def test_day_count_limits(builder: ContextBuilder) -> None:
    with respx.mock() as mock:
        mock.get(GEOCODING_URL).mock(return_value=httpx.Response(200, json=GEO))
        location = await builder.resolve_location("Ithaca")
    with pytest.raises(ValueError):
        await builder.weather_for_days(location, [], TemperatureSensitivity.NORMAL)
    many = [TODAY + timedelta(days=i) for i in range(32)]
    with pytest.raises(ValueError):
        await builder.weather_for_days(location, many, TemperatureSensitivity.NORMAL)


async def test_wardrobe_has_ranked_items_without_photo_details(
    database: Database, clock: FixedClock
) -> None:
    closet, profiles = ClosetRepository(database, clock), ProfileRepository(database, clock)
    client = create_http_client()
    cache = CacheRepository(database, clock)
    geocoder, weather = Geocoder(client, cache, _sleep), WeatherService(client, cache, _sleep)
    with pytest.raises(RuntimeError):
        ContextBuilder(geocoder, weather, clock).wardrobe()
    builder = ContextBuilder(
        geocoder,
        weather,
        clock,
        ClosetSearch(closet, profiles, clock),
        StyleProfileReader(profiles, closet),
    )
    with pytest.raises(ClosetEmptyError):
        builder.wardrobe()
    worn, other = (closet.add_manual(make_tags()).id for _ in range(2))
    profiles.log_worn(TODAY, [worn])
    items, summary = builder.wardrobe()
    assert [i.id for i in items] == [other, worn]
    assert all(i.photo_ref is None and i.created_at is None for i in items)
    assert "Colors to avoid" in summary
    await client.aclose()
