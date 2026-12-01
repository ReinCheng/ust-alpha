#!/usr/bin/env python3
"""SEAS-1 round 2 (Claude): the SEAS-1b follow-up search, 16 variants declared before running.

Usage: uv run --locked python research/signals/SEAS-1/claude/round2.py

Variants: book (UB; ZB; equal-DV01 ZF ZN ZB UB; equal-DV01 ZB UB) x sizing (sign; sign x
min(|z|, 2)) x scheduled FOMC days (kept; skipped) = 16, all on the previous close -> 14:30 signal,
held 14:30 ->
15:00, desk cost at USD 3k DV01 per order. Pick: the highest development net NW t. Gate (README
amendment 2): development t >= 2.5 and validation net > 0. Writes round2.json.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pandas as pd

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.studies import seas1

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("seas1_claude", HERE / "study.py")
if spec is None or spec.loader is None:
    raise ImportError("study.py")
st = importlib.util.module_from_spec(spec)
sys.modules["seas1_claude"] = st
spec.loader.exec_module(st)

BOOKS = {"UB": ("UB",), "ZB": ("ZB",), "basket4": ("ZF", "ZN", "ZB", "UB"), "long2": ("ZB", "UB")}


def main() -> int:
    """Run the 16 declared variants and the gate."""
    days = st.trading_days()
    cost = desk_cost.load(seas1.study_dir() / "desk_cost.toml")
    ticks = pd.read_parquet(seas1.study_dir() / "instruments.parquet")
    ticks["first_seen"] = pd.to_datetime(ticks["first_seen"]).dt.date
    ticks["last_seen"] = pd.to_datetime(ticks["last_seen"]).dt.date
    tab = {r: st.returns(st.price_table(r, days), r, ticks, cost[r]).set_index("date")
           for r in ("ZF", "ZN", "ZB", "UB")}  # fmt: skip
    fomc = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    sched = set(pd.to_datetime(fomc.loc[fomc["scheduled"] == 1, "date"]).dt.date)
    rows, series = [], {}
    for book, legs in BOOKS.items():
        for sizing in ("sign", "z"):
            for skip in (False, True):
                parts, stress = [], []
                for r in legs:
                    parts.append(st.trade(tab[r], "LH", "ROD", sizing, "cost_desk_bp").rename(r))
                    stress.append(st.trade(tab[r], "LH", "ROD", sizing, "cost_tick_bp").rename(r))
                v = pd.concat(parts, axis=1).dropna().mean(axis=1)
                vs = pd.concat(stress, axis=1).dropna().mean(axis=1)
                if skip:
                    keep = [d not in sched for d in v.index]
                    v, vs = v[keep], vs.reindex(v.index[keep])
                win = pd.Series([st.window_of(d) for d in v.index], index=v.index)
                name = f"{book}|{sizing}|{'skip_fomc' if skip else 'all_days'}"
                series[name] = (v, vs, win)
                rows.append({"variant": name,
                             "development": st.summary(v[win == "development"]),
                             "validation": st.summary(v[win == "validation"]),
                             "stress_development": st.summary(vs[win == "development"]),
                             "stress_validation": st.summary(vs[win == "validation"])})  # fmt: skip
    pick = max(rows, key=lambda r: r["development"]["nw_t"])
    v, vs, win = series[pick["variant"]]
    gate = pick["development"]["nw_t"] >= 2.5 and pick["validation"]["mean_net_bp"] > 0
    out = {
        "variants": rows,
        "pick": pick["variant"],
        "passes_gate": bool(gate),
        "concentration": {w: st.concentration(v[win == w]) for w in ("development", "validation")},
    }
    (HERE / "round2.json").write_text(json.dumps(out, indent=1, default=str) + "\n")
    for r in rows:
        d, va = r["development"], r["validation"]
        print(
            f"{r['variant']:24s} dev {d['mean_net_bp']:+.4f} t {d['nw_t']:5.2f} "
            f"SR {d['sharpe_annual']:5.2f}"
            f" | val {va['mean_net_bp']:+.4f} t {va['nw_t']:5.2f} SR {va['sharpe_annual']:5.2f}"
        )
    print("pick", pick["variant"], "gate", gate)
    return 0


if __name__ == "__main__":
    sys.exit(main())
