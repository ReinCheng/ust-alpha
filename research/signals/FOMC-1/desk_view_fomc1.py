#!/usr/bin/env python3
"""FOMC-1 desk view (PROCESS.md step 6): the same trades re-priced with the desk's execution cost.

Usage: uv run --locked python research/signals/FOMC-1/desk_view_fomc1.py

Reads the private desk cost table (``ustalpha.eval.desk_cost.load``), Claude's study extract
results (development, validation) and the committed holdout events. Writes the numbers only to
``data/private/desk_view/fomc1.json`` (never committed: the cost parameters are private).
(a) net P&L of the H1 primary and the merged refinement at the desk cost, without and with
    exchange fees (USD 2.50 per contract round trip); (b) the best per-meeting Sharpe over the
    35-cell development grid at the desk cost, with its validation numbers (the holdout is not
    re-run for other cells); (c) the order size that maximises expected USD P&L per trade and that
    P&L, capped at the largest order size the cost model was fitted on.
"""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from pathlib import Path

import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost

HERE = Path(__file__).resolve().parent
OUT = DATA_DIR / "private" / "desk_view" / "fomc1.json"
SIZES_K = (1.0, 5.0, 10.0, 20.5)
TICK_PTS = {"ZT": 1 / 256, "ZF": 1 / 128, "ZN": 1 / 64, "TN": 1 / 64, "ZB": 1 / 32, "UB": 1 / 32}
FACE = {"ZT": 200_000, "ZF": 100_000, "ZN": 100_000, "TN": 100_000, "ZB": 100_000, "UB": 100_000}
MEETINGS_PER_YEAR = 8


def study_module() -> object:
    """Claude's round-2 study script, imported for its grid builder."""
    spec = importlib.util.spec_from_file_location("fomc1_claude", HERE / "claude" / "study.py")
    if spec is None or spec.loader is None:
        raise ImportError("study.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["fomc1_claude"] = mod
    spec.loader.exec_module(mod)
    return mod


def fee_pbps(research_cost_pbps: pd.Series, root: str) -> pd.Series:
    """The USD 2.50 fee inside the research cost (one tick + fee, both over the entry price)."""
    tick_usd = TICK_PTS[root] * FACE[root] / 100
    return research_cost_pbps * 2.5 / (tick_usd + 2.5)


def desk_net(x: pd.DataFrame, m: desk_cost.DeskCost, k: float, duration: float, root: str,
             *, fees: bool) -> pd.Series:  # fmt: skip
    """Per-event net price bps at the desk cost for orders of ``k`` USD thousand DV01."""
    cost = m.round_trip_bp(min(k, m.dv01_max_k)) * duration
    net = x["gross_pbps"] - cost
    return net - fee_pbps(x["cost_pbps"], root) if fees else net


def stats_of(v: pd.Series, nw_t: object) -> dict[str, float]:
    """Mean (in the series' unit), NW t, per-event and annualised Sharpe."""
    v = v.dropna()
    sd = float(v.std(ddof=1)) if len(v) > 1 else math.nan
    sr = float(v.mean()) / sd if sd and sd > 0 else math.nan
    return {"n": len(v), "mean_net": float(v.mean()), "nw_t": float(nw_t(v)),  # type: ignore[operator]
            "sharpe_event": sr, "sharpe_annual": sr * math.sqrt(MEETINGS_PER_YEAR)}  # fmt: skip


def main() -> int:  # noqa: PLR0915  (one report script; steps follow the docstring)
    """Compute and write the desk view."""
    cost = desk_cost.load()
    zn_m = cost["ZN"]
    st = study_module()
    nw_t = st.nw_t  # type: ignore[attr-defined]
    dev_val = pd.read_csv(HERE / "claude" / "events_h1.csv")
    hold = pd.read_csv(HERE / "holdout_fomc1_events.csv").assign(window="holdout")
    ev = pd.concat([dev_val, hold], ignore_index=True)
    res: dict[str, object] = {"note": "private: desk execution cost; do not publish"}

    # (a) primary and refinement at the desk cost
    view: dict[str, object] = {}
    hold_trend = hold["zt_trend_up"].astype(str) == "True"
    for k in SIZES_K:
        for fees in (False, True):
            key = f"{k:g}k_dv01_{'with' if fees else 'without'}_fees"
            net = desk_net(ev, zn_m, k, 6.3, "ZN", fees=fees)
            view[key] = {
                w: stats_of(net[ev["window"] == w], nw_t)
                for w in ("development", "validation", "holdout")
            } | {"refinement_holdout_per_trade": stats_of(
                desk_net(hold[hold_trend], zn_m, k, 6.3, "ZN", fees=fees), nw_t)}  # fmt: skip
    view["research_cost"] = {
        w: stats_of(ev.loc[ev["window"] == w, "net_pbps"], nw_t)
        for w in ("development", "validation", "holdout")
    }
    res["primary_and_refinement"] = view

    # (b) best Sharpe over the development grid at the desk cost (1k DV01 per order and leg)
    days = st.trading_days()  # type: ignore[attr-defined]
    idx = {d: i for i, d in enumerate(days)}
    sched = st.scheduled_index(st.fomc_events(), idx)  # type: ignore[attr-defined]
    ticks = st.tick_table()  # type: ignore[attr-defined]
    px = {r: st.Prices(r) for r in st.ROOTS}  # type: ignore[attr-defined]
    grid = []
    cache: dict[tuple[str, str], pd.DataFrame] = {}
    for name, win in st.H1_WINDOWS.items():  # type: ignore[attr-defined]
        for r in st.ROOTS:  # type: ignore[attr-defined]
            x = st.h1_rows(sched, days, px[r], ticks, win)  # type: ignore[attr-defined]
            if r == "TN":
                x = x[pd.to_datetime(x["date"]).dt.date >= st.TN_FROM]  # type: ignore[attr-defined]
            cache[(r, name)] = x
            d = st.DURATION[r]  # type: ignore[attr-defined]
            net_bp = desk_net(x, cost[r], 1.0, d, r, fees=True) / d
            dev, val = x["window"] == "development", x["window"] == "validation"
            grid.append({"contract": r, "window": name, "unit": "yield bp",
                         "development": stats_of(net_bp[dev], nw_t),
                         "validation": stats_of(net_bp[val], nw_t)})  # fmt: skip
        legs = []
        for r in st.BASKET:  # type: ignore[attr-defined]
            x = cache[(r, name)].set_index("date")
            d = st.DURATION[r]  # type: ignore[attr-defined]
            legs.append((desk_net(x, cost[r], 1.0, d, r, fees=True) / d).rename(r))
        b = pd.concat(legs, axis=1).dropna().mean(axis=1)
        w_of = cache[("ZN", name)].set_index("date")["window"].reindex(b.index)
        grid.append({"contract": "basket", "window": name, "unit": "yield bp",
                     "development": stats_of(b[w_of == "development"], nw_t),
                     "validation": stats_of(b[w_of == "validation"], nw_t)})  # fmt: skip
    best = max(grid, key=lambda g: g["development"]["sharpe_event"]  # type: ignore[index]
               if math.isfinite(g["development"]["sharpe_event"]) else -math.inf)  # type: ignore[index]  # fmt: skip
    res["grid_desk_cost_1k_with_fees"] = {"cells": grid, "best_by_development_sharpe": best}

    # (c) max-P&L order size per trade (gross edge in yield bp; ZN)
    sizing = {}
    for label, g in (("development", ev[ev["window"] == "development"]),
                     ("holdout", hold), ("refinement_holdout", hold[hold_trend])):  # fmt: skip
        gross_bp = float(g["gross_pbps"].mean()) / 6.3
        k, pnl = zn_m.max_pnl_size(gross_bp)
        k_free = (gross_bp - 2 * zn_m.c1_bp) / (4 * zn_m.c2_bp_per_k)
        sizing[label] = {"mean_gross_bp": gross_bp, "k_star_uncapped_k_dv01": k_free,
                         "k_used_k_dv01": k, "expected_usd_per_trade": pnl,
                         "expected_usd_per_year": pnl * MEETINGS_PER_YEAR
                         * (len(g) / max(len(hold), 1) if label.startswith("refinement") else 1),
                         "sd_usd_per_trade": float(g["gross_pbps"].std(ddof=1)) / 6.3 * 1e3 * k,
                        }  # fmt: skip
    res["max_pnl_sizing"] = sizing
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1, default=str) + "\n")
    show = {k: v for k, v in res.items() if k != "grid_desk_cost_1k_with_fees"}
    show["best_cell"] = best
    print(json.dumps(show, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
