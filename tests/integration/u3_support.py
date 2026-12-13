"""Test app for U3's routes and pages: the real app with fake AI and the U3 network fake."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
from starlette.testclient import TestClient

from closetcast.container import Overrides
from closetcast.main import create_app
from tests.fakes.llm import FakeLLMClient
from tests.integration.support import LOCAL, PORT
from tests.support.app import FAKE_KEY
from tests.support.fixed import FixedClock, FixedRandom
from tests.support.settings import make_settings
from tests.support.u3_app import U3Network, seed_u3


async def _no_sleep(_: float) -> None:
    return None


def build_u3_client(
    tmp_path: Path,
    *,
    llm: FakeLLMClient | None = None,
    network: U3Network | None = None,
    clock: FixedClock | None = None,
    seed: bool = True,
    **settings: Any,
) -> TestClient:
    """With ``seed``, the closet, profile and accepted notice of ``seed_u3``."""
    app = create_app(
        make_settings(tmp_path, port=PORT, **({"openai_api_key": FAKE_KEY} | settings)),
        overrides=Overrides(
            clock=clock or FixedClock(),
            rng=FixedRandom(),
            llm=llm or FakeLLMClient(),
            http_transport=httpx.MockTransport(network or U3Network()),
            sleep=_no_sleep,
        ),
    )
    if seed:
        seed_u3(app.state.container)
    return TestClient(app, base_url=LOCAL)
