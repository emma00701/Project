"""JSON routes of U3: success, every error code, Origin, size limit, privacy, limits (Step 14)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlmodel import select
from starlette.testclient import TestClient

from closetcast.db.tables import DailyPlanRow
from closetcast.domain.errors import LLMOutputInvalidError
from closetcast.domain.models import (
    DailyOutput,
    EventSetting,
    GuideType,
    OccasionOutput,
    OutfitChoice,
    ParsedEvent,
)
from tests.fakes.llm import FakeLLMClient, final
from tests.integration.u2_support import HDR, container_of, detail
from tests.integration.u3_support import build_u3_client
from tests.support.fixed import FixedClock
from tests.support.u3_app import IDS, U3Network, seed_u3

TODAY = FixedClock().today()
TOMORROW = TODAY + timedelta(days=1)
DAILY = "/api/outfits/daily"
SECRET = "SECRETUSERTEXT"


def choice(*names: str) -> OutfitChoice:
    return OutfitChoice(item_ids=[IDS[n] for n in names], explanation="Mild.", exceptions=[])


EVERYDAY = DailyOutput(
    primary=choice("tee", "jeans", "sneakers"), alternative=choice("shirt", "chinos", "loafers")
)
OTHER = DailyOutput(
    primary=choice("shirt", "jeans2", "loafers"), alternative=choice("tee", "chinos", "sneakers")
)
SMART = OccasionOutput(outfit=choice("shirt", "chinos", "loafers"))
EVENT: dict[str, Any] = {
    "description": f"{SECRET}: dinner with the team",
    "title": "Team dinner",
    "event_date": (TODAY + timedelta(days=5)).isoformat(),
    "guide_type": "smart_casual",
    "setting": "indoor",
}


@pytest.fixture
def llm() -> FakeLLMClient:
    return FakeLLMClient()


@pytest.fixture
def app(tmp_path: Path, llm: FakeLLMClient) -> Iterator[TestClient]:
    with build_u3_client(tmp_path, llm=llm) as client:
        yield client


def ai_turns(llm: FakeLLMClient) -> int:
    return len(llm.turns) + len(llm.structured_calls)


# ------------------------------------------------------------------------------ daily


def test_daily_life_cycle(app: TestClient, llm: FakeLLMClient) -> None:
    llm.script += [final(EVERYDAY)]
    created = app.post(DAILY, json={"target": "today", "plans": "Lab all day"}, headers=HDR)
    assert created.status_code == 200
    body = created.json()
    assert body["day"] == TODAY.isoformat() and body["worn_today"] == []
    assert body["plan"]["primary"]["item_ids"] == [IDS["tee"], IDS["jeans"], IDS["sneakers"]]
    for day in ("today", TODAY.isoformat()):
        assert app.get(f"{DAILY}/{day}").json() == body
    assert ai_turns(llm) == 1

    llm.script += [final(OTHER)]
    regenerated = app.post(f"{DAILY}/today/regenerate", json={}, headers=HDR).json()
    assert regenerated["plan"]["id"] == body["plan"]["id"]
    assert regenerated["plan"]["primary"]["item_ids"] != body["plan"]["primary"]["item_ids"]

    llm.script += [final(EVERYDAY)]
    refined = app.post(f"{DAILY}/today/refine", json={"feedback": "Comfier"}, headers=HDR)
    assert refined.status_code == 200

    worn = app.post(f"{DAILY}/today/worn", json={"role": "primary"}, headers=HDR).json()
    assert worn["worn_today"] == ["primary"]


def test_daily_errors(app: TestClient, llm: FakeLLMClient) -> None:
    cases: list[tuple[str, str, dict[str, Any], int, str]] = [
        ("GET", f"{DAILY}/tomorrow", {}, 404, "PLAN_NOT_FOUND"),
        ("GET", f"{DAILY}/2020-01-01", {}, 422, "VALIDATION_ERROR"),
        ("GET", f"{DAILY}/yesterday", {}, 422, "VALIDATION_ERROR"),
        ("POST", f"{DAILY}/today/regenerate", {}, 404, "PLAN_NOT_FOUND"),
        ("POST", f"{DAILY}/today/refine", {"feedback": "x"}, 404, "PLAN_NOT_FOUND"),
        ("POST", f"{DAILY}/today/worn", {"role": "primary"}, 404, "PLAN_NOT_FOUND"),
        ("POST", f"{DAILY}/tomorrow/worn", {"role": "primary"}, 422, "VALIDATION_ERROR"),
        ("POST", DAILY, {"target": "next week"}, 422, "VALIDATION_ERROR"),
        ("POST", DAILY, {"target": "today", "city": "Atlantis"}, 422, "CITY_NOT_FOUND"),
        ("POST", DAILY, {"target": "today", "plans": SECRET * 100}, 422, "VALIDATION_ERROR"),
        ("POST", f"{DAILY}/today/refine", {"feedback": SECRET * 200}, 422, "VALIDATION_ERROR"),
    ]
    for method, path, body, status, code in cases:
        response = app.request(method, path, json=body if method == "POST" else None, headers=HDR)
        assert (response.status_code, detail(response)["code"]) == (status, code), path
        assert SECRET not in response.text and "Atlantis" not in response.text
    assert ai_turns(llm) == 0


def test_an_unusable_answer_is_an_error_without_user_text(
    app: TestClient, llm: FakeLLMClient
) -> None:
    bad = DailyOutput(primary=choice("tee"), no_alternative_reason=SECRET)
    llm.script += [final(bad), final(bad)]
    response = app.post(DAILY, json={"target": "today", "plans": SECRET}, headers=HDR)
    assert (response.status_code, detail(response)["code"]) == (502, "LLM_OUTPUT_INVALID")
    assert SECRET not in response.text
    assert app.get(f"{DAILY}/today").status_code == 404


def test_an_unreadable_plan_is_reported_not_shown(app: TestClient, llm: FakeLLMClient) -> None:
    llm.script += [final(EVERYDAY)]
    app.post(DAILY, json={"target": "today"}, headers=HDR)
    with container_of(app).db.session_scope() as session:
        row = session.exec(select(DailyPlanRow)).one()
        row.format_version += 1
        session.add(row)
    body = app.get(f"{DAILY}/today").json()
    assert body == {"day": TODAY.isoformat(), "plan": None, "unreadable": True, "worn_today": []}


@pytest.mark.parametrize(
    ("seed", "key", "code", "status"),
    [
        ({"accept_notice": False}, "sk-test", "PRIVACY_NOTICE_REQUIRED", 409),
        ({}, None, "LLM_NOT_CONFIGURED", 502),
        ({"profile": False}, "sk-test", "PROFILE_MISSING", 409),
        ({"closet": []}, "sk-test", "CLOSET_EMPTY", 409),
    ],
)
def test_gates_in_order(
    tmp_path: Path, seed: dict[str, Any], key: str | None, code: str, status: int
) -> None:
    llm = FakeLLMClient()
    network = U3Network()
    with build_u3_client(
        tmp_path, llm=llm, network=network, seed=False, openai_api_key=key
    ) as client:
        seed_u3(container_of(client), **seed)
        for path, body in [
            (DAILY, {"target": "today"}),
            ("/api/occasions", EVENT),
            ("/api/occasions/parse", {"description": "A gala"}),
        ]:
            if path.endswith("parse") and code in ("PROFILE_MISSING", "CLOSET_EMPTY"):
                continue  # parsing needs neither (BR-EV1)
            response = client.post(path, json=body, headers=HDR)
            assert (response.status_code, detail(response)["code"]) == (status, code), path
    assert ai_turns(llm) == 0 and network.calls == []


# -------------------------------------------------------------------------- occasions


def test_occasion_life_cycle(app: TestClient, llm: FakeLLMClient) -> None:
    llm.structured_script += [
        ParsedEvent(title="Gala", setting=EventSetting.UNKNOWN, guide_type=GuideType.BLACK_TIE)
    ]
    review = app.post("/api/occasions/parse", json={"description": "A gala"}, headers=HDR)
    assert review.status_code == 200
    reviewed = review.json()
    assert reviewed["date_missing"] and reviewed["guidance"]["level"] == 5
    assert app.get("/api/occasions").json() == []

    llm.script += [final(SMART)]
    created = app.post("/api/occasions", json=EVENT, headers=HDR)
    assert created.status_code == 201
    plan = created.json()
    assert plan["plan"]["guidance"]["source"] == "curated"
    url = f"/api/occasions/{plan['id']}"
    assert app.get(url).json() == plan
    (summary,) = app.get("/api/occasions").json()
    assert (summary["id"], summary["upcoming"]) == (plan["id"], True)

    llm.script += [final(SMART)]
    refined = app.post(f"{url}/refine", json={"feedback": "No tie"}, headers=HDR)
    assert refined.status_code == 200 and refined.json()["id"] == plan["id"]
    assert ai_turns(llm) == 3


def test_occasion_errors(app: TestClient, llm: FakeLLMClient) -> None:
    past = (TODAY - timedelta(days=1)).isoformat()
    cases: list[tuple[str, str, dict[str, Any] | None, int, str]] = [
        ("GET", "/api/occasions/404", None, 404, "PLAN_NOT_FOUND"),
        ("GET", "/api/occasions/abc", None, 422, "VALIDATION_ERROR"),
        ("POST", "/api/occasions/404/refine", {"feedback": "x"}, 404, "PLAN_NOT_FOUND"),
        ("POST", "/api/occasions", EVENT | {"event_date": None}, 422, "EVENT_INCOMPLETE"),
        ("POST", "/api/occasions", EVENT | {"event_date": past}, 422, "VALIDATION_ERROR"),
        ("POST", "/api/occasions", EVENT | {"title": SECRET * 10}, 422, "VALIDATION_ERROR"),
        ("POST", "/api/occasions", EVENT | {"guide_type": "pyjamas"}, 422, "VALIDATION_ERROR"),
        ("POST", "/api/occasions", EVENT | {"extra": 1}, 422, "VALIDATION_ERROR"),
        ("POST", "/api/occasions/parse", {"description": SECRET * 200}, 422, "VALIDATION_ERROR"),
        ("POST", "/api/occasions/parse", {"description": ""}, 422, "VALIDATION_ERROR"),
    ]
    for method, path, body, status, code in cases:
        response = app.request(method, path, json=body, headers=HDR)
        assert (response.status_code, detail(response)["code"]) == (status, code), path
        assert SECRET not in response.text and "pyjamas" not in response.text
    llm.structured_script += [LLMOutputInvalidError()]
    failed = app.post("/api/occasions/parse", json={"description": SECRET}, headers=HDR)
    assert (failed.status_code, detail(failed)["code"]) == (502, "LLM_OUTPUT_INVALID")
    assert SECRET not in failed.text
    assert ai_turns(llm) == 1


# ---------------------------------------------------------------- Origin and body size


@pytest.mark.parametrize(
    "path",
    [
        DAILY,
        f"{DAILY}/today/regenerate",
        f"{DAILY}/today/refine",
        f"{DAILY}/today/worn",
        "/api/occasions",
        "/api/occasions/parse",
        "/api/occasions/1/refine",
    ],
)
def test_changes_from_another_site_are_refused(app: TestClient, path: str) -> None:
    for headers in ({}, {"Origin": "https://example.com"}):
        assert app.post(path, json={}, headers=headers).status_code == 403


def test_bodies_over_one_megabyte_are_refused(app: TestClient, llm: FakeLLMClient) -> None:
    for path in (DAILY, "/api/occasions", "/api/occasions/parse", f"{DAILY}/today/refine"):
        too_big = app.post(path, content=b"x" * (1024 * 1024 + 1), headers=HDR)
        assert (too_big.status_code, detail(too_big)["code"]) == (413, "BODY_TOO_LARGE")
    assert ai_turns(llm) == 0
