"""Rank verified ideas within each holding-period book from peer votes, evidence and our own tests.

Rule (kept in one place so it can be argued with):

    peer_score = mean of the other researchers' votes (keep 1, maybe 0.5, drop 0); 0.5 if unreviewed
    quality    = 0.6 * peer_score + 0.25 * grade (A 1 .. E 0) + 0.15 * relevance
                 (direct 1, transfer 0.5, speculative 0)
    tier 1     = quality >= 0.70, reviewed at least once, no drop vote
    tier 2     = quality >= 0.50;  tier 3 = the rest
    rejected   = at least two drop votes and no keep
    our tests  (``research/trials.csv``, exploratory quick tests on a sample we had already seen):
               a clear fail moves the idea to tier 3; a pass is shown but does not promote it
               (it only earns a pre-registered test); "needs data" is recorded as untested.
    duplicates = reviewers' duplicate marks, merged only within the same book; the group lead is
               the first by (not rejected, has our own test, quality, id) and is the only member
               ranked; the others are listed under it. Cross-book marks are kept as ``related``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Literal

import pandas as pd

GRADE = {"A": 1.0, "B": 0.75, "C": 0.5, "D": 0.25, "E": 0.0}
RELEVANCE = {"direct": 1.0, "transfer": 0.5, "speculative": 0.0}
VOTE = {"keep": 1.0, "maybe": 0.5, "drop": 0.0}
TIER1, TIER2 = 0.70, 0.50
W_PEER, W_GRADE, W_REL = 0.6, 0.25, 0.15
TestStatus = Literal["exploratory_pass", "exploratory_fail", "untested_needs_data", ""]
_TRIAL_ID = re.compile(r"^(cx|gk|gm|cl)(\d{3})_")


def union_groups(ids: Iterable[str], pairs: Iterable[tuple[str, str]]) -> dict[str, str]:
    """Connected components of ``pairs`` over ``ids``; label = smallest id in the component."""
    parent = {i: i for i in ids}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in pairs:
        if a in parent and b in parent and a != b:
            ra, rb = find(a), find(b)
            parent[max(ra, rb)] = min(ra, rb)
    return {i: find(i) for i in parent}


def decision_status(decision: str) -> TestStatus:
    """Map a free-text trial decision to a status (unknown text -> "")."""
    d = decision.lower()
    if "needs" in d and not d.startswith("drop at"):
        return "untested_needs_data"
    if d.startswith("drop") or d.startswith("reject"):
        return "exploratory_fail"
    if "pre-register" in d or "promote" in d:
        return "exploratory_pass"
    return ""


def trial_status(trials: pd.DataFrame) -> dict[str, tuple[TestStatus, str]]:
    """{idea id: (status, decision text)} from trials rows whose ``signal`` starts with the id."""
    out: dict[str, tuple[TestStatus, str]] = {}
    for sig, dec in zip(trials["signal"], trials["decision"], strict=True):
        m = _TRIAL_ID.match(str(sig))
        if m:
            out[f"{m.group(1).upper()}-{m.group(2)}"] = (decision_status(str(dec)), str(dec))
    return out


def vote_table(reviews: pd.DataFrame) -> pd.DataFrame:
    """Per idea: n_reviews, keep, maybe, drop, peer_score, reviewers, review_reasons."""
    r = reviews.assign(v=reviews["vote"].map(VOTE).astype(float))
    g = r.groupby("id")
    reasons = {
        i: " || ".join(f"{a}: {t}" for a, t in zip(d["reviewer"], d["reason"], strict=True) if t)
        for i, d in g
    }
    return pd.DataFrame(
        {
            "n_reviews": g.size(),
            "keep": g["vote"].agg(lambda s: int((s == "keep").sum())),
            "maybe": g["vote"].agg(lambda s: int((s == "maybe").sum())),
            "drop": g["vote"].agg(lambda s: int((s == "drop").sum())),
            "peer_score": g["v"].mean(),
            "reviewers": g["reviewer"].agg(lambda s: ",".join(sorted(s))),
            "review_reasons": pd.Series(reasons),
        }
    )


def rank(
    cat: pd.DataFrame, reviews: pd.DataFrame, trials: pd.DataFrame | None = None
) -> pd.DataFrame:
    """Score, tier and de-duplicate verified ideas. ``cat`` needs id, book, grade and relevance."""
    df = cat.merge(vote_table(reviews), left_on="id", right_index=True, how="left")
    for c in ("n_reviews", "keep", "maybe", "drop"):
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0).astype(int)
    df["peer_score"] = df["peer_score"].astype(float).fillna(0.5)
    df["reviewers"] = df["reviewers"].fillna("")
    df["review_reasons"] = df["review_reasons"].fillna("")
    df["quality"] = (
        W_PEER * df["peer_score"]
        + W_GRADE * df["evidence_grade"].map(GRADE).fillna(0.0)
        + W_REL * df["intraday_relevance"].map(RELEVANCE).fillna(0.0)
    ).round(3)
    st = trial_status(trials) if trials is not None else {}
    df["our_test"] = df["id"].map(lambda i: st.get(i, ("", ""))[0])
    df["our_test_note"] = df["id"].map(lambda i: st.get(i, ("", ""))[1])
    df["rejected"] = (df["drop"] >= 2) & (df["keep"] == 0)
    df["tier"] = 3
    df.loc[df["quality"] >= TIER2, "tier"] = 2
    df.loc[(df["quality"] >= TIER1) & (df["drop"] == 0) & (df["n_reviews"] > 0), "tier"] = 1
    df.loc[df["our_test"] == "exploratory_fail", "tier"] = 3

    book = dict(zip(df["id"], df["book"], strict=True))
    marks = [
        (a, b)
        for a, b in zip(reviews["id"], reviews["dup_of"], strict=True)
        if b and a in book and b in book
    ]
    same = [(a, b) for a, b in marks if book[a] == book[b]]
    df["dup_group"] = df["id"].map(union_groups(df["id"], same))
    related: dict[str, set[str]] = {}
    for a, b in marks:
        if book[a] != book[b]:
            related.setdefault(a, set()).add(b)
            related.setdefault(b, set()).add(a)
    df["related"] = df["id"].map(lambda i: ", ".join(sorted(related.get(i, set()))))

    df["_tested"] = df["our_test"] != ""
    df = df.sort_values(
        ["dup_group", "rejected", "_tested", "quality", "id"],
        ascending=[True, True, False, False, True],
    ).drop(columns="_tested")
    df["group_lead"] = ~df.duplicated("dup_group")
    lead = df[df["group_lead"]].set_index("dup_group")["id"]
    df["duplicate_of"] = df["dup_group"].map(lead).where(~df["group_lead"], "")
    members = df[~df["group_lead"]].groupby("dup_group")["id"].agg(", ".join)
    df["also_covers"] = (
        df["dup_group"].map(members).astype(object).where(df["group_lead"], "").fillna("")
    )
    return df.sort_values(["book", "tier", "quality", "id"], ascending=[True, True, False, True])
