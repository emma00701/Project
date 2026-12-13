"""U3 pages with the fake AI: journeys J1, J2, J4, errors, escaping, accessibility, speed.

Page-level checks for U2's K2, K3 and M are here too. They do not replace the browser
checks, which Katherine runs with the port kept Private.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx2
import pytest
from sqlmodel import select
from starlette.testclient import TestClient

from closetcast.db.tables import OccasionPlanRow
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
from tests.integration.u2_support import HDR, container_of
from tests.integration.u3_support import build_u3_client
from tests.support.a11y import check_page
from tests.support.closet import make_tags
from tests.support.fixed import FixedClock
from tests.support.timing import median_response_seconds
from tests.support.u3_app import CLOSET, IDS, U3Network, seed_u3
from tests.support.u3_plans import builder, sample_daily, sample_occasion

EVENING = datetime(2026, 12, 11, 21, 40, tzinfo=UTC)
TODAY = EVENING.date()


def choice(*names: str, explanation: str = "Mild and dry, so no jacket.") -> OutfitChoice:
    return OutfitChoice(item_ids=[IDS[n] for n in names], explanation=explanation, exceptions=[])


EVERYDAY = DailyOutput(
    primary=choice("tee", "jeans", "sneakers"), alternative=choice("shirt", "chinos", "loafers")
)
OTHER = DailyOutput(
    primary=choice("shirt", "jeans2", "loafers"), alternative=choice("tee", "chinos", "sneakers")
)
SMART = OccasionOutput(outfit=choice("shirt", "chinos", "loafers"))


@pytest.fixture(autouse=True)
def utc(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Forecast times are shown in the computer's local time; fix it for the tests."""
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


@pytest.fixture
def llm() -> FakeLLMClient:
    return FakeLLMClient()


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(current=EVENING)


@pytest.fixture
def network() -> U3Network:
    return U3Network()


@pytest.fixture
def app(
    tmp_path: Path, llm: FakeLLMClient, clock: FixedClock, network: U3Network
) -> Iterator[TestClient]:
    with build_u3_client(tmp_path, llm=llm, clock=clock, network=network) as client:
        yield client


def page(response: httpx2.Response, status: int = 200) -> str:
    """The page's HTML, after checking its status and the accessibility rules."""
    assert response.status_code == status, response.text[:500]
    problems = check_page(response.text)
    assert problems == [], problems
    return response.text


def post(client: TestClient, path: str, data: dict[str, str]) -> httpx2.Response:
    return client.post(path, data=data, headers=HDR, follow_redirects=False)


def ai_turns(llm: FakeLLMClient) -> int:
    return len(llm.turns) + len(llm.structured_calls)


# ------------------------------------------------------------------------------ J1, J2


def test_j1_first_outfit_rate_and_wear(app: TestClient, llm: FakeLLMClient) -> None:
    empty = page(app.get("/today"))
    assert 'data-testid="today-form"' in empty and "Get outfit" in empty
    assert "This page is coming soon" not in empty and 'src="/static/u3.js"' in empty

    llm.script += [final(EVERYDAY)]
    response = post(app, "/today", {"target": "today", "plans": "Lab all day"})
    assert (response.status_code, response.headers["location"]) == (303, "/today")
    html = page(app.get("/today"))
    for testid in ("today-weather", "today-outfit-primary", "today-outfit-alternative"):
        assert f'data-testid="{testid}"' in html
    assert "High 18 °C" in html and "Rain chance 10%" in html
    assert "Forecast from 9:40 pm today" in html
    assert html.count('data-testid="rating-form"') == 2
    assert "I wore this" in html and "Regenerate" in html and "Change this outfit" in html

    # M at page level: the rating updates in place with HTMX.
    rated = app.post(
        "/ratings",
        data={"item_ids": [str(IDS["tee"]), str(IDS["jeans"]), str(IDS["sneakers"])],
              "value": "up", "next": "/today"},
        headers=HDR | {"HX-Request": "true"},
    )  # fmt: skip
    assert rated.status_code == 200 and "You liked this outfit." in rated.text
    assert "<html" not in rated.text

    worn = post(app, "/today/worn", {"role": "primary"})
    assert worn.headers["location"] == "/today"
    html = page(app.get("/today"))
    assert 'data-testid="today-primary-worn"' in html and "You liked this outfit." in html
    assert html.count("I wore this") == 1  # the alternative can still be marked
    assert ai_turns(llm) == 1


def test_j2_plan_tomorrow_then_see_it_next_morning(
    app: TestClient, llm: FakeLLMClient, clock: FixedClock
) -> None:
    llm.script += [final(EVERYDAY)]
    response = post(app, "/today", {"target": "tomorrow"})
    assert response.headers["location"] == "/today?day=tomorrow"
    tomorrow = page(app.get("/today?day=tomorrow"))
    assert "Tomorrow&#39;s outfit" in tomorrow or "Tomorrow's outfit" in tomorrow
    assert "I wore this" not in tomorrow  # today's plan only (BR-WO1)
    assert 'data-testid="today-form"' in page(app.get("/today"))

    clock.advance(10 * 3600)  # 7:40 am the next day
    html = page(app.get("/today"))
    assert 'data-testid="today-outfit-primary"' in html
    assert "Forecast from 9:40 pm yesterday" in html and "I wore this" in html
    assert ai_turns(llm) == 1


def test_regenerate_is_prefilled_and_a_failure_keeps_the_plan_with_a_hint(
    app: TestClient, llm: FakeLLMClient
) -> None:
    llm.script += [final(EVERYDAY)]
    post(app, "/today", {"target": "today", "city": "Barcelona", "plans": "Museum day"})
    html = page(app.get("/today"))
    assert "(this time only)" in html and "Barcelona" in html
    form = page(app.get("/today/regenerate"))
    assert 'value="Barcelona"' in form and "Museum day</textarea>" in form

    llm.script += [final(EVERYDAY), final(EVERYDAY)]  # the same outfit twice
    failed = post(app, "/today/regenerate", {"target": "today", "city": "Barcelona"})
    html = page(failed, 502)
    assert "Your closet may not have another outfit for this day." in html
    assert 'data-testid="today-outfit-primary"' in html  # the saved plan stays

    llm.script += [final(OTHER)]
    assert post(app, "/today/regenerate", {"target": "today"}).status_code == 303


def test_refine_today(app: TestClient, llm: FakeLLMClient) -> None:
    llm.script += [final(EVERYDAY)]
    post(app, "/today", {"target": "today"})
    too_long = page(post(app, "/today/refine", {"target": "today", "feedback": "x" * 2001}), 422)
    assert 'data-testid="today-refine-feedback-error"' in too_long
    llm.script += [final(OTHER)]
    assert post(app, "/today/refine", {"target": "today", "feedback": "Smarter"}).status_code == 303
    assert "black jeans" in page(app.get("/today")).lower()


# ------------------------------------------------------------------------------ errors


def test_daily_errors_keep_the_form(app: TestClient, llm: FakeLLMClient) -> None:
    html = page(post(app, "/today", {"target": "today", "city": "Atlantis", "plans": "Hike"}), 422)
    assert 'data-testid="today-city-error"' in html and 'value="Atlantis"' in html
    assert "Hike</textarea>" in html
    html = page(post(app, "/today", {"target": "today", "plans": "x" * 1001}), 422)
    assert 'data-testid="today-plans-error"' in html
    assert ai_turns(llm) == 0


@pytest.mark.parametrize(
    ("seed", "code", "link"),
    [
        ({"profile": False}, "PROFILE_MISSING", "/profile"),
        ({"closet": []}, "CLOSET_EMPTY", "/closet"),
    ],
)
def test_setup_errors_link_to_the_fix(
    tmp_path: Path, seed: dict[str, object], code: str, link: str
) -> None:
    with build_u3_client(tmp_path, seed=False) as client:
        seed_u3(container_of(client), **seed)  # type: ignore[arg-type]
        html = page(post(client, "/today", {"target": "today"}), 409)
        assert code in html and f'href="{link}"' in html


def test_the_privacy_notice_comes_first(tmp_path: Path) -> None:
    llm = FakeLLMClient()
    with build_u3_client(tmp_path, llm=llm, seed=False) as client:
        seed_u3(container_of(client), accept_notice=False)
        for path, data in [
            ("/today", {"target": "today"}),
            ("/occasions/parse", {"description": "A gala"}),
        ]:
            response = post(client, path, data)
            assert response.status_code == 303
            assert response.headers["location"].startswith("/privacy-notice?next=")
        notice = client.get("/privacy-notice").text
        assert "OpenStreetMap" in notice
    assert ai_turns(llm) == 0


# ---------------------------------------------------------------------------------- J4


def test_j4_event_with_a_dress_code(app: TestClient, llm: FakeLLMClient) -> None:
    assert "No events yet." in page(app.get("/occasions"))
    llm.structured_script += [
        ParsedEvent(
            title="Sagrada visit",
            city="Barcelona",
            venue="Sagrada Família",
            setting=EventSetting.INDOOR,
            guide_type=GuideType.SMART_CASUAL,
        )
    ]
    review = page(post(app, "/occasions/parse", {"description": "Visiting the Sagrada Família"}))
    assert 'data-testid="review-event-date-error"' in review  # the date is highlighted
    assert 'value="Sagrada visit"' in review and "Dress-code guide" in review
    assert '<option value="smart_casual" selected>' in review

    llm.script += [final(SMART)]
    event_date = (TODAY + timedelta(days=5)).isoformat()
    form = {
        "description": "Visiting the Sagrada Família",
        "title": "Sagrada visit",
        "event_date": event_date,
        "city": "Barcelona",
        "venue": "Sagrada Família",
        "setting": "indoor",
        "guide_type": "smart_casual",
    }
    created = post(app, "/occasions", form)
    assert created.status_code == 303
    url = created.headers["location"]
    html = page(app.get(url))
    assert "Recommendations for this place" in html and "Place of worship" in html
    assert "Check the venue&#39;s own rules." in html or "Check the venue's own rules." in html
    assert "A light layer such as a cardigan can be added" in html
    assert 'data-testid="plan-outfit-event"' in html and "Dress-code guide" in html

    llm.script += [final(OccasionOutput(outfit=choice("shirt", "jeans", "loafers")))]
    refined = post(app, f"{url}/refine", {"feedback": "I'd rather not wear chinos"})
    assert refined.headers["location"] == url
    assert "solid jeans" in page(app.get(url)).lower()

    listed = page(app.get("/occasions"))
    assert "Sagrada visit" in listed and 'data-testid="occasions-upcoming-list"' in listed
    assert ai_turns(llm) == 3  # parse, plan, refine; viewing made no request


def test_low_confidence_and_below_dress_code_labels(app: TestClient, llm: FakeLLMClient) -> None:
    llm.script += [final(SMART)]
    form = {
        "description": "Black-tie gala",
        "title": "Gala",
        "event_date": (TODAY + timedelta(days=3)).isoformat(),
        "guide_type": "black_tie",
    }
    url = post(app, "/occasions", form).headers["location"]
    html = page(app.get(url))
    assert "Below the event&#39;s dress code" in html or "Below the event's dress code" in html
    assert 'data-testid="plan-to-buy"' in html and 'data-testid="to-buy-card"' in html

    review = page(post(app, "/occasions", form | {"guide_type": "none", "event_date": ""}), 422)
    assert "Low-confidence guidance will come with your outfit." in review


def test_parse_failures_and_limits(app: TestClient, llm: FakeLLMClient) -> None:
    too_long = page(post(app, "/occasions/parse", {"description": "x" * 2001}), 422)
    assert 'data-testid="occasions-description-error"' in too_long
    assert ai_turns(llm) == 0
    llm.structured_script += [LLMOutputInvalidError()]
    empty = page(post(app, "/occasions/parse", {"description": "A gala"}))
    assert 'data-testid="review-form"' in empty and "LLM_OUTPUT_INVALID" in empty
    past = (TODAY - timedelta(days=1)).isoformat()
    form = {"description": "A gala", "title": "Gala", "event_date": past}
    html = page(post(app, "/occasions", form), 422)
    assert "The event date is in the past." in html
    city = page(
        post(app, "/occasions", form | {"event_date": TODAY.isoformat(), "city": "Atlantis"}), 422
    )
    assert 'data-testid="review-city-error"' in city


def test_user_text_is_escaped(app: TestClient, llm: FakeLLMClient) -> None:
    attack = "<script>alert(1)</script>"
    llm.script += [
        final(OccasionOutput(outfit=choice("shirt", "chinos", "loafers", explanation=attack)))
    ]
    form = {
        "description": attack,
        "title": attack,
        "event_date": TODAY.isoformat(),
        "guide_type": "smart_casual",
    }
    url = post(app, "/occasions", form).headers["location"]
    for html in (page(app.get(url)), page(app.get("/occasions"))):
        assert attack not in html and "&lt;script&gt;" in html


def test_unreadable_plans_are_explained(app: TestClient, llm: FakeLLMClient) -> None:
    llm.script += [final(SMART)]
    form = {"description": "d", "title": "Gala", "event_date": TODAY.isoformat(),
            "guide_type": "smart_casual"}  # fmt: skip
    url = post(app, "/occasions", form).headers["location"]
    with container_of(app).db.session_scope() as session:
        row = session.exec(select(OccasionPlanRow)).one()
        row.format_version += 1
        session.add(row)
    assert "can&#39;t be read" in page(app.get(url)) or "can't be read" in page(app.get(url))
    assert page(app.get("/occasions/999"), 404)


# ------------------------------------------------------------------- K2, K3 (page level)


def test_gaps_page_follows_u3_plans(app: TestClient, llm: FakeLLMClient) -> None:
    assert "Gaps appear here after you plan" in page(app.get("/gaps"))
    llm.script += [final(EVERYDAY)]
    post(app, "/today", {"target": "today"})
    assert "Your closet covers all your upcoming plans." in page(app.get("/gaps"))  # K3
    llm.script += [final(SMART)]
    form = {"description": "d", "title": "Gala", "event_date": TODAY.isoformat(),
            "guide_type": "black_tie"}  # fmt: skip
    post(app, "/occasions", form)
    assert 'data-testid="to-buy-card"' in page(app.get("/gaps"))  # K2


# ----------------------------------------------------------------- accessibility, speed


def test_incomplete_outfit_and_single_option(tmp_path: Path) -> None:
    """A closet with no shoes: the outfit is labeled incomplete and a to-buy card is shown."""
    no_shoes = [entry for entry in CLOSET if entry[1]["category"] != "shoes"]
    answer = DailyOutput(
        primary=choice("tee", "jeans"), no_alternative_reason="Only one outfit fits today."
    )
    llm = FakeLLMClient(script=[final(answer)])
    with build_u3_client(tmp_path, llm=llm, seed=False) as client:
        seed_u3(container_of(client), closet=no_shoes)
        post(client, "/today", {"target": "today"})
        html = page(client.get("/today"))
    assert 'data-testid="today-primary-incomplete"' in html and "Incomplete: no shoes" in html
    assert "No second option: Only one outfit fits today." in html
    assert 'data-testid="today-to-buy"' in html


def test_pages_are_fast_with_500_items_and_200_plans(app: TestClient) -> None:
    container = container_of(app)
    for n in range(490):
        container.closet.add_manual(make_tags(category=("top", "bottom", "shoes")[n % 3]))
    store = container.plan_store
    for n in range(100):
        day = TODAY + timedelta(days=n)
        store.save_daily(day, builder(sample_daily(day)))
        event = sample_occasion(day, title=f"Event {n}")
        store.create_occasion(day, event.event.title, builder(event))
    for path in ("/today", "/today?day=tomorrow", "/occasions", "/occasions/50", "/gaps"):
        assert median_response_seconds(app, path) < 1, path


def test_a_deleted_item_stays_in_the_saved_plan(app: TestClient, llm: FakeLLMClient) -> None:
    """US-1.6, BR-PL3: shown and labeled "removed from closet"."""
    llm.script += [final(EVERYDAY)]
    post(app, "/today", {"target": "today"})
    container_of(app).closet.delete_item(IDS["tee"])
    html = page(app.get("/today"))
    assert html.count('data-testid="today-item-removed"') == 1
    assert "removed from closet" in html
