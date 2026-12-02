#!/usr/bin/env python3
"""EOM-1 desk view (PROCESS.md step 6): the same trades re-priced with the desk's execution cost.

Usage: uv run --locked python research/signals/EOM-1/desk_view_eom1.py

The desk cost is all-in and private (``ustalpha.eval.desk_cost.load``); the owner allows the
resulting P&L on the public pages, so this writes ``desk_view_eom1.json`` (P&L, Sharpe and sizing
only). Inputs: Claude's study extract (development, validation; 70-cell grid rebuilt with
``claude/study.py``) and the committed holdout months (ZN decision, ZF refinement).
(a) the primary (ZN, last 3 trading days, 15:00) and the ZF refinement at 1k, 5k and 10k DV01 per
    order and at the P&L-maximising size; (b) the best per-month Sharpe over the 70-cell
    development grid at the desk cost (1k DV01), with its validation numbers; (c) the
    P&L-maximising order size and its expected USD P&L per month and per year.
"""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from pathlib import Path
from types import ModuleType

import pandas as pd

from ustalpha.eval import desk_cost as dc

HERE = Path(__file__).resolve().parent
# private: a desk view by size reveals the cost curve
OUT = HERE.parents[2] / "data" / "private" / "desk_view" / "desk_view_eom1.json"
# public: gross and desk net at the decision size only (owner-approved 2026-12-02)
PUBLIC = HERE / "desk_cost_decision.json"
SIZES_K = (1.0, 5.0, 10.0)
PER_YEAR = 12.0
WINDOWS = ("development", "validation", "holdout")


def study_module() -> ModuleType:
    """Claude's EOM-1 study script, imported for its grid builder."""
    spec = importlib.util.spec_from_file_location("eom1_claude", HERE / "claude" / "study.py")
    if spec is None or spec.loader is None:
        raise ImportError("study.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["eom1_claude"] = mod
    spec.loader.exec_module(mod)
    return mod


def view(ev: pd.DataFrame, m: dc.DeskCost, k: float, duration: float) -> dict[str, object]:
    """Per-window net price bps statistics at the desk cost for orders of ``k`` thousand DV01."""
    cost_pbps = m.round_trip_bp(k) * duration
    out: dict[str, object] = {"order_dv01_k": k}
    for w in WINDOWS:
        g = ev.loc[ev["window"] == w, "gross_pbps"].dropna()
        if len(g):
            out[w] = dc.trade_stats(g - cost_pbps, PER_YEAR)
    return out


def main() -> int:
    """Compute and write the desk view."""
    cost = dc.load()
    st = study_module()
    days = st.trading_days()
    months = st.month_table(days)
    ticks = st.tick_table()
    px = {r: st.Prices(r) for r in st.ROOTS}
    cache: dict[tuple[str, int, str], pd.DataFrame] = {}
    for r in st.ROOTS:
        for t in st.HOLDS:
            for hm in st.CLOCKS:
                x = st.month_rows(days, months, px[r], ticks, t, hm)
                if r == "TN":
                    x = x[pd.to_datetime(x["month_end"]).dt.date >= st.TN_FROM]
                cache[(r, t, hm)] = x
    res: dict[str, object] = {"cost": "desk realized, all-in; parameters private",
                              "unit": "price bps per month"}  # fmt: skip
    public: dict[str, object] = {
        "cost": "desk realized, all-in (parameters private)",
        "order_dv01_k": dc.DECISION_K,
        "unit": "bp of yield per month; USD per USD 3k DV01",
    }
    for root, label in (("ZN", "primary_ZN"), ("ZF", "refinement_ZF")):
        dv = cache[(root, 3, "15:00")][["window", "gross_pbps", "net_pbps"]]
        ho = pd.read_csv(HERE / f"holdout_eom1_months_{root}.csv").assign(window="holdout")
        ev = pd.concat([dv, ho[["window", "gross_pbps", "net_pbps"]]], ignore_index=True)
        d = st.DURATION[root]
        g_dev = float(dv.loc[dv["window"] == "development", "gross_pbps"].mean()) / d
        k_star, _ = cost[root].max_pnl_size(g_dev)
        res[label] = {f"{k:g}k": view(ev, cost[root], k, d)
                      for k in (*SIZES_K, round(k_star, 1))}  # fmt: skip
        res[label]["research_cost"] = {
            w: dc.trade_stats(ev.loc[ev["window"] == w, "net_pbps"].dropna(), PER_YEAR)
            for w in WINDOWS
        }
        sizing = {}
        for w in ("development", "holdout"):
            g = ev.loc[ev["window"] == w, "gross_pbps"].dropna()
            gross_bp = float(g.mean()) / d
            k, pnl = cost[root].max_pnl_size(gross_bp)
            sizing[w] = {"mean_gross_bp": gross_bp, "order_dv01_k": k,
                         "expected_usd_per_trade": pnl,
                         "sd_usd_per_trade": float(g.std(ddof=1)) / d * 1000 * k,
                         "expected_usd_per_year": pnl * PER_YEAR}  # fmt: skip
        res[label]["max_pnl_sizing"] = sizing
        rt = cost[root].round_trip_bp(dc.DECISION_K)
        public[label] = {
            w: dc.decision_view(ev.loc[ev["window"] == w, "gross_pbps"] / d, rt, PER_YEAR)
            for w in WINDOWS
        }

    grid = []
    for t in st.HOLDS:
        for hm in st.CLOCKS:
            legs = {}
            for r in st.ROOTS:
                x = cache[(r, t, hm)]
                net_bp = x["gross_pbps"] / st.DURATION[r] - cost[r].round_trip_bp(1.0)
                legs[r] = net_bp.set_axis(x["month"])
                cell = {w: dc.trade_stats(net_bp[x["window"] == w].dropna(), PER_YEAR)
                        for w in ("development", "validation")}  # fmt: skip
                grid.append({"contract": r, "hold_days": t, "clock": hm} | cell)
            b = pd.concat([legs[r] for r in st.BASKET], axis=1).dropna().mean(axis=1)
            wmap = cache[("ZN", t, hm)].set_index("month")["window"]
            wins = wmap.reindex(b.index).to_numpy()
            cell = {w: dc.trade_stats(b.to_numpy()[wins == w], PER_YEAR)
                    for w in ("development", "validation")}  # fmt: skip
            grid.append({"contract": "basket", "hold_days": t, "clock": hm} | cell)
    finite = [g for g in grid if math.isfinite(g["development"].get("sharpe_trade", math.nan))]
    best = max(finite, key=lambda g: g["development"]["sharpe_trade"])
    res["best_sharpe_development_grid_1k"] = {"unit": "yield bp per month",
                                              "n_cells": len(grid), **best}  # fmt: skip
    res["note"] = (
        "The P&L-maximising size sits at the largest order the cost model was fitted on (the "
        "unconstrained optimum is far larger), so capacity is set by liquidity, not by cost."
    )
    PUBLIC.write_text(json.dumps(public, indent=1) + "\n")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps(res, indent=1, default=str)[:4000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
