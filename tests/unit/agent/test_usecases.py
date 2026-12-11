"""Use-case registry (LC11)."""

from __future__ import annotations

import pytest

from closetcast.agent.usecases import MAX_TOOL_CALLS, UseCaseConfig, UseCaseRegistry
from closetcast.domain.models import ModelRole
from tests.unit.agent.helpers import DEMO, DemoOutput


def test_add_get_and_names() -> None:
    registry = UseCaseRegistry(known_tools=frozenset({"echo", "boom"}))
    registry.add(DEMO)
    assert registry.get("demo") is DEMO
    assert registry.names() == ["demo"]
    assert DEMO.max_tool_calls == MAX_TOOL_CALLS == 8
    assert DEMO.model_role is ModelRole.AGENT


def test_duplicates_and_unknown_tools_are_rejected() -> None:
    registry = UseCaseRegistry(known_tools=frozenset({"echo"}))
    with pytest.raises(ValueError, match="unknown tools"):
        registry.add(DEMO)
    ok = UseCaseConfig("x", "p", frozenset({"echo"}), DemoOutput)
    registry.add(ok)
    with pytest.raises(ValueError, match="already registered"):
        registry.add(ok)
