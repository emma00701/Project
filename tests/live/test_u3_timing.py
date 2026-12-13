"""Live timing of U3's AI requests (U3-P1; NFR design section 9). Not run in CI.

Run with:  RUN_LIVE_TESTS=1 uv run pytest -m live tests/live/test_u3_timing.py -s
Five runs each of daily outfit, daily refinement, event parsing and occasion plan:
20 requests, about 20 to 35 OpenAI calls (one second try allowed per request). Weather
and Nominatim are faked. Targets (measured, not enforced): daily and refinement 15 s
or less, occasion 20 s or less, parsing 5 s or less, as medians.

Prints the median time and token counts per request type, with the model names. No
prompt or response text is printed or recorded.
"""

from __future__ import annotations

import contextlib
import statistics
from datetime import date, timedelta
from pathlib import Path

import pytest

from closetcast.config import Settings
from closetcast.domain.errors import ClosetCastError
from closetcast.domain.models import (
    ConfirmedEvent,
    DailyRequest,
    DailyTarget,
    EventSetting,
    GuideType,
    RefineRequest,
)
from tests.live.conftest import MEASUREMENTS, measured
from tests.live.u3_support import live_u3

pytestmark = pytest.mark.live

RUNS = 5
TARGETS_S = {"daily": 15, "refine_daily": 15, "parse_event": 5, "occasion": 20}
PLANS = "Lab in the morning, then dinner with friends."
DESCRIPTION = "Team dinner at Example Bistro in Ithaca next Friday. Smart casual."


def event(today: date) -> ConfirmedEvent:
    return ConfirmedEvent(
        description=DESCRIPTION,
        title="Team dinner",
        event_date=today + timedelta(days=5),
        city="Ithaca",
        venue="Example Bistro",
        setting=EventSetting.INDOOR,
        guide_type=GuideType.SMART_CASUAL,
    )


async def test_u3_request_timing(
    live_settings: Settings, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    async with live_u3(live_settings, tmp_path) as container:
        today = container.clock.today()
        for n in range(1, RUNS + 1):
            # A failed request is measured as "failed" and the runs go on.
            with contextlib.suppress(ClosetCastError), measured(f"daily {n}"):
                await container.daily.recommend(DailyRequest(target=DailyTarget.TODAY, plans=PLANS))
            with contextlib.suppress(ClosetCastError), measured(f"refine_daily {n}"):
                await container.refinement.refine_daily(
                    DailyTarget.TODAY, RefineRequest(feedback="Something a bit smarter")
                )
            with contextlib.suppress(ClosetCastError), measured(f"parse_event {n}"):
                await container.occasions.parse(DESCRIPTION)
            with contextlib.suppress(ClosetCastError), measured(f"occasion {n}"):
                await container.occasions.plan(event(today))

    with capsys.disabled():
        print("\nU3 timing (U3-P1): median of passed runs; target in brackets")
        for kind, target in TARGETS_S.items():
            runs = [m for m in MEASUREMENTS if m.check.rsplit(" ", 1)[0] == kind]
            passed = [m.latency_s for m in runs if m.outcome == "passed"]
            median = f"{statistics.median(passed):.2f} s" if passed else "n/a"
            tokens_in = sum(m.tokens_in for m in runs)
            tokens_out = sum(m.tokens_out for m in runs)
            calls = sum(m.llm_calls for m in runs)
            print(
                f"  {kind:<13} {median:>8} (<= {target} s)  passed {len(passed)}/{len(runs)}, "
                f"llm calls {calls}, tokens in {tokens_in}, out {tokens_out}"
            )
    assert len([m for m in MEASUREMENTS if m.check.split(" ")[0] in TARGETS_S]) == 4 * RUNS
