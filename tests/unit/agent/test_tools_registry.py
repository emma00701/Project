"""ToolRegistry examples (business-logic-model 2)."""

from __future__ import annotations

import pytest

from closetcast.domain.models import ToolCall
from tests.unit.agent.helpers import EchoArgs, make_registry

ALLOWED = {"echo", "boom"}


def call(name: str, raw: str) -> ToolCall:
    return ToolCall(call_id="c1", name=name, raw_arguments=raw)


async def test_ok_result() -> None:
    result = await make_registry().execute(call("echo", '{"value": 4}'), ALLOWED)
    assert result.ok and result.data == {"value": 4} and result.call_id == "c1"


@pytest.mark.parametrize("name", ["not_allowed", "unknown_tool"])
async def test_not_allowed(name: str) -> None:
    result = await make_registry().execute(call(name, '{"value": 1}'), ALLOWED)
    assert result.error is not None and result.error.code == "TOOL_NOT_ALLOWED"


@pytest.mark.parametrize(
    ("raw", "fragment"),
    [
        ("{", "not valid JSON"),
        ('{"value": "secret-text"}', "value"),
        ('{"value": 1, "extra": 2}', "extra"),
        ("x" * 10_001, "too long"),
    ],
)
async def test_invalid_arguments(raw: str, fragment: str) -> None:
    result = await make_registry().execute(call("echo", raw), ALLOWED)
    assert result.error is not None and result.error.code == "INVALID_TOOL_ARGUMENTS"
    assert fragment in result.error.message
    assert "secret-text" not in result.error.message  # field names only


async def test_domain_error_and_unexpected_error() -> None:
    registry = make_registry()
    domain = await registry.execute(call("boom", '{"value": 1}'), ALLOWED)
    other = await registry.execute(call("boom", '{"value": 2}'), ALLOWED)
    assert domain.error is not None and domain.error.code == "WEATHER_UNAVAILABLE"
    assert domain.error.message == "Weather unavailable. Try again."
    assert other.error is not None and other.error.code == "TOOL_FAILED"


def test_register_rules() -> None:
    registry = make_registry()

    async def fn(args: EchoArgs) -> dict[str, int]:
        return {}

    with pytest.raises(ValueError):
        registry.register("echo", EchoArgs, fn, "dup")
    with pytest.raises(ValueError):
        registry.register("Bad-Name", EchoArgs, fn, "bad")


def test_declarations_filter_and_sort() -> None:
    names = [d.name for d in make_registry().declarations({"echo", "boom", "missing"})]
    assert names == ["boom", "echo"]
