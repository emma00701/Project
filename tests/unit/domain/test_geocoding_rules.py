"""City input and result selection (BR-G)."""

from __future__ import annotations

import pytest

from closetcast.domain.errors import ValidationFailedError
from closetcast.domain.geocoding_rules import (
    GeoCandidate,
    cache_key,
    normalize_city_input,
    select_result,
    split_query,
)

PARIS_FR = GeoCandidate("Paris", "Île-de-France", "France", 48.85, 2.35)
PARIS_TX = GeoCandidate("Paris", "Texas", "United States", 33.66, -95.55)


def test_normalize_trims_and_collapses() -> None:
    assert normalize_city_input("  São   Paulo ") == "São Paulo"
    assert normalize_city_input("St. John's, Newfoundland") == "St. John's, Newfoundland"


@pytest.mark.parametrize("bad", ["", "   ", "a" * 101, "Paris<script>", "12345", "---", "Paris;"])
def test_normalize_rejects(bad: str) -> None:
    with pytest.raises(ValidationFailedError) as exc:
        normalize_city_input(bad)
    assert exc.value.fields[0].field == "city"
    assert bad.strip() == "" or bad not in exc.value.fields[0].problem


def test_cache_key_lowercases() -> None:
    assert cache_key("New  York") == "new york"


def test_split_query() -> None:
    assert split_query("Paris") == ("Paris", None)
    assert split_query("Paris, Texas, USA") == ("Paris", "Texas")
    assert split_query("Paris,") == ("Paris", None)


def test_select_result() -> None:
    assert select_result([PARIS_FR, PARIS_TX], None) is PARIS_FR
    assert select_result([PARIS_FR, PARIS_TX], "tex") is PARIS_TX
    assert select_result([PARIS_FR, PARIS_TX], "united") is PARIS_TX
    assert select_result([PARIS_FR, PARIS_TX], "Germany") is None
    assert select_result([], None) is None
