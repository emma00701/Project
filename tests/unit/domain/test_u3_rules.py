"""U3 domain rules by example: composition, variety, formality, places, validators.

Worked examples 1 to 13 of the U3 business-logic model (section 7) are marked "Example N".
Examples 8 and 10 involve services and are tested in Step 12.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime

import pytest

from closetcast.domain.composition import (
    CompositionCode,
    OutfitNeeds,
    alternative_differs,
    check_composition,
    missing_categories,
)
from closetcast.domain.formality import Part, formality_issues
from closetcast.domain.models import (
    Category,
    ClosetItem,
    DailyOutput,
    DailyWeather,
    DressCodeGuidance,
    ExceptionKind,
    Freshness,
    GuidanceSource,
    GuideType,
    ItemPair,
    LowConfidenceGuidance,
    MissingCategory,
    OccasionOutput,
    OutfitChoice,
    OutfitException,
    PlaceType,
    TemperatureSensitivity,
    TemperatureUnit,
    WeatherSource,
)
from closetcast.domain.outfit_checks import (
    DailyChecks,
    DayFacts,
    OccasionChecks,
    daily_problems,
    low_confidence_guidance,
    occasion_problems,
    saved_outfit,
)
from closetcast.domain.places import map_place_type, result_tags
from closetcast.domain.variety import recently_worn
from tests.strategies.u3 import item

DAY = date(2026, 12, 14)
NORMAL = TemperatureSensitivity.NORMAL


def weather(high: float, low: float, rain: int | None = 10) -> DailyWeather:
    return DailyWeather(
        day=DAY,
        temp_max_c=high,
        temp_min_c=low,
        precipitation_probability=rain,
        source=WeatherSource.FORECAST,
        freshness=Freshness(fetched_at=datetime(2026, 12, 13, 21, 40, tzinfo=UTC)),
    )


def choice(*ids: int, exceptions: list[OutfitException] | None = None) -> OutfitChoice:
    return OutfitChoice(item_ids=list(ids), explanation="Because.", exceptions=exceptions or [])


def codes(problems: list[str]) -> set[str]:
    """The rule codes in problem texts such as 'primary: OUTERWEAR_NOT_NEEDED: ...'."""
    return {code for text in problems for code in re.findall(r"\b([A-Z][A-Z_]{3,}):", text)}


def curated(guide: GuideType, level: int, jacket: bool) -> DressCodeGuidance:
    return DressCodeGuidance(
        source=GuidanceSource.CURATED, type=guide, name=guide.value, level=level,
        jacket_allowed=jacket,
    )  # fmt: skip


# A small everyday closet.
TEE, SHIRT, JEANS, JEANS2, CHINOS, SNEAKERS, LOAFERS = 1, 2, 3, 4, 5, 6, 7
WOOL_COAT, RAIN_JACKET, BLAZER, CARDIGAN, SCARF = 8, 9, 10, 11, 12
CLOSET: list[ClosetItem] = [
    item(TEE, Category.TOP, formality=1),
    item(SHIRT, Category.TOP, formality=3),
    item(JEANS, Category.BOTTOM, formality=2),
    item(JEANS2, Category.BOTTOM, formality=2),
    item(CHINOS, Category.BOTTOM, formality=3),
    item(SNEAKERS, Category.SHOES, formality=2),
    item(LOAFERS, Category.SHOES, formality=3),
    item(WOOL_COAT, Category.OUTERWEAR, warmth=4, formality=3),
    item(RAIN_JACKET, Category.OUTERWEAR, warmth=2, rain=True, formality=2),
    item(BLAZER, Category.OUTERWEAR, warmth=2, formality=4),
    item(CARDIGAN, Category.OUTERWEAR, warmth=1, formality=3),
    item(SCARF, Category.ACCESSORY),
]


def facts(w: DailyWeather, closet: list[ClosetItem] = CLOSET, **kw: object) -> DayFacts:
    return DayFacts(closet=closet, weather=w, sensitivity=NORMAL, **kw)  # type: ignore[arg-type]


# ------------------------------------------------------------------------ composition


def test_complete_separates_and_dress_outfits_have_no_issues() -> None:
    needs = OutfitNeeds(weather_requires_outerwear=False)
    assert check_composition([TEE, JEANS, SNEAKERS], CLOSET, needs) == []
    assert check_composition([TEE, SHIRT, JEANS, SNEAKERS, SCARF], CLOSET, needs) == []
    dress_closet = [*CLOSET, item(20, Category.DRESS)]
    assert check_composition([20, LOAFERS], dress_closet, needs) == []


@pytest.mark.parametrize(
    ("ids", "expected"),
    [
        ([TEE, JEANS, 20, SNEAKERS], CompositionCode.BOTTOM_AND_DRESS),
        ([TEE, JEANS, CHINOS, SNEAKERS], CompositionCode.TOO_MANY_BOTTOMS),
        ([20, 21, SNEAKERS], CompositionCode.TOO_MANY_DRESSES),
        ([TEE, SHIRT, 22, JEANS, SNEAKERS], CompositionCode.TOO_MANY_TOPS),
        ([TEE, JEANS, SNEAKERS, LOAFERS], CompositionCode.TOO_MANY_SHOES),
        ([TEE, JEANS, SNEAKERS, 30, 31, 32, 33], CompositionCode.TOO_MANY_ACCESSORIES),
        ([TEE, JEANS], CompositionCode.MISSING_SHOES),
        ([TEE, SNEAKERS], CompositionCode.MISSING_BODY),
        ([JEANS, SNEAKERS], CompositionCode.MISSING_TOP),
    ],
)
def test_each_composition_rule(ids: list[int], expected: CompositionCode) -> None:
    closet = [
        *CLOSET,
        item(20, Category.DRESS),
        item(21, Category.DRESS),
        item(22, Category.TOP),
        *(item(i, Category.ACCESSORY) for i in (30, 31, 32, 33)),
    ]
    issues = check_composition(ids, closet, OutfitNeeds(weather_requires_outerwear=False))
    assert [i.code for i in issues] == [expected]


def test_example_3_no_shoes_owned_is_incomplete_not_an_issue() -> None:
    closet = [c for c in CLOSET if c.category is not Category.SHOES]
    needs = OutfitNeeds(weather_requires_outerwear=False)
    assert check_composition([TEE, JEANS], closet, needs) == []
    assert missing_categories([TEE, JEANS], closet) == [MissingCategory.SHOES]


def test_deleted_items_are_not_owned_for_missing_kinds() -> None:
    closet = [
        item(1, Category.TOP),
        item(2, Category.BOTTOM),
        item(3, Category.SHOES, deleted=True),
    ]
    assert check_composition([1, 2], closet, OutfitNeeds(False)) == []
    assert missing_categories([1, 2], closet) == [MissingCategory.SHOES]


def test_two_outerwear_is_too_many_even_when_required() -> None:
    issues = check_composition(
        [TEE, JEANS, SNEAKERS, RAIN_JACKET, WOOL_COAT], CLOSET, OutfitNeeds(True)
    )
    assert [i.code for i in issues] == [CompositionCode.TOO_MANY_OUTERWEAR]


def test_example_12_daily_blazer_on_a_mild_day_is_not_needed() -> None:
    w = weather(20, 14, rain=0)
    output = DailyOutput(primary=choice(SHIRT, CHINOS, LOAFERS, BLAZER), no_alternative_reason="x")
    assert "OUTERWEAR_NOT_NEEDED" in codes(daily_problems(output, DailyChecks(facts(w))))


def test_example_13_business_casual_allows_one_light_layer() -> None:
    w = weather(20, 14, rain=0)
    checks = OccasionChecks(facts(w), curated(GuideType.BUSINESS_CASUAL, 3, jacket=True))
    output = OccasionOutput(outfit=choice(SHIRT, CHINOS, LOAFERS, BLAZER))
    assert occasion_problems(output, checks) == []
    without = OccasionOutput(outfit=choice(SHIRT, CHINOS, LOAFERS))
    assert occasion_problems(without, checks) == []  # never required


def test_light_layer_allowance_never_allows_a_coat() -> None:
    issues = check_composition(
        [SHIRT, CHINOS, LOAFERS, WOOL_COAT], CLOSET, OutfitNeeds(False, light_layer_allowed=True)
    )
    assert [i.code for i in issues] == [CompositionCode.OUTERWEAR_NOT_NEEDED]


def test_alternative_must_change_a_core_item() -> None:
    assert not alternative_differs([TEE, JEANS, SNEAKERS], [JEANS, TEE, SNEAKERS, SCARF], CLOSET)
    assert not alternative_differs([TEE, JEANS, SNEAKERS], [TEE, JEANS, SNEAKERS, BLAZER], CLOSET)
    assert alternative_differs([TEE, JEANS, SNEAKERS], [TEE, JEANS2, SNEAKERS], CLOSET)


# ----------------------------------------------------------------------------- variety


def test_recently_worn_window_excludes_the_day_itself() -> None:
    log = [
        (date(2026, 12, 10), 1),  # day - 4: outside
        (date(2026, 12, 11), 2),  # day - 3: inside
        (date(2026, 12, 13), 3),  # day - 1: inside
        (date(2026, 12, 14), 4),  # the day: outside
        (date(2026, 12, 15), 5),  # later: outside
    ]
    assert recently_worn(log, DAY) == {2, 3}


def test_example_4_recently_worn_jeans_and_only_rain_jacket() -> None:
    w = weather(16, 13, rain=80)
    checks = DailyChecks(facts(w), recently_worn=frozenset({JEANS, RAIN_JACKET}))
    with_jeans = DailyOutput(
        primary=choice(TEE, JEANS, SNEAKERS, RAIN_JACKET), no_alternative_reason="x"
    )
    problems = daily_problems(with_jeans, checks)
    assert len(problems) == 1 and f"item {JEANS}" in problems[0]  # JEANS2 is free
    other_jeans = DailyOutput(
        primary=choice(TEE, JEANS2, SNEAKERS, RAIN_JACKET), no_alternative_reason="x"
    )
    assert daily_problems(other_jeans, checks) == []  # rain jacket: case (a)


def test_a_recently_worn_exception_is_accepted_and_shown() -> None:
    w = weather(16, 13, rain=0)
    checks = DailyChecks(facts(w), recently_worn=frozenset({JEANS}))
    reason = OutfitException(kind=ExceptionKind.RECENTLY_WORN, item_ids=[JEANS], reason="Fits best")
    output = DailyOutput(
        primary=choice(TEE, JEANS, SNEAKERS, exceptions=[reason]), no_alternative_reason="x"
    )
    assert daily_problems(output, checks) == []


def test_an_exception_for_nothing_is_a_problem() -> None:
    w = weather(16, 13, rain=0)
    reason = OutfitException(kind=ExceptionKind.RECENTLY_WORN, item_ids=[TEE], reason="r")
    output = DailyOutput(
        primary=choice(TEE, JEANS, SNEAKERS, exceptions=[reason]), no_alternative_reason="x"
    )
    assert "EXCEPTION_NOT_NEEDED" in codes(daily_problems(output, DailyChecks(facts(w))))


def test_disliked_pair_needs_an_exception_in_the_primary_only() -> None:
    w = weather(16, 13, rain=0)
    pair = ItemPair(TEE, JEANS)
    checks = DailyChecks(facts(w, disliked=frozenset({pair})))
    output = DailyOutput(
        primary=choice(TEE, JEANS, SNEAKERS), alternative=choice(TEE, JEANS, LOAFERS)
    )
    problems = daily_problems(output, checks)
    assert [p.split(": ")[1] for p in problems] == ["DISLIKED_PAIR"]
    assert problems[0].startswith("primary")


def test_example_5_regenerate_with_the_same_items_is_always_a_problem() -> None:
    w = weather(16, 13, rain=0)
    previous = frozenset({TEE, JEANS, SNEAKERS})
    output = DailyOutput(primary=choice(SNEAKERS, TEE, JEANS), no_alternative_reason="x")
    regenerate = DailyChecks(facts(w), previous_primary=previous)
    assert "SAME_AS_PREVIOUS" in codes(daily_problems(output, regenerate))
    refine = DailyChecks(facts(w))  # BR-RF3: no different-outfit rule
    assert daily_problems(output, refine) == []


# ---------------------------------------------------------------------------- weather


def test_example_1_coat_on_a_hot_day() -> None:
    w = weather(30, 20, rain=10)
    output = DailyOutput(primary=choice(TEE, JEANS, SNEAKERS, WOOL_COAT), no_alternative_reason="x")
    found = codes(daily_problems(output, DailyChecks(facts(w))))
    assert {"OUTERWEAR_NOT_NEEDED", "COAT_TOO_WARM"} <= found


def test_example_2_rain_without_a_rain_layer_is_a_note_not_a_problem() -> None:
    closet = [c for c in CLOSET if not c.rain_suitable]
    w = weather(18, 14, rain=70)
    output = DailyOutput(primary=choice(TEE, JEANS, SNEAKERS), no_alternative_reason="x")
    f = facts(w, closet)
    # the closet has non-rain outerwear only, so U1 reports the unmet need, no violation
    assert daily_problems(output, DailyChecks(f)) == []
    saved = saved_outfit(output.primary, f, TemperatureUnit.CELSIUS)
    assert saved.weather_notes == ("70% chance of rain: you have no rain layer",)


# --------------------------------------------------------------------------- formality


def test_example_6_black_tie_with_nothing_formal_enough() -> None:
    w = weather(20, 15, rain=0)
    checks = OccasionChecks(facts(w), curated(GuideType.BLACK_TIE, 5, jacket=True))
    output = OccasionOutput(outfit=choice(SHIRT, CHINOS, LOAFERS, BLAZER))
    assert occasion_problems(output, checks) == []  # the most formal owned: allowed
    saved = saved_outfit(output.outfit, checks.facts, TemperatureUnit.CELSIUS, level=5)
    assert saved.below_dress_code is True


def test_a_casual_item_with_a_better_owned_option_is_a_problem() -> None:
    w = weather(20, 15, rain=0)
    checks = OccasionChecks(facts(w), curated(GuideType.BUSINESS_CASUAL, 3, jacket=True))
    output = OccasionOutput(outfit=choice(TEE, CHINOS, LOAFERS))
    assert "BELOW_DRESS_CODE" in codes(occasion_problems(output, checks))


def test_example_7_refinement_flags_instead_of_failing() -> None:
    w = weather(20, 15, rain=0)
    saved_guidance = curated(GuideType.BUSINESS_CASUAL, 3, jacket=True)
    checks = OccasionChecks(facts(w), saved_guidance, refine=True)
    output = OccasionOutput(outfit=choice(TEE, CHINOS, LOAFERS))
    assert occasion_problems(output, checks) == []
    saved = saved_outfit(output.outfit, checks.facts, TemperatureUnit.CELSIUS, level=3)
    assert saved.below_dress_code is True


def test_formality_parts() -> None:
    result = formality_issues([TEE, CHINOS, SNEAKERS], CLOSET, level=4)
    assert {(i.item_id, i.part, i.allowed) for i in result.issues} == {
        (TEE, Part.BODY, False),  # SHIRT (3) meets 4 - 1
        (SNEAKERS, Part.SHOES, False),  # LOAFERS (3) meets 4 - 1
    }


def test_example_11_low_confidence_guidance_sets_the_level() -> None:
    w = weather(20, 15, rain=0)
    checks = OccasionChecks(facts(w), guidance=None)
    guidance = LowConfidenceGuidance(level=4, summary="Leaning formal.", expected=[], avoid=[])
    casual = OccasionOutput(outfit=choice(TEE, JEANS, SNEAKERS), guidance=guidance)
    assert "BELOW_DRESS_CODE" in codes(occasion_problems(casual, checks))
    missing = OccasionOutput(outfit=choice(SHIRT, CHINOS, LOAFERS))
    assert "GUIDANCE_REQUIRED" in codes(occasion_problems(missing, checks))
    saved = low_confidence_guidance(guidance, None)
    assert (saved.source, saved.name, saved.level) == (
        GuidanceSource.LLM_LOW_CONFIDENCE,
        "Event guidance",
        4,
    )


def test_guidance_is_never_accepted_with_curated_or_in_refinement() -> None:
    w = weather(20, 15, rain=0)
    guidance = LowConfidenceGuidance(level=2, summary="s", expected=[], avoid=[])
    output = OccasionOutput(outfit=choice(SHIRT, CHINOS, LOAFERS), guidance=guidance)
    with_curated = OccasionChecks(facts(w), curated(GuideType.CASUAL, 2, jacket=False))
    assert "GUIDANCE_NOT_EXPECTED" in codes(occasion_problems(output, with_curated))
    refine = OccasionChecks(facts(w), guidance=None, refine=True)
    assert "GUIDANCE_NOT_EXPECTED" in codes(occasion_problems(output, refine))


# ------------------------------------------------------------------------------ places


def test_example_9_place_of_worship_allows_a_light_cardigan_not_a_coat() -> None:
    w = weather(28, 20, rain=0)
    guide = curated(GuideType.SMART_CASUAL, 3, jacket=False)  # no jacket from the guide
    plain = OccasionChecks(facts(w), guide)
    worship = OccasionChecks(facts(w), guide, worship_allowance=True)
    cardigan = OccasionOutput(outfit=choice(SHIRT, CHINOS, LOAFERS, CARDIGAN))
    assert "OUTERWEAR_NOT_NEEDED" in codes(occasion_problems(cardigan, plain))
    assert occasion_problems(cardigan, worship) == []
    coat = OccasionOutput(outfit=choice(SHIRT, CHINOS, LOAFERS, WOOL_COAT))
    assert {"OUTERWEAR_NOT_NEEDED", "COAT_TOO_WARM"} <= codes(occasion_problems(coat, worship))


def test_religious_service_guide_alone_gives_no_allowance() -> None:
    w = weather(28, 20, rain=0)
    checks = OccasionChecks(facts(w), curated(GuideType.RELIGIOUS_SERVICE, 3, jacket=False))
    cardigan = OccasionOutput(outfit=choice(SHIRT, CHINOS, LOAFERS, CARDIGAN))
    assert "OUTERWEAR_NOT_NEEDED" in codes(occasion_problems(cardigan, checks))


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        ([("amenity", "place_of_worship")], PlaceType.PLACE_OF_WORSHIP),
        ([("tourism", "attraction"), ("building", "church")], PlaceType.PLACE_OF_WORSHIP),
        ([("amenity", "pub")], PlaceType.RESTAURANT_BAR),
        ([("tourism", "museum")], PlaceType.MUSEUM_GALLERY),
        ([("amenity", "arts_centre")], PlaceType.MUSEUM_GALLERY),
        ([("amenity", "theatre")], PlaceType.THEATER_CONCERT),
        ([("natural", "beach")], PlaceType.BEACH),
        ([("leisure", "park")], PlaceType.PARK_OUTDOORS),
        ([("boundary", "national_park")], PlaceType.PARK_OUTDOORS),
        ([("office", "company")], PlaceType.OFFICE_GOVERNMENT),
        ([("amenity", "townhall")], PlaceType.OFFICE_GOVERNMENT),
        ([("shop", "clothes")], PlaceType.OTHER),
        ([], PlaceType.OTHER),
    ],
)
def test_place_mapping(tags: list[tuple[str, str]], expected: PlaceType) -> None:
    assert map_place_type(tags) is expected


def test_result_tags_reads_main_class_then_extras() -> None:
    result = {
        "category": "tourism",
        "type": "attraction",
        "extratags": {"building": "church", "wikidata": "Q48435", "amenity": "place_of_worship"},
    }
    assert result_tags(result) == [
        ("tourism", "attraction"),
        ("amenity", "place_of_worship"),
        ("building", "church"),
    ]
    assert map_place_type(result_tags(result)) is PlaceType.PLACE_OF_WORSHIP
