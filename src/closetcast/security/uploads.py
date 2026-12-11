"""Upload checks for U2 (photos) and U4 (itinerary PDFs) (LC5; NFR-S.5, SECURITY-05).

Images: real image check with Pillow, 10 MB limit, decompression-bomb guard, EXIF
orientation applied, all metadata stripped (re-encoded), longest side at most 1024 px,
stored as JPEG under a random UUID name. PDFs: 5 MB and 20 pages at most; text only.
"""

from __future__ import annotations

import io
import logging
import uuid
import warnings
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from closetcast.domain.errors import UploadRejectedError

logger = logging.getLogger(__name__)

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_SIDE = 1024
MAX_IMAGE_PIXELS = 40_000_000  # decompression-bomb guard (about 6300 x 6300)
ALLOWED_IMAGE_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})
JPEG_QUALITY = 85

MAX_PDF_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 20
MAX_PDF_TEXT_CHARS = 100_000


@dataclass(frozen=True)
class StoredImage:
    filename: str  # "<uuid>.jpg"; never derived from the uploaded name
    path: Path
    width: int
    height: int
    jpeg_bytes: bytes  # the cleaned image, for tagging


def _open_image(data: bytes) -> Image.Image:
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            probe = Image.open(io.BytesIO(data))
            if probe.format not in ALLOWED_IMAGE_FORMATS:
                raise UploadRejectedError(code="INVALID_IMAGE", internal=f"format {probe.format}")
            if probe.width * probe.height > MAX_IMAGE_PIXELS:
                raise UploadRejectedError(code="INVALID_IMAGE", internal="too many pixels")
            probe.verify()  # structural check; the object is unusable afterwards
            image = Image.open(io.BytesIO(data))
            image.load()
            return image
        except UploadRejectedError:
            raise
        except (
            UnidentifiedImageError,
            OSError,
            SyntaxError,
            ValueError,
            Image.DecompressionBombError,
            Image.DecompressionBombWarning,
        ):
            raise UploadRejectedError(code="INVALID_IMAGE", internal="unreadable image") from None


def clean_image(data: bytes) -> tuple[bytes, int, int]:
    """Validate and re-encode an image. Returns (JPEG bytes, width, height)."""
    if len(data) > MAX_IMAGE_BYTES:
        raise UploadRejectedError(code="IMAGE_TOO_LARGE")
    if not data:
        raise UploadRejectedError(code="INVALID_IMAGE", internal="empty file")
    image = _open_image(data)
    image = ImageOps.exif_transpose(image) or image
    image = image.convert("RGB")
    image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=JPEG_QUALITY, optimize=True)  # no EXIF passed
    return out.getvalue(), image.width, image.height


def validate_and_store_image(data: bytes, directory: Path) -> StoredImage:
    jpeg, width, height = clean_image(data)
    directory.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.jpg"
    path = directory / filename
    path.write_bytes(jpeg)
    return StoredImage(filename, path, width, height, jpeg)


def extract_pdf_text(data: bytes) -> str:
    """Text of a PDF itinerary. Raises PDF_TOO_LARGE or PDF_NO_TEXT."""
    if len(data) > MAX_PDF_BYTES:
        raise UploadRejectedError(code="PDF_TOO_LARGE")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise UploadRejectedError(code="PDF_NO_TEXT", internal="encrypted")
        if len(reader.pages) > MAX_PDF_PAGES:
            raise UploadRejectedError(code="PDF_TOO_LARGE", internal="too many pages")
        parts: list[str] = []
        total = 0
        for page in reader.pages:
            text = page.extract_text() or ""
            parts.append(text)
            total += len(text)
            if total > MAX_PDF_TEXT_CHARS:
                break
    except UploadRejectedError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, OSError):
        raise UploadRejectedError(code="PDF_NO_TEXT", internal="unreadable PDF") from None
    text = "\n".join(p.strip() for p in parts if p.strip())[:MAX_PDF_TEXT_CHARS]
    if not text.strip():
        raise UploadRejectedError(code="PDF_NO_TEXT")
    return text
