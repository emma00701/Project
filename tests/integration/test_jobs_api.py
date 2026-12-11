"""GET /api/jobs/{id} (US-9.3)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from starlette.testclient import TestClient

from closetcast.domain.models import JobType


def test_status_of_a_queued_and_a_waiting_job(client: TestClient) -> None:
    jobs = client.app.state.container.jobs  # type: ignore[attr-defined]
    job = jobs.create(JobType.TAG_PHOTO, {"item_id": 1})
    response = client.get(f"/api/jobs/{job.id}")
    assert response.status_code == 200
    body = response.json()
    assert body["state"] == "queued" and body["display_status"] == "queued"
    assert "payload" not in body
    claimed = jobs.claim_next()
    clock = client.app.state.container.clock  # type: ignore[attr-defined]
    jobs.schedule_retry(claimed.id, "LLM_UNAVAILABLE", clock.now() + timedelta(seconds=15), 1)
    waiting = client.get(f"/api/jobs/{job.id}").json()
    assert waiting["display_status"] == "waiting for AI"
    assert waiting["last_error_code"] == "LLM_UNAVAILABLE"


def test_unknown_job(client: TestClient) -> None:
    response = client.get("/api/jobs/999")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "JOB_NOT_FOUND"


@pytest.mark.parametrize("job_id", ["abc", "0", "-1", "99999999999999999999999"])
def test_invalid_ids(client: TestClient, job_id: str) -> None:
    response = client.get(f"/api/jobs/{job_id}")
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "VALIDATION_ERROR"
