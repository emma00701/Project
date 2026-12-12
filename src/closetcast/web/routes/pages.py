"""U1 web routes: home, privacy notice, Resume AI, job status partial, placeholders."""

from __future__ import annotations

from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, FastAPI, Form, Path, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.routing import Route

from closetcast.api.deps import ContainerDep
from closetcast.container import AppContainer
from closetcast.domain.errors import JobNotFoundError
from closetcast.domain.models import ClosetFilters, JobStatus
from closetcast.domain.privacy import safe_next
from closetcast.web.templating import NAV, PageContext, render

JOB_POLL_SECONDS = 2  # FR-1.3
LATEST_ITEMS = 8  # newest clothes on the home page


def notice_url(next_path: str) -> str:
    return "/privacy-notice?next=" + quote(safe_next(next_path), safe="/")


def build_router(templates: Jinja2Templates) -> APIRouter:
    router = APIRouter()

    @router.get("/", response_class=HTMLResponse)
    def home(request: Request, container: ContainerDep) -> HTMLResponse:
        newest = container.closet.page(ClosetFilters())
        page = PageContext(
            "Home",
            "home",
            extra={
                "profile_complete": container.profile.get().complete,
                "latest": newest.items[:LATEST_ITEMS],
                "closet_total": newest.total,
            },
        )
        return render(templates, container, request, "home.html", page)

    @router.get("/privacy-notice", response_class=HTMLResponse)
    def privacy_notice(
        request: Request,
        container: ContainerDep,
        next: Annotated[str | None, Query()] = None,
    ) -> HTMLResponse:
        privacy = container.privacy
        page = PageContext(
            "Privacy notice",
            extra={
                "notice": privacy.notice,
                "acknowledgement": privacy.acknowledgement(),
                "next_path": safe_next(next),
            },
        )
        return render(templates, container, request, "privacy_notice.html", page)

    @router.post("/privacy-notice")
    def accept_privacy_notice(
        container: ContainerDep,
        version: Annotated[int, Form()],
        next: Annotated[str, Form()] = "/",
    ) -> RedirectResponse:
        privacy = container.privacy
        target = safe_next(next)
        if version != privacy.notice.version:  # the page was out of date: show it again
            return RedirectResponse(notice_url(target), status_code=303)
        privacy.acknowledge()
        return RedirectResponse(target, status_code=303)

    @router.post("/ai/resume")
    def resume_ai(
        container: ContainerDep,
        next: Annotated[str, Form()] = "/",
    ) -> RedirectResponse:
        container.ai_status.resume()
        return RedirectResponse(safe_next(next), status_code=303)

    @router.get("/jobs/{job_id}/status", response_class=HTMLResponse)
    def job_status_partial(
        request: Request,
        job_id: Annotated[int, Path(gt=0, le=2**62)],
        container: ContainerDep,
    ) -> HTMLResponse:
        job = container.jobs.get(job_id)
        if job is None:
            raise JobNotFoundError()
        status = JobStatus.from_job(job)
        poll_url = None if status.final else f"/jobs/{job_id}/status"
        return templates.TemplateResponse(
            request,
            "partials/job_status.html",
            {"statuses": [status], "poll_url": poll_url, "poll_seconds": JOB_POLL_SECONDS},
        )

    return router


def add_placeholders(app: FastAPI, templates: Jinja2Templates, container: AppContainer) -> None:
    """Placeholder pages for navigation paths no unit has claimed yet (2.6).

    Called after every unit extension, so a unit's real page always wins.
    """
    claimed = {
        r.path for r in app.router.routes if isinstance(r, Route) and "GET" in (r.methods or ())
    }
    for item in NAV:
        if item.path in claimed:
            continue

        def page(request: Request, _item: str = item.label, _key: str = item.key) -> HTMLResponse:
            ctx = PageContext(_item, _key, extra={"page_name": _item})
            return render(templates, container, request, "placeholder.html", ctx)

        app.add_api_route(
            item.path, page, methods=["GET"], response_class=HTMLResponse, include_in_schema=False
        )


def ensure_ai_allowed(container: AppContainer, request: Request) -> RedirectResponse | None:
    """For unit page routes before an AI action (BR-N2, BR-D2).

    Returns a redirect to the privacy notice (with ``next`` = the page the user came
    from) when the notice is not acknowledged; raises ``LLM_NOT_CONFIGURED`` when AI is
    not configured; returns None when the action may proceed.
    """
    if not container.privacy.is_acknowledged():
        referer = request.headers.get("referer", "")
        origin = f"{request.url.scheme}://{request.url.netloc}"
        came_from = referer[len(origin) :] if referer.startswith(origin) else request.url.path
        return RedirectResponse(notice_url(safe_next(came_from)), status_code=303)
    container.ai_status.require_configured()
    return None
