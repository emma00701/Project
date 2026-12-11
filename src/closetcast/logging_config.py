"""JSON logging with redaction and request/job context (LC2; U1-S9, U1-S10, U1-A5).

Rule: user text, prompts, responses, keys and upstream bodies are never logged. The
redaction below is a safety net behind that rule, not a replacement for it.
"""

from __future__ import annotations

import json
import logging
import sys
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from logging.handlers import TimedRotatingFileHandler
from typing import Any

from closetcast.config import Settings

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
job_id_var: ContextVar[int | None] = ContextVar("job_id", default=None)


@dataclass
class TokenUsage:
    """LLM token totals for one request (NFR Design 3.4). Shared by the request's tasks."""

    llm_calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0


token_usage_var: ContextVar[TokenUsage | None] = ContextVar("token_usage", default=None)

REDACTED_KEYS = frozenset(
    {
        "api_key",
        "openai_api_key",
        "authorization",
        "cookie",
        "prompt",
        "content",
        "text",
        "image",
        "input",
        "output",
        "body",
    }
)
LOG_RETENTION_DAYS = 90
_HANDLER_MARK = "_closetcast_handler"

# Attributes every LogRecord has; anything else came from ``extra=``.
_STANDARD_ATTRS = frozenset(vars(logging.LogRecord("", 0, "", 0, "", None, None))) | {
    "message",
    "asctime",
    "taskName",
}


def redact(value: Any, key: str | None = None) -> Any:
    """Replace values under sensitive keys with a marker (recursively)."""
    if key is not None and key.lower() in REDACTED_KEYS:
        if isinstance(value, str | bytes):
            return f"[redacted {len(value)} chars]"
        return "[redacted]"
    if isinstance(value, Mapping):
        return {str(k): redact(v, str(k)) for k, v in value.items()}
    if isinstance(value, list | tuple | set | frozenset):
        return [redact(v) for v in value]
    if isinstance(value, str | int | float | bool) or value is None:
        return value
    return str(value)


class JsonFormatter(logging.Formatter):
    """One JSON object per line: timestamp, level, logger, message, context, extras."""

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = request_id_var.get()
        if request_id is not None:
            entry["request_id"] = request_id
        job_id = job_id_var.get()
        if job_id is not None:
            entry["job_id"] = job_id
        for name, value in vars(record).items():
            if name not in _STANDARD_ATTRS and not name.startswith("_"):
                entry[name] = redact(value, name)
        if record.exc_info:
            entry["exc_type"] = record.exc_info[0].__name__ if record.exc_info[0] else None
            entry["traceback"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False, default=str)


def configure_logging(settings: Settings) -> None:
    """Console and daily rotating file (90 files), JSON; Uvicorn access log off.

    Safe to call more than once: handlers installed earlier are replaced.
    """
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, _HANDLER_MARK, False):
            root.removeHandler(handler)
            handler.close()

    formatter = JsonFormatter()
    console = logging.StreamHandler(sys.stderr)
    settings.log_dir.mkdir(parents=True, exist_ok=True)
    file_handler = TimedRotatingFileHandler(
        settings.log_dir / "closetcast.log",
        when="midnight",
        backupCount=LOG_RETENTION_DAYS,
        encoding="utf-8",
        utc=True,
    )
    for handler in (console, file_handler):
        handler.setFormatter(formatter)
        setattr(handler, _HANDLER_MARK, True)
        root.addHandler(handler)
    root.setLevel(logging.DEBUG if settings.debug else logging.INFO)

    # Uvicorn: our formatter for its own messages; access log off (we log requests).
    for name in ("uvicorn", "uvicorn.error"):
        uv_logger = logging.getLogger(name)
        uv_logger.handlers.clear()
        uv_logger.propagate = True
    access = logging.getLogger("uvicorn.access")
    access.handlers.clear()
    access.propagate = False
    access.disabled = True
    # Third-party request logs can include URLs with user text (city names): quieter.
    for name in ("httpx", "httpcore", "openai"):
        logging.getLogger(name).setLevel(logging.WARNING)


@contextmanager
def log_context(*, request_id: str | None = None, job_id: int | None = None) -> Iterator[None]:
    """Bind the request ID and/or job ID for every log line inside the block."""
    request_token = request_id_var.set(request_id) if request_id is not None else None
    job_token = job_id_var.set(job_id) if job_id is not None else None
    try:
        yield
    finally:
        if job_token is not None:
            job_id_var.reset(job_token)
        if request_token is not None:
            request_id_var.reset(request_token)


@contextmanager
def track_tokens() -> Iterator[TokenUsage]:
    """Sum LLM token counts for everything inside the block (the request context)."""
    usage = TokenUsage()
    token = token_usage_var.set(usage)
    try:
        yield usage
    finally:
        token_usage_var.reset(token)


def record_llm_call(tokens_in: int | None, tokens_out: int | None) -> None:
    """Add one LLM call to the current request's totals (no-op outside a request)."""
    usage = token_usage_var.get()
    if usage is None:
        return
    usage.llm_calls += 1
    usage.tokens_in += tokens_in or 0
    usage.tokens_out += tokens_out or 0
