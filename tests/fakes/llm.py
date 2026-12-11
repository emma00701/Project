"""Scripted fake LLM client: no key, no network (U1-M5)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from closetcast.agent.llm import (
    AgentMessage,
    FinalOutput,
    ImagePart,
    TextPart,
    ToolCallRequest,
    ToolDeclaration,
    parse_output,
)
from closetcast.domain.models import ModelRole, ToolCall


class ScriptExhausted(AssertionError):
    """The engine asked for more turns than the script has."""


@dataclass(frozen=True)
class Calls:
    """A turn where the model asks for tools: (name, raw JSON arguments) pairs."""

    calls: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Final:
    """A turn where the model answers with this raw text."""

    raw_text: str


Step = Calls | Final | Exception


def calls(*pairs: tuple[str, dict[str, Any] | str]) -> Calls:
    return Calls(tuple((n, a if isinstance(a, str) else json.dumps(a)) for n, a in pairs))


def final(value: BaseModel | dict[str, Any] | str) -> Final:
    if isinstance(value, BaseModel):
        return Final(value.model_dump_json())
    return Final(value if isinstance(value, str) else json.dumps(value))


@dataclass
class TurnRecord:
    model_role: ModelRole
    system: str
    messages: list[AgentMessage]
    tools: list[str]
    schema: type[BaseModel]
    purpose: str


@dataclass
class FakeLLMClient:
    script: list[Step] = field(default_factory=list)
    structured_script: list[BaseModel | Exception] = field(default_factory=list)
    turns: list[TurnRecord] = field(default_factory=list)
    structured_calls: list[tuple[ModelRole, str, list[TextPart | ImagePart]]] = field(
        default_factory=list
    )
    default: Step | None = None  # reply used when the script is exhausted
    closed: bool = False
    _counter: int = 0

    async def tool_turn[T: BaseModel](
        self,
        *,
        model_role: ModelRole,
        system: str,
        messages: Sequence[AgentMessage],
        tools: Sequence[ToolDeclaration],
        output_schema: type[T],
        purpose: str,
    ) -> ToolCallRequest | FinalOutput[T]:
        self.turns.append(
            TurnRecord(
                model_role, system, list(messages), [t.name for t in tools], output_schema, purpose
            )
        )
        if self.script:
            step = self.script.pop(0)
        elif self.default is not None:
            step = self.default
        else:
            raise ScriptExhausted(f"no scripted reply for turn {len(self.turns)}")
        if isinstance(step, Exception):
            raise step
        if isinstance(step, Calls):
            batch = []
            for name, raw in step.calls:
                self._counter += 1
                batch.append(
                    ToolCall(call_id=f"call_{self._counter}", name=name, raw_arguments=raw)
                )
            return ToolCallRequest(calls=tuple(batch))
        return parse_output(step.raw_text, output_schema)

    async def structured[T: BaseModel](
        self,
        *,
        model_role: ModelRole,
        system: str,
        user_parts: Sequence[TextPart | ImagePart],
        schema: type[T],
        purpose: str,
    ) -> T:
        self.structured_calls.append((model_role, system, list(user_parts)))
        if not self.structured_script:
            raise ScriptExhausted("no scripted structured reply")
        step = self.structured_script.pop(0)
        if isinstance(step, Exception):
            raise step
        return schema.model_validate(step.model_dump())

    async def aclose(self) -> None:
        self.closed = True
