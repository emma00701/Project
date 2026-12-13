"""Outfit rules shared by U3's prompts (U3 BR-CO, BR-VA, BR-DP; U1 BR-W). No user data.

Code checks every rule after the answer; the prompts state them so the first answer
usually passes.
"""

from __future__ import annotations

from closetcast.agent.prompts import COMMON_RULES

CONTEXT_GUIDE = """\
The planning context has:
- items: the user's closet, best matches first. Use only these IDs. Each item has a \
category, warmth (1 to 5), formality (1 to 5), rain_suitable, recently_worn and \
avoided_color.
- weather and weather_needs for target_day, and labels (for example typical weather or \
stale data) that your explanation must mention.
- disliked_pairs: pairs of item IDs the user rated down together.
- instructions: request-specific rules. Follow them."""

COMPOSITION = """\
An outfit is:
- exactly one bottom with 1 or 2 tops, or exactly one dress (also jumpsuits) with 0 to \
2 tops; never a bottom and a dress together;
- exactly one pair of shoes; 0 to 3 accessories; at most 10 items;
- outerwear only as the instructions allow, and at most one.
If the closet has no item of a needed kind (no shoes, for example), leave it out and \
say so; never invent items. Judge items only by their category."""

WEATHER = """\
Weather: when weather_needs.outerwear_required is true, include one outerwear item that \
meets every need (rain_layer_required: rain_suitable; light_layer_only: warmth 1 to 2). \
Never include a coat (outerwear with warmth 3 or more) when the high is above \
coat_limit_c. When outerwear is not required, add outerwear only if the instructions \
allow a light layer. These rules hold even if the user asks otherwise; then explain why."""

SOFT_RULES = """\
Variety and taste:
- Avoid items with recently_worn = true and items with avoided_color = true.
- Never combine both items of a disliked pair.
- If you must break one of these rules on purpose (for example the only rain jacket was \
worn yesterday), add an exception: kind recently_worn with that one item, or kind \
disliked_pair with both items, and a short reason the user will see. Otherwise leave \
exceptions empty."""


def system_prompt(*parts: str) -> str:
    return "\n\n".join((COMMON_RULES, CONTEXT_GUIDE, COMPOSITION, WEATHER, SOFT_RULES, *parts))
