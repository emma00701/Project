"""Photo tagging: one AI request for one cleaned photo (FR-1.4, BR-T2).

The answer must fit ``TaggingResult``; anything else raises ``LLM_OUTPUT_INVALID``.
"""

from __future__ import annotations

from closetcast.agent.llm import ImagePart, LLMClient, TextPart
from closetcast.agent.prompts.tagging import TAGGING_PROMPT
from closetcast.domain.models import ModelRole, TaggingResult


async def tag_photo(llm: LLMClient, jpeg: bytes) -> TaggingResult:
    return await llm.structured(
        model_role=ModelRole.FAST,
        system=TAGGING_PROMPT,
        user_parts=[
            TextPart("Tag the clothing item in this photo."),
            ImagePart(jpeg, "image/jpeg"),
        ],
        schema=TaggingResult,
        purpose="tag_photo",
    )
