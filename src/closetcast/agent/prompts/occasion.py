"""Occasion use cases: ``occasion`` and ``refine_occasion`` (U3 BR-OC, BR-DC, BR-FO,
BR-PN4, BR-RF4). No agent tools."""

from __future__ import annotations

from closetcast.agent.prompts.outfit_rules import system_prompt
from closetcast.agent.usecases import UseCaseConfig
from closetcast.domain.models import OccasionOutput

DRESS_CODE = """\
Dress code:
- guidance gives the event's formality level (1 very casual to 5 formal), what is \
expected and what to avoid. Tops, the bottom or dress, shoes and outerwear should be at \
most one level below it. Use a less formal item only when the closet has nothing more \
formal for that part, and then say so.
- place_norms, when present, are recommendations for the venue: follow them when the \
closet allows, explain why, and end that part of the explanation with "Check the \
venue's own rules."
- setting tells whether the event is indoors or outdoors.
- explanation: 2 to 4 sentences. Mention the weather and the dress code."""

OCCASION_TASK = """\
Task: recommend one outfit for the event on target_day.
- If guidance is null, the event matched no curated dress code: also return guidance \
with a level, a short summary and what to expect and avoid. When unsure between two \
levels, choose the more formal one and say why in the summary.
- If guidance is present, set the guidance field to null."""

REFINE_OCCASION_TASK = """\
Task: revise the current event outfit (current_outfits) following the user's feedback.
- Always set the guidance field to null: the saved guidance stays.
- In the explanation, say whether the revised outfit still meets the dress code.
- If the feedback asks for something the closet doesn't have, keep to owned items and \
say it would need to be bought. If it conflicts with the weather rules, keep the \
weather rule and say why."""

OCCASION = UseCaseConfig(
    name="occasion",
    system_prompt=system_prompt(DRESS_CODE, OCCASION_TASK),
    allowed_tools=frozenset(),
    output_schema=OccasionOutput,
)

REFINE_OCCASION = UseCaseConfig(
    name="refine_occasion",
    system_prompt=system_prompt(DRESS_CODE, REFINE_OCCASION_TASK),
    allowed_tools=frozenset(),
    output_schema=OccasionOutput,
)
