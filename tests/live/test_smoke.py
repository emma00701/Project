"""Live smoke test, Checkpoint 1 (U1-M4, NFR-M.6, Q18).

Run with:  RUN_LIVE_TESTS=1 uv run pytest -m live tests/live
Uses the key in the gitignored .env and makes a handful of small real calls
(cost: a few cents). Nothing here runs in CI.
"""

from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta
from typing import Literal

import pytest
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from closetcast.agent.llm import ImagePart, TextPart
from closetcast.agent.usecases import UseCaseConfig
from closetcast.container import AppContainer
from closetcast.domain.models import (
    Freshness,
    GeoLocation,
    ModelRole,
    PlanningContext,
    TypicalWeatherReason,
    WeatherSource,
)
from tests.live.conftest import measured

pytestmark = pytest.mark.live

ITHACA = GeoLocation(
    name="Ithaca",
    region="New York",
    country="United States",
    latitude=42.44,
    longitude=-76.5,
    freshness=Freshness(fetched_at=datetime(2026, 12, 11, tzinfo=UTC)),
)


class CityAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    city: str = Field(max_length=100)
    country_code: str = Field(min_length=2, max_length=2)


class ColorAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dominant_color: Literal["red", "green", "blue", "other"]


class WeatherAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    temp_max_c: float = Field(ge=-90, le=60)
    summary: str = Field(max_length=300)


def red_square_png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (64, 64), (220, 20, 20)).save(buffer, format="PNG")
    return buffer.getvalue()


async def test_1_structured_text_with_the_fast_model(live: AppContainer) -> None:
    with measured("1 structured text (fast)"):
        answer = await live.llm.structured(
            model_role=ModelRole.FAST,
            system="Extract the city and its ISO 3166-1 alpha-2 country code.",
            user_parts=[TextPart("I am flying to Paris, France next week.")],
            schema=CityAnswer,
            purpose="smoke_text",
        )
        assert answer.city.lower() == "paris"
        assert answer.country_code.upper() == "FR"


async def test_2_structured_output_from_an_image_with_the_fast_model(
    live: AppContainer,
) -> None:
    with measured("2 image to structured (fast)"):
        answer = await live.llm.structured(
            model_role=ModelRole.FAST,
            system="Name the dominant color of the image.",
            user_parts=[
                ImagePart(red_square_png(), "image/png"),
                TextPart("What is the dominant color?"),
            ],
            schema=ColorAnswer,
            purpose="smoke_image",
        )
        assert answer.dominant_color == "red"


async def test_3_tool_calling_round_trip_with_the_agent_model(live: AppContainer) -> None:
    config = UseCaseConfig(
        name="smoke_agent",
        system_prompt=(
            "You check the weather. Call get_weather exactly once with the latitude and "
            "longitude of the location in the planning context and tomorrow's date "
            "(today + 1 day). Then answer with that day's maximum temperature in Celsius "
            "and a one-sentence summary."
        ),
        allowed_tools=frozenset({"get_weather"}),
        output_schema=WeatherAnswer,
        model_role=ModelRole.AGENT,
    )
    today = live.clock.today()
    context = PlanningContext(today=today, locations=[ITHACA])
    with measured("3 tool round trip (agent)"):
        result = await live.engine.run(config, context, "", lambda _: [])
        assert result.tool_calls >= 1
        assert not result.partial
        forecast = await live.weather.get_forecast(
            ITHACA.latitude, ITHACA.longitude, today + timedelta(days=1)
        )  # cached by the tool call, so no extra request
        assert abs(result.output.temp_max_c - forecast.temp_max_c) <= 1.0


async def test_4_open_meteo_forecast_and_archive(live: AppContainer) -> None:
    today = live.clock.today()
    with measured("4 Open-Meteo forecast+archive"):
        forecast = await live.weather.get_forecast(
            ITHACA.latitude, ITHACA.longitude, today + timedelta(days=2)
        )
        assert forecast.source is WeatherSource.FORECAST
        typical = await live.weather.get_typical_weather(
            ITHACA.latitude,
            ITHACA.longitude,
            today + timedelta(days=60),
            TypicalWeatherReason.BEYOND_FORECAST_HORIZON,
        )
        assert typical.source is WeatherSource.HISTORICAL_AVERAGE
        assert typical.temp_min_c <= typical.temp_max_c


async def test_5_open_meteo_geocoding(live: AppContainer) -> None:
    with measured("5 Open-Meteo geocoding"):
        location = await live.geocoder.geocode("Ithaca, New York")
        assert location.name == "Ithaca"
        assert abs(location.latitude - 42.44) < 0.2
        assert abs(location.longitude + 76.5) < 0.2
