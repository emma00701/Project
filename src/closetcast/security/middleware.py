"""Security middleware chain (LC4; nfr-design-patterns 1.1 to 1.3; U1-S2 to U1-S8).

Outermost first: (1) request context, (2) security headers, (3) error catcher,
(4) Host allowlist, (5) body size limit, (6) Origin check, then the routes.
All layers are pure ASGI so request bodies can be counted while streaming.
Rejections from layers 4 to 6 are ``ClosetCastError``s handled by the error catcher.
"""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable, Iterable, MutableMapping
from dataclasses import dataclass, field
from typing import Any

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from closetcast.domain.errors import (
    BodyTooLargeError,
    HostNotAllowedError,
    OriginNotAllowedError,
)
from closetcast.logging_config import log_context, track_tokens

logger = logging.getLogger("closetcast.request")

MB = 1024 * 1024
DEFAULT_BODY_LIMIT = 1 * MB  # U1-S8: every request without its own entry
PHOTO_BATCH_BODY_LIMIT = 210 * MB  # U1-S8: photo batch upload route (registered by U2)
PDF_BODY_LIMIT = 6 * MB  # U1-S8: itinerary PDF route (registered by U4)
STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

SECURITY_HEADERS: dict[str, str] = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
    ),
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}


def apply_security_headers(headers: MutableHeaders) -> None:
    """Shared by the headers layer and the error catcher (team instruction, NFR Design Q1)."""
    for name, value in SECURITY_HEADERS.items():
        headers[name] = value
    if "access-control-allow-origin" in headers:  # U1-S5: never send CORS headers
        del headers["access-control-allow-origin"]


def _state(scope: Scope) -> MutableMapping[str, Any]:
    state: MutableMapping[str, Any] = scope.setdefault("state", {})
    return state


# --------------------------------------------------------------------------- layer 1


MAX_LOGGED_HEADER = 200


class RequestContextMiddleware:
    """New request ID per request (incoming ``X-Request-ID`` ignored); one log line."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = uuid.uuid4().hex
        _state(scope)["request_id"] = request_id
        started = time.monotonic()
        status = 500

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        headers = Headers(scope=scope)
        with log_context(request_id=request_id), track_tokens() as usage:
            try:
                await self.app(scope, receive, send_with_id)
            finally:
                logger.info(
                    "request",
                    extra={
                        "method": scope["method"],
                        "path": scope["path"],  # never the query string
                        "status": status,
                        "latency_ms": round((time.monotonic() - started) * 1000),
                        "error_code": _state(scope).get("error_code"),
                        # Received as-is (before the allowlist), capped: Step 22 evidence.
                        "host": headers.get("host", "")[:MAX_LOGGED_HEADER],
                        "origin": headers.get("origin", "")[:MAX_LOGGED_HEADER],
                        "llm_calls": usage.llm_calls,
                        "tokens_in": usage.tokens_in,
                        "tokens_out": usage.tokens_out,
                    },
                )


# --------------------------------------------------------------------------- layer 2


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                apply_security_headers(MutableHeaders(scope=message))
            await send(message)

        await self.app(scope, receive, send_with_headers)


# --------------------------------------------------------------------------- layer 3

ErrorResponder = Callable[[Scope, BaseException], Response]


class ErrorCatcherMiddleware:
    """Maps every exception from inner layers to the standard error response."""

    def __init__(self, app: ASGIApp, responder: ErrorResponder) -> None:
        self.app = app
        self.responder = responder

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception as exc:
            if started:  # too late to replace the response
                logger.exception("error after response started")
                raise
            response = self.responder(scope, exc)
            apply_security_headers(response.headers)
            await response(scope, receive, send)


# --------------------------------------------------------------------------- layer 4


class HostAllowlistMiddleware:
    """``Host`` must be exactly one of the allowed hosts. Forwarded headers are ignored."""

    def __init__(self, app: ASGIApp, allowed_hosts: Iterable[str]) -> None:
        self.app = app
        self.allowed = frozenset(h.lower() for h in allowed_hosts)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            host = Headers(scope=scope).get("host", "").strip().lower()
            if host not in self.allowed:
                raise HostNotAllowedError(internal="host not in allowlist")
        await self.app(scope, receive, send)


# --------------------------------------------------------------------------- layer 5


@dataclass
class BodyLimits:
    """Per-route limits (U1-S8). Units register their upload routes here."""

    default: int = DEFAULT_BODY_LIMIT
    routes: dict[tuple[str, str], int] = field(default_factory=dict)

    def set(self, method: str, path: str, limit: int) -> None:
        self.routes[(method.upper(), path)] = limit

    def limit_for(self, method: str, path: str) -> int:
        return self.routes.get((method.upper(), path), self.default)


class BodySizeLimitMiddleware:
    def __init__(self, app: ASGIApp, limits: BodyLimits) -> None:
        self.app = app
        self.limits = limits

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = self.limits.limit_for(scope["method"], scope["path"])
        declared = Headers(scope=scope).get("content-length")
        if declared is not None:
            try:
                too_large = int(declared) > limit
            except ValueError:
                too_large = True
            if too_large:
                raise BodyTooLargeError(internal="content-length over limit")
        received = 0

        async def counting_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise BodyTooLargeError(internal="streamed body over limit")
            return message

        await self.app(scope, counting_receive, send)


# --------------------------------------------------------------------------- layer 6


class OriginCheckMiddleware:
    """State-changing requests need an allowed ``Origin`` (U1-S3). Missing is rejected."""

    def __init__(self, app: ASGIApp, allowed_origins: Iterable[str]) -> None:
        self.app = app
        self.allowed = frozenset(o.lower() for o in allowed_origins)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] in STATE_CHANGING_METHODS:
            origin = Headers(scope=scope).get("origin", "").strip().lower()
            if origin not in self.allowed:
                raise OriginNotAllowedError(
                    internal="missing origin" if not origin else "origin not allowed"
                )
        await self.app(scope, receive, send)
