"""A real container for U3 service and page tests: fake AI, fake network, seeded closet.

The network fake answers Open-Meteo geocoding, forecast and archive requests and
Nominatim searches (from ``tests/fixtures/nominatim``). Everything is synthetic: no
photos, no personal data, no key.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import httpx

from closetcast.container import AppContainer
from closetcast.domain.models import (
    Freshness,
    GeoLocation,
    StyleProfile,
    TemperatureUnit,
)
from tests.fakes.llm import FakeLLMClient
from tests.support.app import make_container
from tests.support.closet import make_tags
from tests.support.fixed import FixedClock

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "nominatim"
CITIES = {
    "ithaca": {
        "name": "Ithaca",
        "latitude": 42.44,
        "longitude": -76.5,
        "country": "United States",
        "admin1": "New York",
    },
    "barcelona": {
        "name": "Barcelona",
        "latitude": 41.39,
        "longitude": 2.17,
        "country": "Spain",
        "admin1": "Catalonia",
    },
}
VENUES = {"sagrada familia": "sagrada_familia", "example bistro": "restaurant"}


class U3Network:
    """Cities, weather and venues. Set ``high``, ``low`` and ``rain`` to change the day."""

    def __init__(self) -> None:
        self.high, self.low, self.rain = 18.0, 13.0, 10
        self.weather_down = False
        self.places_down = False
        self.calls: list[str] = []
        self.place_queries: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        params = request.url.params
        self.calls.append(host)
        if host == "geocoding-api.open-meteo.com":
            found = CITIES.get(params["name"].casefold())
            return httpx.Response(200, json={"results": [found] if found else []})
        if host == "api.open-meteo.com":
            if self.weather_down:
                return httpx.Response(503)
            day = params["start_date"]
            daily = {
                "time": [day],
                "temperature_2m_max": [self.high],
                "temperature_2m_min": [self.low],
                "precipitation_probability_max": [self.rain],
            }
            return httpx.Response(200, json={"daily": daily})
        if host == "archive-api.open-meteo.com":
            start = date.fromisoformat(params["start_date"])
            end = date.fromisoformat(params["end_date"])
            days = [(start + timedelta(n)).isoformat() for n in range((end - start).days + 1)]
            daily = {
                "time": days,
                "temperature_2m_max": [self.high] * len(days),
                "temperature_2m_min": [self.low] * len(days),
                "precipitation_sum": [0.0] * len(days),
            }
            return httpx.Response(200, json={"daily": daily})
        if host == "nominatim.openstreetmap.org":
            query = params["q"]
            self.place_queries.append(query)
            if self.places_down:
                return httpx.Response(503)
            venue = query.split(",")[0].casefold().replace("í", "i")
            name = VENUES.get(venue)
            payload = json.loads((FIXTURES / f"{name}.json").read_text("utf-8")) if name else []
            return httpx.Response(200, json=payload)
        return httpx.Response(404)


HOME = GeoLocation(
    name="Ithaca",
    region="New York",
    country="United States",
    latitude=42.44,
    longitude=-76.5,
    freshness=Freshness(fetched_at=FixedClock().now()),
)

# Seeded closet: (name, tags). IDs are assigned in this order, starting at 1.
CLOSET: list[tuple[str, dict[str, Any]]] = [
    ("tee", {"category": "top", "subcategory": "t-shirt", "formality": 1, "warmth": 1}),
    ("shirt", {"category": "top", "subcategory": "oxford shirt", "formality": 3, "warmth": 2}),
    ("jeans", {"category": "bottom", "subcategory": "jeans", "formality": 2, "warmth": 3}),
    ("jeans2", {"category": "bottom", "subcategory": "black jeans", "formality": 2, "warmth": 3}),
    ("chinos", {"category": "bottom", "subcategory": "chinos", "formality": 3, "warmth": 2}),
    ("sneakers", {"category": "shoes", "subcategory": "sneakers", "formality": 2, "warmth": 2}),
    ("loafers", {"category": "shoes", "subcategory": "loafers", "formality": 3, "warmth": 2}),
    ("coat", {"category": "outerwear", "subcategory": "wool coat", "formality": 3, "warmth": 4,
              "rain_suitable": False}),
    ("rain_jacket", {"category": "outerwear", "subcategory": "rain jacket", "formality": 2,
                     "warmth": 2, "rain_suitable": True}),
    ("cardigan", {"category": "outerwear", "subcategory": "cardigan", "formality": 3,
                  "warmth": 1, "rain_suitable": False}),
]  # fmt: skip
IDS = {name: n for n, (name, _) in enumerate(CLOSET, start=1)}


def make_u3_container(
    data_dir: Path,
    *,
    llm: FakeLLMClient | None = None,
    clock: FixedClock | None = None,
    network: U3Network | None = None,
    closet: list[tuple[str, dict[str, Any]]] | None = None,
    profile: bool = True,
    accept_notice: bool = True,
    **settings: Any,
) -> AppContainer:
    container = make_container(
        data_dir, llm=llm or FakeLLMClient(), clock=clock or FixedClock(),
        cities=network or U3Network(), **settings,
    )  # fmt: skip
    seed_u3(container, closet=closet, profile=profile, accept_notice=accept_notice)
    return container


def seed_u3(
    container: AppContainer,
    *,
    closet: list[tuple[str, dict[str, Any]]] | None = None,
    profile: bool = True,
    accept_notice: bool = True,
) -> None:
    """The seeded closet (IDs 1 to 10), Ithaca as the home city, and the notice accepted."""
    for _, changes in CLOSET if closet is None else closet:
        container.closet.add_manual(make_tags(**changes))
    if profile:
        container.profiles.save_profile(
            StyleProfile(home_city=HOME, home_city_input="Ithaca", unit=TemperatureUnit.CELSIUS)
        )
    if accept_notice:
        container.privacy.acknowledge()
