"""A real container with fake AI and network, for service tests without HTTP."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx

from closetcast.container import AppContainer, Overrides, build_container
from tests.fakes.llm import FakeLLMClient
from tests.support.fixed import FixedClock, FixedRandom
from tests.support.settings import make_settings

FAKE_KEY = "sk-test-not-a-real-key"
ITHACA = {
    "name": "Ithaca",
    "latitude": 42.44,
    "longitude": -76.5,
    "country": "United States",
    "admin1": "New York",
}


async def _no_sleep(_: float) -> None:
    return None


@dataclass
class FakeFile:
    """Stands in for Starlette's UploadFile."""

    data: bytes
    filename: str | None = "photo.jpg"
    reads: int = 0

    async def read(self, size: int = -1) -> bytes:
        self.reads += 1
        return self.data if size < 0 else self.data[:size]


class Cities:
    """Fake city lookup: knows Ithaca, finds nothing else, or is down."""

    def __init__(self) -> None:
        self.down = False
        self.lookups: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        name = request.url.params["name"]
        self.lookups.append(name)
        if self.down:
            return httpx.Response(503)
        found = [ITHACA] if name.casefold() == "ithaca" else []
        return httpx.Response(200, json={"results": found})


def make_container(
    data_dir: Path,
    llm: FakeLLMClient | None = None,
    clock: FixedClock | None = None,
    cities: Callable[[httpx.Request], httpx.Response] | None = None,
    **settings: Any,
) -> AppContainer:
    return build_container(
        make_settings(data_dir, **({"openai_api_key": FAKE_KEY} | settings)),
        Overrides(
            clock=clock or FixedClock(),
            rng=FixedRandom(),
            llm=llm or FakeLLMClient(),
            http_transport=httpx.MockTransport(cities or Cities()),
            sleep=_no_sleep,
        ),
    )


def set_age(path: Path, clock: FixedClock, age: timedelta) -> None:
    at = (clock.now() - age).timestamp()
    os.utime(path, (at, at))
