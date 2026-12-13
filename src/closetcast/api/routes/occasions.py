"""``/api/occasions``: event parsing, occasion plans and refinement as JSON.

US-4.1, US-4.2, US-4.4, US-5.5, US-8.2. Viewing and listing make no AI request (BR-OC6).
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from closetcast.api.deps import ContainerDep
from closetcast.domain.errors import PlanNotFoundError
from closetcast.domain.models import (
    ConfirmedEvent,
    DressCodeGuidance,
    EventInput,
    OccasionPlan,
    OccasionSummary,
    ParsedEvent,
    RefineRequest,
    UnreadablePlan,
)

router = APIRouter(prefix="/api/occasions")


class EventReviewOut(BaseModel):
    """Step 1's result: the fields to confirm, with highlights and the curated guidance."""

    event: ParsedEvent
    date_missing: bool
    date_past: bool
    home_city: str | None
    guidance: DressCodeGuidance | None


class OccasionView(BaseModel):
    """A saved occasion plan. ``unreadable`` replaces the plan when its content can't be read."""

    id: int
    plan: OccasionPlan | None = None
    unreadable: bool = False


@router.post("/parse", response_model=EventReviewOut)
async def parse_event(data: EventInput, container: ContainerDep) -> EventReviewOut:
    """BR-EV1, BR-EV2, BR-EV7: saves nothing."""
    review = await container.occasions.parse(data.description)
    return EventReviewOut(
        event=review.event,
        date_missing=review.date_missing,
        date_past=review.date_past,
        home_city=review.home_city,
        guidance=container.occasions.guidance_preview(review.event.guide_type),
    )


@router.get("", response_model=list[OccasionSummary])
def list_occasions(container: ContainerDep) -> list[OccasionSummary]:
    return container.occasions.list()


@router.post("", response_model=OccasionView, status_code=201)
async def plan_occasion(data: ConfirmedEvent, container: ContainerDep) -> OccasionView:
    plan = await container.occasions.plan(data)
    return OccasionView(id=plan.id, plan=plan)


@router.get("/{plan_id}", response_model=OccasionView)
def get_occasion(plan_id: int, container: ContainerDep) -> OccasionView:
    saved = container.occasions.get(plan_id)
    if isinstance(saved, UnreadablePlan):
        return OccasionView(id=saved.id, unreadable=True)
    if saved is None:
        raise PlanNotFoundError()
    return OccasionView(id=saved.id, plan=saved)


@router.post("/{plan_id}/refine", response_model=OccasionView)
async def refine_occasion(
    plan_id: int, data: RefineRequest, container: ContainerDep
) -> OccasionView:
    plan = await container.refinement.refine_occasion(plan_id, data)
    return OccasionView(id=plan.id, plan=plan)
