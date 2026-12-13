"""Event parsing and the review form's field checks (U3 BR-EV1 to BR-EV3, BR-EV6).

Parsing uses the ``fast`` model with no tools; the description is delimited user data.
It saves nothing. Which fields need the user is decided here, in code (BR-EV3).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from closetcast.agent.llm import LLMClient, TextPart
from closetcast.agent.prompts import delimit_user_data
from closetcast.agent.prompts.event import event_prompt
from closetcast.domain.errors import FieldProblem, ValidationFailedError
from closetcast.domain.models import EventSetting, ModelRole, ParsedEvent

MAX_DESCRIPTION = 2000
PURPOSE = "parse_event"


def check_description(description: str) -> str:
    """1 to 2,000 characters after trimming; checked before any AI call (BR-EV1)."""
    text = description.strip()
    if not text:
        problem = "Describe the event."
    elif len(text) > MAX_DESCRIPTION:
        problem = f"Use at most {MAX_DESCRIPTION:,} characters."
    else:
        return text
    raise ValidationFailedError(fields=[FieldProblem(field="description", problem=problem)])


class EventParser:
    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    async def parse(self, description: str, today: date) -> ParsedEvent:
        text = check_description(description)
        return await self._llm.structured(
            model_role=ModelRole.FAST,
            system=event_prompt(today),
            user_parts=[TextPart(delimit_user_data(text))],
            schema=ParsedEvent,
            purpose=PURPOSE,
        )


@dataclass(frozen=True)
class EventReview:
    """The review form's starting values and highlights (BR-EV3)."""

    event: ParsedEvent
    date_missing: bool
    date_past: bool
    home_city: str | None  # shown when the city is blank

    @property
    def ready(self) -> bool:
        return not (self.date_missing or self.date_past)


def review_event(parsed: ParsedEvent | None, today: date, home_city: str | None) -> EventReview:
    """Highlights for the form. A failed parse (None) gives an empty form (BR-EV6)."""
    event = parsed or ParsedEvent(setting=EventSetting.UNKNOWN)
    return EventReview(
        event=event,
        date_missing=event.event_date is None,
        date_past=event.event_date is not None and event.event_date < today,
        home_city=home_city,
    )
