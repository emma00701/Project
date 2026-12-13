"""Occasion plans: parse, review, plan, view and list (U3 BR-EV, BR-DC, BR-PN, BR-OC).

Parsing saves nothing (BR-EV2). Planning follows the standard pattern with curated or
low-confidence guidance and, when a venue is given, place norms as recommendations.
Viewing and listing never call the AI (BR-OC6).
"""

from __future__ import annotations

from datetime import date

from closetcast.agent.engine import AgentEngine
from closetcast.agent.prompts.occasion import OCCASION
from closetcast.db.plans import PlanRepository
from closetcast.domain.clock import Clock
from closetcast.domain.errors import ClosetCastError, FieldProblem, ValidationFailedError
from closetcast.domain.models import (
    ConfirmedEvent,
    DayNeeds,
    DressCodeGuidance,
    GuideType,
    OccasionOutput,
    OccasionPlan,
    OccasionSummary,
    PlaceNorms,
    PlaceNormSource,
    PlaceType,
    PlanKind,
    PlanRef,
    UnreadablePlan,
)
from closetcast.domain.outfit_checks import (
    DayFacts,
    OccasionChecks,
    low_confidence_guidance,
    occasion_needs,
    occasion_validator,
    saved_outfit,
    weather_need_kind,
)
from closetcast.knowledge.loader import Knowledge
from closetcast.services.deadline import Deadline
from closetcast.services.gaps import GapService
from closetcast.services.u3_context import DayWeather, U3Context, Wardrobe
from closetcast.services.u3_logging import request_log
from closetcast.tools.dress_codes import get_dress_code_guidance
from closetcast.tools.parsing import EventParser, EventReview, check_description, review_event
from closetcast.tools.places import PlaceLookup, PlacesUnavailableError

STALE_PLACE_LABEL = "Place information from a saved lookup; it may be outdated"
NO_GUIDE_RULE = (
    "No curated dress code matched: return guidance, leaning formal when unsure, and say "
    "why in its summary."
)


def outerwear_rule(light_layer_allowed: bool) -> str:
    if light_layer_allowed:
        return (
            "Outerwear: any that meets the weather when weather_needs.outerwear_required is "
            "true; otherwise at most one light layer (warmth 1 to 2), never a coat."
        )
    return "Outerwear: only when weather_needs.outerwear_required is true."


def event_text(event: ConfirmedEvent) -> str:
    """Everything the user wrote about the event, for the delimited user data."""
    lines = [f"Event description: {event.description}", f"Title: {event.title}"]
    if event.venue:
        lines.append(f"Venue: {event.venue}")
    if event.dress_code:
        lines.append(f"Dress code as written: {event.dress_code}")
    return "\n".join(lines)


def check_confirmed(event: ConfirmedEvent, today: date) -> None:
    """BR-EV4: a date is required (EVENT_INCOMPLETE) and must be today or later."""
    if event.event_date is None:
        raise ClosetCastError(
            code="EVENT_INCOMPLETE",
            fields=[FieldProblem(field="event_date", problem="Choose the event's date.")],
        )
    if event.event_date < today:
        raise ValidationFailedError(
            fields=[FieldProblem(field="event_date", problem="This date has passed.")]
        )


class OccasionService:
    def __init__(
        self,
        context: U3Context,
        engine: AgentEngine,
        parser: EventParser,
        places: PlaceLookup,
        knowledge: Knowledge,
        plans: PlanRepository,
        gaps: GapService,
        deadline: Deadline,
        clock: Clock,
    ) -> None:
        self._context = context
        self._engine = engine
        self._parser = parser
        self._places = places
        self._knowledge = knowledge
        self._plans = plans
        self._gaps = gaps
        self._deadline = deadline
        self._clock = clock

    # ------------------------------------------------------------------ step 1

    def home_city(self) -> str | None:
        try:
            profile = self._context.wardrobe().profile
        except ClosetCastError:
            return None
        return profile.home_city.display_name if profile.home_city else None

    async def parse(self, description: str) -> EventReview:
        """BR-EV1 to BR-EV3: length first (no AI), then the AI gate, then the fast model."""
        with request_log("parse_event"):
            text = check_description(description)
            self._context.require_ai_allowed()
            today = self._clock.today()
            parsed = await self._deadline.run(
                self._parser.parse(text, today), purpose="parse_event"
            )
            return review_event(parsed, today, self.home_city())

    def empty_review(self) -> EventReview:
        """BR-EV6: the form, filled in by hand, when parsing failed."""
        return review_event(None, self._clock.today(), self.home_city())

    def guidance_preview(self, guide_type: GuideType | None) -> DressCodeGuidance | None:
        """BR-EV7: curated guidance for the review form, from code."""
        return get_dress_code_guidance(self._knowledge, guide_type)

    # ------------------------------------------------------------------ step 2

    async def plan(self, event: ConfirmedEvent) -> OccasionPlan:
        with request_log(OCCASION.name) as log:
            check_confirmed(event, self._clock.today())
            return await self._deadline.run(self._plan(event, log), purpose=OCCASION.name)

    async def _place_norms(
        self, event: ConfirmedEvent, weather: DayWeather
    ) -> tuple[PlaceNorms | None, list[str]]:
        """BR-PN1, BR-PN5: no venue gives no norms; failures give generic norms."""
        if event.venue is None:
            return None, []
        try:
            found = await self._places.lookup(event.venue, weather.location.name)
        except PlacesUnavailableError:
            norms = self._knowledge.norms(PlaceType.OTHER, PlaceNormSource.UNAVAILABLE, event.venue)
            return norms, []
        if found.info is None:
            norms = self._knowledge.norms(PlaceType.OTHER, PlaceNormSource.NOT_FOUND, event.venue)
            return norms, []
        norms = self._knowledge.norms(found.info.place_type, PlaceNormSource.MATCHED, event.venue)
        return norms, [STALE_PLACE_LABEL] if found.stale else []

    async def _plan(self, event: ConfirmedEvent, log: dict[str, object]) -> OccasionPlan:
        assert event.event_date is not None
        day = event.event_date
        self._context.require_ai_allowed()
        wardrobe = self._context.wardrobe()
        profile = wardrobe.profile
        location = await self._context.location(event.city, profile)
        weather = await self._context.day_weather(location, day, profile)
        guidance = get_dress_code_guidance(self._knowledge, event.guide_type)
        norms, place_labels = await self._place_norms(event, weather)
        weather = DayWeather(
            weather.location, weather.weather, weather.needs, weather.labels + place_labels
        )
        facts = DayFacts(wardrobe.items, weather.weather, profile.sensitivity, wardrobe.disliked)
        checks = OccasionChecks(
            facts, guidance, worship_allowance=norms.worship_allowance if norms else False
        )
        instructions = [outerwear_rule(occasion_needs(checks).light_layer_allowed)]
        if guidance is None:
            instructions.append(NO_GUIDE_RULE)
        context = self._context.build(
            wardrobe,
            weather,
            guidance=guidance,
            place_norms=norms,
            setting=event.setting,
            instructions=instructions,
        )
        log["items_in_context"] = len(context.items)
        result = await self._engine.run(
            OCCASION, context, event_text(event), occasion_validator(checks)
        )
        log["retry_used"] = result.validation_retry_used
        output: OccasionOutput = result.output
        if guidance is None:
            assert output.guidance is not None  # the validator requires it
            guidance = low_confidence_guidance(output.guidance, event.dress_code)
        final = guidance

        def build(plan_id: int) -> OccasionPlan:
            return occasion_plan(
                plan_id, event, weather, final, norms, output, facts, wardrobe, self._gaps,
                self._clock, result.note if result.partial else None,
            )  # fmt: skip

        saved = self._plans.create_occasion(day, event.title, build)
        log["gaps"] = len(saved.gaps)
        return saved

    # ------------------------------------------------------------------ viewing

    def get(self, plan_id: int) -> OccasionPlan | UnreadablePlan | None:
        return self._plans.get_occasion(plan_id)

    def list(self) -> list[OccasionSummary]:
        return self._plans.list_occasions(self._clock.today())


def occasion_plan(
    plan_id: int,
    event: ConfirmedEvent,
    weather: DayWeather,
    guidance: DressCodeGuidance,
    norms: PlaceNorms | None,
    output: OccasionOutput,
    facts: DayFacts,
    wardrobe: Wardrobe,
    gaps: GapService,
    clock: Clock,
    partial_note: str | None,
) -> OccasionPlan:
    assert event.event_date is not None
    needs = DayNeeds(
        plan=PlanRef(kind=PlanKind.OCCASION, id=plan_id, label=event.title),
        day=event.event_date,
        weather=weather_need_kind(weather.needs),
        formality=guidance.level,
    )
    now = clock.now()
    return OccasionPlan(
        id=plan_id,
        event=event,
        location=weather.location,
        weather=weather.weather,
        weather_needs=weather.needs,
        labels=tuple(weather.labels),
        guidance=guidance,
        place_norms=norms,
        outfit=saved_outfit(output.outfit, facts, wardrobe.profile.unit, level=guidance.level),
        partial_note=partial_note,
        needs=needs,
        gaps=tuple(gaps.find([needs])),
        created_at=now,
        updated_at=now,
    )
