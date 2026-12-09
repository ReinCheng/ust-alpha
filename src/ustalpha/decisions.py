"""Structured decision and trial records (``research/signals/PROCESS.md`` sections 5 and 6).

A closed study writes ``research/signals/<ID>/decision.json``; from XMOM-1 on, each study also logs
``research/signals/<ID>/trials.jsonl`` (one candidate run per line). ``validate_decision`` and
``validate_trial`` return the problems found (empty = valid); ``overlay`` lets the website take the
verdict from a decision record instead of the hand-written registry field.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Final

SIGNALS: Final = Path(__file__).resolve().parents[2] / "research" / "signals"

STAGES: Final = frozenset(
    {"queued", "pre-registered", "in study", "in review", "round 2", "holdout", "closed"}
)
VERDICTS: Final = frozenset({"rejected", "watch", "validated"})
USES: Final = frozenset({"none", "research benchmark", "combination candidate", "forward watch"})
SAMPLES: Final = frozenset(
    {"development", "validation", "recent", "holdout", "reused holdout", "forward"}
)  # "recent": 2023-2024, opened by the owner 2026-12-08
COST_IDS: Final = frozenset(
    {
        "desk-v1",
        "desk-v2",
        "tick-v1",
        "tick-1.5",
        "spread-v1",
        "tape-replay",
        "opt-v1",
        "opt-v1.5",
        "opt-m1",
        "ics-v1",
    }
)
CANDIDATE: Final = re.compile(r"^[A-Z0-9]+-[0-9A-Za-z]+/[A-Za-z0-9]+/[A-Za-z0-9_.-]+$")
RUN: Final = re.compile(r"^(claude|codex|grok|gemini)(-[a-z])?-r[0-9]-[0-9]{8}$")
DATE: Final = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


def _metric_problems(m: Any, where: str) -> list[str]:
    if not isinstance(m, dict):
        return [f"{where}: not an object"]
    out = [
        f"{where}: missing {k}"
        for k in ("sample", "metric", "value", "unit", "n_obs")
        if k not in m
    ]
    if m.get("sample") not in SAMPLES:
        out.append(f"{where}: sample {m.get('sample')!r} not in {sorted(SAMPLES)}")
    value = m.get("value")
    if not isinstance(value, int | float) or isinstance(value, bool) or not math.isfinite(value):
        out.append(f"{where}: value must be a finite number")
    n_obs = m.get("n_obs")
    if not isinstance(n_obs, int) or isinstance(n_obs, bool) or n_obs < 0:
        out.append(f"{where}: n_obs must be a non-negative integer")
    return out


def validate_decision(d: Any, study_id: str | None = None) -> list[str]:
    """Problems in one ``decision.json`` object (empty list = valid)."""
    if not isinstance(d, dict):
        return ["decision is not an object"]
    out: list[str] = []
    required = ("id", "stage", "verdict", "use", "candidate_id", "gate", "cost_id")
    out += [f"missing {k}" for k in (*required, "metrics", "evidence", "date") if k not in d]
    if study_id is not None and d.get("id") != study_id:
        out.append(f"id {d.get('id')!r} does not match folder {study_id!r}")
    allowed = {"stage": STAGES, "verdict": VERDICTS, "use": USES, "cost_id": COST_IDS}
    out += [f"{k} {d.get(k)!r} not in {sorted(v)}" for k, v in allowed.items() if d.get(k) not in v]
    cid = d.get("candidate_id", "")
    if (
        not isinstance(cid, str)
        or not CANDIDATE.match(cid)
        or not cid.startswith(f"{d.get('id')}/")
    ):
        out.append(f"candidate_id {cid!r} is not <ID>/<hypothesis>/<variant>")
    if not isinstance(d.get("date"), str) or not DATE.match(d.get("date", "")):
        out.append("date must be YYYY-MM-DD")
    metrics = d.get("metrics", [])
    if not isinstance(metrics, list) or not metrics:
        out.append("metrics must be a non-empty list")
    else:
        for i, m in enumerate(metrics):
            out += _metric_problems(m, f"metrics[{i}]")
    evidence = d.get("evidence", [])
    if not isinstance(evidence, list) or not evidence:
        out.append("evidence must list at least one file")
    else:
        for e in evidence:
            if not isinstance(e, str) or not (SIGNALS.parents[1] / e).exists():
                out.append(f"evidence {e!r} does not exist")
    return out


def validate_trial(t: Any) -> list[str]:
    """Problems in one ``trials.jsonl`` record (empty list = valid)."""
    if not isinstance(t, dict):
        return ["trial is not an object"]
    out: list[str] = []
    cid = t.get("candidate_id", "")
    if not isinstance(cid, str) or not CANDIDATE.match(cid):
        out.append(f"candidate_id {cid!r} is not <ID>/<hypothesis>/<variant>")
    run = t.get("run_id", "")
    if not isinstance(run, str) or not RUN.match(run):
        out.append(f"run_id {run!r} is not <agent>-r<round>-<yyyymmdd>")
    cost = t.get("cost_id")
    # a multi-leg trial may price legs with different models, joined by "+" (e.g. desk-v1+tick-v1)
    if not isinstance(cost, str) or not set(cost.split("+")) <= COST_IDS:
        out.append(f"cost_id {cost!r} not in {sorted(COST_IDS)} (or a '+' join of them)")
    if t.get("status") not in {"ok", "failed"}:
        out.append("status must be ok or failed")
    if t.get("status") == "ok":
        out += _metric_problems(t, "trial")
    return out


def load_decisions(signals: Path = SIGNALS) -> dict[str, dict[str, Any]]:
    """Every ``<ID>/decision.json`` under ``signals``, keyed by study ID."""
    return {
        p.parent.name: json.loads(p.read_text()) for p in sorted(signals.glob("*/decision.json"))
    }


def check_all(signals: Path = SIGNALS) -> list[str]:
    """Validate every decision and trial record in the repository."""
    out: list[str] = []
    for p in sorted(signals.glob("*/decision.json")):
        try:
            d = json.loads(p.read_text())
        except ValueError as exc:
            out.append(f"{p.parent.name}/decision.json: {exc}")
            continue
        out += [f"{p.parent.name}/decision.json: {e}" for e in validate_decision(d, p.parent.name)]
    for p in sorted(signals.glob("*/trials.jsonl")):
        for n, line in enumerate(p.read_text().splitlines(), 1):
            if not line.strip():
                continue
            try:
                t = json.loads(line)
            except ValueError as exc:
                out.append(f"{p.parent.name}/trials.jsonl:{n}: {exc}")
                continue
            out += [f"{p.parent.name}/trials.jsonl:{n}: {e}" for e in validate_trial(t)]
    return out


def overlay(rows: list[dict[str, Any]], signals: Path = SIGNALS) -> list[dict[str, Any]]:
    """Registry rows with ``status`` and ``use`` taken from ``decision.json`` where one exists."""
    decisions = load_decisions(signals)
    out = []
    for r in rows:
        d = decisions.get(r.get("id", ""))
        out.append({**r, "status": d["verdict"], "use": d["use"]} if d else dict(r))
    return out
