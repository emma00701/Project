"""Tagging accuracy against hand-made labels (BR-Z1, BR-Z2; NFR-Q.1)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from closetcast.domain.models import Category, Color, TaggingResult

TARGET = 0.85


@dataclass(frozen=True)
class AccuracyReport:
    correct: int
    total: int
    mistakes: tuple[str, ...]  # photo names, in label order

    @property
    def accuracy(self) -> float:
        return self.correct / self.total if self.total else 0.0

    @property
    def target_met(self) -> bool:
        return self.total > 0 and self.accuracy >= TARGET


def tagging_accuracy(
    labels: Mapping[str, tuple[Category, Color]],
    results: Mapping[str, TaggingResult | None],
) -> AccuracyReport:
    """Correct means category and primary color both match. Anything else is wrong."""
    mistakes = []
    for name, (category, color) in labels.items():
        result = results.get(name)
        tags = result.tags if result is not None else None
        if tags is None or (tags.category, tags.primary_color) != (category, color):
            mistakes.append(name)
    return AccuracyReport(len(labels) - len(mistakes), len(labels), tuple(mistakes))
