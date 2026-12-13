"""What U3's pages show, computed in code from saved plans (FD frontend-components 2.2, 2.4).

Weather figures and labels come from the saved ``DailyWeather``; the AI never writes them
(BR-UI3). Items are read with deleted ones included, so saved plans can show them as
"removed from closet" (US-1.6, BR-PL3).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from closetcast.container import AppContainer
from closetcast.db.closet import ClosetRepository
from closetcast.domain.closet import FORMALITY_LABELS
from closetcast.domain.models import (
    ClosetItem,
    DailyWeather,
    DressCodeGuidance,
    GeoLocation,
    GuidanceSource,
    MissingCategory,
    PlaceType,
    Rating,
    SavedOutfit,
    TemperatureUnit,
    WeatherSource,
)
from closetcast.domain.units import format_temperature

MISSING_WORDS = {
    MissingCategory.TOP: "no top",
    MissingCategory.BODY: "no bottom or dress",
    MissingCategory.SHOES: "no shoes",
}
HEADINGS = {"primary": "Your outfit", "alternative": "Another option", "event": "Event outfit"}
CURATED_LABEL = "Dress-code guide"
LOW_CONFIDENCE_LABEL = "Low confidence: general guidance from AI"
WORSHIP_NOTE = "A light layer such as a cardigan can be added to cover shoulders."
REGENERATE_HINT = "Your closet may not have another outfit for this day."


@dataclass(frozen=True)
class ItemView:
    id: int
    description: str
    photo_url: str | None
    removed: bool


@dataclass(frozen=True)
class OutfitView:
    role: str  # primary, alternative or event
    heading: str
    outfit: SavedOutfit
    items: list[ItemView]
    rating: Rating | None
    reasons: list[str]
    incomplete_text: str | None
    worn: bool = False
    can_wear: bool = False

    @property
    def item_ids(self) -> list[int]:
        return list(self.outfit.item_ids)


@dataclass(frozen=True)
class WeatherView:
    city: str
    this_time_only: bool
    high: str
    low: str
    rain: str
    source: str | None
    labels: list[str]


@dataclass(frozen=True)
class GuidanceView:
    label: str
    name: str
    level: str
    expected: list[str]
    avoid: list[str]
    notes: str


def incomplete_text(outfit: SavedOutfit) -> str | None:
    """BR-CO7: "Incomplete: no shoes"."""
    if not outfit.missing:
        return None
    return "Incomplete: " + ", ".join(MISSING_WORDS[m] for m in outfit.missing)


def forecast_text(fetched_at: datetime, today: date) -> str:
    """BR-DL7: "Forecast from 9:40 pm yesterday", in the computer's local time."""
    local = fetched_at.astimezone()
    hour = local.hour % 12 or 12
    time = f"{hour}:{local.minute:02d} {'am' if local.hour < 12 else 'pm'}"
    if local.date() == today:
        when = "today"
    elif local.date() == today - timedelta(days=1):
        when = "yesterday"
    else:
        when = f"on {local:%b} {local.day}"
    return f"Forecast from {time} {when}"


def weather_view(
    weather: DailyWeather,
    location: GeoLocation,
    labels: Iterable[str],
    unit: TemperatureUnit,
    today: date,
    *,
    this_time_only: bool = False,
) -> WeatherView:
    rain = weather.precipitation_probability
    source = None
    if weather.source is WeatherSource.FORECAST:
        source = forecast_text(weather.freshness.fetched_at, today)
    return WeatherView(
        city=location.display_name,
        this_time_only=this_time_only,
        high=format_temperature(weather.temp_max_c, unit),
        low=format_temperature(weather.temp_min_c, unit),
        rain="Rain chance unknown" if rain is None else f"Rain chance {rain}%",
        source=source,
        labels=list(labels),
    )


def guidance_view(guidance: DressCodeGuidance) -> GuidanceView:
    """FD 2.9: curated entries are labeled as the guide; others as low confidence."""
    curated = guidance.source is GuidanceSource.CURATED
    return GuidanceView(
        label=CURATED_LABEL if curated else LOW_CONFIDENCE_LABEL,
        name=guidance.name,
        level=FORMALITY_LABELS.get(guidance.level, str(guidance.level)).capitalize(),
        expected=list(guidance.expected),
        avoid=list(guidance.avoid),
        notes=guidance.notes,
    )


def worship_note(place_type: PlaceType, allowance: bool) -> str | None:
    return WORSHIP_NOTE if allowance and place_type is PlaceType.PLACE_OF_WORSHIP else None


class OutfitViews:
    """Builds outfit cards for one page request."""

    def __init__(self, container: AppContainer) -> None:
        self._container = container
        self._items = ClosetRepository(container.db, container.clock)
        self._cache: dict[int, ClosetItem | None] = {}

    def item(self, item_id: int) -> ItemView:
        if item_id not in self._cache:
            self._cache[item_id] = self._items.get(item_id, include_deleted=True)
        found = self._cache[item_id]
        if found is None:
            return ItemView(id=item_id, description="Unknown item", photo_url=None, removed=True)
        photo = f"/closet/{found.id}/image" if found.photo_ref else None
        return ItemView(found.id, found.description, photo, found.deleted)

    def card(
        self,
        role: str,
        outfit: SavedOutfit,
        *,
        worn: bool = False,
        can_wear: bool = False,
    ) -> OutfitView:
        reasons = [f"Why this again: {exception.reason}" for exception in outfit.exceptions]
        return OutfitView(
            role=role,
            heading=HEADINGS[role],
            outfit=outfit,
            items=[self.item(i) for i in outfit.item_ids],
            rating=self._container.profile.rating_for(outfit.item_ids),
            reasons=reasons,
            incomplete_text=incomplete_text(outfit),
            worn=worn,
            can_wear=can_wear and not worn,
        )
