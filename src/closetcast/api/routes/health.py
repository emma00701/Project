"""``GET /health`` (BR-H)."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from closetcast.api.deps import ContainerDep
from closetcast.services.health import HealthService

router = APIRouter()


@router.get("/health", response_model=None)
def health(container: ContainerDep) -> JSONResponse:
    status = container.health.check()
    return JSONResponse(status.model_dump(), status_code=HealthService.http_status(status))
