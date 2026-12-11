"""AI availability status (LC16; BR-D1 to BR-D5; US-9.3).

Kept in memory and recomputed at startup. Implements ``AIStatusListener`` so the LLM
adapter reports successes and blocked errors here. A success, the "Resume AI" button
or a restart sets the status back to ``available`` and resumes blocked jobs.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from closetcast.domain.errors import LLMNotConfiguredError
from closetcast.domain.models import AIStatus

logger = logging.getLogger(__name__)

BANNERS: dict[AIStatus, str] = {  # frontend-components 2.3
    AIStatus.NOT_CONFIGURED: (
        "AI features are not configured. Add your OpenAI API key to .env and restart ClosetCast."
    ),
    AIStatus.PAUSED_AUTH: (
        "OpenAI rejected the API key (LLM_AUTH_FAILED). "
        "Fix the key in .env and restart, or press Resume AI."
    ),
    AIStatus.PAUSED_QUOTA: (
        "OpenAI credits or the spending limit are used up (LLM_QUOTA_EXHAUSTED). "
        "Add credits, then press Resume AI."
    ),
}

_BLOCKED: dict[str, AIStatus] = {
    "LLM_AUTH_FAILED": AIStatus.PAUSED_AUTH,
    "LLM_QUOTA_EXHAUSTED": AIStatus.PAUSED_QUOTA,
}


class AIStatusService:
    def __init__(self, llm_configured: bool) -> None:
        self._status = AIStatus.AVAILABLE if llm_configured else AIStatus.NOT_CONFIGURED
        self._resume_jobs: Callable[[], int] | None = None

    def set_resume_hook(self, resume_jobs: Callable[[], int]) -> None:
        """Wired by the container once the job runner exists."""
        self._resume_jobs = resume_jobs

    @property
    def status(self) -> AIStatus:
        return self._status

    @property
    def paused(self) -> bool:
        return self._status in (AIStatus.PAUSED_AUTH, AIStatus.PAUSED_QUOTA)

    @property
    def banner(self) -> str | None:
        return BANNERS.get(self._status)

    @property
    def ai_buttons_enabled(self) -> bool:
        """Disabled only when not configured; paused keeps them enabled (CQ10)."""
        return self._status is not AIStatus.NOT_CONFIGURED

    def require_configured(self) -> None:
        if self._status is AIStatus.NOT_CONFIGURED:
            raise LLMNotConfiguredError()

    # --------------------------------------------------------- AIStatusListener

    def on_llm_success(self) -> None:
        if self.paused:
            self._set(AIStatus.AVAILABLE, "successful call")
            self._resume()

    def on_llm_blocked(self, code: str) -> None:
        new = _BLOCKED.get(code)
        if new is not None and self._status is not AIStatus.NOT_CONFIGURED:
            self._set(new, code)

    # --------------------------------------------------------- triggers

    def resume(self) -> AIStatus:
        """The "Resume AI" button (BR-D4). Not configured stays not configured."""
        if self._status is not AIStatus.NOT_CONFIGURED:
            self._set(AIStatus.AVAILABLE, "resume button")
            self._resume()
        return self._status

    def on_startup(self) -> None:
        """A restart resumes blocked jobs when AI is configured (BR-D4)."""
        if self._status is AIStatus.AVAILABLE:
            self._resume()

    def _resume(self) -> None:
        if self._resume_jobs is not None:
            self._resume_jobs()

    def _set(self, status: AIStatus, reason: str) -> None:
        if status is not self._status:
            logger.info(
                "ai status changed",
                extra={"from": self._status.value, "to": status.value, "reason": reason},
            )
            self._status = status
