"""U2 pages: full flows without JavaScript, polling, escaping, accessibility and speed."""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Iterator
from datetime import date, timedelta
from html import unescape
from pathlib import Path

import httpx2
import pytest
from starlette.testclient import TestClient

from closetcast.domain.errors import LLMAuthFailedError, LLMOutputInvalidError
from closetcast.domain.gaps import detect_gaps
from closetcast.domain.models import ClosetFilters, PlanRef, RatingValue
from closetcast.security.uploads import validate_and_store_image
from closetcast.services.gaps import GapReport
from tests.fakes.llm import FakeLLMClient
from tests.fakes.plans import WEDDING, FakePlans, rainy_days
from tests.integration.support import build_client
from tests.integration.u2_support import (
    CLOTHING,
    CODE,
    FORM,
    HDR,
    NOT_CLOTHING,
    container_of,
    finish_jobs,
    upload,
    use_fake_cities,
)
from tests.support.a11y import check_page
from tests.support.app import FAKE_KEY
from tests.support.closet import make_rating, make_tags
from tests.support.images import picture
from tests.support.timing import median_response_seconds, time_call

TODAY = date(2026, 12, 11)
UNUSABLE = LLMOutputInvalidError()
HTMX = HDR | {"HX-Request": "true"}


@pytest.fixture
def llm() -> FakeLLMClient:
    return FakeLLMClient()


@pytest.fixture
def ai(tmp_path: Path, llm: FakeLLMClient) -> Iterator[TestClient]:
    with build_client(tmp_path, llm=llm, openai_api_key=FAKE_KEY) as client:
        container_of(client).privacy.acknowledge()
        yield client


def page(response: httpx2.Response, status: int = 200) -> str:
    """The page text, after the accessibility check."""
    assert response.status_code == status, response.text
    assert check_page(response.text) == []
    return unescape(response.text)


def hidden(html: str, name: str) -> str:
    found = re.search(rf'name="{name}" value="([^"]*)"', html)
    assert found is not None
    return found.group(1)


def chosen(html: str) -> set[str]:
    """Values of the chips that are switched on."""
    return set(re.findall(r'value="([^"]*)" checked', html))


def chosen_category(html: str) -> str | None:
    found = re.search(r'aria-current="true" data-testid="closet-category-[^>]*>([^<]+)', html)
    return found.group(1) if found else None


def follow(client: TestClient, response: httpx2.Response, location: str) -> str:
    assert (response.status_code, response.headers["location"]) == (303, location)
    return page(client.get(location))


# ------------------------------------------------------------------ upload and tiles


def test_upload_flow(ai: TestClient, llm: FakeLLMClient) -> None:
    html = page(ai.get("/closet"))
    assert "Your closet is empty" in html and "Read and accept" not in html
    code = hidden(html, "upload_code")
    assert re.fullmatch("[0-9a-f]{32}", code)
    assert code != hidden(page(ai.get("/closet")), "upload_code")  # one-time code

    llm.structured_script += [CLOTHING, NOT_CLOTHING, UNUSABLE, UNUSABLE]
    html = page(upload(ai, picture(), picture(), picture(), b"<b>nope", code=code))
    assert "photo4.jpg: This file isn't a supported image" in html
    finish_jobs(ai)

    html = page(ai.get("/closet"))
    assert "This photo doesn't look like a clothing item." in html
    assert "This photo couldn't be tagged. Try again." in html
    assert html.count('data-testid="closet-item-review-badge"') == 1
    assert 'alt="navy solid rain jacket" loading="lazy"' in html
    assert 'hx-trigger="every 2s"' not in html  # finished: no more polling

    retry = re.search(r"/closet/photos/\d+/retry", html)
    assert retry is not None
    llm.structured_script += [CLOTHING]
    follow(ai, ai.post(retry.group(), headers=HDR, follow_redirects=False), "/closet")
    finish_jobs(ai)
    html = page(ai.get("/closet"))
    assert "couldn't be tagged" not in html
    dismiss = re.search(r"/closet/photos/\d+/dismiss", html)
    assert dismiss is not None
    html = follow(ai, ai.post(dismiss.group(), headers=HDR, follow_redirects=False), "/closet")
    assert 'data-testid="closet-tile"' not in html and "2 items" in html


def test_sending_the_form_twice_shows_the_first_upload(ai: TestClient) -> None:
    upload(ai, picture(), picture())
    html = page(upload(ai, picture(), picture()))
    assert html.count('data-testid="closet-tile"') == 2


def test_polling(ai: TestClient, llm: FakeLLMClient) -> None:
    llm.structured_script += [LLMAuthFailedError()]
    html = page(upload(ai))
    poll = re.search(r'hx-get="(/closet/batches/[^"]+)"', html)
    assert poll is not None
    finish_jobs(ai)
    paused = ai.get(poll.group(1))
    assert "AI paused" in paused.text and "HX-Trigger" not in paused.headers
    assert check_page(paused.text, full_page=False) == []
    url = re.search(r'hx-get="([^"]+)"', paused.text)
    assert url is not None
    same = unescape(url.group(1))
    unchanged = ai.get(same)
    assert (unchanged.status_code, unchanged.text) == (204, "")  # keeps the keyboard focus

    llm.structured_script += [CLOTHING]
    ai.post("/ai/resume", headers=HDR)
    finish_jobs(ai)
    done = ai.get(same)
    assert done.headers["HX-Trigger"] == "closet-changed"  # the grid refreshes once
    assert "Review tags" in done.text and "hx-get" not in done.text
    assert 'hx-trigger="closet-changed from:body"' in ai.get("/closet").text
    assert ai.get("/closet/batches/none").status_code == 404


def test_upload_needs_the_privacy_notice_first(tmp_path: Path) -> None:
    with build_client(tmp_path, openai_api_key=FAKE_KEY) as client:
        assert "Read and accept the privacy notice" in page(client.get("/closet"))
        for path, referer in (("/closet/photos", "/closet"), ("/closet/photos/1/retry", "/closet")):
            response = client.post(
                path,
                headers=HDR | {"Referer": f"{HDR['Origin']}{referer}"},
                follow_redirects=False,
            )
            assert response.headers["location"] == "/privacy-notice?next=/closet"
        assert container_of(client).closet.open_batches() == []
        response = client.get("/closet/photos", follow_redirects=False)
        assert response.headers["location"] == "/closet"


def test_upload_errors_are_shown(ai: TestClient) -> None:
    assert "up to 20 photos" in page(upload(ai, *[picture()] * 21), 400)
    assert "Choose at least one photo." in page(
        ai.post("/closet/photos", data={"upload_code": CODE}, headers=HDR), 422
    )


def test_without_ai_everything_else_works(client: TestClient) -> None:
    """U2-R5: no key, and the AI and the network fail if they are used."""
    container_of(client).privacy.acknowledge()
    html = page(client.get("/closet"))
    button = re.search(r'data-testid="closet-upload-button"[^>]*', html)
    assert button is not None and "disabled" in button.group()
    page(upload(client), 502)
    client.post("/closet/new", data=FORM, headers=HDR)
    for path in ("/closet", "/closet/1", "/closet/1/delete", "/profile", "/gaps"):
        page(client.get(path))


def test_other_pages_answer_during_an_upload(
    ai: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    started, release = threading.Event(), threading.Event()

    def slow(data: bytes, directory: Path) -> object:
        started.set()
        assert release.wait(10)
        return validate_and_store_image(data, directory)

    monkeypatch.setattr("closetcast.services.closet.validate_and_store_image", slow)
    uploading = threading.Thread(target=upload, args=(ai, picture()))
    uploading.start()
    try:
        assert started.wait(10)
        response, seconds = time_call(lambda: ai.get("/health"))
        assert response.status_code == 200 and seconds < 1
        assert "Receiving your photos" in ai.get("/closet").text
    finally:
        release.set()
        uploading.join(10)


# ------------------------------------------------------------------ items


def test_add_edit_confirm_and_delete(client: TestClient) -> None:
    page(client.get("/closet/new"))
    added = client.post("/closet/new", data=FORM, headers=HDR, follow_redirects=False)
    html = follow(client, added, "/closet?notice=added")
    assert "Item added to your closet." in html and "/static/placeholder.svg" in html
    assert client.get("/static/placeholder.svg").headers["content-type"] == "image/svg+xml"
    edit = page(client.get("/closet/1"))
    assert chosen(edit) >= {"outerwear", "navy", "3"}
    changed = FORM | {"primary_color": "olive", "secondary_color": ""}
    saved = client.post("/closet/1", data=changed, headers=HDR, follow_redirects=False)
    assert "olive solid rain jacket" in follow(client, saved, "/closet?notice=saved")
    assert "Saved plans will show it as removed." in page(client.get("/closet/1/delete"))
    gone = client.post("/closet/1/delete", headers=HDR, follow_redirects=False)
    assert "Your closet is empty" in follow(client, gone, "/closet?notice=deleted")
    assert "no longer in your closet" in page(client.get("/closet/1"), 404)


def test_form_errors_keep_what_was_entered(client: TestClient) -> None:
    bad = FORM | {"category": "", "formality": "7", "seasons": [], "subcategory": "<i>hat</i>"}
    response = client.post("/closet/new", data=bad, headers=HDR)
    html = page(response, 422)
    assert "<i>hat" not in response.text and "&lt;i&gt;hat" in response.text
    for field, message in {
        "category": "Fill in this field.",
        "formality": "Input should be less than or equal to 5.",
        "seasons": "Choose at least one.",
        "subcategory": "Use only letters, digits, spaces and - ' & /.",
    }.items():
        assert f'data-testid="item-{field}-error">{message}' in html
    assert "navy" in chosen(html)
    assert container_of(client).closet.is_empty()


def test_confirming_removes_the_badge(ai: TestClient, llm: FakeLLMClient) -> None:
    llm.structured_script += [CLOTHING]
    upload(ai)
    finish_jobs(ai)
    assert "Tags look right" in page(ai.get("/closet/1"))
    confirmed = ai.post("/closet/1/confirm", headers=HDR, follow_redirects=False)
    assert "item-review-badge" not in follow(ai, confirmed, "/closet?notice=saved")
    assert "Tags look right" not in page(ai.get("/closet/1"))


# ------------------------------------------------------------------ filters and paging


def test_paging_keeps_filters(client: TestClient) -> None:
    closet = container_of(client).closet
    for n in range(130):
        closet.add_manual(make_tags(category="top" if n % 2 else "shoes", warmth=1 + n % 5))
    html = page(client.get("/closet"))
    assert "130 items" in html and html.count('data-testid="closet-item-card"') == 60
    assert "Page 1 of 3" in html and "Previous" not in html
    seen: list[str] = []
    url: str | None = "/closet?categories=top&colors=&formality_min=&warmth_min=&warmth_max="
    while url is not None:
        html = page(client.get(url))
        assert "65 items match" in html and chosen_category(html) == "Tops"
        seen += re.findall(r'data-item-id="(\d+)"', html)
        following = re.search(r'<a href="([^"]+)" rel="next"', html)
        url = following.group(1) if following else None
    assert len(seen) == len(set(seen)) == 65
    assert [int(i) for i in seen] == sorted((int(i) for i in seen), reverse=True)
    assert "Page 3 of 3" in page(client.get("/closet?page=99"))


def test_category_tabs_keep_the_other_filters(client: TestClient) -> None:
    closet = container_of(client).closet
    closet.add_manual(make_tags(category="top", warmth=2))
    closet.add_manual(make_tags(category="shoes", warmth=2))
    assert chosen_category(page(client.get("/closet"))) == "All"
    html = page(client.get("/closet?warmth_max=2&categories=shoes"))
    assert "1 item match" in html and chosen_category(html) == "Shoes"
    assert '<input type="hidden" name="categories" value="shoes">' in html
    link = re.search(r'href="([^"]+)" class="chip" data-testid="closet-category-top-link"', html)
    assert link is not None and link.group(1) == "/closet?warmth_max=2&categories=top"
    assert 'href="/closet?warmth_max=2"' in html  # "All" only drops the category


def test_home_shows_the_newest_items(client: TestClient) -> None:
    assert "Nothing here yet" in page(client.get("/"))
    closet = container_of(client).closet
    for n in range(10):
        closet.add_manual(make_tags(subcategory=f"Jacket {n}"))
    html = page(client.get("/"))
    assert "See all 10" in html
    assert re.findall(r"Jacket (\d)", html) == list("98765432")


def test_filter_messages(client: TestClient) -> None:
    container_of(client).closet.add_manual(make_tags())
    assert "No items match these filters" in page(client.get("/closet?categories=shoes"))
    html = page(client.get("/closet?formality_min=4&formality_max=2"), 422)
    assert "The lowest formality must not be above the highest." in html
    assert "1 item match" in html or "1 item" in html
    for query in ("categories=hat", "page=x", "warmth_min=9"):
        page(client.get(f"/closet?{query}"), 422)
    assert "1 item" in page(client.get("/closet?unknown=1&rain_suitable=true"))


# ------------------------------------------------------------------ profile and ratings


def test_profile_flow(client: TestClient) -> None:
    cities = use_fake_cities(client)
    assert "Set up your style profile" in page(client.get("/"))
    assert 'value="fahrenheit" checked' in page(client.get("/profile"))
    data = {
        "home_city": "Ithaca",
        "unit": "celsius",
        "sensitivity": "runs_cold",
        "styles": ["casual", "boho"],
        "avoid_colors": ["orange"],
        "comfort_rules": "no heels\r\n<script>alert(1)</script>",
    }
    saved = client.post("/profile", data=data, headers=HDR, follow_redirects=False)
    html = follow(client, saved, "/profile?saved=true")
    assert "Home city: Ithaca, New York, United States" in html
    assert 'value="celsius" checked' in html and 'value="boho" checked' in html
    assert "<script>alert" not in client.get("/profile").text
    assert "Set up your style profile" not in page(client.get("/"))

    html = page(client.post("/profile", data=data | {"home_city": "Nowhere"}, headers=HDR), 422)
    assert 'data-testid="profile-home-city-error">We couldn\'t find that city' in html
    assert 'value="Nowhere"' in html
    html = page(client.post("/profile", data={"home_city": ""}, headers=HDR), 422)
    assert 'data-testid="profile-home-city-error">Fill in this field.' in html
    html = page(client.post("/profile", data={"home_city": "a<b"}, headers=HDR), 422)
    assert "profile-home-city-error" in html
    long_rules = data | {"comfort_rules": "x" * 501}
    assert "profile-comfort-rules-error" in page(
        client.post("/profile", data=long_rules, headers=HDR), 422
    )
    cities.down = True
    moved = data | {"home_city": "Boston", "unit": "fahrenheit"}
    html = page(client.post("/profile", data=moved, headers=HDR))
    assert "We couldn't check your city. Try again later." in html and 'value="Boston"' in html
    assert "Confirmed city: " in html
    assert container_of(client).profile.get().unit.value == "fahrenheit"


def test_rating_component(client: TestClient) -> None:
    container = container_of(client)
    a, b = (container.closet.add_manual(make_tags()).id for _ in range(2))
    macros = client.app.state.templates.env.get_template("macros.html").module  # type: ignore[attr-defined]
    empty = str(macros.rating_form([a, b], None, "/today"))
    assert check_page(empty, full_page=False) == []
    assert empty.count('aria-pressed="false"') == 2 and "How is this outfit?" in empty
    assert "&lt;b&gt;" in str(macros.rating_form([a], make_rating((a,), True, "<b>hi</b>")))

    data = {"item_ids": [b, a], "value": "down", "comment": "too formal", "next": "/today"}
    plain = client.post("/ratings", data=data, headers=HDR, follow_redirects=False)
    assert plain.headers["location"] == "/today"
    evil = data | {"next": "https://example.com"}
    away = client.post("/ratings", data=evil, headers=HDR, follow_redirects=False)
    assert away.headers["location"] == "/"
    partial = client.post(
        "/ratings", data=data | {"value": "up"}, headers=HDR | {"HX-Request": "true"}
    )
    assert "You liked this outfit." in partial.text and "too formal" in partial.text
    assert check_page(partial.text, full_page=False) == []
    stored = container.profile.rating_for((a, b))
    assert stored is not None and stored.value is RatingValue.UP
    page(client.post("/ratings", data=data | {"comment": "x" * 2001}, headers=HDR), 422)


# ------------------------------------------------------------------ gaps


def test_gaps_page(client: TestClient) -> None:
    container = container_of(client)
    assert "Gaps appear here after you plan" in page(client.get("/gaps"))
    for category in ("top", "bottom", "shoes"):
        container.closet.add_manual(make_tags(category=category))
    needs = rainy_days([TODAY + timedelta(days=n) for n in range(4)])
    needs += [n.model_copy(update={"formality": 5}) for n in rainy_days([TODAY], WEDDING)]
    container.plans.add_needs(FakePlans(needs=needs))
    response = client.get("/gaps")
    html = page(response)
    titles = re.findall(r"To buy</span> ([^<]+)<", html)
    assert titles == ["Rain jacket", "Dark formal suit, tuxedo or formal dress", "Shoes"]
    assert "Friend's &lt;b&gt;wedding" in response.text.replace("&#39;", "'")
    links = re.findall(r'<a href="(https[^"]+)"[^>]*rel="noopener noreferrer"', html)
    assert len(links) == 3 and all("edding" not in link and "Boston" not in link for link in links)
    assert "$" not in html
    container.closet.add_manual(make_tags(category="dress", formality=5))
    container.closet.add_manual(make_tags(category="shoes", formality=5))
    container.closet.add_manual(make_tags())
    assert "Your closet covers all your upcoming plans." in page(client.get("/gaps"))


# ------------------------------------------------------------------ speed (U2-P4, U2-P6)


def test_pages_and_search_are_fast_with_500_items(client: TestClient) -> None:
    container = container_of(client)
    kinds = ("top", "bottom", "shoes", "outerwear", "dress")
    for n in range(500):
        container.closet.add_manual(make_tags(category=kinds[n % 5], formality=1 + n % 4))
    for n in range(1000):
        outfit = tuple(sorted({1 + n % 500, 1 + (n * 7 + 3) % 500, 1 + (n * 13 + 5) % 500}))
        container.profiles.save_rating(make_rating(outfit, up=n % 3 == 0, comment="ok"))
    plan = PlanRef(kind="trip", id=1, label="Trip")
    needs = rainy_days([TODAY + timedelta(days=n) for n in range(14)], plan)
    container.plans.add_needs(FakePlans(needs=needs))
    for path in ("/", "/closet", "/closet?categories=top&page=2", "/closet/1", "/profile", "/gaps"):
        assert median_response_seconds(client, path) < 1, path

    def fastest(fn: object) -> float:
        assert callable(fn)
        samples = []
        for _ in range(5):
            started = time.perf_counter()
            fn()
            samples.append(time.perf_counter() - started)
        return min(samples)

    assert fastest(lambda: container.closet_search.search(ClosetFilters())) <= 0.2
    items = container.closet_search.ranked()
    assert fastest(lambda: detect_gaps(needs, items)) <= 0.2
    report: GapReport = container.gaps.upcoming()
    assert report.has_plans
