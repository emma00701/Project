"""Hypothesis strategies for U3: plans, events, guidance, places and outfits (PBT-07).

Builds on the U1 (``tests.strategies.domain``) and U2 (``tests.strategies.closet``)
strategies. Text includes markup characters and odd spaces, as a person could type.
"""

from __future__ import annotations

from datetime import date

from hypothesis import strategies as st

from closetcast.domain.gaps import describe_gap, detect_gaps
from closetcast.domain.models import (
    Category,
    ClosetItem,
    ConfirmedEvent,
    DailyPlan,
    DayNeeds,
    DressCodeGuidance,
    EventSetting,
    ExceptionKind,
    GapSuggestion,
    GuidanceSource,
    GuideType,
    MissingCategory,
    OccasionPlan,
    OutfitException,
    ParsedEvent,
    PlaceConfidence,
    PlaceInfo,
    PlaceNorms,
    PlaceNormSource,
    PlaceType,
    PlanKind,
    PlanRef,
    SavedOutfit,
)
from closetcast.domain.weather_rules import weather_needs
from closetcast.tools.search_links import build_search_link
from tests.strategies.closet import levels
from tests.strategies.domain import (
    aware_datetimes,
    daily_weathers,
    dates,
    geo_locations,
    sensitivities,
)
from tests.strategies.domain import (
    closets as closets,  # re-exported for U3 tests
)

_ALPHABET = st.sampled_from(list("abcXYZéü09 .,-'&/<>\"!?\t"))


def texts(max_size: int) -> st.SearchStrategy[str]:
    """Text that U3's limits accept: trimmed and not blank."""
    return st.text(alphabet=_ALPHABET, min_size=1, max_size=max_size).map(str.strip).filter(bool)


def optional_texts(max_size: int) -> st.SearchStrategy[str | None]:
    return st.one_of(st.none(), texts(max_size))


item_id_lists = st.lists(st.integers(1, 60), min_size=1, max_size=10, unique=True)


@st.composite
def outfit_exceptions(draw: st.DrawFn) -> OutfitException:
    kind = draw(st.sampled_from(list(ExceptionKind)))
    size = 1 if kind is ExceptionKind.RECENTLY_WORN else 2
    ids = draw(st.lists(st.integers(1, 60), min_size=size, max_size=size, unique=True))
    return OutfitException(kind=kind, item_ids=ids, reason=draw(texts(200)))


@st.composite
def saved_outfits(draw: st.DrawFn) -> SavedOutfit:
    return SavedOutfit(
        item_ids=tuple(draw(item_id_lists)),
        explanation=draw(texts(1000)),
        exceptions=tuple(draw(st.lists(outfit_exceptions(), max_size=2))),
        missing=tuple(draw(st.lists(st.sampled_from(list(MissingCategory)), max_size=3))),
        weather_notes=tuple(draw(st.lists(texts(80), max_size=2))),
        below_dress_code=draw(st.booleans()),
    )


@st.composite
def guidances(draw: st.DrawFn) -> DressCodeGuidance:
    curated = draw(st.booleans())
    return DressCodeGuidance(
        source=GuidanceSource.CURATED if curated else GuidanceSource.LLM_LOW_CONFIDENCE,
        type=draw(st.sampled_from(list(GuideType))) if curated else None,
        name=draw(texts(100)),
        level=draw(levels),
        expected=tuple(draw(st.lists(texts(80), max_size=6))),
        avoid=tuple(draw(st.lists(texts(80), max_size=6))),
        notes=draw(st.text(max_size=300)),
        jacket_allowed=draw(st.booleans()) if curated else False,
    )


place_infos = st.builds(
    PlaceInfo,
    display_name=texts(200),
    place_type=st.sampled_from(list(PlaceType)),
    confidence=st.sampled_from(list(PlaceConfidence)),
)

place_norms = st.builds(
    PlaceNorms,
    place_type=st.sampled_from(list(PlaceType)),
    label=texts(100),
    recommendation=texts(300),
    source=st.sampled_from(list(PlaceNormSource)),
    venue=optional_texts(100),
)

parsed_events = st.builds(
    ParsedEvent,
    title=optional_texts(100),
    event_date=st.one_of(st.none(), dates),
    city=optional_texts(100),
    venue=optional_texts(100),
    dress_code=optional_texts(100),
    setting=st.sampled_from(list(EventSetting)),
    guide_type=st.one_of(st.none(), st.sampled_from(list(GuideType))),
)


@st.composite
def confirmed_events(draw: st.DrawFn, event_date: date | None = None) -> ConfirmedEvent:
    return ConfirmedEvent(
        description=draw(texts(2000)),
        title=draw(texts(100)),
        event_date=event_date if event_date is not None else draw(dates),
        city=draw(optional_texts(100)),
        venue=draw(optional_texts(100)),
        dress_code=draw(optional_texts(100)),
        setting=draw(st.sampled_from(list(EventSetting))),
        guide_type=draw(st.one_of(st.none(), st.sampled_from(list(GuideType)))),
    )


def gaps_for(needs: DayNeeds) -> tuple[GapSuggestion, ...]:
    """The suggestions U2 makes for these needs with an empty closet."""
    suggestions = []
    for gap in detect_gaps([needs], []):
        text = describe_gap(gap, [])
        suggestions.append(
            GapSuggestion(
                gap=gap,
                title=text.title,
                attributes=(*text.search_attributes, text.color_hint),
                reason=text.reason,
                covers_text=text.covers,
                search_url=build_search_link(text.title, text.search_attributes),
            )
        )
    return tuple(suggestions)


@st.composite
def daily_plans(draw: st.DrawFn, day: date | None = None, plan_id: int = 1) -> DailyPlan:
    day = day if day is not None else draw(dates)
    weather = draw(daily_weathers(day=day))
    needs = DayNeeds(plan=PlanRef(kind=PlanKind.DAILY, id=plan_id, label="Outfit"), day=day)
    with_gaps = draw(st.booleans())
    alternative = draw(st.one_of(st.none(), saved_outfits()))
    created = draw(aware_datetimes)
    return DailyPlan(
        id=plan_id,
        day=day,
        location=draw(geo_locations()),
        city_input=draw(optional_texts(100)),
        plans=draw(optional_texts(1000)),
        weather=weather,
        weather_needs=weather_needs(weather, draw(sensitivities)),
        labels=tuple(draw(st.lists(texts(80), max_size=3))),
        primary=draw(saved_outfits()),
        alternative=alternative,
        no_alternative_reason=draw(texts(200)) if alternative is None else None,
        needs=needs,
        gaps=gaps_for(needs) if with_gaps else (),
        created_at=created,
        updated_at=max(created, draw(aware_datetimes)),
    )


@st.composite
def occasion_plans(
    draw: st.DrawFn, event_date: date | None = None, plan_id: int = 1
) -> OccasionPlan:
    event = draw(confirmed_events(event_date=event_date))
    assert event.event_date is not None
    weather = draw(daily_weathers(day=event.event_date))
    guidance = draw(guidances())
    needs = DayNeeds(
        plan=PlanRef(kind=PlanKind.OCCASION, id=plan_id, label=event.title),
        day=event.event_date,
        formality=guidance.level,
    )
    created = draw(aware_datetimes)
    return OccasionPlan(
        id=plan_id,
        event=event,
        location=draw(geo_locations()),
        weather=weather,
        weather_needs=weather_needs(weather, draw(sensitivities)),
        guidance=guidance,
        place_norms=draw(st.one_of(st.none(), place_norms)),
        outfit=draw(saved_outfits()),
        needs=needs,
        gaps=gaps_for(needs) if draw(st.booleans()) else (),
        created_at=created,
        updated_at=max(created, draw(aware_datetimes)),
    )


# ----------------------------------------------------------------- closets and outfits
# (Steps 2 and 3: composition, variety, formality, validators)


def item(
    item_id: int,
    category: Category,
    *,
    warmth: int = 2,
    formality: int = 3,
    rain: bool = False,
    deleted: bool = False,
) -> ClosetItem:
    return ClosetItem(
        id=item_id,
        category=category,
        warmth=warmth,
        formality=formality,
        rain_suitable=rain,
        deleted=deleted,
    )


@st.composite
def valid_outfits(
    draw: st.DrawFn,
    *,
    outerwear: bool | None = None,
    light: bool = True,
) -> tuple[list[ClosetItem], list[int]]:
    """A closet and an outfit with one body, 1 to 2 tops (0 to 2 with a dress), one pair
    of shoes, 0 to 3 accessories and, if ``outerwear``, one outerwear item."""
    next_id = iter(range(1, 100))
    worn: list[ClosetItem] = []

    def new(category: Category, **kw: object) -> ClosetItem:
        created = item(next(next_id), category, **kw)  # type: ignore[arg-type]
        worn.append(created)
        return created

    if draw(st.booleans()):
        new(Category.DRESS)
        for _ in range(draw(st.integers(0, 2))):
            new(Category.TOP)
    else:
        new(Category.BOTTOM)
        for _ in range(draw(st.integers(1, 2))):
            new(Category.TOP)
    new(Category.SHOES)
    for _ in range(draw(st.integers(0, 3))):
        new(Category.ACCESSORY)
    wear_outer = draw(st.booleans()) if outerwear is None else outerwear
    if wear_outer:
        new(Category.OUTERWEAR, warmth=draw(st.integers(1, 2)) if light else 4)
    # unworn extras of any kind
    extras = [
        item(next(next_id), draw(st.sampled_from(list(Category))))
        for _ in range(draw(st.integers(0, 6)))
    ]
    return worn + extras, [i.id for i in worn]


worn_entries = st.lists(
    st.tuples(
        st.dates(min_value=date(2026, 11, 1), max_value=date(2027, 1, 31)), st.integers(1, 30)
    ),
    max_size=40,
)

osm_keys = st.sampled_from(
    ["amenity", "building", "tourism", "leisure", "natural", "boundary", "office", "shop", "x"]
)
osm_values = st.sampled_from(
    [
        "place_of_worship",
        "church",
        "mosque",
        "restaurant",
        "bar",
        "museum",
        "gallery",
        "theatre",
        "beach",
        "park",
        "garden",
        "townhall",
        "office",
        "yes",
        "hotel",
        "zzz",
    ]
)
osm_tags = st.lists(st.tuples(osm_keys, osm_values), max_size=6)
