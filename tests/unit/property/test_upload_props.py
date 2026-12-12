"""Photo cleaning, repeated uploads and repeated cleanup (PBT-03, PBT-04)."""

from __future__ import annotations

import asyncio
import io
import shutil
import tempfile
from datetime import timedelta
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st
from PIL import Image

from closetcast.security.uploads import clean_image
from tests.fakes.llm import FakeLLMClient
from tests.support.app import FakeFile, make_container, set_age
from tests.support.fixed import FixedClock
from tests.support.images import picture

CODE = "a" * 32


@given(
    width=st.integers(1, 3000),
    height=st.integers(1, 3000),
    image_format=st.sampled_from(["JPEG", "PNG", "WEBP"]),
    orientation=st.integers(1, 8),
)
@settings(max_examples=40)
def test_cleaned_photo(width: int, height: int, image_format: str, orientation: int) -> None:
    exif = Image.Exif()
    exif[0x0112] = orientation
    exif[0x010F] = "SecretCamera"
    raw = io.BytesIO()
    Image.new("RGB", (width, height), "navy").save(raw, format=image_format, exif=exif)
    data, new_width, new_height = clean_image(raw.getvalue())
    cleaned = Image.open(io.BytesIO(data))
    assert cleaned.format == "JPEG" and cleaned.size == (new_width, new_height)
    assert max(cleaned.size) <= 1024
    assert not cleaned.getexif() and b"SecretCamera" not in data
    if orientation >= 5:  # these values mean the picture is stored on its side
        width, height = height, width
    scale = min(1.0, 1024 / max(width, height))
    assert abs(new_width - width * scale) <= 1 and abs(new_height - height * scale) <= 1


@given(
    good=st.lists(st.booleans(), min_size=1, max_size=4),
    times=st.integers(1, 3),
    extra_files=st.lists(st.booleans(), max_size=3),
)
@settings(max_examples=25)
def test_sending_and_cleaning_again_changes_nothing(
    good: list[bool], times: int, extra_files: list[bool]
) -> None:
    async def scenario(folder: Path) -> None:
        clock = FixedClock()
        app = make_container(folder, FakeLLMClient(), clock)
        app.privacy.acknowledge()
        first = await app.closet.upload_batch(CODE, batch())
        for _ in range(times):
            again = await app.closet.upload_batch(CODE, batch())
            assert again.repeated and again.accepted == first.accepted
        photos = folder / "photos"
        photos.mkdir(exist_ok=True)
        used = {p.name for p in photos.iterdir()}
        assert len(used) == sum(good)
        for n, old in enumerate(extra_files):
            path = photos / f"{n:032x}.jpg"
            path.write_bytes(b"x")
            set_age(path, clock, timedelta(hours=48 if old else 1))
        for path in photos.iterdir():
            if path.name in used:
                set_age(path, clock, timedelta(days=9))
        app.closet_cleanup.run()
        after = {p.name for p in photos.iterdir()}
        assert used <= after  # a file that a record uses is never deleted
        expected = extra_files.count(True) if any(good) else 0
        assert len(used) + len(extra_files) - len(after) == expected
        assert set(app.closet_cleanup.run().values()) == {0}
        assert {p.name for p in photos.iterdir()} == after
        await app.aclose()

    def batch() -> list[FakeFile]:
        return [FakeFile(picture() if ok else b"broken") for ok in good]

    folder = Path(tempfile.mkdtemp(prefix="cc-upload-"))
    try:
        asyncio.run(scenario(folder))
    finally:
        shutil.rmtree(folder, ignore_errors=True)
