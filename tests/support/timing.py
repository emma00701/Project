"""Response-time helper (U1-P3: non-AI pages respond within 1 s)."""

from __future__ import annotations

import statistics
import time
from collections.abc import Callable

from starlette.testclient import TestClient


def time_call[T](fn: Callable[[], T]) -> tuple[T, float]:
    started = time.perf_counter()
    result = fn()
    return result, time.perf_counter() - started


def median_response_seconds(client: TestClient, path: str, runs: int = 5) -> float:
    """Median wall time of ``runs`` GET requests (first warm-up request not counted)."""
    client.get(path)
    samples = []
    for _ in range(runs):
        response, seconds = time_call(lambda: client.get(path))
        assert response.status_code < 500, (path, response.status_code)
        samples.append(seconds)
    return statistics.median(samples)
