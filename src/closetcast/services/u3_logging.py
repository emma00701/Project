"""One log line per U3 request (U3-S4; NFR design 8): no user text, ever."""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from closetcast.domain.errors import ClosetCastError

logger = logging.getLogger("closetcast.u3")


@contextmanager
def request_log(use_case: str) -> Iterator[dict[str, Any]]:
    """Yields a dict for ``retry_used``, ``items_in_context`` and ``gaps``."""
    fields: dict[str, Any] = {"retry_used": False, "items_in_context": 0, "gaps": 0}
    started = time.monotonic()
    outcome = "ok"
    try:
        yield fields
    except ClosetCastError as exc:
        outcome = exc.code
        raise
    except Exception:
        outcome = "INTERNAL_ERROR"
        raise
    finally:
        logger.info(
            "u3 request",
            extra={
                "use_case": use_case,
                "outcome": outcome,
                "latency_ms": round((time.monotonic() - started) * 1000),
                **fields,
            },
        )
