"""Gaps page: what is worth buying for upcoming plans (US-7.2)."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from closetcast.api.deps import ContainerDep
from closetcast.web.templating import PageContext, render


def build_gaps_router(templates: Jinja2Templates) -> APIRouter:
    router = APIRouter()

    @router.get("/gaps", response_class=HTMLResponse)
    def gaps(request: Request, container: ContainerDep) -> HTMLResponse:
        context = PageContext("Gaps", "gaps", extra={"report": container.gaps.upcoming()})
        return render(templates, container, request, "gaps.html", context)

    return router
