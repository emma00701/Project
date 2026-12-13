"""Dress-code guidance lookup (U3 BR-DC2; FR-4.3). Never calls the AI.

U3 calls ``get_dress_code_guidance`` from code. The agent tool stays registered for U4.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from pydantic import BaseModel, ConfigDict, Field

from closetcast.domain.models import DressCodeGuidance, GuideType
from closetcast.knowledge.loader import Knowledge

TOOL_NAME = "get_dress_code_guidance"
TOOL_DESCRIPTION = (
    "Curated dress-code guidance for one guide type. Returns nothing for unknown types."
)


def parse_guide_type(text: str | None) -> GuideType | None:
    """A guide type from text such as "black_tie" or "Black tie"; None if unknown."""
    if not text:
        return None
    key = "_".join(text.strip().lower().replace("-", " ").replace("/", " ").split())
    try:
        return GuideType(key)
    except ValueError:
        return None


def get_dress_code_guidance(
    knowledge: Knowledge, guide_type: GuideType | str | None
) -> DressCodeGuidance | None:
    """Curated guidance for a known type; nothing for anything else (BR-DC2)."""
    known = guide_type if isinstance(guide_type, GuideType) else parse_guide_type(guide_type)
    return knowledge.guidance(known) if known is not None else None


class DressCodeArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    guide_type: str = Field(max_length=60, description="One of the 18 guide types")


class DressCodeToolResult(BaseModel):
    guidance: DressCodeGuidance | None


def make_dress_code_tool(
    knowledge: Knowledge,
) -> Callable[[DressCodeArgs], Awaitable[DressCodeToolResult]]:
    async def run(args: DressCodeArgs) -> DressCodeToolResult:
        return DressCodeToolResult(guidance=get_dress_code_guidance(knowledge, args.guide_type))

    return run
