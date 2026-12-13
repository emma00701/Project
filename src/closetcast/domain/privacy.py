"""Privacy notice content and the safe return path (BR-N1, BR-N5; US-9.1)."""

from __future__ import annotations

from closetcast.domain.models import PrivacyNotice

NOTICE = PrivacyNotice(
    version=2,  # U3-S7: version 2 adds the OpenStreetMap line, so it is accepted again
    items_sent=(
        "Clothing photos you upload (for tagging)",
        "Itinerary text and PDFs you paste or upload",
        "Event descriptions",
        'The "my plans" text you write for a daily outfit',
        "Feedback you give when refining a plan",
        "The tags of your closet items and a summary of your style profile, "
        "used to make recommendations",
    ),
    other_services=(
        "Venue names you enter for events, with their city, are looked up on "
        "OpenStreetMap (Nominatim).",
    ),
)

MAX_NEXT_LENGTH = 500


def safe_next(path: str | None) -> str:
    """Return ``path`` only if it is a local path starting with a single "/" (BR-N5)."""
    if not path or len(path) > MAX_NEXT_LENGTH:
        return "/"
    if not path.startswith("/") or path.startswith("//"):
        return "/"
    if "\\" in path or any(ord(ch) < 32 or ord(ch) == 127 for ch in path):
        return "/"
    return path
