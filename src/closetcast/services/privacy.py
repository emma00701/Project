"""Privacy-notice gate (LC17; BR-N1 to BR-N6; US-9.1)."""

from __future__ import annotations

from closetcast.db.profile import ProfileRepository
from closetcast.domain.errors import PrivacyNoticeRequiredError
from closetcast.domain.models import NoticeAcknowledgement, PrivacyNotice
from closetcast.domain.privacy import NOTICE, safe_next


class PrivacyService:
    def __init__(self, profiles: ProfileRepository, notice: PrivacyNotice = NOTICE) -> None:
        self._profiles = profiles
        self.notice = notice

    def is_acknowledged(self) -> bool:
        """True only for the current notice version (BR-N4)."""
        return self._profiles.notice_acknowledged(self.notice.version)

    def acknowledgement(self) -> NoticeAcknowledgement | None:
        return self._profiles.notice_acknowledgement(self.notice.version)

    def require_acknowledged(self) -> None:
        """Call before any AI action (BR-N2). Non-AI features never call this (BR-N6)."""
        if not self.is_acknowledged():
            raise PrivacyNoticeRequiredError()

    def acknowledge(self) -> NoticeAcknowledgement:
        return self._profiles.acknowledge_notice(self.notice.version)

    @staticmethod
    def return_path(next_path: str | None) -> str:
        return safe_next(next_path)
