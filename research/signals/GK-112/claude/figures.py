#!/usr/bin/env python3
"""Figures for Claude's GK-112 study (run after study.py).

1. ``path_zn.png``: average ZN price path (price bps vs the pre-release price) from 08:25 to 09:10
   New York on release mornings, split by the sign of the first-minute move, development vs
   validation.
2. ``cum_net_zn.png``: cumulative net P&L of the pre-registered primary rule (s = -z1, 30 min) on
   ZN, by window.
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from ustalpha.studies import gk112

HERE = Path(__file__).resolve().parent
WINDOWS = {"development": ("2010-06-07", "2019-12-31"), "validation": ("2020-01-01", "2023-12-31")}


def paths(ev: pd.DataFrame) -> pd.DataFrame:
    """Price bps vs P_- at each second offset -300..+2400 for every event (last trade carried)."""
    win = pd.DataFrame(
        {
            "key": np.arange(len(ev)),
            "start": ev["t0"] - pd.Timedelta(minutes=5),
            "end": ev["t0"] + pd.Timedelta(minutes=40),
        }
    )
    bars = gk112.bars_1s_windows("ZN", win)
    grid = np.arange(-300, 2400, 10)
    out = np.full((len(ev), len(grid)), np.nan)
    for k, g in bars.groupby("key"):
        t0 = ev["t0"].iloc[int(k)]
        off = (g["ts"] - t0).dt.total_seconds().to_numpy()
        px = g["close"].to_numpy()
        idx = np.searchsorted(off, grid, side="right") - 1
        valid = idx >= 0
        vals = np.where(valid, px[np.clip(idx, 0, None)], np.nan)
        out[int(k)] = 1e4 * (vals / ev["p_pre"].iloc[int(k)] - 1)
    return pd.DataFrame(out, columns=grid)


def main() -> int:
    """Draw both figures."""
    # needs P_- (a trade price), so it reads the full table from the local study folder
    ev = pd.read_csv(gk112.study_dir() / "events_zn_full.csv", parse_dates=["t0"])
    ev["session_date"] = pd.to_datetime(ev["session_date"])
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
    for ax, (name, (a, b)) in zip(axes, WINDOWS.items(), strict=True):
        sub = ev[(ev["session_date"] >= a) & (ev["session_date"] <= b)].reset_index(drop=True)
        p = paths(sub)
        for sign, colour, label in (
            (1, "#16a34a", "first minute up"),
            (-1, "#dc2626", "first minute down"),
        ):
            m = np.sign(sub["r1_pbps"]) == sign
            ax.plot(
                p.columns / 60, p[m.to_numpy()].mean(), color=colour, label=f"{label} (n={m.sum()})"
            )
        ax.axvline(0, color="grey", lw=0.8)
        ax.axvline(1, color="grey", lw=0.8, ls="--")
        ax.axvline(31, color="grey", lw=0.8, ls=":")
        ax.set_title(f"ZN around 08:30 releases, {name}")
        ax.set_xlabel("minutes after 08:30 ET")
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("price bps vs last trade before 08:30")
    axes[0].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(HERE / "path_zn.png", dpi=130)

    fig, ax = plt.subplots(figsize=(9, 3.5))
    s = -ev["z1"]
    net = s * ev["fwd_d1_h30"] - s.abs() * ev["cost_pbps"]
    for name, (a, b) in WINDOWS.items():
        m = (ev["session_date"] >= a) & (ev["session_date"] <= b)
        ax.plot(ev.loc[m, "session_date"], net[m].cumsum(), label=name)
    ax.axhline(0, color="grey", lw=0.8)
    ax.set_title(
        "GK-112 primary rule on ZN (fade the first minute, 30 min): cumulative net price bps"
    )
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(HERE / "cum_net_zn.png", dpi=130)
    return 0


if __name__ == "__main__":
    sys.exit(main())
