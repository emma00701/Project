"""Shared outbound HTTP: client factory, Open-Meteo retry policy, minimum-interval limiter.

(LC8, LC9; U1-R2, U1-R4, U1-S11.) All outbound calls use HTTPS. Upstream bodies are
never logged.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from types import TracebackType
from typing import Any

import httpx
from tenacity import (
    AsyncRetrying,
    RetryCallState,
    retry_if_exception,
    stop_after_attempt,
    wait_fixed,
)

from closetcast.domain.clock import Clock

logger = logging.getLogger(__name__)

USER_AGENT = "ClosetCast/0.1 (student project; local use)"
HTTP_TIMEOUT_S = 10.0
OPEN_METEO_ATTEMPTS = 2
OPEN_METEO_WAIT_S = 1.0
MAX_RESPONSE_BYTES = 5 * 1024 * 1024

Sleep = Callable[[float], Awaitable[None]]


def user_agent(contact: str = "") -> str:
    """U1-S11: fixed product string, plus the optional NOMINATIM_CONTACT setting."""
    contact = contact.strip()
    return f"{USER_AGENT[:-1]}; {contact})" if contact else USER_AGENT


def create_http_client(
    contact: str = "", transport: httpx.AsyncBaseTransport | None = None
) -> httpx.AsyncClient:
    """One shared client for the app's lifetime; closed at shutdown (SECURITY-15)."""
    return httpx.AsyncClient(
        timeout=httpx.Timeout(HTTP_TIMEOUT_S),
        headers={"User-Agent": user_agent(contact), "Accept": "application/json"},
        follow_redirects=False,
        transport=transport,
    )


class UpstreamError(Exception):
    """An external service failed. ``reason`` is safe to log (no body, no user text)."""

    def __init__(self, service: str, reason: str, *, retryable: bool) -> None:
        super().__init__(f"{service}: {reason}")
        self.service = service
        self.reason = reason
        self.retryable = retryable


def _is_retryable(exc: BaseException) -> bool:
    return isinstance(exc, UpstreamError) and exc.retryable


async def _get_json_once(
    client: httpx.AsyncClient, service: str, url: str, params: Mapping[str, Any]
) -> Any:
    try:
        response = await client.get(url, params=dict(params))
    except httpx.TimeoutException:
        raise UpstreamError(service, "timeout", retryable=True) from None
    except httpx.TransportError:
        raise UpstreamError(service, "network error", retryable=True) from None
    if response.status_code >= 500:
        raise UpstreamError(service, f"HTTP {response.status_code}", retryable=True)
    if response.status_code != 200:
        raise UpstreamError(service, f"HTTP {response.status_code}", retryable=False)
    if len(response.content) > MAX_RESPONSE_BYTES:
        raise UpstreamError(service, "response too large", retryable=False)
    try:
        return response.json()
    except ValueError:
        raise UpstreamError(service, "invalid JSON", retryable=False) from None


async def get_json(
    client: httpx.AsyncClient,
    service: str,
    url: str,
    params: Mapping[str, Any],
    *,
    attempts: int = OPEN_METEO_ATTEMPTS,
    wait_s: float = OPEN_METEO_WAIT_S,
    sleep: Sleep = asyncio.sleep,
) -> Any:
    """GET JSON with the Open-Meteo policy (U1-R4).

    ``attempts`` in total; the next one after ``wait_s``; retried only on 5xx, network
    and timeout errors. Raises ``UpstreamError`` when every attempt failed.
    """

    def _log_retry(state: RetryCallState) -> None:
        exc = state.outcome.exception() if state.outcome else None
        logger.warning(
            "upstream retry",
            extra={
                "service": service,
                "attempt": state.attempt_number,
                "reason": getattr(exc, "reason", type(exc).__name__),
            },
        )

    retrying = AsyncRetrying(
        stop=stop_after_attempt(attempts),
        wait=wait_fixed(wait_s),
        retry=retry_if_exception(_is_retryable),
        before_sleep=_log_retry,
        sleep=sleep,
        reraise=True,
    )
    return await retrying(_get_json_once, client, service, url, params)


class MinIntervalLimiter:
    """Calls through one limiter start at least ``interval_s`` apart (LC9; Nominatim 1 s).

    ``async with limiter:`` waits for the slot. Uses the injectable clock and sleep, so
    tests run without real waiting.
    """

    def __init__(self, interval_s: float, clock: Clock, sleep: Sleep = asyncio.sleep) -> None:
        if interval_s < 0:
            raise ValueError("interval must not be negative")
        self._interval_s = interval_s
        self._clock = clock
        self._sleep = sleep
        self._lock = asyncio.Lock()
        self._last_start: float | None = None

    async def __aenter__(self) -> None:
        await self._lock.acquire()
        try:
            if self._last_start is not None:
                wait = self._last_start + self._interval_s - self._clock.now().timestamp()
                if wait > 0:
                    await self._sleep(wait)
            self._last_start = self._clock.now().timestamp()
        finally:
            self._lock.release()

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        return None
