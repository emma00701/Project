"""Validators for U3's agent output, and the fields derived after validation.

U3 BR-AV, BR-AL, BR-VA, BR-DP, BR-RG3, BR-RF3 to BR-RF5, BR-DC5, BR-FO. Pure functions.
Every problem for one output is returned together, so one retry can fix all of them
(U1 BR-V3). Problem texts carry rule codes and item IDs only, never user text (BR-AV4).
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import dataclass

from closetcast.domain.composition import (
    OutfitNeeds,
    alternative_differs,
    check_composition,
    missing_categories,
)
from closetcast.domain.formality import formality_issues
from closetcast.domain.models import (
    Category,
    ClosetItem,
    DailyOutput,
    DailyWeather,
    DressCodeGuidance,
    ExceptionKind,
    GuidanceSource,
    ItemPair,
    LowConfidenceGuidance,
    OccasionOutput,
    Outfit,
    OutfitChoice,
    OutfitException,
    SavedOutfit,
    TemperatureSensitivity,
    TemperatureUnit,
    WeatherNeedKind,
    WeatherNeeds,
)
from closetcast.domain.outfits import outfit_problems, owned_ids
from closetcast.domain.weather_rules import check_weather_fit, weather_needs

LOW_CONFIDENCE_NAME = "Event guidance"


@dataclass(frozen=True)
class DayFacts:
    """What every U3 validator needs about the closet and the day."""

    closet: Sequence[ClosetItem]
    weather: DailyWeather
    sensitivity: TemperatureSensitivity
    disliked: frozenset[ItemPair] = frozenset()

    @property
    def needs(self) -> WeatherNeeds:
        return weather_needs(self.weather, self.sensitivity)


@dataclass(frozen=True)
class DailyChecks:
    facts: DayFacts
    recently_worn: frozenset[int] = frozenset()
    previous_primary: frozenset[int] | None = None  # Regenerate only (BR-RG3)


@dataclass(frozen=True)
class OccasionChecks:
    facts: DayFacts
    guidance: DressCodeGuidance | None  # None: the agent must provide it (BR-DC4)
    worship_allowance: bool = False
    refine: bool = False


# ------------------------------------------------------------------------ shared checks


def _hard_problems(choice: OutfitChoice, facts: DayFacts, needs: OutfitNeeds) -> list[str]:
    """Ownership (U1), composition (BR-CO) and weather violations (U1)."""
    problems = outfit_problems(choice.as_outfit(), owned_ids(facts.closet))
    problems += [str(i) for i in check_composition(choice.item_ids, facts.closet, needs)]
    fit = check_weather_fit(choice.as_outfit(), facts.closet, facts.weather, facts.sensitivity)
    problems += [f"{v.code.value}: {v.message}" for v in fit.violations]
    return problems


def _free_alternative(item: ClosetItem, facts: DayFacts, recently: Collection[int]) -> bool:
    """BR-VA3 (a): another non-deleted, not recently worn, suitable item of the category."""
    needs = facts.needs
    for other in facts.closet:
        if other.deleted or other.id == item.id or other.id in recently:
            continue
        if other.category is not item.category:
            continue
        if item.category is Category.OUTERWEAR and needs.outerwear_required:
            alone = Outfit(item_ids=[other.id], explanation="check")
            if check_weather_fit(alone, facts.closet, facts.weather, facts.sensitivity).violations:
                continue
        return True
    return False


def _pairs_in(item_ids: Iterable[int], disliked: Iterable[ItemPair]) -> list[ItemPair]:
    ids = set(item_ids)
    return sorted(pair for pair in disliked if pair.low in ids and pair.high in ids)


def _excused(choice: OutfitChoice, kind: ExceptionKind) -> set[frozenset[int]]:
    return {frozenset(e.item_ids) for e in choice.exceptions if e.kind is kind}


def _soft_problems(
    choice: OutfitChoice,
    facts: DayFacts,
    recently: Collection[int] | None,
) -> list[str]:
    """Recently worn (daily primary only, when ``recently`` is given) and disliked pairs.

    Each break needs a matching exception; each exception must match a real break
    (BR-AV3, BR-VA3, BR-DP2).
    """
    problems: list[str] = []
    in_outfit = set(choice.item_ids)
    by_id = {item.id: item for item in facts.closet}
    excused_worn = _excused(choice, ExceptionKind.RECENTLY_WORN)
    excused_pairs = _excused(choice, ExceptionKind.DISLIKED_PAIR)

    breaks: set[frozenset[int]] = set()
    if recently is not None:
        for item_id in sorted(in_outfit & set(recently)):
            item = by_id.get(item_id)
            if item is None:
                continue
            key = frozenset({item_id})
            if key in excused_worn:
                breaks.add(key)
            elif _free_alternative(item, facts, recently):
                problems.append(
                    f"RECENTLY_WORN: item {item_id} was worn in the last 3 days and the "
                    "closet has another suitable one; swap it or give a recently_worn "
                    "exception"
                )
    for pair in _pairs_in(in_outfit, facts.disliked):
        key = frozenset(pair)
        if key in excused_pairs:
            breaks.add(key)
        else:
            problems.append(
                f"DISLIKED_PAIR: items {pair.low} and {pair.high} were rated down together; "
                "change one or give a disliked_pair exception"
            )

    for exception in choice.exceptions:
        key = frozenset(exception.item_ids)
        valid_worn = exception.kind is ExceptionKind.RECENTLY_WORN and recently is not None
        valid = key in breaks and (valid_worn or exception.kind is ExceptionKind.DISLIKED_PAIR)
        if not valid or not key <= in_outfit:
            problems.append(
                f"EXCEPTION_NOT_NEEDED: the {exception.kind.value} exception for items "
                f"{sorted(key)} doesn't match a rule this outfit breaks; remove it"
            )
    return problems


def _prefixed(role: str, problems: Iterable[str]) -> list[str]:
    return [f"{role}: {p}" for p in problems]


# --------------------------------------------------------------------------- daily


def daily_problems(output: DailyOutput, checks: DailyChecks) -> list[str]:
    facts = checks.facts
    needs = OutfitNeeds(weather_requires_outerwear=facts.needs.outerwear_required)
    primary, alternative = output.primary, output.alternative

    problems = _prefixed("primary", _hard_problems(primary, facts, needs))
    problems += _prefixed("primary", _soft_problems(primary, facts, checks.recently_worn))
    if alternative is not None:
        problems += _prefixed("alternative", _hard_problems(alternative, facts, needs))
        if alternative.exceptions:
            problems.append(
                "alternative: EXCEPTION_NOT_NEEDED: exceptions apply to the primary only"
            )
        if not alternative_differs(primary.item_ids, alternative.item_ids, facts.closet):
            problems.append(
                "alternative: SAME_CORE_ITEMS: the alternative must change a top, the "
                "bottom or dress, or the shoes"
            )
    if checks.previous_primary is not None and set(primary.item_ids) == set(
        checks.previous_primary
    ):
        problems.append(
            "primary: SAME_AS_PREVIOUS: suggest a different outfit than the previous "
            f"primary {sorted(checks.previous_primary)}"
        )
    return problems


def daily_validator(checks: DailyChecks) -> Callable[[DailyOutput], list[str]]:
    return lambda output: daily_problems(output, checks)


# ------------------------------------------------------------------------- occasion


def occasion_level(checks: OccasionChecks, output: OccasionOutput) -> int | None:
    if checks.guidance is not None:
        return checks.guidance.level
    return output.guidance.level if output.guidance is not None else None


def occasion_needs(checks: OccasionChecks) -> OutfitNeeds:
    jacket = checks.guidance.jacket_allowed if checks.guidance is not None else False
    return OutfitNeeds(
        weather_requires_outerwear=checks.facts.needs.outerwear_required,
        light_layer_allowed=jacket or checks.worship_allowance,
    )


def occasion_problems(output: OccasionOutput, checks: OccasionChecks) -> list[str]:
    facts = checks.facts
    problems: list[str] = []
    if checks.refine:
        if output.guidance is not None:
            problems.append("GUIDANCE_NOT_EXPECTED: refinement keeps the saved guidance")
    elif checks.guidance is None and output.guidance is None:
        problems.append("GUIDANCE_REQUIRED: no guide type was chosen, so give guidance")
    elif checks.guidance is not None and output.guidance is not None:
        problems.append("GUIDANCE_NOT_EXPECTED: the event already has curated guidance")

    outfit = output.outfit
    problems += _hard_problems(outfit, facts, occasion_needs(checks))
    level = occasion_level(checks, output)
    if level is not None and not checks.refine:
        result = formality_issues(outfit.item_ids, facts.closet, level)
        problems += [str(issue) for issue in result.problems]
    problems += _soft_problems(outfit, facts, recently=None)
    return problems


def occasion_validator(checks: OccasionChecks) -> Callable[[OccasionOutput], list[str]]:
    return lambda output: occasion_problems(output, checks)


# ---------------------------------------------------------------- derived after checks


def saved_outfit(
    choice: OutfitChoice,
    facts: DayFacts,
    unit: TemperatureUnit,
    level: int | None = None,
) -> SavedOutfit:
    """The outfit as saved, with ``missing``, weather notes and the dress-code flag."""
    fit = check_weather_fit(
        choice.as_outfit(), facts.closet, facts.weather, facts.sensitivity, unit
    )
    below = (
        formality_issues(choice.item_ids, facts.closet, level).below_dress_code
        if level is not None
        else False
    )
    return SavedOutfit(
        item_ids=tuple(choice.item_ids),
        explanation=choice.explanation,
        exceptions=tuple(choice.exceptions),
        missing=tuple(missing_categories(choice.item_ids, facts.closet)),
        weather_notes=tuple(fit.notes),
        below_dress_code=below,
    )


def low_confidence_guidance(
    guidance: LowConfidenceGuidance, dress_code: str | None
) -> DressCodeGuidance:
    """The agent's guidance as saved and shown, labeled low confidence (BR-DC4)."""
    return DressCodeGuidance(
        source=GuidanceSource.LLM_LOW_CONFIDENCE,
        name=dress_code or LOW_CONFIDENCE_NAME,
        level=guidance.level,
        expected=tuple(guidance.expected),
        avoid=tuple(guidance.avoid),
        notes=guidance.summary,
    )


def exception_for(choice: SavedOutfit, item_ids: Iterable[int]) -> OutfitException | None:
    key = frozenset(item_ids)
    return next((e for e in choice.exceptions if frozenset(e.item_ids) == key), None)


def weather_need_kind(needs: WeatherNeeds) -> WeatherNeedKind | None:
    """The day's weather need for ``DayNeeds`` (U3 BR-PL5; U2 BR-P2). None: no need."""
    if not needs.outerwear_required:
        return None
    if needs.rain_layer_required:
        if needs.light_layer_only:
            return WeatherNeedKind.LIGHT_RAIN_LAYER
        return WeatherNeedKind.RAIN_LAYER
    return WeatherNeedKind.LIGHT_LAYER if needs.light_layer_only else WeatherNeedKind.OUTERWEAR
