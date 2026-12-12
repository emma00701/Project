"""Small generated pictures for upload tests (no real photos)."""

from __future__ import annotations

import io

from PIL import Image


def picture(
    width: int = 40, height: int = 30, color: str = "navy", image_format: str = "JPEG"
) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), color).save(out, format=image_format)
    return out.getvalue()
