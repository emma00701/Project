"""Error mapping: JSON vs. HTMX partial vs. page (nfr-design-patterns 1.4; BR-E)."""

from __future__ import annotations

from starlette.testclient import TestClient

from closetcast.domain.errors import CATALOG
from tests.integration.support import LOCAL

HDR = {"Origin": LOCAL}


def test_validation_error_names_fields_without_values(client: TestClient) -> None:
    response = client.post(
        "/api/test/echo", json={"name": "SECRETVALUE" * 3, "count": "MARKER"}, headers=HDR
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "VALIDATION_ERROR"
    assert {f["field"] for f in detail["fields"]} == {"name", "count"}
    assert "SECRETVALUE" not in response.text and "MARKER" not in response.text


def test_malformed_json_is_a_validation_error(client: TestClient) -> None:
    response = client.post(
        "/api/test/echo",
        content=b'{"name": "LEAKME',
        headers={**HDR, "content-type": "application/json"},
    )
    assert response.status_code == 422
    assert "LEAKME" not in response.text


def test_extra_fields_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/test/echo", json={"name": "a", "count": 1, "admin": True}, headers=HDR
    )
    assert response.status_code == 422
    assert response.json()["detail"]["fields"][0]["field"] == "unknown field"
    assert "admin" not in response.text


def test_internal_error_json_with_request_id(client: TestClient) -> None:
    response = client.get("/api/test/boom")
    detail = response.json()["detail"]
    assert response.status_code == 500 and detail["code"] == "INTERNAL_ERROR"
    assert detail["message"] == "Something went wrong. Try again."
    assert detail["request_id"] == response.headers["x-request-id"]
    assert "secret internal detail" not in response.text and "Traceback" not in response.text


def test_internal_error_page_shows_request_id(client: TestClient) -> None:
    response = client.get("/test/boom")
    assert response.status_code == 500
    assert response.headers["content-type"].startswith("text/html")
    assert response.headers["x-request-id"] in response.text
    assert "secret internal detail" not in response.text


def test_htmx_request_gets_alert_partial(client: TestClient) -> None:
    response = client.get("/test/city", headers={"HX-Request": "true"})
    assert response.status_code == CATALOG["CITY_NOT_FOUND"].status
    assert response.headers["hx-retarget"] == "#alerts"
    assert 'role="alert"' in response.text and "<html" not in response.text


def test_page_request_gets_full_page(client: TestClient) -> None:
    response = client.get("/test/city")
    assert response.status_code == CATALOG["CITY_NOT_FOUND"].status
    assert "<html" in response.text
    assert 'role="alert"' in response.text


def test_unknown_routes(client: TestClient) -> None:
    api = client.get("/api/nothing")
    assert api.status_code == 404 and api.json()["detail"]["code"] == "NOT_FOUND"
    method = client.delete("/health", headers=HDR)
    assert method.json()["detail"]["code"] == "NOT_FOUND"
