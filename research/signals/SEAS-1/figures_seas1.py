#!/usr/bin/env python3
"""SEAS-1 figures after the holdout run: cumulative desk-net USD of the main rules, 2010-2026.

Usage: uv run --locked python research/signals/SEAS-1/figures_seas1.py

Reuses ``holdout_seas1.py`` (same data, same rules). Writes ``seas1_days.csv`` (date, window and the
daily net yield bp per rule; no prices) and ``seas1_cumulative.png``.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("holdout_seas1", HERE / "holdout_seas1.py")
if spec is None or spec.loader is None:
    raise ImportError("holdout_seas1.py")
ho = importlib.util.module_from_spec(spec)
sys.modules["holdout_seas1"] = ho
spec.loader.exec_module(ho)

SHOW = {
    "SEAS-1b": "SEAS-1b: UB, z-sized, 14:30-15:00",
    "H1_ZN_sign": "H1: ZN, sign, 14:30-15:00",
    "SEAS-1c_TN_1455": "SEAS-1c: TN, filtered, 14:55-15:00",
}


def main() -> int:
    """Compute every rule over all windows and draw the cumulative desk-net USD."""
    ho.st.WINDOWS["holdout"] = ho.HOLD
    cost = desk_cost.load(ho.FULL / "desk_cost.toml")
    fomc = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    sched = set(pd.to_datetime(fomc.loc[fomc["scheduled"] == 1, "date"]).dt.date)
    days = ho.st.trading_days()
    xs = {r: ho.table(r, days, cost) for r in ("UB", "ZN", "TN")}
    out = ho.rules(xs, cost, sched)
    df = pd.DataFrame({k: v[2] for k, v in out.items() if not k.endswith("|stress")})
    df.index.name = "date"
    df.insert(0, "window", [ho.st.window_of(d) for d in df.index])
    df.round(6).to_csv(HERE / "seas1_days.csv")

    fig, ax = plt.subplots(figsize=(10, 4.8))
    for k, label in SHOW.items():
        s = df[k].fillna(0.0) * 1000 * ho.UNIT_K
        ax.plot(pd.to_datetime(s.index), s.cumsum(), lw=1.4, label=label)
    for name, (a, b) in ho.st.WINDOWS.items():
        ax.axvspan(pd.Timestamp(a), pd.Timestamp(b), alpha=0.06 if name != "holdout" else 0.14,
                   color="grey" if name != "holdout" else "tab:red")  # fmt: skip
        ax.text(pd.Timestamp(a), ax.get_ylim()[1] * 0.95, f" {name}", fontsize=8, va="top")
    ax.axhline(0, color="black", lw=0.6)
    ax.set_ylabel("cumulative USD at USD 3k DV01, desk cost")
    ax.set_title("SEAS-1: momentum into the 15:00 settlement (holdout shaded red)")
    ax.legend(loc="lower left", fontsize=8)
    fig.tight_layout()
    fig.savefig(HERE / "seas1_cumulative.png", dpi=130)
    print(df.groupby("window").mean(numeric_only=True).round(4).T)
    return 0


if __name__ == "__main__":
    sys.exit(main())
