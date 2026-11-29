#!/usr/bin/env python3
"""Cross-review between researchers: build review packets and parse the answers.

Usage:
    uv run --locked python scripts/idea_review.py packet --agent codex
        -> research/ideas/reviews/packet_<agent>.md (the other researchers' verified ideas)
    uv run --locked python scripts/idea_review.py parse --agent codex --answer runs/<run>/codex.md
        -> research/ideas/reviews/<agent>.csv (one row per reviewed id)
    uv run --locked python scripts/idea_review.py retag --agent codex --answer runs/<run>/codex.md
        -> research/ideas/horizon_overrides.csv (the agent's re-tags of its own conditioner entries)
    uv run --locked python scripts/idea_review.py tally
        -> research/ideas/reviews/tally.csv (votes per idea across reviewers)

Review line format the agents must use (one per idea, inside a ```review fence):
    <id>|<K|M|D>|<dup_of id or ->|<one-line reason; required for D and dup>
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import pandas as pd

from ustalpha.config import REPO_ROOT
from ustalpha.ideas.review import parse_retag_lines, parse_review_lines
from ustalpha.ideas.schema import AGENT_PREFIX

IDEAS = REPO_ROOT / "research" / "ideas"
REVIEWS = IDEAS / "reviews"


def catalog() -> pd.DataFrame:
    cat = pd.read_csv(IDEAS / "catalog.csv", dtype=str, keep_default_na=False)
    return cat[cat["pass"] == "True"]


def packet(agent: str) -> Path:
    cat = catalog()
    others = cat[~cat["id"].str.startswith(AGENT_PREFIX[agent])].sort_values(["category", "id"])
    lines = [
        "# Part 0: your own entries now filed as conditioners (re-tag each)",
        conditioner_list(agent) or "(none)",
        "",
        f"# {len(others)} verified ideas from the other researchers, by category",
        "",
    ]
    for c, sub in others.groupby("category", sort=False):
        lines.append(f"## {c} ({len(sub)})")
        for _, r in sub.iterrows():
            sig = re.sub(r"\s+", " ", r["signal_definition"])[:220]
            lines.append(
                f"- {r['id']} [{r['evidence_grade']}/{r['intraday_relevance']}/"
                f"{r['horizon_class'] or r['horizon_min']}] {r['title']} :: {sig}"
            )
        lines.append("")
    REVIEWS.mkdir(parents=True, exist_ok=True)
    out = REVIEWS / f"packet_{agent}.md"
    out.write_text("\n".join(ln.rstrip() for ln in lines).rstrip() + "\n")
    print(f"{out}: {len(others)} ideas")
    return out


def parse(agent: str, answer: Path) -> pd.DataFrame:
    rows = [{**r, "reviewer": agent} for r in parse_review_lines(answer.read_text())]
    df = pd.DataFrame(rows, columns=["id", "reviewer", "vote", "dup_of", "reason"])
    expected = set(catalog()["id"]) - {
        i for i in catalog()["id"] if i.startswith(AGENT_PREFIX[agent])
    }
    REVIEWS.mkdir(parents=True, exist_ok=True)
    df.to_csv(REVIEWS / f"{agent}.csv", index=False)
    got = set(df["id"]) if len(df) else set()
    print(f"{agent}: {len(df)} reviews, {len(expected - got)} of {len(expected)} ids not reviewed")
    return df


def retag(agent: str, answer: Path) -> None:
    """Merge the agent's ```retag lines for its own ids into horizon_overrides.csv."""
    path = IDEAS / "horizon_overrides.csv"
    cols = ["id", "horizon_class", "horizon_min", "by", "note"]
    old = (
        pd.read_csv(path, dtype=str, keep_default_na=False)
        if path.is_file()
        else pd.DataFrame(columns=cols)
    )
    own = [
        r for r in parse_retag_lines(answer.read_text()) if r["id"].startswith(AGENT_PREFIX[agent])
    ]
    new = pd.DataFrame([{**r, "by": agent} for r in own], columns=cols)
    merged = pd.concat([old[~old["id"].isin(new["id"])], new], ignore_index=True).sort_values("id")
    merged[cols].to_csv(path, index=False)
    moved = int((new["horizon_class"] != "").sum())
    print(f"{agent}: {len(new)} re-tag lines, {moved} moved out of the conditioner book")


def conditioner_list(agent: str) -> str:
    """The agent's own entries currently filed as conditioners (for Part 0 of the brief)."""
    cat = catalog()
    own = cat[cat["id"].str.startswith(AGENT_PREFIX[agent]) & (cat["book"] == "F_conditioner")]
    return "\n".join(
        f"- {r.id} [{r.category}; now: {r.horizon_min}] {r.title}" for r in own.itertuples()
    )


def tally() -> pd.DataFrame:
    frames = [
        pd.read_csv(p, dtype=str, keep_default_na=False)
        for p in sorted(REVIEWS.glob("*.csv"))
        if p.stem in AGENT_PREFIX
    ]
    rev = pd.concat(frames, ignore_index=True)
    score = rev["vote"].map({"keep": 1.0, "maybe": 0.5, "drop": 0.0})
    t = (
        rev.assign(score=score)
        .groupby("id")
        .agg(
            n_reviews=("vote", "size"),
            keep=("vote", lambda s: int((s == "keep").sum())),
            maybe=("vote", lambda s: int((s == "maybe").sum())),
            drop=("vote", lambda s: int((s == "drop").sum())),
            peer_score=("score", "mean"),
            dup_votes=("dup_of", lambda s: ";".join(x for x in s if x)),
            reasons=("reason", lambda s: " || ".join(x for x in s if x)),
        )
        .reset_index()
    )
    t.to_csv(REVIEWS / "tally.csv", index=False)
    print(f"tally: {len(t)} ideas reviewed by {rev['reviewer'].nunique()} reviewers")
    return t


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["packet", "parse", "retag", "tally"])
    ap.add_argument("--agent", choices=sorted(AGENT_PREFIX))
    ap.add_argument("--answer", type=Path)
    a = ap.parse_args()
    if a.cmd == "packet" and a.agent:
        packet(a.agent)
    elif a.cmd == "parse" and a.agent and a.answer:
        parse(a.agent, a.answer)
    elif a.cmd == "retag" and a.agent and a.answer:
        retag(a.agent, a.answer)
    elif a.cmd == "tally":
        tally()
    else:
        ap.error("packet needs --agent; parse needs --agent and --answer")
    return 0


if __name__ == "__main__":
    sys.exit(main())
