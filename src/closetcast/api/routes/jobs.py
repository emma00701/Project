"""``GET /api/jobs/{id}``: job status for polling (US-9.3)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path

from closetcast.api.deps import ContainerDep
from closetcast.domain.errors import JobNotFoundError
from closetcast.domain.models import JobStatus

router = APIRouter(prefix="/api")


@router.get("/jobs/{job_id}", response_model=JobStatus)
def job_status(job_id: Annotated[int, Path(gt=0, le=2**62)], container: ContainerDep) -> JobStatus:
    job = container.jobs.get(job_id)
    if job is None:
        raise JobNotFoundError()
    return JobStatus.from_job(job)
