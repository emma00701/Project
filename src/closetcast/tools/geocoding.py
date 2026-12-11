"""City geocoding through Open-Meteo, with cache and stale fallback (BR-G, BR-C).

Called by services, never exposed to the agent (AD-1).
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from closetcast.db.cache import CacheRepository
from closetcast.domain.errors import CityNotFoundError, GeocodingUnavailableError
from closetcast.domain.geocoding_rules import (
    GeoCandidate,
    cache_key,
    normalize_city_input,
    select_result,
    split_query,
)
from closetcast.domain.models import CacheKind, Freshness, GeoLocation
from closetcast.tools.http import Sleep, UpstreamError, get_json

logger = logging.getLogger(__name__)

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
MAX_RESULTS = 10


class _CachedLocation(BaseModel):
    """Shape stored in the cache (validated on read; invalid entries count as missing)."""

    model_config = ConfigDict(extra="forbid")

    name: str
    region: str | None
    country: str
    latitude: float
    longitude: float


class _ApiResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    latitude: float
    longitude: float
    country: str | None = None
    admin1: str | None = None


def _candidates(payload: Any) -> list[GeoCandidate]:
    if not isinstance(payload, dict):
        raise UpstreamError("geocoding", "unexpected payload", retryable=False)
    results = payload.get("results") or []
    if not isinstance(results, list):
        raise UpstreamError("geocoding", "unexpected payload", retryable=False)
    out: list[GeoCandidate] = []
    for raw in results:
        try:
            r = _ApiResult.model_validate(raw)
        except ValidationError:
            continue
        if not r.country or not (-90 <= r.latitude <= 90) or not (-180 <= r.longitude <= 180):
            continue
        region = r.admin1[:100] if r.admin1 else None
        out.append(GeoCandidate(r.name[:100], region, r.country[:100], r.latitude, r.longitude))
    return out


class Geocoder:
    def __init__(
        self, client: httpx.AsyncClient, cache: CacheRepository, sleep: Sleep | None = None
    ) -> None:
        self._client = client
        self._cache = cache
        self._sleep: Sleep = sleep or asyncio.sleep

    def _from_cache(self, key: str) -> tuple[_CachedLocation, Freshness] | None:
        hit = self._cache.get(CacheKind.GEOCODING, key)
        if hit is None:
            return None
        try:
            cached = _CachedLocation.model_validate(hit.value)
        except ValidationError:
            return None
        return cached, Freshness(fetched_at=hit.fetched_at, stale=hit.stale)

    @staticmethod
    def _location(cached: _CachedLocation, freshness: Freshness) -> GeoLocation:
        return GeoLocation(**cached.model_dump(), freshness=freshness)

    async def geocode(self, city: str) -> GeoLocation:
        """Resolve a city (BR-G1 to BR-G4). Raises VALIDATION_ERROR, CITY_NOT_FOUND,
        GEOCODING_UNAVAILABLE."""
        normalized = normalize_city_input(city)
        key = cache_key(normalized)
        cached = self._from_cache(key)
        if cached is not None and not cached[1].stale:
            return self._location(*cached)

        name, qualifier = split_query(normalized)
        try:
            payload = await get_json(
                self._client,
                "geocoding",
                GEOCODING_URL,
                {"name": name, "count": MAX_RESULTS, "language": "en", "format": "json"},
                sleep=self._sleep,
            )
            candidates = _candidates(payload)
        except UpstreamError as exc:
            logger.warning("geocoding failed", extra={"reason": exc.reason})
            if cached is not None:  # stale fallback (BR-C3)
                return self._location(*cached)
            raise GeocodingUnavailableError(internal=exc.reason) from None

        chosen = select_result(candidates, qualifier)
        if chosen is None:
            raise CityNotFoundError()  # not cached (BR-C5)
        value = _CachedLocation(
            name=chosen.name,
            region=chosen.region,
            country=chosen.country,
            latitude=chosen.latitude,
            longitude=chosen.longitude,
        )
        self._cache.put(CacheKind.GEOCODING, key, value.model_dump())
        hit = self._from_cache(key)
        assert hit is not None
        return self._location(*hit)
