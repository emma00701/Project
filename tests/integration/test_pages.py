"""U1 pages: accessibility, AI banners, privacy flow, Resume AI, job status partial,
error pages and page response time (US-9.1, US-9.4, US-9.5; NFR-U.1; U1-P3)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from closetcast.domain.models import AIStatus, JobType
from closetcast.web.templating import NAV, build_templates
from tests.integration.support import LOCAL, build_client
from tests.support.a11y import check_page
from tests.support.timing import median_response_seconds

PAGES = ["/", "/privacy-notice", *[item.path for item in NAV if item.path != "/"]]
KEY = "sk-test-not-a-real-key"
HDR = {"Origin": LOCAL}


def container_of(client: TestClient):  # type: ignore[no-untyped-def]
    return client.app.state.container  # type: ignore[attr-defined]


@pytest.fixture
def ai_client(tmp_path: Path):  # type: ignore[no-untyped-def]
    with build_client(tmp_path, openai_api_key=KEY) as c:
        yield c


# ---- accessibility ---------------------------------------------------------------


@pytest.mark.parametrize("path", PAGES)
def test_every_u1_page_passes_the_a11y_checks(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert check_page(response.text) == []


def test_accepted_privacy_notice_and_error_pages_pass_the_a11y_checks(
    client: TestClient,
) -> None:
    container_of(client).privacy.acknowledge()
    pages = [client.get("/privacy-notice"), client.get("/missing"), client.get("/test/boom")]
    for response in pages:
        assert check_page(response.text) == [], response.request.url


def test_nav_marks_the_current_page(client: TestClient) -> None:
    html = client.get("/closet").text
    assert re.search(r'data-testid="nav-closet-link" aria-current="page"', html)
    assert html.count('aria-current="page"') == 1


# ---- AI status banners and AI buttons ----------------------------------------------


def test_not_configured_banner_without_a_key(client: TestClient) -> None:
    html = client.get("/").text
    assert 'data-testid="banner-ai-status"' in html
    assert "AI features are not configured" in html
    assert 'data-testid="banner-resume-button"' not in html  # restart, not resume


def test_no_banner_when_ai_is_available(ai_client: TestClient) -> None:
    assert 'data-testid="banner-ai-status"' not in ai_client.get("/").text


@pytest.mark.parametrize(
    ("code", "text"),
    [("LLM_AUTH_FAILED", "rejected the API key"), ("LLM_QUOTA_EXHAUSTED", "credits")],
)
def test_paused_banners_offer_resume(ai_client: TestClient, code: str, text: str) -> None:
    container_of(ai_client).ai_status.on_llm_blocked(code)
    html = ai_client.get("/today").text
    assert text in html and code in html
    assert 'data-testid="banner-resume-button"' in html
    assert 'name="next" value="/today"' in html
    assert check_page(html) == []


def test_resume_ai_clears_the_pause_and_returns_to_the_page(ai_client: TestClient) -> None:
    status = container_of(ai_client).ai_status
    status.on_llm_blocked("LLM_QUOTA_EXHAUSTED")
    response = ai_client.post(
        "/ai/resume", data={"next": "/trips"}, headers=HDR, follow_redirects=False
    )
    assert response.status_code == 303 and response.headers["location"] == "/trips"
    assert status.status is AIStatus.AVAILABLE
    assert 'data-testid="banner-ai-status"' not in ai_client.get("/trips").text


def test_resume_ai_rejects_an_off_site_next(ai_client: TestClient) -> None:
    response = ai_client.post(
        "/ai/resume", data={"next": "https://evil.example/"}, headers=HDR, follow_redirects=False
    )
    assert response.headers["location"] == "/"


@pytest.mark.parametrize(("enabled", "disabled"), [(True, False), (False, True)])
def test_ai_button_macro_is_disabled_while_ai_is_not_configured(
    enabled: bool, disabled: bool
) -> None:
    env = build_templates().env
    html = env.from_string(
        '{% from "macros.html" import ai_button %}'
        "{{ ai_button('Suggest', '/today/suggest', enabled, 'today-suggest-button') }}"
    ).render(enabled=enabled)
    assert ("disabled" in html) is disabled
    assert ('aria-describedby="ai-banner-text"' in html) is disabled
    assert check_page(html, full_page=False) == []


def test_ai_buttons_follow_the_ai_status(client: TestClient, ai_client: TestClient) -> None:
    assert container_of(client).ai_status.ai_buttons_enabled is False
    status = container_of(ai_client).ai_status
    assert status.ai_buttons_enabled is True
    status.on_llm_blocked("LLM_AUTH_FAILED")
    assert status.ai_buttons_enabled is True  # paused keeps them enabled (CQ10)


# ---- privacy notice -----------------------------------------------------------------


def test_privacy_notice_accept_redirects_to_next(client: TestClient) -> None:
    page = client.get("/privacy-notice?next=/closet").text
    assert 'name="next" value="/closet"' in page
    version = re.search(r'name="version" value="(\d+)"', page)
    assert version is not None
    response = client.post(
        "/privacy-notice",
        data={"version": version[1], "next": "/closet"},
        headers=HDR,
        follow_redirects=False,
    )
    assert response.status_code == 303 and response.headers["location"] == "/closet"
    accepted = client.get("/privacy-notice").text
    assert 'data-testid="privacy-accepted-text"' in accepted
    assert 'data-testid="privacy-accept-button"' not in accepted


@pytest.mark.parametrize(
    "bad_next", ["https://evil.example/", "//evil.example", "/\\evil", "javascript:x", "x" * 3000]
)
def test_privacy_notice_ignores_unsafe_next(client: TestClient, bad_next: str) -> None:
    page = client.get("/privacy-notice", params={"next": bad_next})
    assert page.status_code == 200
    assert 'name="next" value="/"' in page.text
    version = container_of(client).privacy.notice.version
    response = client.post(
        "/privacy-notice",
        data={"version": version, "next": bad_next},
        headers=HDR,
        follow_redirects=False,
    )
    assert response.headers["location"] == "/"


def test_out_of_date_notice_version_shows_the_notice_again(client: TestClient) -> None:
    privacy = container_of(client).privacy
    response = client.post(
        "/privacy-notice",
        data={"version": privacy.notice.version + 1, "next": "/trips"},
        headers=HDR,
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/privacy-notice?next=/trips"
    assert privacy.is_acknowledged() is False


def test_privacy_post_from_another_site_is_refused(client: TestClient) -> None:
    response = client.post(
        "/privacy-notice", data={"version": 1}, headers={"Origin": "https://evil.example"}
    )
    assert response.status_code == 403
    assert container_of(client).privacy.is_acknowledged() is False


# ---- job status partial ----------------------------------------------------------------


def test_job_status_partial_polls_until_final(client: TestClient) -> None:
    jobs = container_of(client).jobs
    job = jobs.create(JobType.PLAN_TRIP, {})
    claimed = jobs.claim_next()
    assert claimed is not None and claimed.id == job.id
    jobs.update_progress(job.id, 40)

    running = client.get(f"/jobs/{job.id}/status")
    assert running.status_code == 200
    assert f'hx-get="/jobs/{job.id}/status"' in running.text
    assert 'hx-trigger="every 2s"' in running.text
    assert 'value="40"' in running.text
    assert check_page(running.text, full_page=False) == []

    jobs.complete(job.id)
    done = client.get(f"/jobs/{job.id}/status")
    assert "hx-get" not in done.text and "hx-trigger" not in done.text
    assert "<progress" not in done.text


def test_failed_job_shows_its_error_code_and_stops_polling(client: TestClient) -> None:
    jobs = container_of(client).jobs
    job = jobs.create(JobType.TAG_PHOTO, {})
    jobs.claim_next()
    jobs.fail(job.id, "LLM_OUTPUT_INVALID", 3)
    html = client.get(f"/jobs/{job.id}/status").text
    assert "LLM_OUTPUT_INVALID" in html and "hx-get" not in html


def test_unknown_job_partial_is_a_404_alert_for_htmx(client: TestClient) -> None:
    response = client.get("/jobs/999/status", headers={"HX-Request": "true"})
    assert response.status_code == 404
    assert response.headers["HX-Retarget"] == "#alerts"
    assert "JOB_NOT_FOUND" in response.text
    assert check_page(response.text, full_page=False) == []


# ---- error pages -------------------------------------------------------------------------


def test_404_page(client: TestClient) -> None:
    response = client.get("/no-such-page")
    assert response.status_code == 404
    assert "<h1>" in response.text and "secret" not in response.text
    assert response.headers["content-security-policy"]


def test_500_page_hides_details_and_shows_the_request_id(client: TestClient) -> None:
    response = client.get("/test/boom")
    assert response.status_code == 500
    assert "secret internal detail" not in response.text
    assert response.headers["X-Request-ID"] in response.text
    assert response.headers["content-security-policy"]


# ---- performance (U1-P3) ---------------------------------------------------------------


@pytest.mark.parametrize("path", PAGES)
def test_non_ai_pages_respond_within_one_second(client: TestClient, path: str) -> None:
    assert median_response_seconds(client, path) < 1.0
