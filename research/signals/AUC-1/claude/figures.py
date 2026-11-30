#!/usr/bin/env python3
"""Figures for Claude's AUC-1 study (run after study.py).

1. ``path_auc1.png``: average yield-equivalent change (bp) from close - 180 to close + 185 minutes,
   relative to the first trade at close - 180, on auction days versus control days, primary set
   (5y ZF, 7y ZN, 10y ZN, 20y ZB, 30y UB), development and validation.
2. ``cum_net_auc1.png``: cumulative net P&L (bp) of the primary rule by window.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from ustalpha.studies import auc1

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("auc1_study", HERE / "study.py")
assert spec is not None
assert spec.loader is not None
study = importlib.util.module_from_spec(spec)
sys.modules["auc1_study"] = study
spec.loader.exec_module(study)

GRID = np.arange(-180, 186)  # minutes relative to the close


def paths(days: pd.DataFrame, root: str) -> np.ndarray:
    """Yield-equivalent change (bp) vs the first trade at close - 180, per minute, per day.

    Args:
        days: columns ``id``, ``close_utc``.
        root: futures root.
    """
    win = pd.DataFrame(
        {
            "key": days["id"].to_numpy(),
            "start": days["close_utc"] - pd.Timedelta(minutes=180),
            "end": days["close_utc"] + pd.Timedelta(minutes=186),
        }
    )
    bars = auc1.bars_1s_windows(root, win)
    out = np.full((len(days), len(GRID)), np.nan)
    pos = {k: i for i, k in enumerate(days["id"])}
    for k, b in bars.groupby("key"):
        c = pd.Timestamp(days.loc[days["id"] == k, "close_utc"].iloc[0]).value
        ts = study.ts_ns(b)
        p0 = float(b["open"].iloc[0])
        idx = np.searchsorted(ts, c + GRID * 60_000_000_000, side="left") - 1
        px = np.where(idx >= 0, b["close"].to_numpy()[np.clip(idx, 0, None)], np.nan)
        out[pos[k]] = -1e4 * (px / p0 - 1) / study.DURATION[root]  # yield up = price down
    return out


def main() -> int:
    """Draw both figures."""
    ev = study.events()
    ev = ev[(ev["excluded"] == "") & ev["tenor_years"].isin(list(study.PRIMARY_MAP))]
    cd = study.control_days(ev).merge(ev[["key", "close_utc", "tenor_years", "window"]], on="key")
    cd["close_utc"] = [
        pd.Timestamp(
            pd.Timestamp.combine(d, c.tz_convert(study.NY).time()), tz=study.NY
        ).tz_convert("UTC")
        for d, c in zip(cd["control_date"], cd["close_utc"], strict=True)
    ]
    cd["id"] = np.arange(len(cd)) + 10_000_000
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.2), sharey=True)
    for ax, w in zip(axes, study.WINDOWS, strict=True):
        a_all, c_all = [], []
        for tenor, root in study.PRIMARY_MAP.items():
            e = ev[(ev["tenor_years"] == tenor) & (ev["window"] == w)]
            c = cd[(cd["tenor_years"] == tenor) & (cd["window"] == w)]
            if len(e):
                a_all.append(paths(e.rename(columns={"key": "id"})[["id", "close_utc"]], root))
            if len(c):
                c_all.append(paths(c[["id", "close_utc"]], root))
        a, c = np.vstack(a_all), np.vstack(c_all)
        ax.plot(
            GRID, np.nanmean(a, axis=0), color="#dc2626", lw=1.6, label=f"auction days (n={len(a)})"
        )
        ax.plot(
            GRID, np.nanmean(c, axis=0), color="#64748b", lw=1.2, label=f"control days (n={len(c)})"
        )
        ax.axvline(0, color="k", lw=0.8)
        ax.axvspan(0, 5, color="#f59e0b", alpha=0.15)
        ax.axhline(0, color="grey", lw=0.5)
        ax.set_title(f"{w}: 5y ZF, 7y/10y ZN, 20y ZB, 30y UB")
        ax.set_xlabel("minutes from the 13:00 ET competitive close")
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("yield-equivalent change since close-180 (bp)")
    axes[0].legend(fontsize=8, loc="upper left")
    plt.tight_layout()
    plt.savefig(HERE / "path_auc1.png", dpi=130)
    plt.close(fig)

    p = pd.read_csv(HERE / "events_p.csv", parse_dates=["auction_date"])
    fig, ax = plt.subplots(figsize=(10, 3.8))
    for w, colour in (("development", "#1e4976"), ("validation", "#ea580c")):
        x = p[p["window"] == w].sort_values("auction_date")
        ax.plot(x["auction_date"], x["net_bp"].cumsum(), color=colour, label=f"{w} net")
        ax.plot(x["auction_date"], x["gross_bp"].cumsum(), color=colour, ls="--", lw=0.9,
                label=f"{w} gross")  # fmt: skip
    ax.axhline(0, color="grey", lw=0.6)
    ax.set_ylabel("cumulative bp (yield-equivalent)")
    ax.set_title("AUC-1 primary rule: short 10:00-12:59, long 13:05-16:05 ET on auction days")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    plt.tight_layout()
    plt.savefig(HERE / "cum_net_auc1.png", dpi=130)
    return 0


if __name__ == "__main__":
    sys.exit(main())
