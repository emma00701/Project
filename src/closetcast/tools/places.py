"""Venue lookup through OpenStreetMap Nominatim (U3 BR-PN1, BR-PN2, BR-PN5).

U3 NFR design 6: a fresh cache hit returns at once; otherwise one GET to the fixed
Nominatim host through the shared 1-per-second limiter, with no retry. On failure an
expired cache entry under a year past expiry is used, marked stale; otherwise
``PLACES_UNAVAILABLE``. Only the mapped ``PlaceInfo`` (or "not found") is cached,
never the raw response. The venue and city are query parameters only, URL-encoded by
httpx. Nothing about the venue is logged.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from closetcast.db.cache import CacheRepository
from closetcast.domain.errors import ClosetCastError
from closetcast.domain.models import CacheKind, PlaceConfidence, PlaceInfo, PlaceType
from closetcast.domain.places import map_place_type, result_tags
from closetcast.tools.http import MinIntervalLimiter, UpstreamError, get_json

logger = logging.getLogger(__name__)

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_INTERVAL_S = 1.0  # Nominatim usage policy: at most one request per second
TOOL_NAME = "lookup_place"
TOOL_DESCRIPTION = "Identify a venue's kind of place (for dress norms). Returns null if unknown."


class PlacesUnavailableError(ClosetCastError):
    """Internal only: the service turns it into generic place norms (BR-PN5)."""

    default_code = "PLACES_UNAVAILABLE"


@dataclass(frozen=True)
class PlaceLookupResult:
    info: PlaceInfo | None  # None: nothing found
    stale: bool = False  # from an expired cache entry, after the service failed


class _Cached(BaseModel):
    model_config = ConfigDict(extra="forbid")

    found: bool
    place: PlaceInfo | None = None


def place_cache_key(name: str, city: str) -> str:
    """Normalized "venue, city" key: lower case, single spaces."""
    venue = " ".join(name.split()).lower()
    town = " ".join(city.split()).lower()
    return f"{venue}, {town}"


def parse_result(payload: Any) -> PlaceInfo | None:
    """The first ``jsonv2`` result, mapped to a place type; None when there is none."""
    if not isinstance(payload, list):
        raise UpstreamError("nominatim", "unexpected payload", retryable=False)
    if not payload or not isinstance(payload[0], dict):
        return None
    first = payload[0]
    name = first.get("display_name")
    display = " ".join(name.split())[:200] if isinstance(name, str) else ""
    place_type = map_place_type(result_tags(first))
    confidence = PlaceConfidence.LOW if place_type is PlaceType.OTHER else PlaceConfidence.HIGH
    return PlaceInfo(
        display_name=display or "Unnamed place", place_type=place_type, confidence=confidence
    )


class PlaceLookup:
    def __init__(
        self,
        client: httpx.AsyncClient,
        cache: CacheRepository,
        limiter: MinIntervalLimiter,
    ) -> None:
        self._client = client
        self._cache = cache
        self._limiter = limiter

    def _from_cache(self, key: str) -> tuple[_Cached, bool] | None:
        hit = self._cache.get(CacheKind.PLACES, key)
        if hit is None:
            return None
        try:
            return _Cached.model_validate(hit.value), hit.stale
        except ValidationError:
            return None  # an unreadable entry counts as missing

    async def lookup(self, name: str, city: str) -> PlaceLookupResult:
        key = place_cache_key(name, city)
        cached = self._from_cache(key)
        if cached is not None and not cached[1]:
            return PlaceLookupResult(cached[0].place)

        params = {
            "q": f"{name.strip()}, {city.strip()}",
            "format": "jsonv2",
            "limit": 1,
            "extratags": 1,
        }
        try:
            async with self._limiter:
                payload = await get_json(
                    self._client, "nominatim", NOMINATIM_URL, params, attempts=1
                )
            info = parse_result(payload)
        except UpstreamError as exc:
            logger.warning("place lookup failed", extra={"reason": exc.reason})
            if cached is not None:
                return PlaceLookupResult(cached[0].place, stale=True)
            raise PlacesUnavailableError(internal=exc.reason) from None

        value = _Cached(found=info is not None, place=info)
        self._cache.put(CacheKind.PLACES, key, value.model_dump(mode="json"))
        return PlaceLookupResult(info)

    async def lookup_place(self, name: str, city: str) -> PlaceInfo | None:
        """The U4 contract: ``PlaceInfo`` or None; raises ``PLACES_UNAVAILABLE``."""
        return (await self.lookup(name, city)).info


class PlaceArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100, description="Venue name")
    city: str = Field(min_length=1, max_length=100, description="City of the venue")


class PlaceToolResult(BaseModel):
    place: PlaceInfo | None


def make_place_tool(
    places: PlaceLookup,
) -> Callable[[PlaceArgs], Awaitable[PlaceToolResult]]:
    async def run(args: PlaceArgs) -> PlaceToolResult:
        return PlaceToolResult(place=await places.lookup_place(args.name, args.city))

    return run
