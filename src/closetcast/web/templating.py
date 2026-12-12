"""Jinja templates and the shared page context (frontend-components 2.1 to 2.10)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi.templating import Jinja2Templates
from starlette.requests import Request
from starlette.responses import HTMLResponse

from closetcast.api.errors import MappedError
from closetcast.container import AppContainer
from closetcast.domain.closet import FORMALITY_LABELS, WARMTH_LABELS, label
from closetcast.domain.models import AIStatus, TemperatureUnit
from closetcast.domain.units import format_temperature

TEMPLATE_DIR = Path(__file__).parent / "templates"
STATIC_DIR = Path(__file__).parent / "static"


@dataclass(frozen=True)
class NavItem:
    key: str  # also the name of its icon
    label: str
    path: str
    place: str = "tabs"  # the tab bar at the bottom, or "top" for the icons at the top


NAV: tuple[NavItem, ...] = (  # frontend-components 2.2
    NavItem("home", "Home", "/"),
    NavItem("today", "Today", "/today"),
    NavItem("closet", "Closet", "/closet"),
    NavItem("occasions", "Occasions", "/occasions"),
    NavItem("trips", "Trips", "/trips"),
    NavItem("gaps", "Gaps", "/gaps", "top"),
    NavItem("profile", "Profile", "/profile", "top"),
)


@dataclass(frozen=True)
class Alert:
    message: str
    code: str | None = None
    fields: tuple[tuple[str, str], ...] = ()
    retry_url: str | None = None
    request_id: str | None = None


@dataclass
class PageContext:
    page_title: str
    active_nav: str | None = None
    alerts: list[Alert] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)


def _temperature(value_c: float, unit: str = "celsius") -> str:
    return format_temperature(value_c, TemperatureUnit(unit))


def _sentence(text: str) -> str:
    """First letter in upper case; the rest stays as written."""
    return text[:1].upper() + text[1:]


def build_templates() -> Jinja2Templates:
    templates = Jinja2Templates(directory=str(TEMPLATE_DIR))
    templates.env.filters["temperature"] = _temperature
    templates.env.filters["label"] = label
    templates.env.filters["sentence"] = _sentence
    templates.env.globals["NAV"] = NAV
    templates.env.globals["FORMALITY_LABELS"] = FORMALITY_LABELS
    templates.env.globals["WARMTH_LABELS"] = WARMTH_LABELS
    return templates


def base_context(container: AppContainer, path: str, page: PageContext) -> dict[str, Any]:
    ai = container.ai_status
    return {
        "page_title": page.page_title,
        "active_nav": page.active_nav,
        "alerts": page.alerts,
        "request_path": path,
        "ai_status": ai.status.value,
        "ai_banner": ai.banner,
        "ai_paused": ai.status in (AIStatus.PAUSED_AUTH, AIStatus.PAUSED_QUOTA),
        "ai_enabled": ai.ai_buttons_enabled,
        "health_ok": container.health.check().status == "ok",
        **page.extra,
    }


def render(
    templates: Jinja2Templates,
    container: AppContainer,
    request: Request,
    template: str,
    page: PageContext,
    status_code: int = 200,
) -> HTMLResponse:
    context = base_context(container, request.url.path, page)
    return templates.TemplateResponse(request, template, context, status_code=status_code)


def alert_from(error: MappedError, request_id: str) -> Alert:
    return Alert(
        message=error.message,
        code=error.code,
        fields=tuple((f.field, f.problem) for f in error.fields),
        request_id=request_id if error.code == "INTERNAL_ERROR" else None,
    )


class TemplateErrorRenderer:
    """``ErrorResponder`` HTML renderer using the shell templates (2.5, 2.7)."""

    def __init__(self, templates: Jinja2Templates, container: AppContainer) -> None:
        self._templates = templates
        self._container = container

    def __call__(self, error: MappedError, request_id: str, partial: bool, path: str) -> str:
        alert = alert_from(error, request_id)
        env = self._templates.env
        if partial:
            return env.get_template("partials/alert.html").render(alert=alert)
        if error.code in ("NOT_FOUND", "PLAN_NOT_FOUND"):
            name, title = "errors/404.html", "Page not found"
        elif error.code == "INTERNAL_ERROR":
            name, title = "errors/500.html", "Something went wrong"
        else:
            name, title = "errors/error.html", "Something needs attention"
        context = base_context(self._container, path, PageContext(title, alerts=[alert]))
        return env.get_template(name).render(request_id=request_id, **context)
