"""Test app builder and test-only routes for integration tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, FastAPI, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.testclient import TestClient

from closetcast.container import AppContainer, Overrides
from closetcast.domain.errors import CityNotFoundError
from closetcast.main import create_app
from tests.fakes.llm import FakeLLMClient
from tests.support.fixed import FixedClock, FixedRandom
from tests.support.settings import make_settings

PORT = 8000
LOCAL = f"http://127.0.0.1:{PORT}"
CODESPACE_HOST = "fluffy-space-guide-9w5x-8000.app.github.dev"
CODESPACE_ORIGIN = f"https://{CODESPACE_HOST}"
TEST_UPLOAD_LIMIT = 2 * 1024 * 1024


class EchoBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=20)
    count: int = Field(ge=0, le=100)


def test_routes(app: FastAPI, container: AppContainer) -> None:
    router = APIRouter()

    @router.get("/api/test/boom")
    def api_boom() -> None:
        raise RuntimeError("secret internal detail")

    @router.get("/test/boom")
    def page_boom() -> None:
        raise RuntimeError("secret internal detail")

    @router.get("/test/city")
    def page_city() -> None:
        raise CityNotFoundError()

    @router.post("/api/test/echo")
    def echo(body: EchoBody) -> dict[str, Any]:
        return {"ok": True, "count": body.count}

    @router.post("/api/test/upload")
    async def upload(request: Request) -> dict[str, int]:
        return {"bytes": len(await request.body())}

    app.include_router(router)
    container.body_limits.set("POST", "/api/test/upload", TEST_UPLOAD_LIMIT)


def build_client(
    tmp_path: Path,
    *,
    llm: FakeLLMClient | None = None,
    clock: FixedClock | None = None,
    base_url: str = LOCAL,
    **settings: Any,
) -> TestClient:
    app = create_app(
        make_settings(tmp_path, port=PORT, **settings),
        overrides=Overrides(
            clock=clock or FixedClock(), rng=FixedRandom(), llm=llm or FakeLLMClient()
        ),
        extensions=[test_routes],
    )
    return TestClient(app, base_url=base_url)
