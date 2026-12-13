"""Daily outfit: today or tomorrow, Regenerate and "I wore this" (U3 BR-DL, BR-RG, BR-WO).

Standard planning pattern: gates, context in code, one agent turn with no tools and at
most one validation retry, gaps, then one save. Any failure before the save leaves the
saved plan as it was (BR-RG5).
"""

from __future__ import annotations

from datetime import date, timedelta

from closetcast.agent.engine import AgentEngine
from closetcast.agent.prompts.daily import DAILY
from closetcast.db.plans import DAILY_LABEL, PlanRepository
from closetcast.db.worn_log import WornLog
from closetcast.domain.clock import Clock
from closetcast.domain.errors import PlanNotFoundError
from closetcast.domain.models import (
    DailyOutput,
    DailyPlan,
    DailyRequest,
    DailyTarget,
    DayNeeds,
    OutfitRole,
    PlanKind,
    PlanRef,
    UnreadablePlan,
)
from closetcast.domain.outfit_checks import (
    DailyChecks,
    DayFacts,
    daily_validator,
    saved_outfit,
    weather_need_kind,
)
from closetcast.services.deadline import Deadline
from closetcast.services.gaps import GapService
from closetcast.services.profile import ProfileService
from closetcast.services.u3_context import DayWeather, U3Context, Wardrobe, context_outfit
from closetcast.services.u3_logging import request_log

DAILY_RULES = (
    "Daily outfit: add outerwear only when weather_needs.outerwear_required is true. "
    "There is no dress code, so no light layer is allowed otherwise."
)
REGENERATE_RULE = (
    "previous_outfits holds the saved suggestion. The user wants something different: "
    "the new primary must not use exactly the same items as the previous primary."
)


def daily_plan(
    plan_id: int,
    day: date,
    request_city: str | None,
    request_plans: str | None,
    weather: DayWeather,
    output: DailyOutput,
    facts: DayFacts,
    wardrobe: Wardrobe,
    gaps: GapService,
    clock: Clock,
    partial_note: str | None,
) -> DailyPlan:
    """The plan to save once its ID is known: needs and gaps name it."""
    unit = wardrobe.profile.unit
    needs = DayNeeds(
        plan=PlanRef(kind=PlanKind.DAILY, id=plan_id, label=DAILY_LABEL),
        day=day,
        weather=weather_need_kind(weather.needs),
    )
    alternative = output.alternative
    now = clock.now()
    return DailyPlan(
        id=plan_id,
        day=day,
        location=weather.location,
        city_input=request_city,
        plans=request_plans,
        weather=weather.weather,
        weather_needs=weather.needs,
        labels=tuple(weather.labels),
        primary=saved_outfit(output.primary, facts, unit),
        alternative=saved_outfit(alternative, facts, unit) if alternative else None,
        no_alternative_reason=output.no_alternative_reason,
        partial_note=partial_note,
        needs=needs,
        gaps=tuple(gaps.find([needs])),
        created_at=now,
        updated_at=now,
    )


class DailyOutfitService:
    def __init__(
        self,
        context: U3Context,
        engine: AgentEngine,
        plans: PlanRepository,
        gaps: GapService,
        profile: ProfileService,
        worn: WornLog,
        deadline: Deadline,
        clock: Clock,
    ) -> None:
        self._context = context
        self._engine = engine
        self._plans = plans
        self._gaps = gaps
        self._profile = profile
        self._worn = worn
        self._deadline = deadline
        self._clock = clock

    def day_for(self, target: DailyTarget) -> date:
        """BR-DL1: one date source, U1's ``Clock.today()``."""
        today = self._clock.today()
        return today if target is DailyTarget.TODAY else today + timedelta(days=1)

    def get_saved(self, target: DailyTarget) -> DailyPlan | UnreadablePlan | None:
        """BR-DL6: no AI request and no weather request."""
        return self._plans.get_daily(self.day_for(target))

    def _readable(self, target: DailyTarget) -> DailyPlan:
        saved = self.get_saved(target)
        if not isinstance(saved, DailyPlan):
            raise PlanNotFoundError()
        return saved

    async def recommend(self, request: DailyRequest) -> DailyPlan:
        with request_log(DAILY.name) as log:
            return await self._deadline.run(self._plan(request, None, log), purpose=DAILY.name)

    async def regenerate(self, request: DailyRequest) -> DailyPlan:
        """BR-RG1 to BR-RG6: needs a saved plan; the new primary must differ."""
        with request_log("regenerate") as log:
            previous = self._readable(request.target)
            return await self._deadline.run(self._plan(request, previous, log), purpose=DAILY.name)

    async def _plan(
        self, request: DailyRequest, previous: DailyPlan | None, log: dict[str, object]
    ) -> DailyPlan:
        day = self.day_for(request.target)
        self._context.require_ai_allowed()
        wardrobe = self._context.wardrobe()
        profile = wardrobe.profile
        location = await self._context.location(request.city, profile)
        weather = await self._context.day_weather(location, day, profile)
        recently = self._context.recently_worn(day)
        facts = DayFacts(wardrobe.items, weather.weather, profile.sensitivity, wardrobe.disliked)
        checks = DailyChecks(
            facts,
            recently_worn=recently,
            previous_primary=frozenset(previous.primary.item_ids) if previous else None,
        )
        previous_outfits = []
        instructions = [DAILY_RULES]
        if previous is not None:
            previous_outfits.append(context_outfit("previous primary", previous.primary.item_ids))
            if previous.alternative is not None:
                previous_outfits.append(
                    context_outfit("previous alternative", previous.alternative.item_ids)
                )
            instructions.append(REGENERATE_RULE)
        context = self._context.build(
            wardrobe,
            weather,
            recently=recently,
            previous=previous_outfits,
            instructions=instructions,
        )
        log["items_in_context"] = len(context.items)
        result = await self._engine.run(
            DAILY, context, request.plans or "", daily_validator(checks)
        )
        log["retry_used"] = result.validation_retry_used
        note = result.note if result.partial else None

        def build(plan_id: int) -> DailyPlan:
            return daily_plan(
                plan_id,
                day,
                request.city,
                request.plans,
                weather,
                result.output,
                facts,
                wardrobe,
                self._gaps,
                self._clock,
                note,
            )

        saved = self._plans.save_daily(day, build)
        log["gaps"] = len(saved.gaps)
        return saved

    # ------------------------------------------------------------------ worn

    def mark_worn(self, role: OutfitRole) -> DailyPlan:
        """BR-WO1 to BR-WO5: today's plan only; not an AI action."""
        with request_log("mark_worn"):
            plan = self._readable(DailyTarget.TODAY)
            outfit = plan.outfit(role)
            if outfit is None:
                raise PlanNotFoundError()
            self._profile.mark_worn(plan.day, list(outfit.item_ids))
            return plan

    def worn_today(self, plan: DailyPlan) -> set[OutfitRole]:
        """BR-WO4: outfits whose items are all logged for today."""
        today = self._clock.today()
        if plan.day != today:
            return set()
        logged = {item_id for _, item_id in self._worn.entries(today, today)}
        return {
            role
            for role in OutfitRole
            if (outfit := plan.outfit(role)) is not None and set(outfit.item_ids) <= logged
        }
