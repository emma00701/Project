"""Agent engine properties (PBT-03; FR-9.2, US-9.5)."""

from __future__ import annotations

import asyncio

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from closetcast.agent.engine import AgentEngine
from closetcast.domain.errors import LLMError, LLMOutputInvalidError
from closetcast.domain.models import AgentResult
from tests.fakes.llm import FakeLLMClient, Step, calls, final
from tests.strategies.agent import scripts, tool_batches
from tests.unit.agent.helpers import DEMO, DemoOutput, context, make_registry, owned_validator


def _run(script: list[Step], default: Step) -> tuple[FakeLLMClient, list[str], object]:
    executed: list[str] = []
    llm = FakeLLMClient(list(script), default=default)
    engine = AgentEngine(llm, make_registry(executed))
    try:
        outcome: object = asyncio.run(engine.run(DEMO, context(), "user text", owned_validator))
    except LLMError as exc:
        outcome = exc
    return llm, executed, outcome


@settings(max_examples=200)
@given(script=scripts, default=tool_batches)
def test_engine_is_bounded_and_ends_with_result_or_llm_error(
    script: list[Step], default: Step
) -> None:
    """Even a model that never stops asking for tools is cut off."""
    llm, executed, outcome = _run(script, default)
    assert len(executed) <= 8
    disabled_turns = [t for t in llm.turns if not t.tools]
    assert len(disabled_turns) <= 2
    assert len(llm.turns) <= 8 + 1 + 2
    assert isinstance(outcome, AgentResult | LLMError)
    if isinstance(outcome, AgentResult):
        # failed or refused calls also count toward the cap, so executed <= counted
        assert len(executed) <= outcome.tool_calls <= 8
        assert owned_validator(outcome.output) == []  # never returns an invalid output
        assert outcome.partial == (outcome.note is not None)


@given(batches=st.integers(0, 12))
def test_always_rejecting_validator_fails_closed(batches: int) -> None:
    """Whatever the model does, a validator that always finds problems ends the run."""
    good = DemoOutput(item_ids=[1], explanation="x")
    llm = FakeLLMClient([calls(("echo", {"value": 1}))] * batches, default=final(good))
    engine = AgentEngine(llm, make_registry())
    with pytest.raises(LLMOutputInvalidError):
        asyncio.run(engine.run(DEMO, context(), "", lambda _output: ["always wrong"]))
    assert sum(1 for t in llm.turns if not t.tools) <= 2
