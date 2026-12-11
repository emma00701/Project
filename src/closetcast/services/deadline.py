"""60-second deadline for synchronous AI requests (nfr-design-patterns 2.3; U1-P1).

On timeout every pending call inside is cancelled, nothing is saved, and the request
ends with ``LLM_UNAVAILABLE``. Background jobs do not use this wrapper.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable

from closetcast.domain.errors import LLMUnavailableError

logger = logging.getLogger(__name__)


class Deadline:
    def __init__(self, seconds: float) -> None:
        if seconds <= 0:
            raise ValueError("deadline must be positive")
        self.seconds = seconds

    async def run[T](self, work: Awaitable[T], *, purpose: str = "") -> T:
        try:
            async with asyncio.timeout(self.seconds):
                return await work
        except TimeoutError:
            logger.warning(
                "deadline exceeded", extra={"use_case": purpose, "deadline_s": self.seconds}
            )
            raise LLMUnavailableError(internal="deadline exceeded") from None
