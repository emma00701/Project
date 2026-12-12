"""Context builder, U1 part (LC19; business-logic-model 5 step 2).

Geocodes the city, gets weather for each day, derives ``WeatherNeeds`` per day with the
profile's sensitivity, and collects labels the agent must mention (fallback and stale
data). U2 adds the ranked closet and the profile summary (``wardrobe``); U3 and U4 add
places and guidance.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from closetcast.domain.clock import Clock
from closetcast.domain.models import (
    ClosetItem,
    DailyWeather,
    DayWeatherNeeds,
    GeoLocation,
    PlanningContext,
    TemperatureSensitivity,
    WeatherSource,
)
from closetcast.domain.typical_weather import check_target_day, weather_label
from closetcast.domain.weather_rules import weather_needs
from closetcast.tools.closet_search import ClosetSearch
from closetcast.tools.geocoding import Geocoder
from closetcast.tools.style_profile import StyleProfileReader, profile_text
from closetcast.tools.weather import WeatherService

MAX_DAYS = 31


@dataclass(frozen=True)
class WeatherContext:
    weather: list[DailyWeather]
    needs: list[DayWeatherNeeds]
    labels: list[str]


def weather_labels(weather: Sequence[DailyWeather]) -> list[str]:
    """Labels for days that are not plain fresh forecasts (BR-F8, CQ4)."""
    return [
        f"{w.day.isoformat()}: {weather_label(w)}"
        for w in weather
        if w.source is not WeatherSource.FORECAST or w.freshness.stale
    ]


def location_labels(location: GeoLocation) -> list[str]:
    if not location.freshness.stale:
        return []
    fetched = location.freshness.fetched_at
    return [
        f"Location {location.display_name}: cached city lookup from "
        f"{fetched.day} {fetched:%b %Y}; may be outdated"
    ]


class ContextBuilder:
    def __init__(
        self,
        geocoder: Geocoder,
        weather: WeatherService,
        clock: Clock,
        closet: ClosetSearch | None = None,
        profile: StyleProfileReader | None = None,
    ) -> None:
        self._geocoder = geocoder
        self._weather = weather
        self._clock = clock
        self._closet = closet
        self._profile = profile

    def wardrobe(self) -> tuple[list[ClosetItem], str]:
        """The ranked closet and the profile summary, ready for ``build``.

        Raises CLOSET_EMPTY. Photo names and dates are left out: the AI doesn't need them.
        """
        if self._closet is None or self._profile is None:
            raise RuntimeError("the closet and profile were not provided")
        unneeded = {"photo_ref": None, "created_at": None, "updated_at": None}
        items = [item.model_copy(update=unneeded) for item in self._closet.ranked()]
        return items, profile_text(self._profile.view())

    async def resolve_location(self, city: str) -> GeoLocation:
        return await self._geocoder.geocode(city)

    async def weather_for_days(
        self,
        location: GeoLocation,
        days: Sequence[date],
        sensitivity: TemperatureSensitivity,
    ) -> WeatherContext:
        today = self._clock.today()
        unique = sorted(set(days))
        if not unique or len(unique) > MAX_DAYS:
            raise ValueError(f"between 1 and {MAX_DAYS} days are supported")
        for day in unique:
            check_target_day(day, today)  # VALIDATION_ERROR before any external call
        weather = list(
            await asyncio.gather(
                *(self._weather.get_weather(location, day, today) for day in unique)
            )
        )
        needs = [DayWeatherNeeds(day=w.day, needs=weather_needs(w, sensitivity)) for w in weather]
        return WeatherContext(weather, needs, weather_labels(weather))

    async def build(
        self,
        city: str,
        days: Sequence[date],
        sensitivity: TemperatureSensitivity,
        *,
        closet: Sequence[ClosetItem] = (),
        profile_summary: str | None = None,
    ) -> PlanningContext:
        location = await self.resolve_location(city)
        weather = await self.weather_for_days(location, days, sensitivity)
        return PlanningContext(
            today=self._clock.today(),
            locations=[location],
            weather=weather.weather,
            weather_needs=weather.needs,
            closet=[item for item in closet if not item.deleted],
            profile_summary=profile_summary,
            labels=location_labels(location) + weather.labels,
        )
