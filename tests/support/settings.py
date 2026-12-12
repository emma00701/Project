"""Settings for tests: never reads the developer's .env or environment."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from closetcast.config import Settings

SETTING_NAMES = (
    "OPENAI_API_KEY",
    "OPENAI_BASE_URL",
    "OPENAI_MODEL_FAST",
    "OPENAI_MODEL_AGENT",
    "OPENAI_TIMEOUT_FAST_S",
    "OPENAI_TIMEOUT_AGENT_S",
    "AI_REQUEST_DEADLINE_S",
    "PORT",
    "TRUSTED_ORIGIN",
    "NOMINATIM_CONTACT",
    "JOB_CONCURRENCY_TAG_PHOTO",
    "JOB_CONCURRENCY_PLAN_TRIP",
    "DEBUG",
    "DATA_DIR",
)


def make_settings(data_dir: Path, **overrides: Any) -> Settings:
    return Settings(_env_file=None, data_dir=data_dir, **overrides)
