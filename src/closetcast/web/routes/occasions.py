"""Occasion pages: describe, review, plan, view and refine (US-4.1 to US-4.4, US-5.5, US-8.2).

FD frontend-components 2.7 to 2.11 and section 4. Parsing saves nothing and renders the
review form. Planning and refinement redirect to the plan page on success; viewing and
listing make no AI request (BR-OC6).
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Path, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from closetcast.api.deps import ContainerDep
from closetcast.container import AppContainer
from closetcast.domain.errors import CATALOG, ClosetCastError, FieldProblem, PlanNotFoundError
from closetcast.domain.models import (
    ConfirmedEvent,
    EventInput,
    EventSetting,
    GuideType,
    OccasionPlan,
    ParsedEvent,
    RefineRequest,
    UnreadablePlan,
)
from closetcast.tools.parsing import EventReview
from closetcast.web.forms import form_values, problems_of
from closetcast.web.routes.pages import ensure_ai_allowed
from closetcast.web.templating import Alert, PageContext, render
from closetcast.web.u3_views import OutfitViews, guidance_view, weather_view, worship_note

RecordId = Annotated[int, Path(gt=0, le=2**62)]
EVENT_FIELDS = (
    "description",
    "title",
    "event_date",
    "city",
    "venue",
    "dress_code",
    "setting",
    "guide_type",
)
NO_GUIDE = "none"
NO_GUIDE_TEXT = "No guide entry for this event. Low-confidence guidance will come with your outfit."
DATE_MISSING = "Choose the event date."
DATE_PAST = "The event date is in the past. Choose today or a later date."
CITY_MESSAGE = "We couldn't find that city. Check the spelling."
SETTING_WORDS = {
    EventSetting.INDOOR: "Indoors",
    EventSetting.OUTDOOR: "Outdoors",
    EventSetting.UNKNOWN: "Don't know",
}
SETUP_LINKS = {
    "PROFILE_MISSING": ("/profile", "Set up your profile"),
    "CLOSET_EMPTY": ("/closet", "Add clothes"),
}


def alert_of(error: ClosetCastError, *, with_fields: bool = True) -> Alert:
    fields = tuple((f.field, f.problem) for f in error.fields) if with_fields else ()
    return Alert(message=error.message, code=error.code, fields=fields)


def review_values(review: EventReview, description: str) -> dict[str, Any]:
    """The review form's starting values from the parsed event (BR-EV3)."""
    event: ParsedEvent = review.event
    return {
        "description": description,
        "title": event.title or "",
        "event_date": event.event_date.isoformat() if event.event_date else "",
        "city": event.city or "",
        "venue": event.venue or "",
        "dress_code": event.dress_code or "",
        "setting": event.setting.value,
        "guide_type": event.guide_type.value if event.guide_type else NO_GUIDE,
    }


def guide_type_of(values: dict[str, Any]) -> GuideType | None:
    try:
        return GuideType(values.get("guide_type", NO_GUIDE))
    except ValueError:
        return None


class OccasionPages:
    def __init__(self, templates: Jinja2Templates, container: AppContainer) -> None:
        self._templates = templates
        self._container = container

    def list_page(
        self,
        request: Request,
        *,
        values: dict[str, Any] | None = None,
        problems: list[FieldProblem] | None = None,
        error: ClosetCastError | None = None,
    ) -> HTMLResponse:
        summaries = self._container.occasions.list()
        alerts = [alert_of(error, with_fields=False)] if error else []
        if problems and not error:
            alerts = [Alert(message=CATALOG["VALIDATION_ERROR"].message, code="VALIDATION_ERROR")]
        extra = {
            "upcoming": [s for s in summaries if s.upcoming],
            "past": [s for s in summaries if not s.upcoming],
            "values": values or {},
            "errors": {p.field: p.problem for p in problems or []},
            "setup_link": SETUP_LINKS.get(error.code) if error else None,
        }
        status = error.status if error else (422 if problems else 200)
        context = PageContext("Occasions", "occasions", alerts=alerts, extra=extra)
        return render(
            self._templates, self._container, request, "occasions/list.html", context, status
        )

    def review(
        self,
        request: Request,
        values: dict[str, Any],
        *,
        problems: list[FieldProblem] | None = None,
        error: ClosetCastError | None = None,
        date_missing: bool = False,
        date_past: bool = False,
        status: int | None = None,
    ) -> HTMLResponse:
        container = self._container
        errors = {p.field: p.problem for p in problems or []}
        if date_missing:
            errors.setdefault("event_date", DATE_MISSING)
        if date_past:
            errors.setdefault("event_date", DATE_PAST)
        alerts = [alert_of(error, with_fields=False)] if error else []
        if problems and not error:
            alerts = [Alert(message=CATALOG["VALIDATION_ERROR"].message, code="VALIDATION_ERROR")]
        guidance = container.occasions.guidance_preview(guide_type_of(values))
        extra = {
            "values": values,
            "errors": errors,
            "home_city": container.occasions.home_city(),
            "guide_types": [
                (entry.type.value, entry.name) for entry in container.knowledge.dress_codes.values()
            ],
            "no_guide": NO_GUIDE,
            "settings": [(s.value, words) for s, words in SETTING_WORDS.items()],
            "guidance": guidance_view(guidance) if guidance else None,
            "no_guide_text": NO_GUIDE_TEXT,
            "today": container.clock.today().isoformat(),
            "setup_link": SETUP_LINKS.get(error.code) if error else None,
        }
        if status is None:
            status = error.status if error else (422 if errors else 200)
        context = PageContext("Check the event details", "occasions", alerts=alerts, extra=extra)
        return render(self._templates, container, request, "occasions/review.html", context, status)

    def plan(
        self,
        request: Request,
        plan: OccasionPlan,
        *,
        values: dict[str, Any] | None = None,
        problems: list[FieldProblem] | None = None,
        error: ClosetCastError | None = None,
    ) -> HTMLResponse:
        container = self._container
        unit = container.profile.get().unit
        norms = plan.place_norms
        alerts = [alert_of(error, with_fields=False)] if error else []
        if problems and not error:
            alerts = [Alert(message=CATALOG["VALIDATION_ERROR"].message, code="VALIDATION_ERROR")]
        extra = {
            "plan": plan,
            "event": plan.event,
            "event_date": plan.event_date,
            "setting_words": SETTING_WORDS[plan.event.setting],
            "weather": weather_view(
                plan.weather, plan.location, plan.labels, unit, container.clock.today()
            ),
            "guidance": guidance_view(plan.guidance),
            "norms": norms,
            "place_note": worship_note(norms.place_type, norms.worship_allowance)
            if norms
            else None,
            "outfit": OutfitViews(container).card("event", plan.outfit),
            "gaps": list(plan.gaps),
            "values": values or {},
            "errors": {p.field: p.problem for p in problems or []},
            "next_path": f"/occasions/{plan.id}",
        }
        status = error.status if error else (422 if problems else 200)
        context = PageContext(plan.event.title, "occasions", alerts=alerts, extra=extra)
        return render(self._templates, container, request, "occasions/plan.html", context, status)

    def unreadable(self, request: Request, saved: UnreadablePlan) -> HTMLResponse:
        context = PageContext(saved.title or "Event", "occasions", extra={"saved": saved})
        return render(
            self._templates, self._container, request, "occasions/unreadable.html", context
        )


def build_occasions_router(templates: Jinja2Templates) -> APIRouter:
    router = APIRouter()

    @router.get("/occasions", response_class=HTMLResponse)
    def occasions(request: Request, container: ContainerDep) -> HTMLResponse:
        return OccasionPages(templates, container).list_page(request)

    @router.post("/occasions/parse", response_class=HTMLResponse)
    async def parse(request: Request, container: ContainerDep) -> Response:
        """Step 1 (BR-EV1, BR-EV2, BR-EV6): the review form; nothing is saved."""
        pages = OccasionPages(templates, container)
        values = form_values(await request.form(), ("description",))
        try:
            data = EventInput.model_validate(values)
        except ValidationError as exc:
            return pages.list_page(request, values=values, problems=problems_of(exc))
        try:
            redirect = ensure_ai_allowed(container, request)
        except ClosetCastError as exc:
            return pages.list_page(request, values=values, error=exc)
        if redirect is not None:
            return redirect
        try:
            review = await container.occasions.parse(data.description)
        except ClosetCastError as exc:
            if not exc.code.startswith("LLM_"):
                return pages.list_page(request, values=values, error=exc)
            empty = container.occasions.empty_review()
            return pages.review(
                request, review_values(empty, data.description), error=exc, status=200
            )
        return pages.review(
            request,
            review_values(review, data.description),
            date_missing=review.date_missing,
            date_past=review.date_past,
            status=200,
        )

    @router.post("/occasions", response_class=HTMLResponse)
    async def plan(request: Request, container: ContainerDep) -> Response:
        """Step 2 (BR-EV4, BR-OC2 to BR-OC4): plan the confirmed event."""
        pages = OccasionPages(templates, container)
        values = form_values(await request.form(), EVENT_FIELDS)
        values.setdefault("guide_type", NO_GUIDE)
        submitted = {k: v for k, v in values.items() if not (k == "guide_type" and v == NO_GUIDE)}
        try:
            event = ConfirmedEvent.model_validate(submitted)
        except ValidationError as exc:
            return pages.review(request, values, problems=problems_of(exc))
        try:
            redirect = ensure_ai_allowed(container, request)
            if redirect is not None:
                return redirect
            saved = await container.occasions.plan(event)
        except ClosetCastError as exc:
            if exc.code == "EVENT_INCOMPLETE":
                return pages.review(request, values, error=exc, date_missing=True)
            if any(f.field == "event_date" for f in exc.fields):
                return pages.review(request, values, error=exc, date_past=True)
            if exc.code == "CITY_NOT_FOUND":
                city = [FieldProblem(field="city", problem=CITY_MESSAGE)]
                return pages.review(request, values, problems=city, error=exc)
            return pages.review(request, values, error=exc)
        return RedirectResponse(f"/occasions/{saved.id}", status_code=303)

    @router.get("/occasions/{plan_id}", response_class=HTMLResponse)
    def show(plan_id: RecordId, request: Request, container: ContainerDep) -> HTMLResponse:
        pages = OccasionPages(templates, container)
        saved = container.occasions.get(plan_id)
        if isinstance(saved, UnreadablePlan):
            return pages.unreadable(request, saved)
        if saved is None:
            raise PlanNotFoundError()
        return pages.plan(request, saved)

    @router.post("/occasions/{plan_id}/refine", response_class=HTMLResponse)
    async def refine(plan_id: RecordId, request: Request, container: ContainerDep) -> Response:
        pages = OccasionPages(templates, container)
        saved = container.occasions.get(plan_id)
        if not isinstance(saved, OccasionPlan):
            raise PlanNotFoundError()
        values = form_values(await request.form(), ("feedback",))
        try:
            data = RefineRequest.model_validate({"feedback": values.get("feedback", "")})
        except ValidationError as exc:
            return pages.plan(request, saved, values=values, problems=problems_of(exc))
        try:
            redirect = ensure_ai_allowed(container, request)
            if redirect is not None:
                return redirect
            await container.refinement.refine_occasion(plan_id, data)
        except ClosetCastError as exc:
            return pages.plan(request, saved, values=values, error=exc)
        return RedirectResponse(f"/occasions/{plan_id}", status_code=303)

    return router
