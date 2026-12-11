"""GET /health (BR-H)."""

from __future__ import annotations

from starlette.testclient import TestClient


def test_ok_without_key(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "database": "ok",
        "llm_configured": False,
        "job_runner": "running",
        "queued_jobs": 0,
    }


def test_degraded_when_runner_stopped(client: TestClient) -> None:
    container = client.app.state.container  # type: ignore[attr-defined]
    client.portal.call(container.runner.stop)  # type: ignore[union-attr]
    response = client.get("/health")
    assert response.status_code == 503 and response.json()["job_runner"] == "stopped"
