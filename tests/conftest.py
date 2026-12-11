"""Shared test configuration.

Hypothesis profiles (U1-M3, PBT-08):
- ``dev`` (default): 100 examples, random seed; on failure Hypothesis prints the seed
  and the shrunk example, plus a ``@reproduce_failure`` blob.
- ``ci``: 200 examples, ``derandomize=True`` so every CI run is reproducible.
Select with the ``HYPOTHESIS_PROFILE`` environment variable. Shrinking is never disabled.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from hypothesis import HealthCheck, settings

from tests.support.settings import SETTING_NAMES

settings.register_profile(
    "dev",
    max_examples=100,
    print_blob=True,
    deadline=None,
)
settings.register_profile(
    "ci",
    max_examples=200,
    derandomize=True,
    print_blob=True,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dev"))


@pytest.fixture(autouse=True)
def _isolate_settings_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Tests never see real ClosetCast settings (in particular, never a real key)."""
    for name in SETTING_NAMES:
        monkeypatch.delenv(name, raising=False)
    yield
