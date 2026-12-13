"""Prompt for reading an event description (U3 BR-EV1; FR-4.1, FR-4.2). No user data.

The description itself is sent separately, inside the user-data delimiters.
"""

from __future__ import annotations

from datetime import date

from closetcast.domain.models import GuideType

_GUIDE_LIST = ", ".join(t.value for t in GuideType)


def event_prompt(today: date) -> str:
    return f"""\
You read a short description of an event someone will attend and fill in the fields. \
Today is {today.isoformat()} ({today.strftime("%A")}).

Rules:
- title: a short name for the event, such as "Friend's wedding"; null if unclear.
- event_date: the date as YYYY-MM-DD. Resolve words such as "next Saturday" from today. \
Null if the description gives no date. Never guess a date.
- city: the city of the event, as written; null if none is given.
- venue: the name of the venue or place, as written; null if none is given.
- dress_code: the dress code exactly as written, such as "black tie optional"; null if none.
- setting: indoor, outdoor, or unknown when the description doesn't say.
- guide_type: the closest of these dress-code types, or null if none fits well: \
{_GUIDE_LIST}.

Fill in only what the description supports. The person will check every field."""
