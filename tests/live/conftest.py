"""Live smoke test support (U1-M4, NFR-M.6).

Each check records only its name, outcome, latency and LLM token counts, plus the
configured model names. No API key, prompt or response content is recorded or printed.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest

from closetcast.config import Settings, load_settings
from closetcast.container import AppContainer, build_container
from closetcast.logging_config import track_tokens

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RESULTS_FILE = Path(
    os.environ.get("LIVE_RESULTS_FILE", PROJECT_ROOT / "data" / "live-smoke-results.json")
)


@dataclass
class Measurement:
    check: str
    outcome: str
    latency_s: float
    llm_calls: int
    tokens_in: int
    tokens_out: int


MEASUREMENTS: list[Measurement] = []


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if os.environ.get("RUN_LIVE_TESTS") == "1":
        return
    skip = pytest.mark.skip(reason="live test: set RUN_LIVE_TESTS=1 to run")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip)


@contextmanager
def measured(check: str) -> Iterator[None]:
    started = time.perf_counter()
    outcome = "failed"
    with track_tokens() as usage:
        try:
            yield
            outcome = "passed"
        finally:
            latency = round(time.perf_counter() - started, 2)
            MEASUREMENTS.append(
                Measurement(
                    check, outcome, latency, usage.llm_calls, usage.tokens_in, usage.tokens_out
                )
            )


@pytest.fixture(scope="session")
def live_settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    # The key comes only from the gitignored .env; the database goes to a temporary folder.
    settings = load_settings(
        _env_file=PROJECT_ROOT / ".env", data_dir=tmp_path_factory.mktemp("live-data")
    )
    if not settings.llm_configured:
        pytest.fail("RUN_LIVE_TESTS=1 but OPENAI_API_KEY is not set in .env", pytrace=False)
    return settings


@pytest.fixture
async def live(live_settings: Settings) -> AsyncIterator[AppContainer]:
    container = build_container(live_settings)
    try:
        yield container
    finally:
        await container.aclose()


def pytest_terminal_summary(terminalreporter: pytest.TerminalReporter) -> None:
    if not MEASUREMENTS:
        return
    terminalreporter.section("live smoke latency (U1-M4)")
    for m in MEASUREMENTS:
        terminalreporter.write_line(
            f"{m.check:<30} {m.outcome:<7} {m.latency_s:>7.2f} s  "
            f"llm calls {m.llm_calls}, tokens in {m.tokens_in}, out {m.tokens_out}"
        )
    try:
        settings = Settings(_env_file=PROJECT_ROOT / ".env")
        models = {"fast": settings.openai_model_fast, "agent": settings.openai_model_agent}
    except Exception:  # settings problems are reported by the tests themselves
        models = {}
    RESULTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_FILE.write_text(
        json.dumps(
            {
                "run_at": datetime.now(tz=UTC).isoformat(timespec="seconds"),
                "models": models,
                "checks": [asdict(m) for m in MEASUREMENTS],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    terminalreporter.write_line(f"results written to {RESULTS_FILE}")
