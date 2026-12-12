"""Shared helpers for the U2 route and page tests."""

from __future__ import annotations

import io
from typing import Any

import httpx
import httpx2
from starlette.testclient import TestClient

from closetcast.container import AppContainer
from closetcast.domain.models import TaggingResult
from tests.integration.support import LOCAL
from tests.support.app import Cities
from tests.support.closet import make_tags
from tests.support.images import picture

HDR = {"Origin": LOCAL}
CODE = "a" * 32
CLOTHING = TaggingResult(is_clothing=True, tags=make_tags())
NOT_CLOTHING = TaggingResult(is_clothing=False)
TAGS = make_tags().model_dump(mode="json")
FORM = {k: v for k, v in TAGS.items() if v is not None} | {"rain_suitable": "true"}

Files = list[tuple[str, tuple[str, io.BytesIO, str]]]


def container_of(client: TestClient) -> AppContainer:
    container: AppContainer = client.app.state.container  # type: ignore[attr-defined]
    return container


def photo_files(*contents: bytes) -> Files:
    return [
        ("photos", (f"photo{n}.jpg", io.BytesIO(data), "image/jpeg"))
        for n, data in enumerate(contents or (picture(),), start=1)
    ]


def upload(
    client: TestClient, *contents: bytes, path: str = "/closet/photos", code: str = CODE
) -> httpx2.Response:
    files = photo_files(*contents)
    return client.post(path, data={"upload_code": code}, files=files, headers=HDR)


def finish_jobs(client: TestClient) -> None:
    """Wait for the running app's own job runner."""
    container = container_of(client)
    assert client.portal is not None
    client.portal.call(container.runner.drain)


def use_fake_cities(client: TestClient) -> Cities:
    """Replace the network under the city lookup."""
    container, cities = container_of(client), Cities()
    container.geocoder._client = httpx.AsyncClient(transport=httpx.MockTransport(cities))

    async def no_sleep(_: float) -> None:
        return None

    container.geocoder._sleep = no_sleep
    return cities


def detail(response: httpx2.Response) -> dict[str, Any]:
    body: dict[str, Any] = response.json()["detail"]
    return body
