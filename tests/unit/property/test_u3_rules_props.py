"""U3 domain properties (PBT-01 to PBT-05; U3 business-logic-model section 8)."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta

from hypothesis import given
from hypothesis import strategies as st

from closetcast.domain.composition import (
    CompositionCode,
    OutfitNeeds,
    check_composition,
    missing_categories,
)
from closetcast.domain.formality import formality_issues
from closetcast.domain.gaps import detect_gaps
from closetcast.domain.models import (
    Category,
    ClosetItem,
    DailyOutput,
    DailyWeather,
    DayNeeds,
    DressCodeGuidance,
    ExceptionKind,
    Freshness,
    GapType,
    GuidanceSource,
    GuideType,
    LowConfidenceGuidance,
    MissingCategory,
    OccasionOutput,
    OutfitChoice,
    OutfitException,
    PlaceType,
    PlanKind,
    PlanRef,
    TemperatureSensitivity,
    TemperatureUnit,
    WeatherSource,
)
from closetcast.domain.outfit_checks import (
    DailyChecks,
    DayFacts,
    OccasionChecks,
    daily_problems,
    occasion_problems,
    saved_outfit,
)
from closetcast.domain.places import map_place_type
from closetcast.domain.variety import recently_worn
from tests.strategies.u3 import item, osm_tags, valid_outfits, worn_entries

DAY = date(2026, 12, 14)
MILD = DailyWeather(
    day=DAY,
    temp_max_c=20,
    temp_min_c=14,
    precipitation_probability=0,
    source=WeatherSource.FORECAST,
    freshness=Freshness(fetched_at=datetime(2026, 12, 13, tzinfo=UTC)),
)
NO_OUTERWEAR = OutfitNeeds(weather_requires_outerwear=False)


def choice(ids: list[int], exceptions: list[OutfitException] | None = None) -> OutfitChoice:
    return OutfitChoice(item_ids=ids, explanation="e", exceptions=exceptions or [])


def codes(problems: list[str]) -> list[str]:
    return [code for text in problems for code in re.findall(r"\b([A-Z][A-Z_]{3,}):", text)]


# ------------------------------------------------------------------------- composition


@given(valid_outfits(outerwear=False))
def test_well_formed_outfits_have_no_issues(case: tuple[list[ClosetItem], list[int]]) -> None:
    closet, ids = case
    assert check_composition(ids, closet, NO_OUTERWEAR) == []
    assert check_composition(ids, closet, OutfitNeeds(True)) == []


@given(valid_outfits(outerwear=True), st.booleans())
def test_outerwear_is_allowed_only_when_permitted(
    case: tuple[list[ClosetItem], list[int]], required: bool
) -> None:
    closet, ids = case
    issues = [i.code for i in check_composition(ids, closet, OutfitNeeds(required))]
    assert (CompositionCode.OUTERWEAR_NOT_NEEDED in issues) is (not required)
    light = check_composition(ids, closet, OutfitNeeds(False, light_layer_allowed=True))
    assert light == []  # one light layer under the allowance is never an issue


@given(valid_outfits(outerwear=True, light=False))
def test_a_coat_is_never_allowed_by_the_light_layer_allowance(
    case: tuple[list[ClosetItem], list[int]],
) -> None:
    closet, ids = case
    issues = check_composition(ids, closet, OutfitNeeds(False, light_layer_allowed=True))
    assert [i.code for i in issues] == [CompositionCode.OUTERWEAR_NOT_NEEDED]


@given(valid_outfits(), st.booleans(), st.randoms(use_true_random=False))
def test_order_does_not_matter_and_the_allowance_never_adds_issues(
    case: tuple[list[ClosetItem], list[int]], required: bool, rnd: object
) -> None:
    closet, ids = case
    shuffled = list(ids)
    rnd.shuffle(shuffled)  # type: ignore[attr-defined]
    base = check_composition(ids, closet, OutfitNeeds(required))
    assert [i.code for i in check_composition(shuffled, closet, OutfitNeeds(required))] == [
        i.code for i in base
    ]
    allowed = check_composition(ids, closet, OutfitNeeds(required, light_layer_allowed=True))
    assert {i.code for i in allowed} <= {i.code for i in base}


_KIND = {
    MissingCategory.SHOES: ({Category.SHOES}, CompositionCode.MISSING_SHOES),
    MissingCategory.BODY: ({Category.BOTTOM, Category.DRESS}, CompositionCode.MISSING_BODY),
}


@given(valid_outfits(outerwear=False), st.sampled_from(list(_KIND)), st.booleans())
def test_removing_a_required_kind(
    case: tuple[list[ClosetItem], list[int]], kind: MissingCategory, still_owned: bool
) -> None:
    """Owned: the matching MISSING_* issue. Not owned: listed as missing instead."""
    closet, ids = case
    categories, code = _KIND[kind]
    by_id = {i.id: i for i in closet}
    kept = [i for i in ids if by_id[i].category not in categories]
    others = [i for i in closet if i.category not in categories]
    spare = item(500, next(iter(sorted(categories))))
    shown = others + ([spare] if still_owned else [])
    issues = [i.code for i in check_composition(kept, shown, NO_OUTERWEAR)]
    if still_owned:
        assert code in issues
        assert kind not in missing_categories(kept, shown)
    else:
        assert code not in issues
        assert kind in missing_categories(kept, shown)


# ----------------------------------------------------------------------------- variety


@given(worn_entries, st.dates(min_value=date(2026, 11, 1), max_value=date(2027, 1, 31)))
def test_recently_worn_matches_its_definition(entries: list[tuple[date, int]], day: date) -> None:
    expected = {i for d, i in entries if day - timedelta(days=3) <= d <= day - timedelta(days=1)}
    assert recently_worn(entries, day) == expected
    later_only = {i for d, i in entries if d >= day} - {i for d, i in entries if d < day}
    assert not later_only & recently_worn(entries, day)  # the day itself never counts
    assert recently_worn(entries, day, 3) <= recently_worn(entries, day, 5)
    assert recently_worn(entries + entries, day) == recently_worn(entries, day)
    assert recently_worn(list(reversed(entries)), day) == recently_worn(entries, day)


# ------------------------------------------------------------------------ daily checks


def _facts(closet: list[ClosetItem]) -> DayFacts:
    return DayFacts(closet=closet, weather=MILD, sensitivity=TemperatureSensitivity.NORMAL)


@given(valid_outfits(outerwear=False))
def test_recently_worn_with_a_free_alternative_needs_an_exception(
    case: tuple[list[ClosetItem], list[int]],
) -> None:
    closet, ids = case
    by_id = {i.id: i for i in closet}
    worn = next(i for i in ids if by_id[i].category is not Category.ACCESSORY)
    free = item(900, by_id[worn].category)
    full = [*closet, free]
    checks = DailyChecks(_facts(full), recently_worn=frozenset({worn}))
    output = DailyOutput(primary=choice(ids), no_alternative_reason="only one")
    assert codes(daily_problems(output, checks)) == ["RECENTLY_WORN"]
    excuse = OutfitException(kind=ExceptionKind.RECENTLY_WORN, item_ids=[worn], reason="r")
    excused = DailyOutput(primary=choice(ids, [excuse]), no_alternative_reason="only one")
    assert daily_problems(excused, checks) == []


@given(valid_outfits(outerwear=False), st.sampled_from([Category.ACCESSORY, Category.OUTERWEAR]))
def test_an_alternative_changing_only_accessories_or_outerwear_is_a_problem(
    case: tuple[list[ClosetItem], list[int]], extra: Category
) -> None:
    closet, ids = case
    added = item(901, extra, warmth=1)
    by_id = {i.id: i for i in closet}
    base = [i for i in ids if by_id[i].category is not Category.ACCESSORY]
    output = DailyOutput(primary=choice(ids), alternative=choice([*base, added.id]))
    problems = daily_problems(output, DailyChecks(_facts([*closet, added])))
    assert "SAME_CORE_ITEMS" in codes(problems)


@given(valid_outfits(outerwear=False), st.randoms(use_true_random=False))
def test_regenerate_must_differ_but_refinement_need_not(
    case: tuple[list[ClosetItem], list[int]], rnd: object
) -> None:
    closet, ids = case
    shuffled = list(ids)
    rnd.shuffle(shuffled)  # type: ignore[attr-defined]
    output = DailyOutput(primary=choice(shuffled), no_alternative_reason="only one")
    regenerate = DailyChecks(_facts(closet), previous_primary=frozenset(ids))
    assert codes(daily_problems(output, regenerate)) == ["SAME_AS_PREVIOUS"]
    assert daily_problems(output, DailyChecks(_facts(closet))) == []


# --------------------------------------------------------------------------- formality

_CORE = [Category.TOP, Category.BOTTOM, Category.SHOES]


@st.composite
def formal_closets(draw: st.DrawFn) -> tuple[list[ClosetItem], list[int], int]:
    level = draw(st.integers(1, 5))
    closet = [
        item(n, category, formality=draw(st.integers(1, 5)))
        for n, category in enumerate(
            draw(st.lists(st.sampled_from([*_CORE, Category.DRESS]), min_size=1, max_size=10)),
            start=1,
        )
    ]
    ids = draw(st.lists(st.sampled_from([i.id for i in closet]), min_size=1, unique=True))
    return closet, ids, level


@given(formal_closets())
def test_items_within_one_level_are_never_issues(
    case: tuple[list[ClosetItem], list[int], int],
) -> None:
    closet, ids, level = case
    by_id = {i.id: i for i in closet}
    result = formality_issues(ids, closet, level)
    flagged = {issue.item_id for issue in result.issues}
    assert flagged == {i for i in ids if by_id[i].formality < level - 1}
    for issue in result.issues:
        best = max(i.formality for i in closet if i.category is by_id[issue.item_id].category)
        if best > issue.formality:
            assert not issue.allowed  # a more formal owned option exists


@given(formal_closets())
def test_formality_agrees_with_u2_gaps(case: tuple[list[ClosetItem], list[int], int]) -> None:
    """Oracle: if the most formal owned items still can't meet the level, U2 reports a
    formality gap for the same needs."""
    closet, _, level = case
    best_ids = [
        max((i for i in closet if i.category is c), key=lambda i: i.formality).id
        for c in (*_CORE, Category.DRESS)
        if any(i.category is c for i in closet)
    ]
    result = formality_issues(best_ids, closet, level)
    allowed_any = any(issue.allowed for issue in result.issues)
    needs = DayNeeds(
        plan=PlanRef(kind=PlanKind.OCCASION, id=1, label="e"), day=DAY, formality=level
    )
    formality_gap = any(g.type is GapType.FORMALITY for g in detect_gaps([needs], closet))
    if allowed_any:
        assert formality_gap


# ------------------------------------------------------------------------------ places


@given(osm_tags)
def test_place_mapping_is_total_and_worship_first(tags: list[tuple[str, str]]) -> None:
    result = map_place_type(tags)
    assert result in set(PlaceType)
    if ("amenity", "place_of_worship") in tags:
        assert result is PlaceType.PLACE_OF_WORSHIP


@given(st.lists(st.tuples(st.sampled_from(["shop", "x"]), st.text(max_size=8)), max_size=4))
def test_unknown_tags_are_other(tags: list[tuple[str, str]]) -> None:
    assert map_place_type(tags) is PlaceType.OTHER


# ---------------------------------------------------------------- occasion refinement


@given(valid_outfits(outerwear=False), st.integers(1, 5), st.integers(1, 5))
def test_refinement_never_accepts_guidance_and_keeps_the_saved_level(
    case: tuple[list[ClosetItem], list[int]], saved_level: int, offered_level: int
) -> None:
    closet, ids = case
    saved = DressCodeGuidance(
        source=GuidanceSource.CURATED, type=GuideType.SMART_CASUAL, name="n", level=saved_level
    )
    checks = OccasionChecks(_facts(closet), saved, refine=True)
    offered = LowConfidenceGuidance(level=offered_level, summary="s", expected=[], avoid=[])
    with_guidance = OccasionOutput(outfit=choice(ids), guidance=offered)
    assert "GUIDANCE_NOT_EXPECTED" in codes(occasion_problems(with_guidance, checks))
    flagged = saved_outfit(choice(ids), checks.facts, TemperatureUnit.CELSIUS, saved_level)
    expected = formality_issues(ids, closet, saved_level).below_dress_code
    assert flagged.below_dress_code is expected
