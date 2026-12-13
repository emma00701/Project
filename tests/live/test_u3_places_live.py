"""Live check: the real Sagrada Família result still maps to a place of worship (U3 Step 5).

Run with:  RUN_LIVE_TESTS=1 uv run pytest -m live tests/live/test_u3_places_live.py
One request to OpenStreetMap Nominatim; no AI call and no key. Not run in CI.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from closetcast.db.cache import CacheRepository
from closetcast.domain.clock import SystemClock
from closetcast.domain.models import PlaceType
from closetcast.tools.http import MinIntervalLimiter, create_http_client
from closetcast.tools.places import NOMINATIM_INTERVAL_S, PlaceLookup
from tests.support.db import make_db

pytestmark = pytest.mark.live


async def test_sagrada_familia_is_a_place_of_worship(tmp_path: Path) -> None:
    db = make_db(tmp_path)
    clock = SystemClock()
    client = create_http_client()
    try:
        places = PlaceLookup(
            client, CacheRepository(db, clock), MinIntervalLimiter(NOMINATIM_INTERVAL_S, clock)
        )
        info = await places.lookup_place("Sagrada Família", "Barcelona")
        assert info is not None
        assert info.place_type is PlaceType.PLACE_OF_WORSHIP
    finally:
        await client.aclose()
        db.dispose()
