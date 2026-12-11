"""Agent engine (LC13; business-logic-model 1; FR-9.1 to 9.4, US-9.2, US-9.5).

Bounded loop: at most 8 executed tool calls (parallel calls counted one by one), then
at most two turns with tools disabled (one partial turn, one validation retry). The
output is validated by the caller's validator; problems after the retry fail closed
with ``LLM_OUTPUT_INVALID``. ``LLM_*`` errors from any turn end the run at once.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from functools import cache
from typing import Any, cast

from pydantic import BaseModel, Field, create_model

from closetcast.agent import prompts
from closetcast.agent.llm import (
    AgentMessage,
    AssistantMessage,
    FinalOutput,
    LLMClient,
    ToolCallRequest,
    ToolCallsMessage,
    ToolOutputMessage,
    UserMessage,
)
from closetcast.agent.tools_registry import ToolRegistry
from closetcast.agent.usecases import MAX_TOOL_CALLS, UseCaseConfig
from closetcast.domain.errors import LLMOutputInvalidError
from closetcast.domain.models import (
    FALLBACK_PARTIAL_NOTE,
    AgentResult,
    PlanningContext,
    ToolError,
    ToolResult,
)

logger = logging.getLogger(__name__)

MAX_NOTE_CHARS = 500


@cache
def partial_envelope(schema: type[BaseModel]) -> type[BaseModel]:
    """Output shape for the partial turn: the normal output plus a short note."""
    return create_model(
        f"Partial{schema.__name__}",
        output=(schema, ...),
        note=(str | None, Field(default=None, description="What is incomplete")),
    )


def _cap_result(call_id: str) -> str:
    error = ToolError(code=prompts.CAP_NOT_EXECUTED_CODE, message=prompts.CAP_NOT_EXECUTED_MESSAGE)
    return ToolResult(call_id=call_id, ok=False, error=error).model_dump_json()


class AgentEngine:
    def __init__(self, llm: LLMClient, registry: ToolRegistry) -> None:
        self._llm = llm
        self._registry = registry

    async def run[T: BaseModel](
        self,
        config: UseCaseConfig[T],
        context: PlanningContext,
        user_data: str,
        validator: Callable[[T], list[str]],
    ) -> AgentResult[T]:
        messages: list[AgentMessage] = [
            UserMessage(prompts.CONTEXT_INTRO + context.model_dump_json())
        ]
        if user_data.strip():
            messages.append(UserMessage(prompts.delimit_user_data(user_data)))
        tools = self._registry.declarations(config.allowed_tools)
        calls_used = 0
        partial = False
        note: str | None = None

        while True:
            reply = await self._turn(config, messages, tools, config.output_schema)
            if isinstance(reply, FinalOutput):
                final: FinalOutput[T] = reply
                break
            messages.append(ToolCallsMessage(reply.calls))
            skipped = False
            for call in reply.calls:
                if calls_used < MAX_TOOL_CALLS:
                    calls_used += 1
                    result = await self._registry.execute(call, config.allowed_tools)
                    messages.append(ToolOutputMessage(call.call_id, result.model_dump_json()))
                else:
                    skipped = True
                    messages.append(ToolOutputMessage(call.call_id, _cap_result(call.call_id)))
            if skipped:
                partial = True
                final, note = await self._partial_turn(config, messages)
                break

        problems = self._problems(final, validator)
        retry_used = False
        if problems:
            retry_used = True
            messages.append(AssistantMessage(final.raw_text))
            messages.append(UserMessage(prompts.RETRY_INSTRUCTION + "\n".join(problems)))
            final = self._as_final(await self._turn(config, messages, [], config.output_schema))
            problems = self._problems(final, validator)
        if problems or final.output is None:
            self._log(config, calls_used, partial, retry_used, "LLM_OUTPUT_INVALID")
            raise LLMOutputInvalidError(internal="; ".join(problems)[:2000])

        self._log(config, calls_used, partial, retry_used, "ok")
        return AgentResult(
            output=final.output,
            partial=partial,
            note=note if partial else None,
            tool_calls=calls_used,
            validation_retry_used=retry_used,
        )

    async def _turn(
        self,
        config: UseCaseConfig[Any],
        messages: list[AgentMessage],
        tools: list[Any],
        schema: type[BaseModel],
    ) -> ToolCallRequest | FinalOutput[Any]:
        return await self._llm.tool_turn(
            model_role=config.model_role,
            system=config.system_prompt,
            messages=messages,
            tools=tools,
            output_schema=schema,
            purpose=config.name,
        )

    @staticmethod
    def _as_final(reply: ToolCallRequest | FinalOutput[Any]) -> FinalOutput[Any]:
        """In a tools-disabled turn, a tool call is just an unusable answer."""
        if isinstance(reply, ToolCallRequest):
            return FinalOutput(raw_text="", output=None, problems=[prompts.TOOLS_DISABLED_PROBLEM])
        return reply

    async def _partial_turn[T: BaseModel](
        self, config: UseCaseConfig[T], messages: list[AgentMessage]
    ) -> tuple[FinalOutput[T], str]:
        """One turn with tools disabled asking for the best output and a note (Q6)."""
        messages.append(UserMessage(prompts.PARTIAL_INSTRUCTION))
        envelope = partial_envelope(config.output_schema)
        reply = self._as_final(await self._turn(config, messages, [], envelope))
        if reply.output is None:
            return FinalOutput(reply.raw_text, None, reply.problems), FALLBACK_PARTIAL_NOTE
        output = cast(T, reply.output.output)
        note = (reply.output.note or "").strip()[:MAX_NOTE_CHARS]
        raw = output.model_dump_json()
        return FinalOutput(raw_text=raw, output=output), note or FALLBACK_PARTIAL_NOTE

    @staticmethod
    def _problems[T: BaseModel](
        final: FinalOutput[T], validator: Callable[[T], list[str]]
    ) -> list[str]:
        if final.output is None:
            return final.problems or ["the answer did not match the required format"]
        return [str(p) for p in validator(final.output)]

    @staticmethod
    def _log(
        config: UseCaseConfig[Any], calls: int, partial: bool, retry: bool, result: str
    ) -> None:
        logger.info(
            "agent run",
            extra={
                "use_case": config.name,
                "tool_calls": calls,
                "partial": partial,
                "validation_retry_used": retry,
                "result": result,
            },
        )
