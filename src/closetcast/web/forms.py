"""HTML form values to models, with one short message per field (frontend-components 2.5)."""

from __future__ import annotations

from collections.abc import Collection
from typing import Any

from pydantic import ValidationError
from starlette.datastructures import FormData, QueryParams

from closetcast.domain.errors import FieldProblem

_MESSAGES = {
    "missing": "Fill in this field.",
    "enum": "Choose one of the listed options.",
    "too_short": "Choose at least one.",
    "int_parsing": "Enter a whole number.",
}


def form_values(
    form: FormData | QueryParams, fields: Collection[str], *, lists: Collection[str] = ()
) -> dict[str, Any]:
    """The submitted values of ``fields``. Blank values are left out, and every field in
    ``lists`` is a list. Line breaks are counted like the browser counts them."""
    values: dict[str, Any] = {name: [] for name in lists}
    for name in fields:
        sent = [v.replace("\r\n", "\n") for v in form.getlist(name) if isinstance(v, str)]
        sent = [v for v in sent if v.strip()]
        if name in lists:
            values[name] = sent
        elif sent:
            values[name] = sent[-1]
    return values


def problems_of(exc: ValidationError) -> list[FieldProblem]:
    """The first problem of each field. Submitted values are never repeated in it."""
    found: dict[str, str] = {}
    for error in exc.errors(include_input=False, include_url=False):
        name = str(error["loc"][0]) if error["loc"] else "form"
        message = _MESSAGES.get(error["type"])
        if message is None:
            message = error["msg"].removeprefix("Value error, ")
            message = message[:1].upper() + message[1:]
            message = message if message.endswith(".") else f"{message}."
        found.setdefault(name, message)
    return [FieldProblem(field=name, problem=problem) for name, problem in found.items()]
