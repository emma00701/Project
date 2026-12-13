"""Load and check the curated content at startup (U3 BR-DC1, BR-PN3; U3-R7).

A broken file stops startup with a message naming the file and the problem. Messages
name fields only, never file contents.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from closetcast.domain.models import (
    DressCodeGuidance,
    GuidanceSource,
    GuideType,
    Level,
    PlaceNorms,
    PlaceNormSource,
    PlaceType,
    Text80,
    Text100,
    Text300,
)

DRESS_CODES_FILE = "dress_codes.json"
PLACE_NORMS_FILE = "place_norms.json"
RECOMMENDATION_ENDING = "Check the venue's own rules."


class ContentError(RuntimeError):
    """A curated content file is missing, unreadable or incomplete."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class DressCodeEntry(_Strict):
    type: GuideType
    name: Text100
    level: Level
    expected: tuple[Text80, ...] = Field(min_length=1, max_length=6)
    avoid: tuple[Text80, ...] = Field(max_length=6)
    notes: str = Field(max_length=300)
    jacket_allowed: bool


class DressCodeFile(_Strict):
    entries: tuple[DressCodeEntry, ...]


class PlaceNormEntry(_Strict):
    place_type: PlaceType
    label: Text100
    recommendation: Text300


class PlaceNormFile(_Strict):
    generic_label: Text100
    entries: tuple[PlaceNormEntry, ...]


@dataclass(frozen=True)
class Knowledge:
    """Immutable curated content; lookups are dictionary reads."""

    dress_codes: dict[GuideType, DressCodeEntry]
    place_norms: dict[PlaceType, PlaceNormEntry]
    generic_label: str

    def guidance(self, guide_type: GuideType) -> DressCodeGuidance:
        entry = self.dress_codes[guide_type]
        return DressCodeGuidance(
            source=GuidanceSource.CURATED,
            type=entry.type,
            name=entry.name,
            level=entry.level,
            expected=entry.expected,
            avoid=entry.avoid,
            notes=entry.notes,
            jacket_allowed=entry.jacket_allowed,
        )

    def norms(
        self, place_type: PlaceType, source: PlaceNormSource, venue: str | None
    ) -> PlaceNorms:
        """The entry for a matched place; the generic entry otherwise (BR-PN5)."""
        if source is not PlaceNormSource.MATCHED:
            place_type = PlaceType.OTHER
        entry = self.place_norms[place_type]
        label = entry.label if source is PlaceNormSource.MATCHED else self.generic_label
        return PlaceNorms(
            place_type=place_type,
            label=label,
            recommendation=entry.recommendation,
            source=source,
            venue=venue,
        )


def _read(name: str, folder: Path | None) -> object:
    try:
        if folder is not None:
            text = (folder / name).read_text(encoding="utf-8")
        else:
            text = resources.files("closetcast.knowledge").joinpath(name).read_text("utf-8")
        return json.loads(text)
    except (OSError, ValueError) as exc:
        raise ContentError(f"{name}: can't be read as JSON ({type(exc).__name__})") from None


def _fields(exc: ValidationError) -> str:
    places = sorted({".".join(str(p) for p in error["loc"]) for error in exc.errors()})
    return ", ".join(places[:5])


def load_knowledge(folder: Path | None = None) -> Knowledge:
    """Read both files from the package (or ``folder`` in tests) and check them."""
    try:
        codes = DressCodeFile.model_validate(_read(DRESS_CODES_FILE, folder))
    except ValidationError as exc:
        raise ContentError(f"{DRESS_CODES_FILE}: invalid fields: {_fields(exc)}") from None
    try:
        norms = PlaceNormFile.model_validate(_read(PLACE_NORMS_FILE, folder))
    except ValidationError as exc:
        raise ContentError(f"{PLACE_NORMS_FILE}: invalid fields: {_fields(exc)}") from None

    by_type = {entry.type: entry for entry in codes.entries}
    if len(by_type) != len(codes.entries) or set(by_type) != set(GuideType):
        missing = sorted(t.value for t in set(GuideType) - set(by_type))
        raise ContentError(
            f"{DRESS_CODES_FILE}: needs each of the {len(GuideType)} guide types exactly "
            f"once (missing: {missing or 'none'})"
        )
    by_place = {entry.place_type: entry for entry in norms.entries}
    if len(by_place) != len(norms.entries) or set(by_place) != set(PlaceType):
        missing = sorted(t.value for t in set(PlaceType) - set(by_place))
        raise ContentError(
            f"{PLACE_NORMS_FILE}: needs each of the {len(PlaceType)} place types exactly "
            f"once (missing: {missing or 'none'})"
        )
    unended = sorted(
        e.place_type.value
        for e in norms.entries
        if not e.recommendation.endswith(RECOMMENDATION_ENDING)
    )
    if unended:
        raise ContentError(
            f'{PLACE_NORMS_FILE}: every recommendation must end with "{RECOMMENDATION_ENDING}" '
            f"(not: {unended})"
        )
    return Knowledge(dress_codes=by_type, place_norms=by_place, generic_label=norms.generic_label)
