"""Profile page and the rating component (EPIC-2; frontend-components 2.6, 2.8)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from closetcast.api.deps import ContainerDep
from closetcast.container import AppContainer
from closetcast.domain.errors import (
    CATALOG,
    ClosetCastError,
    FieldProblem,
    ValidationFailedError,
)
from closetcast.domain.models import (
    Color,
    ProfileInput,
    RatingInput,
    StyleProfile,
    StyleTag,
    TemperatureSensitivity,
    TemperatureUnit,
)
from closetcast.domain.privacy import safe_next
from closetcast.services.profile import CITY_NOT_CHECKED
from closetcast.web.forms import form_values, problems_of
from closetcast.web.templating import Alert, PageContext, render

PROFILE_FIELDS = tuple(ProfileInput.model_fields)
PROFILE_LISTS = ("styles", "avoid_colors")
CITY_ERRORS = ("CITY_NOT_FOUND", "VALIDATION_ERROR")


def _values(profile: StyleProfile) -> dict[str, Any]:
    return profile.model_dump(mode="json") | {"home_city": profile.home_city_input or ""}


def build_profile_router(templates: Jinja2Templates) -> APIRouter:
    router = APIRouter()

    def profile_page(
        request: Request,
        container: AppContainer,
        values: dict[str, Any],
        *,
        problems: list[FieldProblem] | None = None,
        code: str = "VALIDATION_ERROR",
        warning: str | None = None,
        saved: bool = False,
    ) -> HTMLResponse:
        alerts = [Alert(message=CATALOG[code].message, code=code)] if problems else []
        if warning:
            alerts.append(Alert(message=warning, code="GEOCODING_UNAVAILABLE"))
        city = container.profile.get().home_city
        context = PageContext(
            "Profile",
            "profile",
            alerts=alerts,
            extra={
                "values": values,
                "errors": {p.field: p.problem for p in problems or []},
                "confirmed_city": city.display_name if city else None,
                "styles": list(StyleTag),
                "colors": list(Color),
                "sensitivities": list(TemperatureSensitivity),
                "units": list(TemperatureUnit),
                "saved": saved,
            },
        )
        status = 422 if problems else 200
        return render(templates, container, request, "profile.html", context, status)

    @router.get("/profile", response_class=HTMLResponse)
    def show_profile(
        request: Request, container: ContainerDep, saved: Annotated[bool, Query()] = False
    ) -> HTMLResponse:
        values = _values(container.profile.get())
        return profile_page(request, container, values, saved=saved)

    @router.post("/profile", response_class=HTMLResponse)
    async def save_profile(request: Request, container: ContainerDep) -> Response:
        values = form_values(await request.form(), PROFILE_FIELDS, lists=PROFILE_LISTS)
        try:
            data = ProfileInput.model_validate(values)
            result = await container.profile.save(data)
        except ValidationError as exc:
            return profile_page(request, container, values, problems=problems_of(exc))
        except ClosetCastError as exc:
            if exc.code not in CITY_ERRORS:
                raise
            # Nothing was saved (BR-S3). The form stays filled in.
            problem = exc.fields[0].problem if exc.fields else exc.message
            city_problem = [FieldProblem(field="home_city", problem=problem)]
            return profile_page(request, container, values, problems=city_problem, code=exc.code)
        if not result.city_checked:
            return profile_page(request, container, values, warning=CITY_NOT_CHECKED)
        return RedirectResponse("/profile?saved=true", status_code=303)

    @router.post("/ratings", response_class=HTMLResponse)
    async def rate(request: Request, container: ContainerDep) -> Response:
        """With HTMX the component is replaced; without it the user returns to the page."""
        form = await request.form()
        values = form_values(form, ("item_ids", "value", "comment"), lists=("item_ids",))
        try:
            data = RatingInput.model_validate(values)
        except ValidationError as exc:
            raise ValidationFailedError(fields=problems_of(exc)) from None
        rating = container.profile.rate(data)
        next_path = form.get("next")
        target = safe_next(next_path if isinstance(next_path, str) else None)
        if request.headers.get("HX-Request") != "true":
            return RedirectResponse(target, status_code=303)
        context = {"item_ids": rating.outfit_key, "rating": rating, "next_path": target}
        return templates.TemplateResponse(request, "partials/rating.html", context)

    return router
