"""Shared pieces for agent tests: a demo output schema, tools and a use case."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from closetcast.agent.tools_registry import ToolRegistry
from closetcast.agent.usecases import UseCaseConfig
from closetcast.domain.errors import WeatherUnavailableError
from closetcast.domain.models import PlanningContext

OWNED = {1, 2, 3, 4, 5}
SYSTEM_PROMPT = "Fixed system prompt for tests."


class DemoOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_ids: list[int] = Field(min_length=1, max_length=10)
    explanation: str = Field(min_length=1, max_length=1000)


class EchoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    value: int


class EchoOut(BaseModel):
    value: int


def owned_validator(output: DemoOutput) -> list[str]:
    unknown = sorted(set(output.item_ids) - OWNED)
    return [f"UNKNOWN_CLOSET_ITEM: items not in the closet: {unknown}"] if unknown else []


def make_registry(executed: list[str] | None = None) -> ToolRegistry:
    registry = ToolRegistry()

    async def echo(args: EchoArgs) -> EchoOut:
        if executed is not None:
            executed.append("echo")
        return EchoOut(value=args.value)

    async def boom(args: EchoArgs) -> EchoOut:
        if executed is not None:
            executed.append("boom")
        if args.value % 2:
            raise WeatherUnavailableError()
        raise RuntimeError("unexpected")

    async def not_allowed(args: EchoArgs) -> EchoOut:
        if executed is not None:
            executed.append("not_allowed")
        return EchoOut(value=args.value)

    registry.register("echo", EchoArgs, echo, "Echo a value")
    registry.register("boom", EchoArgs, boom, "Always fails")
    registry.register("not_allowed", EchoArgs, not_allowed, "Registered but not allowed")
    return registry


DEMO = UseCaseConfig(
    name="demo",
    system_prompt=SYSTEM_PROMPT,
    allowed_tools=frozenset({"echo", "boom"}),
    output_schema=DemoOutput,
)


def context() -> PlanningContext:
    from datetime import date

    return PlanningContext(today=date(2026, 12, 11), labels=["context-marker"])
