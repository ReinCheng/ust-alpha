#!/usr/bin/env python3
"""Merge all agents' rounds into research/ideas/{catalog.csv, CATALOG.md, SCORECARD.md}.

Usage: uv run --locked python scripts/build_idea_catalog.py
"""

from __future__ import annotations

import sys

import pandas as pd

from ustalpha.config import REPO_ROOT
from ustalpha.ideas.catalog import (
    PASS,
    AgentRounds,
    cluster_duplicates,
    final_entries,
    load_checks,
    load_jsonl,
    load_manual,
    parse_retractions,
    scorecard,
)
from ustalpha.ideas.horizon import BOOKS, classify
from ustalpha.ideas.schema import AGENT_PREFIX, Idea
from ustalpha.ideas.verify import title_similarity

QUOTE_TITLE_SIM = 0.8
IDEAS = REPO_ROOT / "research" / "ideas"
AGENTS = {"codex": "Codex (GPT-6.2-Sol xhigh)", "grok": "Grok 4.7 high",
          "agy": "Gemini 4 Neon High", "claude": "Claude"}  # fmt: skip
CATEGORY_ORDER = [
    "order_flow", "microstructure", "event_macro", "auction_supply", "calendar_seasonality",
    "cross_asset", "curve_rv", "cash_rv", "basis_repo", "stir_policy", "swaps_spreads",
    "vol_options", "positioning_flows",
    "technical_indicator", "sentiment_text", "alternative_data", "ml_method", "regime_filter",
    "risk_execution", "other",
]  # fmt: skip


ORIGINAL_ROUNDS = ("1", "1b", "3", "4a", "4b", "5")  # first submissions
FIX_ROUNDS = ("2", "3fix", "4fix", "5fix")  # fix-or-retract answers to the failures


def load(agent: str) -> AgentRounds:
    raw, ver = IDEAS / "raw", IDEAS / "verification"

    def ideas(rounds: tuple[str, ...]) -> list[Idea]:
        return [i for r in rounds for i in load_jsonl(raw / f"{agent}_r{r}.jsonl")]

    def checks(rounds: tuple[str, ...]) -> pd.DataFrame:
        return pd.concat(
            [load_checks(ver / f"{agent}_r{r}.csv") for r in rounds], ignore_index=True
        )

    retracted: set[str] = set()
    for r in FIX_ROUNDS:
        md = raw / f"{agent}_r{r}.md"
        if md.is_file():
            retracted |= parse_retractions(md.read_text())
    return AgentRounds(
        agent=agent,
        r1=ideas(ORIGINAL_ROUNDS),
        r1_checks=checks(ORIGINAL_ROUNDS),
        r2=ideas(FIX_ROUNDS),
        r2_checks=checks(FIX_ROUNDS),
        retracted=retracted,
        manual={
            k: v
            for k, v in load_manual(ver / "manual.csv").items()
            if k.startswith(AGENT_PREFIX[agent])
        },
    )


def source_round(idea_id: str) -> str:
    """Which original round an id was first submitted in (from the raw jsonl files)."""
    agent = {v: k for k, v in AGENT_PREFIX.items()}[idea_id[:2]]
    for r in ORIGINAL_ROUNDS:
        if any(i.id == idea_id for i in load_jsonl(IDEAS / "raw" / f"{agent}_r{r}.jsonl")):
            return r
    return "?"


def md_cell(s: object) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def assign_books(cat: pd.DataFrame) -> None:
    """Apply horizon re-tags (``horizon_overrides.csv``) and set the holding-period ``book``."""
    ov_path = IDEAS / "horizon_overrides.csv"
    cat["horizon_retagged_by"] = ""
    if ov_path.is_file():
        ov = pd.read_csv(ov_path, dtype=str, keep_default_na=False).set_index("id")
        hit = cat["id"].isin(ov.index)
        for col in ("horizon_class", "horizon_min"):
            new = cat.loc[hit, "id"].map(ov[col])
            cat.loc[hit, col] = new.where(new != "", cat.loc[hit, col])
        cat.loc[hit, "horizon_retagged_by"] = cat.loc[hit, "id"].map(ov["by"])
    cat["book"] = [
        classify(h, hc, tt, c, st)
        for h, hc, tt, c, st in zip(
            cat["horizon_min"], cat["horizon_class"], cat["trade_type"], cat["category"],
            cat["source_type"], strict=True,
        )
    ]  # fmt: skip


def write_books(ok: pd.DataFrame) -> None:
    """One Markdown list per holding-period book, plus BOOKS.md with the counts."""
    out = IDEAS / "by_horizon"
    out.mkdir(exist_ok=True)
    idx = [
        "# Verified ideas by holding period\n",
        "Each book is researched on its own. Rules: `src/ustalpha/ideas/horizon.py` (holding period "
        "of the trade, from the agent's `horizon_min` / `horizon_class`).\n",
        "| book | what | ideas | testable now |",
        "|---|---|---|---|",
    ]
    for code, name in BOOKS.items():
        sub = ok[ok["book"] == code].sort_values(["category", "evidence_grade", "id"])
        testable = int((sub["testable_now"].astype(str) == "True").sum())
        idx.append(f"| [{code}]({code}.md) | {name} | {len(sub)} | {testable} |")
        lines = [f"# {code}: {name} ({len(sub)} verified ideas)\n"]
        for c, g in sub.groupby("category", sort=False):
            lines += [f"\n## {c} ({len(g)})\n", "| id | idea | grade | rel | horizon | data | test now | source |",
                      "|---|---|---|---|---|---|---|---|"]  # fmt: skip
            for _, r in g.iterrows():
                src = f"[{md_cell(r['source_title'])[:60]}]({r['url']})"
                tn = {"True": "yes", "False": "no"}.get(str(r["testable_now"]), "?")
                lines.append(
                    f"| {r['id']} | {md_cell(r['title'])} | {r['evidence_grade']} | "
                    f"{r['intraday_relevance']} | {md_cell(r['horizon_min'])} | {r['data_access']} | "
                    f"{tn} | {src} |"
                )
        (out / f"{code}.md").write_text("\n".join(lines) + "\n")
    ct = pd.crosstab(ok["category"], ok["book"]).reindex(columns=list(BOOKS), fill_value=0)
    idx += ["", "## Category x book", "", ct.to_markdown(), ""]
    (out / "BOOKS.md").write_text("\n".join(idx).rstrip() + "\n")


def main() -> int:
    rounds = [load(a) for a in AGENTS if (IDEAS / "raw" / f"{a}_r1.jsonl").is_file()]
    cat = pd.concat([final_entries(r) for r in rounds], ignore_index=True)
    cat["cluster"] = cluster_duplicates(cat)
    cat["cluster_size"] = cat.groupby("cluster")["id"].transform("size")
    cat["agents_in_cluster"] = cat.groupby("cluster")["agent"].transform(
        lambda s: ",".join(sorted(set(s)))
    )
    cat["pass"] = cat["verdict"].isin(PASS)
    themes_path = IDEAS / "themes.csv"
    themes = pd.read_csv(themes_path) if themes_path.is_file() else pd.DataFrame(columns=["id"])
    cat = (
        cat.merge(themes[["id", "theme", "theme_name"]], on="id", how="left")
        if len(themes)
        else cat
    )
    if "theme" not in cat:
        cat["theme"], cat["theme_name"] = "", ""
    cat[["theme", "theme_name"]] = cat[["theme", "theme_name"]].fillna("unassigned")
    # evidence that is only the paper title proves the source exists, not that it supports the idea
    cat["quote_is_title"] = [
        title_similarity(q, t) >= QUOTE_TITLE_SIM or len(q.split()) <= 6
        for q, t in zip(cat["evidence_quote"], cat["source_title"], strict=True)
    ]
    cat["source_round"] = cat["id"].map(source_round)
    assign_books(cat)
    cols = ["id", "agent", "verdict", "pass", "quote_is_title", "round", "source_round", "book", "horizon_retagged_by", "theme", "theme_name", "cluster", "cluster_size",
            "agents_in_cluster", "category", "title", "evidence_grade", "intraday_relevance",
            "horizon_min", "horizon_class", "trade_type", "instruments", "data_access", "novel", "source_type",
            "source_title", "authors", "year", "url", "doi_or_arxiv", "read_level",
            "reported_effect", "mechanism", "signal_definition", "data_needed", "costs_risks",
            "evidence_quote", "source_language", "quote_en", "self_plausibility", "self_novelty",
            "self_verdict", "self_reasoning", "testable_now", "quick_test"]  # fmt: skip
    for c in ("instruments", "data_needed"):
        cat[c] = cat[c].map("; ".join)
    cat = cat[cols].sort_values(["category", "evidence_grade", "id"])
    cat.to_csv(IDEAS / "catalog.csv", index=False)

    sc = pd.DataFrame([scorecard(r) for r in rounds])
    sc.insert(1, "model", sc["agent"].map(AGENTS))
    (IDEAS / "SCORECARD.md").write_text(
        "# Agent accountability scorecard\n\n"
        "Generated by `scripts/build_idea_catalog.py`. Pass = page fetched and verbatim quote found "
        "(or DOI/arXiv resolves to the cited title when the page blocks robots). "
        "`failed_citation` = dead link, wrong DOI, quote not on the page, or redirect link, "
        "still failing after the agent's round-2 fix-or-retract.\n\n"
        + sc.to_markdown(index=False)
        + "\n"
    )

    ok = cat[cat["pass"]]
    lines = [
        "# Idea catalog (verified entries)\n",
        f"{len(ok)} verified ideas in {ok['cluster'].nunique()} distinct clusters, from "
        f"{len(rounds)} researchers. Full table incl. unverified: `catalog.csv`. "
        "Grades: A peer-reviewed/central-bank rates-intraday evidence ... E rumour. "
        "Relevance: direct = tested on UST/rates <= 60m.\n",
    ]
    for c in CATEGORY_ORDER:
        sub = ok[ok["category"] == c]
        if sub.empty:
            continue
        lines.append(f"\n## {c} ({len(sub)})\n")
        lines.append("| id | idea | grade | relevance | horizon | data | source |")
        lines.append("|---|---|---|---|---|---|---|")
        for _, r in sub.iterrows():
            dup = f" (dup of {r['cluster']})" if r["cluster"] != r["id"] else ""
            src = f"[{md_cell(r['source_title'])[:70]}]({r['url']})"
            lines.append(
                f"| {r['id']}{dup} | {md_cell(r['title'])} | {r['evidence_grade']} | "
                f"{r['intraday_relevance']} | {md_cell(r['horizon_min'])} | {r['data_access']} | "
                f"{src} |"
            )
    bad = cat[~cat["pass"]]
    lines.append(f"\n## Not verified ({len(bad)})\n")
    lines.append("Kept for transparency; not usable until a citation is confirmed.\n")
    lines.append("| id | idea | verdict | url |")
    lines.append("|---|---|---|---|")
    lines += [
        f"| {r['id']} | {md_cell(r['title'])} | {r['verdict']} | {r['url']} |"
        for _, r in bad.iterrows()
    ]
    (IDEAS / "CATALOG.md").write_text("\n".join(lines) + "\n")
    write_books(ok)
    print(sc.to_string(index=False))
    print(f"catalog: {len(cat)} entries, {len(ok)} verified, {ok['cluster'].nunique()} clusters")
    return 0


if __name__ == "__main__":
    sys.exit(main())
