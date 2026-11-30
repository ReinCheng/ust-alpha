#!/usr/bin/env python3
"""Figures for Claude's EOM-1 study (run after study.py).

1. ``profile_eom1.png``: mean ZN return of each trading day from E-9 to E+3 (15:00 to 15:00),
   development and validation, with +-2 standard errors.
2. ``cum_net_eom1.png``: cumulative net P&L of the primary trade (ZN, last 3 days, 15:00).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent


def main() -> int:
    """Draw both figures from results.json and events_zn.csv."""
    r = json.loads((HERE / "results.json").read_text())
    prof = pd.DataFrame(r["daily_profile"]).T
    fig, ax = plt.subplots(figsize=(10, 3.8))
    x = np.arange(len(prof))
    for k, (w, colour) in enumerate((("development", "#1e4976"), ("validation", "#ea580c"))):
        m = prof[f"{w}_mean_pbps"].to_numpy()
        se = np.abs(m / prof[f"{w}_nw_t"].to_numpy())
        ax.bar(x + (k - 0.5) * 0.38, m, width=0.38, color=colour, label=w,
               yerr=2 * se, capsize=2, error_kw={"lw": 0.7})  # fmt: skip
    ax.set_xticks(x, prof.index)
    ax.axhline(0, color="grey", lw=0.6)
    ax.axvspan(6.5, 9.5, color="#16a34a", alpha=0.08, label="held: returns of E-2, E-1, E")
    ax.set_ylabel("mean ZN return (price bps)")
    ax.set_title("ZN daily returns around month end (E = last trading day), 15:00 to 15:00 ET")
    ax.legend(fontsize=8)
    plt.tight_layout()
    plt.savefig(HERE / "profile_eom1.png", dpi=130)
    plt.close(fig)

    e = pd.read_csv(HERE / "events_zn.csv", parse_dates=["month_end"]).dropna(subset=["net_pbps"])
    fig, ax = plt.subplots(figsize=(10, 3.6))
    for w, colour in (("development", "#1e4976"), ("validation", "#ea580c")):
        s = e[e["window"] == w].sort_values("month_end")
        ax.plot(s["month_end"], s["net_pbps"].cumsum(), color=colour, label=f"{w} net")
        ax.plot(s["month_end"], s["gross_pbps"].cumsum(), color=colour, ls="--", lw=0.8,
                label=f"{w} gross")  # fmt: skip
    ax.axhline(0, color="grey", lw=0.6)
    ax.set_ylabel("cumulative price bps (ZN)")
    ax.set_title("EOM-1: long ZN over the last 3 trading days of each month")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    plt.tight_layout()
    plt.savefig(HERE / "cum_net_eom1.png", dpi=130)
    return 0


if __name__ == "__main__":
    sys.exit(main())
