"""Style profile, ratings and the worn log (EPIC-2; BR-S, BR-R)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from closetcast.db.closet import ClosetRepository
from closetcast.db.profile import ProfileRepository
from closetcast.domain.clock import Clock
from closetcast.domain.errors import (
    FieldProblem,
    GeocodingUnavailableError,
    ProfileMissingError,
    ValidationFailedError,
)
from closetcast.domain.models import (
    OutfitKey,
    ProfileInput,
    Rating,
    RatingInput,
    StyleProfile,
)
from closetcast.tools.geocoding import Geocoder

CITY_NOT_CHECKED = "We couldn't check your city. Try again later."


@dataclass(frozen=True)
class ProfileSaved:
    profile: StyleProfile
    city_checked: bool  # False: everything was saved except the new city (BR-S4)


class ProfileService:
    def __init__(
        self,
        profiles: ProfileRepository,
        closet: ClosetRepository,
        geocoder: Geocoder,
        clock: Clock,
    ) -> None:
        self._profiles = profiles
        self._closet = closet
        self._geocoder = geocoder
        self._clock = clock

    # ------------------------------------------------------------------ profile

    def get(self) -> StyleProfile:
        return self._profiles.get_profile()

    async def save(self, data: ProfileInput) -> ProfileSaved:
        """BR-S2 to BR-S4. CITY_NOT_FOUND is raised before anything is saved."""
        current = self.get()
        city, city_input, checked = current.home_city, current.home_city_input, True
        typed = " ".join(data.home_city.split())
        if city is None or typed.casefold() != (city_input or "").casefold():
            try:
                city = await self._geocoder.geocode(typed)
                city_input = typed
            except GeocodingUnavailableError:
                checked = False
        profile = StyleProfile(
            **data.model_dump(exclude={"home_city"}), home_city=city, home_city_input=city_input
        )
        self._profiles.save_profile(profile)
        return ProfileSaved(profile, checked)

    def require_complete(self) -> StyleProfile:
        """For U3 and U4 before a recommendation (BR-S5)."""
        profile = self.get()
        if not profile.complete:
            raise ProfileMissingError()
        return profile

    # ------------------------------------------------------------------ ratings and worn log

    def rate(self, data: RatingInput) -> Rating:
        self._check_items(data.item_ids)
        rating = Rating(
            outfit_key=data.item_ids,
            value=data.value,
            comment=data.comment,
            rated_at=self._clock.now(),
        )
        self._profiles.save_rating(rating)
        return rating

    def rating_for(self, item_ids: OutfitKey) -> Rating | None:
        return self._profiles.rating_for(tuple(sorted(set(item_ids))))

    def mark_worn(self, day: date, item_ids: Sequence[int]) -> None:
        """For U3's "I wore this". Logging twice stores one entry (BR-R7)."""
        self._check_items(item_ids)
        self._profiles.log_worn(day, item_ids)

    def _check_items(self, item_ids: Sequence[int]) -> None:
        """BR-R2: deleted items are allowed, unknown ones are not."""
        if self._closet.missing_ids(item_ids):
            raise ValidationFailedError(
                fields=[
                    FieldProblem(field="item_ids", problem="Some items were never in your closet.")
                ]
            )
