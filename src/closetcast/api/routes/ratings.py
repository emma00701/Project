"""``/api/ratings``: rate an outfit (US-2.2)."""

from __future__ import annotations

from fastapi import APIRouter

from closetcast.api.deps import ContainerDep
from closetcast.domain.models import Rating, RatingInput

router = APIRouter(prefix="/api/ratings")


@router.post("", response_model=Rating)
def rate_outfit(data: RatingInput, container: ContainerDep) -> Rating:
    return container.profile.rate(data)
