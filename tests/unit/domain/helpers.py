"""Builders shared by the domain example tests."""

from __future__ import annotations

from datetime import UTC, date, datetime

from closetcast.domain.models import (
    Category,
    ClosetItem,
    DailyWeather,
    Freshness,
    TypicalWeatherReason,
    WeatherSource,
)

FETCHED = Freshness(fetched_at=datetime(2026, 12, 11, 8, 0, tzinfo=UTC))


def item(
    item_id: int,
    category: Category = Category.TOP,
    warmth: int = 2,
    rain: bool = False,
    deleted: bool = False,
) -> ClosetItem:
    return ClosetItem(
        id=item_id,
        category=category,
        warmth=warmth,
        rain_suitable=rain,
        formality=3,
        deleted=deleted,
    )


def day(
    low: float,
    high: float,
    rain: int | None = 0,
    *,
    typical: TypicalWeatherReason | None = None,
    stale: bool = False,
) -> DailyWeather:
    return DailyWeather(
        day=date(2026, 12, 12),
        temp_min_c=low,
        temp_max_c=high,
        precipitation_probability=rain,
        source=WeatherSource.HISTORICAL_AVERAGE if typical else WeatherSource.FORECAST,
        typical_reason=typical,
        freshness=Freshness(fetched_at=FETCHED.fetched_at, stale=stale),
    )
