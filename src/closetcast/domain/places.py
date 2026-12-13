"""OpenStreetMap tags to a place type (U3 BR-PN2). Pure.

Rules are checked in order and the first match wins. Each rule looks at the result's
main class and type and at its extra ``amenity``, ``building``, ``tourism`` and
``leisure`` tags.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from closetcast.domain.models import PlaceType

EXTRA_KEYS = ("amenity", "building", "tourism", "leisure")

_WORSHIP_BUILDINGS = {"church", "cathedral", "chapel", "mosque", "synagogue", "temple", "shrine"}

# (place type, {key: values}); None as values means "any value".
_RULES: tuple[tuple[PlaceType, dict[str, frozenset[str] | None]], ...] = (
    (
        PlaceType.PLACE_OF_WORSHIP,
        {
            "amenity": frozenset({"place_of_worship"}),
            "building": frozenset(_WORSHIP_BUILDINGS),
        },
    ),
    (PlaceType.RESTAURANT_BAR, {"amenity": frozenset({"restaurant", "bar", "pub", "cafe"})}),
    (
        PlaceType.MUSEUM_GALLERY,
        {"tourism": frozenset({"museum", "gallery"}), "amenity": frozenset({"arts_centre"})},
    ),
    (
        PlaceType.THEATER_CONCERT,
        {"amenity": frozenset({"theatre", "concert_hall", "events_venue"})},
    ),
    (
        PlaceType.BEACH,
        {"natural": frozenset({"beach"}), "leisure": frozenset({"beach_resort"})},
    ),
    (
        PlaceType.PARK_OUTDOORS,
        {
            "leisure": frozenset({"park", "garden", "nature_reserve"}),
            "boundary": frozenset({"national_park"}),
        },
    ),
    (
        PlaceType.OFFICE_GOVERNMENT,
        {
            "office": None,
            "amenity": frozenset({"townhall", "courthouse", "embassy"}),
            "building": frozenset({"office", "government"}),
        },
    ),
)


def map_place_type(tags: Iterable[tuple[str, str]]) -> PlaceType:
    """The place type for a list of (key, value) tags; ``other`` when nothing matches."""
    pairs = [(str(k).strip().lower(), str(v).strip().lower()) for k, v in tags]
    for place_type, wanted in _RULES:
        for key, value in pairs:
            if key in wanted:
                values = wanted[key]
                if values is None or value in values:
                    return place_type
    return PlaceType.OTHER


def result_tags(result: Mapping[str, Any]) -> list[tuple[str, str]]:
    """Tags of one Nominatim ``jsonv2`` result: main class and type first, then extras."""
    tags: list[tuple[str, str]] = []
    main_class, main_type = result.get("category"), result.get("type")
    if isinstance(main_class, str) and isinstance(main_type, str):
        tags.append((main_class, main_type))
    extras = result.get("extratags")
    if isinstance(extras, Mapping):
        for key in EXTRA_KEYS:
            value = extras.get(key)
            if isinstance(value, str):
                tags.append((key, value))
    return tags
