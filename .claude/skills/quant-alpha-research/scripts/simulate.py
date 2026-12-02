#!/usr/bin/env python3
"""Simulated data with KNOWN answers, to test a signal-research pipeline before trusting it.

  panel   cross-sectional signal with a chosen information coefficient that can switch off
          after a date (decay), plus noise assets entering and leaving
  ts      a single time series whose signal predicts the next return with a chosen correlation
  grid    T x N returns of N strategy configurations that are pure noise (for PBO / DSR tests)
  dirty   a small table with injected data problems (duplicates, stale run, spike, look-ahead
          timestamps, a gap) and the list of what was injected

Usage: simulate.py panel --out panel.csv [--ic 0.03 --decay-after 2019-12-31 --seed 0]
"""

from __future__ import annotations

import argparse
import json
import sys

import numpy as np
import pandas as pd


def panel(n_assets: int = 200, n_dates: int = 1500, ic: float = 0.03,
          decay_after: str | None = None, start: str = "2015-01-01", vol: float = 0.02,
          seed: int = 0) -> pd.DataFrame:  # fmt: skip
    """Long table date, asset, signal, fwd_ret with corr(signal, fwd_ret) = ic per date."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(start, periods=n_dates)
    sig = rng.standard_normal((n_dates, n_assets))
    eps = rng.standard_normal((n_dates, n_assets))
    k = np.full(n_dates, ic)
    if decay_after:
        k[dates > pd.Timestamp(decay_after)] = 0.0
    ret = vol * (k[:, None] * sig + np.sqrt(1 - k[:, None] ** 2) * eps)
    df = pd.DataFrame(
        {
            "date": np.repeat(dates, n_assets),
            "asset": np.tile([f"A{i:03d}" for i in range(n_assets)], n_dates),
            "signal": sig.ravel(),
            "fwd_ret": ret.ravel(),
        }
    )
    # realistic churn: 10% of assets list late, 10% delist early
    late = rng.choice(n_assets, n_assets // 10, replace=False)
    early = rng.choice(np.setdiff1d(np.arange(n_assets), late), n_assets // 10, replace=False)
    a_idx = np.tile(np.arange(n_assets), n_dates)
    d_idx = np.repeat(np.arange(n_dates), n_assets)
    drop = (np.isin(a_idx, late) & (d_idx < n_dates // 4)) | (
        np.isin(a_idx, early) & (d_idx > 3 * n_dates // 4)
    )
    return df[~drop].reset_index(drop=True)


def ts(n: int = 3000, rho: float = 0.05, start: str = "2012-01-02", vol: float = 0.01,
       seed: int = 0) -> pd.DataFrame:  # fmt: skip
    """Single series: signal_t is known at t and predicts fwd_ret_t (return from t to t+1)."""
    rng = np.random.default_rng(seed)
    s = np.zeros(n)
    for i in range(1, n):  # persistent signal, like most real ones
        s[i] = 0.9 * s[i - 1] + rng.standard_normal() * np.sqrt(1 - 0.81)
    e = rng.standard_normal(n)
    r = vol * (rho * s + np.sqrt(1 - rho**2) * e)
    return pd.DataFrame({"date": pd.bdate_range(start, periods=n), "signal": s, "fwd_ret": r})


def grid(t_len: int = 1500, n_cfg: int = 200, vol: float = 0.01, seed: int = 0) -> pd.DataFrame:
    """N strategy configurations of pure noise (no skill); the best looks good by chance."""
    rng = np.random.default_rng(seed)
    common = rng.standard_normal((t_len, 1))
    mat = vol * (0.6 * common + 0.8 * rng.standard_normal((t_len, n_cfg)))
    return pd.DataFrame(mat, columns=[f"cfg{i:03d}" for i in range(n_cfg)])


def dirty(seed: int = 0) -> tuple[pd.DataFrame, dict[str, int]]:
    """Small panel with injected problems; returns (table, {check: rows injected})."""
    rng = np.random.default_rng(seed)
    df = panel(n_assets=20, n_dates=300, ic=0.0, seed=seed)
    df["available_at"] = df["date"]
    injected = {}
    dup = df.sample(7, random_state=seed)
    df = pd.concat([df, dup], ignore_index=True)
    injected["duplicate_keys"] = 7
    a0 = df[df["asset"] == "A005"].index[50:65]
    df.loc[a0, "signal"] = 1.2345
    injected["stale_runs"] = 1
    df.loc[df.index[1234], "fwd_ret"] = 5.0
    injected["extreme_values"] = 1
    late = df.index[rng.choice(len(df), 11, replace=False)]
    df.loc[late, "available_at"] = df.loc[late, "date"] + pd.Timedelta(days=1)
    injected["point_in_time_violation"] = 11
    gap_dates = pd.bdate_range("2015-06-01", periods=15)
    df = df[~df["date"].isin(gap_dates)].reset_index(drop=True)
    injected["time_gaps"] = 1
    return df, injected


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("kind", choices=["panel", "ts", "grid", "dirty"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--ic", type=float, default=0.03)
    ap.add_argument("--rho", type=float, default=0.05)
    ap.add_argument("--decay-after")
    ap.add_argument("--n", type=int)
    a = ap.parse_args()
    if a.kind == "panel":
        df = panel(ic=a.ic, decay_after=a.decay_after, seed=a.seed,
                   **({"n_dates": a.n} if a.n else {}))  # fmt: skip
    elif a.kind == "ts":
        df = ts(rho=a.rho, seed=a.seed, **({"n": a.n} if a.n else {}))
    elif a.kind == "grid":
        df = grid(seed=a.seed, **({"n_cfg": a.n} if a.n else {}))
    else:
        df, inj = dirty(a.seed)
        print(json.dumps(inj))
    df.to_csv(a.out, index=False)
    print(f"wrote {a.out}: {len(df)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
