"""Error catalog and error classes (BR-E)."""

from __future__ import annotations

import pytest

from closetcast.domain import errors
from closetcast.domain.errors import (
    CATALOG,
    ClosetCastError,
    FieldProblem,
    LLMAuthFailedError,
    ValidationFailedError,
)


def test_every_subclass_default_code_is_in_catalog() -> None:
    def walk(cls: type[ClosetCastError]) -> list[type[ClosetCastError]]:
        return [cls, *(c for sub in cls.__subclasses__() for c in walk(sub))]

    for cls in walk(ClosetCastError):
        assert cls.default_code in CATALOG, cls.__name__


def test_user_messages_are_short_and_safe() -> None:
    for code, spec in CATALOG.items():
        assert code.isupper()
        assert 0 < len(spec.message) <= 120
        assert "Traceback" not in spec.message


def test_unknown_code_is_rejected() -> None:
    with pytest.raises(ValueError):
        ClosetCastError(code="NOT_A_CODE")


def test_internal_only_codes_map_to_500() -> None:
    assert ClosetCastError(code="UNKNOWN_CLOSET_ITEM").status == 500


def test_status_and_message() -> None:
    err = LLMAuthFailedError(internal="401 from upstream")
    assert err.code == "LLM_AUTH_FAILED"
    assert err.status == 502
    assert err.message == "OpenAI rejected the API key."
    assert "401" not in str(err)


def test_validation_fields() -> None:
    err = ValidationFailedError(fields=[FieldProblem(field="city", problem="required")])
    assert err.status == 422
    assert err.fields[0].field == "city"


def test_module_exports_errors() -> None:
    assert hasattr(errors, "InternalError")
