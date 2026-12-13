"""U3 models: JSON round trips and model rules (PBT-02, PBT-03; U3 domain-entities)."""

from __future__ import annotations

from datetime import date

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel, ValidationError

from closetcast.domain.models import (
    ConfirmedEvent,
    DailyOutput,
    DailyPlan,
    DressCodeGuidance,
    EventSetting,
    ExceptionKind,
    GuidanceSource,
    GuideType,
    OccasionPlan,
    OutfitChoice,
    OutfitException,
    OutfitRole,
    ParsedEvent,
    PlaceNorms,
    PlaceNormSource,
    PlaceType,
)
from tests.strategies.u3 import (
    confirmed_events,
    daily_plans,
    guidances,
    occasion_plans,
    parsed_events,
    place_infos,
    place_norms,
    saved_outfits,
    texts,
)


def _round_trip[M: BaseModel](model: M) -> M:
    return type(model).model_validate_json(model.model_dump_json())


@given(
    st.one_of(
        parsed_events,
        confirmed_events(),
        daily_plans(),
        occasion_plans(),
        guidances(),
        place_norms,
        place_infos,
        saved_outfits(),
    )
)
def test_u3_models_survive_a_json_round_trip(model: BaseModel) -> None:
    assert _round_trip(model) == model


@given(texts(100))
def test_text_fields_are_trimmed_and_kept(title: str) -> None:
    padded = ConfirmedEvent(description="x", title=f"  {title}\t", event_date=date(2027, 1, 1))
    assert padded.title == title


@pytest.mark.parametrize("blank", ["", "   ", "\t"])
def test_blank_optional_text_means_absent(blank: str) -> None:
    event = ParsedEvent(city=blank, venue=blank, setting=EventSetting.UNKNOWN)
    assert event.city is None and event.venue is None


def test_text_limits_are_checked() -> None:
    with pytest.raises(ValidationError):
        ConfirmedEvent(description="x" * 2001, title="t")
    with pytest.raises(ValidationError):
        ConfirmedEvent(description="x", title="t" * 101)
    with pytest.raises(ValidationError):
        ConfirmedEvent(description="   ", title="t")


def test_exceptions_name_the_right_number_of_items() -> None:
    OutfitException(kind=ExceptionKind.RECENTLY_WORN, item_ids=[3], reason="Only one")
    OutfitException(kind=ExceptionKind.DISLIKED_PAIR, item_ids=[3, 4], reason="Only pair")
    for kind, ids in [
        (ExceptionKind.RECENTLY_WORN, [3, 4]),
        (ExceptionKind.DISLIKED_PAIR, [3]),
        (ExceptionKind.DISLIKED_PAIR, [3, 3]),
    ]:
        with pytest.raises(ValidationError):
            OutfitException(kind=kind, item_ids=ids, reason="r")


def test_daily_output_needs_an_alternative_or_a_reason() -> None:
    choice = OutfitChoice(item_ids=[1], explanation="e", exceptions=[])
    DailyOutput(primary=choice, alternative=choice)
    DailyOutput(primary=choice, no_alternative_reason="Only one outfit fits")
    with pytest.raises(ValidationError):
        DailyOutput(primary=choice)
    with pytest.raises(ValidationError):
        DailyOutput(primary=choice, alternative=choice, no_alternative_reason="both")


def test_guidance_type_is_set_exactly_for_curated() -> None:
    DressCodeGuidance(source=GuidanceSource.CURATED, type=GuideType.CASUAL, name="n", level=2)
    with pytest.raises(ValidationError):
        DressCodeGuidance(source=GuidanceSource.CURATED, name="n", level=2)
    with pytest.raises(ValidationError):
        DressCodeGuidance(
            source=GuidanceSource.LLM_LOW_CONFIDENCE, type=GuideType.CASUAL, name="n", level=2
        )
    with pytest.raises(ValidationError):
        DressCodeGuidance(
            source=GuidanceSource.LLM_LOW_CONFIDENCE, name="n", level=2, jacket_allowed=True
        )


@given(st.sampled_from(list(PlaceType)), st.sampled_from(list(PlaceNormSource)))
def test_worship_allowance_only_for_a_matched_place_of_worship(
    place_type: PlaceType, source: PlaceNormSource
) -> None:
    """BR-CO11."""
    norms = PlaceNorms(place_type=place_type, label="l", recommendation="r", source=source)
    assert norms.worship_allowance == (
        place_type is PlaceType.PLACE_OF_WORSHIP and source is PlaceNormSource.MATCHED
    )


@given(occasion_plans())
def test_a_saved_occasion_always_has_an_event_date(plan: OccasionPlan) -> None:
    data = plan.model_dump()
    data["event"]["event_date"] = None
    with pytest.raises(ValidationError):
        OccasionPlan.model_validate(data)


@given(daily_plans())
def test_daily_plan_outfit_by_role(plan: DailyPlan) -> None:
    assert plan.outfit(OutfitRole.PRIMARY) == plan.primary
    assert plan.outfit(OutfitRole.ALTERNATIVE) == plan.alternative
