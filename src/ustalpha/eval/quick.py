"""Quick plausibility tests on the 1-minute panel: event paths and conditional forward returns.

These are sanity checks for ideas, not validation: the 2025-08..2026-11 panel has been seen by
earlier research (its holdout is consumed), so a pass only means "worth a pre-registered test on
new data". Returns are bps of price (``_pbps``) of the mid unless named ``net``.
Inputs use UTC timestamps. When requested, means are grouped by New York calendar date.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True, slots=True)
class MeanTest:
    """Mean of a sample with a t-stat (observations assumed independent, e.g. one per event/day)."""

    mean: float
    t: float
    n: int
    hit_rate: float


def mean_test(x: pd.Series) -> MeanTest:
    """Mean, t-stat and share of positive values of the non-NaN values of ``x``."""
    v = x.dropna().to_numpy(dtype=float)
    n = len(v)
    if n < 2:
        return MeanTest(float("nan"), float("nan"), n, float("nan"))
    sd = float(v.std(ddof=1))
    t = float(v.mean() / sd * np.sqrt(n)) if sd > 0 else float("nan")
    return MeanTest(float(v.mean()), t, n, float((v > 0).mean()))


def event_paths(
    mid: pd.Series, event_times: pd.Series | pd.DatetimeIndex, offsets_min: list[int]
) -> pd.DataFrame:
    """Mid-price path in bps of price relative to the bar at or just before the event.

    Args:
        mid: 1-minute mid prices for ONE contract, indexed by tz-aware UTC bar-end times
            (value at t is known at t).
        event_times: scheduled event times (UTC). The reference price is the mid at the last bar
            ending at or before the event time, so no post-event information enters it.
        offsets_min: minutes relative to the event (negative = before) at which to read the mid.

    Returns:
        One row per event (index = event time), one column per offset: 1e4 * (mid[t+k]/ref - 1).
        Missing bars give NaN; nothing is interpolated across session breaks.
    """
    idx = mid.index
    if not isinstance(idx, pd.DatetimeIndex) or idx.tz is None or str(idx.tz) != "UTC":
        msg = "mid must have a tz-aware UTC index"
        raise TypeError(msg)
    s = mid.sort_index()
    times = pd.DatetimeIndex(s.index)
    rows = {}
    for ev in pd.DatetimeIndex(event_times):
        pos = int(times.searchsorted(ev, side="right")) - 1
        if pos < 0 or times[pos] < ev - pd.Timedelta(minutes=2):
            continue
        ref = float(s.iloc[pos])
        row = {}
        for k in offsets_min:
            t = ev + pd.Timedelta(minutes=k)
            row[k] = 1e4 * (float(s[t]) / ref - 1) if t in s.index else np.nan
        rows[ev] = row
    return pd.DataFrame.from_dict(rows, orient="index", columns=offsets_min)


def conditional_returns(
    signal: pd.Series, fwd: pd.Series, n_bins: int = 5, by_day: bool = True
) -> pd.DataFrame:
    """Forward return by signal quantile, with day-clustered t-stats.

    Args:
        signal: values at t (UTC index), using data <= t only.
        fwd: forward return starting after t (aligned on the same index), e.g. ``fwd_mid_15m_bps``.
        n_bins: number of quantile bins (cut on the pooled sample: a description, not a strategy).
        by_day: average within NY day first so overlapping labels do not inflate t.

    Returns:
        One row per bin: mean, t, n (days or obs), hit_rate.
    """
    df = pd.DataFrame({"s": signal, "y": fwd}).dropna()
    df["bin"] = pd.qcut(df["s"].rank(method="first"), n_bins, labels=False) + 1
    out = {}
    for b, g in df.groupby("bin"):
        assert isinstance(b, (int, np.integer))
        if by_day:
            day = pd.DatetimeIndex(g.index).tz_convert("America/New_York").date
            x = g.groupby(day)["y"].mean()
        else:
            x = g["y"]
        out[int(b)] = mean_test(x)
    return pd.DataFrame({b: asdict(m) for b, m in out.items()}).T.rename_axis("bin")
