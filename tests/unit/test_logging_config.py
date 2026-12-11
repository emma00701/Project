"""JSON logging, redaction and context (U1-S9, U1-S10)."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

from closetcast.logging_config import JsonFormatter, configure_logging, log_context, redact
from tests.support.settings import make_settings


def _record(msg: str = "hello", **extra: object) -> logging.LogRecord:
    record = logging.LogRecord("closetcast.test", logging.INFO, __file__, 1, msg, None, None)
    for key, value in extra.items():
        setattr(record, key, value)
    return record


def test_json_fields() -> None:
    entry = json.loads(JsonFormatter().format(_record(use_case="tag_photo", tokens_in=12)))
    assert entry["level"] == "INFO"
    assert entry["logger"] == "closetcast.test"
    assert entry["message"] == "hello"
    assert entry["use_case"] == "tag_photo" and entry["tokens_in"] == 12
    assert entry["ts"].endswith("+00:00")


def test_context_ids_are_included_and_reset() -> None:
    with log_context(request_id="abc123", job_id=7):
        entry = json.loads(JsonFormatter().format(_record()))
    assert entry["request_id"] == "abc123" and entry["job_id"] == 7
    after = json.loads(JsonFormatter().format(_record()))
    assert "request_id" not in after and "job_id" not in after


def test_sensitive_extras_are_redacted() -> None:
    line = JsonFormatter().format(
        _record(
            prompt="my secret itinerary",
            api_key="sk-live-123",
            details={"text": "Paris trip", "count": 2, "nested": [{"authorization": "Bearer x"}]},
        )
    )
    assert "secret itinerary" not in line
    assert "sk-live" not in line
    assert "Paris trip" not in line
    assert "Bearer" not in line
    entry = json.loads(line)
    assert entry["prompt"] == "[redacted 19 chars]"
    assert entry["details"]["count"] == 2


def test_redact_keeps_safe_values() -> None:
    assert redact({"status": 200, "path": "/health"}) == {"status": 200, "path": "/health"}
    assert redact(b"\x00\x01", "image") == "[redacted 2 chars]"


def test_exception_traceback_logged() -> None:
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        import sys

        record = _record()
        record.exc_info = sys.exc_info()
    entry = json.loads(JsonFormatter().format(record))
    assert entry["exc_type"] == "RuntimeError"
    assert "boom" in entry["traceback"]


@pytest.fixture
def restore_logging() -> Iterator[None]:
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    yield
    for handler in list(root.handlers):
        if handler not in handlers:
            root.removeHandler(handler)
            handler.close()
    root.setLevel(level)
    logging.getLogger("uvicorn.access").disabled = False


def test_configure_logging_writes_json_file_and_disables_access_log(
    tmp_path: Path, restore_logging: None
) -> None:
    settings = make_settings(tmp_path)
    configure_logging(settings)
    configure_logging(settings)  # idempotent: no duplicate handlers
    marked = [h for h in logging.getLogger().handlers if getattr(h, "_closetcast_handler", False)]
    assert len(marked) == 2
    logging.getLogger("closetcast.test").info("started", extra={"port": 8000})
    for handler in marked:
        handler.flush()
    lines = (tmp_path / "logs" / "closetcast.log").read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[-1])["port"] == 8000
    assert logging.getLogger("uvicorn.access").disabled
    file_handler = next(h for h in marked if hasattr(h, "backupCount"))
    assert file_handler.backupCount == 90


# ---- per-request token totals (NFR Design 3.4) ------------------------------------


async def test_track_tokens_sums_calls_from_parallel_tasks() -> None:
    import asyncio

    from closetcast.logging_config import record_llm_call, token_usage_var, track_tokens

    record_llm_call(5, 5)  # outside a request: ignored, no error
    with track_tokens() as usage:

        async def call(n: int) -> None:
            record_llm_call(n, n * 2)

        await asyncio.gather(call(1), call(2), call(3))
        record_llm_call(None, None)  # a failed call has no usage
    assert (usage.llm_calls, usage.tokens_in, usage.tokens_out) == (4, 6, 12)
    assert token_usage_var.get() is None
