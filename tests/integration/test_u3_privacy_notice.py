"""Privacy notice v2 (U3-S7; U1 BR-N4): the OpenStreetMap line, and accepting again."""

from __future__ import annotations

import pytest
from starlette.testclient import TestClient

from closetcast.domain.errors import PrivacyNoticeRequiredError
from tests.support.a11y import check_page


def container_of(client: TestClient):  # type: ignore[no-untyped-def]
    return client.app.state.container  # type: ignore[attr-defined]


def test_notice_page_lists_openstreetmap(client: TestClient) -> None:
    page = client.get("/privacy-notice").text
    assert 'data-testid="privacy-other-services"' in page
    assert "OpenStreetMap (Nominatim)" in page
    assert "Notice version 2" in page
    assert check_page(page) == []


def test_accepting_version_1_is_not_enough_for_ai_actions(client: TestClient) -> None:
    """A user who accepted v1 must accept v2 before the next AI action (BR-N4)."""
    container = container_of(client)
    container.profiles.acknowledge_notice(1)
    assert container.privacy.is_acknowledged() is False
    with pytest.raises(PrivacyNoticeRequiredError):
        container.privacy.require_acknowledged()
    assert 'data-testid="privacy-accept-button"' in client.get("/privacy-notice").text
    container.privacy.acknowledge()
    container.privacy.require_acknowledged()
