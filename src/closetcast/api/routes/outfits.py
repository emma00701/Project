"""``/api/outfits/daily``: today's and tomorrow's outfit as JSON (US-3.1 to US-3.6, US-8.2).

The day in the path is ``today``, ``tomorrow`` or the ISO date of one of them (A2). The
services check the privacy notice and AI configuration before any AI request.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from closetcast.api.deps import ContainerDep
from closetcast.container import AppContainer
from closetcast.domain.errors import FieldProblem, PlanNotFoundError, ValidationFailedError
from closetcast.domain.models import (
    DailyPlan,
    DailyRequest,
    DailyTarget,
    OptionalText100,
    OptionalText1000,
    OutfitRole,
    RefineRequest,
    UnreadablePlan,
    WornMark,
)

router = APIRouter(prefix="/api/outfits/daily")

DAY_PROBLEM = "Use today, tomorrow, or the date of one of them."


class DailyView(BaseModel):
    """A saved daily plan. ``unreadable`` replaces the plan when its content can't be read."""

    day: date
    plan: DailyPlan | None = None
    unreadable: bool = False
    worn_today: list[OutfitRole] = []


class DailyOptions(BaseModel):
    """Regenerate's form: the city and plans text, which may be changed (BR-RG1)."""

    model_config = ConfigDict(extra="forbid")

    city: OptionalText100 = None
    plans: OptionalText1000 = None


def target_for(container: AppContainer, day: str) -> DailyTarget:
    """``today``, ``tomorrow``, or one of their dates. Any other value is a validation error."""
    if day in (DailyTarget.TODAY, DailyTarget.TOMORROW):
        return DailyTarget(day)
    for target in DailyTarget:
        if day == container.daily.day_for(target).isoformat():
            return target
    raise ValidationFailedError(fields=[FieldProblem(field="day", problem=DAY_PROBLEM)])


def view(container: AppContainer, plan: DailyPlan) -> DailyView:
    worn = sorted(container.daily.worn_today(plan))
    return DailyView(day=plan.day, plan=plan, worn_today=worn)


@router.get("/{day}", response_model=DailyView)
def get_daily(day: str, container: ContainerDep) -> DailyView:
    """BR-DL6: the saved plan, with no AI or weather request."""
    target = target_for(container, day)
    saved = container.daily.get_saved(target)
    if isinstance(saved, UnreadablePlan):
        return DailyView(day=saved.day, unreadable=True)
    if saved is None:
        raise PlanNotFoundError()
    return view(container, saved)


@router.post("", response_model=DailyView)
async def get_outfit(data: DailyRequest, container: ContainerDep) -> DailyView:
    plan = await container.daily.recommend(data)
    return view(container, plan)


@router.post("/{day}/regenerate", response_model=DailyView)
async def regenerate(day: str, data: DailyOptions, container: ContainerDep) -> DailyView:
    target = target_for(container, day)
    request = DailyRequest(target=target, city=data.city, plans=data.plans)
    plan = await container.daily.regenerate(request)
    return view(container, plan)


@router.post("/{day}/refine", response_model=DailyView)
async def refine(day: str, data: RefineRequest, container: ContainerDep) -> DailyView:
    target = target_for(container, day)
    plan = await container.refinement.refine_daily(target, data)
    return view(container, plan)


@router.post("/{day}/worn", response_model=DailyView)
def mark_worn(day: str, data: WornMark, container: ContainerDep) -> DailyView:
    """BR-WO1: today's plan only."""
    if target_for(container, day) is not DailyTarget.TODAY:
        problem = FieldProblem(field="day", problem="Only today's outfit can be marked as worn.")
        raise ValidationFailedError(fields=[problem])
    plan = container.daily.mark_worn(data.role)
    return view(container, plan)
