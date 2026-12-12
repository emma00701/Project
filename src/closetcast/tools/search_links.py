"""Web search links for gap suggestions (BR-X4, FR-7.3). No site is contacted."""

from __future__ import annotations

from collections.abc import Sequence
from urllib.parse import urlencode

SEARCH_URL = "https://www.google.com/search"


def build_search_link(title: str, attributes: Sequence[str]) -> str:
    """Pass only template text: whatever is given here is sent to the search site."""
    return f"{SEARCH_URL}?{urlencode({'q': ' '.join([title, *attributes])})}"
