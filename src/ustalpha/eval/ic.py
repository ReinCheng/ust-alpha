"""Dimensionless rank correlations of signals and aligned forward returns.

Observations have UTC decision timestamps and are grouped by New York calendar date.
The summary estimates variability across days to account for overlapping intraday labels.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True, slots=True)
class ICResult:
    """Summary of a signal's predictive power for one target."""

    ic_mean: float  # mean of daily Spearman ICs
    ic_t: float  # t-stat of the daily IC series (days are ~independent)
    icir_annual: float  # mean/std * sqrt(252)
    hit_rate: float  # share of days with IC > 0
    n_days: int
    n_obs: int


def daily_ic(signal: pd.Series, target: pd.Series, min_obs: int = 20) -> pd.Series:
    """Spearman IC per New York calendar date.

    Args:
        signal: values indexed by tz-aware UTC timestamps.
        target: forward returns on the same index (already aligned: target at t is the
            move *after* t).
        min_obs: days with fewer paired observations are dropped.

    Returns:
        Series of daily ICs indexed by New York calendar date.
    """
    _require_utc(signal.index)
    df = pd.DataFrame({"s": signal, "y": target}).dropna()
    if df.empty:
        msg = "no overlapping non-NaN observations"
        raise ValueError(msg)
    idx = pd.DatetimeIndex(df.index)
    day = idx.tz_convert("America/New_York").date
    out: dict[object, float] = {}
    for d, g in df.groupby(day):
        if len(g) >= min_obs and g["s"].std() > 0 and g["y"].std() > 0:
            out[d] = float(g["s"].rank().corr(g["y"].rank()))
    return pd.Series(out, name="ic", dtype=np.float64)


def summarize_ic(signal: pd.Series, target: pd.Series, min_obs: int = 20) -> ICResult:
    """Daily-IC summary; the daily series sidesteps intraday label overlap."""
    ics = daily_ic(signal, target, min_obs=min_obs)
    n = len(ics)
    if n < 2:
        msg = f"need at least 2 valid days, got {n}"
        raise ValueError(msg)
    mean, std = float(ics.mean()), float(ics.std(ddof=1))
    return ICResult(
        ic_mean=mean,
        ic_t=mean / std * np.sqrt(n) if std > 0 else float("nan"),
        icir_annual=mean / std * np.sqrt(252) if std > 0 else float("nan"),
        hit_rate=float((ics > 0).mean()),
        n_days=n,
        n_obs=int(pd.concat([signal, target], axis=1).dropna().shape[0]),
    )


def _require_utc(index: pd.Index) -> None:
    if not isinstance(index, pd.DatetimeIndex) or index.tz is None or str(index.tz) != "UTC":
        msg = "index must be a tz-aware UTC DatetimeIndex"
        raise TypeError(msg)
