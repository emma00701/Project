"""JSON routes of U2: success, every error code, Origin, size limit, privacy (Step 12)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx2
import pytest
from starlette.testclient import TestClient

from closetcast.domain.errors import LLMOutputInvalidError
from tests.fakes.llm import FakeLLMClient
from tests.fakes.plans import FakePlans, rainy_days
from tests.integration.support import build_client
from tests.integration.u2_support import (
    CLOTHING,
    CODE,
    HDR,
    NOT_CLOTHING,
    TAGS,
    container_of,
    detail,
    finish_jobs,
    upload,
    use_fake_cities,
)
from tests.support.app import FAKE_KEY
from tests.support.closet import make_tags
from tests.support.fixed import FixedClock
from tests.support.images import picture

PHOTOS = "/api/closet/photos"


@pytest.fixture
def llm() -> FakeLLMClient:
    return FakeLLMClient()


@pytest.fixture
def ai(tmp_path: Path, llm: FakeLLMClient) -> Iterator[TestClient]:
    with build_client(tmp_path, llm=llm, openai_api_key=FAKE_KEY) as client:
        container_of(client).privacy.acknowledge()
        yield client


# ------------------------------------------------------------------ items


def test_item_life_cycle(client: TestClient) -> None:
    created = client.post("/api/closet", json=TAGS, headers=HDR)
    assert created.status_code == 201
    item = created.json()
    assert item["description"] == "navy solid rain jacket"
    assert item["image_url"] is None and "photo_ref" not in item
    url = f"/api/closet/{item['id']}"
    assert client.get(url).json() == item
    changed = client.put(url, json=TAGS | {"primary_color": "olive"}, headers=HDR)
    assert changed.json()["description"] == "olive solid rain jacket"
    assert client.post(f"{url}/confirm", headers=HDR).json()["reviewed"] is True
    assert client.delete(url, headers=HDR).status_code == 204
    for response in (
        client.get(url),
        client.put(url, json=TAGS, headers=HDR),
        client.post(f"{url}/confirm", headers=HDR),
        client.delete(url, headers=HDR),
    ):
        assert (response.status_code, detail(response)["code"]) == (404, "ITEM_NOT_FOUND")


def test_invalid_tags(client: TestClient) -> None:
    bad = TAGS | {"formality": 7, "category": None, "brand": "SECRET"}
    response = client.post("/api/closet", json=bad, headers=HDR)
    assert (response.status_code, detail(response)["code"]) == (422, "VALIDATION_ERROR")
    assert {f["field"] for f in detail(response)["fields"]} == {
        "formality",
        "category",
        "unknown field",
    }
    assert "SECRET" not in response.text
    assert client.get("/api/closet").json()["total"] == 0


def test_filters_and_pages(client: TestClient) -> None:
    closet = container_of(client).closet
    for n in range(65):
        closet.add_manual(make_tags(category="top" if n % 2 else "shoes"))
    first = client.get("/api/closet").json()
    assert (first["total"], first["pages"], len(first["items"])) == (65, 2, 60)
    query: dict[str, Any] = {"categories": ["top", "dress"], "rain_suitable": "true", "page": 9}
    tops = client.get("/api/closet", params=query).json()
    assert (tops["total"], tops["page"]) == (32, 1)
    wrong: list[dict[str, Any]] = [
        {"categories": "hat"},
        {"formality_min": 4, "formality_max": 2},
        {"page": 0},
    ]
    for params in wrong:
        response = client.get("/api/closet", params=params)
        assert (response.status_code, detail(response)["code"]) == (422, "VALIDATION_ERROR")


# ------------------------------------------------------------------ photos


def test_upload_tag_and_serve(ai: TestClient, llm: FakeLLMClient) -> None:
    llm.structured_script += [CLOTHING]
    response = upload(ai, picture(), b"not a photo", path=PHOTOS)
    assert response.status_code == 200
    body = response.json()
    assert len(body["accepted"]) == 1
    assert body["rejected"] == [{"position": 2, "file_name": "photo2.jpg", "code": "INVALID_IMAGE"}]
    finish_jobs(ai)
    status = ai.get(f"/api/closet/batches/{CODE}").json()
    assert status["finished"] and status["tiles"][0]["item_description"]
    (item,) = ai.get("/api/closet").json()["items"]
    assert item["reviewed"] is False and item["source"] == "photo"
    for path in (item["image_url"], f"/closet/photos/{body['accepted'][0]}/image"):
        image = ai.get(path)
        assert image.status_code == 200
        assert image.headers["content-type"] == "image/jpeg"
        assert image.headers["cache-control"] == "private, max-age=3600"
        assert image.headers["x-content-type-options"] == "nosniff"
        assert image.content.startswith(b"\xff\xd8")
    assert upload(ai, picture(), path=PHOTOS).json()["repeated"] is True
    ai.delete(f"/api/closet/{item['id']}", headers=HDR)
    assert ai.get(item["image_url"]).status_code == 404


def test_upload_errors(ai: TestClient) -> None:
    cases: list[tuple[httpx2.Response, int, str]] = [
        (upload(ai, *[picture()] * 21, path=PHOTOS), 400, "BATCH_TOO_LARGE"),
        (upload(ai, b"", path=PHOTOS, code="nope"), 422, "VALIDATION_ERROR"),
        (ai.post(PHOTOS, data={"upload_code": CODE}, headers=HDR), 422, "VALIDATION_ERROR"),
        (ai.post(PHOTOS, json={"photos": 1}, headers=HDR), 422, "VALIDATION_ERROR"),
        (
            ai.post(
                PHOTOS,
                content=b"garbage",
                headers=HDR | {"Content-Type": "multipart/form-data; boundary=x"},
            ),
            422,
            "VALIDATION_ERROR",
        ),
    ]
    for response, status, code in cases:
        assert (response.status_code, detail(response)["code"]) == (status, code)
    assert container_of(ai).closet.open_batches() == []


def test_privacy_then_configuration(tmp_path: Path) -> None:
    with build_client(tmp_path) as client:
        response = upload(client, path=PHOTOS)
        assert (response.status_code, detail(response)["code"]) == (409, "PRIVACY_NOTICE_REQUIRED")
        container_of(client).privacy.acknowledge()
        response = upload(client, path=PHOTOS)
        assert (response.status_code, detail(response)["code"]) == (502, "LLM_NOT_CONFIGURED")
        assert not (tmp_path / "photos").exists()


def test_retry_and_dismiss(ai: TestClient, llm: FakeLLMClient) -> None:
    llm.structured_script += [LLMOutputInvalidError(), LLMOutputInvalidError()]
    (photo,) = upload(ai, path=PHOTOS).json()["accepted"]
    finish_jobs(ai)
    (tile,) = ai.get(f"/api/closet/batches/{CODE}").json()["tiles"]
    assert (tile["error_code"], tile["can_retry"]) == ("TAGGING_FAILED", True)
    llm.structured_script += [NOT_CLOTHING]
    assert ai.post(f"/api/closet/photos/{photo}/retry", headers=HDR).status_code == 200
    finish_jobs(ai)
    dismissed = ai.post(f"/api/closet/photos/{photo}/dismiss", headers=HDR)
    assert dismissed.json()["tiles"] == []
    for path in (f"/api/closet/photos/{photo}/retry", "/api/closet/photos/99/dismiss"):
        response = ai.post(path, headers=HDR)
        assert (response.status_code, detail(response)["code"]) == (404, "PHOTO_NOT_FOUND")
    assert detail(ai.get("/api/closet/batches/none"))["code"] == "PHOTO_NOT_FOUND"


def test_only_upload_routes_accept_large_bodies(ai: TestClient) -> None:
    limits = container_of(ai).body_limits
    large = {path for (method, path), n in limits.routes.items() if n > 200_000_000}
    assert large == {"/closet/photos", "/api/closet/photos"}
    too_big = ai.post("/api/closet", content=b"x" * (1024 * 1024 + 1), headers=HDR)
    assert (too_big.status_code, detail(too_big)["code"]) == (413, "BODY_TOO_LARGE")


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/api/closet"),
        ("PUT", "/api/closet/1"),
        ("DELETE", "/api/closet/1"),
        ("POST", "/api/closet/1/confirm"),
        ("POST", "/api/closet/photos"),
        ("POST", "/api/closet/photos/1/retry"),
        ("POST", "/api/closet/photos/1/dismiss"),
        ("PUT", "/api/profile"),
        ("POST", "/api/ratings"),
        ("POST", "/closet/photos"),
        ("POST", "/closet/new"),
        ("POST", "/closet/1"),
        ("POST", "/closet/1/confirm"),
        ("POST", "/closet/1/delete"),
        ("POST", "/closet/photos/1/retry"),
        ("POST", "/closet/photos/1/dismiss"),
        ("POST", "/profile"),
        ("POST", "/ratings"),
    ],
)
def test_changes_from_another_site_are_refused(client: TestClient, method: str, path: str) -> None:
    for headers in ({}, {"Origin": "https://example.com"}):
        assert client.request(method, path, headers=headers).status_code == 403


# ------------------------------------------------------------------ profile, ratings, gaps


def test_profile(client: TestClient) -> None:
    cities = use_fake_cities(client)
    assert client.get("/api/profile").json()["home_city"] is None
    data = {"home_city": "Ithaca", "styles": ["casual"], "comfort_rules": "no heels"}
    saved = client.put("/api/profile", json=data, headers=HDR).json()
    assert saved["city_checked"] and saved["profile"]["home_city"]["region"] == "New York"
    response = client.put("/api/profile", json=data | {"home_city": "Nowhere"}, headers=HDR)
    assert (response.status_code, detail(response)["code"]) == (422, "CITY_NOT_FOUND")
    cities.down = True
    response = client.put("/api/profile", json=data | {"home_city": "Boston"}, headers=HDR)
    assert response.status_code == 200 and response.json()["city_checked"] is False
    response = client.put("/api/profile", json=data | {"comfort_rules": "x" * 501}, headers=HDR)
    assert detail(response)["fields"][0]["field"] == "comfort_rules"


def test_ratings(client: TestClient) -> None:
    ids = [client.post("/api/closet", json=TAGS, headers=HDR).json()["id"] for _ in range(2)]
    data = {"item_ids": ids, "value": "down", "comment": "too formal for class"}
    saved = client.post("/api/ratings", json=data, headers=HDR)
    assert saved.status_code == 200 and saved.json()["outfit_key"] == ids
    wrong: list[dict[str, Any]] = [
        {"item_ids": [99]},
        {"comment": "x" * 2001},
        {"value": "meh"},
        {"item_ids": []},
    ]
    for bad in wrong:
        response = client.post("/api/ratings", json=data | bad, headers=HDR)
        assert (response.status_code, detail(response)["code"]) == (422, "VALIDATION_ERROR")


def test_gaps(client: TestClient) -> None:
    assert client.get("/api/gaps").json() == {"has_plans": False, "suggestions": []}
    plans = container_of(client).plans
    plans.add_needs(FakePlans(needs=rainy_days([FixedClock().today()])))
    body = client.get("/api/gaps").json()
    assert body["has_plans"] and "Rain jacket" in {s["title"] for s in body["suggestions"]}
