#!/usr/bin/env python3
"""Write the KNOWN list for the next idea-hunt round from every verified entry so far.

Usage: uv run --locked python scripts/make_known.py --out research/ideas/KNOWN_r4.md
An entry counts once it passed verification (robot or manual). Titles are grouped by category so a
worker can see quickly what is already covered.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

from ustalpha.config import REPO_ROOT
from ustalpha.ideas.catalog import PASS, load_checks, load_jsonl, load_manual

IDEAS = REPO_ROOT / "research" / "ideas"


def verified_titles() -> dict[str, dict[str, str]]:
    """Return {category: {id: title}} for every entry whose latest check passed."""
    manual = load_manual(IDEAS / "verification" / "manual.csv")
    out: dict[str, dict[str, str]] = defaultdict(dict)
    # later rounds (fixes) sort after earlier ones, so a fixed entry overwrites its failed original
    for raw in sorted((IDEAS / "raw").glob("*.jsonl")):
        chk_path = IDEAS / "verification" / f"{raw.stem}.csv"
        if not chk_path.is_file():
            continue
        chk = load_checks(chk_path)
        verdict = dict(zip(chk["id"], chk["verdict"], strict=True))
        for idea in load_jsonl(raw):
            v = manual.get(idea.id, verdict.get(idea.id, ""))
            if v in PASS:
                out[idea.category][idea.id] = idea.title
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    by_cat = verified_titles()
    n = sum(len(v) for v in by_cat.values())
    lines = [
        f"# KNOWN so far ({n} verified ideas). Do not re-list these unless you bring NEW evidence;",
        "# if you do, set novel=false and say what is new in self_reasoning.",
        "",
    ]
    for cat in sorted(by_cat, key=lambda c: -len(by_cat[c])):
        titles = sorted(set(by_cat[cat].values()), key=str.lower)
        lines += [f"## {cat} ({len(titles)})", "; ".join(titles), ""]
    a.out.write_text("\n".join(lines))
    print(f"{a.out}: {n} verified ideas in {len(by_cat)} categories")
    return 0


if __name__ == "__main__":
    sys.exit(main())
