#!/usr/bin/env python3
"""Guard: find desk views by order size (RETIRED as a pre-commit hook on 2026-12-03).

The owner allowed by-size desk results in public files on 2026-12-03; the hook was removed. The
script stays for an on-demand scan if the rule ever returns.

Usage: python3 scripts/check_desk_privacy.py FILE ...   (exit 1 on any finding)

The desk's cost per order depends only on the instrument and the order size. Gross and net P&L of
any rule at two order sizes (or a max-P&L size, or a size cap) let a reader solve the private cost
curve. Public files may report desk-cost results at the decision size only (USD 3k DV01 per order;
USD 6k on a fly belly). Everything by size goes to ``data/private/desk_view/`` or to a
``desk_view_private.json`` (gitignored). This guard checks Markdown under ``research/signals`` and
``website`` and JSON under ``research``.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

NUM = r"(\d+(?:\.\d+)?)k"
SIZE_RE = re.compile(
    r"(?<![\w.$])"
    + NUM
    + r"(?=`?\s*(?:USD\s*)?(?:DV01|per order|per leg|/leg|/wing|/belly|per wing|per belly|base unit|base DV01|orders?\b"
    r"|:\s*[+\-\u2212$]?\s?\d))"
    r"|(?<=\|)" + NUM + r"(?=\|)"
    r"|(\d+(?:\.\d+)?) thousand (?:USD )?(?:of )?DV01"
    r"|(?:USD\s?|\$)" + NUM + r"\b`?(?!\s*(?:a\b|an\b|per (?:month|year|day|meeting|auction|trade"
    r"|event|release)|/d\b|/day|/trade|/month|/yr|/year|in |of |profit|loss|gain|USD))"
    r"|(?:\bat|\bsizes?|\bfrom|\bto|\bvs\.?)\s+(?:USD\s*|\$)?`?"
    + NUM
    + r"\b(?!\s*(?:a |per (?:month|year|day|meeting|auction|trade)|/d\b|/day))"
)
PAIR_RE = re.compile(r"(?<![\w.$])" + NUM + r"`?\s*[:=]\s*`?[+\-\u2212$]{0,2}\s?\d")
VALUE_RE = re.compile(
    r"(\$|USD\s?)[+\-\u2212]?\d[\d,]*(\.\d+)?(?![\d.,]*k\b)(?!\s*DV01)"
    r"|\b(Sharpe|SR)\b[^.\n]{0,12}?[+\-\u2212]?\d+\.\d|\bt\s?=?\s?[+\-\u2212]?\d+\.\d"
)
CAP_RE = re.compile(r"\d+(\.\d+)?k (cap|ceiling)|cap(ped)? at \d+(\.\d+)?k", re.IGNORECASE)
DECISION = {"3", "6"}
DROP_KEY_RE = re.compile(
    r"desk_view|by_size|max_pnl|k_star|kstar|base_size|size_grid|sizes_k|optimal_size|best_size",
    re.IGNORECASE,
)
SIZE_KEY_RE = re.compile(r"^\d+(\.\d+)?k$")
SIZE_FIELDS = ("k", "size_k", "k_dv01", "leg_k", "dv01_k", "order_k", "size_dv01")
SIZE_KEY_SUFFIX = re.compile(r"(^|_)(dv01_k|size_k|unit_k|k_dv01|unit_dv01_k|leg_k|order_k)$")


def sizes_of(text: str) -> set[str]:
    """Order sizes (USD k DV01) mentioned in a block; notionals above 40k are ignored."""
    vals = {float(next(g for g in m if g)) for m in SIZE_RE.findall(text)}
    return {f"{v:g}" for v in vals if v <= 40}


def leaky(text: str) -> bool:
    """A block with a result at a non-decision size, a size-by-size list, or a size cap."""
    if CAP_RE.search(text) or len(PAIR_RE.findall(text)) >= 2:
        return True
    other = sizes_of(text) - DECISION
    if other and text.lstrip().startswith("|") and re.search(r"[+\-\u2212]?\d+\.\d", text):
        return True
    return bool(other and VALUE_RE.search(text))


def blocks(lines: list[str]) -> list[tuple[int, str]]:
    """(first line number, text) of each paragraph, list item or table."""
    out, i, n = [], 0, len(lines)
    while i < n:
        ln = lines[i]
        if not ln.strip() or re.match(r"^#{1,6}\s", ln) or ln.startswith("```"):
            i += 1
            continue
        j = i + 1
        if ln.lstrip().startswith("|"):
            while j < n and lines[j].lstrip().startswith("|"):
                j += 1
        else:
            item = re.match(r"^(\s*)([-*+]|\d+\.)\s", ln)
            ind = len(item.group(1)) if item else -1
            while (
                j < n
                and lines[j].strip()
                and not re.match(r"^#{1,6}\s", lines[j])
                and not re.match(r"^\s*([-*+]|\d+\.)\s", lines[j])
                and not lines[j].lstrip().startswith("|")
                and (not item or len(lines[j]) - len(lines[j].lstrip()) > ind)
            ):
                j += 1
        out.append((i + 1, "\n".join(lines[i:j])))
        i = j
    return out


def json_findings(o: object, path: str = "") -> list[str]:
    """Keys about desk views or sizes, and records at a non-decision order size."""
    found: list[str] = []
    if isinstance(o, dict):
        for k in [x for x in o if x in SIZE_FIELDS or SIZE_KEY_SUFFIX.search(str(x))]:
            v = o.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and float(v) not in (3, 6):
                found.append(f"{path}: record at order size {k}={v}")
        for k, v in o.items():
            if k in ("declared", "spec", "variants_declared") and isinstance(v, list):
                rows = v if v and all(isinstance(x, list) for x in v) else [v]
                for r in rows:
                    last = r[-1] if r else None
                    num = isinstance(last, (int, float)) and not isinstance(last, bool)
                    if num and float(last) not in (3, 6):  # type: ignore[arg-type]
                        found.append(f"{path}/{k}: variant at order size {last}")
            if DROP_KEY_RE.search(str(k)) or SIZE_KEY_RE.match(str(k)):
                found.append(f"{path}/{k}: desk-view or size key")
            else:
                found += json_findings(v, f"{path}/{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            found += json_findings(v, f"{path}[{i}]")
    return found


def check(path: Path) -> list[str]:
    """Findings for one file (empty if clean or out of scope)."""
    s = path.as_posix()
    if path.name == "desk_view_private.json" or not path.exists():
        return []
    if s.endswith(".md") and (s.startswith(("website/", "research/signals/"))):
        text = path.read_text(errors="ignore")
        return [f"{s}:{ln}: {t[:90]!r}" for ln, t in blocks(text.split("\n")) if leaky(t)]
    if s.endswith(".json") and s.startswith("research/"):
        try:
            obj = json.loads(path.read_text(errors="ignore"))
        except json.JSONDecodeError:
            return []
        return [f"{s} {f}" for f in json_findings(obj)][:5]
    return []


def main() -> int:
    """Check every file given; print findings; exit 1 if any."""
    findings = [f for a in sys.argv[1:] for f in check(Path(a))]
    for f in findings:
        print("desk-cost privacy:", f)
    if findings:
        print(
            "Results by order size, max-P&L sizes and size caps reveal the private cost curve. "
            "Keep them in data/private/desk_view/ or desk_view_private.json; publish the USD 3k "
            "decision size only."
        )
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
