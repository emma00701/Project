"""LLM adapter (LC10): provider-neutral types, ``LLMClient`` protocol, OpenAI Responses API.

- The OpenAI SDK's own retries are off. tenacity makes 3 attempts in total: waits of
  1 s then 2 s (+ jitter), or ``Retry-After`` when larger, capped at 20 s (U1-R3).
- Errors are translated per nfr-design-patterns 2.2, and the AI status is updated
  through ``AIStatusListener``.
- One log line per call: purpose, model, tokens, latency, attempts, result code.
  Prompt and response content are never logged (U1-S9).
"""

from __future__ import annotations

import asyncio
import base64
import logging
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import httpx2
import openai
from openai import AsyncOpenAI
from openai.lib._pydantic import to_strict_json_schema  # SDK helper used by responses.parse
from pydantic import BaseModel, ValidationError
from tenacity import AsyncRetrying, RetryCallState, retry_if_exception, stop_after_attempt

from closetcast.config import Settings
from closetcast.domain.clock import RandomSource, SystemRandom
from closetcast.domain.errors import (
    LLMAuthFailedError,
    LLMError,
    LLMNotConfiguredError,
    LLMOutputInvalidError,
    LLMQuotaExhaustedError,
    LLMUnavailableError,
)
from closetcast.domain.models import ModelRole, ToolCall
from closetcast.logging_config import record_llm_call
from closetcast.tools.http import Sleep

logger = logging.getLogger(__name__)

LLM_ATTEMPTS = 3
RETRY_AFTER_CAP_S = 20.0
JITTER_MAX_S = 0.5
LOCAL_PLACEHOLDER_KEY = "local-no-key"  # local servers ignore it; never the real key

# ------------------------------------------------------------------ neutral types


@dataclass(frozen=True)
class TextPart:
    text: str


@dataclass(frozen=True)
class ImagePart:
    data: bytes
    media_type: Literal["image/jpeg", "image/png", "image/webp"]


@dataclass(frozen=True)
class UserMessage:
    text: str


@dataclass(frozen=True)
class AssistantMessage:
    text: str


@dataclass(frozen=True)
class ToolCallsMessage:
    calls: tuple[ToolCall, ...]


@dataclass(frozen=True)
class ToolOutputMessage:
    call_id: str
    output: str


AgentMessage = UserMessage | AssistantMessage | ToolCallsMessage | ToolOutputMessage


@dataclass(frozen=True)
class ToolDeclaration:
    name: str
    description: str
    args_model: type[BaseModel]


@dataclass(frozen=True)
class ToolCallRequest:
    calls: tuple[ToolCall, ...]


@dataclass(frozen=True)
class FinalOutput[T: BaseModel]:
    """The model's final answer. ``output`` is None when it did not match the schema;
    ``problems`` then lists the field locations (never values)."""

    raw_text: str
    output: T | None
    problems: list[str] = field(default_factory=list)


class LLMClient(Protocol):
    async def structured[T: BaseModel](
        self,
        *,
        model_role: ModelRole,
        system: str,
        user_parts: Sequence[TextPart | ImagePart],
        schema: type[T],
        purpose: str,
    ) -> T: ...

    async def tool_turn[T: BaseModel](
        self,
        *,
        model_role: ModelRole,
        system: str,
        messages: Sequence[AgentMessage],
        tools: Sequence[ToolDeclaration],
        output_schema: type[T],
        purpose: str,
    ) -> ToolCallRequest | FinalOutput[T]: ...

    async def aclose(self) -> None: ...


class AIStatusListener(Protocol):
    """Implemented by the AI status service (BR-D3, BR-D4)."""

    def on_llm_success(self) -> None: ...

    def on_llm_blocked(self, code: str) -> None: ...


def parse_output[T: BaseModel](raw_text: str, schema: type[T]) -> FinalOutput[T]:
    """Parse model text into ``schema``. Problems name fields only (never values)."""
    try:
        return FinalOutput(raw_text=raw_text, output=schema.model_validate_json(raw_text))
    except ValidationError as exc:
        problems = [
            f"{'.'.join(str(p) for p in err['loc']) or 'output'}: {err['msg']}"
            for err in exc.errors(include_input=False, include_url=False)[:20]
        ]
        return FinalOutput(raw_text=raw_text, output=None, problems=problems)


# ------------------------------------------------------------------ OpenAI adapter


def _schema_name(schema: type[BaseModel]) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "_", schema.__name__)[:64] or "output"


def _text_format(schema: type[BaseModel]) -> dict[str, Any]:
    return {
        "format": {
            "type": "json_schema",
            "name": _schema_name(schema),
            "schema": to_strict_json_schema(schema),
            "strict": True,
        }
    }


def _part(part: TextPart | ImagePart) -> dict[str, Any]:
    if isinstance(part, TextPart):
        return {"type": "input_text", "text": part.text}
    encoded = base64.b64encode(part.data).decode("ascii")
    return {
        "type": "input_image",
        "image_url": f"data:{part.media_type};base64,{encoded}",
        "detail": "auto",
    }


def _input_items(messages: Sequence[AgentMessage]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for message in messages:
        if isinstance(message, UserMessage):
            items.append({"role": "user", "content": message.text})
        elif isinstance(message, AssistantMessage):
            items.append({"role": "assistant", "content": message.text})
        elif isinstance(message, ToolCallsMessage):
            items.extend(
                {
                    "type": "function_call",
                    "call_id": call.call_id,
                    "name": call.name,
                    "arguments": call.raw_arguments,
                }
                for call in message.calls
            )
        else:
            items.append(
                {
                    "type": "function_call_output",
                    "call_id": message.call_id,
                    "output": message.output,
                }
            )
    return items


def _is_quota(exc: BaseException) -> bool:
    return isinstance(exc, openai.RateLimitError) and "insufficient_quota" in (
        exc.code,
        exc.type,
    )


def _retryable(exc: BaseException) -> bool:
    if isinstance(exc, openai.RateLimitError):
        return not _is_quota(exc)
    if isinstance(exc, openai.APIStatusError):
        return exc.status_code >= 500
    return isinstance(exc, openai.APIConnectionError)  # includes timeouts


def _retry_after_s(exc: BaseException | None) -> float:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    if headers is None:
        return 0.0
    try:
        if "retry-after-ms" in headers:
            return float(headers["retry-after-ms"]) / 1000
        if "retry-after" in headers:
            return float(headers["retry-after"])
    except ValueError:
        return 0.0
    return 0.0


def _translate(exc: Exception) -> LLMError:
    status = getattr(exc, "status_code", None)
    reason = f"HTTP {status}" if status else type(exc).__name__
    if isinstance(exc, openai.AuthenticationError | openai.PermissionDeniedError):
        return LLMAuthFailedError(internal=reason)
    if _is_quota(exc):
        return LLMQuotaExhaustedError(internal=reason)
    return LLMUnavailableError(internal=reason)


def local_http_client(transport: httpx2.AsyncBaseTransport | None = None) -> httpx2.AsyncClient:
    """HTTP client for an AI server on this computer (U2-S4).

    Redirects and proxy settings are ignored, so photos can't leave the computer that way.
    """
    return httpx2.AsyncClient(transport=transport, follow_redirects=False, trust_env=False)


class OpenAILLMClient:
    """``LLMClient`` over the OpenAI Responses API.

    The address always comes from ``Settings``: the SDK would otherwise read
    ``OPENAI_BASE_URL`` from the environment itself, without our checks.
    """

    def __init__(
        self,
        settings: Settings,
        status: AIStatusListener | None = None,
        *,
        http_client: httpx2.AsyncClient | None = None,
        sleep: Sleep = asyncio.sleep,
        rng: RandomSource | None = None,
    ) -> None:
        self._settings = settings
        self._status = status
        self._sleep = sleep
        self._rng = rng or SystemRandom()
        self._client: AsyncOpenAI | None = None
        address = settings.ai_address
        key = settings.openai_api_key
        if address.kind == "local":
            self._client = AsyncOpenAI(
                api_key=LOCAL_PLACEHOLDER_KEY,
                base_url=address.url,
                max_retries=0,
                http_client=http_client or local_http_client(),
            )
        elif key is not None:
            self._client = AsyncOpenAI(
                api_key=key.get_secret_value(),
                base_url=address.url,
                max_retries=0,
                http_client=http_client,
            )

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.close()

    def _model(self, role: ModelRole) -> tuple[str, float]:
        s = self._settings
        if role is ModelRole.FAST:
            return s.openai_model_fast, s.openai_timeout_fast_s
        return s.openai_model_agent, s.openai_timeout_agent_s

    def _wait(self, state: RetryCallState) -> float:
        exc = state.outcome.exception() if state.outcome else None
        exponential = 2.0 ** (state.attempt_number - 1) + self._rng.uniform(0, JITTER_MAX_S)
        return max(min(_retry_after_s(exc), RETRY_AFTER_CAP_S), exponential)

    async def _create(self, purpose: str, role: ModelRole, **kwargs: Any) -> Any:
        if self._client is None:
            raise LLMNotConfiguredError()
        client = self._client
        model, timeout = self._model(role)
        attempts = 0
        started = time.monotonic()

        async def once() -> Any:
            nonlocal attempts
            attempts += 1
            return await client.responses.create(
                model=model, timeout=timeout, store=False, **kwargs
            )

        def log_retry(state: RetryCallState) -> None:
            exc = state.outcome.exception() if state.outcome else None
            logger.warning(
                "llm retry",
                extra={
                    "use_case": purpose,
                    "attempt": state.attempt_number,
                    "reason": type(exc).__name__,
                },
            )

        retrying = AsyncRetrying(
            stop=stop_after_attempt(LLM_ATTEMPTS),
            wait=self._wait,
            retry=retry_if_exception(_retryable),
            before_sleep=log_retry,
            sleep=self._sleep,
            reraise=True,
        )
        log: dict[str, Any] = {"use_case": purpose, "model": model}
        try:
            response: Any = await retrying(once)
        except openai.OpenAIError as exc:
            error = _translate(exc)
            log.update(
                attempts=attempts,
                result=error.code,
                reason=error.internal,
                latency_ms=round((time.monotonic() - started) * 1000),
            )
            logger.warning("llm call", extra=log)
            record_llm_call(None, None)
            if self._status is not None and isinstance(
                error, LLMAuthFailedError | LLMQuotaExhaustedError
            ):
                self._status.on_llm_blocked(error.code)
            raise error from None
        usage = getattr(response, "usage", None)
        tokens_in = getattr(usage, "input_tokens", None)
        tokens_out = getattr(usage, "output_tokens", None)
        record_llm_call(tokens_in, tokens_out)
        log.update(
            attempts=attempts,
            result="ok",
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            latency_ms=round((time.monotonic() - started) * 1000),
        )
        logger.info("llm call", extra=log)
        if self._status is not None:
            self._status.on_llm_success()
        return response

    async def structured[T: BaseModel](
        self,
        *,
        model_role: ModelRole,
        system: str,
        user_parts: Sequence[TextPart | ImagePart],
        schema: type[T],
        purpose: str,
    ) -> T:
        response = await self._create(
            purpose,
            model_role,
            instructions=system,
            input=[{"role": "user", "content": [_part(p) for p in user_parts]}],
            text=_text_format(schema),
        )
        result = parse_output(response.output_text or "", schema)
        if result.output is None:
            raise LLMOutputInvalidError(internal="; ".join(result.problems))
        return result.output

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
        kwargs: dict[str, Any] = {
            "instructions": system,
            "input": _input_items(messages),
            "text": _text_format(output_schema),
        }
        if tools:
            kwargs["tools"] = [
                {
                    "type": "function",
                    "name": t.name,
                    "description": t.description,
                    "parameters": to_strict_json_schema(t.args_model),
                    "strict": True,
                }
                for t in tools
            ]
            kwargs["tool_choice"] = "auto"
        response = await self._create(purpose, model_role, **kwargs)
        calls = tuple(
            ToolCall(call_id=item.call_id, name=item.name, raw_arguments=item.arguments)
            for item in response.output
            if getattr(item, "type", None) == "function_call"
        )
        if calls:
            return ToolCallRequest(calls=calls)
        return parse_output(response.output_text or "", output_schema)
