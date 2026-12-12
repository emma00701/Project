"""Measure photo tagging accuracy against hand-made labels (NFR-Q.1; BR-Z).

Run by hand, never in CI:

    uv run python scripts/evaluate_tagging.py

It reads ``scripts/tagging_labels.csv`` (file name, category, primary color), sends each
photo from the gitignored ``test-photos/`` folder to the configured AI, and prints the
score, the mistakes and the model name. Photos are cleaned exactly like real uploads.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
import time
from collections.abc import Mapping
from pathlib import Path

from closetcast.agent.llm import LLMClient, OpenAILLMClient
from closetcast.config import SettingsError, load_settings
from closetcast.domain.errors import ClosetCastError, LLMOutputInvalidError
from closetcast.domain.models import Category, Color, TaggingResult
from closetcast.domain.tagging_accuracy import AccuracyReport, tagging_accuracy
from closetcast.security.uploads import clean_image
from closetcast.tools.tagging import tag_photo

ROOT = Path(__file__).resolve().parents[1]
LABELS = ROOT / "scripts" / "tagging_labels.csv"
PHOTOS = ROOT / "test-photos"

Labels = dict[str, tuple[Category, Color]]


class LabelError(Exception):
    """A problem in the label file or the photo folder, with a message for the user."""


def read_labels(path: Path, photos: Path) -> Labels:
    labels: Labels = {}
    with path.open(encoding="utf-8-sig", newline="") as file:
        for number, row in enumerate(csv.DictReader(file), start=2):
            name = (row.get("file_name") or "").strip()
            if not name or Path(name).name != name or name in labels:
                raise LabelError(f"Line {number}: the file name is missing, repeated or a path.")
            try:
                category = Category((row.get("category") or "").strip())
                color = Color((row.get("primary_color") or "").strip())
            except ValueError as exc:
                raise LabelError(f"Line {number}: {exc}.") from None
            if not (photos / name).is_file():
                raise LabelError(f"Line {number}: {name} is not in {photos.name}/.")
            labels[name] = (category, color)
    if not labels:
        raise LabelError(f"{path.name} has no labels yet.")
    return labels


async def tag_one(llm: LLMClient, photo: Path) -> TaggingResult | None:
    """Like the app: a second try for an unusable answer, then it counts as wrong."""
    data = await asyncio.to_thread(photo.read_bytes)
    jpeg, _, _ = await asyncio.to_thread(clean_image, data)
    for _ in range(2):
        try:
            return await tag_photo(llm, jpeg)
        except LLMOutputInvalidError:
            continue
    return None


async def tag_all(
    llm: LLMClient, photos: Path, names: list[str], concurrency: int
) -> dict[str, TaggingResult | None]:
    limit = asyncio.Semaphore(concurrency)

    async def run(name: str) -> tuple[str, TaggingResult | None]:
        async with limit:
            return name, await tag_one(llm, photos / name)

    # An outage or a rejected key stops the run: a partial score would be misleading.
    return dict(await asyncio.gather(*(run(name) for name in names)))


def describe(
    report: AccuracyReport, labels: Labels, results: Mapping[str, TaggingResult | None]
) -> list[str]:
    lines = [
        f"Correct: {report.correct} of {report.total} ({report.accuracy:.1%}). "
        f"Target of 85% {'met' if report.target_met else 'not met'}."
    ]
    for name in report.mistakes:
        expected = " ".join(part.value for part in reversed(labels[name]))
        result = results.get(name)
        if result is None:
            got = "no usable answer"
        elif result.tags is None:
            got = "not clothing"
        else:
            got = f"{result.tags.primary_color.value} {result.tags.category.value}"
        lines.append(f"  {name}: expected {expected}, got {got}")
    return lines


async def main(labels_path: Path, photos: Path) -> int:
    try:
        settings = load_settings(_env_file=ROOT / ".env")
        labels = read_labels(labels_path, photos)
    except (SettingsError, LabelError, OSError) as exc:
        print(f"Can't start: {exc}", file=sys.stderr)
        return 2
    model, place = settings.openai_model_fast, settings.ai_address.kind
    print(f"Sending {len(labels)} photos to {model} ({place}).")
    llm = OpenAILLMClient(settings)
    started = time.monotonic()
    try:
        results = await tag_all(llm, photos, list(labels), settings.job_concurrency_tag_photo)
    except ClosetCastError as exc:
        print(f"Stopped without a score: {exc.message} ({exc.code})", file=sys.stderr)
        return 1
    finally:
        await llm.aclose()
    seconds = round(time.monotonic() - started, 1)
    report = tagging_accuracy(labels, results)
    print("\n".join(describe(report, labels, results)))
    print(f"Model: {model} ({place}). Time: {seconds} s.")
    out = settings.data_dir / "tagging-accuracy.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    summary = {
        "model": model,
        "ai_address": place,
        "correct": report.correct,
        "total": report.total,
        "target_met": report.target_met,
        "seconds": seconds,
    }
    out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Measure photo tagging accuracy.")
    parser.add_argument("--labels", type=Path, default=LABELS)
    parser.add_argument("--photos", type=Path, default=PHOTOS)
    arguments = parser.parse_args()
    raise SystemExit(asyncio.run(main(arguments.labels, arguments.photos)))
