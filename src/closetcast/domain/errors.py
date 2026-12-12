"""Stable error codes and the ClosetCastError hierarchy (domain-entities.md section 9).

Codes never change meaning; new codes are added, never renamed. User messages are
generic and never include internal details (SECURITY-09, SECURITY-15).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import ClassVar

from pydantic import BaseModel, ConfigDict


@dataclass(frozen=True)
class ErrorSpec:
    """HTTP status (None = internal, never sent as an HTTP error) and user message."""

    status: int | None
    message: str


CATALOG: dict[str, ErrorSpec] = {
    "VALIDATION_ERROR": ErrorSpec(422, "Some fields need fixing."),
    "NOT_FOUND": ErrorSpec(404, "Page not found."),
    "HOST_NOT_ALLOWED": ErrorSpec(400, "Request rejected."),
    "ORIGIN_NOT_ALLOWED": ErrorSpec(403, "Request rejected."),
    "BODY_TOO_LARGE": ErrorSpec(413, "The upload is too large."),
    "PRIVACY_NOTICE_REQUIRED": ErrorSpec(409, "Please read and accept the privacy notice first."),
    "INVALID_IMAGE": ErrorSpec(400, "This file isn't a supported image (JPEG, PNG or WebP)."),
    "IMAGE_TOO_LARGE": ErrorSpec(413, "This image is larger than 10 MB."),
    "BATCH_TOO_LARGE": ErrorSpec(400, "You can upload up to 20 photos at a time."),
    "PDF_TOO_LARGE": ErrorSpec(413, "The PDF must be at most 5 MB and 20 pages."),
    "PDF_NO_TEXT": ErrorSpec(400, "No text could be read from this PDF. Try pasting the text."),
    "CITY_NOT_FOUND": ErrorSpec(
        422, "We couldn't find that city. Try adding the region or country."
    ),
    "PROFILE_MISSING": ErrorSpec(409, "Please set up your style profile first."),
    "CLOSET_EMPTY": ErrorSpec(409, "Add some clothes to your closet first."),
    "ITINERARY_UNPARSEABLE": ErrorSpec(422, "We couldn't read days from this itinerary."),
    "EVENT_INCOMPLETE": ErrorSpec(422, "Some event details are missing."),
    "PLAN_NOT_FOUND": ErrorSpec(404, "This plan no longer exists."),
    "ITEM_NOT_FOUND": ErrorSpec(404, "This item is no longer in your closet."),
    "PHOTO_NOT_FOUND": ErrorSpec(404, "This photo is no longer available."),
    "JOB_NOT_FOUND": ErrorSpec(404, "This task no longer exists."),
    "UNKNOWN_CLOSET_ITEM": ErrorSpec(None, "An outfit used an item that isn't in the closet."),
    "DUPLICATE_CLOSET_ITEM": ErrorSpec(None, "An outfit listed the same item twice."),
    "PLACES_UNAVAILABLE": ErrorSpec(None, "The place lookup service is unavailable."),
    "TAGGING_FAILED": ErrorSpec(None, "This photo couldn't be tagged. Try again."),
    "LLM_NOT_CONFIGURED": ErrorSpec(502, "AI features are not configured."),
    "LLM_UNAVAILABLE": ErrorSpec(502, "The AI service is unavailable right now. Try again later."),
    "LLM_AUTH_FAILED": ErrorSpec(502, "OpenAI rejected the API key."),
    "LLM_QUOTA_EXHAUSTED": ErrorSpec(502, "OpenAI credits or the spending limit are used up."),
    "LLM_OUTPUT_INVALID": ErrorSpec(502, "The AI gave an answer we couldn't use. Try again."),
    "WEATHER_UNAVAILABLE": ErrorSpec(502, "Weather unavailable. Try again."),
    "GEOCODING_UNAVAILABLE": ErrorSpec(502, "The city lookup service is unavailable. Try again."),
    "INTERNAL_ERROR": ErrorSpec(500, "Something went wrong. Try again."),
}


class FieldProblem(BaseModel):
    """One invalid input field. Never contains the submitted value (BR-E2)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    field: str
    problem: str


class ClosetCastError(Exception):
    """Base error. Every error carries a stable machine-readable code.

    ``internal`` holds details for logs and the agent only; it is never shown to users.
    """

    default_code: ClassVar[str] = "INTERNAL_ERROR"

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        internal: str | None = None,
        fields: Sequence[FieldProblem] = (),
    ) -> None:
        self.code: str = code or self.default_code
        if self.code not in CATALOG:
            raise ValueError(f"Unknown error code: {self.code}")
        spec = CATALOG[self.code]
        self.message: str = message or spec.message
        self.status: int = spec.status if spec.status is not None else 500
        self.internal: str | None = internal
        self.fields: list[FieldProblem] = list(fields)
        super().__init__(self.message)


class ValidationFailedError(ClosetCastError):
    default_code = "VALIDATION_ERROR"


class NotFoundError(ClosetCastError):
    default_code = "NOT_FOUND"


class HostNotAllowedError(ClosetCastError):
    default_code = "HOST_NOT_ALLOWED"


class OriginNotAllowedError(ClosetCastError):
    default_code = "ORIGIN_NOT_ALLOWED"


class BodyTooLargeError(ClosetCastError):
    default_code = "BODY_TOO_LARGE"


class PrivacyNoticeRequiredError(ClosetCastError):
    default_code = "PRIVACY_NOTICE_REQUIRED"


class UploadRejectedError(ClosetCastError):
    """Raised with one of INVALID_IMAGE, IMAGE_TOO_LARGE, PDF_TOO_LARGE, PDF_NO_TEXT."""

    default_code = "INVALID_IMAGE"


class CityNotFoundError(ClosetCastError):
    default_code = "CITY_NOT_FOUND"


class JobNotFoundError(ClosetCastError):
    default_code = "JOB_NOT_FOUND"


class PlanNotFoundError(ClosetCastError):
    default_code = "PLAN_NOT_FOUND"


class ItemNotFoundError(ClosetCastError):
    default_code = "ITEM_NOT_FOUND"


class PhotoNotFoundError(ClosetCastError):
    default_code = "PHOTO_NOT_FOUND"


class BatchTooLargeError(ClosetCastError):
    default_code = "BATCH_TOO_LARGE"


class TaggingFailedError(ClosetCastError):
    default_code = "TAGGING_FAILED"


class ProfileMissingError(ClosetCastError):
    default_code = "PROFILE_MISSING"


class ClosetEmptyError(ClosetCastError):
    default_code = "CLOSET_EMPTY"


class OutfitValidationError(ClosetCastError):
    """UNKNOWN_CLOSET_ITEM or DUPLICATE_CLOSET_ITEM. ``problems`` lists every issue."""

    default_code = "UNKNOWN_CLOSET_ITEM"

    def __init__(self, problems: Sequence[str], *, code: str) -> None:
        self.problems: list[str] = list(problems)
        super().__init__(code=code, internal="; ".join(self.problems))


class LLMError(ClosetCastError):
    """Base for errors raised by the LLM adapter or agent engine."""

    default_code = "LLM_UNAVAILABLE"


class LLMNotConfiguredError(LLMError):
    default_code = "LLM_NOT_CONFIGURED"


class LLMUnavailableError(LLMError):
    default_code = "LLM_UNAVAILABLE"


class LLMAuthFailedError(LLMError):
    default_code = "LLM_AUTH_FAILED"


class LLMQuotaExhaustedError(LLMError):
    default_code = "LLM_QUOTA_EXHAUSTED"


class LLMOutputInvalidError(LLMError):
    default_code = "LLM_OUTPUT_INVALID"


class WeatherUnavailableError(ClosetCastError):
    default_code = "WEATHER_UNAVAILABLE"


class GeocodingUnavailableError(ClosetCastError):
    default_code = "GEOCODING_UNAVAILABLE"


class InternalError(ClosetCastError):
    default_code = "INTERNAL_ERROR"
