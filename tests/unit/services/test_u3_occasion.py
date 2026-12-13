"""Occasion parsing, planning, place norms, refinement and gaps with a fake AI.

U3 BR-EV, BR-DC, BR-PN, BR-OC, BR-FO, BR-RF4, BR-PL; U3-R6; worked examples 6, 9, 10, 11.
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import pytest

from closetcast.agent.llm import UserMessage
from closetcast.container import AppContainer
from closetcast.domain.errors import ClosetCastError, LLMOutputInvalidError
from closetcast.domain.models import (
    ConfirmedEvent,
    EventSetting,
    GapType,
    GuidanceSource,
    GuideType,
    LowConfidenceGuidance,
    OccasionOutput,
    OccasionPlan,
    OutfitChoice,
    ParsedEvent,
    PlaceNormSource,
    PlaceType,
    RefineRequest,
)
from tests.fakes.llm import FakeLLMClient, final
from tests.support.fixed import FixedClock
from tests.support.u3_app import IDS, U3Network, make_u3_container

TODAY = FixedClock().today()
SOON = TODAY + timedelta(days=5)


def outfit(*names: str) -> OutfitChoice:
    return OutfitChoice(
        item_ids=[IDS[n] for n in names], explanation="Dry and mild; smart casual.", exceptions=[]
    )


SMART = OccasionOutput(outfit=outfit("shirt", "chinos", "loafers"))


def event(**changes: object) -> ConfirmedEvent:
    values: dict[str, object] = {
        "description": "SECRETDESC: dinner with my team",
        "title": "Team dinner",
        "event_date": SOON,
        "guide_type": GuideType.SMART_CASUAL,
        "setting": EventSetting.INDOOR,
    }
    return ConfirmedEvent.model_validate(values | changes)


def build(
    tmp_path: Path, *replies: OccasionOutput, network: U3Network | None = None, **kw: object
) -> tuple[AppContainer, FakeLLMClient]:
    llm = FakeLLMClient(script=[final(r) for r in replies])
    return make_u3_container(tmp_path, llm=llm, network=network, **kw), llm  # type: ignore[arg-type]


def context_json(llm: FakeLLMClient, turn: int = 0) -> dict[str, object]:
    first = llm.turns[turn].messages[0]
    assert isinstance(first, UserMessage)
    data: dict[str, object] = json.loads(first.text.split("\n", 1)[1])
    return data


# ------------------------------------------------------------------------------ parsing


async def test_parse_fills_the_review_and_saves_nothing(tmp_path: Path) -> None:
    parsed = ParsedEvent(title="Gala", setting=EventSetting.UNKNOWN, guide_type=GuideType.BLACK_TIE)
    llm = FakeLLMClient(structured_script=[parsed])
    container = make_u3_container(tmp_path, llm=llm)
    review = await container.occasions.parse("A black-tie gala, date to be confirmed")
    assert review.event == parsed and review.date_missing and not review.ready
    assert review.home_city == "Ithaca, New York, United States"
    assert container.occasions.list() == []
    preview = container.occasions.guidance_preview(GuideType.BLACK_TIE)
    assert preview is not None and preview.level == 5


async def test_parse_checks_length_then_the_ai_gate(tmp_path: Path) -> None:
    llm = FakeLLMClient()
    container = make_u3_container(tmp_path, llm=llm, accept_notice=False)
    with pytest.raises(ClosetCastError) as exc:
        await container.occasions.parse("x" * 2001)
    assert exc.value.code == "VALIDATION_ERROR"
    with pytest.raises(ClosetCastError) as exc:
        await container.occasions.parse("A gala")
    assert exc.value.code == "PRIVACY_NOTICE_REQUIRED"
    assert llm.structured_calls == []


async def test_a_failed_parse_still_offers_an_empty_form(tmp_path: Path) -> None:
    llm = FakeLLMClient(structured_script=[LLMOutputInvalidError()])
    container = make_u3_container(tmp_path, llm=llm)
    with pytest.raises(ClosetCastError):
        await container.occasions.parse("A gala")
    review = container.occasions.empty_review()
    assert review.date_missing and review.event.title is None


# ----------------------------------------------------------------------------- planning


async def test_a_missing_or_past_date_stops_before_the_ai(tmp_path: Path) -> None:
    container, llm = build(tmp_path)
    with pytest.raises(ClosetCastError) as exc:
        await container.occasions.plan(event(event_date=None))
    assert exc.value.code == "EVENT_INCOMPLETE"
    with pytest.raises(ClosetCastError) as exc:
        await container.occasions.plan(event(event_date=TODAY - timedelta(days=1)))
    assert exc.value.code == "VALIDATION_ERROR"
    assert llm.turns == []


async def test_a_curated_plan_is_saved_with_needs_and_no_ai_on_view(tmp_path: Path) -> None:
    container, llm = build(tmp_path, SMART)
    plan = await container.occasions.plan(event())
    assert plan.guidance.source is GuidanceSource.CURATED and plan.guidance.level == 3
    assert plan.needs.formality == 3 and plan.needs.plan.id == plan.id
    assert plan.place_norms is None  # no venue
    assert llm.turns[0].tools == [] and llm.turns[0].purpose == "occasion"
    assert container.occasions.get(plan.id) == plan
    assert [s.id for s in container.occasions.list()] == [plan.id]
    assert len(llm.turns) == 1
    user = llm.turns[0].messages[1]
    assert isinstance(user, UserMessage) and "SECRETDESC" in user.text
    assert "SECRETDESC" not in str(llm.turns[0].messages[0])


async def test_example_11_low_confidence_guidance_is_required_and_saved(tmp_path: Path) -> None:
    guidance = LowConfidenceGuidance(
        level=4, summary="Unsure; chose the more formal level.", expected=[], avoid=[]
    )
    with_guidance = OccasionOutput(outfit=outfit("shirt", "chinos", "loafers"), guidance=guidance)
    container, llm = build(tmp_path, SMART, with_guidance)
    plan = await container.occasions.plan(
        event(guide_type=None, dress_code="themed escape-room gala")
    )
    assert "GUIDANCE_REQUIRED" in str(llm.turns[1].messages[-1])
    assert plan.guidance.source is GuidanceSource.LLM_LOW_CONFIDENCE
    assert (plan.guidance.level, plan.guidance.name) == (4, "themed escape-room gala")
    assert plan.needs.formality == 4


async def test_example_6_below_dress_code_with_a_formality_to_buy_card(tmp_path: Path) -> None:
    container, _ = build(tmp_path, SMART)
    plan = await container.occasions.plan(event(guide_type=GuideType.BLACK_TIE))
    assert plan.outfit.below_dress_code
    assert any(g.gap.type is GapType.FORMALITY for g in plan.gaps)


async def test_example_9_place_of_worship_allows_a_light_cardigan(tmp_path: Path) -> None:
    network = U3Network()
    network.high, network.low = 28.0, 20.0
    with_cardigan = OccasionOutput(outfit=outfit("shirt", "chinos", "loafers", "cardigan"))
    container, llm = build(tmp_path, with_cardigan, network=network)
    plan = await container.occasions.plan(
        event(venue="Sagrada Família", city="Barcelona", guide_type=GuideType.SMART_CASUAL)
    )
    assert plan.place_norms is not None
    assert (plan.place_norms.place_type, plan.place_norms.source) == (
        PlaceType.PLACE_OF_WORSHIP,
        PlaceNormSource.MATCHED,
    )
    assert plan.place_norms.venue == "Sagrada Família"
    assert network.place_queries == ["Sagrada Família, Barcelona"]
    context = context_json(llm)
    norms = context["place_norms"]
    assert isinstance(norms, dict) and norms["venue"] is None  # the venue is user data
    assert IDS["cardigan"] in plan.outfit.item_ids


async def test_example_10_unknown_venue_gets_generic_labeled_guidance(tmp_path: Path) -> None:
    container, _ = build(tmp_path, SMART)
    plan = await container.occasions.plan(event(venue="Bob's backyard"))
    assert plan.place_norms is not None
    assert plan.place_norms.source is PlaceNormSource.NOT_FOUND
    assert plan.place_norms.label == "General guidance (place not identified)"


async def test_place_service_down_still_plans_with_generic_guidance(tmp_path: Path) -> None:
    network = U3Network()
    network.places_down = True
    container, _ = build(tmp_path, SMART, network=network)
    plan = await container.occasions.plan(event(venue="Sagrada Família", city="Barcelona"))
    assert plan.place_norms is not None
    assert plan.place_norms.source is PlaceNormSource.UNAVAILABLE
    assert not plan.place_norms.worship_allowance


async def test_typical_weather_beyond_the_forecast_horizon(tmp_path: Path) -> None:
    container, _ = build(tmp_path, SMART)
    plan = await container.occasions.plan(event(event_date=TODAY + timedelta(days=40)))
    assert plan.weather.source.value == "historical_average"
    assert plan.labels  # the typical-weather label is shown


# --------------------------------------------------------------------------- refinement


async def test_refinement_keeps_guidance_and_flags_below_dress_code(tmp_path: Path) -> None:
    casual = OccasionOutput(outfit=outfit("tee", "jeans", "sneakers"))
    container, llm = build(tmp_path, SMART, casual)
    saved = await container.occasions.plan(event(guide_type=GuideType.BUSINESS_CASUAL))
    revised = await container.refinement.refine_occasion(
        saved.id, RefineRequest(feedback="Something more relaxed")
    )
    assert revised.id == saved.id and revised.guidance == saved.guidance
    assert revised.event == saved.event and revised.weather == saved.weather
    assert revised.outfit.below_dress_code
    assert llm.turns[1].purpose == "refine_occasion"


async def test_refinement_refuses_new_guidance(tmp_path: Path) -> None:
    guidance = LowConfidenceGuidance(level=1, summary="s", expected=[], avoid=[])
    sneaky = OccasionOutput(outfit=outfit("tee", "jeans", "sneakers"), guidance=guidance)
    container, _ = build(tmp_path, SMART, sneaky, sneaky)
    saved = await container.occasions.plan(event())
    with pytest.raises(ClosetCastError) as exc:
        await container.refinement.refine_occasion(saved.id, RefineRequest(feedback="x"))
    assert exc.value.code == "LLM_OUTPUT_INVALID"
    assert container.occasions.get(saved.id) == saved


async def test_refining_a_missing_occasion_is_not_found(tmp_path: Path) -> None:
    container, _ = build(tmp_path)
    with pytest.raises(ClosetCastError) as exc:
        await container.refinement.refine_occasion(404, RefineRequest(feedback="x"))
    assert exc.value.code == "PLAN_NOT_FOUND"


# ------------------------------------------------------------- U2 contracts and gaps


async def test_gaps_page_uses_u3_needs_and_deleted_items_keep_photos(tmp_path: Path) -> None:
    """K2 and K3 at service level: the gaps page shows needs from U3's saved plans."""
    container, _ = build(tmp_path, SMART)
    assert container.gaps.upcoming().has_plans is False
    plan = await container.occasions.plan(event(guide_type=GuideType.BLACK_TIE))
    report = container.gaps.upcoming()
    assert report.has_plans and any(s.gap.type is GapType.FORMALITY for s in report.suggestions)
    assert container.plans.is_item_used(IDS["shirt"])
    assert not container.plans.is_item_used(IDS["coat"])
    assert isinstance(container.occasions.get(plan.id), OccasionPlan)


# ------------------------------------------------------- NFR-Q.3 closet faithfulness


@pytest.mark.parametrize("unowned", [0, 11, 4242])
async def test_an_unowned_item_is_never_saved(tmp_path: Path, unowned: int) -> None:
    """U3-Q2: an answer naming an unowned item is refused twice, then fails closed."""
    bad = OccasionOutput(
        outfit=OutfitChoice(
            item_ids=[IDS["shirt"], IDS["chinos"], IDS["loafers"], unowned],
            explanation="e",
            exceptions=[],
        )
    )
    container, llm = build(tmp_path, bad, bad)
    with pytest.raises(ClosetCastError) as exc:
        await container.occasions.plan(event())
    assert exc.value.code == "LLM_OUTPUT_INVALID"
    assert "UNKNOWN_CLOSET_ITEM" in str(llm.turns[1].messages[-1])
    assert container.occasions.list() == []


async def test_to_buy_items_appear_only_as_gap_suggestions(tmp_path: Path) -> None:
    """U3-Q2: saved outfits hold owned IDs only; what to buy is a separate gap card."""
    container, _ = build(tmp_path, SMART)
    plan = await container.occasions.plan(event(guide_type=GuideType.BLACK_TIE))
    owned = {item.id for item in container.closet_search.ranked()}
    assert set(plan.outfit.item_ids) <= owned
    assert plan.gaps and all(g.search_url.startswith("https://") for g in plan.gaps)
    assert "item_ids" not in plan.model_dump(include={"gaps"})["gaps"][0]
