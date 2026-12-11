"""Scripted job handlers for runner tests."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict

from closetcast.domain.errors import ClosetCastError
from closetcast.domain.models import Job, JobType
from closetcast.jobs.runner import Progress

LIMITS = {JobType.TAG_PHOTO: 3, JobType.PLAN_TRIP: 1}


class DemoPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcomes: list[str] = []  # per attempt: "ok", an error code, or "crash"
    delay_s: float = 0.0


@dataclass
class Recorder:
    invocations: dict[int, int] = field(default_factory=lambda: defaultdict(int))
    active: dict[JobType, int] = field(default_factory=lambda: defaultdict(int))
    max_active: dict[JobType, int] = field(default_factory=lambda: defaultdict(int))

    async def handler(self, job: Job, payload: DemoPayload, progress: Progress) -> str | None:
        attempt = self.invocations[job.id]
        self.invocations[job.id] += 1
        self.active[job.type] += 1
        self.max_active[job.type] = max(self.max_active[job.type], self.active[job.type])
        try:
            progress(50)
            await asyncio.sleep(payload.delay_s)
            outcome = payload.outcomes[attempt] if attempt < len(payload.outcomes) else "ok"
            if outcome == "ok":
                return f"result:{job.id}"
            if outcome == "crash":
                raise RuntimeError("boom")
            raise ClosetCastError(code=outcome)
        finally:
            self.active[job.type] -= 1
