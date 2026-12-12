"""The accuracy script with a fake AI (BR-Z). The real run is done by hand."""

from __future__ import annotations

from pathlib import Path

import pytest
from scripts.evaluate_tagging import LABELS, LabelError, describe, read_labels, tag_all

from closetcast.domain.errors import LLMAuthFailedError, LLMOutputInvalidError
from closetcast.domain.models import Category, Color, TaggingResult
from closetcast.domain.tagging_accuracy import tagging_accuracy
from tests.fakes.llm import FakeLLMClient
from tests.support.closet import make_tags
from tests.support.images import picture

HEADER = "file_name,category,primary_color\n"


def write(folder: Path, rows: str, photos: tuple[str, ...] = ("a.jpg", "b.jpg")) -> Path:
    for name in photos:
        (folder / name).write_bytes(picture())
    labels = folder / "labels.csv"
    labels.write_text(HEADER + rows, encoding="utf-8")
    return labels


def test_committed_label_file_has_the_right_columns() -> None:
    assert LABELS.read_text(encoding="utf-8").splitlines()[0] == HEADER.strip()


def test_read_labels(tmp_path: Path) -> None:
    path = write(tmp_path, "a.jpg,top,light_blue\nb.jpg,shoes,black\n")
    assert read_labels(path, tmp_path) == {
        "a.jpg": (Category.TOP, Color.LIGHT_BLUE),
        "b.jpg": (Category.SHOES, Color.BLACK),
    }


@pytest.mark.parametrize(
    "rows",
    [
        "",
        "a.jpg,hat,black\n",
        "a.jpg,top,teal\n",
        "../a.jpg,top,black\n",
        "missing.jpg,top,black\n",
        "a.jpg,top,black\na.jpg,top,black\n",
        ",top,black\n",
    ],
)
def test_bad_labels_are_explained(tmp_path: Path, rows: str) -> None:
    with pytest.raises(LabelError):
        read_labels(write(tmp_path, rows), tmp_path)


async def test_score_and_mistakes(tmp_path: Path) -> None:
    write(tmp_path, "", ("a.jpg", "b.jpg", "c.jpg"))
    labels = dict.fromkeys(("a.jpg", "b.jpg", "c.jpg"), (Category.OUTERWEAR, Color.NAVY))
    unusable = LLMOutputInvalidError()
    right = TaggingResult(is_clothing=True, tags=make_tags())
    wrong = TaggingResult(is_clothing=True, tags=make_tags(primary_color="black"))
    llm = FakeLLMClient(structured_script=[unusable, right, wrong, unusable, unusable])
    results = await tag_all(llm, tmp_path, list(labels), concurrency=1)
    lines = describe(tagging_accuracy(labels, results), labels, results)
    assert lines == [
        "Correct: 1 of 3 (33.3%). Target of 85% not met.",
        "  b.jpg: expected navy outerwear, got black outerwear",
        "  c.jpg: expected navy outerwear, got no usable answer",
    ]


async def test_a_rejected_key_stops_the_run(tmp_path: Path) -> None:
    write(tmp_path, "")
    with pytest.raises(LLMAuthFailedError):
        await tag_all(
            FakeLLMClient(structured_script=[LLMAuthFailedError(), LLMAuthFailedError()]),
            tmp_path,
            ["a.jpg", "b.jpg"],
            concurrency=1,
        )
