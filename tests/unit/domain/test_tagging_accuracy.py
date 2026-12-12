"""Accuracy score (BR-Z1, BR-Z2)."""

from __future__ import annotations

from closetcast.domain.models import Category, Color, TaggingResult
from closetcast.domain.tagging_accuracy import AccuracyReport, tagging_accuracy
from tests.support.closet import make_tags


def test_both_fields_must_match() -> None:
    label = (Category.OUTERWEAR, Color.NAVY)
    results = {
        "right.jpg": TaggingResult(is_clothing=True, tags=make_tags(formality=5)),
        "color.jpg": TaggingResult(is_clothing=True, tags=make_tags(primary_color="blue")),
        "category.jpg": TaggingResult(is_clothing=True, tags=make_tags(category="top")),
        "not-clothing.jpg": TaggingResult(is_clothing=False),
        "failed.jpg": None,
    }
    labels = dict.fromkeys([*results, "missing.jpg"], label)
    report = tagging_accuracy(labels, results)
    assert (report.correct, report.total) == (1, 6)
    assert "right.jpg" not in report.mistakes and len(report.mistakes) == 5


def test_target_is_51_of_60() -> None:
    assert AccuracyReport(51, 60, ()).target_met
    assert not AccuracyReport(50, 60, ()).target_met
    assert not AccuracyReport(0, 0, ()).target_met
