"""OpenAI adapter: requests, error translation, retries, logging (nfr-design-patterns 2.1-2.2).

The SDK talks through an ``httpx2`` mock transport: no network, no real key.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import httpx2
import pytest

from closetcast.agent.llm import (
    LOCAL_PLACEHOLDER_KEY,
    FinalOutput,
    ImagePart,
    OpenAILLMClient,
    TextPart,
    ToolCallRequest,
    ToolCallsMessage,
    ToolDeclaration,
    ToolOutputMessage,
    UserMessage,
    local_http_client,
)
from closetcast.config import OPENAI_ADDRESS
from closetcast.domain.errors import (
    LLMAuthFailedError,
    LLMNotConfiguredError,
    LLMOutputInvalidError,
    LLMQuotaExhaustedError,
    LLMUnavailableError,
)
from closetcast.domain.models import ModelRole, ToolCall
from closetcast.logging_config import track_tokens
from tests.support.fixed import FixedRandom
from tests.support.settings import make_settings
from tests.unit.agent.helpers import DemoOutput, EchoArgs

SECRET_PROMPT = "PRIVATE-USER-TEXT-7f3a"
FAKE_KEY = "sk-test-not-a-real-key"


def message_response(text: str) -> dict[str, Any]:
    return {
        "id": "resp_1",
        "object": "response",
        "created_at": 0,
        "status": "completed",
        "model": "m",
        "output": [
            {
                "type": "message",
                "id": "msg_1",
                "role": "assistant",
                "status": "completed",
                "content": [{"type": "output_text", "text": text, "annotations": []}],
            }
        ],
        "usage": {"input_tokens": 11, "output_tokens": 7, "total_tokens": 18},
    }


def call_response(*calls: tuple[str, str, str]) -> dict[str, Any]:
    body = message_response("")
    body["output"] = [
        {
            "type": "function_call",
            "id": f"fc_{i}",
            "call_id": cid,
            "name": name,
            "arguments": args,
            "status": "completed",
        }
        for i, (cid, name, args) in enumerate(calls)
    ]
    return body


def error(
    status: int, code: str | None = None, headers: dict[str, str] | None = None
) -> httpx2.Response:
    return httpx2.Response(
        status, headers=headers, json={"error": {"message": "x", "type": code, "code": code}}
    )


class Status:
    def __init__(self) -> None:
        self.events: list[str] = []

    def on_llm_success(self) -> None:
        self.events.append("success")

    def on_llm_blocked(self, code: str) -> None:
        self.events.append(code)


class Harness:
    def __init__(self, tmp_path: Path, replies: list[httpx2.Response | Exception]) -> None:
        self.requests: list[dict[str, Any]] = []
        self.sleeps: list[float] = []
        self.status = Status()
        self._replies = replies

        def handler(request: httpx2.Request) -> httpx2.Response:
            self.requests.append(json.loads(request.content))
            reply = self._replies.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return reply

        async def sleep(seconds: float) -> None:
            self.sleeps.append(seconds)

        self.client = OpenAILLMClient(
            make_settings(tmp_path, openai_api_key=FAKE_KEY),
            self.status,
            http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
            sleep=sleep,
            rng=FixedRandom(0.0),
        )


def ok(body: dict[str, Any]) -> httpx2.Response:
    return httpx2.Response(200, json=body)


async def structured(h: Harness) -> DemoOutput:
    return await h.client.structured(
        model_role=ModelRole.FAST,
        system="Tag this photo.",
        user_parts=[TextPart(SECRET_PROMPT), ImagePart(b"\xff\xd8jpeg", "image/jpeg")],
        schema=DemoOutput,
        purpose="tag_photo",
    )


async def test_not_configured(tmp_path: Path) -> None:
    client = OpenAILLMClient(make_settings(tmp_path))
    with pytest.raises(LLMNotConfiguredError):
        await client.structured(
            model_role=ModelRole.FAST, system="s", user_parts=[], schema=DemoOutput, purpose="p"
        )


async def test_structured_request_and_logging(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    good = DemoOutput(item_ids=[1], explanation="ok")
    h = Harness(tmp_path, [ok(message_response(good.model_dump_json()))])
    with caplog.at_level(logging.DEBUG), track_tokens() as usage:
        assert await structured(h) == good
    assert (usage.llm_calls, usage.tokens_in, usage.tokens_out) == (1, 11, 7)
    body = h.requests[0]
    assert body["model"] == "gpt-6-luna" and body["store"] is False
    assert body["instructions"] == "Tag this photo."
    assert body["text"]["format"]["type"] == "json_schema"
    assert body["text"]["format"]["strict"] is True
    content = body["input"][0]["content"]
    assert content[1]["image_url"].startswith("data:image/jpeg;base64,")
    assert h.status.events == ["success"]
    record = next(r for r in caplog.records if r.getMessage() == "llm call")
    assert record.tokens_in == 11 and record.tokens_out == 7  # type: ignore[attr-defined]
    assert record.attempts == 1 and record.use_case == "tag_photo"  # type: ignore[attr-defined]
    for r in caplog.records:
        assert SECRET_PROMPT not in r.getMessage() and SECRET_PROMPT not in str(vars(r))
        assert FAKE_KEY not in str(vars(r))


async def test_invalid_structured_output(tmp_path: Path) -> None:
    h = Harness(tmp_path, [ok(message_response('{"item_ids": "nope"}'))])
    with pytest.raises(LLMOutputInvalidError):
        await structured(h)


@pytest.mark.parametrize("status", [401, 403])
async def test_auth_failures_are_blocked_and_not_retried(tmp_path: Path, status: int) -> None:
    h = Harness(tmp_path, [error(status)])
    with pytest.raises(LLMAuthFailedError):
        await structured(h)
    assert len(h.requests) == 1
    assert h.status.events == ["LLM_AUTH_FAILED"]


async def test_quota_is_blocked_and_not_retried(tmp_path: Path) -> None:
    h = Harness(tmp_path, [error(429, "insufficient_quota")])
    with pytest.raises(LLMQuotaExhaustedError):
        await structured(h)
    assert len(h.requests) == 1
    assert h.status.events == ["LLM_QUOTA_EXHAUSTED"]


async def test_rate_limit_retries_with_capped_retry_after(tmp_path: Path) -> None:
    replies: list[httpx2.Response | Exception] = [
        error(429, "rate_limit_exceeded", {"retry-after": "30"}) for _ in range(3)
    ]
    h = Harness(tmp_path, replies)
    with pytest.raises(LLMUnavailableError):
        await structured(h)
    assert len(h.requests) == 3
    assert h.sleeps == [20.0, 20.0]
    assert h.status.events == []  # temporary failures leave the AI status alone (BR-D5)


async def test_server_error_then_success(tmp_path: Path) -> None:
    good = DemoOutput(item_ids=[2], explanation="ok")
    h = Harness(tmp_path, [error(500), error(503), ok(message_response(good.model_dump_json()))])
    assert await structured(h) == good
    assert h.sleeps == [1.0, 2.0]  # exponential 1 s, 2 s (jitter 0 here)


async def test_network_errors_are_retried_then_unavailable(tmp_path: Path) -> None:
    replies: list[httpx2.Response | Exception] = [httpx2.ConnectError("down") for _ in range(3)]
    h = Harness(tmp_path, replies)
    with pytest.raises(LLMUnavailableError):
        await structured(h)
    assert len(h.requests) == 3
    assert h.sleeps == [1.0, 2.0]


async def test_bad_request_is_not_retried(tmp_path: Path) -> None:
    h = Harness(tmp_path, [error(400)])
    with pytest.raises(LLMUnavailableError):
        await structured(h)
    assert len(h.requests) == 1


TOOL = ToolDeclaration("echo", "Echo a value", EchoArgs)


async def tool_turn(
    h: Harness, tools: list[ToolDeclaration]
) -> ToolCallRequest | FinalOutput[DemoOutput]:
    return await h.client.tool_turn(
        model_role=ModelRole.AGENT,
        system="sys",
        messages=[
            UserMessage("context"),
            ToolCallsMessage((ToolCall(call_id="c0", name="echo", raw_arguments='{"value":1}'),)),
            ToolOutputMessage("c0", '{"ok": true}'),
        ],
        tools=tools,
        output_schema=DemoOutput,
        purpose="demo",
    )


async def test_tool_turn_returns_calls(tmp_path: Path) -> None:
    h = Harness(
        tmp_path,
        [ok(call_response(("c1", "echo", '{"value": 2}'), ("c2", "echo", '{"value": 3}')))],
    )
    reply = await tool_turn(h, [TOOL])
    assert isinstance(reply, ToolCallRequest)
    assert [c.call_id for c in reply.calls] == ["c1", "c2"]
    body = h.requests[0]
    assert body["model"] == "gpt-6.2-sol"
    assert body["tools"][0]["name"] == "echo" and body["tools"][0]["strict"] is True
    assert body["tools"][0]["parameters"]["additionalProperties"] is False
    assert [i.get("type", "message") for i in body["input"]] == [
        "message",
        "function_call",
        "function_call_output",
    ]


async def test_tool_turn_final_output_and_parse_problems(tmp_path: Path) -> None:
    h = Harness(
        tmp_path,
        [
            ok(message_response('{"item_ids": [1], "explanation": "e"}')),
            ok(message_response("not json")),
        ],
    )
    first = await tool_turn(h, [])
    assert isinstance(first, FinalOutput) and first.output is not None
    assert "tools" not in h.requests[0]
    second = await tool_turn(h, [])
    assert isinstance(second, FinalOutput) and second.output is None and second.problems


# ------------------------------------------------------------------ AI address (U2-S2 to S5)


class AddressHarness:
    """Records where each request goes and which credentials it carries."""

    def __init__(self, reply: httpx2.Response) -> None:
        self.requests: list[httpx2.Request] = []

        def handler(request: httpx2.Request) -> httpx2.Response:
            self.requests.append(request)
            return reply

        self.transport = httpx2.MockTransport(handler)


async def ask(client: OpenAILLMClient) -> DemoOutput:
    return await client.structured(
        model_role=ModelRole.FAST,
        system="s",
        user_parts=[TextPart("hello")],
        schema=DemoOutput,
        purpose="tag_photo",
    )


GOOD = DemoOutput(item_ids=[1], explanation="ok").model_dump_json()


async def test_openai_requests_go_to_openai_with_the_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The SDK reads this variable by itself; our checked setting must win.
    monkeypatch.setenv("OPENAI_BASE_URL", "http://example.com/v1")
    harness = AddressHarness(ok(message_response(GOOD)))
    client = OpenAILLMClient(
        make_settings(tmp_path, openai_api_key=FAKE_KEY, openai_base_url=OPENAI_ADDRESS),
        http_client=httpx2.AsyncClient(transport=harness.transport),
    )
    await ask(client)
    (request,) = harness.requests
    assert str(request.url) == f"{OPENAI_ADDRESS}/responses"
    assert request.headers["authorization"] == f"Bearer {FAKE_KEY}"


@pytest.mark.parametrize("key", [FAKE_KEY, None])
async def test_local_requests_never_carry_the_key(tmp_path: Path, key: str | None) -> None:
    harness = AddressHarness(ok(message_response(GOOD)))
    client = OpenAILLMClient(
        make_settings(tmp_path, openai_api_key=key, openai_base_url="http://127.0.0.1:11434/v1"),
        http_client=local_http_client(harness.transport),
    )
    await ask(client)
    (request,) = harness.requests
    assert str(request.url) == "http://127.0.0.1:11434/v1/responses"
    assert request.headers["authorization"] == f"Bearer {LOCAL_PLACEHOLDER_KEY}"
    assert FAKE_KEY not in str(request.headers.raw) + request.content.decode()


async def test_local_redirects_are_not_followed(tmp_path: Path) -> None:
    redirect = httpx2.Response(307, headers={"location": "https://example.com/v1/responses"})
    harness = AddressHarness(redirect)
    client = OpenAILLMClient(
        make_settings(tmp_path, openai_base_url="http://localhost:11434/v1"),
        http_client=local_http_client(harness.transport),
    )
    with pytest.raises(LLMUnavailableError):
        await ask(client)
    assert [r.url.host for r in harness.requests] == ["localhost"]
