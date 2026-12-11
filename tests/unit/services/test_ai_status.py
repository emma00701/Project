"""AI status (BR-D1 to BR-D5)."""

from __future__ import annotations

import pytest

from closetcast.domain.errors import LLMNotConfiguredError
from closetcast.domain.models import AIStatus
from closetcast.services.ai_status import AIStatusService


class Hook:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self) -> int:
        self.calls += 1
        return 0


def test_not_configured() -> None:
    service = AIStatusService(llm_configured=False)
    hook = Hook()
    service.set_resume_hook(hook)
    assert service.status is AIStatus.NOT_CONFIGURED
    assert service.banner is not None
    assert service.banner.startswith("AI features are not configured.")
    assert not service.ai_buttons_enabled
    with pytest.raises(LLMNotConfiguredError):
        service.require_configured()
    service.on_llm_blocked("LLM_AUTH_FAILED")
    assert service.resume() is AIStatus.NOT_CONFIGURED
    service.on_startup()
    assert hook.calls == 0


@pytest.mark.parametrize(
    ("code", "status"),
    [("LLM_AUTH_FAILED", AIStatus.PAUSED_AUTH), ("LLM_QUOTA_EXHAUSTED", AIStatus.PAUSED_QUOTA)],
)
def test_blocked_errors_pause_and_success_resumes(code: str, status: AIStatus) -> None:
    service = AIStatusService(llm_configured=True)
    hook = Hook()
    service.set_resume_hook(hook)
    service.on_llm_blocked(code)
    assert service.status is status and service.paused
    assert service.banner is not None and "resume" in service.banner.lower()
    assert service.ai_buttons_enabled  # CQ10: buttons stay enabled while paused
    service.require_configured()
    service.on_llm_success()
    assert service.status is AIStatus.AVAILABLE and hook.calls == 1
    service.on_llm_success()
    assert hook.calls == 1  # only a paused -> available change resumes jobs


def test_resume_button_and_startup() -> None:
    service = AIStatusService(llm_configured=True)
    hook = Hook()
    service.set_resume_hook(hook)
    service.on_startup()
    assert hook.calls == 1
    service.on_llm_blocked("LLM_QUOTA_EXHAUSTED")
    assert service.resume() is AIStatus.AVAILABLE and hook.calls == 2


def test_temporary_errors_do_not_change_status() -> None:
    service = AIStatusService(llm_configured=True)
    service.on_llm_blocked("LLM_UNAVAILABLE")
    assert service.status is AIStatus.AVAILABLE and service.banner is None
