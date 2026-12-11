"""Vendored assets match the checksums recorded in VENDORED.md (SECURITY-13)."""

from __future__ import annotations

import hashlib
import re

from closetcast.web.templating import STATIC_DIR

VENDOR = STATIC_DIR / "vendor"
ROW = re.compile(r"^\| `(?P<file>[^`]+)` \|.*\| `(?P<sha>[0-9a-f]{64})` \|$")


def recorded() -> dict[str, str]:
    rows = {}
    for line in (VENDOR / "VENDORED.md").read_text(encoding="utf-8").splitlines():
        match = ROW.match(line)
        if match:
            rows[match["file"]] = match["sha"]
    return rows


def test_every_vendored_file_is_recorded_and_matches() -> None:
    rows = recorded()
    files = {p.name for p in VENDOR.iterdir() if p.name != "VENDORED.md"}
    assert files == set(rows) == {"htmx.min.js", "pico.min.css"}
    for name, sha in rows.items():
        assert hashlib.sha256((VENDOR / name).read_bytes()).hexdigest() == sha, name


def test_base_template_uses_only_vendored_and_own_assets() -> None:
    base = (STATIC_DIR.parent / "templates" / "base.html").read_text(encoding="utf-8")
    sources = re.findall(r'(?:src|href)="(/static/[^"]+)"', base)
    assert set(sources) == {
        "/static/vendor/pico.min.css",
        "/static/app.css",
        "/static/vendor/htmx.min.js",
        "/static/app.js",
    }
    assert "https://" not in re.sub(r"<a [^>]*>", "", base)
