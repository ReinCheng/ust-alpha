#!/usr/bin/env python3
"""Build the final, ranked idea list per holding-period book from the catalog and the cross-review.

Usage: uv run --locked python scripts/build_final_list.py
Reads:  research/ideas/catalog.csv, research/ideas/reviews/{codex,grok,agy,claude}.csv
Writes: research/ideas/final/final_list.csv (every verified idea with peer votes, tier, duplicate group)
        research/ideas/final/<book>.md       (ranked list per book, tiers 1-3, then rejected with reasons)
        research/ideas/final/README.md        (counts and the scoring rule)

Scoring (stated so it can be argued with):
    peer_score = mean of other researchers' votes (keep 1, maybe 0.5, drop 0)
    quality    = 0.6 * peer_score + 0.25 * grade (A 1 .. E 0) + 0.15 * relevance (direct 1, transfer 0.5,
                 speculative 0); peer_score defaults to 0.5 when nobody reviewed the idea
    duplicates: an idea that any reviewer marks as a duplicate is grouped with its target; only the
                best-scoring member of a group is ranked, the others are listed under it
    tier 1: quality >= 0.70, reviewed at least once, and no reviewer voted drop; tier 2: quality >= 0.50; tier 3: the rest
    rejected: at least two reviewers voted drop and none voted keep
    our own tests (research/trials.csv) override votes: a quick-test "drop" moves the idea to tier 3
    with the result shown; a quick-test survivor goes to tier 1 (data beat opinions)
"""

from __future__ import annotations

import re
import sys

import pandas as pd

from ustalpha.config import REPO_ROOT
from ustalpha.ideas.horizon import BOOKS
from ustalpha.ideas.schema import AGENT_PREFIX

IDEAS = REPO_ROOT / "research" / "ideas"
OUT = IDEAS / "final"
GRADE = {"A": 1.0, "B": 0.75, "C": 0.5, "D": 0.25, "E": 0.0}
REL = {"direct": 1.0, "transfer": 0.5, "speculative": 0.0}
VOTE = {"keep": 1.0, "maybe": 0.5, "drop": 0.0}
TIER1, TIER2 = 0.70, 0.50


def load_reviews() -> pd.DataFrame:
    frames = [
        pd.read_csv(p, dtype=str, keep_default_na=False)
        for p in sorted((IDEAS / "reviews").glob("*.csv"))
        if p.stem in AGENT_PREFIX
    ]
    cols = ["id", "reviewer", "vote", "dup_of", "reason"]
    return pd.concat(frames, ignore_index=True)[cols] if frames else pd.DataFrame(columns=cols)


def trial_results() -> dict[str, str]:
    """{idea id: our latest quick-test decision} from research/trials.csv (signal names start with the id)."""
    path = REPO_ROOT / "research" / "trials.csv"
    if not path.is_file():
        return {}
    t = pd.read_csv(path, dtype=str, keep_default_na=False)
    out: dict[str, str] = {}
    for sig, dec in zip(t["signal"], t["decision"], strict=True):
        m = re.match(r"^(cx|gk|gm|cl)(\d{3})_", sig)
        if m:
            out[f"{m.group(1).upper()}-{m.group(2)}"] = dec
    return out


def dup_groups(ids: list[str], rev: pd.DataFrame) -> dict[str, str]:
    """Union-find over reviewer duplicate claims; label = smallest id in the group."""
    parent = {i: i for i in ids}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in zip(rev["id"], rev["dup_of"], strict=True):
        if a in parent and b in parent and a != b:
            ra, rb = find(a), find(b)
            parent[max(ra, rb)] = min(ra, rb)
    return {i: find(i) for i in ids}


def score(cat: pd.DataFrame, rev: pd.DataFrame) -> pd.DataFrame:
    rev = rev.assign(v=rev["vote"].map(VOTE))
    g = rev.groupby("id")
    votes = pd.DataFrame(
        {
            "n_reviews": g.size(),
            "keep": g["vote"].apply(lambda s: int((s == "keep").sum())),
            "maybe": g["vote"].apply(lambda s: int((s == "maybe").sum())),
            "drop": g["vote"].apply(lambda s: int((s == "drop").sum())),
            "peer_score": g["v"].mean(),
            "reviewers": g["reviewer"].apply(lambda s: ",".join(sorted(s))),
            "review_reasons": g.apply(
                lambda d: " || ".join(
                    f"{r}: {t}" for r, t in zip(d["reviewer"], d["reason"], strict=True) if t
                ),
                include_groups=False,
            ),
        }
    )
    df = cat.merge(votes, left_on="id", right_index=True, how="left")
    for c in ("n_reviews", "keep", "maybe", "drop"):
        df[c] = df[c].fillna(0).astype(int)
    df["peer_score"] = df["peer_score"].fillna(0.5)
    df["quality"] = (
        0.6 * df["peer_score"]
        + 0.25 * df["evidence_grade"].map(GRADE).fillna(0)
        + 0.15 * df["intraday_relevance"].map(REL).fillna(0)
    ).round(3)
    df["dup_group"] = df["id"].map(dup_groups(df["id"].tolist(), rev))
    df["rejected"] = (df["drop"] >= 2) & (df["keep"] == 0)
    df["tier"] = 3
    df.loc[df["quality"] >= TIER2, "tier"] = 2
    df.loc[(df["quality"] >= TIER1) & (df["drop"] == 0) & (df["n_reviews"] > 0), "tier"] = 1
    df["our_test"] = df["id"].map(trial_results()).fillna("")
    failed = df["our_test"].str.startswith("drop")
    passed = df["our_test"].str.contains("pre-register|promote")
    df.loc[failed, "tier"] = 3
    df.loc[passed, "tier"] = 1
    # within a duplicate group only the best-scoring member is ranked
    df = df.sort_values(["dup_group", "quality"], ascending=[True, False])
    df["group_lead"] = ~df.duplicated("dup_group")
    lead = df[df["group_lead"]].set_index("dup_group")["id"]
    df["duplicate_of"] = df["dup_group"].map(lead).where(~df["group_lead"], "")
    members = df[~df["group_lead"]].groupby("dup_group")["id"].apply(", ".join)
    df["also_covers"] = df["dup_group"].map(members).where(df["group_lead"], "").fillna("")
    return df.sort_values(["book", "tier", "quality"], ascending=[True, True, False])


def md(s: object) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def write_book(code: str, name: str, sub: pd.DataFrame) -> list[str]:
    ranked = sub[sub["group_lead"] & ~sub["rejected"]]
    rej = sub[sub["group_lead"] & sub["rejected"]]
    lines = [
        f"# {code}: {name}\n",
        f"{len(ranked)} ranked ideas ({len(sub)} verified entries incl. duplicates), "
        f"{len(rej)} rejected by peers. Scoring rule: `scripts/build_final_list.py`.\n",
    ]
    for t in (1, 2, 3):
        tt = ranked[ranked["tier"] == t]
        lines += [
            f"\n## Tier {t} ({len(tt)})\n",
            "| # | id | idea | votes K/M/D | quality | grade | horizon | test now | data | our test | also covers |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        for k, (_, r) in enumerate(tt.iterrows(), 1):
            tn = {"True": "yes", "False": "no"}.get(str(r["testable_now"]), "?")
            lines.append(
                f"| {k} | {r['id']} | {md(r['title'])} | {r['keep']}/{r['maybe']}/{r['drop']} | "
                f"{r['quality']:.2f} | {r['evidence_grade']} | {md(r['horizon_min'])} | {tn} | "
                f"{r['data_access']} | {md(r['our_test'])} | {r['also_covers']} |"
            )
    lines += [f"\n## Rejected by peers ({len(rej)})\n", "| id | idea | why |", "|---|---|---|"]
    lines += [
        f"| {r['id']} | {md(r['title'])} | {md(r['review_reasons'])[:300]} |"
        for _, r in rej.iterrows()
    ]
    (OUT / f"{code}.md").write_text("\n".join(lines).rstrip() + "\n")
    return [
        f"| [{code}]({code}.md) | {name} | {len(ranked)} | "
        + " | ".join(str(int((ranked["tier"] == t).sum())) for t in (1, 2, 3))
        + f" | {len(rej)} |"
    ]


def main() -> int:
    cat = pd.read_csv(IDEAS / "catalog.csv", dtype=str, keep_default_na=False)
    cat = cat[cat["pass"] == "True"].copy()
    df = score(cat, load_reviews())
    OUT.mkdir(exist_ok=True)
    keep_cols = ["id", "agent", "book", "tier", "quality", "peer_score", "n_reviews", "keep",
                 "maybe", "drop", "rejected", "our_test", "group_lead", "duplicate_of", "also_covers",
                 "category", "title", "evidence_grade", "intraday_relevance", "horizon_min",
                 "horizon_class", "trade_type", "instruments", "data_access", "testable_now",
                 "quick_test", "signal_definition", "mechanism", "source_title", "url",
                 "reported_effect", "costs_risks", "reviewers", "review_reasons"]  # fmt: skip
    df[keep_cols].to_csv(OUT / "final_list.csv", index=False)
    idx = [
        "# Final idea list by holding-period book\n",
        "Every verified idea, scored by the other researchers' votes, evidence grade and relevance, "
        "with duplicates grouped. Rule and weights: `scripts/build_final_list.py` docstring.\n",
        "| book | what | ranked | tier 1 | tier 2 | tier 3 | rejected |",
        "|---|---|---|---|---|---|---|",
    ]
    for code, name in BOOKS.items():
        idx += write_book(code, name, df[df["book"] == code])
    reviewed = df[df["n_reviews"] > 0]
    idx += [
        "",
        f"{len(df)} verified entries; {len(reviewed)} reviewed by at least one other researcher; "
        f"{int((~df['group_lead']).sum())} grouped as duplicates.",
    ]
    (OUT / "README.md").write_text("\n".join(idx).rstrip() + "\n")
    print("\n".join(idx[3:]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
