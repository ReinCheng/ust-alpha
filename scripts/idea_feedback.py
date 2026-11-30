#!/usr/bin/env python3
"""Write the round-2 accountability brief for one agent from its round-1 verification.

Usage: uv run --locked python scripts/idea_feedback.py --agent codex
Output: research/ideas/feedback/<agent>_r1_feedback.md (send to the same agent with fleet.py).
"""

from __future__ import annotations

import argparse
import sys

import pandas as pd

from ustalpha.config import REPO_ROOT
from ustalpha.ideas.catalog import PASS, load_checks, load_jsonl

IDEAS = REPO_ROOT / "research" / "ideas"

EXPLAIN = {
    "dead": "URL returns 404/410 or the host does not exist.",
    "quote_not_found": "page fetched, but your evidence_quote does not appear in it.",
    "id_mismatch": "your DOI/arXiv id resolves to a DIFFERENT work.",
    "unverifiable": "page blocks automated readers or needs JavaScript; give an open copy "
    "(author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible.",
    "bad_url": "search/redirect link (e.g. vertexaisearch) or empty URL; give the canonical page.",
}

HEADER = """ROLE: you submitted the ideas below in round {rnd} of our idea hunt. Claude checked every citation
mechanically (URL fetch, verbatim quote search, Crossref/arXiv title match). These {n} entries FAILED.
You are accountable for each one.

For EACH id below do exactly one of:
- FIX: re-open the real source, then output the corrected full JSON object with the SAME id
  (correct url, a quote copied verbatim from that url, correct doi/arXiv, honest read_level and grade);
- RETRACT: if you cannot find a source that supports the idea, retract it.

Do not add new ideas. Do not change ids. Never invent a source to save an idea; a retraction is
fine, a second failed citation is recorded as a failure on your scorecard.

OUTPUT FORMAT (exactly):
1. one ```jsonl block with the corrected objects (same schema as your original round, attached contract);
2. one line `RETRACT: <id>, <id>, ...` (or `RETRACT: none`);
3. one line per id: `<id>: <what was wrong and what you changed>`.

FAILURES
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", required=True)
    ap.add_argument("--round", default="1", choices=["1", "1b", "3", "4a", "4b", "6"])
    a = ap.parse_args()
    ideas = {i.id: i for i in load_jsonl(IDEAS / "raw" / f"{a.agent}_r{a.round}.jsonl")}
    chk = load_checks(IDEAS / "verification" / f"{a.agent}_r{a.round}.csv")
    man_path = IDEAS / "verification" / "manual.csv"
    if man_path.is_file():  # Claude's browser/API checks override the robot's verdict
        man = pd.read_csv(man_path, dtype=str, keep_default_na=False).drop_duplicates(
            "id", keep="last"
        )
        man = man.set_index("id")
        hit = chk["id"].isin(man.index)
        chk.loc[hit, "verdict"] = chk.loc[hit, "id"].map(man["verdict"])
        chk.loc[hit, "note"] = "Claude checked by hand: " + chk.loc[hit, "id"].map(man["note"])
    bad = chk[~chk["verdict"].isin(PASS)]
    out_dir = IDEAS / "feedback"
    out_dir.mkdir(exist_ok=True)
    lines = [HEADER.format(n=len(bad), rnd=a.round)]
    for _, r in bad.iterrows():
        i = ideas[r["id"]]
        lines.append(
            f"- {i.id} [{r['verdict']}] {i.title}\n"
            f"  url: {i.url}\n  doi_or_arxiv: {i.doi_or_arxiv or '-'}\n"
            f'  your quote: "{i.evidence_quote}"\n'
            f"  problem: {EXPLAIN.get(r['verdict'], r['verdict'])}"
            + (f" (detail: {r['note']})" if r.get("note") else "")
        )
    path = out_dir / f"{a.agent}_r{a.round}_feedback.md"
    path.write_text("\n".join(lines) + "\n")
    print(f"{path}: {len(bad)} failures of {len(chk)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
