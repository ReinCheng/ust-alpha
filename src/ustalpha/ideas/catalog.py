"""Merge agent rounds into one catalog, cluster duplicates, and score each agent.

Round protocol (see ``research/ideas/README.md``):
- round 1: the agent's full submission, every citation checked;
- round 2: the agent receives its failures and returns, per failing id, either a corrected object
  (same id) or a retraction. Only corrected objects are re-checked.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from ustalpha.ideas.schema import Idea
from ustalpha.ideas.verify import normalize, title_similarity

PASS = frozenset({"verified", "id_verified"})
FAIL_FABRICATION = frozenset({"dead", "id_mismatch", "quote_not_found", "bad_url"})
DUP_TITLE_SIM = 0.55
SAME_SOURCE_TITLE_SIM = 0.3  # one paper can carry several distinct ideas


def load_jsonl(path: Path) -> list[Idea]:
    """Read a validated ideas file written by ``scripts/verify_ideas.py``."""
    if not path.is_file():
        return []
    return [Idea.model_validate(json.loads(ln)) for ln in path.read_text().splitlines() if ln]


def load_checks(path: Path) -> pd.DataFrame:
    """Read a verification CSV (empty frame with an ``id`` column if absent)."""
    if not path.is_file():
        return pd.DataFrame(columns=["id", "verdict"])
    return pd.read_csv(path, dtype={"id": str}, keep_default_na=False)


def markdown_cell(value: object) -> str:
    """Format a value as one Markdown table cell, escaping pipes and flattening newlines."""
    return str(value).replace("|", "\\|").replace("\n", " ")


_RETRACT = re.compile(r"^RETRACT(?:ED)?\s*:\s*(.+)$", re.MULTILINE | re.IGNORECASE)


def parse_retractions(text: str) -> set[str]:
    """Ids listed on ``RETRACT: CX-001, CX-007`` lines of a round-2 answer."""
    out: set[str] = set()
    for m in _RETRACT.finditer(text):
        out |= set(re.findall(r"\b(?:CX|GK|GM|CL)-\d{3}\b", m.group(1)))
    return out


@dataclass(frozen=True)
class AgentRounds:
    """Everything one agent submitted, with verdicts."""

    agent: str
    r1: list[Idea]
    r1_checks: pd.DataFrame
    r2: list[Idea]
    r2_checks: pd.DataFrame
    retracted: set[str]
    manual: dict[str, str] = field(default_factory=dict)  # id -> verdict from a manual check


def load_manual(path: Path) -> dict[str, str]:
    """Manual verdicts (``id,verdict,method,note``) recorded when the automatic fetch failed."""
    if not path.is_file():
        return {}
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    return dict(zip(df["id"], df["verdict"], strict=True))


def final_entries(a: AgentRounds) -> pd.DataFrame:
    """One row per surviving idea id with its final verdict and the round it came from.

    Failing round-1 ids that were neither fixed nor retracted keep their round-1 verdict and are
    marked ``unresolved``.
    """
    v1 = dict(zip(a.r1_checks["id"], a.r1_checks["verdict"], strict=True))
    v2 = dict(zip(a.r2_checks["id"], a.r2_checks["verdict"], strict=True))
    fixed = {i.id: i for i in a.r2}
    rows = []
    for i in a.r1:
        if i.id in a.retracted:
            continue
        if i.id in fixed:
            idea, verdict, rnd = fixed[i.id], v2.get(i.id, "unchecked"), 2
        else:
            idea, verdict, rnd = i, v1.get(i.id, "unchecked"), 1
        verdict = a.manual.get(i.id, verdict)
        rows.append(
            {
                **idea.model_dump(),
                "agent": a.agent,
                "verdict": verdict,
                "round": rnd,
                "unresolved": verdict not in PASS and i.id not in fixed,
            }
        )
    return pd.DataFrame(rows)


def scorecard(a: AgentRounds) -> dict[str, object]:
    """Accountability numbers for one agent.

    ``ok_r1_manual`` counts round-1 entries our robot could not read (bot-blocked) but a manual
    browser check confirmed; they count as correct first time. Manual checks of round-2 fixes are
    counted in ``fixed_r2`` instead.
    """
    v1 = a.r1_checks["verdict"] if len(a.r1_checks) else pd.Series(dtype=str)
    fixed_ids = {i.id for i in a.r2}
    r1_ids = set(a.r1_checks["id"])
    auto_ok = set(a.r1_checks.loc[v1.isin(PASS), "id"]) if len(v1) else set()
    manual_r1 = {k for k, v in a.manual.items() if v in PASS and k in r1_ids - fixed_ids} - auto_ok
    fin = final_entries(a)
    fixed_ok = int(((fin["round"] == 2) & fin["verdict"].isin(PASS)).sum()) if len(fin) else 0
    still_bad = fin[~fin["verdict"].isin(PASS)] if len(fin) else fin
    ok_r1 = len(auto_ok) + len(manual_r1)
    return {
        "agent": a.agent,
        "submitted": len(a.r1),
        "ok_r1_auto": len(auto_ok),
        "ok_r1_manual": len(manual_r1),
        "failed_r1": len(a.r1) - ok_r1,
        "fixed_r2": fixed_ok,
        "retracted": len(a.retracted),
        "final_pass": int(fin["verdict"].isin(PASS).sum()) if len(fin) else 0,
        "final_unverifiable": int((still_bad["verdict"] == "unverifiable").sum()),
        "final_failed_citation": int(still_bad["verdict"].isin(FAIL_FABRICATION).sum()),
        "first_time_right": round(ok_r1 / len(a.r1), 3) if a.r1 else 0.0,
    }


def _canon_url(u: str) -> str:
    u = re.sub(r"^https?://(www\.)?", "", u.strip().lower()).rstrip("/")
    return re.sub(r"[?#].*$", "", u)


def cluster_duplicates(df: pd.DataFrame) -> pd.Series:
    """Cluster ideas that are the same idea from the same or overlapping sources.

    Within a category, two ideas are linked if their titles are similar (token Jaccard >= 0.55),
    or if they cite the same canonical URL / DOI / arXiv id and their titles overlap (>= 0.3).
    Returns a cluster label per row (the smallest id in the cluster).
    """
    ids = df["id"].tolist()
    parent = {i: i for i in ids}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    recs = df[["id", "category", "title", "url", "doi_or_arxiv"]].to_dict("records")
    for i, a in enumerate(recs):
        for b in recs[i + 1 :]:
            if a["category"] != b["category"]:
                continue
            same_src = (a["url"] and _canon_url(a["url"]) == _canon_url(b["url"])) or (
                a["doi_or_arxiv"] and normalize(a["doi_or_arxiv"]) == normalize(b["doi_or_arxiv"])
            )
            sim = title_similarity(a["title"], b["title"])
            if sim >= DUP_TITLE_SIM or (same_src and sim >= SAME_SOURCE_TITLE_SIM):
                union(a["id"], b["id"])
    return pd.Series([find(i) for i in ids], index=df.index, name="cluster")
