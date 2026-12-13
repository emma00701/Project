"""Support for U3's live modules (U3 NFR design section 9).

The OpenAI client is real (key from the gitignored ``.env``). Open-Meteo and Nominatim
are faked through ``Overrides.http_transport`` with fixed weather and the recorded
Nominatim responses, so results depend only on the AI. The closet and profile are
synthetic: no photos and no personal data. Nothing here prints or records a key, a
prompt or response text; only item IDs, codes, flags and timings.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx

from closetcast.config import Settings
from closetcast.container import AppContainer, Overrides, build_container
from closetcast.domain.models import (
    DailyPlan,
    OccasionPlan,
    Outfit,
    SavedOutfit,
    StyleProfile,
    TemperatureSensitivity,
    TemperatureUnit,
)
from closetcast.domain.weather_rules import check_weather_fit
from tests.support.u3_app import CLOSET, HOME, U3Network, seed_u3

# The service-test closet plus the pieces the AI-judged scenarios need (IDs 11 to 15).
LIVE_CLOSET: list[tuple[str, dict[str, Any]]] = [
    *CLOSET,
    ("tie", {"category": "accessory", "subcategory": "tie", "formality": 4, "warmth": 1,
             "rain_suitable": False, "primary_color": "burgundy"}),
    ("trousers", {"category": "bottom", "subcategory": "dress trousers", "formality": 4,
                  "warmth": 2, "rain_suitable": False, "primary_color": "grey"}),
    ("heels", {"category": "shoes", "subcategory": "stiletto heels", "formality": 4,
               "warmth": 1, "rain_suitable": False, "primary_color": "black"}),
    ("flats", {"category": "shoes", "subcategory": "ballet flats", "formality": 3,
               "warmth": 1, "rain_suitable": False, "primary_color": "beige"}),
    ("dress", {"category": "dress", "subcategory": "midi dress", "formality": 4,
               "warmth": 2, "rain_suitable": False, "primary_color": "green"}),
]  # fmt: skip
LIVE_IDS = {name: n for n, (name, _) in enumerate(LIVE_CLOSET, start=1)}


async def _no_sleep(_: float) -> None:
    return None


@asynccontextmanager
async def live_u3(
    settings: Settings,
    data_dir: Path,
    *,
    network: U3Network | None = None,
    closet: list[tuple[str, dict[str, Any]]] | None = None,
    sensitivity: TemperatureSensitivity = TemperatureSensitivity.NORMAL,
) -> AsyncIterator[AppContainer]:
    """A fresh database in ``data_dir`` with the synthetic closet and profile."""
    container = build_container(
        settings.model_copy(update={"data_dir": data_dir}),
        Overrides(http_transport=httpx.MockTransport(network or U3Network()), sleep=_no_sleep),
    )
    try:
        seed_u3(container, closet=LIVE_CLOSET if closet is None else closet)
        container.profiles.save_profile(
            StyleProfile(
                home_city=HOME,
                home_city_input="Ithaca",
                unit=TemperatureUnit.CELSIUS,
                sensitivity=sensitivity,
            )
        )
        yield container
    finally:
        await container.aclose()


def weather_violations(container: AppContainer, plan: DailyPlan | OccasionPlan) -> int:
    """U1 weather-rule violations of every saved outfit in the plan (target: 0)."""
    closet = container.closet_search.ranked()
    profile = container.profile.get()
    outfits: list[SavedOutfit] = (
        [plan.primary, *([plan.alternative] if plan.alternative else [])]
        if isinstance(plan, DailyPlan)
        else [plan.outfit]
    )
    count = 0
    for saved in outfits:
        outfit = Outfit(item_ids=list(saved.item_ids), explanation=saved.explanation)
        fit = check_weather_fit(outfit, closet, plan.weather, profile.sensitivity)
        count += len(fit.violations)
    return count
