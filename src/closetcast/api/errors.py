"""Error mapper (nfr-design-patterns 1.4; BR-E1 to BR-E3).

Every exception becomes (status, code, user message, field problems) through the
error catalog. Response format by route:
- ``/api/...`` and ``/health``: JSON ``{"detail": {...}}``;
- requests with ``HX-Request``: the inline alert partial (HTML);
- other pages: an error page (HTML).
Field problems name fields only; submitted values are never echoed. Unexpected
exceptions become ``INTERNAL_ERROR`` and are logged with their stack trace.
"""

from __future__ import annotations

import html
import logging
from collections.abc import Callable
from dataclasses import dataclass

from fastapi.exceptions import RequestValidationError
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.types import Scope

from closetcast.domain.errors import CATALOG, ClosetCastError, FieldProblem

logger = logging.getLogger(__name__)

MAX_FIELD_NAME = 100


@dataclass(frozen=True)
class MappedError:
    status: int
    code: str
    message: str
    fields: tuple[FieldProblem, ...] = ()


def _field_name(loc: tuple[object, ...]) -> str:
    parts = [str(p) for p in loc if p not in ("body", "query", "path", "form", "header")]
    return ".".join(parts) or "request"


def map_exception(exc: BaseException) -> MappedError:
    """Translate any exception into a catalog error."""
    if isinstance(exc, StarletteHTTPException) and isinstance(exc.__cause__, ClosetCastError):
        exc = exc.__cause__  # e.g. BODY_TOO_LARGE raised while FastAPI read the body
    if isinstance(exc, ClosetCastError):
        return MappedError(exc.status, exc.code, exc.message, tuple(exc.fields))
    if isinstance(exc, RequestValidationError):
        problems: dict[str, str] = {}
        for err in exc.errors():
            loc = tuple(err.get("loc", ()))
            if err.get("type") == "extra_forbidden":  # never reflect client-chosen key names
                name = "unknown field"
            else:
                name = _field_name(loc)[:MAX_FIELD_NAME]
            problems.setdefault(name, str(err.get("msg", "")))
        spec = CATALOG["VALIDATION_ERROR"]
        fields = tuple(FieldProblem(field=f, problem=p) for f, p in problems.items())
        return MappedError(422, "VALIDATION_ERROR", spec.message, fields)
    if isinstance(exc, StarletteHTTPException):
        if exc.status_code in (404, 405):
            return MappedError(404, "NOT_FOUND", CATALOG["NOT_FOUND"].message)
        if 400 <= exc.status_code < 500:
            spec = CATALOG["VALIDATION_ERROR"]
            return MappedError(422, "VALIDATION_ERROR", spec.message)
    spec = CATALOG["INTERNAL_ERROR"]
    return MappedError(500, "INTERNAL_ERROR", spec.message)


HtmlRenderer = Callable[[MappedError, str, bool, str], str]


def default_html(error: MappedError, request_id: str, partial: bool, path: str = "") -> str:
    """Plain HTML used until the web templates are wired (Step 15 replaces it)."""
    message = html.escape(error.message)
    items = "".join(
        f"<li>{html.escape(f.field)}: {html.escape(f.problem)}</li>" for f in error.fields
    )
    details = f"<ul>{items}</ul>" if items else ""
    ref = f"<p>Reference: {html.escape(request_id)}</p>" if error.code == "INTERNAL_ERROR" else ""
    alert = (
        f'<div role="alert" class="alert" data-testid="error-alert">{message}{details}{ref}</div>'
    )
    if partial:
        return alert
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        f"<title>{message}</title></head><body><main>{alert}</main></body></html>"
    )


class ErrorResponder:
    """Builds the error response for the catcher middleware and the exception handlers."""

    def __init__(self, html_renderer: HtmlRenderer = default_html) -> None:
        self.html_renderer = html_renderer

    def __call__(self, scope: Scope, exc: BaseException) -> Response:
        error = map_exception(exc)
        state = scope.setdefault("state", {})
        request_id = str(state.get("request_id", ""))
        state["error_code"] = error.code
        if error.code == "INTERNAL_ERROR":
            logger.error("unhandled error", exc_info=exc)
        else:
            logger.info("request rejected", extra={"error_code": error.code})
        path: str = scope.get("path", "")
        if path.startswith("/api/") or path == "/health":
            detail: dict[str, object] = {"code": error.code, "message": error.message}
            if error.fields:
                detail["fields"] = [f.model_dump() for f in error.fields]
            if error.code == "INTERNAL_ERROR":
                detail["request_id"] = request_id
            return JSONResponse({"detail": detail}, status_code=error.status)
        partial = Headers(scope=scope).get("hx-request") == "true"
        body = self.html_renderer(error, request_id, partial, path)
        # Keep the real status; HX-Retarget sends the alert partial to the page's alert
        # area (frontend-components 2.5). HTMX is configured to swap error responses.
        if partial:
            return HTMLResponse(
                body,
                status_code=error.status,
                headers={"HX-Retarget": "#alerts", "HX-Reswap": "innerHTML"},
            )
        return HTMLResponse(body, status_code=error.status)
