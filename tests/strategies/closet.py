"""Hypothesis strategies for U2: tags, closets, ratings, filters and plan needs (PBT-07)."""

from __future__ import annotations

from datetime import date, timedelta

from hypothesis import strategies as st

from closetcast.domain.models import (
    Category,
    ClosetFilters,
    ClosetItem,
    Color,
    DayNeeds,
    ItemSource,
    ItemTags,
    Pattern,
    PlanKind,
    PlanRef,
    Rating,
    RatingValue,
    Season,
    StyleProfile,
    StyleTag,
    TemperatureUnit,
    WeatherNeedKind,
)
from tests.strategies.domain import aware_datetimes, geo_locations, sensitivities

TODAY = date(2026, 12, 11)
colors = st.sampled_from(list(Color))
levels = st.integers(min_value=1, max_value=5)
optional_levels = st.one_of(st.none(), levels)

# Raw text as a person or the AI could write it: odd spaces and accents included.
subcategory_text = st.text(
    alphabet=st.sampled_from(list("abcXYZé09 -'&/\t")), min_size=0, max_size=40
)
# Mostly everyday closets: more tops and bottoms than dresses and coats.
realistic_categories = st.sampled_from(
    [Category.TOP] * 4
    + [Category.BOTTOM] * 3
    + [Category.SHOES] * 2
    + [Category.OUTERWEAR] * 2
    + [Category.DRESS, Category.ACCESSORY]
)


def enum_sets[E](values: type[E], min_size: int = 0) -> st.SearchStrategy[tuple[E, ...]]:
    options: list[E] = list(values)  # type: ignore[call-overload]
    return st.lists(st.sampled_from(options), min_size=min_size, max_size=6).map(tuple)


@st.composite
def item_tags(draw: st.DrawFn) -> ItemTags:
    return ItemTags(
        category=draw(realistic_categories),
        subcategory=draw(st.one_of(st.none(), subcategory_text)),
        primary_color=draw(colors),
        secondary_color=draw(st.one_of(st.none(), colors)),
        pattern=draw(st.sampled_from(list(Pattern))),
        formality=draw(levels),
        warmth=draw(levels),
        seasons=draw(enum_sets(Season, min_size=1)),
        rain_suitable=draw(st.booleans()),
    )


@st.composite
def tagged_items(draw: st.DrawFn, item_id: int, *, allow_deleted: bool = True) -> ClosetItem:
    created = draw(aware_datetimes)
    return ClosetItem(
        id=item_id,
        **draw(item_tags()).model_dump(),
        source=draw(st.sampled_from(list(ItemSource))),
        reviewed=draw(st.booleans()),
        deleted=allow_deleted and draw(st.sampled_from([False, False, False, True])),
        created_at=created,
        updated_at=created,
    )


@st.composite
def tagged_closets(
    draw: st.DrawFn, min_size: int = 0, max_size: int = 12, *, allow_deleted: bool = True
) -> list[ClosetItem]:
    ids = draw(st.lists(st.integers(1, 40), min_size=min_size, max_size=max_size, unique=True))
    return [draw(tagged_items(i, allow_deleted=allow_deleted)) for i in ids]


@st.composite
def ratings_over(draw: st.DrawFn, ids: list[int], max_size: int = 12) -> list[Rating]:
    """Current ratings: at most one per outfit."""
    if not ids:
        return []
    outfits = draw(
        st.lists(
            st.lists(st.sampled_from(ids), min_size=1, max_size=5, unique=True).map(
                lambda chosen: tuple(sorted(chosen))
            ),
            max_size=max_size,
            unique=True,
        )
    )
    return [
        Rating(
            outfit_key=outfit,
            value=draw(st.sampled_from(list(RatingValue))),
            comment=draw(st.one_of(st.none(), st.text(min_size=1, max_size=400))),
            rated_at=draw(aware_datetimes),
        )
        for outfit in outfits
    ]


@st.composite
def closet_filters(draw: st.DrawFn) -> ClosetFilters:
    def level_range() -> tuple[int | None, int | None]:
        low, high = draw(optional_levels), draw(optional_levels)
        if low is not None and high is not None and low > high:
            low, high = high, low
        return low, high

    formality, warmth = level_range(), level_range()
    return ClosetFilters(
        categories=draw(enum_sets(Category)),
        colors=draw(enum_sets(Color)),
        seasons=draw(enum_sets(Season)),
        formality_min=formality[0],
        formality_max=formality[1],
        warmth_min=warmth[0],
        warmth_max=warmth[1],
        rain_suitable=draw(st.sampled_from([None, False, True])),
    )


@st.composite
def profiles(draw: st.DrawFn) -> StyleProfile:
    city = draw(st.one_of(st.none(), geo_locations()))
    return StyleProfile(
        styles=draw(enum_sets(StyleTag)),
        avoid_colors=draw(enum_sets(Color)),
        comfort_rules=draw(st.text(max_size=100)),
        sensitivity=draw(sensitivities),
        unit=draw(st.sampled_from(list(TemperatureUnit))),
        home_city=city,
        home_city_input=city.name if city else None,
    )


@st.composite
def day_needs(draw: st.DrawFn) -> DayNeeds:
    kind = draw(st.sampled_from(list(PlanKind)))
    plan_id = draw(st.integers(1, 3))
    return DayNeeds(
        plan=PlanRef(kind=kind, id=plan_id, label=f"SECRETPLAN {kind.value} {plan_id}"),
        day=TODAY + timedelta(days=draw(st.integers(0, 14))),
        weather=draw(st.one_of(st.none(), st.sampled_from(list(WeatherNeedKind)))),
        formality=draw(optional_levels),
    )
