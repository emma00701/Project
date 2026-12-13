"""Privacy notice content and safe_next (BR-N; US-9.1)."""

from __future__ import annotations

import pytest

from closetcast.domain.privacy import NOTICE, safe_next


def test_notice_version_and_items() -> None:
    assert NOTICE.version == 2  # U3-S7: version 2 adds the OpenStreetMap line
    assert len(NOTICE.items_sent) == 6
    assert any("photos" in text for text in NOTICE.items_sent)


def test_notice_names_openstreetmap_for_venues() -> None:
    """U3-S7: venue lookups are disclosed before any can happen."""
    assert NOTICE.other_services == (
        "Venue names you enter for events, with their city, are looked up on "
        "OpenStreetMap (Nominatim).",
    )


@pytest.mark.parametrize("path", ["/", "/closet", "/trips/3?tab=days", "/a/b#c"])
def test_safe_next_keeps_local_paths(path: str) -> None:
    assert safe_next(path) == path


@pytest.mark.parametrize(
    "path",
    [
        None,
        "",
        "closet",
        "//evil.example",
        "https://evil.example/",
        "/\\evil.example",
        "/ok\r\nSet-Cookie: x",
        "/ok\x7f",
        "/" + "a" * 500,
    ],
)
def test_safe_next_rejects(path: str | None) -> None:
    assert safe_next(path) == "/"
