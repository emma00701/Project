"""U3's context step (U3 NFR design 2; business-logic-model 2 and 3).

Builds ``U3PlanningContext`` in code from U1 and U2 services, so the agent needs no tools:
the compact closet (U2's ``ClosetItemSummary``, unchanged) with U3's own recently-worn
window, the disliked pairs, the weather and its needs, and request-specific
instructions. Photo references, dates, deleted items and the city's coordinates are
never sent. User-written text goes separately, as delimited user data.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from closetcast.db.profile import ProfileRepository
from closetcast.db.worn_log import WornLog
from closetcast.domain.clock import Clock
from closetcast.domain.models import (
    ClosetItem,
    ClosetItemSummary,
    Color,
    ContextOutfit,
    DailyWeather,
    DayWeatherNeeds,
    DressCodeGuidance,
    EventSetting,
    GeoLocation,
    GuidanceSource,
    ItemPair,
    PlaceNorms,
    StyleProfile,
    U3PlanningContext,
    WeatherNeeds,
)
from closetcast.domain.preferences import disliked_pairs, has_avoided_color, pair_scores
from closetcast.domain.variety import recently_worn, window_start
from closetcast.services.ai_status import AIStatusService
from closetcast.services.context_builder import ContextBuilder, location_labels
from closetcast.services.privacy import PrivacyService
from closetcast.services.profile import ProfileService

# U3-SC3: tested fallback, off unless the daily speed target is missed.
LIMIT_CONTEXT_PER_CATEGORY = False
FALLBACK_PER_CATEGORY = 25


def limit_per_category(items: Sequence[ClosetItem], limit: int) -> list[ClosetItem]:
    """The first ``limit`` items of each category, keeping the ranking order."""
    seen: Counter[object] = Counter()
    kept = []
    for item in items:
        if seen[item.category] < limit:
            seen[item.category] += 1
            kept.append(item)
    return kept


def compact_items(
    items: Iterable[ClosetItem], recently: frozenset[int], avoid: Iterable[Color]
) -> list[ClosetItemSummary]:
    avoid_colors = frozenset(avoid)
    return [
        ClosetItemSummary(
            id=item.id,
            description=item.description,
            category=item.category,
            warmth=item.warmth,
            formality=item.formality,
            rain_suitable=item.rain_suitable,
            seasons=item.seasons,
            recently_worn=item.id in recently,
            avoided_color=has_avoided_color(item, avoid_colors),
        )
        for item in items
        if not item.deleted
    ]


@dataclass(frozen=True)
class Wardrobe:
    """What every U3 request reads once: profile, ranked closet, summary, disliked pairs."""

    profile: StyleProfile
    items: list[ClosetItem]
    summary: str
    disliked: frozenset[ItemPair]


@dataclass(frozen=True)
class DayWeather:
    location: GeoLocation
    weather: DailyWeather
    needs: WeatherNeeds
    labels: list[str]


def context_outfit(role: str, item_ids: Iterable[int], explanation: str = "") -> ContextOutfit:
    return ContextOutfit(role=role, item_ids=tuple(item_ids), explanation=explanation)


def guidance_for_context(guidance: DressCodeGuidance | None) -> DressCodeGuidance | None:
    """Low-confidence guidance may be named after the user's dress-code text: drop it."""
    if guidance is None or guidance.source is GuidanceSource.CURATED:
        return guidance
    return guidance.model_copy(update={"name": "Event guidance"})


class U3Context:
    def __init__(
        self,
        builder: ContextBuilder,
        profile: ProfileService,
        profiles: ProfileRepository,
        worn: WornLog,
        privacy: PrivacyService,
        ai_status: AIStatusService,
        clock: Clock,
    ) -> None:
        self._builder = builder
        self._profile = profile
        self._profiles = profiles
        self._worn = worn
        self._privacy = privacy
        self._ai_status = ai_status
        self._clock = clock

    def require_ai_allowed(self) -> None:
        """BR-DL2: privacy notice accepted, then AI configured."""
        self._privacy.require_acknowledged()
        self._ai_status.require_configured()

    def wardrobe(self) -> Wardrobe:
        """BR-DL2, after the AI gate: PROFILE_MISSING, then CLOSET_EMPTY."""
        profile = self._profile.require_complete()
        items, summary = self._builder.wardrobe()
        scores = pair_scores(self._profiles.ratings())
        pairs = frozenset(disliked_pairs(scores, {item.id for item in items}))
        return Wardrobe(profile, items, summary, pairs)

    def recently_worn(self, day: date) -> frozenset[int]:
        """BR-VA1: worn on ``day - 3`` to ``day - 1``."""
        return recently_worn(self._worn.entries(window_start(day), day - timedelta(days=1)), day)

    async def location(self, city: str | None, profile: StyleProfile) -> GeoLocation:
        """BR-DL3: blank means the home city; an override is never saved."""
        if city is None:
            assert profile.home_city is not None  # require_complete checked it
            return profile.home_city
        return await self._builder.resolve_location(city)

    async def day_weather(
        self, location: GeoLocation, day: date, profile: StyleProfile
    ) -> DayWeather:
        found = await self._builder.weather_for_days(location, [day], profile.sensitivity)
        return DayWeather(
            location=location,
            weather=found.weather[0],
            needs=found.needs[0].needs,
            labels=location_labels(location) + found.labels,
        )

    def build(
        self,
        wardrobe: Wardrobe,
        day: DayWeather,
        *,
        recently: frozenset[int] = frozenset(),
        previous: Sequence[ContextOutfit] = (),
        current: Sequence[ContextOutfit] = (),
        guidance: DressCodeGuidance | None = None,
        place_norms: PlaceNorms | None = None,
        setting: EventSetting | None = None,
        instructions: Sequence[str] = (),
    ) -> U3PlanningContext:
        items = wardrobe.items
        if LIMIT_CONTEXT_PER_CATEGORY:
            items = limit_per_category(items, FALLBACK_PER_CATEGORY)
        compact = compact_items(items, recently, wardrobe.profile.avoid_colors)
        shown = {item.id for item in compact}
        norms = place_norms.model_copy(update={"venue": None}) if place_norms else None
        return U3PlanningContext(
            today=self._clock.today(),
            target_day=day.weather.day,
            weather=[day.weather],
            weather_needs=[DayWeatherNeeds(day=day.weather.day, needs=day.needs)],
            profile_summary=wardrobe.summary,
            labels=list(day.labels),
            items=compact,
            disliked_pairs=sorted(
                (p.low, p.high) for p in wardrobe.disliked if p.low in shown and p.high in shown
            ),
            previous_outfits=list(previous),
            current_outfits=list(current),
            guidance=guidance_for_context(guidance),
            place_norms=norms,
            setting=setting,
            instructions=[f"City: {day.location.display_name}", *instructions],
        )
