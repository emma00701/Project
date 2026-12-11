"""Reusable HTML checks for pages (NFR-U.1; Q19). Standard library only.

``check_page(html)`` returns a list of problems; an empty list means the page passed.
Checks: ``<html lang>``, exactly one ``h1``, landmarks, ``img`` alt text, labelled form
controls, named buttons, unique IDs, no inline scripts or styles (CSP), and a
``data-testid`` on every interactive element.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser

INTERACTIVE = {"a", "button", "select", "textarea", "input"}
LANDMARKS = ("header", "nav", "main", "footer")


@dataclass
class _Element:
    tag: str
    attrs: dict[str, str | None]
    text: str = ""
    inside_label: bool = False


@dataclass
class _Collector(HTMLParser):
    elements: list[_Element] = field(default_factory=list)
    label_for: set[str] = field(default_factory=set)
    inline_scripts: int = 0
    style_tags: int = 0
    _open: list[_Element] = field(default_factory=list)
    _label_depth: int = 0

    def __post_init__(self) -> None:
        super().__init__(convert_charrefs=True)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        element = _Element(tag, dict(attrs), inside_label=self._label_depth > 0)
        self.elements.append(element)
        if tag == "label":
            self._label_depth += 1
            if element.attrs.get("for"):
                self.label_for.add(str(element.attrs["for"]))
        if tag == "script" and not element.attrs.get("src"):
            self.inline_scripts += 1
        if tag == "style":
            self.style_tags += 1
        if tag not in ("input", "img", "meta", "link", "br", "hr"):
            self._open.append(element)

    def handle_endtag(self, tag: str) -> None:
        if tag == "label":
            self._label_depth = max(0, self._label_depth - 1)
        for i in range(len(self._open) - 1, -1, -1):
            if self._open[i].tag == tag:
                del self._open[i:]
                break

    def handle_data(self, data: str) -> None:
        for element in self._open:
            element.text += data


def check_page(html: str, *, full_page: bool = True) -> list[str]:
    c = _Collector()
    c.feed(html)
    problems: list[str] = []
    tags = [e.tag for e in c.elements]
    if full_page:
        html_el = next((e for e in c.elements if e.tag == "html"), None)
        if html_el is None or not html_el.attrs.get("lang"):
            problems.append("<html> needs a lang attribute")
        if tags.count("h1") != 1:
            problems.append(f"expected exactly one h1, found {tags.count('h1')}")
        problems += [f"missing <{lm}> landmark" for lm in LANDMARKS if lm not in tags]
    if c.inline_scripts:
        problems.append("inline <script> found (CSP)")
    if c.style_tags or any("style" in e.attrs for e in c.elements):
        problems.append("inline style found (CSP)")
    ids = [str(e.attrs["id"]) for e in c.elements if e.attrs.get("id")]
    problems += [f"duplicate id {i!r}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    for e in c.elements:
        kind = str(e.attrs.get("type") or "").lower()
        if e.tag == "img" and e.attrs.get("alt") is None:
            problems.append("img without alt")
        if e.tag in ("input", "select", "textarea") and kind not in (
            "hidden",
            "submit",
            "button",
            "reset",
        ):
            labelled = (
                e.inside_label
                or e.attrs.get("aria-label")
                or e.attrs.get("aria-labelledby")
                or (e.attrs.get("id") and str(e.attrs["id"]) in c.label_for)
            )
            if not labelled:
                problems.append(f"<{e.tag}> without a label")
        if e.tag == "button" and not (e.text.strip() or e.attrs.get("aria-label")):
            problems.append("button without an accessible name")
        if e.tag == "a" and not (e.text.strip() or e.attrs.get("aria-label")):
            problems.append("link without an accessible name")
        if e.tag in INTERACTIVE and kind != "hidden" and not e.attrs.get("data-testid"):
            problems.append(f"<{e.tag}> without data-testid")
        if e.tag == "progress" and not (
            e.attrs.get("aria-label") or e.attrs.get("aria-labelledby")
        ):
            problems.append("progress without an accessible label")
    return problems
