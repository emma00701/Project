"""Application factory and command-line entry point (LC21; logical-components 2).

Startup: settings → logging → database, purge, re-queue → AI status → HTTP client and
LLM adapter → container → photo cleanup → job runner → serve on 127.0.0.1. Shutdown reverses it.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from closetcast.api.errors import ErrorResponder
from closetcast.api.routes import (
    closet,
    gaps,
    health,
    jobs,
    occasions,
    outfits,
    profile,
    ratings,
)
from closetcast.config import BIND_HOST, Settings, SettingsError, load_settings
from closetcast.container import AppContainer, Overrides, build_container
from closetcast.domain.errors import ClosetCastError
from closetcast.logging_config import configure_logging
from closetcast.security.middleware import (
    PHOTO_BATCH_BODY_LIMIT,
    BodySizeLimitMiddleware,
    ErrorCatcherMiddleware,
    HostAllowlistMiddleware,
    OriginCheckMiddleware,
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
)
from closetcast.web.routes.closet import build_closet_router
from closetcast.web.routes.gaps import build_gaps_router
from closetcast.web.routes.occasions import build_occasions_router
from closetcast.web.routes.pages import add_placeholders, build_router
from closetcast.web.routes.profile import build_profile_router
from closetcast.web.routes.today import build_today_router
from closetcast.web.templating import STATIC_DIR, TemplateErrorRenderer, build_templates

logger = logging.getLogger("closetcast")

# Units add their routers here (U2 to U4).
Extension = Callable[[FastAPI, AppContainer], None]


def add_closet_profile_gaps(app: FastAPI, container: AppContainer) -> None:
    """U2 routes. Only the two photo upload routes accept large requests (U2-S1)."""
    for router in (closet.router, profile.router, ratings.router, gaps.router):
        app.include_router(router)
    for build in (build_closet_router, build_profile_router, build_gaps_router):
        app.include_router(build(app.state.templates))
    for path in ("/closet/photos", "/api/closet/photos"):
        container.body_limits.set("POST", path, PHOTO_BATCH_BODY_LIMIT)


def add_daily_occasions(app: FastAPI, container: AppContainer) -> None:
    """U3 routes. They replace the ``/today`` and ``/occasions`` placeholders."""
    for router in (outfits.router, occasions.router):
        app.include_router(router)
    for build in (build_today_router, build_occasions_router):
        app.include_router(build(app.state.templates))


EXTENSIONS: list[Extension] = [add_closet_profile_gaps, add_daily_occasions]


def create_app(
    settings: Settings,
    *,
    overrides: Overrides | None = None,
    configure_logs: bool = False,
    extensions: list[Extension] | None = None,
) -> FastAPI:
    if configure_logs:
        configure_logging(settings)
    logger.info("starting", extra=settings.describe())
    container = build_container(settings, overrides)
    templates = build_templates()
    responder = ErrorResponder(TemplateErrorRenderer(templates, container))

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        container.ai_status.on_startup()
        container.closet_cleanup.run()
        await container.runner.start()
        logger.info("ready", extra={"host": BIND_HOST, "port": settings.port})
        try:
            yield
        finally:
            await container.runner.stop()
            await container.aclose()
            logger.info("stopped")
            for handler in logging.getLogger().handlers:
                handler.flush()

    app = FastAPI(
        title="ClosetCast",
        lifespan=lifespan,
        docs_url="/docs" if settings.debug else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.debug else None,
    )
    app.state.container = container
    app.state.error_responder = responder

    def handle(request: Request, exc: Exception) -> Response:
        return app.state.error_responder(request.scope, exc)  # type: ignore[no-any-return]

    app.add_exception_handler(ClosetCastError, handle)
    app.add_exception_handler(RequestValidationError, handle)
    app.add_exception_handler(StarletteHTTPException, handle)

    app.state.templates = templates
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    app.include_router(health.router)
    app.include_router(jobs.router)
    app.include_router(build_router(templates))
    for extend in [*EXTENSIONS, *(extensions or [])]:
        extend(app, container)
    add_placeholders(app, templates, container)  # last, so a unit's real page wins

    # Added innermost first; the request passes them in the reverse order (NFR Design 1.1).
    app.add_middleware(OriginCheckMiddleware, allowed_origins=settings.allowed_origins)
    app.add_middleware(BodySizeLimitMiddleware, limits=container.body_limits)
    app.add_middleware(HostAllowlistMiddleware, allowed_hosts=settings.allowed_hosts)
    app.add_middleware(
        ErrorCatcherMiddleware,
        responder=lambda scope, exc: app.state.error_responder(scope, exc),
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestContextMiddleware)
    return app


def run() -> None:
    """``closetcast`` command: load settings, then serve on 127.0.0.1 only."""
    import uvicorn

    try:
        settings = load_settings()
    except SettingsError as exc:
        print(f"ClosetCast cannot start: {exc}", file=sys.stderr)
        raise SystemExit(2) from None
    app = create_app(settings, configure_logs=True)
    uvicorn.run(
        app,
        host=BIND_HOST,
        port=settings.port,
        access_log=False,
        log_config=None,
        proxy_headers=False,  # forwarded headers never change the client or host
        server_header=False,
    )


if __name__ == "__main__":
    run()
