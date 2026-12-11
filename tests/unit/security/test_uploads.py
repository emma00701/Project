"""Upload checks (LC5; NFR-S.5)."""

from __future__ import annotations

import io
import re
from pathlib import Path

import pytest
from PIL import Image
from pypdf import PdfWriter

from closetcast.domain.errors import UploadRejectedError
from closetcast.security.uploads import (
    MAX_IMAGE_BYTES,
    MAX_PDF_BYTES,
    clean_image,
    extract_pdf_text,
    validate_and_store_image,
)


def image_bytes(
    fmt: str,
    size: tuple[int, int] = (64, 32),
    exif_orientation: int | None = None,
    mode: str = "RGB",
) -> bytes:
    image = Image.new(mode, size, "red" if mode == "RGB" else 1)
    out = io.BytesIO()
    kwargs: dict[str, object] = {}
    if exif_orientation is not None:
        exif = Image.Exif()
        exif[0x0112] = exif_orientation  # Orientation
        exif[0x010F] = "SecretCameraMaker"  # Make
        kwargs["exif"] = exif.tobytes()
    image.save(out, format=fmt, **kwargs)
    return out.getvalue()


def test_valid_jpeg_is_reoriented_and_stripped(tmp_path: Path) -> None:
    data = image_bytes("JPEG", (64, 32), exif_orientation=6)  # rotate 90 degrees
    stored = validate_and_store_image(data, tmp_path / "images")
    assert re.fullmatch(r"[0-9a-f]{32}\.jpg", stored.filename)
    assert stored.path.read_bytes() == stored.jpeg_bytes
    assert (stored.width, stored.height) == (32, 64)
    reopened = Image.open(io.BytesIO(stored.jpeg_bytes))
    assert reopened.format == "JPEG"
    assert not reopened.getexif()
    assert b"SecretCameraMaker" not in stored.jpeg_bytes


@pytest.mark.parametrize("fmt", ["PNG", "WEBP"])
def test_png_and_webp_are_accepted_and_resized(fmt: str) -> None:
    jpeg, width, height = clean_image(image_bytes(fmt, (3000, 1500)))
    assert (width, height) == (1024, 512)
    assert Image.open(io.BytesIO(jpeg)).format == "JPEG"


@pytest.mark.parametrize(
    "data",
    [b"", b"not an image at all", image_bytes("GIF"), image_bytes("BMP"), image_bytes("PNG")[:40]],
)
def test_invalid_images(data: bytes) -> None:
    with pytest.raises(UploadRejectedError) as exc:
        clean_image(data)
    assert exc.value.code == "INVALID_IMAGE"


def test_too_large_file() -> None:
    with pytest.raises(UploadRejectedError) as exc:
        clean_image(b"\xff" * (MAX_IMAGE_BYTES + 1))
    assert exc.value.code == "IMAGE_TOO_LARGE"


def test_decompression_bomb_rejected() -> None:
    bomb = image_bytes("PNG", (8000, 8000), mode="1")  # small file, 64 million pixels
    assert len(bomb) < MAX_IMAGE_BYTES
    with pytest.raises(UploadRejectedError) as exc:
        clean_image(bomb)
    assert exc.value.code == "INVALID_IMAGE"


def text_pdf(text: str) -> bytes:
    """A minimal one-page PDF with a text object."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{number} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    )
    return out.getvalue()


def blank_pdf(pages: int) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=612, height=792)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_pdf_text_extracted() -> None:
    assert "Flight to Lisbon" in extract_pdf_text(text_pdf("Flight to Lisbon"))


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (blank_pdf(1), "PDF_NO_TEXT"),
        (blank_pdf(21), "PDF_TOO_LARGE"),
        (b"%PDF-1.4 garbage", "PDF_NO_TEXT"),
        (b"x" * (MAX_PDF_BYTES + 1), "PDF_TOO_LARGE"),
    ],
)
def test_pdf_rejections(data: bytes, code: str) -> None:
    with pytest.raises(UploadRejectedError) as exc:
        extract_pdf_text(data)
    assert exc.value.code == code
