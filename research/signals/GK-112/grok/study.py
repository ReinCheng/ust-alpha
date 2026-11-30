"""GK-112 post-release first-minute reversal, round 2.

Recomputes the pre-registered reversal and one continuation proposal from the study
extract via ``ustalpha.studies.gk112``. Decision time is 08:31:00 America/New_York
plus delta. The signal uses only trades timestamped strictly before 08:31:00.

Round-2 conventions (review_r1.md section 3): exit is the last 1-second bar that
starts strictly before the deadline; the scale restarts after the holdout gap and
uses a half-tick floor when the trailing median is zero; costs are one quoted
spread in ticks plus USD 2.50, converted at each event's own entry price with that
date's ``min_price_increment``; headline means include flat signals; volatility
terciles use development-fixed cuts.

Run:

    .venv/bin/python research/signals/GK-112/grok/study.py
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import time
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

_MPL_DIR = Path(__file__).resolve().parent / "_mplconfig"
_MPL_DIR.mkdir(parents=True, exist_ok=True)
os.environ["MPLCONFIGDIR"] = str(_MPL_DIR)

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import statsmodels.api as sm  # noqa: E402
from scipy import stats  # noqa: E402

from ustalpha.studies import gk112  # noqa: E402

OUT_DIR = Path(__file__).resolve().parent
FIGURE_DIR = OUT_DIR / "figures"

ROOTS: tuple[str, ...] = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
PRIMARY_ROOT = "ZN"
DELTAS_S: tuple[int, ...] = (1, 5, 60)
HORIZONS_MIN: tuple[int, ...] = (5, 15, 30)
THRESHOLDS: tuple[float, ...] = (0.5, 1.0, 2.0)
SCALE_EVENTS = 24
Z_CLIP = 5.0
FEE_RT_USD = 2.50
PRE_MINUTES = 5
POST_MINUTES = 41
HOLM_ALPHA = 0.05
NW_LAG = 1
SHUFFLE_SEED = 112
HOLDOUT_START = date(2024, 1, 1)
HOLDOUT_END = date(2025, 7, 31)
MDP2_END = date(2015, 11, 20)
PLACEBO_MINUTE_SLOTS = 120
N_REGISTERED = 216

# Continuation search, fixed before any continuation P&L is read.
# 2 forms x 2 delays x 3 holds = 12. Selection uses development Sharpe only.
CONT_FORMS: tuple[tuple[str, float | None], ...] = (("continuous", None), ("threshold", 1.0))
CONT_DELTAS_S: tuple[int, ...] = (1, 5)
CONT_HOLDS_MIN: tuple[int, ...] = (1, 2, 3)
LATE_ENTRY_DELTA_S = 180
LONG_HOLDS_MIN: tuple[int, ...] = (15, 30)

WINDOWS: dict[str, tuple[date, date]] = {
    "development": (date(2010, 6, 7), date(2019, 12, 31)),
    "validation": (date(2020, 1, 1), date(2023, 12, 31)),
    "seen": (date(2025, 8, 1), date(2026, 11, 20)),
}
WINDOW_ORDER: tuple[str, ...] = ("development", "validation", "seen")

# Face value / 100. The brief fixes ZT at $200,000 and the others at $100,000.
POINT_VALUE_USD: dict[str, float] = {
    "ZT": 2000.0,
    "ZF": 1000.0,
    "ZN": 1000.0,
    "TN": 1000.0,
    "ZB": 1000.0,
    "UB": 1000.0,
}
MOD_DURATION: dict[str, float] = {
    "ZT": 1.9,
    "ZF": 4.1,
    "ZN": 6.3,
    "TN": 8.4,
    "ZB": 13.5,
    "UB": 18.5,
}

PRIMARY_LEGS: tuple[tuple[int, int], ...] = tuple(
    (delta, horizon) for delta in DELTAS_S for horizon in HORIZONS_MIN
)
CONTINUATION_LEGS: tuple[tuple[int, int], ...] = tuple(
    (delta, horizon) for delta in (*CONT_DELTAS_S, LATE_ENTRY_DELTA_S) for horizon in CONT_HOLDS_MIN
)
ALL_LEGS: tuple[tuple[int, int], ...] = PRIMARY_LEGS + CONTINUATION_LEGS

METRIC_KEYS: tuple[str, ...] = (
    "n_events",
    "mean_net_pbps",
    "median_net_pbps",
    "nw_t",
    "hit_rate",
    "sharpe_ann",
    "ic_spearman",
    "ic_nw_t",
    "slope_fwd_on_r1",
    "mean_gross_pbps",
    "cost_pbps_roundtrip",
)


@dataclass(frozen=True)
class RootSpread:
    """Quoted-spread width in ticks for one root. Not yet a price-bps cost.

    The tick width is the median of (ask - bid) / ``min_price_increment`` on the
    2025-11-28 onward release-morning sample. Conversion to price bps happens per
    event, at that event's entry price and that date's tick.
    """

    root: str
    quoted_spread_ticks: float
    n_quotes: int
    n_nonpositive: int
    sample_median_mid: float


@dataclass(frozen=True)
class QualityRules:
    """Dates dropped by ``quality.csv``.

    ``exclude`` removes the session. ``separate`` is a different contract that must
    not be spliced onto the later root (TN before the Ultra 10-year).
    """

    exclude: dict[str, set[date]]
    separate: dict[str, set[date]]


def as_date(value: Any) -> date:
    """Coerce a date-like value to ``datetime.date``."""
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    ts = pd.Timestamp(value)
    if ts.tzinfo is not None:
        ts = ts.tz_convert("America/New_York")
    return ts.date()


def window_of(day: date) -> str | None:
    """Declared sample window containing ``day``, or None outside the three windows."""
    for name, (start, end) in WINDOWS.items():
        if start <= day <= end:
            return name
    return None


def span_years(days: list[date]) -> float:
    """Calendar span of ``days`` in years, the Sharpe frequency denominator.

    A one-event slice returns one month so the annualised figure stays finite.
    """
    if len(days) < 2:
        return 1.0 / 12.0
    span_days = (max(days) - min(days)).days + 1
    return max(span_days / 365.25, 1.0 / 12.0)


def ny_clock_utc(days: list[date], hour: int, minute: int) -> pd.Series:
    """UTC timestamps of a New York clock time on each session date (DST-safe)."""
    local = pd.DatetimeIndex(days).tz_localize("America/New_York")
    local = local + pd.Timedelta(hours=hour, minutes=minute)
    return pd.Series(local.tz_convert("UTC"))


def placebo_offset_minutes(session_date: date) -> int:
    """Deterministic minute offset in ``[0, 120)`` after 09:30 ET."""
    digest = hashlib.sha256(f"GK-112|{session_date.isoformat()}".encode()).digest()
    return int.from_bytes(digest[:4], "big") % PLACEBO_MINUTE_SLOTS


def jsonable(value: Any) -> Any:
    """Recursively convert numpy and dates to JSON-safe objects. Non-finite floats become null."""
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    return _json_scalar(value)


def _json_scalar(value: Any) -> Any:
    """Encode one non-container value. Raises ``TypeError`` on an unknown type."""
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        out = float(value)
        return None if not np.isfinite(out) else out
    if isinstance(value, (date, datetime, pd.Timestamp)):
        return pd.Timestamp(value).isoformat()
    if value is None or isinstance(value, str):
        return value
    msg = f"cannot encode {type(value).__name__}"
    raise TypeError(msg)


def nw_mean_test(values: np.ndarray, lag: int = NW_LAG) -> tuple[float, float]:
    """Newey-West t-stat and two-sided p-value of the mean (Bartlett, ``lag``).

    The standard error is the HAC intercept standard error from OLS on a constant.
    Returns ``(nan, nan)`` when the series is shorter than 5 points or has zero variance.
    """
    clean = np.asarray(values, dtype=np.float64)
    clean = clean[np.isfinite(clean)]
    n = int(clean.size)
    if n < 5 or float(np.std(clean, ddof=1)) == 0.0:
        return float("nan"), float("nan")
    try:
        fitted = sm.OLS(clean, np.ones(n)).fit(cov_type="HAC", cov_kwds={"maxlags": lag})
    except (ValueError, np.linalg.LinAlgError):
        return float("nan"), float("nan")
    t_stat = float(fitted.tvalues[0])
    p_value = float(fitted.pvalues[0])
    if not np.isfinite(t_stat) or not np.isfinite(p_value):
        return float("nan"), float("nan")
    return t_stat, p_value


def spearman_nw(signal: np.ndarray, forward: np.ndarray) -> tuple[float, float]:
    """Spearman rank correlation and Newey-West t of the rank-on-rank slope.

    The t-stat is the HAC (lag 1) t of the slope in an OLS of the midrank of
    ``forward`` on a constant and the midrank of ``signal``. Ties use average ranks.
    """
    sig = np.asarray(signal, dtype=np.float64)
    fwd = np.asarray(forward, dtype=np.float64)
    ok = np.isfinite(sig) & np.isfinite(fwd)
    sig, fwd = sig[ok], fwd[ok]
    if sig.size < 8 or np.unique(sig).size < 2 or np.unique(fwd).size < 2:
        return float("nan"), float("nan")
    rho = float(stats.spearmanr(sig, fwd).statistic)
    rank_s = pd.Series(sig).rank(method="average").to_numpy(dtype=np.float64)
    rank_f = pd.Series(fwd).rank(method="average").to_numpy(dtype=np.float64)
    design = np.column_stack([np.ones(sig.size), rank_s])
    try:
        fitted = sm.OLS(rank_f, design).fit(cov_type="HAC", cov_kwds={"maxlags": NW_LAG})
    except (ValueError, np.linalg.LinAlgError):
        return rho, float("nan")
    t_stat = float(fitted.tvalues[1])
    return rho, t_stat if np.isfinite(t_stat) else float("nan")


def ols_slope(y: np.ndarray, x: np.ndarray) -> float:
    """OLS slope of ``y`` on ``x`` with an intercept. Units follow the inputs."""
    yy = np.asarray(y, dtype=np.float64)
    xx = np.asarray(x, dtype=np.float64)
    ok = np.isfinite(yy) & np.isfinite(xx)
    yy, xx = yy[ok], xx[ok]
    if yy.size < 5:
        return float("nan")
    xx = xx - xx.mean()
    denom = float(np.dot(xx, xx))
    if denom <= 0.0:
        return float("nan")
    return float(np.dot(xx, yy - yy.mean()) / denom)


def _mean_or_none(values: np.ndarray) -> float | None:
    """Mean of a finite array, or None when it is empty."""
    if values.size == 0 or not np.isfinite(values).any():
        return None
    return float(np.mean(values))


def empty_metrics() -> dict[str, Any]:
    """Metric dict with a zero event count."""
    out: dict[str, Any] = {key: None for key in METRIC_KEYS}
    out["n_events"] = 0
    out["n_trades"] = 0
    out["mean_net_pbps_per_trade"] = None
    out["median_net_pbps_per_trade"] = None
    out["mean_gross_pbps_per_trade"] = None
    out["hit_rate_per_trade"] = None
    out["gross_nw_t"] = None
    return out


def summarize(  # noqa: PLR0917
    net_pbps: np.ndarray,
    gross_pbps: np.ndarray,
    ic_signal: np.ndarray,
    forward_pbps: np.ndarray,
    r1_pbps: np.ndarray,
    days: list[date],
    position: np.ndarray,
    unit_cost_pbps: np.ndarray,
) -> dict[str, Any]:
    """Headline statistics for one variant on one set of eligible events.

    Eligible events include flats (position 0, net 0). ``mean_net_pbps`` is the
    per-event mean. ``mean_net_pbps_per_trade`` drops the flats. ``ic_signal`` is
    ``-z_1`` for the reversal and ``+z_1`` for the continuation, not the thresholded
    position. ``cost_pbps_roundtrip`` is the mean unit cost (price bps per |s| = 1)
    across eligible events, converted at each event's own entry price.

    Sharpe is ``mean/sd * sqrt(events per year)`` with events per year equal to the
    count divided by the calendar span of ``days``.
    """
    net = np.asarray(net_pbps, dtype=np.float64)
    if net.size == 0:
        return empty_metrics()
    gross = np.asarray(gross_pbps, dtype=np.float64)
    pos = np.asarray(position, dtype=np.float64)
    cost = np.asarray(unit_cost_pbps, dtype=np.float64)
    n = int(net.size)
    mean = float(net.mean())
    sd = float(net.std(ddof=1)) if n > 1 else float("nan")
    years = span_years(days)
    sharpe = mean / sd * np.sqrt(n / years) if np.isfinite(sd) and sd > 0.0 else float("nan")
    t_stat, _p = nw_mean_test(net)
    gross_t, _gross_p = nw_mean_test(gross)
    rho, ic_t = spearman_nw(np.asarray(ic_signal, dtype=np.float64), np.asarray(forward_pbps))
    slope = ols_slope(
        np.asarray(forward_pbps, dtype=np.float64), np.asarray(r1_pbps, dtype=np.float64)
    )
    traded = np.isfinite(pos) & (np.abs(pos) > 0.0)
    trade_net = net[traded]
    trade_gross = gross[traded]
    return {
        "n_events": n,
        "mean_net_pbps": mean,
        "median_net_pbps": float(np.median(net)),
        "nw_t": t_stat,
        "hit_rate": float(np.mean(net > 0.0)),
        "sharpe_ann": float(sharpe) if np.isfinite(sharpe) else None,
        "ic_spearman": rho,
        "ic_nw_t": ic_t,
        "slope_fwd_on_r1": slope,
        "mean_gross_pbps": float(gross.mean()),
        "cost_pbps_roundtrip": float(np.nanmean(cost)),
        "n_trades": int(traded.sum()),
        "mean_net_pbps_per_trade": _mean_or_none(trade_net),
        "median_net_pbps_per_trade": float(np.median(trade_net)) if trade_net.size else None,
        "mean_gross_pbps_per_trade": _mean_or_none(trade_gross),
        "hit_rate_per_trade": float(np.mean(trade_net > 0.0)) if trade_net.size else None,
        "gross_nw_t": gross_t,
        "mean_cost_paid_pbps": float(np.mean(np.abs(pos) * cost)),
    }


def extra_stats(net_pbps: np.ndarray) -> dict[str, float | None]:
    """Worst decile, skew and Pearson kurtosis of net P&L. Not a searched variant."""
    net = np.asarray(net_pbps, dtype=np.float64)
    net = net[np.isfinite(net)]
    if net.size < 10:
        return {"worst_decile_net_pbps": None, "skew": None, "kurtosis": None, "min_net_pbps": None}
    cutoff = float(np.quantile(net, 0.1))
    worst = net[net <= cutoff]
    return {
        "worst_decile_net_pbps": float(worst.mean()) if worst.size else None,
        "skew": float(stats.skew(net, bias=False)),
        "kurtosis": float(stats.kurtosis(net, fisher=False, bias=False)),
        "min_net_pbps": float(net.min()),
    }


def holm_adjust(p_values: np.ndarray) -> np.ndarray:
    """Holm step-down adjusted p-values. Non-finite inputs are treated as 1."""
    raw = np.asarray(p_values, dtype=np.float64)
    safe = np.where(np.isfinite(raw), raw, 1.0)
    safe = np.clip(safe, 0.0, 1.0)
    m = int(safe.size)
    order = np.argsort(safe, kind="mergesort")
    adjusted = np.empty(m, dtype=np.float64)
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, (m - rank) * float(safe[idx]))
        adjusted[idx] = min(1.0, running)
    return adjusted


def deflated_sharpe(
    per_event_sr: float,
    n_obs: int,
    n_trials: int,
    skew: float,
    kurtosis: float,
) -> dict[str, float | None]:
    """Bailey and Lopez de Prado (2014) deflated Sharpe probability.

    ``per_event_sr`` is mean/sd of per-event net P&L, not the annualised Sharpe.
    ``kurtosis`` is Pearson (normal = 3). ``n_trials`` is the size of the family the
    variant was selected from. Returns nulls when the standard-error term is not positive.
    """
    if n_obs < 10 or n_trials < 2 or not np.isfinite(per_event_sr):
        return {"sr_per_event": per_event_sr, "sr0": None, "dsr": None, "n_trials": n_trials}
    gamma = 0.5772156649015329
    z1 = float(stats.norm.ppf(1.0 - 1.0 / n_trials))
    z2 = float(stats.norm.ppf(1.0 - 1.0 / (n_trials * np.e)))
    sr0 = float(np.sqrt(1.0 / (n_obs - 1)) * ((1.0 - gamma) * z1 + gamma * z2))
    inside = 1.0 - skew * per_event_sr + ((kurtosis - 1.0) / 4.0) * per_event_sr**2
    if inside <= 0.0:
        return {"sr_per_event": per_event_sr, "sr0": sr0, "dsr": None, "n_trials": n_trials}
    z = (per_event_sr - sr0) * np.sqrt(n_obs - 1) / np.sqrt(inside)
    return {
        "sr_per_event": per_event_sr,
        "sr0": sr0,
        "dsr": float(stats.norm.cdf(z)),
        "n_trials": n_trials,
    }


def signal_from_z(
    z1: np.ndarray,
    form: str,
    k: float | None,
    *,
    reversal: bool,
) -> np.ndarray:
    """Position. Reversal is ``-z`` (or ``-sign``). Continuation is the negation.

    Threshold forms are flat when ``|z| < k``. A flat is a zero position, not a
    missing event.
    """
    z = np.asarray(z1, dtype=np.float64)
    if form == "continuous":
        raw = -z
    else:
        if k is None:
            msg = "threshold signal requires k"
            raise ValueError(msg)
        positioned = np.abs(z) >= k
        raw = -np.sign(z) * positioned.astype(np.float64)
    return raw if reversal else -raw


def unit_cost_pbps(
    price: np.ndarray,
    tick_points: np.ndarray,
    spread_ticks: float,
    point_value_usd: float,
    spread_mult: float,
) -> np.ndarray:
    """Round-trip cost in price bps at each event's own price.

    Dollar spread is ``spread_mult * spread_ticks * tick_points * point_value``.
    ``spread_mult`` is 1 for the base model (one full quoted spread) and 1.5 for the
    G4 stress (that spread plus half a spread of slippage). The fee is USD 2.50 and
    does not scale with the stress. Missing prices or ticks stay missing.
    """
    px = np.asarray(price, dtype=np.float64)
    tick = np.asarray(tick_points, dtype=np.float64)
    spread_px = spread_mult * spread_ticks * tick
    fee_px = FEE_RT_USD / point_value_usd
    with np.errstate(divide="ignore", invalid="ignore"):
        out = 1e4 * (spread_px + fee_px) / px
    bad = ~(np.isfinite(px) & (px > 0.0) & np.isfinite(tick) & (tick > 0.0))
    out = np.where(bad, np.nan, out)
    return out


def apply_zero_scale_floor(
    sigma_pbps: np.ndarray,
    price: np.ndarray,
    tick_points: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Replace an exact-zero trailing median with half a tick, in price bps.

    Half a tick at ``price`` is ``1e4 * (0.5 * tick) / price``. The floor applies
    only where the median was computed and is zero. Burn-in (NaN scale) is unchanged.
    Returns the floored scale and a boolean mask of the rows that were floored.
    """
    sigma = np.array(np.asarray(sigma_pbps, dtype=np.float64), copy=True)
    px = np.asarray(price, dtype=np.float64)
    tick = np.asarray(tick_points, dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        half = 1e4 * (0.5 * tick) / px
    zero = np.isfinite(sigma) & (sigma <= 0.0)
    can = zero & np.isfinite(half) & (half > 0.0)
    sigma[can] = half[can]
    return sigma, can


def leg_prices(bars: pd.DataFrame, decision_s: float, exit_s: float) -> pd.DataFrame:
    """First open and last close in ``[decision_s, exit_s)`` seconds after the anchor.

    ``bars`` must be sorted by ``(key, ts)`` and carry ``dt_s``. A key with no bar in
    the interval is absent, so a fill that arrives at or after the exit is not used.
    Exit is the close of the last bar whose start is strictly before the deadline.
    """
    mask = (bars["dt_s"] >= decision_s) & (bars["dt_s"] < exit_s)
    sub = bars.loc[mask, ["key", "open", "close", "ts"]]
    if sub.empty:
        return pd.DataFrame(columns=["key", "pin", "pout", "pin_ts", "pout_ts"])
    grouped = sub.groupby("key", sort=False)
    first = grouped.head(1)
    last = grouped.tail(1)
    out = first[["key", "open", "ts"]].rename(columns={"open": "pin", "ts": "pin_ts"})
    tail = last[["key", "close", "ts"]].rename(columns={"close": "pout", "ts": "pout_ts"})
    return out.merge(tail, on="key", how="inner")


def reduce_prices(bars: pd.DataFrame, anchors: pd.DataFrame) -> pd.DataFrame:
    """Collapse 1-second bars to pre-release, first-minute and entry/exit prices.

    Args:
        bars: columns ``key, ts, open, close, instrument_id, symbol``, sorted by
            ``(key, ts)``. ``ts`` is the second's start (UTC). Trades in that second
            are in ``[ts, ts+1s)``.
        anchors: columns ``key`` and ``anchor_utc`` (UTC). The anchor is the clock
            being studied (08:30 ET on the real events).

    Returns:
        One row per anchor key. ``p_minus`` is the last close in ``[anchor-5min, anchor)``.
        ``p1`` is the last close in ``[anchor, anchor+60s)``. For each (delta, horizon)
        leg, ``pin`` is the open of the first bar at or after ``anchor+60s+delta`` and
        strictly before the exit, and ``pout`` is the last close strictly before the exit.
    """
    work = bars.merge(anchors[["key", "anchor_utc"]], on="key", how="inner")
    work = work.sort_values(["key", "ts"], kind="mergesort")
    work["dt_s"] = (work["ts"] - work["anchor_utc"]).dt.total_seconds()
    keys = anchors[["key"]].drop_duplicates()

    pre = (work["dt_s"] >= -PRE_MINUTES * 60) & (work["dt_s"] < 0.0)
    first = (work["dt_s"] >= 0.0) & (work["dt_s"] < 60.0)
    pre_trade = (work["dt_s"] >= -60.0) & (work["dt_s"] < 0.0)
    p_minus = work.loc[pre].groupby("key", sort=False)["close"].last()
    p1 = work.loc[first].groupby("key", sort=False)["close"].last()
    has_pre = work.loc[pre_trade].groupby("key", sort=False).size().gt(0)
    n_inst = work.groupby("key", sort=False)["instrument_id"].nunique()
    pre_last = work.loc[pre].groupby("key", sort=False).tail(1)
    pre_id = pre_last[["key", "instrument_id", "symbol"]].rename(
        columns={"instrument_id": "pre_instrument_id", "symbol": "pre_symbol"}
    )
    out = keys.merge(p_minus.rename("p_minus"), on="key", how="left")
    out = out.merge(p1.rename("p1"), on="key", how="left")
    out = out.merge(has_pre.rename("has_pre_trade"), on="key", how="left")
    out = out.merge(n_inst.rename("n_instruments"), on="key", how="left")
    out = out.merge(pre_id, on="key", how="left")
    out["has_pre_trade"] = out["has_pre_trade"].eq(True)
    out["n_instruments"] = out["n_instruments"].fillna(0).astype(int)

    for delta, horizon in ALL_LEGS:
        decision_s = 60.0 + float(delta)
        exit_s = decision_s + float(horizon) * 60.0
        legs = leg_prices(work, decision_s, exit_s).rename(
            columns={
                "pin": f"pin_d{delta}_h{horizon}",
                "pout": f"pout_d{delta}_h{horizon}",
                "pin_ts": f"pin_ts_d{delta}_h{horizon}",
            }
        )
        keep = [
            "key",
            f"pin_d{delta}_h{horizon}",
            f"pout_d{delta}_h{horizon}",
            f"pin_ts_d{delta}_h{horizon}",
        ]
        out = out.merge(legs[keep], on="key", how="left")
    return out


def attach_scale(panel: pd.DataFrame) -> pd.DataFrame:
    """Causal ``z_1`` from the previous 24 events in E, with the round-2 floor.

    E is the rows with a finite first-minute move. The first 24 events are burn-in.
    A 24-event window that reaches across the missing holdout is left undefined, so
    the scale restarts on the post-gap sample. Where the trailing median is exactly
    zero, the denominator becomes half a tick in price bps at ``p_minus`` (known
    before the decision). Does not modify ``panel``.
    """
    out = panel.copy()
    in_e = out["in_e"].to_numpy()
    r1 = out["r1_pbps"].to_numpy(dtype=np.float64)
    sigma = np.full(len(out), np.nan)
    incomplete = np.zeros(len(out), dtype=bool)
    idx = np.flatnonzero(in_e)
    if idx.size:
        abs_r = np.abs(r1[idx])
        dates = [as_date(v) for v in out["session_date"].iloc[idx]]
        rolled = pd.Series(abs_r).shift(1).rolling(SCALE_EVENTS, min_periods=SCALE_EVENTS).median()
        sigma_e = np.array(rolled.to_numpy(dtype=np.float64), copy=True)
        for i in range(SCALE_EVENTS, len(dates)):
            if dates[i] > HOLDOUT_END and dates[i - SCALE_EVENTS] < HOLDOUT_START:
                sigma_e[i] = np.nan
                incomplete[idx[i]] = True
        sigma[idx] = sigma_e
    floored_sigma, floored = apply_zero_scale_floor(
        sigma,
        out["p_minus"].to_numpy(dtype=np.float64),
        out["tick_points"].to_numpy(dtype=np.float64),
    )
    out["sigma_pbps"] = floored_sigma
    out["scale_incomplete"] = incomplete
    out["scale_floored"] = floored
    with np.errstate(divide="ignore", invalid="ignore"):
        z = r1 / floored_sigma
    z = np.where(np.isfinite(floored_sigma) & (floored_sigma > 0.0), z, np.nan)
    out["z1"] = np.clip(z, -Z_CLIP, Z_CLIP)
    out["burn_in"] = out["in_e"] & ~np.isfinite(out["z1"].to_numpy(dtype=np.float64))
    return out


def forward_pbps(pin: np.ndarray, pout: np.ndarray) -> np.ndarray:
    """Price return in bps from entry to exit. Missing legs stay missing."""
    pin_a = np.asarray(pin, dtype=np.float64)
    pout_a = np.asarray(pout, dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = 1e4 * (pout_a - pin_a) / pin_a
    bad = ~(np.isfinite(pin_a) & np.isfinite(pout_a) & (pin_a > 0.0) & (pout_a > 0.0))
    out = np.where(bad, np.nan, out)
    return out


def pnl_arrays(
    z1: np.ndarray,
    forward: np.ndarray,
    form: str,
    k: float | None,
    cost_pbps: np.ndarray,
    *,
    reversal: bool,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Net and gross price-bps P&L and the position. Cost scales with ``|s|``.

    A flat position has zero gross and zero cost. A missing forward return, scale
    or unit cost stays missing and is not an eligible event.
    """
    position = signal_from_z(z1, form, k, reversal=reversal)
    cost = np.asarray(cost_pbps, dtype=np.float64)
    gross = position * forward
    net = gross - np.abs(position) * cost
    missing = ~np.isfinite(forward) | ~np.isfinite(z1) | ~np.isfinite(cost)
    gross = np.where(missing, np.nan, gross)
    net = np.where(missing, np.nan, net)
    position = np.where(missing, np.nan, position)
    return net, gross, position


def _expand_dates(start: date, end: date) -> set[date]:
    """Inclusive calendar dates from ``start`` to ``end``."""
    days: set[date] = set()
    cursor = start
    while cursor <= end:
        days.add(cursor)
        cursor = date.fromordinal(cursor.toordinal() + 1)
    return days


def load_quality_rules() -> QualityRules:
    """``exclude`` and ``separate`` dates from the extract quality file."""
    quality = pd.read_csv(gk112.study_dir() / "quality.csv")
    exclude: dict[str, set[date]] = {}
    separate: dict[str, set[date]] = {}
    for row in quality.itertuples(index=False):
        action = str(row.action)
        if action not in {"exclude", "separate"}:
            continue
        target = exclude if action == "exclude" else separate
        root = str(row.root).strip()
        days = target.setdefault(root, set())
        days.update(_expand_dates(as_date(row.date_from), as_date(row.date_to)))
    return QualityRules(exclude=exclude, separate=separate)


def _ruled(day: date, root: str, table: dict[str, set[date]]) -> bool:
    """True when ``day`` is listed for ``root`` or for every root (``*``)."""
    if day in table.get("*", set()):
        return True
    return day in table.get(root, set())


def load_degraded_dates() -> set[date]:
    """UTC dates Databento marks as not ``available``."""
    cond = pd.read_parquet(gk112.study_dir() / "dataset_condition.parquet")
    bad = cond.loc[cond["condition"] != "available", "date"]
    return {as_date(v) for v in bad}


def load_roll_dates() -> dict[str, set[date]]:
    """Session dates on which the front contract changes, by root."""
    rolls = pd.read_parquet(gk112.study_dir() / "rolls.parquet")
    out: dict[str, set[date]] = {}
    for root in ROOTS:
        part = rolls.loc[(rolls["root"] == root) & (rolls["rolled"].eq(True)), "session_date"]
        out[root] = {as_date(v) for v in part}
    return out


def load_front_contracts() -> pd.DataFrame:
    """Front contract id, symbol and tick on each session, from rolls and instruments.

    Tick is ``min_price_increment`` of the ``(front_id, front_symbol)`` definition.
    That is the contract's tick on the sessions it was the volume front, which is
    how the ZT tick change shows up (1/128 through 2018-11-30, 1/256 from 2018-12-03).
    """
    rolls = pd.read_parquet(
        gk112.study_dir() / "rolls.parquet",
        columns=["root", "session_date", "front_id", "front_symbol"],
    )
    inst = pd.read_parquet(
        gk112.study_dir() / "instruments.parquet",
        columns=["instrument_id", "raw_symbol", "root", "min_price_increment"],
    )
    inst = inst.loc[inst["root"].isin(ROOTS)].drop_duplicates(
        ["instrument_id", "raw_symbol", "root"], keep="last"
    )
    merged = rolls.merge(
        inst,
        left_on=["front_id", "front_symbol", "root"],
        right_on=["instrument_id", "raw_symbol", "root"],
        how="left",
    )
    if int(merged["min_price_increment"].isna().sum()) > 0:
        msg = "front contract missing min_price_increment"
        raise RuntimeError(msg)
    out = pd.DataFrame(
        {
            "root": merged["root"].astype(str),
            "session_date": merged["session_date"].map(as_date),
            "front_id": merged["front_id"].astype(np.int64),
            "front_symbol": merged["front_symbol"].astype(str),
            "tick_points": merged["min_price_increment"].astype(np.float64),
        }
    )
    return out.drop_duplicates(["root", "session_date"], keep="last")


def load_spread_widths() -> dict[str, RootSpread]:
    """Median quoted spread in ticks at 08:31-09:01 ET on release days, by root.

    The quote's own ``min_price_increment`` converts the price spread into ticks.
    The median tick width, not a 2025-26 price, is what gets applied to earlier years.
    """
    quotes = gk112.spreads()
    inst = pd.read_parquet(
        gk112.study_dir() / "instruments.parquet",
        columns=["instrument_id", "raw_symbol", "root", "min_price_increment"],
    )
    inst = inst.loc[inst["root"].isin(ROOTS)].drop_duplicates(
        ["instrument_id", "raw_symbol"], keep="last"
    )
    quotes = quotes.merge(
        inst,
        left_on=["instrument_id", "symbol"],
        right_on=["instrument_id", "raw_symbol"],
        how="left",
        suffixes=("", "_inst"),
    )
    if quotes["min_price_increment"].isna().any():
        missing = int(quotes["min_price_increment"].isna().sum())
        msg = f"{missing} spread quotes did not match an instrument tick"
        raise RuntimeError(msg)
    ny = quotes["ts"].dt.tz_convert("America/New_York")
    minute = ny.dt.hour * 60 + ny.dt.minute
    window = quotes.loc[(minute >= 8 * 60 + 31) & (minute < 9 * 60 + 1)].copy()
    window["spread_px"] = window["ask_px_00"] - window["bid_px_00"]
    window["mid_px"] = (window["ask_px_00"] + window["bid_px_00"]) / 2.0
    window["spread_ticks"] = window["spread_px"] / window["min_price_increment"]
    costs: dict[str, RootSpread] = {}
    for root in ROOTS:
        part = window.loc[window["root"] == root]
        positive = part.loc[part["spread_px"] > 0.0]
        if positive.empty:
            msg = f"no positive quotes for {root}"
            raise RuntimeError(msg)
        width = float(positive["spread_ticks"].median())
        if not np.isfinite(width) or width <= 0.0:
            msg = f"non-positive spread width for {root}"
            raise RuntimeError(msg)
        costs[root] = RootSpread(
            root=root,
            quoted_spread_ticks=width,
            n_quotes=len(positive),
            n_nonpositive=int((part["spread_px"] <= 0.0).sum()),
            sample_median_mid=float(positive["mid_px"].median()),
        )
    return costs


def load_trading_days(root: str) -> set[date]:
    """Session dates present in the roll calendar for ``root``."""
    rolls = pd.read_parquet(gk112.study_dir() / "rolls.parquet")
    part = rolls.loc[rolls["root"] == root, "session_date"]
    return {as_date(v) for v in part}


def prepare_events() -> pd.DataFrame:
    """Release calendar sorted by time. One row per morning. Clock is 08:30 ET."""
    events = gk112.events().copy()
    events["session_date"] = events["session_date"].map(as_date)
    events["anchor_utc"] = events["time_utc"].dt.tz_convert("UTC")
    ny = events["anchor_utc"].dt.tz_convert("America/New_York")
    clocks = sorted(ny.dt.strftime("%H:%M:%S").unique())
    if clocks != ["08:30:00"]:
        msg = f"expected every release at 08:30:00 ET, got {clocks}"
        raise RuntimeError(msg)
    if events["session_date"].duplicated().any():
        msg = "more than one release row on a session date"
        raise RuntimeError(msg)
    holdout = [d for d in events["session_date"] if HOLDOUT_START <= d <= HOLDOUT_END]
    if holdout:
        msg = f"holdout rows are present: {holdout[:3]}"
        raise RuntimeError(msg)
    events["key"] = events["session_date"].map(lambda d: d.isoformat())
    events["window"] = events["session_date"].map(window_of)
    return events.sort_values("anchor_utc", kind="mergesort").reset_index(drop=True)


def pull_bars(root: str, anchors: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """1-second bars in ``[anchor-5min, anchor+41min)`` for every anchor.

    Returns the duplicate-timestamp count that was dropped.
    """
    windows = pd.DataFrame(
        {
            "key": anchors["key"].astype(str),
            "start": anchors["anchor_utc"] - pd.Timedelta(minutes=PRE_MINUTES),
            "end": anchors["anchor_utc"] + pd.Timedelta(minutes=POST_MINUTES),
        }
    )
    bars = gk112.bars_1s_windows(root, windows)
    if bars.empty:
        return bars, 0
    n_dup = int(bars.duplicated(["key", "ts"]).sum())
    bars = bars.drop_duplicates(["key", "ts"], keep="last")
    bars = bars.loc[(bars["close"] > 0.0) & (bars["open"] > 0.0)].copy()
    return bars.sort_values(["key", "ts"], kind="mergesort"), n_dup


def build_price_panel(root: str, anchors: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Price legs for ``anchors``. Rows stay aligned to every anchor, including failures."""
    bars, n_dup = pull_bars(root, anchors)
    empty_cols = {
        "p_minus": np.nan,
        "p1": np.nan,
        "has_pre_trade": False,
        "n_instruments": 0,
        "pre_instrument_id": np.nan,
        "pre_symbol": None,
    }
    if bars.empty:
        reduced = pd.DataFrame({"key": anchors["key"].astype(str)})
        for col, value in empty_cols.items():
            reduced[col] = value
        return reduced, n_dup
    reduced = reduce_prices(bars, anchors.assign(key=anchors["key"].astype(str)))
    return reduced, n_dup


def mark_event_set(panel: pd.DataFrame) -> pd.DataFrame:
    """Add ``r1_pbps`` and ``in_e``.

    E requires a trade in the minute before the anchor, one instrument, and both prices.
    """
    out = panel.copy()
    out["r1_pbps"] = forward_pbps(out["p_minus"].to_numpy(), out["p1"].to_numpy())
    out["in_e"] = (
        out["has_pre_trade"].eq(True)
        & out["n_instruments"].eq(1)
        & np.isfinite(out["r1_pbps"].to_numpy(dtype=np.float64))
    )
    return out


def calendar_exclude(
    day: date, root: str, degraded: set[date], quality: QualityRules, rolls: set[date]
) -> str:
    """First matching exclusion reason, or an empty string if the day stays eligible."""
    if _ruled(day, root, quality.exclude):
        return "quality_exclude"
    if day in degraded:
        return "degraded"
    if day in rolls:
        return "roll_session"
    if _ruled(day, root, quality.separate):
        return "separate_contract"
    return ""


def _attach_ticks(panel: pd.DataFrame, root: str, fronts: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Add ``tick_points`` from the roll front. Return the panel and the mismatch count.

    A mismatch is an in-E row whose pre-release ``instrument_id`` is not the roll front.
    The tick still comes from the roll front, which is the contract the extract joined.
    """
    part = fronts.loc[fronts["root"] == root, ["session_date", "front_id", "tick_points"]]
    out = panel.merge(part, on="session_date", how="left")
    pre = out["pre_instrument_id"]
    comparable = (
        out["in_e"].to_numpy() & pre.notna().to_numpy() & out["front_id"].notna().to_numpy()
    )
    mismatch = comparable & (
        pre.to_numpy(dtype=np.float64) != out["front_id"].to_numpy(dtype=np.float64)
    )
    return out, int(np.sum(mismatch))


def assemble_root_events(  # noqa: PLR0917
    root: str,
    events: pd.DataFrame,
    degraded: set[date],
    quality: QualityRules,
    roll_dates: set[date],
    fronts: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, int], int]:
    """Release-day panel for one root with the causal scale attached."""
    reasons = [
        calendar_exclude(day, root, degraded, quality, roll_dates) for day in events["session_date"]
    ]
    meta = events[["key", "session_date", "anchor_utc", "kinds", "window"]].copy()
    meta["calendar_exclude"] = reasons
    eligible = meta.loc[meta["calendar_exclude"] == ""].copy()
    reduced, n_dup = build_price_panel(root, eligible)
    panel = meta.merge(reduced, on="key", how="left")
    panel["has_pre_trade"] = panel["has_pre_trade"].eq(True)
    panel["n_instruments"] = panel["n_instruments"].fillna(0).astype(int)
    panel = mark_event_set(panel)
    panel.loc[panel["calendar_exclude"] != "", "in_e"] = False
    panel, n_mismatch = _attach_ticks(panel, root, fronts)
    panel = panel.sort_values("anchor_utc", kind="mergesort").reset_index(drop=True)
    panel = attach_scale(panel)
    r1_ok = np.isfinite(panel["r1_pbps"].to_numpy(dtype=np.float64))
    funnel = {
        "n_calendar": len(meta),
        "n_quality": int(sum(r == "quality_exclude" for r in reasons)),
        "n_degraded": int(sum(r == "degraded" for r in reasons)),
        "n_roll": int(sum(r == "roll_session" for r in reasons)),
        "n_separate_contract": int(sum(r == "separate_contract" for r in reasons)),
        "n_no_pre_trade": int((panel["calendar_exclude"].eq("") & ~panel["has_pre_trade"]).sum()),
        "n_no_first_minute": int(
            (panel["calendar_exclude"].eq("") & panel["has_pre_trade"] & ~r1_ok).sum()
        ),
        "n_multi_instrument": int((panel["n_instruments"] > 1).sum()),
        "n_in_e": int(panel["in_e"].sum()),
        "n_burn_in": int(panel["burn_in"].sum()),
        "n_scale_incomplete": int(panel["scale_incomplete"].sum()),
        "n_scale_floored": int(panel["scale_floored"].sum()),
        "n_tick_mismatch": n_mismatch,
        "n_missing_tick": int((panel["in_e"] & panel["tick_points"].isna()).sum()),
    }
    return panel, funnel, n_dup


def zn_volume(events: pd.DataFrame) -> tuple[pd.Series, dict[str, Any]]:
    """Trailing 20-session 1-minute vol for ZN, plus a spread-coverage note.

    Vol at a session uses only earlier sessions. Returns that cross a gap longer than
    one minute are dropped, so a session break is not a return.
    """
    bars = gk112.bars_1m(PRIMARY_ROOT)
    work = bars[["session_date", "ts", "close", "mean_spread_px"]].copy()
    work["session_date"] = work["session_date"].map(as_date)
    work = work.sort_values(["session_date", "ts"], kind="mergesort")
    dt = work.groupby("session_date", sort=False)["ts"].diff()
    ret = work.groupby("session_date", sort=False)["close"].pct_change()
    ok = dt.eq(pd.Timedelta(minutes=1)) & ret.notna()
    moments = pd.DataFrame(
        {
            "session_date": work.loc[ok, "session_date"].to_numpy(),
            "r": ret.loc[ok].to_numpy(dtype=np.float64),
        }
    )
    agg = moments.groupby("session_date", sort=True)["r"].agg(
        n="size", sx="sum", sx2=lambda s: float(np.square(s).sum())
    )
    agg = agg.sort_index()
    roll_n = agg["n"].shift(1).rolling(20, min_periods=20).sum()
    roll_sx = agg["sx"].shift(1).rolling(20, min_periods=20).sum()
    roll_sx2 = agg["sx2"].shift(1).rolling(20, min_periods=20).sum()
    var = (roll_sx2 - (roll_sx**2) / roll_n) / (roll_n - 1.0)
    vol = np.sqrt(var.where(var > 0.0))
    vol.name = "rv_1m"

    ny = work["ts"].dt.tz_convert("America/New_York")
    minute = ny.dt.hour * 60 + ny.dt.minute
    morning = work.loc[(minute >= 8 * 60 + 31) & (minute < 9 * 60 + 1)].copy()
    morning = morning.loc[morning["mean_spread_px"].notna() & (morning["mean_spread_px"] > 0.0)]
    diagnostic: dict[str, Any] = {
        "mean_spread_px_coverage_minutes": len(morning),
        "first_session_with_spread": (
            min(morning["session_date"]).isoformat() if not morning.empty else None
        ),
        "vol_sessions": int(vol.notna().sum()),
        "release_mornings_in_calendar": int(events["session_date"].nunique()),
    }
    return vol, diagnostic


def _days_of(panel: pd.DataFrame) -> list[date]:
    """Session dates aligned to ``panel`` rows."""
    return [as_date(v) for v in panel["session_date"]]


def leg_frame(  # noqa: PLR0917
    panel: pd.DataFrame,
    spread: RootSpread,
    form: str,
    k: float | None,
    delta: int,
    horizon: int,
    *,
    reversal: bool,
    spread_mult: float = 1.0,
) -> dict[str, np.ndarray]:
    """Event-level position, forward return, cost and P&L for one leg."""
    z = panel["z1"].to_numpy(dtype=np.float64)
    r1 = panel["r1_pbps"].to_numpy(dtype=np.float64)
    pin = panel[f"pin_d{delta}_h{horizon}"].to_numpy(dtype=np.float64)
    pout = panel[f"pout_d{delta}_h{horizon}"].to_numpy(dtype=np.float64)
    tick = panel["tick_points"].to_numpy(dtype=np.float64)
    forward = forward_pbps(pin, pout)
    unit = unit_cost_pbps(
        pin, tick, spread.quoted_spread_ticks, POINT_VALUE_USD[spread.root], spread_mult
    )
    net, gross, position = pnl_arrays(z, forward, form, k, unit, reversal=reversal)
    return {
        "z": z,
        "r1": r1,
        "pin": pin,
        "forward": forward,
        "unit": unit,
        "net": net,
        "gross": gross,
        "position": position,
    }


def metrics_from_leg(
    panel: pd.DataFrame, leg: dict[str, np.ndarray], mask: np.ndarray, *, reversal: bool
) -> dict[str, Any]:
    """Summarize ``leg`` on ``mask``. Rows with a non-finite net are not eligible."""
    use = mask & np.isfinite(leg["net"])
    days = [d for d, flag in zip(_days_of(panel), use, strict=True) if flag]
    ic = -leg["z"] if reversal else leg["z"]
    return summarize(
        leg["net"][use],
        leg["gross"][use],
        ic[use],
        leg["forward"][use],
        leg["r1"][use],
        days,
        leg["position"][use],
        leg["unit"][use],
    )


def tradable_mask(panel: pd.DataFrame) -> np.ndarray:
    """In E, scale defined, not in the 24-event burn-in and not an incomplete post-gap scale."""
    return panel["in_e"].to_numpy() & ~panel["burn_in"].to_numpy()


def metrics_for_spec(  # noqa: PLR0917
    panel: pd.DataFrame,
    mask: np.ndarray,
    spread: RootSpread,
    form: str,
    k: float | None,
    delta: int,
    horizon: int,
    *,
    reversal: bool,
) -> dict[str, Any]:
    """One variant on one row mask."""
    leg = leg_frame(panel, spread, form, k, delta, horizon, reversal=reversal)
    return metrics_from_leg(panel, leg, mask, reversal=reversal)


def window_metrics(  # noqa: PLR0917
    panel: pd.DataFrame,
    spread: RootSpread,
    form: str,
    k: float | None,
    delta: int,
    horizon: int,
    *,
    reversal: bool,
) -> tuple[dict[str, Any], dict[str, float]]:
    """Metric block and Newey-West p-value for each declared window."""
    base = tradable_mask(panel)
    leg = leg_frame(panel, spread, form, k, delta, horizon, reversal=reversal)
    blocks: dict[str, Any] = {}
    p_values: dict[str, float] = {}
    for name in WINDOW_ORDER:
        mask = base & panel["window"].eq(name).to_numpy()
        blocks[name] = metrics_from_leg(panel, leg, mask, reversal=reversal)
        use = mask & np.isfinite(leg["net"])
        _t, p_value = nw_mean_test(leg["net"][use])
        p_values[name] = p_value
    return blocks, p_values


def variant_record(  # noqa: PLR0917
    panel: pd.DataFrame,
    spread: RootSpread,
    form: str,
    k: float | None,
    delta: int,
    horizon: int,
) -> dict[str, Any]:
    """One cell of the pre-registered 216, reversal sign, with a block per window."""
    blocks, p_values = window_metrics(panel, spread, form, k, delta, horizon, reversal=True)
    return {
        "root": spread.root,
        "horizon_min": horizon,
        "delta_s": delta,
        "signal_form": form,
        "k": k,
        "exploratory": False,
        "family": "registered_reversal",
        "development": blocks["development"],
        "validation": blocks["validation"],
        "seen": blocks["seen"],
        "p_nw_development": p_values["development"],
        "p_nw_validation": p_values["validation"],
    }


def slice_table(events: pd.DataFrame, column: str) -> list[dict[str, Any]]:
    """Primary-spec metrics by a label column, split by window. Burn-in rows are already out."""
    rows: list[dict[str, Any]] = []
    tradable = events.loc[np.isfinite(events["net_pbps"].to_numpy(dtype=np.float64))].copy()
    for name in WINDOW_ORDER:
        part = tradable.loc[tradable["window"] == name]
        if part.empty:
            continue
        for label, chunk in part.groupby(column, dropna=False):
            days = [as_date(v) for v in chunk["session_date"]]
            block = summarize(
                chunk["net_pbps"].to_numpy(),
                chunk["gross_pbps"].to_numpy(),
                chunk["minus_z1"].to_numpy(),
                chunk["fwd_pbps"].to_numpy(),
                chunk["r1_pbps"].to_numpy(),
                days,
                chunk["position"].to_numpy(),
                chunk["unit_cost_pbps"].to_numpy(),
            )
            rows.append({"window": name, column: None if pd.isna(label) else label, **block})
    return rows


def vol_tercile_table(events: pd.DataFrame) -> tuple[list[dict[str, Any]], dict[str, float]]:
    """Terciles of trailing vol with cut points fixed on the development window.

    Validation and seen use those same cut points. They are not re-cut inside the
    later window, so the label at a date does not depend on later realised vols.
    """
    tradable = events.loc[np.isfinite(events["net_pbps"].to_numpy(dtype=np.float64))].copy()
    dev = tradable.loc[tradable["window"] == "development"]
    dev_rv = dev.loc[np.isfinite(dev["rv_1m"].to_numpy(dtype=np.float64)), "rv_1m"]
    if len(dev_rv) < 9:
        msg = "not enough development vol observations to fix tercile cuts"
        raise RuntimeError(msg)
    q_low = float(dev_rv.quantile(1.0 / 3.0))
    q_high = float(dev_rv.quantile(2.0 / 3.0))
    if not np.isfinite(q_low) or not np.isfinite(q_high) or q_high <= q_low:
        msg = f"development vol cuts are not ordered: {q_low}, {q_high}"
        raise RuntimeError(msg)
    cuts = {"q_low_rv": q_low, "q_high_rv": q_high, "n_development": len(dev_rv)}
    rows: list[dict[str, Any]] = []
    rv = tradable["rv_1m"].to_numpy(dtype=np.float64)
    labels = np.full(len(tradable), None, dtype=object)
    ok = np.isfinite(rv)
    labels[ok & (rv <= q_low)] = "low"
    labels[ok & (rv > q_low) & (rv <= q_high)] = "mid"
    labels[ok & (rv > q_high)] = "high"
    tradable = tradable.copy()
    tradable["vol_tercile"] = labels
    for name in WINDOW_ORDER:
        part = tradable.loc[tradable["window"] == name]
        for label in ("low", "mid", "high"):
            chunk = part.loc[part["vol_tercile"] == label]
            if chunk.empty:
                continue
            days = [as_date(v) for v in chunk["session_date"]]
            block = summarize(
                chunk["net_pbps"].to_numpy(),
                chunk["gross_pbps"].to_numpy(),
                chunk["minus_z1"].to_numpy(),
                chunk["fwd_pbps"].to_numpy(),
                chunk["r1_pbps"].to_numpy(),
                days,
                chunk["position"].to_numpy(),
                chunk["unit_cost_pbps"].to_numpy(),
            )
            rows.append({"window": name, "vol_tercile": label, **block})
    return rows, cuts


def delay_table(panel: pd.DataFrame, spread: RootSpread) -> list[dict[str, Any]]:
    """Primary root, continuous reversal, h = 30, three deltas. Ratio versus delta = 1s."""
    rows: list[dict[str, Any]] = []
    base_mask = tradable_mask(panel)
    for name in WINDOW_ORDER:
        mask = base_mask & panel["window"].eq(name).to_numpy()
        blocks = {
            delta: metrics_for_spec(
                panel, mask, spread, "continuous", None, delta, 30, reversal=True
            )
            for delta in DELTAS_S
        }
        base_mean = blocks[1]["mean_net_pbps"]
        for delta in DELTAS_S:
            block = blocks[delta]
            mean = block["mean_net_pbps"]
            ratio = None
            if (
                mean is not None
                and base_mean is not None
                and np.isfinite(mean)
                and np.isfinite(base_mean)
                and base_mean != 0.0
            ):
                ratio = float(mean) / float(base_mean)
            rows.append({"window": name, "delta_s": delta, "ratio_to_delta_1s": ratio, **block})
    return rows


def sign_flip_and_shuffle(events: pd.DataFrame) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Pipeline checks. Sign-flipped gross is the negative of gross. One shuffle, seed 112.

    The shuffle permutes the position inside the window and rebuilds P&L. Its gross mean
    is a single draw, so it is near zero only in expectation. Cost stays event-level.
    """
    rows: list[dict[str, Any]] = []
    checks: dict[str, Any] = {}
    tradable = events.loc[np.isfinite(events["net_pbps"].to_numpy(dtype=np.float64))].copy()
    rng = np.random.default_rng(SHUFFLE_SEED)
    for name in WINDOW_ORDER:
        part = tradable.loc[tradable["window"] == name]
        if part.empty:
            continue
        fwd = part["fwd_pbps"].to_numpy(dtype=np.float64)
        position = part["position"].to_numpy(dtype=np.float64)
        cost = part["unit_cost_pbps"].to_numpy(dtype=np.float64)
        gross = position * fwd
        flipped_gross = -position * fwd
        checks[f"sign_flip_gross_error_{name}"] = float(np.max(np.abs(flipped_gross + gross)))
        days = [as_date(v) for v in part["session_date"]]
        flip_net = flipped_gross - np.abs(position) * cost
        rows.append(
            {
                "name": "sign_flip",
                "window": name,
                **summarize(
                    flip_net,
                    flipped_gross,
                    -part["minus_z1"].to_numpy(),
                    fwd,
                    part["r1_pbps"].to_numpy(),
                    days,
                    -position,
                    cost,
                ),
            }
        )
        permuted = rng.permutation(position)
        shuf_gross = permuted * fwd
        shuf_net = shuf_gross - np.abs(permuted) * cost
        rows.append(
            {
                "name": "shuffle_seed_112",
                "window": name,
                **summarize(
                    shuf_net,
                    shuf_gross,
                    permuted,
                    fwd,
                    part["r1_pbps"].to_numpy(),
                    days,
                    permuted,
                    cost,
                ),
            }
        )
    return rows, checks


def build_placebo_anchors(days: list[date], kind: str) -> pd.DataFrame:
    """Anchors for the non-release clock or the deterministic random minute."""
    if kind == "non_release":
        anchors = ny_clock_utc(days, 8, 30)
    elif kind == "random_minute":
        base = ny_clock_utc(days, 9, 30)
        offsets = [placebo_offset_minutes(day) for day in days]
        anchors = base + pd.to_timedelta(offsets, unit="m")
    else:
        msg = f"unknown placebo {kind}"
        raise ValueError(msg)
    frame = pd.DataFrame(
        {
            "key": [day.isoformat() for day in days],
            "session_date": days,
            "kinds": kind,
            "window": [window_of(day) for day in days],
        }
    )
    frame["anchor_utc"] = pd.DatetimeIndex(anchors)
    return frame


def build_placebo_panel(days: list[date], kind: str, fronts: pd.DataFrame) -> pd.DataFrame:
    """Price panel for a placebo clock. Scale uses that clock's own previous 24 days."""
    anchors = build_placebo_anchors(days, kind)
    print(f"placebo {kind}: {len(anchors)} days", flush=True)
    t0 = time.perf_counter()
    reduced, _n_dup = build_price_panel(PRIMARY_ROOT, anchors)
    panel = anchors.merge(reduced, on="key", how="left")
    panel["has_pre_trade"] = panel["has_pre_trade"].eq(True)
    panel["n_instruments"] = panel["n_instruments"].fillna(0).astype(int)
    panel["calendar_exclude"] = ""
    panel = mark_event_set(panel)
    panel, _mismatch = _attach_ticks(panel, PRIMARY_ROOT, fronts)
    panel = panel.sort_values("anchor_utc", kind="mergesort").reset_index(drop=True)
    panel = attach_scale(panel)
    print(
        f"  reduced in {time.perf_counter() - t0:.1f}s, in_E={int(panel['in_e'].sum())}",
        flush=True,
    )
    return panel


def placebo_rows(  # noqa: PLR0917
    panel: pd.DataFrame,
    spread: RootSpread,
    name: str,
    form: str,
    k: float | None,
    delta: int,
    horizon: int,
    *,
    reversal: bool,
) -> list[dict[str, Any]]:
    """Primary-clock metrics of a placebo panel, by window."""
    rows: list[dict[str, Any]] = []
    blocks, _p = window_metrics(panel, spread, form, k, delta, horizon, reversal=reversal)
    for window in WINDOW_ORDER:
        rows.append({"name": name, "window": window, **blocks[window]})
    return rows


def average_price_path(
    bars: pd.DataFrame, panel: pd.DataFrame, *, bin_seconds: int
) -> pd.DataFrame:
    """Mean price path in pbps versus ``p_minus``, by window and the sign of ``r_1``."""
    meta = panel.loc[panel["in_e"], ["key", "p_minus", "r1_pbps", "window", "anchor_utc"]].copy()
    meta = meta.loc[np.isfinite(meta["r1_pbps"].to_numpy(dtype=np.float64)) & (meta["p_minus"] > 0)]
    meta["sign"] = np.sign(meta["r1_pbps"].to_numpy(dtype=np.float64)).astype(int)
    meta = meta.loc[meta["sign"] != 0]
    merged = bars.merge(meta, on="key", how="inner")
    merged["dt_s"] = (merged["ts"] - merged["anchor_utc"]).dt.total_seconds()
    merged = merged.loc[
        (merged["dt_s"] >= -PRE_MINUTES * 60) & (merged["dt_s"] < POST_MINUTES * 60)
    ]
    merged["bin_s"] = (np.floor(merged["dt_s"] / bin_seconds) * bin_seconds).astype(int)
    last = (
        merged.sort_values("dt_s", kind="mergesort")
        .groupby(["key", "bin_s"], sort=False)["close"]
        .last()
        .reset_index()
    )
    last = last.merge(meta, on="key", how="inner")
    last["path_pbps"] = 1e4 * (last["close"] - last["p_minus"]) / last["p_minus"]
    avg = last.groupby(["window", "sign", "bin_s"], sort=True)["path_pbps"].mean().reset_index()
    return avg


def plot_cumulative(
    frame: pd.DataFrame, path: Path, title: str, value_col: str = "net_pbps"
) -> None:
    """Cumulative net P&L by window. The seen window is drawn as not-evidence."""
    fig, ax = plt.subplots(figsize=(10.0, 5.5))
    styles = {
        "development": ("#1f4e79", "-"),
        "validation": ("#b85c38", "-"),
        "seen": ("#888888", "--"),
    }
    for name in WINDOW_ORDER:
        part = frame.loc[frame["window"] == name].sort_values("session_date")
        part = part.loc[np.isfinite(part[value_col].to_numpy(dtype=np.float64))]
        if part.empty:
            continue
        dates = pd.to_datetime(part["session_date"])
        cum = np.cumsum(part[value_col].to_numpy(dtype=np.float64))
        label = name if name != "seen" else "seen (not evidence)"
        ax.plot(
            dates, cum, color=styles[name][0], linestyle=styles[name][1], label=label, linewidth=1.4
        )
    ax.axhline(0.0, color="black", linewidth=0.6)
    ax.set_title(title)
    ax.set_xlabel("Session date")
    ax.set_ylabel("Cumulative net P&L (price bps)")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def plot_paths(path_df: pd.DataFrame, path: Path, *, x_col: str, x_label: str, title: str) -> None:
    """Average price path split by the sign of the first minute."""
    fig, axes = plt.subplots(1, 3, figsize=(12.0, 4.2), sharey=True)
    titles = {
        "development": "Development",
        "validation": "Validation",
        "seen": "Seen (not evidence)",
    }
    for ax, name in zip(axes, WINDOW_ORDER, strict=True):
        part = path_df.loc[path_df["window"] == name]
        for sign, color, label in (
            (1, "#1f4e79", "first minute up"),
            (-1, "#b85c38", "first minute down"),
        ):
            chunk = part.loc[part["sign"] == sign].sort_values(x_col)
            if chunk.empty:
                continue
            ax.plot(
                chunk[x_col] / 60.0, chunk["path_pbps"], color=color, label=label, linewidth=1.3
            )
        ax.axhline(0.0, color="black", linewidth=0.6)
        ax.axvline(0.0, color="grey", linewidth=0.6, linestyle=":")
        ax.axvline(1.0, color="grey", linewidth=0.5, linestyle="--")
        ax.set_title(titles[name])
        ax.set_xlabel(x_label)
    axes[0].set_ylabel("Average price vs pre-release (pbps)")
    axes[0].legend(frameon=False, fontsize=8)
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def plot_fine_path(path_df: pd.DataFrame, path: Path) -> None:
    """Development path, 10-second bins, from the release through five minutes."""
    fig, ax = plt.subplots(figsize=(8.0, 4.5))
    part = path_df.loc[path_df["window"] == "development"]
    for sign, color, label in (
        (1, "#1f4e79", "first minute up"),
        (-1, "#b85c38", "first minute down"),
    ):
        chunk = part.loc[part["sign"] == sign].sort_values("bin_s")
        chunk = chunk.loc[(chunk["bin_s"] >= 0) & (chunk["bin_s"] < 300)]
        ax.plot(chunk["bin_s"] / 60.0, chunk["path_pbps"], color=color, label=label, linewidth=1.4)
    ax.axhline(0.0, color="black", linewidth=0.6)
    ax.axvline(1.0, color="grey", linewidth=0.7, linestyle="--")
    ax.set_title("Development ZN path, first five minutes (10-second bins)")
    ax.set_xlabel("Minutes after 08:30 ET")
    ax.set_ylabel("Average price vs pre-release (pbps)")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def causal_check(panel: pd.DataFrame) -> dict[str, Any]:
    """Corrupt bars at and after the decision and show the signal is unchanged.

    Also corrupts the first-minute close and requires the signal to move, so the check
    can fail. The signal is recomputed with ``reduce_prices``, the same function as the study.
    """
    candidates = panel.loc[panel["in_e"] & ~panel["burn_in"]].copy()
    z = candidates["z1"].to_numpy(dtype=np.float64)
    candidates = candidates.loc[np.isfinite(z) & (np.abs(z) > 0.4) & (np.abs(z) < 2.0)]
    if candidates.empty:
        msg = "no event available for the causal check"
        raise RuntimeError(msg)
    row = candidates.iloc[len(candidates) // 2]
    anchors = pd.DataFrame({"key": [row["key"]], "anchor_utc": [row["anchor_utc"]]})
    bars, _dup = pull_bars(PRIMARY_ROOT, anchors)
    sigma = float(row["sigma_pbps"])

    def signal_of(frame: pd.DataFrame) -> float:
        reduced = reduce_prices(frame, anchors)
        r1 = float(forward_pbps(reduced["p_minus"].to_numpy(), reduced["p1"].to_numpy())[0])
        z1 = float(np.clip(r1 / sigma, -Z_CLIP, Z_CLIP))
        return -z1

    base = signal_of(bars)
    stored = float(-row["z1"])
    decision = row["anchor_utc"] + pd.Timedelta(seconds=61)
    corrupted = bars.copy()
    future = corrupted["ts"] >= decision
    corrupted.loc[future, "close"] = corrupted.loc[future, "close"] * 3.7 + 25.0
    corrupted.loc[future, "open"] = corrupted.loc[future, "open"] * 3.7 + 25.0
    after = signal_of(corrupted)
    truncated = bars.loc[bars["ts"] < decision].copy()
    truncated_signal = signal_of(truncated)
    powered = bars.copy()
    first_minute = (powered["ts"] >= row["anchor_utc"]) & (
        powered["ts"] < row["anchor_utc"] + pd.Timedelta(seconds=60)
    )
    powered.loc[first_minute, "close"] = powered.loc[first_minute, "close"] * 1.02
    moved = signal_of(powered)
    passed = bool(
        np.isclose(base, after, atol=1e-12) and np.isclose(base, truncated_signal, atol=1e-12)
    )
    power_ok = bool(np.isfinite(moved) and not np.isclose(moved, base, atol=1e-8))
    if not passed or not power_ok or not np.isclose(base, stored, atol=1e-9):
        msg = f"causal check failed base={base} stored={stored} after={after} moved={moved}"
        raise RuntimeError(msg)
    return {
        "session_date": row["session_date"].isoformat(),
        "decision_utc": pd.Timestamp(decision).isoformat(),
        "signal_base": base,
        "signal_stored": stored,
        "signal_after_post_decision_corruption": after,
        "signal_after_truncation": truncated_signal,
        "signal_after_first_minute_corruption": moved,
        "passed": True,
        "power_check_signal_changed": True,
    }


def spot_check_worst(events: pd.DataFrame, n: int = 3) -> list[dict[str, Any]]:
    """Recompute the worst development primary events from the raw 1-second bars."""
    part = events.loc[events["window"] == "development"].copy()
    part = part.loc[np.isfinite(part["net_pbps"].to_numpy(dtype=np.float64))]
    worst = part.nsmallest(n, "net_pbps")
    rows: list[dict[str, Any]] = []
    for rec in worst.itertuples(index=False):
        anchors = pd.DataFrame({"key": [rec.key], "anchor_utc": [rec.anchor_utc]})
        bars, _dup = pull_bars(PRIMARY_ROOT, anchors)
        reduced = reduce_prices(bars, anchors)
        r1 = float(forward_pbps(reduced["p_minus"].to_numpy(), reduced["p1"].to_numpy())[0])
        pin = float(reduced["pin_d1_h30"].iloc[0])
        pout = float(reduced["pout_d1_h30"].iloc[0])
        ok = (
            np.isclose(float(reduced["p_minus"].iloc[0]), float(rec.p_minus), atol=1e-9)
            and np.isclose(float(reduced["p1"].iloc[0]), float(rec.p1), atol=1e-9)
            and np.isclose(pin, float(rec.pin_d1_h30), atol=1e-9)
            and np.isclose(pout, float(rec.pout_d1_h30), atol=1e-9)
            and np.isclose(r1, float(rec.r1_pbps), atol=1e-8)
        )
        rows.append(
            {
                "session_date": as_date(rec.session_date).isoformat(),
                "kinds": rec.kinds,
                "r1_pbps": float(rec.r1_pbps),
                "net_pbps": float(rec.net_pbps),
                "recomputed_match": bool(ok),
                "pre_symbol": None if pd.isna(rec.pre_symbol) else str(rec.pre_symbol),
            }
        )
        if not ok:
            msg = f"spot check failed on {rec.session_date}"
            raise RuntimeError(msg)
    return rows


def best_variant(secondary: list[dict[str, Any]]) -> dict[str, Any]:
    """Variant with the highest development annualised Sharpe. Ties break on mean net."""
    ranked: list[tuple[float, float, dict[str, Any]]] = []
    for row in secondary:
        block = row["development"]
        sharpe = block["sharpe_ann"]
        mean = block["mean_net_pbps"]
        if sharpe is None or mean is None:
            continue
        ranked.append((float(sharpe), float(mean), row))
    if not ranked:
        return {}
    ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return ranked[0][2]


def per_event_sr(net: np.ndarray) -> tuple[float, float, float]:
    """Mean/sd, skew and Pearson kurtosis of one net-P&L sample."""
    clean = net[np.isfinite(net)]
    sd = float(clean.std(ddof=1))
    sr = float(clean.mean() / sd) if sd > 0.0 else float("nan")
    skew = float(stats.skew(clean, bias=False))
    kurt = float(stats.kurtosis(clean, fisher=False, bias=False))
    return sr, skew, kurt


def _finite(value: Any) -> float | None:
    """Float if finite, else None."""
    if value is None:
        return None
    out = float(value)
    return out if np.isfinite(out) else None


def reversal_kills(
    primary: dict[str, dict[str, Any]],
    delay_rows: list[dict[str, Any]],
    placebo_rows_in: list[dict[str, Any]],
) -> dict[str, Any]:
    """Pre-registered kills for the primary reversal.

    Kill 4 is not applicable when the 1-second development mean is not positive.
    """
    dev = primary["development"]
    val = primary["validation"]
    dev_mean = _finite(dev["mean_net_pbps"])
    dev_t = _finite(dev["nw_t"])
    val_mean = _finite(val["mean_net_pbps"])
    kill1 = dev_mean is None or dev_mean <= 0.0 or dev_t is None or dev_t < 2.5
    ratio_1_3 = None
    if dev_mean is not None and val_mean is not None and dev_mean != 0.0:
        ratio_1_3 = val_mean / dev_mean
    kill2 = (
        val_mean is None
        or val_mean <= 0.0
        or (dev_mean is not None and dev_mean > 0.0 and val_mean < dev_mean / 3.0)
    )
    placebo = next(
        row
        for row in placebo_rows_in
        if row["name"] == "non_release" and row["window"] == "development"
    )
    p_mean = _finite(placebo["mean_net_pbps"])
    p_t = _finite(placebo["nw_t"])
    g_mean = _finite(placebo["mean_gross_pbps"])
    g_t = _finite(placebo["gross_nw_t"])
    same_sign_net = (
        dev_mean is not None
        and p_mean is not None
        and p_t is not None
        and dev_mean != 0.0
        and np.sign(p_mean) == np.sign(dev_mean)
        and p_t >= 2.0
    )
    same_sign_gross = (
        dev_mean is not None
        and g_mean is not None
        and g_t is not None
        and _finite(dev["mean_gross_pbps"]) is not None
        and np.sign(g_mean) == np.sign(float(dev["mean_gross_pbps"]))
        and g_t >= 2.0
    )
    delay_dev = {int(row["delta_s"]): row for row in delay_rows if row["window"] == "development"}
    ratio_60 = _finite(delay_dev[60]["ratio_to_delta_1s"])
    if dev_mean is None or dev_mean <= 0.0:
        kill4_status = "not_applicable"
        kill4_fired = False
    else:
        kill4_fired = ratio_60 is None or ratio_60 < 0.5
        kill4_status = "fired" if kill4_fired else "not_fired"
    return {
        "1_development_mean_and_t": {
            "fired": kill1,
            "mean_net_pbps": dev_mean,
            "nw_t": dev_t,
            "rule": "fired if development mean net <= 0 or NW t < 2.5",
        },
        "2_validation_sign_or_size": {
            "fired": kill2,
            "mean_net_pbps": val_mean,
            "ratio_to_development": ratio_1_3,
            "rule": "fired if validation mean net <= 0, or < 1/3 of a positive development mean",
        },
        "3_placebo_same_sign": {
            "fired": bool(same_sign_net),
            "placebo_mean_net_pbps": p_mean,
            "placebo_nw_t": p_t,
            "placebo_mean_gross_pbps": g_mean,
            "placebo_gross_nw_t": g_t,
            "gross_same_sign_t_ge_2": bool(same_sign_gross),
            "rule": (
                "fired if the non-release net mean has the same sign as the primary "
                "and its NW t is >= 2. A negative primary cannot meet t >= 2 "
                "on a same-sign placebo."
            ),
        },
        "4_delay_60s": {
            "status": kill4_status,
            "fired": kill4_fired,
            "ratio_60s_to_1s": ratio_60,
            "rule": (
                "not applicable when the 1-second development mean is not positive; "
                "else fired if the 60-second ratio is below 0.5"
            ),
        },
        "5_holdout": {"fired": None, "status": "not_run", "rule": "holdout is absent"},
    }


def _selection_key(row: dict[str, Any]) -> tuple[float, float, int, int, int]:
    """Development-only sort key. Higher Sharpe, then higher t, then shorter and simpler."""
    dev = row["development"]
    sharpe = dev["sharpe_ann"]
    t_stat = dev["nw_t"]
    sharpe_v = float(sharpe) if sharpe is not None and np.isfinite(sharpe) else -1e9
    t_v = float(t_stat) if t_stat is not None and np.isfinite(t_stat) else -1e9
    simple = 1 if row["signal_form"] == "continuous" else 0
    return (sharpe_v, t_v, -int(row["horizon_min"]), -int(row["delta_s"]), simple)


def _spec_row(  # noqa: PLR0917
    panel: pd.DataFrame,
    spread: RootSpread,
    root: str,
    form: str,
    k: float | None,
    delta: int,
    horizon: int,
    role: str,
) -> dict[str, Any]:
    """One continuation specification, both windows, continuation sign."""
    blocks, p_values = window_metrics(panel, spread, form, k, delta, horizon, reversal=False)
    return {
        "role": role,
        "root": root,
        "horizon_min": horizon,
        "delta_s": delta,
        "signal_form": form,
        "k": k,
        "direction": "continuation",
        "development": blocks["development"],
        "validation": blocks["validation"],
        "seen": blocks["seen"],
        "p_nw_development": p_values["development"],
        "p_nw_validation": p_values["validation"],
    }


def incremental_extension(
    panel: pd.DataFrame,
    form: str,
    k: float | None,
    delta: int,
    horizon: int,
) -> dict[str, Any]:
    """Signed price-bps of extending the hold from ``horizon`` to 30 minutes.

    Same entry. No extra cost. Restricted to development events where both legs
    share the entry price. A significantly positive mean would mean the move has
    not stopped by the short exit.
    """
    z = panel["z1"].to_numpy(dtype=np.float64)
    position = signal_from_z(z, form, k, reversal=False)
    pin_s = panel[f"pin_d{delta}_h{horizon}"].to_numpy(dtype=np.float64)
    pout_s = panel[f"pout_d{delta}_h{horizon}"].to_numpy(dtype=np.float64)
    pin_l = panel[f"pin_d{delta}_h30"].to_numpy(dtype=np.float64)
    pout_l = panel[f"pout_d{delta}_h30"].to_numpy(dtype=np.float64)
    fwd_s = forward_pbps(pin_s, pout_s)
    fwd_l = forward_pbps(pin_l, pout_l)
    same_pin = (
        np.isfinite(pin_s) & np.isfinite(pin_l) & np.isclose(pin_s, pin_l, rtol=0.0, atol=1e-9)
    )
    dev = panel["window"].eq("development").to_numpy() & tradable_mask(panel)
    use = dev & same_pin & np.isfinite(fwd_s) & np.isfinite(fwd_l) & np.isfinite(position)
    extra = position[use] * (fwd_l[use] - fwd_s[use])
    t_stat, p_value = nw_mean_test(extra)
    mean = float(extra.mean()) if extra.size else None
    return {
        "n_events": int(extra.size),
        "mean_incremental_gross_pbps": mean,
        "nw_t": t_stat,
        "p_nw": p_value,
        "from_horizon_min": horizon,
        "to_horizon_min": 30,
        "delta_s": delta,
    }


def continuation_kills(  # noqa: PLR0917
    chosen: dict[str, Any],
    root_rows: list[dict[str, Any]],
    late: dict[str, Any],
    extension: dict[str, Any],
    placebo: list[dict[str, Any]],
    g4_dev_mean: float | None,
) -> dict[str, Any]:
    """Falsifiable kills for the continuation proposal. Fixed before reading validation."""
    dev = chosen["development"]
    val = chosen["validation"]
    dev_mean = _finite(dev["mean_net_pbps"])
    dev_t = _finite(dev["nw_t"])
    val_mean = _finite(val["mean_net_pbps"])
    kill1 = dev_mean is None or dev_mean <= 0.0 or dev_t is None or dev_t < 2.5
    kill2 = (
        val_mean is None
        or val_mean <= 0.0
        or (dev_mean is not None and dev_mean > 0.0 and val_mean < dev_mean / 3.0)
    )
    dev_placebo = next(row for row in placebo if row["window"] == "development")
    g_mean = _finite(dev_placebo["mean_gross_pbps"])
    g_t = _finite(dev_placebo["gross_nw_t"])
    release_gross = _finite(dev["mean_gross_pbps"])
    kill3 = (
        release_gross is not None
        and g_mean is not None
        and g_t is not None
        and release_gross != 0.0
        and np.sign(g_mean) == np.sign(release_gross)
        and abs(g_t) >= 2.0
        and np.sign(g_t) == np.sign(g_mean)
    )
    late_mean = _finite(late["development"]["mean_net_pbps"])
    if dev_mean is None or dev_mean <= 0.0:
        kill4_status = "not_applicable"
        kill4 = False
    else:
        retains = late_mean is not None and late_mean > 0.0 and late_mean >= 0.5 * dev_mean
        kill4 = bool(retains)
        kill4_status = "fired" if kill4 else "not_fired"
    ext_mean = _finite(extension["mean_incremental_gross_pbps"])
    ext_t = _finite(extension["nw_t"])
    kill5 = ext_mean is not None and ext_t is not None and ext_mean > 0.0 and ext_t >= 2.0
    root_means = {row["root"]: _finite(row["development"]["mean_net_pbps"]) for row in root_rows}
    root_means[str(chosen["root"])] = dev_mean
    n_positive_roots = sum(1 for value in root_means.values() if value is not None and value > 0.0)
    kill6 = n_positive_roots < 4
    kill_g4 = g4_dev_mean is None or g4_dev_mean <= 0.0
    return {
        "1_development_mean_and_t": {
            "fired": kill1,
            "mean_net_pbps": dev_mean,
            "nw_t": dev_t,
            "rule": "fired if development mean net per eligible event <= 0 or NW t < 2.5",
        },
        "2_validation_already_seen": {
            "fired": kill2,
            "mean_net_pbps": val_mean,
            "rule": (
                "fired if validation mean net <= 0 or < 1/3 of a positive development mean. "
                "Validation was already seen in round 1, so this is not clean confirmation."
            ),
        },
        "3_non_release_gross": {
            "fired": bool(kill3),
            "placebo_mean_gross_pbps": g_mean,
            "placebo_gross_nw_t": g_t,
            "rule": "fired if non-release gross has the same sign as release gross and |NW t| >= 2",
        },
        "4_late_entry_180s": {
            "status": kill4_status,
            "fired": kill4,
            "late_mean_net_pbps": late_mean,
            "rule": (
                "not applicable if the prompt development mean is not positive; else fired if a "
                "180-second delayed entry keeps a positive net mean at least half as large"
            ),
        },
        "5_extension_to_30min": {
            "fired": bool(kill5),
            "mean_incremental_gross_pbps": ext_mean,
            "nw_t": ext_t,
            "rule": ("fired if extending the hold to 30 min still earns gross with NW t >= 2"),
        },
        "6_roots": {
            "fired": kill6,
            "n_roots_positive_development": n_positive_roots,
            "means": root_means,
            "rule": "fired if fewer than 4 of 6 roots have a positive development mean net",
        },
        "7_g4_stress": {
            "fired": kill_g4,
            "development_mean_net_pbps": g4_dev_mean,
            "rule": "fired if development mean net under 1.5x spread plus the fee is <= 0",
        },
        "8_holdout": {
            "fired": None,
            "status": "not_run",
            "rule": (
                "Claude runs the untouched holdout 2024-01-01..2025-07-31 "
                "plus releases after 2026-11-20 once"
            ),
        },
    }


def build_continuation(
    panels: dict[str, pd.DataFrame],
    spreads: dict[str, RootSpread],
    placebo_panel: pd.DataFrame,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Search the pre-declared 12-cell grid on development and attach the falsifiers.

    The winning cell is the maximum development annualised Sharpe of per-event net
    P&L. Validation is stored on every cell and is not an input to that sort.
    """
    selection: list[dict[str, Any]] = []
    for form, k in CONT_FORMS:
        for delta in CONT_DELTAS_S:
            for horizon in CONT_HOLDS_MIN:
                selection.append(
                    _spec_row(
                        panels[PRIMARY_ROOT],
                        spreads[PRIMARY_ROOT],
                        PRIMARY_ROOT,
                        form,
                        k,
                        delta,
                        horizon,
                        "selection",
                    )
                )
    if len(selection) != 12:
        msg = f"continuation selection grid is {len(selection)}, expected 12"
        raise RuntimeError(msg)
    chosen = max(selection, key=_selection_key)
    form = str(chosen["signal_form"])
    k = None if chosen["k"] is None else float(chosen["k"])
    delta = int(chosen["delta_s"])
    horizon = int(chosen["horizon_min"])

    root_rows = [
        _spec_row(panels[root], spreads[root], root, form, k, delta, horizon, "root_check")
        for root in ROOTS
        if root != PRIMARY_ROOT
    ]
    late = _spec_row(
        panels[PRIMARY_ROOT],
        spreads[PRIMARY_ROOT],
        PRIMARY_ROOT,
        form,
        k,
        LATE_ENTRY_DELTA_S,
        horizon,
        "late_entry",
    )
    long_rows = [
        _spec_row(
            panels[PRIMARY_ROOT],
            spreads[PRIMARY_ROOT],
            PRIMARY_ROOT,
            form,
            k,
            delta,
            long_h,
            "long_hold",
        )
        for long_h in LONG_HOLDS_MIN
    ]
    placebo = placebo_rows(
        placebo_panel,
        spreads[PRIMARY_ROOT],
        "continuation_non_release",
        form,
        k,
        delta,
        horizon,
        reversal=False,
    )
    extension = incremental_extension(panels[PRIMARY_ROOT], form, k, delta, horizon)

    # G4 on the chosen spec, development, event-level 1.5x spread.
    base = (
        tradable_mask(panels[PRIMARY_ROOT])
        & panels[PRIMARY_ROOT]["window"].eq("development").to_numpy()
    )
    g4_leg = leg_frame(
        panels[PRIMARY_ROOT],
        spreads[PRIMARY_ROOT],
        form,
        k,
        delta,
        horizon,
        reversal=False,
        spread_mult=1.5,
    )
    g4_use = base & np.isfinite(g4_leg["net"])
    g4_mean = float(g4_leg["net"][g4_use].mean()) if g4_use.any() else None
    g4_t, _p = nw_mean_test(g4_leg["net"][g4_use])

    evaluated = [*selection, *root_rows, late, *long_rows]
    # The placebo is one more evaluated continuation specification (same rule, other days).
    n_evaluated = len(evaluated) + 1
    dev_p = np.array([row["p_nw_development"] for row in selection], dtype=np.float64)
    holm = holm_adjust(dev_p)
    for row, adj in zip(selection, holm, strict=True):
        row["holm_p_development"] = float(adj)

    chosen_leg = leg_frame(
        panels[PRIMARY_ROOT], spreads[PRIMARY_ROOT], form, k, delta, horizon, reversal=False
    )
    dev_mask = base
    sr, skew, kurt = per_event_sr(chosen_leg["net"][dev_mask & np.isfinite(chosen_leg["net"])])
    dsr = deflated_sharpe(
        sr, int((dev_mask & np.isfinite(chosen_leg["net"])).sum()), len(selection), skew, kurt
    )
    kills = continuation_kills(chosen, root_rows, late, extension, placebo, g4_mean)

    event = panels[PRIMARY_ROOT].copy()
    event["net_pbps"] = chosen_leg["net"]
    event["gross_pbps"] = chosen_leg["gross"]
    event["position"] = chosen_leg["position"]
    event["fwd_pbps"] = chosen_leg["forward"]
    event["unit_cost_pbps"] = chosen_leg["unit"]

    payload = {
        "name": "GK-112C",
        "mechanism": (
            "The first-minute move continues for 1-3 minutes after 08:30 and then stops. "
            "The book takes the same z1 with the opposite sign and holds only through that window."
        ),
        "selection_rule": (
            "Maximum development annualised Sharpe of per-event net P&L on the 12-cell grid. "
            "Ties: higher development NW t, then shorter hold, then smaller delay, "
            "then the continuous form. "
            "Validation is not an input."
        ),
        "n_variants_evaluated": n_evaluated,
        "n_selection_family": len(selection),
        "selection_grid": selection,
        "chosen": chosen,
        "root_checks": root_rows,
        "late_entry": late,
        "long_holds": long_rows,
        "incremental_extension_to_30min": extension,
        "placebo_non_release": placebo,
        "g4_development": {"mean_net_pbps": g4_mean, "nw_t": g4_t, "spread_mult": 1.5},
        "deflated_sharpe_selection_family": dsr,
        "skew_development": skew,
        "kurtosis_development": kurt,
        "holm_n_rejected_selection": int(np.sum(holm <= HOLM_ALPHA)),
        "kills": kills,
        "validation_note": (
            "Validation was already seen by all four researchers in round 1. "
            "It is reported and is not clean evidence. The only clean confirmation is the holdout."
        ),
    }
    return payload, event


def zt_tick_change(fronts: pd.DataFrame) -> dict[str, Any]:
    """First and last ZT sessions of each tick, from the front-contract definition."""
    zt = fronts.loc[fronts["root"] == "ZT"]
    old = zt.loc[zt["tick_points"] > 0.005]
    new = zt.loc[zt["tick_points"] < 0.005]
    return {
        "old_tick_points": float(old["tick_points"].median()) if len(old) else None,
        "new_tick_points": float(new["tick_points"].median()) if len(new) else None,
        "last_old_session": max(old["session_date"]).isoformat() if len(old) else None,
        "first_new_session": min(new["session_date"]).isoformat() if len(new) else None,
        "n_old_sessions": len(old),
        "n_new_sessions": len(new),
    }


def primary_event_frame(panel: pd.DataFrame, spread: RootSpread) -> pd.DataFrame:
    """Event-level primary reversal P&L for ZN. One row per event in E, including burn-in."""
    out = panel.loc[panel["in_e"]].copy()
    leg = leg_frame(out, spread, "continuous", None, 1, 30, reversal=True)
    g4 = leg_frame(out, spread, "continuous", None, 1, 30, reversal=True, spread_mult=1.5)
    out["fwd_pbps"] = leg["forward"]
    out["position"] = leg["position"]
    out["gross_pbps"] = leg["gross"]
    out["net_pbps"] = leg["net"]
    out["net_g4_pbps"] = g4["net"]
    out["unit_cost_pbps"] = leg["unit"]
    out["unit_cost_g4_pbps"] = g4["unit"]
    out["minus_z1"] = -out["z1"]
    point = POINT_VALUE_USD[spread.root]
    out["net_usd"] = out["net_pbps"] * point * out["pin_d1_h30"] / 1e4
    decision = out["anchor_utc"] + pd.Timedelta(seconds=61)
    out["entry_lag_s"] = (out["pin_ts_d1_h30"] - decision).dt.total_seconds()
    paid = np.abs(out["position"].to_numpy(dtype=np.float64)) * out["unit_cost_pbps"].to_numpy(
        dtype=np.float64
    )
    gap = (
        out["gross_pbps"].to_numpy(dtype=np.float64)
        - paid
        - out["net_pbps"].to_numpy(dtype=np.float64)
    )
    finite = np.isfinite(gap)
    if finite.any() and float(np.max(np.abs(gap[finite]))) > 1e-6:
        msg = "net is not gross minus cost paid"
        raise RuntimeError(msg)
    return out


def self_test() -> None:  # noqa: PLR0912, PLR0915
    """Lock legs, the event-level cost, the zero-scale floor, flats, and the holdout restart."""
    anchor = pd.Timestamp("2020-01-15 13:30:00", tz="UTC")

    def bar(second: int, open_: float, close: float, instrument: int = 1) -> dict[str, Any]:
        return {
            "key": "e",
            "ts": anchor + pd.Timedelta(seconds=second),
            "open": open_,
            "close": close,
            "instrument_id": instrument,
            "symbol": "ZNH0",
        }

    rows = [
        bar(-120, 109.0, 110.0),
        bar(-30, 110.5, 110.5),
        bar(-1, 111.0, 111.0),
        bar(0, 112.0, 112.0),
        bar(59, 119.0, 120.0),
        bar(60, 120.5, 120.5),
        bar(61, 121.0, 122.0),
        bar(70, 123.0, 124.0),
        bar(360, 129.0, 130.0),
        bar(361, 998.0, 999.0),
        bar(1861, 776.0, 777.0),
    ]
    bars = pd.DataFrame(rows).sort_values(["key", "ts"])
    anchors = pd.DataFrame({"key": ["e"], "anchor_utc": [anchor]})
    reduced = reduce_prices(bars, anchors)
    if float(reduced["p_minus"].iloc[0]) != 111.0 or float(reduced["p1"].iloc[0]) != 120.0:
        msg = "pre-release or first-minute price is wrong"
        raise RuntimeError(msg)
    if (
        float(reduced["pin_d1_h5"].iloc[0]) != 121.0
        or float(reduced["pout_d1_h5"].iloc[0]) != 130.0
    ):
        msg = "entry or exit leg is wrong"
        raise RuntimeError(msg)
    if float(reduced["pout_d1_h30"].iloc[0]) != 999.0:
        msg = "30-minute exit included the bar at the deadline or dropped an interior bar"
        raise RuntimeError(msg)
    # h=1 ends at +121s. The bar at +70s is inside; +360s is not.
    if float(reduced["pout_d1_h1"].iloc[0]) != 124.0:
        msg = "1-minute continuation exit is wrong"
        raise RuntimeError(msg)
    late = pd.DataFrame(
        [
            bar(-1, 100.0, 100.0),
            bar(0, 101.0, 101.0),
            bar(400, 110.0, 111.0),
        ]
    )
    late_reduced = reduce_prices(late, anchors)
    if (
        np.isfinite(late_reduced["pin_d1_h5"].iloc[0])
        or float(late_reduced["pin_d1_h30"].iloc[0]) != 110.0
    ):
        msg = "a fill after the exit was accepted"
        raise RuntimeError(msg)

    tick = 1.0 / 64.0
    cost = unit_cost_pbps(np.array([100.0, 125.0]), np.array([tick, tick]), 1.0, 1000.0, 1.0)
    # 1e4 * (1/64) / 100 + 1e4 * 2.50 / (1000 * 100) = 1.5625 + 0.25.
    if not np.isclose(cost[0], 1.8125) or not (cost[1] < cost[0]):
        msg = "event-level cost conversion is wrong"
        raise RuntimeError(msg)
    g4 = unit_cost_pbps(np.array([100.0]), np.array([tick]), 1.0, 1000.0, 1.5)
    if not np.isclose(g4[0], 1e4 * (1.5 / 64.0) / 100.0 + 0.25):
        msg = "G4 stress does not scale only the spread"
        raise RuntimeError(msg)

    sigma, floored = apply_zero_scale_floor(
        np.array([np.nan, 0.0, 1.5]),
        np.array([100.0, 128.0, 128.0]),
        np.array([tick, 1.0 / 128.0, 1.0 / 128.0]),
    )
    expected_half = 1e4 * (0.5 / 128.0) / 128.0
    if (
        np.isfinite(sigma[0])
        or not floored[1]
        or floored[2]
        or not np.isclose(sigma[1], expected_half)
    ):
        msg = "zero-scale floor is wrong"
        raise RuntimeError(msg)
    if sigma[2] != 1.5:
        msg = "a positive scale was replaced"
        raise RuntimeError(msg)

    z = np.array([0.0, 1.0])
    fwd = np.array([5.0, 5.0])
    unit = np.array([1.0, 1.0])
    net, gross, position = pnl_arrays(z, fwd, "continuous", None, unit, reversal=True)
    if not np.allclose(position, np.array([0.0, -1.0])):
        msg = "flat continuous position is wrong"
        raise RuntimeError(msg)
    if not np.allclose(net, np.array([0.0, -6.0])):
        msg = "flat event was charged a cost or the traded net is wrong"
        raise RuntimeError(msg)
    block = summarize(net, gross, -z, fwd, z, [date(2020, 1, 1), date(2020, 1, 2)], position, unit)
    if not np.isclose(block["mean_net_pbps"], -3.0) or not np.isclose(
        block["mean_net_pbps_per_trade"], -6.0
    ):
        msg = "per-event mean does not include the flat, or the per-trade mean is wrong"
        raise RuntimeError(msg)
    _n, _g, thresh = pnl_arrays(
        np.array([1.0, -2.0, 0.5]),
        np.array([4.0, -1.0, 2.0]),
        "threshold",
        1.0,
        np.array([1.5, 1.5, 1.5]),
        reversal=True,
    )
    if not np.allclose(thresh, np.array([-1.0, 1.0, 0.0])):
        msg = "threshold position is wrong"
        raise RuntimeError(msg)
    cont = signal_from_z(np.array([1.0, -2.0, 0.4]), "threshold", 1.0, reversal=False)
    if not np.allclose(cont, np.array([1.0, -1.0, 0.0])):
        msg = "continuation threshold sign is wrong"
        raise RuntimeError(msg)

    # Scale restart: 24 burn-in, 24 real, a holdout gap, then the next 23 are incomplete.
    n_pre = SCALE_EVENTS + 5
    n_post = SCALE_EVENTS - 1
    dates = [date(2023, 12, 1) + pd.Timedelta(days=i).to_pytimedelta() for i in range(n_pre)]
    dates += [date(2025, 8, 1) + pd.Timedelta(days=i).to_pytimedelta() for i in range(n_post)]
    synth = pd.DataFrame(
        {
            "in_e": True,
            "r1_pbps": np.arange(1, len(dates) + 1, dtype=np.float64),
            "session_date": dates,
            "p_minus": np.full(len(dates), 100.0),
            "tick_points": np.full(len(dates), tick),
        }
    )
    scaled = attach_scale(synth)
    post = scaled.loc[scaled["session_date"].map(as_date) > HOLDOUT_END]
    if not bool(post["scale_incomplete"].all()) or post["z1"].notna().any():
        msg = "scale used pre-holdout moves for a short post-gap sample"
        raise RuntimeError(msg)
    # A zero median among the previous 24 becomes the half-tick floor and is tradable.
    zeros = synth.copy()
    zeros["r1_pbps"] = 0.0
    zeros.loc[zeros.index[-1], "r1_pbps"] = 0.0
    zeros["session_date"] = [
        date(2018, 1, 1) + pd.Timedelta(days=i).to_pytimedelta() for i in range(len(zeros))
    ]
    floored_panel = attach_scale(zeros)
    last = floored_panel.iloc[-1]
    if not bool(last["scale_floored"]) or not np.isfinite(last["z1"]):
        msg = "a zero trailing median stayed undefined"
        raise RuntimeError(msg)


def _cost_quantiles(events: pd.DataFrame) -> dict[str, Any]:
    """Unit-cost distribution by window, price bps per |s| = 1."""
    out: dict[str, Any] = {}
    tradable = events.loc[np.isfinite(events["net_pbps"].to_numpy(dtype=np.float64))]
    for name in WINDOW_ORDER:
        part = tradable.loc[tradable["window"] == name, "unit_cost_pbps"].to_numpy(dtype=np.float64)
        if part.size == 0:
            continue
        out[name] = {
            "p10": float(np.quantile(part, 0.10)),
            "p50": float(np.quantile(part, 0.50)),
            "p90": float(np.quantile(part, 0.90)),
            "mean": float(part.mean()),
        }
    return out


def _print_block(label: str, block: dict[str, Any]) -> None:
    """One compact metrics line for the run log."""
    print(
        f"{label}: n={block['n_events']} trades={block.get('n_trades')} "
        f"net={block['mean_net_pbps']} t={block['nw_t']} "
        f"gross={block['mean_gross_pbps']} cost={block['cost_pbps_roundtrip']} "
        f"per_trade_net={block.get('mean_net_pbps_per_trade')} "
        f"hit={block['hit_rate']} sharpe={block['sharpe_ann']} "
        f"ic={block['ic_spearman']} ic_t={block['ic_nw_t']} slope={block['slope_fwd_on_r1']}",
        flush=True,
    )


def main() -> None:  # noqa: PLR0912, PLR0915
    """Compute the round-2 study and write results, figures and the event audit."""
    self_test()
    print("self-test ok", flush=True)
    t_all = time.perf_counter()
    events = prepare_events()
    degraded = load_degraded_dates()
    quality = load_quality_rules()
    roll_dates = load_roll_dates()
    fronts = load_front_contracts()
    spreads = load_spread_widths()
    print(
        "spread ticks",
        {root: round(s.quoted_spread_ticks, 4) for root, s in spreads.items()},
        flush=True,
    )
    tick_info = zt_tick_change(fronts)
    print("ZT tick change", tick_info, flush=True)

    panels: dict[str, pd.DataFrame] = {}
    funnels: dict[str, Any] = {}
    dup_counts: dict[str, int] = {}
    for root in ROOTS:
        t0 = time.perf_counter()
        panel, funnel, n_dup = assemble_root_events(
            root, events, degraded, quality, roll_dates[root], fronts
        )
        panels[root] = panel
        funnels[root] = funnel
        dup_counts[root] = n_dup
        print(f"{root} events in {time.perf_counter() - t0:.1f}s {funnel}", flush=True)

    vol, spread_history = zn_volume(events)
    zn = panels[PRIMARY_ROOT].merge(
        vol.rename("rv_1m"), left_on="session_date", right_index=True, how="left"
    )
    panels[PRIMARY_ROOT] = zn
    primary_events = primary_event_frame(zn, spreads[PRIMARY_ROOT])
    primary_events["year"] = primary_events["session_date"].map(lambda d: d.year)
    primary_events["era"] = np.where(primary_events["session_date"] < MDP2_END, "mdp2", "mdp3")

    print("pulling ZN path bars", flush=True)
    path_anchors = zn.loc[zn["in_e"], ["key", "anchor_utc"]]
    path_bars, path_dups = pull_bars(PRIMARY_ROOT, path_anchors)
    dup_counts["ZN_path_repull"] = path_dups
    paths_minute = average_price_path(path_bars, zn, bin_seconds=60)
    paths_fine = average_price_path(path_bars, zn, bin_seconds=10)
    del path_bars

    secondary: list[dict[str, Any]] = []
    for root in ROOTS:
        for horizon in HORIZONS_MIN:
            for form, k in (("continuous", None), *(("threshold", v) for v in THRESHOLDS)):
                for delta in DELTAS_S:
                    secondary.append(
                        variant_record(panels[root], spreads[root], form, k, delta, horizon)
                    )
    if len(secondary) != N_REGISTERED:
        msg = f"expected {N_REGISTERED} variants, built {len(secondary)}"
        raise RuntimeError(msg)
    dev_p = np.array([row["p_nw_development"] for row in secondary], dtype=np.float64)
    holm = holm_adjust(dev_p)
    for row, adj in zip(secondary, holm, strict=True):
        row["holm_p_development"] = float(adj)
    n_positive = sum(
        1
        for row in secondary
        if row["development"]["mean_net_pbps"] is not None
        and row["development"]["mean_net_pbps"] > 0.0
    )

    winner = best_variant(secondary)
    winner_leg = leg_frame(
        panels[str(winner["root"])],
        spreads[str(winner["root"])],
        str(winner["signal_form"]),
        None if winner["k"] is None else float(winner["k"]),
        int(winner["delta_s"]),
        int(winner["horizon_min"]),
        reversal=True,
    )
    winner_mask = (
        tradable_mask(panels[str(winner["root"])])
        & panels[str(winner["root"])]["window"].eq("development").to_numpy()
        & np.isfinite(winner_leg["net"])
    )
    sr, skew, kurt = per_event_sr(winner_leg["net"][winner_mask])
    dsr = deflated_sharpe(sr, int(winner_mask.sum()), len(secondary), skew, kurt)

    cost_spread = spreads[PRIMARY_ROOT]
    primary_blocks, _primary_p = window_metrics(
        zn, cost_spread, "continuous", None, 1, 30, reversal=True
    )
    primary_extra: dict[str, Any] = {}
    g4_blocks: dict[str, Any] = {}
    for name in WINDOW_ORDER:
        part = primary_events.loc[primary_events["window"] == name]
        part = part.loc[np.isfinite(part["net_pbps"].to_numpy(dtype=np.float64))]
        primary_extra[name] = extra_stats(part["net_pbps"].to_numpy())
        primary_extra[name]["mean_abs_position"] = (
            float(np.abs(part["position"]).mean()) if len(part) else None
        )
        primary_extra[name]["median_entry_lag_s"] = (
            float(part["entry_lag_s"].median()) if part["entry_lag_s"].notna().any() else None
        )
        primary_extra[name]["mean_net_usd"] = float(part["net_usd"].mean()) if len(part) else None
        primary_extra[name]["mean_net_yield_bp"] = (
            float(part["net_pbps"].mean()) / MOD_DURATION[PRIMARY_ROOT] if len(part) else None
        )
        g4_net = part["net_g4_pbps"].to_numpy(dtype=np.float64)
        t_g4, p_g4 = nw_mean_test(g4_net)
        g4_blocks[name] = {
            "mean_net_pbps": float(np.nanmean(g4_net)) if np.isfinite(g4_net).any() else None,
            "nw_t": t_g4,
            "p_nw": p_g4,
            "mean_unit_cost_pbps": float(part["unit_cost_g4_pbps"].mean()) if len(part) else None,
        }

    release_days = set(events["session_date"])
    trading_days = load_trading_days(PRIMARY_ROOT)
    trading_days |= {as_date(v) for v in vol.index}
    non_release_days = sorted(
        day
        for day in trading_days
        if day not in release_days
        and window_of(day) is not None
        and calendar_exclude(day, PRIMARY_ROOT, degraded, quality, roll_dates[PRIMARY_ROOT]) == ""
    )
    random_days = sorted(
        day
        for day in events["session_date"]
        if calendar_exclude(day, PRIMARY_ROOT, degraded, quality, roll_dates[PRIMARY_ROOT]) == ""
        and window_of(day) is not None
    )
    non_release_panel = build_placebo_panel(non_release_days, "non_release", fronts)
    random_panel = build_placebo_panel(random_days, "random_minute", fronts)
    placebos = placebo_rows(
        non_release_panel, cost_spread, "non_release", "continuous", None, 1, 30, reversal=True
    )
    placebos.extend(
        placebo_rows(
            random_panel, cost_spread, "random_minute", "continuous", None, 1, 30, reversal=True
        )
    )
    flip_rows, flip_checks = sign_flip_and_shuffle(primary_events)
    placebos.extend(flip_rows)
    if any(err > 1e-8 for err in flip_checks.values()):
        msg = f"sign-flip identity failed: {flip_checks}"
        raise RuntimeError(msg)

    delay_rows = delay_table(zn, cost_spread)
    kills = reversal_kills(primary_blocks, delay_rows, placebos)
    continuation, continuation_events = build_continuation(panels, spreads, non_release_panel)
    causal = causal_check(zn)
    print("causal check passed", causal["session_date"], flush=True)
    spots = spot_check_worst(primary_events)

    by_root_rows: list[dict[str, Any]] = []
    for root in ROOTS:
        for name in WINDOW_ORDER:
            mask = tradable_mask(panels[root]) & panels[root]["window"].eq(name).to_numpy()
            block = metrics_for_spec(
                panels[root], mask, spreads[root], "continuous", None, 1, 30, reversal=True
            )
            by_root_rows.append({"window": name, "root": root, **block})

    traded = primary_events.loc[np.isfinite(primary_events["net_pbps"].to_numpy(dtype=np.float64))]
    vol_rows, vol_cuts = vol_tercile_table(traded)
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    plot_cumulative(
        traded,
        FIGURE_DIR / "cumulative_net_pnl.png",
        "GK-112 primary reversal: cumulative net P&L, ZN, per eligible event",
    )
    plot_paths(
        paths_minute,
        FIGURE_DIR / "price_path_by_sign.png",
        x_col="bin_s",
        x_label="Minutes after 08:30 ET",
        title="ZN average path around the release, by the sign of the first minute",
    )
    plot_fine_path(paths_fine, FIGURE_DIR / "path_first_five_minutes_dev.png")
    cont_traded = continuation_events.loc[
        np.isfinite(continuation_events["net_pbps"].to_numpy(dtype=np.float64))
        & ~continuation_events["burn_in"].to_numpy()
    ]
    plot_cumulative(
        cont_traded,
        FIGURE_DIR / "continuation_cumulative_net_pnl.png",
        (
            "GK-112C continuation "
            f"{continuation['chosen']['signal_form']} h={continuation['chosen']['horizon_min']}m "
            f"delta={continuation['chosen']['delta_s']}s: cumulative net P&L, ZN"
        ),
    )

    pooled_mask = traded["window"].isin(["development", "validation"]).to_numpy()
    pooled = summarize(
        traded.loc[pooled_mask, "net_pbps"].to_numpy(),
        traded.loc[pooled_mask, "gross_pbps"].to_numpy(),
        traded.loc[pooled_mask, "minus_z1"].to_numpy(),
        traded.loc[pooled_mask, "fwd_pbps"].to_numpy(),
        traded.loc[pooled_mask, "r1_pbps"].to_numpy(),
        [as_date(v) for v in traded.loc[pooled_mask, "session_date"]],
        traded.loc[pooled_mask, "position"].to_numpy(),
        traded.loc[pooled_mask, "unit_cost_pbps"].to_numpy(),
    )
    dev_mean = primary_blocks["development"]["mean_net_pbps"]
    val_mean = primary_blocks["validation"]["mean_net_pbps"]
    dev_t = primary_blocks["development"]["nw_t"]
    n_holm = int(np.sum(holm <= HOLM_ALPHA))
    results: dict[str, Any] = {
        "signal": "GK-112",
        "researcher": "grok",
        "round": 2,
        "primary_spec": {
            "root": PRIMARY_ROOT,
            "horizon_min": 30,
            "delta_s": 1,
            "signal_form": "continuous",
            "direction": "reversal",
            "cost_model": (
                "one full quoted spread in ticks, measured on 2025-11-28 onward release "
                "mornings, plus USD 2.50, converted at each event's entry price with that "
                "date's front-contract min_price_increment; zero base slippage"
            ),
            "means": "per eligible event, flats included; per-trade means are alongside",
        },
        "development": primary_blocks["development"],
        "validation": primary_blocks["validation"],
        "seen": primary_blocks["seen"],
        "kill_criteria": kills,
        "continuation": continuation,
        "secondary": secondary,
        "placebos": placebos,
        "delay_decay": delay_rows,
        "by_kind": slice_table(traded, "kinds"),
        "by_root": by_root_rows,
        "by_year": slice_table(traded, "year"),
        "by_vol_tercile": vol_rows,
        "vol_tercile_cuts_development": vol_cuts,
        "by_era": slice_table(traded, "era"),
        "n_variants_evaluated": len(secondary),
        "multiple_testing": {
            "family": "6 roots x 3 horizons x 4 signal forms x 3 deltas",
            "n_family": len(secondary),
            "includes_primary_cell": True,
            "holm_alpha": HOLM_ALPHA,
            "holm_n_rejected_development": n_holm,
            "n_positive_development_mean": n_positive,
            "selection_rule": "maximum annualised Sharpe on development; tie-break mean net P&L",
            "best_variant": {
                "root": winner.get("root"),
                "horizon_min": winner.get("horizon_min"),
                "delta_s": winner.get("delta_s"),
                "signal_form": winner.get("signal_form"),
                "k": winner.get("k"),
                "development": winner.get("development"),
                "validation": winner.get("validation"),
                "deflated_sharpe": dsr,
                "skew": skew,
                "kurtosis": kurt,
            },
        },
        "causal_check": causal,
        "spot_checks": spots,
        "pooled_development_validation": pooled,
        "g4_stress": g4_blocks,
        "primary_extra": primary_extra,
        "diagnostics": {
            "funnels": funnels,
            "duplicate_bar_timestamps": dup_counts,
            "sign_flip_max_abs_error": flip_checks,
            "spread_history_zn": spread_history,
            "unit_cost_pbps_by_window": _cost_quantiles(traded),
            "zt_tick_change": tick_info,
            "spreads": {
                root: {
                    "quoted_spread_ticks": s.quoted_spread_ticks,
                    "n_quotes": s.n_quotes,
                    "n_nonpositive": s.n_nonpositive,
                    "sample_median_mid": s.sample_median_mid,
                }
                for root, s in spreads.items()
            },
            "n_non_release_days": len(non_release_days),
            "n_random_minute_days": len(random_days),
            "second_release_inside_hold": 0,
            "holdout_present": False,
            "dev_mean_net_pbps": dev_mean,
            "val_mean_over_dev_mean": (
                None
                if dev_mean in (None, 0) or val_mean is None
                else float(val_mean) / float(dev_mean)
            ),
            "dev_nw_t": dev_t,
            "quality_exclude_includes_2014_10_03": date(2014, 10, 3)
            in quality.exclude.get("*", set()),
            "tn_separate_through": "2016-01-11",
        },
    }
    payload = jsonable(results)
    (OUT_DIR / "results.json").write_text(json.dumps(payload, indent=1) + "\n")
    keep = [
        "session_date",
        "window",
        "kinds",
        "r1_pbps",
        "sigma_pbps",
        "z1",
        "position",
        "p_minus",
        "p1",
        "pin_d1_h30",
        "pout_d1_h30",
        "fwd_pbps",
        "gross_pbps",
        "net_pbps",
        "net_g4_pbps",
        "unit_cost_pbps",
        "tick_points",
        "rv_1m",
        "era",
        "year",
        "entry_lag_s",
        "burn_in",
        "scale_floored",
        "scale_incomplete",
        "pre_symbol",
        "key",
        "anchor_utc",
    ]
    audit = primary_events.loc[
        primary_events["in_e"], [c for c in keep if c in primary_events.columns]
    ]
    audit.to_parquet(OUT_DIR / "zn_primary_events.parquet", index=False)
    print(f"wrote results in {time.perf_counter() - t_all:.1f}s", flush=True)
    for name in WINDOW_ORDER:
        _print_block(f"PRIMARY {name}", primary_blocks[name])
    print(
        "KILLS",
        {key: value.get("fired", value.get("status")) for key, value in kills.items()},
        flush=True,
    )
    print(
        "BEST",
        winner.get("root"),
        winner.get("signal_form"),
        winner.get("k"),
        "h",
        winner.get("horizon_min"),
        "d",
        winner.get("delta_s"),
        "sharpe",
        winner.get("development", {}).get("sharpe_ann"),
        "dsr",
        dsr,
        "positive_cells",
        n_positive,
        "holm_rejected",
        n_holm,
        flush=True,
    )
    chosen = continuation["chosen"]
    print(
        "CONTINUATION chosen",
        chosen["signal_form"],
        chosen["k"],
        "h",
        chosen["horizon_min"],
        "d",
        chosen["delta_s"],
        flush=True,
    )
    _print_block("CONT dev", chosen["development"])
    _print_block("CONT val", chosen["validation"])
    _print_block("CONT seen", chosen["seen"])
    print(
        "CONT kills",
        {
            key: value.get("fired", value.get("status"))
            for key, value in continuation["kills"].items()
        },
        "n_variants",
        continuation["n_variants_evaluated"],
        "dsr",
        continuation["deflated_sharpe_selection_family"],
        flush=True,
    )
    for row in continuation["selection_grid"]:
        dev = row["development"]
        val = row["validation"]
        print(
            f"GRID {row['signal_form']} k={row['k']} h={row['horizon_min']} d={row['delta_s']} "
            f"dev_n={dev['n_events']} dev_net={dev['mean_net_pbps']} dev_t={dev['nw_t']} "
            f"dev_sharpe={dev['sharpe_ann']} dev_gross={dev['mean_gross_pbps']} "
            f"val_net={val['mean_net_pbps']} val_t={val['nw_t']} val_n={val['n_events']}",
            flush=True,
        )
    for row in continuation["root_checks"]:
        dev = row["development"]
        print(
            f"ROOT {row['root']} dev_net={dev['mean_net_pbps']} "
            f"dev_t={dev['nw_t']} n={dev['n_events']}",
            flush=True,
        )
    late = continuation["late_entry"]["development"]
    print(f"LATE dev_net={late['mean_net_pbps']} t={late['nw_t']} n={late['n_events']}", flush=True)
    for row in continuation["long_holds"]:
        dev = row["development"]
        print(
            f"LONG h={row['horizon_min']} dev_net={dev['mean_net_pbps']} t={dev['nw_t']}",
            flush=True,
        )
    print("EXT", continuation["incremental_extension_to_30min"], flush=True)
    print("G4 cont", continuation["g4_development"], flush=True)
    print("SPOTS", spots, flush=True)
    print("VOL cuts", vol_cuts, flush=True)
    print("FUNNEL ZN", funnels["ZN"], flush=True)
    print("UNIT COST", results["diagnostics"]["unit_cost_pbps_by_window"], flush=True)


if __name__ == "__main__":
    try:
        if "--self-test" in sys.argv:
            self_test()
            print("self-test ok")
        else:
            main()
    finally:
        shutil.rmtree(_MPL_DIR, ignore_errors=True)
