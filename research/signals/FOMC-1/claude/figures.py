#!/usr/bin/env python3
"""Figures for Claude's FOMC-1 study (run after study.py).

1. ``profile_fomc1.png``: mean ZN return of each trading day from T-5 to T+5 (15:00 to 15:00),
   development and validation, with +-2 Newey-West standard errors; T = statement day.
2. ``cum_net_fomc1.png``: cumulative net P&L of the H1 primary trade (ZN, 15:00 on T-2 to 15:00
   on T+1).
3. ``../holdout_fomc1.png`` (after the holdout run): net P&L of each holdout meeting.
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
    """Draw both figures from results.json and events_h1.csv."""
    r = json.loads((HERE / "results.json").read_text())
    prof = pd.DataFrame(r["h1"]["daily_profile_gross_pbps"]).T
    prof.index = [f"T{int(k):+d}" if int(k) else "T" for k in prof.index]
    fig, ax = plt.subplots(figsize=(10, 3.8))
    x = np.arange(len(prof))
    for k, (w, colour) in enumerate((("development", "#1e4976"), ("validation", "#ea580c"))):
        m = prof[f"{w}_mean_pbps"].to_numpy(float)
        se = np.abs(m / prof[f"{w}_nw_t"].to_numpy(float))
        ax.bar(x + (k - 0.5) * 0.38, m, width=0.38, color=colour, label=w,
               yerr=2 * se, capsize=2, error_kw={"lw": 0.7})  # fmt: skip
    ax.set_xticks(x, prof.index)
    ax.axhline(0, color="grey", lw=0.6)
    ax.axvspan(3.5, 6.5, color="#16a34a", alpha=0.08, label="held: returns of T-1, T, T+1")
    ax.set_ylabel("mean ZN return (price bps)")
    ax.set_title("ZN daily returns around scheduled FOMC statements, 15:00 to 15:00 ET")
    ax.legend(fontsize=8)
    plt.tight_layout()
    plt.savefig(HERE / "profile_fomc1.png", dpi=130)
    plt.close(fig)

    e = pd.read_csv(HERE / "events_h1.csv", parse_dates=["date"]).dropna(subset=["net_pbps"])
    fig, ax = plt.subplots(figsize=(10, 3.6))
    for w, colour in (("development", "#1e4976"), ("validation", "#ea580c")):
        s = e[e["window"] == w].sort_values("date")
        ax.plot(s["date"], s["net_pbps"].cumsum(), color=colour, label=f"{w} net")
        ax.plot(s["date"], s["gross_pbps"].cumsum(), color=colour, ls="--", lw=0.8,
                label=f"{w} gross")  # fmt: skip
    ax.axhline(0, color="grey", lw=0.6)
    ax.set_ylabel("cumulative price bps (ZN)")
    ax.set_title("FOMC-1 H1: long ZN from 15:00 on T-2 to 15:00 on T+1, every scheduled meeting")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    plt.tight_layout()
    plt.savefig(HERE / "cum_net_fomc1.png", dpi=130)
    plt.close(fig)

    hold = HERE.parent / "holdout_fomc1_events.csv"
    if hold.is_file():
        x = pd.read_csv(hold, parse_dates=["date"])
        fig, ax = plt.subplots(figsize=(10, 3.6))
        colours = ["#1e4976" if v > 0 else "#ea580c" for v in x["net_pbps"]]
        ax.bar(x["date"], x["net_pbps"], width=20, color=colours, label="net per meeting")
        ax2 = ax.twinx()
        ax2.plot(x["date"], x["net_pbps"].cumsum(), color="#16a34a", label="cumulative")
        ax.axhline(0, color="grey", lw=0.6)
        ax.set_ylabel("net price bps per meeting (ZN)")
        ax2.set_ylabel("cumulative price bps")
        ax.set_title("FOMC-1 holdout, run once: 31 meetings, 2023-2026")
        ax.grid(alpha=0.3)
        plt.tight_layout()
        plt.savefig(HERE.parent / "holdout_fomc1.png", dpi=130)
    return 0


if __name__ == "__main__":
    sys.exit(main())
