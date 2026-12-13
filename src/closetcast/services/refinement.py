"""Refinement of a saved daily or occasion plan (U3 BR-RF1 to BR-RF7; FR-8.2, FR-8.3).

Only the outfits change: date, city, plans text, event, weather, guidance and place
norms stay as saved, and no weather is fetched (BR-RF2). The revised plan replaces the
saved one with the same ID; on any failure the saved plan stays (BR-RF6). The feedback
is never stored. U4 adds ``refine_trip`` in the same way.
"""

from __future__ import annotations

from closetcast.agent.engine import AgentEngine
from closetcast.agent.prompts.daily import REFINE_DAILY
from closetcast.agent.prompts.occasion import REFINE_OCCASION
from closetcast.db.plans import PlanRepository
from closetcast.domain.clock import Clock
from closetcast.domain.errors import PlanNotFoundError
from closetcast.domain.models import (
    DailyPlan,
    DailyTarget,
    OccasionPlan,
    RefineRequest,
)
from closetcast.domain.outfit_checks import (
    DailyChecks,
    DayFacts,
    OccasionChecks,
    daily_validator,
    occasion_needs,
    occasion_validator,
)
from closetcast.services.daily import DAILY_RULES, DailyOutfitService, daily_plan
from closetcast.services.deadline import Deadline
from closetcast.services.gaps import GapService
from closetcast.services.occasion import event_text, occasion_plan, outerwear_rule
from closetcast.services.u3_context import DayWeather, U3Context, context_outfit
from closetcast.services.u3_logging import request_log

REFINE_RULE = "Apply the user's feedback to current_outfits. The feedback is in the user data."


class RefinementService:
    def __init__(
        self,
        context: U3Context,
        engine: AgentEngine,
        plans: PlanRepository,
        gaps: GapService,
        daily: DailyOutfitService,
        deadline: Deadline,
        clock: Clock,
    ) -> None:
        self._context = context
        self._engine = engine
        self._plans = plans
        self._gaps = gaps
        self._daily = daily
        self._deadline = deadline
        self._clock = clock

    async def refine_daily(self, target: DailyTarget, request: RefineRequest) -> DailyPlan:
        with request_log(REFINE_DAILY.name) as log:
            saved = self._plans.get_daily(self._daily.day_for(target))
            if not isinstance(saved, DailyPlan):
                raise PlanNotFoundError()
            return await self._deadline.run(
                self._refine_daily(saved, request, log), purpose=REFINE_DAILY.name
            )

    async def _refine_daily(
        self, saved: DailyPlan, request: RefineRequest, log: dict[str, object]
    ) -> DailyPlan:
        self._context.require_ai_allowed()
        wardrobe = self._context.wardrobe()
        weather = DayWeather(saved.location, saved.weather, saved.weather_needs, list(saved.labels))
        recently = self._context.recently_worn(saved.day)
        facts = DayFacts(
            wardrobe.items, saved.weather, wardrobe.profile.sensitivity, wardrobe.disliked
        )
        checks = DailyChecks(facts, recently_worn=recently)  # no must-differ rule (BR-RF3)
        current = [
            context_outfit("current primary", saved.primary.item_ids, saved.primary.explanation)
        ]
        if saved.alternative is not None:
            current.append(
                context_outfit(
                    "current alternative", saved.alternative.item_ids, saved.alternative.explanation
                )
            )
        context = self._context.build(
            wardrobe,
            weather,
            recently=recently,
            current=current,
            instructions=[DAILY_RULES, REFINE_RULE],
        )
        log["items_in_context"] = len(context.items)
        user_data = f"Feedback: {request.feedback}"
        if saved.plans:
            user_data = f"Plans for the day: {saved.plans}\n{user_data}"
        result = await self._engine.run(REFINE_DAILY, context, user_data, daily_validator(checks))
        log["retry_used"] = result.validation_retry_used

        def build(plan_id: int) -> DailyPlan:
            return daily_plan(
                plan_id, saved.day, saved.city_input, saved.plans, weather, result.output,
                facts, wardrobe, self._gaps, self._clock,
                result.note if result.partial else None,
            )  # fmt: skip

        revised = self._plans.save_daily(saved.day, build)
        log["gaps"] = len(revised.gaps)
        return revised

    async def refine_occasion(self, plan_id: int, request: RefineRequest) -> OccasionPlan:
        with request_log(REFINE_OCCASION.name) as log:
            saved = self._plans.get_occasion(plan_id)
            if not isinstance(saved, OccasionPlan):
                raise PlanNotFoundError()
            return await self._deadline.run(
                self._refine_occasion(saved, request, log), purpose=REFINE_OCCASION.name
            )

    async def _refine_occasion(
        self, saved: OccasionPlan, request: RefineRequest, log: dict[str, object]
    ) -> OccasionPlan:
        self._context.require_ai_allowed()
        wardrobe = self._context.wardrobe()
        weather = DayWeather(saved.location, saved.weather, saved.weather_needs, list(saved.labels))
        facts = DayFacts(
            wardrobe.items, saved.weather, wardrobe.profile.sensitivity, wardrobe.disliked
        )
        norms = saved.place_norms
        checks = OccasionChecks(
            facts,
            saved.guidance,
            worship_allowance=norms.worship_allowance if norms else False,
            refine=True,
        )
        context = self._context.build(
            wardrobe,
            weather,
            current=[
                context_outfit("current outfit", saved.outfit.item_ids, saved.outfit.explanation)
            ],
            guidance=saved.guidance,
            place_norms=norms,
            setting=saved.event.setting,
            instructions=[outerwear_rule(occasion_needs(checks).light_layer_allowed), REFINE_RULE],
        )
        log["items_in_context"] = len(context.items)
        user_data = f"{event_text(saved.event)}\nFeedback: {request.feedback}"
        result = await self._engine.run(
            REFINE_OCCASION, context, user_data, occasion_validator(checks)
        )
        log["retry_used"] = result.validation_retry_used

        def build(plan_id: int) -> OccasionPlan:
            return occasion_plan(
                plan_id, saved.event, weather, saved.guidance, norms, result.output, facts,
                wardrobe, self._gaps, self._clock, result.note if result.partial else None,
            )  # fmt: skip

        revised = self._plans.replace_occasion(saved.id, build)
        log["gaps"] = len(revised.gaps)
        return revised
