"""Profile, city lookup outcomes, ratings and worn log (BR-S, BR-R)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from closetcast.container import AppContainer
from closetcast.domain.errors import (
    CityNotFoundError,
    ProfileMissingError,
    ValidationFailedError,
)
from closetcast.domain.models import (
    ProfileInput,
    RatingInput,
    RatingValue,
    StyleProfile,
)
from tests.support.app import Cities, make_container
from tests.support.closet import make_tags


@pytest.fixture
def cities() -> Cities:
    return Cities()


@pytest.fixture
async def app(tmp_path: Path, cities: Cities) -> AsyncIterator[AppContainer]:
    container = make_container(tmp_path, cities=cities)
    yield container
    await container.aclose()


def form(**values: Any) -> ProfileInput:
    return ProfileInput.model_validate({"home_city": "Ithaca"} | values)


async def test_city_is_looked_up_once_and_confirmed(app: AppContainer, cities: Cities) -> None:
    with pytest.raises(ProfileMissingError):
        app.profile.require_complete()
    saved = await app.profile.save(form(comfort_rules="  no heels "))
    assert saved.city_checked and saved.profile.home_city is not None
    assert saved.profile.home_city.display_name == "Ithaca, New York, United States"
    assert app.profile.require_complete().comfort_rules == "no heels"
    await app.profile.save(form(home_city=" ithaca ", comfort_rules="no wool"))
    assert cities.lookups == ["Ithaca"]  # unchanged city: no lookup (BR-S2)
    assert app.profile.get().comfort_rules == "no wool"


async def test_unknown_city_saves_nothing(app: AppContainer) -> None:
    await app.profile.save(form())
    before = app.profile.get()
    with pytest.raises(CityNotFoundError):
        await app.profile.save(form(home_city="Nowhereville", comfort_rules="changed"))
    assert app.profile.get() == before


async def test_lookup_outage_saves_everything_else(app: AppContainer, cities: Cities) -> None:
    cities.down = True
    saved = await app.profile.save(form(comfort_rules="first"))
    assert not saved.city_checked and not saved.profile.complete
    assert app.profile.get().comfort_rules == "first"
    cities.down = False
    await app.profile.save(form())
    cities.down = True
    saved = await app.profile.save(form(home_city="Boston", comfort_rules="second"))
    assert not saved.city_checked
    assert saved.profile.home_city is not None and saved.profile.home_city.name == "Ithaca"
    assert saved.profile.home_city_input == "Ithaca"  # so "Boston" is looked up next time
    assert saved.profile.comfort_rules == "second"


def test_defaults(app: AppContainer) -> None:
    assert app.profile.get() == StyleProfile()


def test_ratings(app: AppContainer) -> None:
    a, b = (app.closet.add_manual(make_tags()).id for _ in range(2))
    app.closet.delete_item(b)  # saved plans with deleted items can still be rated
    first = app.profile.rate(RatingInput(item_ids=(b, a, a), value=RatingValue.UP, comment=" "))
    assert first.outfit_key == (a, b) and first.comment is None
    second = app.profile.rate(RatingInput(item_ids=(a, b), value=RatingValue.DOWN, comment="no"))
    assert app.profile.rating_for((b, a)) == second
    with pytest.raises(ValidationFailedError):
        app.profile.rate(RatingInput(item_ids=(a, 99), value=RatingValue.UP))


def test_mark_worn(app: AppContainer) -> None:
    item = app.closet.add_manual(make_tags()).id
    app.profile.mark_worn(date(2026, 12, 11), [item])
    with pytest.raises(ValidationFailedError):
        app.profile.mark_worn(date(2026, 12, 11), [item, 99])
