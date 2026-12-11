"""Reusable Hypothesis strategies for domain types (PBT-07)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from hypothesis import strategies as st

from closetcast.domain.errors import CATALOG
from closetcast.domain.models import (
    Category,
    ClosetItem,
    DailyWeather,
    Freshness,
    GeoLocation,
    Outfit,
    TemperatureSensitivity,
    TypicalWeatherReason,
    WeatherSource,
)

aware_datetimes = st.datetimes(
    min_value=datetime(2020, 1, 1), max_value=datetime(2035, 12, 31), timezones=st.just(UTC)
)
dates = st.dates(min_value=date(2021, 1, 1), max_value=date(2035, 12, 31))
sensitivities = st.sampled_from(list(TemperatureSensitivity))
categories = st.sampled_from(list(Category))
error_codes = st.sampled_from(sorted(CATALOG))

# Realistic temperatures with one decimal place, -30.0 to 45.0 °C
one_decimal_temps = st.integers(min_value=-300, max_value=450).map(lambda t: t / 10)


@st.composite
def closet_items(draw: st.DrawFn, item_id: int | None = None) -> ClosetItem:
    return ClosetItem(
        id=item_id if item_id is not None else draw(st.integers(min_value=1, max_value=10_000)),
        category=draw(categories),
        warmth=draw(st.integers(min_value=1, max_value=5)),
        rain_suitable=draw(st.booleans()),
        formality=draw(st.integers(min_value=1, max_value=5)),
        # Mostly active items; some soft-deleted ones exercise the "deleted" paths.
        deleted=draw(st.sampled_from([False, False, False, True])),
    )


@st.composite
def closets(draw: st.DrawFn, min_size: int = 0, max_size: int = 30) -> list[ClosetItem]:
    ids = draw(
        st.lists(
            st.integers(min_value=1, max_value=1_000),
            min_size=min_size,
            max_size=max_size,
            unique=True,
        )
    )
    return [draw(closet_items(item_id=i)) for i in ids]


@st.composite
def outfits_from(draw: st.DrawFn, ids: list[int]) -> Outfit:
    chosen = draw(st.lists(st.sampled_from(ids), min_size=1, max_size=10))
    return Outfit(item_ids=chosen, explanation="Generated outfit")


@st.composite
def freshness(draw: st.DrawFn) -> Freshness:
    return Freshness(fetched_at=draw(aware_datetimes), stale=draw(st.booleans()))


@st.composite
def daily_weathers(draw: st.DrawFn, day: date | None = None) -> DailyWeather:
    a = draw(one_decimal_temps)
    b = draw(one_decimal_temps)
    source = draw(st.sampled_from(list(WeatherSource)))
    reason = (
        draw(st.sampled_from(list(TypicalWeatherReason)))
        if source is WeatherSource.HISTORICAL_AVERAGE
        else None
    )
    return DailyWeather(
        day=day if day is not None else draw(dates),
        temp_max_c=max(a, b),
        temp_min_c=min(a, b),
        precipitation_probability=draw(
            st.one_of(st.none(), st.integers(min_value=0, max_value=100))
        ),
        source=source,
        typical_reason=reason,
        freshness=draw(freshness()),
    )


@st.composite
def geo_locations(draw: st.DrawFn) -> GeoLocation:
    text = st.text(alphabet=st.characters(categories=["L"]), min_size=1, max_size=30)
    return GeoLocation(
        name=draw(text),
        region=draw(st.one_of(st.none(), text)),
        country=draw(text),
        latitude=draw(st.floats(min_value=-90, max_value=90, allow_nan=False)),
        longitude=draw(st.floats(min_value=-180, max_value=180, allow_nan=False)),
        freshness=draw(freshness()),
    )


@st.composite
def today_and_day(draw: st.DrawFn) -> tuple[date, date]:
    """A 'today' and a target day around the 16-day forecast horizon."""
    today = draw(dates)
    offset = draw(
        st.one_of(
            st.integers(min_value=0, max_value=20),
            st.sampled_from([0, 14, 15, 16, 17]),
            st.integers(min_value=21, max_value=400),
        )
    )
    return today, today + timedelta(days=offset)


def closet_of_size(n: int) -> list[ClosetItem]:
    """Deterministic closet of ``n`` items (used for page-speed fixtures, U1-P3)."""
    cats = list(Category)
    return [
        ClosetItem(
            id=i,
            category=cats[i % len(cats)],
            warmth=1 + i % 5,
            rain_suitable=i % 3 == 0,
            formality=1 + (i // 5) % 5,
        )
        for i in range(1, n + 1)
    ]
