#!/usr/bin/env python3
"""Check that each Chinese page keeps everything that must not change in translation.

Usage: python3 scripts/check_translation.py [website_zh/<page>.md ...]   (default: every page)

The Chinese edition is a shorter plain-language version (research/i18n/STYLE.md), so pages may
omit content, but they must never add or alter facts. For each page in ``website_zh/`` against its
English source in ``website/``:
  - numbers: every number in the Chinese page must occur in the English page (months and ordinals
    excepted), so no figure is invented or altered;
  - formulas: every formula kept must equal an English formula (words inside ``\\text{}`` aside);
  - links and images: every target must be one the English page uses.
Exit code 1 on any mismatch (``make site`` runs it).
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
EN, ZH = REPO / "website", REPO / "website_zh"

FRONT = re.compile(r"\A---\n.*?\n---\n", re.DOTALL)
MATH = re.compile(r"\$\$.+?\$\$|\$[^$\n]+?\$", re.DOTALL)
TEXT = re.compile(r"\\text\{[^}]*\}")
LINK = re.compile(r"\]\(([^)\s]+)")
NUM = re.compile(r"(?<![\w.])[-+−]?\d[\d,]*(?:\.\d+)?")
CODE = re.compile(r"```.*?```|`[^`\n]+`", re.DOTALL)


def body(text: str) -> str:
    """Drop front matter."""
    return FRONT.sub("", text, count=1)


MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
WORDS = {
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
    "eleven": "11",
    "twelve": "12",
    "twenty": "20",
}


def numbers(text: str, *, english: bool = False) -> Counter[str]:
    """Numbers outside formulas, code and link targets, normalised (English month names count)."""
    t = MATH.sub(" ", CODE.sub(" ", LINK.sub("](", text)))
    if english:
        t = re.sub(r"\b[Rr]ound[- ]\d\b", " ", t)  # "round 2" becomes 第二轮
        for i, m in enumerate(MONTHS, 1):
            t = re.sub(rf"\b{m}\b", f" {i} ", t)
    t = re.sub(r"<[^>]+>", " ", t)
    return Counter(n.replace(",", "").replace("−", "-").lstrip("+") for n in NUM.findall(t))


def formulas(text: str) -> list[str]:
    """Formulas with \\text{} words blanked."""
    return [TEXT.sub(r"\\text{}", m) for m in MATH.findall(CODE.sub(" ", text))]


def compare(en: str, zh: str) -> list[str]:
    """Facts the Chinese page may not add or alter."""
    out = []
    ne, nz = numbers(en, english=True), numbers(zh)
    ne += Counter(
        n.lstrip("+") for f in MATH.findall(en) for n in NUM.findall(f)
    )  # numbers quoted from formulas
    added = nz - ne
    words = Counter(v for w, v in WORDS.items() for _ in re.findall(rf"\b{w}\b", en, re.IGNORECASE))
    added -= words
    added -= Counter({str(i): 99 for i in range(1, 13)})  # month numbers (2026 年 12 月)
    if added:
        out.append(f"numbers not in the English page: {dict(added)}")
    fe = set(formulas(en))
    extra_f = [f for f in formulas(zh) if f not in fe]
    if extra_f:
        out.append(f"formula not in the English page: {extra_f[0][:60]}")
    le = set(LINK.findall(en))
    extra_l = [x for x in LINK.findall(zh) if x not in le]
    if extra_l:
        out.append(f"link or image not in the English page: {extra_l[:3]}")
    return out


def main() -> int:
    """Check the given translations (or all)."""
    pages = [Path(p) for p in sys.argv[1:]] or sorted(ZH.rglob("*.md"))
    bad = 0
    for zh in pages:
        rel = zh.resolve().relative_to(ZH)
        if rel.parts[0] == "_gen":
            continue
        en = EN / rel
        if not en.is_file():
            print(f"{rel}: no English source")
            bad += 1
            continue
        for problem in compare(body(en.read_text()), body(zh.read_text())):
            print(f"{rel}: {problem}")
            bad += 1
    print(f"check_translation: {bad} problem(s) in {len(pages)} page(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
