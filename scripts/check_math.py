#!/usr/bin/env python3
"""Fail the site build if any formula would show as raw LaTeX or any prose was typeset as math.

Usage: python3 scripts/check_math.py [site_dir]   (run by ``make site`` after ``mkdocs build``)

Checks every built page: (1) outside code, scripts and math spans, no raw ``\\(``, ``\\[``, ``$$``
or common LaTeX commands remain (they would display as source); (2) no math span looks like prose
(for example dollar amounts such as ``$2.4tn ... $830bn`` paired into one formula).
"""

from __future__ import annotations

import re
import sys
from html.parser import HTMLParser
from pathlib import Path

RAW = re.compile(
    r"\\\(|\\\[|\$\$|\\(?:frac|mathrm|text|operatorname|sum|max|bar|hat|sqrt|alpha|beta|sigma)\b"
)
PROSE = re.compile(r"(?:\b[A-Za-z]{4,}\b[ ,.;]+){5,}")


class Page(HTMLParser):
    """Collect visible text outside code and math, and the text of each math span."""

    SKIP = frozenset({"code", "pre", "script", "style", "svg"})

    def __init__(self) -> None:
        super().__init__()
        self.depth_skip = 0
        self.math_depth = 0
        self.text: list[str] = []
        self.math: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        cls = dict(attrs).get("class") or ""
        if tag in self.SKIP:
            self.depth_skip += 1
        if self.math_depth or "arithmatex" in cls.split():
            if not self.math_depth:
                self.math.append("")
            self.math_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP and self.depth_skip:
            self.depth_skip -= 1
        if self.math_depth:
            self.math_depth -= 1

    def handle_data(self, data: str) -> None:
        if self.math_depth:
            self.math[-1] += data
        elif not self.depth_skip:
            self.text.append(data)


def check(page: Path) -> list[str]:
    """Problems found on one built page."""
    p = Page()
    p.feed(page.read_text(errors="ignore"))
    out = [
        f"raw LaTeX: {m.group(0)!r} in {t.strip()[:70]!r}"
        for t in p.text
        for m in [RAW.search(t)]
        if m
    ]
    out += [f"prose typeset as math: {m.strip()[:70]!r}" for m in p.math if PROSE.search(m)]
    return out


def main() -> int:
    site = Path(sys.argv[1] if len(sys.argv) > 1 else "site")
    bad = 0
    for page in sorted(site.rglob("*.html")):
        if any(
            s in str(page) for s in ("/notebooks/", "/assets/", "/updates/")
        ):  # changelog = commit text
            continue
        for problem in check(page):
            print(f"{page.relative_to(site)}: {problem}")
            bad += 1
    print(f"check_math: {bad} problem(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
