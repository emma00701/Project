"""Shared HTTP helpers: User-Agent, retry policy, minimum-interval limiter (U1-R4, LC9)."""

from __future__ import annotations

import asyncio

import httpx
import pytest
import respx

from closetcast.tools.http import (
    MinIntervalLimiter,
    UpstreamError,
    create_http_client,
    get_json,
    user_agent,
)
from tests.support.fixed import FixedClock
from tests.unit.tools.conftest import SleepRecorder

URL = "https://api.open-meteo.com/v1/forecast"


def test_user_agent() -> None:
    assert user_agent() == "ClosetCast/0.1 (student project; local use)"
    assert user_agent("team@example.edu") == (
        "ClosetCast/0.1 (student project; local use; team@example.edu)"
    )


@respx.mock
async def test_client_sends_user_agent_and_does_not_follow_redirects() -> None:
    route = respx.get(URL).mock(return_value=httpx.Response(302, headers={"location": "x"}))
    async with create_http_client() as client:
        with pytest.raises(UpstreamError) as exc:
            await get_json(client, "forecast", URL, {}, sleep=SleepRecorder())
    assert route.calls[0].request.headers["user-agent"].startswith("ClosetCast/0.1")
    assert exc.value.reason == "HTTP 302"


@respx.mock
async def test_retry_once_on_5xx_then_success(
    client: httpx.AsyncClient, sleep: SleepRecorder
) -> None:
    route = respx.get(URL).mock(
        side_effect=[httpx.Response(503), httpx.Response(200, json={"ok": True})]
    )
    assert await get_json(client, "forecast", URL, {"a": 1}, sleep=sleep) == {"ok": True}
    assert route.call_count == 2 and sleep.calls == [1.0]


@respx.mock
@pytest.mark.parametrize(
    "failure", [httpx.Response(500), httpx.ConnectTimeout("t"), httpx.ConnectError("c")]
)
async def test_two_attempts_in_total(
    client: httpx.AsyncClient, sleep: SleepRecorder, failure: httpx.Response | Exception
) -> None:
    route = respx.get(URL).mock(side_effect=[failure, failure, failure])
    with pytest.raises(UpstreamError) as exc:
        await get_json(client, "forecast", URL, {}, sleep=sleep)
    assert route.call_count == 2 and exc.value.retryable


@respx.mock
@pytest.mark.parametrize("status", [400, 404, 429])
async def test_no_retry_on_4xx(
    client: httpx.AsyncClient, sleep: SleepRecorder, status: int
) -> None:
    route = respx.get(URL).mock(return_value=httpx.Response(status))
    with pytest.raises(UpstreamError):
        await get_json(client, "forecast", URL, {}, sleep=sleep)
    assert route.call_count == 1 and sleep.calls == []


@respx.mock
async def test_invalid_json(client: httpx.AsyncClient, sleep: SleepRecorder) -> None:
    respx.get(URL).mock(return_value=httpx.Response(200, content=b"<html>"))
    with pytest.raises(UpstreamError) as exc:
        await get_json(client, "forecast", URL, {}, sleep=sleep)
    assert exc.value.reason == "invalid JSON"


async def test_limiter_spaces_calls() -> None:
    clock = FixedClock()
    waits: list[float] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)
        clock.advance(seconds)

    limiter = MinIntervalLimiter(1.0, clock, sleep)
    starts = []
    for _ in range(3):
        async with limiter:
            starts.append(clock.now())
    assert waits == [1.0, 1.0]
    assert [(b - a).total_seconds() for a, b in zip(starts, starts[1:], strict=False)] == [1, 1]
    clock.advance(5)
    async with limiter:
        pass
    assert waits == [1.0, 1.0]  # no wait after a long gap


async def test_limiter_serializes_concurrent_callers() -> None:
    clock = FixedClock()

    async def sleep(seconds: float) -> None:
        clock.advance(seconds)
        await asyncio.sleep(0)

    limiter = MinIntervalLimiter(1.0, clock, sleep)
    starts: list[float] = []

    async def worker() -> None:
        async with limiter:
            starts.append(clock.now().timestamp())

    await asyncio.gather(*(worker() for _ in range(4)))
    gaps = [b - a for a, b in zip(sorted(starts), sorted(starts)[1:], strict=False)]
    assert all(g >= 1.0 for g in gaps)


def test_limiter_rejects_negative_interval() -> None:
    with pytest.raises(ValueError):
        MinIntervalLimiter(-1, FixedClock())
