"""Curated content and dress-code lookup (U3 BR-DC1, BR-DC2, BR-DC6, BR-PN3, BR-PN5)."""

from __future__ import annotations

import asyncio
import json
import shutil
from importlib import resources
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from closetcast.domain.models import (
    GuidanceSource,
    GuideType,
    PlaceNormSource,
    PlaceType,
)
from closetcast.knowledge.loader import (
    DRESS_CODES_FILE,
    PLACE_NORMS_FILE,
    RECOMMENDATION_ENDING,
    ContentError,
    load_knowledge,
)
from closetcast.tools.dress_codes import (
    DressCodeArgs,
    DressCodeToolResult,
    get_dress_code_guidance,
    make_dress_code_tool,
    parse_guide_type,
)

KNOWLEDGE = load_knowledge()

# The approved table (U3 domain-entities section 4).
LEVELS_AND_JACKETS = {
    GuideType.WHITE_TIE: (5, True),
    GuideType.BLACK_TIE: (5, True),
    GuideType.BLACK_TIE_OPTIONAL: (5, True),
    GuideType.FORMAL_EVENING: (5, True),
    GuideType.COCKTAIL: (4, True),
    GuideType.SEMI_FORMAL: (4, True),
    GuideType.BUSINESS_FORMAL: (4, True),
    GuideType.BUSINESS_CASUAL: (3, True),
    GuideType.SMART_CASUAL: (3, True),
    GuideType.CASUAL: (2, False),
    GuideType.WEDDING_GUEST: (4, True),
    GuideType.GARDEN_PARTY: (3, False),
    GuideType.FUNERAL: (4, True),
    GuideType.JOB_INTERVIEW: (4, True),
    GuideType.RELIGIOUS_SERVICE: (3, False),
    GuideType.GRADUATION: (3, True),
    GuideType.THEATER_CONCERT: (3, True),
    GuideType.BEACH_RESORT: (2, False),
}


@given(st.sampled_from(list(GuideType)))
def test_every_guide_type_resolves_to_curated_guidance(guide_type: GuideType) -> None:
    guidance = get_dress_code_guidance(KNOWLEDGE, guide_type)
    assert guidance is not None
    assert guidance.source is GuidanceSource.CURATED and guidance.type is guide_type
    assert 1 <= guidance.level <= 5
    assert (guidance.level, guidance.jacket_allowed) == LEVELS_AND_JACKETS[guide_type]


@given(st.text(max_size=30))
def test_unknown_text_resolves_to_nothing(text: str) -> None:
    if parse_guide_type(text) is None:
        assert get_dress_code_guidance(KNOWLEDGE, text) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("black_tie", GuideType.BLACK_TIE),
        ("Black tie", GuideType.BLACK_TIE),
        ("  black-tie  optional ", GuideType.BLACK_TIE_OPTIONAL),
        ("Formal / evening", GuideType.FORMAL_EVENING),
        ("tuxedo", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_guide_type(text: str | None, expected: GuideType | None) -> None:
    assert parse_guide_type(text) is expected


def test_religious_service_and_garden_party_wording() -> None:
    religious = KNOWLEDGE.guidance(GuideType.RELIGIOUS_SERVICE)
    assert religious.notes == (
        "Modest attire may be appropriate depending on the venue and religious "
        "tradition. Follow the venue's own guidance."
    )
    garden = KNOWLEDGE.guidance(GuideType.GARDEN_PARTY)
    assert any("grass or uneven ground" in point for point in garden.expected)
    assert "Stiletto heels" in garden.avoid


def test_dress_code_tool_for_u4() -> None:
    tool = make_dress_code_tool(KNOWLEDGE)

    def call(text: str) -> DressCodeToolResult:
        async def go() -> DressCodeToolResult:
            return await tool(DressCodeArgs(guide_type=text))

        return asyncio.run(go())

    found = call("cocktail").guidance
    assert found is not None and found.level == 4
    assert call("space suit").guidance is None


# ------------------------------------------------------------------------ place norms


@given(st.sampled_from(list(PlaceType)))
def test_every_recommendation_ends_with_the_venue_rule(place_type: PlaceType) -> None:
    norms = KNOWLEDGE.norms(place_type, PlaceNormSource.MATCHED, "Somewhere")
    assert norms.recommendation.endswith(RECOMMENDATION_ENDING)
    assert norms.place_type is place_type and norms.venue == "Somewhere"


@pytest.mark.parametrize("source", [PlaceNormSource.NOT_FOUND, PlaceNormSource.UNAVAILABLE])
def test_unidentified_places_get_labeled_generic_guidance(source: PlaceNormSource) -> None:
    norms = KNOWLEDGE.norms(PlaceType.PLACE_OF_WORSHIP, source, "Bob's backyard")
    assert norms.place_type is PlaceType.OTHER
    assert norms.label == "General guidance (place not identified)"
    assert norms.source is source
    assert not norms.worship_allowance


def test_place_of_worship_wording() -> None:
    norms = KNOWLEDGE.norms(PlaceType.PLACE_OF_WORSHIP, PlaceNormSource.MATCHED, None)
    assert "covered shoulders and knees" in norms.recommendation
    assert "hat" not in norms.recommendation.lower()  # the hats point was removed


# ---------------------------------------------------------------------- broken content


@pytest.fixture
def content(tmp_path: Path) -> Path:
    package = resources.files("closetcast.knowledge")
    for name in (DRESS_CODES_FILE, PLACE_NORMS_FILE):
        (tmp_path / name).write_text(package.joinpath(name).read_text("utf-8"), "utf-8")
    return tmp_path


def _edit(folder: Path, name: str, change: object) -> None:
    path = folder / name
    data = json.loads(path.read_text("utf-8"))
    change(data)  # type: ignore[operator]
    path.write_text(json.dumps(data), "utf-8")


def test_a_copy_of_the_content_loads(content: Path) -> None:
    assert load_knowledge(content) == KNOWLEDGE


@pytest.mark.parametrize(
    ("name", "change", "message"),
    [
        (DRESS_CODES_FILE, lambda d: d["entries"].pop(), "missing: ['beach_resort']"),
        (DRESS_CODES_FILE, lambda d: d["entries"].append(d["entries"][0]), "exactly once"),
        (DRESS_CODES_FILE, lambda d: d["entries"][0].update(level=9), "entries.0.level"),
        (DRESS_CODES_FILE, lambda d: d["entries"][0].update(secret="x"), "entries.0.secret"),
        (PLACE_NORMS_FILE, lambda d: d["entries"].pop(0), "missing: ['place_of_worship']"),
        (
            PLACE_NORMS_FILE,
            lambda d: d["entries"][1].update(recommendation="Wear anything."),
            "(not: ['restaurant_bar'])",
        ),
    ],
)
def test_broken_content_stops_startup_with_a_clear_message(
    content: Path, name: str, change: object, message: str
) -> None:
    _edit(content, name, change)
    with pytest.raises(ContentError) as exc:
        load_knowledge(content)
    assert str(exc.value).startswith(name) and message in str(exc.value)
    assert "Wear anything" not in str(exc.value)  # never file contents


def test_unreadable_or_missing_files(content: Path) -> None:
    (content / PLACE_NORMS_FILE).write_text("{not json", "utf-8")
    with pytest.raises(ContentError, match=r"^place_norms\.json: can't be read as JSON"):
        load_knowledge(content)
    shutil.rmtree(content)
    with pytest.raises(ContentError, match=r"^dress_codes\.json"):
        load_knowledge(content)
