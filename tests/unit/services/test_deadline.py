"""60 s deadline wrapper (nfr-design-patterns 2.3)."""

from __future__ import annotations

import asyncio

import pytest

from closetcast.domain.errors import LLMUnavailableError
from closetcast.services.deadline import Deadline


async def test_returns_result_in_time() -> None:
    async def work() -> int:
        return 7

    assert await Deadline(1).run(work()) == 7


async def test_timeout_cancels_and_maps_to_llm_unavailable() -> None:
    cancelled = asyncio.Event()

    async def slow() -> None:
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    with pytest.raises(LLMUnavailableError) as exc:
        await Deadline(0.01).run(slow(), purpose="daily")
    assert exc.value.internal == "deadline exceeded"
    assert cancelled.is_set()


def test_positive_only() -> None:
    with pytest.raises(ValueError):
        Deadline(0)
