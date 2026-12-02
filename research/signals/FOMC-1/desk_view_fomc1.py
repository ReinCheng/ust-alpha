#!/usr/bin/env python3
"""FOMC-1 desk view (PROCESS.md step 6): the same trades re-priced with the desk's execution cost.

Usage: uv run --locked python research/signals/FOMC-1/desk_view_fomc1.py

The desk cost is all-in (fees included) and private (``ustalpha.eval.desk_cost.load``); the owner
allows the resulting P&L on the public pages, so this writes ``desk_view_fomc1.json`` (P&L,
Sharpe and sizing only, no cost parameters). Inputs: Claude's round-2 event tables (development,
validation) and the committed holdout events.
(a) the H1 primary and the merged refinement at the desk cost for orders of 1k, 5k and 10k DV01
    and at the P&L-maximising size; (b) the best per-meeting Sharpe over the 35-cell development
    grid at the desk cost (1k DV01), with its validation numbers (other cells are not run on the
    holdout); (c) the P&L-maximising order size and its expected USD P&L per meeting and per year.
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
OUT = HERE.parents[2] / "data" / "private" / "desk_view" / "desk_view_fomc1.json"
# public: gross and desk net at the decision size only (owner-approved 2026-12-02)
PUBLIC = HERE / "desk_cost_decision.json"
SIZES_K = (1.0, 5.0, 10.0)
PER_YEAR = 8.0  # scheduled meetings
WINDOWS = ("development", "validation", "holdout")


def study_module() -> ModuleType:
    """Claude's round-2 study script, imported for its grid builder."""
    spec = importlib.util.spec_from_file_location("fomc1_claude", HERE / "claude" / "study.py")
    if spec is None or spec.loader is None:
        raise ImportError("study.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["fomc1_claude"] = mod
    spec.loader.exec_module(mod)
    return mod


def view(
    ev: pd.DataFrame, m: dc.DeskCost, k: float, duration: float, meetings: dict[str, int]
) -> dict[str, object]:
    """Per-window net price bps statistics at the desk cost for orders of ``k`` thousand DV01.

    Annualised with the window's trades per year (8 meetings a year times the traded share).
    """
    cost_pbps = m.round_trip_bp(k) * duration
    out: dict[str, object] = {"order_dv01_k": k}
    for w in WINDOWS:
        g = ev.loc[ev["window"] == w, "gross_pbps"]
        if len(g):
            out[w] = dc.trade_stats(g - cost_pbps, PER_YEAR * len(g) / meetings[w])
    return out


def write_public(
    ev: pd.DataFrame, trend: pd.Series, zn: dc.DeskCost, meetings: dict[str, int]
) -> None:
    """Gross and desk net at the decision size (the only size published)."""
    rt = zn.round_trip_bp(dc.DECISION_K)
    public: dict[str, object] = {
        "cost": "desk realized, all-in (parameters private)",
        "order_dv01_k": dc.DECISION_K,
        "unit": "bp of yield per traded meeting (ZN); USD per USD 3k DV01",
    }
    for label, e in (("primary", ev), ("refinement_trend_filter", ev[trend])):
        public[label] = {
            w: dc.decision_view(
                e.loc[e["window"] == w, "gross_pbps"] / 6.3,
                rt,
                PER_YEAR * int((e["window"] == w).sum()) / meetings[w],
            )
            for w in WINDOWS
        }
    PUBLIC.write_text(json.dumps(public, indent=1) + "\n")


def main() -> int:
    """Compute and write the desk view."""
    cost = dc.load()
    zn = cost["ZN"]
    dev_val = pd.read_csv(HERE / "claude" / "events_h1.csv")
    hold = pd.read_csv(HERE / "holdout_fomc1_events.csv").assign(window="holdout")
    ev = pd.concat([dev_val, hold], ignore_index=True)
    trend = ev["zt_trend_up"].astype(str) == "True"
    res: dict[str, object] = {"cost": "desk realized, all-in; parameters private",
                              "unit": "price bps per meeting (ZN)"}  # fmt: skip

    g_dev = float(ev.loc[ev["window"] == "development", "gross_pbps"].mean()) / 6.3
    k_dev, _ = zn.max_pnl_size(g_dev)
    sizes = (*SIZES_K, round(k_dev, 1))
    meetings = {w: int((ev["window"] == w).sum()) for w in WINDOWS}
    res["primary"] = {f"{k:g}k": view(ev, zn, k, 6.3, meetings) for k in sizes}
    res["refinement_trend_filter"] = {
        f"{k:g}k": view(ev[trend], zn, k, 6.3, meetings) for k in sizes
    }
    res["research_cost"] = {
        w: dc.trade_stats(ev.loc[ev["window"] == w, "net_pbps"], PER_YEAR) for w in WINDOWS
    }
    write_public(ev, trend, zn, meetings)

    st = study_module()
    days = st.trading_days()
    idx = {d: i for i, d in enumerate(days)}
    sched = st.scheduled_index(st.fomc_events(), idx)
    ticks = st.tick_table()
    px = {r: st.Prices(r) for r in st.ROOTS}
    grid = []
    for name, win in st.H1_WINDOWS.items():
        legs = {}
        for r in st.ROOTS:
            x = st.h1_rows(sched, days, px[r], ticks, win)
            if r == "TN":
                x = x[pd.to_datetime(x["date"]).dt.date >= st.TN_FROM]
            net_bp = x["gross_pbps"] / st.DURATION[r] - cost[r].round_trip_bp(1.0)
            legs[r] = net_bp.set_axis(x["date"])
            cell = {w: dc.trade_stats(net_bp[x["window"] == w], PER_YEAR)
                    for w in ("development", "validation")}  # fmt: skip
            grid.append({"contract": r, "window": name} | cell)
        b = pd.concat([legs[r] for r in st.BASKET], axis=1).dropna().mean(axis=1)
        wins = pd.Series(b.index).map(st.window_of).to_numpy()
        cell = {w: dc.trade_stats(b.to_numpy()[wins == w], PER_YEAR)
                for w in ("development", "validation")}  # fmt: skip
        grid.append({"contract": "basket", "window": name} | cell)
    finite = [g for g in grid if math.isfinite(g["development"].get("sharpe_trade", math.nan))]
    best = max(finite, key=lambda g: g["development"]["sharpe_trade"])
    res["best_sharpe_development_grid_1k"] = {"unit": "yield bp per meeting",
                                              "n_cells": len(grid), **best}  # fmt: skip

    sizing = {}
    tr_hold = hold[hold["zt_trend_up"].astype(str) == "True"]
    for label, g in (("development", ev[ev["window"] == "development"]), ("holdout", hold),
                     ("refinement_holdout", tr_hold)):  # fmt: skip
        gross_bp = float(g["gross_pbps"].mean()) / 6.3
        k, pnl = zn.max_pnl_size(gross_bp)
        per_year = PER_YEAR * len(g) / len(hold) if label.startswith("refine") else PER_YEAR
        sd_usd = float(g["gross_pbps"].std(ddof=1)) / 6.3 * 1000 * k
        sizing[label] = {"mean_gross_bp": gross_bp, "order_dv01_k": k,
                         "expected_usd_per_trade": pnl, "sd_usd_per_trade": sd_usd,
                         "trades_per_year": per_year,
                         "expected_usd_per_year": pnl * per_year}  # fmt: skip
    res["max_pnl_sizing"] = sizing
    res["note"] = (
        "The P&L-maximising size sits at the largest order the cost model was fitted on (the "
        "unconstrained optimum is far larger), so capacity is set by liquidity, not by cost."
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps(res, indent=1, default=str)[:5000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
