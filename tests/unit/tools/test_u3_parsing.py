"""Event parsing and review highlights (U3 BR-EV1 to BR-EV3, BR-EV6)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from closetcast.agent.prompts import USER_DATA_CLOSE, USER_DATA_OPEN
from closetcast.domain.errors import LLMOutputInvalidError, ValidationFailedError
from closetcast.domain.models import EventSetting, GuideType, ModelRole, ParsedEvent
from closetcast.tools.parsing import EventParser, review_event
from tests.fakes.llm import FakeLLMClient
from tests.strategies.u3 import parsed_events

TODAY = date(2026, 12, 13)
FULL = ParsedEvent(
    title="Friend's wedding",
    event_date=date(2026, 12, 19),
    city="Ithaca",
    venue="St. Paul's Church",
    dress_code="black tie optional",
    setting=EventSetting.INDOOR,
    guide_type=GuideType.BLACK_TIE_OPTIONAL,
)


async def test_a_full_parse_uses_the_fast_model_and_delimits_the_text() -> None:
    llm = FakeLLMClient(structured_script=[FULL])
    parsed = await EventParser(llm).parse("  SECRETEVENT wedding next Saturday  ", TODAY)
    assert parsed == FULL
    role, system, parts = llm.structured_calls[0]
    assert role is ModelRole.FAST
    assert "2026-12-13" in system and "black_tie_optional" in system
    assert "SECRETEVENT" not in system  # the system prompt never contains user text
    text = parts[0].text  # type: ignore[union-attr]
    assert USER_DATA_OPEN in text and USER_DATA_CLOSE in text
    assert "SECRETEVENT wedding next Saturday" in text


@pytest.mark.parametrize("description", ["", "   ", "x" * 2001])
async def test_bad_lengths_are_rejected_before_any_ai_call(description: str) -> None:
    llm = FakeLLMClient()
    with pytest.raises(ValidationFailedError) as exc:
        await EventParser(llm).parse(description, TODAY)
    assert exc.value.fields[0].field == "description"
    assert llm.structured_calls == []


@given(st.text(min_size=2001, max_size=2100).filter(lambda t: len(t.strip()) > 2000))
async def test_any_description_over_2000_characters_never_reaches_the_ai(text: str) -> None:
    llm = FakeLLMClient()
    with pytest.raises(ValidationFailedError):
        await EventParser(llm).parse(text, TODAY)
    assert llm.structured_calls == []


async def test_a_parse_failure_still_leaves_an_empty_form() -> None:
    llm = FakeLLMClient(structured_script=[LLMOutputInvalidError()])
    with pytest.raises(LLMOutputInvalidError):
        await EventParser(llm).parse("A gala", TODAY)
    review = review_event(None, TODAY, "Ithaca, New York, United States")
    assert review.event.title is None and review.date_missing and not review.ready


def test_missing_and_past_dates_are_highlighted() -> None:
    no_date = review_event(FULL.model_copy(update={"event_date": None}), TODAY, "Ithaca")
    assert no_date.date_missing and not no_date.date_past and not no_date.ready
    past = review_event(FULL.model_copy(update={"event_date": TODAY - timedelta(1)}), TODAY, None)
    assert past.date_past and not past.ready
    ok = review_event(FULL.model_copy(update={"event_date": TODAY}), TODAY, None)
    assert ok.ready


@given(parsed_events)
def test_review_highlights_follow_the_date(parsed: ParsedEvent) -> None:
    review = review_event(parsed, TODAY, "Ithaca")
    assert review.date_missing is (parsed.event_date is None)
    assert review.date_past is (parsed.event_date is not None and parsed.event_date < TODAY)
    assert review.home_city == "Ithaca"


def test_a_guide_type_outside_the_list_is_none_of_these() -> None:
    """The output schema only allows the 18 values: anything else fails validation."""
    with pytest.raises(ValueError):
        ParsedEvent.model_validate({"setting": "unknown", "guide_type": "space_suit"})
