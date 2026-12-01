#!/usr/bin/env python3
"""Figures for Claude's ZQ-1 study (run after study.py).

``trades_zq1.png``: net excess return of each H1 trade (ZQ six months ahead, held to settlement) by
contract month, development and validation, with the zero-lower-bound months shaded.
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

HERE = Path(__file__).resolve().parent


def main() -> int:
    """Draw the figure from trades_h1.csv."""
    x = pd.read_csv(HERE / "trades_h1.csv")
    x["cm"] = pd.PeriodIndex(x["contract_month"], freq="M").to_timestamp()
    x = x.dropna(subset=["window"])
    _, ax = plt.subplots(figsize=(10, 3.8))
    colours = {"development": "#1e4976", "validation": "#ea580c"}
    for w, g in x.groupby("window"):
        ax.bar(g["cm"], g["net_bp"], width=25, color=colours[str(w)], label=str(w))
    z = x[x["zlb"]]
    for t in z["cm"]:
        ax.axvspan(t - pd.Timedelta(days=15), t + pd.Timedelta(days=15), color="#94a3b8",
                   alpha=0.12, lw=0)  # fmt: skip
    ax.axhline(0, color="grey", lw=0.6)
    ax.set_ylabel("net bp of rate per trade")
    ax.set_title("ZQ-1: buy Fed funds futures six months ahead, hold to settlement "
                 "(grey: entered at the zero lower bound)")  # fmt: skip
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    plt.tight_layout()
    plt.savefig(HERE / "trades_zq1.png", dpi=130)
    return 0


if __name__ == "__main__":
    sys.exit(main())
