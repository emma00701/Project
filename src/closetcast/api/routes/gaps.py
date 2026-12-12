"""``/api/gaps``: what is worth buying for upcoming plans (US-7.2). No AI is used."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from closetcast.api.deps import ContainerDep
from closetcast.domain.models import GapSuggestion

router = APIRouter(prefix="/api/gaps")


class GapsOut(BaseModel):
    has_plans: bool
    suggestions: list[GapSuggestion]


@router.get("", response_model=GapsOut)
def list_gaps(container: ContainerDep) -> GapsOut:
    report = container.gaps.upcoming()
    return GapsOut(has_plans=report.has_plans, suggestions=report.suggestions)
