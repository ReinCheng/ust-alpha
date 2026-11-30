#!/usr/bin/env python3
"""Import an agent's idea-hunt answer, validate it, and verify every citation.

Usage:
    uv run --locked python scripts/verify_ideas.py --agent codex --round 1 \
        --answer runs/<stamp>_ideas-codex/codex.md

Writes (all committed):
    research/ideas/raw/<agent>_r<round>.md        full answer as returned (round 1b = supplementary
                                                  new ideas, merged with round 1)
    research/ideas/raw/<agent>_r<round>.jsonl     validated ideas (one per line)
    research/ideas/verification/<agent>_r<round>.csv   one row per idea with the verdict
Page cache: data/cache/pages (not committed).
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ustalpha.config import REPO_ROOT
from ustalpha.ideas.schema import AGENT_PREFIX, parse_ideas
from ustalpha.ideas.verify import cached_fetch, verify_idea

IDEAS = REPO_ROOT / "research" / "ideas"


def main() -> int:
    logging.getLogger("pypdf").setLevel(logging.ERROR)  # malformed-PDF noise
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", required=True, choices=sorted(AGENT_PREFIX))
    ap.add_argument(
        "--round",
        default="1",
        choices=["1", "1b", "2", "3", "3fix", "4a", "4b", "4fix", "5", "6", "6fix"],
    )
    ap.add_argument("--answer", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=12)
    a = ap.parse_args()

    tag = f"{a.agent}_r{a.round}"
    raw_dir, ver_dir = IDEAS / "raw", IDEAS / "verification"
    raw_dir.mkdir(parents=True, exist_ok=True)
    ver_dir.mkdir(parents=True, exist_ok=True)
    if a.answer.resolve() != (raw_dir / f"{tag}.md").resolve():
        # stored without trailing whitespace so the commit hooks never rewrite it
        text = a.answer.read_text()
        clean = "\n".join(ln.rstrip() for ln in text.splitlines()).rstrip() + "\n"
        (raw_dir / f"{tag}.md").write_text(clean)

    ideas, errors = parse_ideas(a.answer.read_text())
    prefix = AGENT_PREFIX[a.agent]
    wrong = [i.id for i in ideas if not i.id.startswith(prefix)]
    dupes = [k for k, n in Counter(i.id for i in ideas).items() if n > 1]
    with (raw_dir / f"{tag}.jsonl").open("w") as f:
        for i in ideas:
            f.write(json.dumps(i.model_dump(), ensure_ascii=False) + "\n")

    fetch = cached_fetch(REPO_ROOT / "data" / "cache" / "pages")
    with ThreadPoolExecutor(a.workers) as ex:
        checks = list(ex.map(lambda i: verify_idea(i, fetch), ideas))
    with (ver_dir / f"{tag}.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(checks[0].as_row()) if checks else ["id"])
        w.writeheader()
        for c in checks:
            w.writerow(c.as_row())

    print(f"{tag}: {len(ideas)} valid ideas, {len(errors)} schema errors")
    for ln, msg in errors:
        print(f"  schema error line {ln}: {msg}")
    if wrong:
        print(f"  wrong id prefix: {wrong}")
    if dupes:
        print(f"  duplicate ids: {dupes}")
    for verdict, n in Counter(c.verdict for c in checks).most_common():
        print(f"  {verdict:16s} {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
