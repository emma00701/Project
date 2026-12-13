"""Today page: daily outfit, Regenerate, refine and "I wore this" (US-3.1 to US-3.6, US-8.2).

FD frontend-components 2.1 to 2.6 and section 4. Forms work without JavaScript; a
successful POST redirects to the page (post, redirect, get), so a reload never repeats
an AI request. On failure the saved plan stays visible with the error.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from closetcast.api.deps import ContainerDep
from closetcast.container import AppContainer
from closetcast.domain.errors import CATALOG, ClosetCastError, FieldProblem
from closetcast.domain.models import (
    DailyPlan,
    DailyRequest,
    DailyTarget,
    OutfitRole,
    RefineRequest,
    UnreadablePlan,
)
from closetcast.web.forms import form_values, problems_of
from closetcast.web.routes.pages import ensure_ai_allowed
from closetcast.web.templating import Alert, PageContext, render
from closetcast.web.u3_views import REGENERATE_HINT, OutfitViews, weather_view

CITY_MESSAGE = "We couldn't find that city. Check the spelling."
SETUP_LINKS = {
    "PROFILE_MISSING": ("/profile", "Set up your profile"),
    "CLOSET_EMPTY": ("/closet", "Add clothes"),
}


def target_of(value: str | None) -> DailyTarget:
    return DailyTarget.TOMORROW if value == DailyTarget.TOMORROW else DailyTarget.TODAY


def page_url(target: DailyTarget) -> str:
    return "/today" if target is DailyTarget.TODAY else "/today?day=tomorrow"


class TodayPage:
    """Everything the page needs, for one request."""

    def __init__(self, templates: Jinja2Templates, container: AppContainer) -> None:
        self._templates = templates
        self._container = container

    def render(
        self,
        request: Request,
        target: DailyTarget,
        *,
        mode: str = "get",  # get, regenerate or refine: which form is open
        values: dict[str, Any] | None = None,
        problems: list[FieldProblem] | None = None,
        error: ClosetCastError | None = None,
    ) -> HTMLResponse:
        container = self._container
        day = container.daily.day_for(target)
        saved = container.daily.get_saved(target)
        plan = saved if isinstance(saved, DailyPlan) else None
        errors = {p.field: p.problem for p in problems or []}
        alerts: list[Alert] = []
        if error is not None:
            fields = () if "city" in errors else tuple((p.field, p.problem) for p in error.fields)
            alerts.append(Alert(message=error.message, code=error.code, fields=fields))
        elif problems:
            alerts.append(
                Alert(message=CATALOG["VALIDATION_ERROR"].message, code="VALIDATION_ERROR")
            )
        extra: dict[str, Any] = {
            "target": target.value,
            "day": day,
            "plan": plan,
            "unreadable": isinstance(saved, UnreadablePlan),
            "mode": mode if plan is not None or mode == "get" else "get",
            "values": values if values is not None else self._form_values(plan, mode),
            "errors": errors,
            "setup_link": SETUP_LINKS.get(error.code) if error else None,
            "hint": REGENERATE_HINT
            if error is not None and mode == "regenerate" and error.code == "LLM_OUTPUT_INVALID"
            else None,
            "next_path": page_url(target),
        }
        if plan is not None:
            extra |= self._plan_extra(plan, target)
        status = error.status if error is not None else (422 if problems else 200)
        context = PageContext("Today", "today", alerts=alerts, extra=extra)
        return render(self._templates, container, request, "today.html", context, status)

    @staticmethod
    def _form_values(plan: DailyPlan | None, mode: str) -> dict[str, Any]:
        if plan is not None and mode == "regenerate":  # BR-RG1: pre-filled
            return {"city": plan.city_input or "", "plans": plan.plans or ""}
        return {}

    def _plan_extra(self, plan: DailyPlan, target: DailyTarget) -> dict[str, Any]:
        container = self._container
        views = OutfitViews(container)
        today = target is DailyTarget.TODAY
        worn = container.daily.worn_today(plan)
        outfits = [
            views.card(
                "primary",
                plan.primary,
                worn=OutfitRole.PRIMARY in worn,
                can_wear=today,
            )
        ]
        if plan.alternative is not None:
            outfits.append(
                views.card(
                    "alternative",
                    plan.alternative,
                    worn=OutfitRole.ALTERNATIVE in worn,
                    can_wear=today,
                )
            )
        unit = container.profile.get().unit
        weather = weather_view(
            plan.weather,
            plan.location,
            plan.labels,
            unit,
            container.clock.today(),
            this_time_only=plan.city_input is not None,
        )
        return {"outfits": outfits, "weather": weather, "gaps": list(plan.gaps)}


def build_today_router(templates: Jinja2Templates) -> APIRouter:
    router = APIRouter()

    @router.get("/today", response_class=HTMLResponse)
    def today(
        request: Request,
        container: ContainerDep,
        day: Annotated[str | None, Query()] = None,
    ) -> HTMLResponse:
        """BR-DL6: a saved plan is shown with no AI request."""
        return TodayPage(templates, container).render(request, target_of(day))

    @router.get("/today/regenerate", response_class=HTMLResponse)
    def regenerate_form(
        request: Request,
        container: ContainerDep,
        day: Annotated[str | None, Query()] = None,
    ) -> HTMLResponse:
        return TodayPage(templates, container).render(request, target_of(day), mode="regenerate")

    async def plan_day(request: Request, container: AppContainer, mode: str) -> Response:
        form = await request.form()
        values = form_values(form, ("target", "city", "plans"))
        target = target_of(values.get("target"))
        page = TodayPage(templates, container)
        try:
            data = DailyRequest.model_validate(values | {"target": target.value})
        except ValidationError as exc:
            return page.render(request, target, mode=mode, values=values, problems=problems_of(exc))
        try:
            redirect = ensure_ai_allowed(container, request)
            if redirect is not None:
                return redirect
            if mode == "regenerate":
                await container.daily.regenerate(data)
            else:
                await container.daily.recommend(data)
        except ClosetCastError as exc:
            problems = [FieldProblem(field="city", problem=CITY_MESSAGE)]
            city = exc.code == "CITY_NOT_FOUND"
            return page.render(
                request,
                target,
                mode=mode,
                values=values,
                problems=problems if city else None,
                error=exc,
            )
        return RedirectResponse(page_url(target), status_code=303)

    @router.post("/today", response_class=HTMLResponse)
    async def get_outfit(request: Request, container: ContainerDep) -> Response:
        return await plan_day(request, container, "get")

    @router.post("/today/regenerate", response_class=HTMLResponse)
    async def regenerate(request: Request, container: ContainerDep) -> Response:
        return await plan_day(request, container, "regenerate")

    @router.post("/today/refine", response_class=HTMLResponse)
    async def refine(request: Request, container: ContainerDep) -> Response:
        form = await request.form()
        values = form_values(form, ("target", "feedback"))
        target = target_of(values.get("target"))
        page = TodayPage(templates, container)
        try:
            data = RefineRequest.model_validate({"feedback": values.get("feedback", "")})
        except ValidationError as exc:
            return page.render(
                request, target, mode="refine", values=values, problems=problems_of(exc)
            )
        try:
            redirect = ensure_ai_allowed(container, request)
            if redirect is not None:
                return redirect
            await container.refinement.refine_daily(target, data)
        except ClosetCastError as exc:
            return page.render(request, target, mode="refine", values=values, error=exc)
        return RedirectResponse(page_url(target), status_code=303)

    @router.post("/today/worn", response_class=HTMLResponse)
    async def worn(request: Request, container: ContainerDep) -> Response:
        """BR-WO1 to BR-WO5: today only; not an AI action."""
        form = await request.form()
        role = OutfitRole.ALTERNATIVE if form.get("role") == "alternative" else OutfitRole.PRIMARY
        container.daily.mark_worn(role)
        return RedirectResponse("/today", status_code=303)

    return router
