"""Tool registry (LC12; business-logic-model 2).

Agent-visible tools are read-only (AD-3). ``execute`` never raises: every outcome
becomes a ``ToolResult`` the model sees. The codes ``TOOL_NOT_ALLOWED``,
``INVALID_TOOL_ARGUMENTS`` and ``TOOL_FAILED`` exist only inside the conversation.
Arguments and results are never logged.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Awaitable, Callable, Collection
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from closetcast.agent.llm import ToolDeclaration
from closetcast.domain.errors import ClosetCastError
from closetcast.domain.models import ToolCall, ToolError, ToolResult

logger = logging.getLogger(__name__)

MAX_ARGUMENT_CHARS = 10_000
_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")

ToolFn = Callable[[Any], Awaitable[BaseModel | dict[str, Any] | list[Any]]]


@dataclass(frozen=True)
class _Tool:
    name: str
    args_model: type[BaseModel]
    fn: ToolFn
    description: str


def _error(call_id: str, code: str, message: str) -> ToolResult:
    return ToolResult(call_id=call_id, ok=False, error=ToolError(code=code, message=message[:200]))


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, _Tool] = {}

    def register(
        self, name: str, args_model: type[BaseModel], fn: ToolFn, description: str
    ) -> None:
        if not _NAME_RE.fullmatch(name):
            raise ValueError("tool names are lowercase letters, digits and underscores")
        if name in self._tools:
            raise ValueError(f"tool already registered: {name}")
        self._tools[name] = _Tool(name, args_model, fn, description)

    def names(self) -> frozenset[str]:
        return frozenset(self._tools)

    def declarations(self, names: Collection[str]) -> list[ToolDeclaration]:
        return [
            ToolDeclaration(t.name, t.description, t.args_model)
            for name in sorted(names)
            if (t := self._tools.get(name)) is not None
        ]

    async def execute(self, call: ToolCall, allowed: Collection[str]) -> ToolResult:
        started = time.monotonic()
        result = await self._execute(call, allowed)
        logger.info(
            "tool call",
            extra={
                "tool": call.name if call.name in self._tools else "(unknown)",
                "result": "ok" if result.ok else (result.error.code if result.error else ""),
                "latency_ms": round((time.monotonic() - started) * 1000),
            },
        )
        return result

    async def _execute(self, call: ToolCall, allowed: Collection[str]) -> ToolResult:
        tool = self._tools.get(call.name)
        if tool is None or call.name not in allowed:
            return _error(call.call_id, "TOOL_NOT_ALLOWED", "This tool is not available.")
        if len(call.raw_arguments) > MAX_ARGUMENT_CHARS:
            return _error(call.call_id, "INVALID_TOOL_ARGUMENTS", "Arguments are too long.")
        try:
            raw = json.loads(call.raw_arguments or "{}")
            args = tool.args_model.model_validate(raw)
        except json.JSONDecodeError:
            return _error(call.call_id, "INVALID_TOOL_ARGUMENTS", "Arguments are not valid JSON.")
        except ValidationError as exc:
            fields = sorted(
                {".".join(str(p) for p in e["loc"]) or "arguments" for e in exc.errors()}
            )
            return _error(
                call.call_id, "INVALID_TOOL_ARGUMENTS", "Invalid fields: " + ", ".join(fields)
            )
        try:
            output = await tool.fn(args)
        except ClosetCastError as exc:
            return _error(call.call_id, exc.code, exc.message)
        except Exception:
            logger.exception("tool failed", extra={"tool": call.name})
            return _error(call.call_id, "TOOL_FAILED", "The tool failed. Try another approach.")
        data = output.model_dump(mode="json") if isinstance(output, BaseModel) else output
        return ToolResult(call_id=call.call_id, ok=True, data=data)
