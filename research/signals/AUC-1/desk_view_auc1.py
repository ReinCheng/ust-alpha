#!/usr/bin/env python3
"""AUC-1 desk view (PROCESS.md step 6): the auction trade re-priced with the desk's execution cost.

Usage: uv run --locked python research/signals/AUC-1/desk_view_auc1.py

AUC-1 failed on cost: its gross effect (development +0.44 bp of yield per auction, t 3.0) paid for
the research cost (one tick + USD 2.50 per round trip, two round trips per auction) and little
more. The desk cost is all-in and private (``ustalpha.eval.desk_cost.load``); the owner allows the
resulting P&L on the public pages, so this writes ``desk_view_auc1.json`` (P&L, Sharpe and sizing
only). Inputs: Claude's AUC-1 study extract and code (development, validation; the holdout was used
by AUC-1b and is not touched here).
(a) the pre-registered trade (short the auctioned tenor's future 10:00-12:59, long 13:05-16:05) at
    the desk cost, 1k, 5k and 10k DV01 per order; (b) the best per-auction Sharpe over the
    pre-registered 224-cell development family at the desk cost (1k DV01), with its validation
    numbers; (c) per root, the P&L-maximising order size and the expected USD P&L.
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
OUT = HERE.parents[2] / "data" / "private" / "desk_view" / "desk_view_auc1.json"
# public: gross and desk net at the decision size only (owner-approved 2026-12-02)
PUBLIC = HERE / "desk_cost_decision.json"
SIZES_K = (1.0, 5.0, 10.0)
WINDOWS = ("development", "validation")


def study_module() -> ModuleType:
    """Claude's AUC-1 study script, imported for its leg builder."""
    spec = importlib.util.spec_from_file_location("auc1_claude", HERE / "claude" / "study.py")
    if spec is None or spec.loader is None:
        raise ImportError("study.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["auc1_claude"] = mod
    spec.loader.exec_module(mod)
    return mod


def desk_net(x: pd.DataFrame, cost: dict[str, dc.DeskCost], k: float, orders: int) -> pd.Series:
    """Per-auction net yield bp: gross minus ``orders`` desk orders of ``k`` k DV01 on its root."""
    c = x["map_root"].map(lambda r: orders * cost[r].order_cost_bp(min(k, cost[r].dv01_max_k)))
    return x["gross_bp"] - c


def stats_by_window(x: pd.DataFrame, net: pd.Series, per_year: dict[str, float]) -> dict:
    """Per-window statistics of a per-auction net series (yield bp)."""
    return {w: dc.trade_stats(net[x["window"] == w], per_year[w]) for w in WINDOWS}


def main() -> int:
    """Compute and write the desk view."""
    cost = dc.load()
    st = study_module()
    ev = st.events()
    ticks = st.tick_table()
    days = pd.DataFrame({"id": ev["key"], "close_utc": ev["close_utc"]})
    legs = {r: st.leg_table(days, r, ticks) for r in st.ROOTS}
    prim = st.assemble(ev, legs, st.PRIMARY_MAP)
    per_year = {w: st.per_year(prim[prim["window"] == w]) for w in WINDOWS}
    res: dict[str, object] = {"cost": "desk realized, all-in; parameters private",
                              "unit": "yield bp per auction",
                              "auctions_per_year": per_year}  # fmt: skip
    res["primary"] = {f"{k:g}k": stats_by_window(prim, desk_net(prim, cost, k, 4), per_year)
                      for k in SIZES_K}  # fmt: skip
    res["research_cost"] = stats_by_window(prim, prim["net_bp"], per_year)
    c3 = prim["gross_bp"] - desk_net(prim, cost, dc.DECISION_K, 4)
    public = {
        "cost": "desk realized, all-in (parameters private)",
        "order_dv01_k": dc.DECISION_K,
        "unit": "bp of yield per auction; USD per USD 3k DV01",
        "primary": {
            w: dc.decision_view(
                prim.loc[prim["window"] == w, "gross_bp"],
                c3[prim["window"] == w],
                per_year[w],
            )
            for w in WINDOWS
        },
    }
    PUBLIC.write_text(json.dumps(public, indent=1) + "\n")
    res["primary_by_root_1k"] = {
        r: stats_by_window(x, desk_net(x, cost, 1.0, 4), per_year)
        for r, x in prim.groupby("map_root")
    }

    grid = []
    for tenor, root in st.SECONDARY_MAPS:
        for kind in ("pre", "post", "both"):
            for n in st.LENGTHS:
                for s in (None,) if kind == "pre" else st.FAMILY_STARTS:
                    pre = st.pre_leg(n) if kind in ("pre", "both") else None
                    post = st.post_leg(s, n) if s is not None else None
                    x = st.assemble(ev, legs, {tenor: root}, pre=pre, post=post)
                    if (x["window"] == "development").sum() < 20:
                        continue
                    net = desk_net(x, cost, 1.0, 4 if kind == "both" else 2)
                    py = {w: st.per_year(x[x["window"] == w]) for w in WINDOWS}
                    grid.append({"tenor": tenor, "root": root, "leg": kind, "length_min": n,
                                 "post_start_min": s} | stats_by_window(x, net, py))  # fmt: skip
    finite = [g for g in grid if math.isfinite(g["development"].get("sharpe_trade", math.nan))]
    best = max(finite, key=lambda g: g["development"]["sharpe_trade"])
    res["best_sharpe_development_grid_1k"] = {"n_cells": len(grid), **best}
    res["n_grid_cells_positive_dev_and_val"] = sum(
        1 for g in finite
        if g["development"]["mean"] > 0 and g["validation"].get("mean", -1) > 0
    )  # fmt: skip

    sizing = {}
    for r, x in prim.groupby("map_root"):
        g_dev = float(x.loc[x["window"] == "development", "gross_bp"].mean())
        g_val = float(x.loc[x["window"] == "validation", "gross_bp"].mean())
        n_year = float(st.per_year(x[x["window"] == "validation"]))
        k, pnl = cost[r].max_pnl_size(g_dev, orders=4)
        kv, pv = cost[r].max_pnl_size(g_val, orders=4)
        sizing[r] = {"auctions_per_year": n_year,
                     "development": {"mean_gross_bp": g_dev, "order_dv01_k": k,
                                     "expected_usd_per_auction": pnl},
                     "validation": {"mean_gross_bp": g_val, "order_dv01_k": kv,
                                    "expected_usd_per_auction": pv,
                                    "expected_usd_per_year": pv * n_year}}  # fmt: skip
    res["max_pnl_sizing"] = sizing
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps({k: v for k, v in res.items() if k != "primary_by_root_1k"},
                     indent=1, default=str)[:5000])  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
