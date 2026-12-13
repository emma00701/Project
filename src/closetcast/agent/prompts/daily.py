"""Daily outfit use cases: ``daily`` and ``refine_daily`` (U3 BR-DL, BR-AL, BR-RG, BR-RF3).

No agent tools: the context holds everything (U3 business-logic-model 1).
"""

from __future__ import annotations

from closetcast.agent.prompts.outfit_rules import system_prompt
from closetcast.agent.usecases import UseCaseConfig
from closetcast.domain.models import DailyOutput

DAILY_TASK = """\
Task: recommend what to wear on target_day.
- primary: the best outfit. alternative: a second outfit that changes at least one top, \
the bottom or dress, or the shoes (changing only accessories or outerwear is not \
enough). If no such alternative exists, set alternative to null and give \
no_alternative_reason.
- The recently_worn and disliked-pair rules apply to the primary only.
- explanation: 2 to 4 sentences in plain language. Mention the weather, and the user's \
plans when they wrote any.
- If previous_outfits is not empty, the user asked for something different: the new \
primary must not use exactly the same items as the previous primary."""

REFINE_DAILY_TASK = """\
Task: revise the current daily outfits (current_outfits) following the user's feedback.
- Return both outfits again with the same rules as a daily recommendation. Keep what \
the feedback doesn't ask to change.
- If the feedback asks for something the closet doesn't have, keep to owned items and \
say in the explanation that it would need to be bought.
- If the feedback conflicts with the weather rules, keep the weather rule and say why."""

DAILY = UseCaseConfig(
    name="daily",
    system_prompt=system_prompt(DAILY_TASK),
    allowed_tools=frozenset(),
    output_schema=DailyOutput,
)

REFINE_DAILY = UseCaseConfig(
    name="refine_daily",
    system_prompt=system_prompt(REFINE_DAILY_TASK),
    allowed_tools=frozenset(),
    output_schema=DailyOutput,
)
