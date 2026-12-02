#!/usr/bin/env python3
"""Generate the eval input files (deterministic; not committed: too large for the repo)."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import simulate as sim  # noqa: E402


def main() -> int:
    """Write every case's input files."""
    c = HERE / "decaying-panel-factor" / "files"
    c.mkdir(parents=True, exist_ok=True)
    df = sim.panel(n_assets=80, n_dates=1750, ic=0.035, decay_after="2018-06-30",
                   start="2013-01-01", seed=21)  # fmt: skip
    df.round({"signal": 6, "fwd_ret": 6}).to_csv(c / "factor_panel.csv", index=False)

    c = HERE / "noise-grid-overfit" / "files"
    c.mkdir(parents=True, exist_ok=True)
    g = sim.grid(t_len=1500, n_cfg=200, seed=22)
    g.insert(0, "date", pd.bdate_range("2019-01-02", periods=len(g)).date)
    g.round(6).to_csv(c / "ma_grid_returns.csv", index=False)

    c = HERE / "dirty-data-audit" / "files"
    c.mkdir(parents=True, exist_ok=True)
    d, _ = sim.dirty(seed=23)
    d.round({"signal": 6, "fwd_ret": 6}).to_csv(c / "panel_raw.csv", index=False)

    c = HERE / "leaky-feature-backtest" / "files"
    c.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(24)
    n = 2500
    px = 100 * np.exp(np.cumsum(rng.normal(0.0002, 0.01, n)))
    dates = pd.bdate_range("2015-01-02", periods=n).date
    pd.DataFrame({"date": dates, "close": px.round(4)}).to_csv(c / "prices.csv", index=False)
    (c / "features.py").write_text(
        '"""Trend feature for the backtest."""\n\nimport pandas as pd\n\n\n'
        "def build(df: pd.DataFrame) -> pd.Series:\n"
        '    """Fast smoothed price minus slow average, scaled by price."""\n'
        '    fast = df["close"].rolling(5, center=True, min_periods=1).mean()\n'
        '    slow = df["close"].rolling(20, min_periods=1).mean()\n'
        '    return (fast - slow) / df["close"]\n'
    )
    print("eval files written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
