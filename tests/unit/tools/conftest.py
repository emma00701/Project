from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import httpx
import pytest

from closetcast.db.cache import CacheRepository
from closetcast.db.session import Database
from closetcast.tools.http import create_http_client
from tests.support.db import make_db
from tests.support.fixed import FixedClock


class SleepRecorder:
    def __init__(self) -> None:
        self.calls: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock()


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    db = make_db(tmp_path)
    yield db
    db.dispose()


@pytest.fixture
def cache(database: Database, clock: FixedClock) -> CacheRepository:
    return CacheRepository(database, clock)


@pytest.fixture
def sleep() -> SleepRecorder:
    return SleepRecorder()


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    c = create_http_client()
    yield c
    await c.aclose()
