"""AUC-1 Treasury auction price pressure, grok study, round 2.

Recomputes the pre-registered trade in ``research/signals/AUC-1/README.md`` from the
study extract, including the 2026-11-30 amendments. Development is 2010-06-07..2018-12-31.
Validation is 2019-01-01..2024-07-31. Nothing on or after 2024-08-01 is read. A value at
time t uses only bars timestamped at or before the trade that fills t, and auction results
are not read by the primary trade or by the AUC-1b calendar rule.

Round 2 also searches 50 AUC-1b variants and selects one on the development window only.

Run from the repo root::

    .venv/bin/python research/signals/AUC-1/grok/study.py
"""

from __future__ import annotations

import json
import math
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from ustalpha.studies import auc1

OUT = Path(__file__).resolve().parent
NY = "America/New_York"
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
PRIMARY_ROOT: dict[int, str] = {5: "ZF", 7: "ZN", 10: "ZN", 20: "ZB", 30: "UB"}
SECONDARY_MAP: tuple[tuple[int, str], ...] = (
    (2, "ZT"),
    (3, "ZT"),
    (5, "ZF"),
    (7, "ZN"),
    (10, "ZN"),
    (10, "TN"),
    (30, "UB"),
    (30, "ZB"),
)
DURATION: dict[str, float] = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
POINT_VALUE: dict[str, float] = {
    "ZT": 2000.0,
    "ZF": 1000.0,
    "ZN": 1000.0,
    "TN": 1000.0,
    "ZB": 1000.0,
    "UB": 1000.0,
}
FEE_USD = 2.50
SAMPLE_START = date(2010, 6, 7)
SAMPLE_END = date(2024, 7, 31)
DEV_END = date(2018, 12, 31)
VAL_START = date(2019, 1, 1)
TN_START = date(2016, 1, 12)
MDP2_END = date(2015, 11, 20)
LATE_DEV_START = date(2015, 1, 1)
SMALL_VALUE_TEST_DAY = date(2021, 12, 2)
SMALL_VALUE_TEST_TENOR = 20
LOOK_MIN = 5
PRIMARY_TENORS = (5, 7, 10, 20, 30)
LEGS = ("pre", "post", "both")
WINDOW_MINS = (30, 60, 120, 180)
POST_STARTS = (2, 5, 10)
# 8 maps x 4 windows x (1 pre-only + 3 post + 3 both). Pre-only does not use the post start.
N_GRID_CELLS = 224
N_CONDITIONERS = 4
N_FAMILY = N_GRID_CELLS + N_CONDITIONERS
# AUC-1b: 5 sleeves x (pre x 2 widths + post x 2 x 2 + both x 2 x 2) = 50.
AUC1B_SLEEVES: dict[str, tuple[tuple[int, str], ...]] = {
    "A_no7": ((5, "ZF"), (10, "ZN"), (20, "ZB"), (30, "UB")),
    "B_closest": ((5, "ZF"), (10, "TN"), (20, "ZB"), (30, "UB")),
    "C_30y_ub": ((30, "UB"),),
    "D_10y_ub_30y_ub": ((10, "UB"), (30, "UB")),
    "E_10y_closest_30y_ub": ((10, "TN"), (30, "UB")),
}
AUC1B_WIDTHS = (60, 180)
AUC1B_POST_STARTS = (2, 5)
AUC1B_MIN_N = 40
AUC1B_MIN_LATE_N = 20
AUC1B_N_VARIANTS = 50
COMPACT_KEYS = (
    "n_auctions",
    "mean_gross_bp",
    "gross_nw_t",
    "mean_net_bp",
    "nw_t",
    "mean_cost_bp",
)
RESULT_FIELDS = (
    "offering_amt",
    "total_tendered",
    "total_accepted",
    "bid_to_cover_ratio",
    "high_yield",
    "avg_med_yield",
    "low_yield",
    "int_rate",
    "primary_dealer_accepted",
    "direct_bidder_accepted",
    "indirect_bidder_accepted",
    "soma_accepted",
)
STAT_KEYS = (
    "n_auctions",
    "n_days",
    "mean_net_bp",
    "median_net_bp",
    "nw_t",
    "day_cluster_t",
    "hit_rate",
    "sharpe_ann",
    "mean_gross_bp",
    "gross_nw_t",
    "mean_pre_leg_bp",
    "pre_leg_nw_t",
    "mean_post_leg_bp",
    "post_leg_nw_t",
    "mean_cost_bp",
)


def optional_date(value: object) -> date | None:
    """``value`` as a date, or None when it is missing."""
    if value is None:
        return None
    try:
        missing = bool(pd.isna(value))
    except (TypeError, ValueError):
        missing = False
    if missing:
        return None
    return as_date(value)


def as_date(value: object) -> date:
    """Calendar date. Timezone-aware values are read as UTC dates, not New York dates."""
    if isinstance(value, date) and not isinstance(value, pd.Timestamp):
        return value
    stamp = pd.Timestamp(value)  # type: ignore[arg-type]
    if stamp.tzinfo is not None:
        stamp = stamp.tz_convert("UTC")
    return stamp.date()


def clock_utc(day: date, hour: int, minute: int) -> pd.Timestamp:
    """New York clock time on ``day`` as a UTC timestamp. The clock is never a DST gap."""
    naive = pd.Timestamp(year=day.year, month=day.month, day=day.day, hour=hour, minute=minute)
    return naive.tz_localize(NY).tz_convert("UTC")


def window_name(day: date) -> str | None:
    """Development, validation, or none when ``day`` is outside both windows."""
    if SAMPLE_START <= day <= DEV_END:
        return "development"
    if VAL_START <= day <= SAMPLE_END:
        return "validation"
    return None


def nw_lag(n: int) -> int:
    """Newey-West lag floor(4 * (T / 100) ** (2/9)), capped so each lag has two points.

    This is the lag in FRBNY Staff Report 1188. T is the number of auctions in the series.
    """
    if n < 3:
        return 0
    raw = math.floor(4.0 * (n / 100.0) ** (2.0 / 9.0))
    return max(0, min(raw, n - 2))


def nw_t(values: np.ndarray) -> float:
    """Newey-West t statistic of the mean. Divisor T, Bartlett weights, two-sided use later.

    Returns NaN when fewer than three finite observations are left or the long-run variance
    is not positive. The series is already in auction-time order.
    """
    series = np.asarray(values, dtype=np.float64)
    series = series[np.isfinite(series)]
    n = int(series.size)
    if n < 3:
        return math.nan
    lags = nw_lag(n)
    error = series - series.mean()
    long_run = float(error @ error / n)
    for lag in range(1, lags + 1):
        weight = 1.0 - lag / (lags + 1.0)
        long_run += 2.0 * weight * float(error[lag:] @ error[:-lag]) / n
    if long_run <= 0.0:
        return math.nan
    return float(series.mean() / math.sqrt(long_run / n))


def two_sided_p(t_stat: float) -> float:
    """Two-sided normal p-value of a Newey-West t. The statistic is asymptotic, not Student-t."""
    if not math.isfinite(t_stat):
        return math.nan
    return float(2.0 * stats.norm.sf(abs(t_stat)))


def holm_adjust(p_values: np.ndarray) -> np.ndarray:
    """Holm step-down adjusted p-values, same order as ``p_values``. Non-finite inputs become 1."""
    raw = np.asarray(p_values, dtype=np.float64)
    safe = np.clip(np.where(np.isfinite(raw), raw, 1.0), 0.0, 1.0)
    order = np.argsort(safe, kind="mergesort")
    adjusted = np.empty(safe.size, dtype=np.float64)
    running = 0.0
    m = int(safe.size)
    for rank, idx in enumerate(order):
        running = max(running, (m - rank) * float(safe[idx]))
        adjusted[idx] = min(1.0, running)
    return adjusted


def deflated_sharpe(
    sharpe: float,
    n_obs: int,
    n_trials: int,
    skew: float,
    kurtosis: float,
    *,
    sr_variance: float,
) -> dict[str, float | int | None]:
    """Bailey and Lopez de Prado (2014) deflated Sharpe probability.

    ``sharpe`` is mean/sd of the selected trial's per-auction P&L, not an annualised
    Sharpe. ``kurtosis`` is Pearson (normal = 3) of that same series. ``sr_variance``
    is the cross-sectional variance of the per-event Sharpes of the trials, and it
    replaces the theoretical null variance ``1 / (T - 1)`` inside the expected-maximum
    Sharpe. ``n_trials`` is N in that formula.
    """
    payload: dict[str, float | int | None] = {
        "sr_per_event": sharpe,
        "sr0": None,
        "dsr": None,
        "n_obs": n_obs,
        "n_trials": n_trials,
        "skew": skew,
        "kurtosis_pearson": kurtosis,
        "sr_cross_section_var": sr_variance,
    }
    if (
        n_obs < 10
        or n_trials < 2
        or not math.isfinite(sharpe)
        or not math.isfinite(skew)
        or not math.isfinite(kurtosis)
        or not math.isfinite(sr_variance)
        or sr_variance <= 0.0
    ):
        return payload
    euler = 0.5772156649015329
    z1 = float(stats.norm.ppf(1.0 - 1.0 / n_trials))
    z2 = float(stats.norm.ppf(1.0 - 1.0 / (n_trials * math.e)))
    sr0 = float(math.sqrt(sr_variance) * ((1.0 - euler) * z1 + euler * z2))
    inside = 1.0 - skew * sharpe + ((kurtosis - 1.0) / 4.0) * sharpe**2
    payload["sr0"] = sr0
    if inside <= 0.0:
        return payload
    z_stat = (sharpe - sr0) * math.sqrt(n_obs - 1) / math.sqrt(inside)
    payload["dsr_z"] = float(z_stat)
    payload["dsr"] = float(stats.norm.cdf(z_stat))
    return payload


def sharpe_cross_section_var(values: list[object]) -> tuple[float, int]:
    """Sample variance of finite per-event Sharpes, and how many entered it.

    The variance uses the unbiased divisor (N - 1). Non-finite Sharpes are left out
    of the variance and are still counted in the trial total N passed separately.
    """
    clean = [float(v) for v in values if _finite_number(v) is not None]
    if len(clean) < 2:
        return math.nan, len(clean)
    return float(np.var(np.asarray(clean, dtype=np.float64), ddof=1)), len(clean)


def _finite_number(value: object) -> float | None:
    """``value`` as a finite float, or None."""
    if value is None or isinstance(value, bool):
        return None
    if not isinstance(value, (int, float, np.floating, np.integer)):
        return None
    number = float(value)
    if not math.isfinite(number):
        return None
    return number


def is_small_value_test(day: date, tenor: int) -> bool:
    """True for the 2021-12-02 20-year reopening.

    Date and tenor are known before the auction. The USD 25 million offering is not
    read here, so poisoning result fields cannot put the auction back into the trade.
    The offering on this row of the calendar is USD 25,000,000.
    """
    return day == SMALL_VALUE_TEST_DAY and tenor == SMALL_VALUE_TEST_TENOR


def per_event_sr(net: np.ndarray) -> tuple[float, float, float]:
    """Mean/sd, unbiased skew and Pearson kurtosis of one net-P&L sample."""
    clean = np.asarray(net, dtype=np.float64)
    clean = clean[np.isfinite(clean)]
    if clean.size < 10 or float(clean.std(ddof=1)) == 0.0:
        return math.nan, math.nan, math.nan
    sr = float(clean.mean() / clean.std(ddof=1))
    skew = float(stats.skew(clean, bias=False))
    kurt = float(stats.kurtosis(clean, fisher=False, bias=False))
    return sr, skew, kurt


def hac_diff(y: np.ndarray, high: np.ndarray) -> tuple[float, float, int]:
    """HAC slope of ``y`` on a high/low dummy. Returns (coefficient, t, n).

    The coefficient is the high-group mean minus the low-group mean. Lags match
    :func:`nw_lag`. ``use_correction`` is off so a constant-only regression matches
    :func:`nw_t`.
    """
    target = np.asarray(y, dtype=np.float64)
    flag = np.asarray(high, dtype=np.float64)
    mask = np.isfinite(target) & np.isfinite(flag)
    target = target[mask]
    flag = flag[mask]
    n = int(target.size)
    if n < 10 or float(flag.min()) == float(flag.max()):
        return math.nan, math.nan, n
    design = np.column_stack([np.ones(n), flag])
    fit = sm.OLS(target, design).fit(
        cov_type="HAC", cov_kwds={"maxlags": nw_lag(n), "use_correction": False}
    )
    return float(fit.params[1]), float(fit.tvalues[1]), n


def cost_bp(
    entry_price: np.ndarray,
    tick_points: np.ndarray,
    point_value: np.ndarray,
    duration: np.ndarray,
    tick_mult: float = 1.0,
) -> np.ndarray:
    """One-leg round-trip cost in yield-equivalent bp, at each row's own entry price.

    Dollar cost is ``tick_mult`` ticks plus USD 2.50. That is converted to points with the
    contract point value, to price bps at ``entry_price``, then divided by duration.
    The fee does not scale with ``tick_mult`` (the 1.5-tick stress widens the tick only).
    """
    px = np.asarray(entry_price, dtype=np.float64)
    tick = np.asarray(tick_points, dtype=np.float64)
    pv = np.asarray(point_value, dtype=np.float64)
    dur = np.asarray(duration, dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = 1e4 * (tick_mult * tick + FEE_USD / pv) / px / dur
    bad = ~(
        np.isfinite(px)
        & (px > 0.0)
        & np.isfinite(tick)
        & (tick > 0.0)
        & np.isfinite(pv)
        & (pv > 0.0)
        & np.isfinite(dur)
        & (dur > 0.0)
    )
    return np.where(bad, np.nan, out)


def leg_returns(entry: np.ndarray, exit_: np.ndarray) -> np.ndarray:
    """Price return in bps, ``1e4 * (exit - entry) / entry``. Positive when the future rallies."""
    px0 = np.asarray(entry, dtype=np.float64)
    px1 = np.asarray(exit_, dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = 1e4 * (px1 - px0) / px0
    bad = ~(np.isfinite(px0) & (px0 > 0.0) & np.isfinite(px1))
    return np.where(bad, np.nan, out)


def attach_primary_pnl(frame: pd.DataFrame, tick_mult: float = 1.0) -> pd.DataFrame:
    """Add primary-trade P&L columns. Does not read auction result fields.

    Pre-leg is short from ``pre_e_180`` to ``pre_x``. Post-leg is long from ``post_e_5``
    to ``post_x_5_180``. Gross yield bp is ``(-r_pre + r_post) / duration``.
    """
    out = frame.copy()
    r_pre = leg_returns(out["pre_e_180"].to_numpy(), out["pre_x"].to_numpy())
    r_post = leg_returns(out["post_e_5"].to_numpy(), out["post_x_5_180"].to_numpy())
    dur = out["duration"].to_numpy(dtype=np.float64)
    out["r_pre_pbps"] = r_pre
    out["r_post_pbps"] = r_post
    out["pre_leg_bp"] = -r_pre / dur
    out["post_leg_bp"] = r_post / dur
    out["gross_bp"] = out["pre_leg_bp"] + out["post_leg_bp"]
    out["gross_pbps"] = -r_pre + r_post
    c_pre = cost_bp(
        out["pre_e_180"].to_numpy(),
        out["tick_points"].to_numpy(),
        out["point_value"].to_numpy(),
        dur,
        tick_mult,
    )
    c_post = cost_bp(
        out["post_e_5"].to_numpy(),
        out["tick_points"].to_numpy(),
        out["point_value"].to_numpy(),
        dur,
        tick_mult,
    )
    out["cost_pre_bp"] = c_pre
    out["cost_post_bp"] = c_post
    out["cost_bp"] = c_pre + c_post
    out["net_bp"] = out["gross_bp"] - out["cost_bp"]
    point = out["point_value"].to_numpy(dtype=np.float64)
    tick = out["tick_points"].to_numpy(dtype=np.float64)
    gross_usd = (
        -(out["pre_x"].to_numpy() - out["pre_e_180"].to_numpy())
        + (out["post_x_5_180"].to_numpy() - out["post_e_5"].to_numpy())
    ) * point
    out["gross_usd"] = gross_usd
    out["net_usd"] = gross_usd - 2.0 * (tick_mult * tick * point + FEE_USD)
    return out


def day_cluster_t(frame: pd.DataFrame, column: str = "net_bp") -> float:
    """T of the per-auction mean with standard errors clustered by New York session.

    Same-day tenors share the clock, so the auction-level Newey-West t can overstate
    precision. Clustering is a diagnostic. The pre-registered t is :func:`nw_t`.
    """
    if frame.empty or column not in frame.columns:
        return math.nan
    y = frame[column].to_numpy(dtype=np.float64)
    groups = np.asarray([as_date(v).isoformat() for v in frame["d"].tolist()])
    mask = np.isfinite(y)
    y = y[mask]
    groups = groups[mask]
    n = int(y.size)
    if n < 3 or int(pd.unique(groups).size) < 2:
        return math.nan
    fit = sm.OLS(y, np.ones((n, 1))).fit(
        cov_type="cluster", cov_kwds={"groups": groups, "use_correction": True}
    )
    return float(fit.tvalues[0])


def auctions_per_year(days: list[date]) -> float:
    """Eligible auctions divided by the span from the first auction to the last."""
    if not days:
        return math.nan
    span = (max(days) - min(days)).days / 365.25
    if span <= 0.0:
        return float(len(days))
    return float(len(days) / span)


def summarise(frame: pd.DataFrame) -> dict[str, float | int | None]:
    """Headline statistics. Means are per auction. ``nw_t`` is the t of net P&L.

    The frame must already be the eligible set. Rows are ordered by date then tenor
    before the Newey-West statistic, so the lag sees neighbouring auctions.
    """
    empty: dict[str, float | int | None] = {
        key: (0 if key == "n_auctions" else None) for key in STAT_KEYS
    }
    if frame.empty:
        return empty
    ordered = frame.sort_values(["d", "tenor_years"], kind="mergesort")
    net = ordered["net_bp"].to_numpy(dtype=np.float64)
    gross = ordered["gross_bp"].to_numpy(dtype=np.float64)
    pre = ordered["pre_leg_bp"].to_numpy(dtype=np.float64)
    post = ordered["post_leg_bp"].to_numpy(dtype=np.float64)
    cost = ordered["cost_bp"].to_numpy(dtype=np.float64)
    finite = np.isfinite(net) & np.isfinite(gross) & np.isfinite(pre) & np.isfinite(post)
    if int(finite.sum()) == 0:
        return empty
    net, gross, pre, post, cost = (
        net[finite],
        gross[finite],
        pre[finite],
        post[finite],
        cost[finite],
    )
    days = [as_date(v) for v in ordered.loc[finite, "d"].tolist()]
    per_year = auctions_per_year(days)
    std = float(np.std(net, ddof=1)) if net.size > 1 else math.nan
    sharpe = (
        float(net.mean() / std * math.sqrt(per_year))
        if std > 0.0 and math.isfinite(per_year)
        else math.nan
    )
    return {
        "n_auctions": int(net.size),
        "n_days": len(set(days)),
        "mean_net_bp": float(net.mean()),
        "median_net_bp": float(np.median(net)),
        "nw_t": nw_t(net),
        "day_cluster_t": day_cluster_t(ordered.loc[finite]),
        "hit_rate": float(np.mean(net > 0.0)),
        "sharpe_ann": sharpe,
        "mean_gross_bp": float(gross.mean()),
        "gross_nw_t": nw_t(gross),
        "mean_pre_leg_bp": float(pre.mean()),
        "pre_leg_nw_t": nw_t(pre),
        "mean_post_leg_bp": float(post.mean()),
        "post_leg_nw_t": nw_t(post),
        "mean_cost_bp": float(cost.mean()),
    }


def causal_trail(values: np.ndarray, window: int, how: str) -> np.ndarray:
    """Statistic of the previous ``window`` finite values, excluding the current row.

    ``how`` is ``mean`` or ``median``. Today's value is appended to the history only
    after the statistic is stored, so the cut does not use the auction it classifies.
    """
    series = np.asarray(values, dtype=np.float64)
    out = np.full(series.size, np.nan)
    history: list[float] = []
    for i, value in enumerate(series):
        if len(history) >= window:
            block = np.asarray(history[-window:], dtype=np.float64)
            out[i] = float(block.mean()) if how == "mean" else float(np.median(block))
        if math.isfinite(float(value)):
            history.append(float(value))
    return out


def causal_expanding_median(values: np.ndarray) -> np.ndarray:
    """Median of earlier finite values, excluding the current row."""
    series = np.asarray(values, dtype=np.float64)
    out = np.full(series.size, np.nan)
    history: list[float] = []
    for i, value in enumerate(series):
        if history:
            out[i] = float(np.median(np.asarray(history, dtype=np.float64)))
        if math.isfinite(float(value)):
            history.append(float(value))
    return out


def dealer_share(primary: float, total: float, soma: float) -> float:
    """Primary-dealer accepted divided by competitive accepted (total minus SOMA)."""
    denom = total - soma
    if not math.isfinite(denom) or denom <= 0.0 or not math.isfinite(primary):
        return math.nan
    return float(primary / denom)


def label_spec() -> list[tuple[str, int, int, str]]:
    """Clock labels: name, New York hour, minute, and whether the fill is first or last."""
    rows: list[tuple[str, int, int, str]] = [
        ("pre_e_180", 10, 0, "first"),
        ("pre_e_120", 11, 0, "first"),
        ("pre_e_60", 12, 0, "first"),
        ("pre_e_30", 12, 30, "first"),
        ("pre_x", 12, 59, "last"),
        ("post_e_2", 13, 2, "first"),
        ("post_e_5", 13, 5, "first"),
        ("post_e_10", 13, 10, "first"),
        ("post_e_15", 13, 15, "first"),
    ]
    for start in POST_STARTS:
        for width in WINDOW_MINS:
            total = 13 * 60 + start + width
            hour, minute = divmod(total, 60)
            rows.append((f"post_x_{start}_{width}", hour, minute, "last"))
    return rows


def build_requests(days: list[date], look_min: int | None) -> pd.DataFrame:
    """One ``[start, end)`` window per date and label.

    ``look_min`` None means the rest of the session on the correct side of the clock,
    which is the exact first-trade / last-trade definition.
    """
    spec = label_spec()
    records: list[dict[str, Any]] = []
    for day in days:
        session_start = clock_utc(day, 9, 45)
        session_end = clock_utc(day, 16, 30)
        for name, hour, minute, side in spec:
            stamp = clock_utc(day, hour, minute)
            if look_min is None:
                start, end = (stamp, session_end) if side == "first" else (session_start, stamp)
            elif side == "first":
                start = stamp
                end = min(stamp + pd.Timedelta(minutes=look_min), session_end)
            else:
                start = max(stamp - pd.Timedelta(minutes=look_min), session_start)
                end = stamp
            if start >= end:
                continue
            records.append(
                {
                    "key": f"{day.isoformat()}|{name}",
                    "d": day,
                    "label": name,
                    "side": side,
                    "t": stamp,
                    "start": start,
                    "end": end,
                }
            )
    return pd.DataFrame(records)


def reduce_quotes(bars: pd.DataFrame, requests: pd.DataFrame) -> pd.DataFrame:
    """Entry open of the first bar, or exit close of the last bar, one row per key."""
    if bars.empty:
        return pd.DataFrame(columns=["key", "price", "ts", "instrument_id", "symbol"])
    side = requests.set_index("key")["side"]
    ordered = bars.sort_values(["key", "ts"], kind="mergesort")
    first_keys = set(side.index[side.eq("first")])
    last_keys = set(side.index[side.eq("last")])
    parts: list[pd.DataFrame] = []
    if first_keys:
        parts.append(
            ordered.loc[ordered["key"].isin(first_keys)].groupby("key", sort=False).head(1)
        )
    if last_keys:
        parts.append(ordered.loc[ordered["key"].isin(last_keys)].groupby("key", sort=False).tail(1))
    picked = pd.concat(parts, ignore_index=True)
    is_first = picked["key"].map(side).eq("first").to_numpy()
    price = np.where(
        is_first,
        picked["open"].to_numpy(dtype=np.float64),
        picked["close"].to_numpy(dtype=np.float64),
    )
    return pd.DataFrame(
        {
            "key": picked["key"].astype(str).to_numpy(),
            "price": price,
            "ts": picked["ts"].to_numpy(),
            "instrument_id": picked["instrument_id"].to_numpy(),
            "symbol": picked["symbol"].astype(str).to_numpy(),
        }
    )


def _fetch_days(root: str, days: list[date]) -> pd.DataFrame:
    """Prices for one root on one list of days. The caller batches by year."""
    tight = build_requests(days, LOOK_MIN)
    bars = auc1.bars_1s_windows(root, tight[["key", "start", "end"]])
    got = reduce_quotes(bars, tight)
    if not got.empty:
        got["key"] = got["key"].astype(str)
    have = set(got["key"]) if not got.empty else set()
    missing = sorted(set(tight["key"].astype(str)) - have)
    print(
        f"{root} {days[0].year} tight rows {len(bars)} keys {tight['key'].nunique()} "
        f"missing {len(missing)}",
        flush=True,
    )
    del bars
    if missing:
        wide = build_requests(days, None)
        wide = wide.loc[wide["key"].astype(str).isin(missing)]
        extra_bars = auc1.bars_1s_windows(root, wide[["key", "start", "end"]])
        extra = reduce_quotes(extra_bars, wide)
        got = pd.concat([got, extra], ignore_index=True)
        print(
            f"{root} {days[0].year} fallback rows {len(extra_bars)} recovered {len(extra)}",
            flush=True,
        )
        del extra_bars
    if got.empty:
        return pd.DataFrame()
    meta = tight[["key", "d", "label", "t"]].drop_duplicates("key")
    meta["key"] = meta["key"].astype(str)
    got["key"] = got["key"].astype(str)
    got = got.merge(meta, on="key", how="left", validate="many_to_one")
    got["root"] = root
    return got


def fetch_root_prices(root: str, days: list[date]) -> pd.DataFrame:
    """First/last trade prices for every label on ``days``.

    A five-minute window is queried first, one calendar year at a time. Keys that miss
    are queried again over the rest of that session, so a quiet stretch cannot drop a
    real trade. The five-minute query is only a search limit: the price is still the
    first or last trade at the clock.
    """
    if not days:
        return pd.DataFrame()
    parts: list[pd.DataFrame] = []
    by_year: dict[int, list[date]] = {}
    for day in days:
        by_year.setdefault(day.year, []).append(day)
    for year in sorted(by_year):
        chunk = _fetch_days(root, by_year[year])
        if not chunk.empty:
            parts.append(chunk)
    if not parts:
        return pd.DataFrame()
    return pd.concat(parts, ignore_index=True)


def prices_wide(long: pd.DataFrame) -> pd.DataFrame:
    """One row per date, with a price column and a timestamp column per label."""
    if long.empty:
        return pd.DataFrame()
    if long.duplicated(["d", "label"]).any():
        msg = "two prices for the same root, date and clock"
        raise RuntimeError(msg)
    price = long.pivot_table(index="d", columns="label", values="price", aggfunc="first")
    when = long.pivot_table(index="d", columns="label", values="ts", aggfunc="first")
    ident = long.pivot_table(index="d", columns="label", values="instrument_id", aggfunc="first")
    symbol = long.pivot_table(index="d", columns="label", values="symbol", aggfunc="first")
    price.columns = [f"px_{c}" for c in price.columns]
    when.columns = [f"ts_{c}" for c in when.columns]
    ident.columns = [f"id_{c}" for c in ident.columns]
    symbol.columns = [f"sym_{c}" for c in symbol.columns]
    wide = pd.concat([price, when, ident, symbol], axis=1).reset_index()
    return wide


def load_ticks() -> pd.DataFrame:
    """Front-contract tick on each session. Match id, symbol and the life of the definition.

    CME reuses ``instrument_id``. A definition counts only when the session date sits
    inside ``first_seen``..``last_seen`` and the raw symbol matches the roll.
    """
    study = auc1.study_dir()
    rolls = pd.read_parquet(
        study / "rolls.parquet", columns=["root", "session_date", "front_id", "front_symbol"]
    )
    inst = pd.read_parquet(
        study / "instruments.parquet",
        columns=[
            "instrument_id",
            "raw_symbol",
            "root",
            "instrument_class",
            "min_price_increment",
            "first_seen",
            "last_seen",
        ],
    )
    inst = inst.loc[inst["root"].isin(ROOTS) & inst["instrument_class"].eq("F")].copy()
    inst["seen0"] = pd.to_datetime(inst["first_seen"], utc=True).dt.date
    inst["seen1"] = pd.to_datetime(inst["last_seen"], utc=True).dt.date
    rolls = rolls.copy()
    rolls["d"] = rolls["session_date"].map(as_date)
    merged = rolls.merge(
        inst,
        left_on=["front_id", "front_symbol", "root"],
        right_on=["instrument_id", "raw_symbol", "root"],
        how="left",
    )
    in_life = (
        merged["seen0"].notna()
        & (merged["d"] >= merged["seen0"])
        & (merged["d"] <= merged["seen1"])
    )
    matched = merged.loc[
        in_life, ["root", "d", "front_id", "front_symbol", "min_price_increment"]
    ].copy()
    matched = matched.rename(
        columns={
            "min_price_increment": "tick_points",
            "front_symbol": "roll_symbol",
            "front_id": "roll_id",
        }
    )
    if matched.duplicated(["root", "d"]).any():
        msg = "more than one in-life tick for a root session"
        raise RuntimeError(msg)
    return matched


def load_screens() -> dict[str, Any]:
    """Calendars that remove auctions: FOMC statements, early closes, degraded days, quality."""
    auctions = auc1.auctions()
    fomc = auc1.fomc()
    fomc["d"] = fomc["date"].map(as_date)
    statement = set(fomc.loc[fomc["kind"].isin(["statement", "unscheduled_statement"]), "d"])
    minutes = set(fomc.loc[fomc["kind"].eq("minutes"), "d"])
    condition = pd.read_parquet(auc1.study_dir() / "dataset_condition.parquet")
    degraded = {as_date(v) for v in condition.loc[condition["condition"].ne("available"), "date"]}
    quality = pd.read_csv(auc1.study_dir() / "quality.csv")
    excluded: set[date] = set()
    for row in quality.itertuples(index=False):
        if str(row.action) != "exclude":
            continue
        cursor = as_date(row.date_from)
        end = as_date(row.date_to)
        while cursor <= end:
            excluded.add(cursor)
            cursor += timedelta(days=1)
    zn = auc1.bars_1m("ZN")
    zn = zn.sort_values("ts", kind="mergesort")
    zn["d"] = zn["session_date"].map(as_date)
    ny = zn["ts"].dt.tz_convert(NY)
    last = ny.groupby(zn["d"]).max()
    sessions = sorted(last.index)
    early = {day for day, stamp in last.items() if pd.Timestamp(stamp).hour < 14}
    hour_counts = {
        str(int(hour)): int(n) for hour, n in last.dt.hour.value_counts().sort_index().items()
    }
    month_end: dict[tuple[int, int], date] = {}
    for day in sessions:
        key = (day.year, day.month)
        if key not in month_end or day > month_end[key]:
            month_end[key] = day
    auctions = auctions.copy()
    auctions["d"] = auctions["auction_date"].map(as_date)
    any_auction = set(auctions["d"])
    frn = auctions.loc[auctions["kind"].eq("frn")]
    other_dates = set(auctions.loc[auctions["kind"].ne("frn"), "d"])
    frn_only = {day for day in set(frn["d"]) if day not in other_dates}
    return {
        "auctions": auctions,
        "statement": statement,
        "minutes": minutes,
        "degraded": degraded,
        "quality_exclude": excluded,
        "sessions": sessions,
        "early": early,
        "early_hour_counts": hour_counts,
        "month_end": set(month_end.values()),
        "any_auction": any_auction,
        "n_frn": len(frn),
        "n_frn_only_dates": len(frn_only),
    }


def exclusion_reasons(row: pd.Series, screens: dict[str, Any]) -> list[str]:
    """Why an auction is outside the primary set. Empty means eligible pending prices."""
    day = as_date(row["d"])
    reasons: list[str] = []
    if day < SAMPLE_START:
        reasons.append("before_sample")
    if day > SAMPLE_END:
        reasons.append("after_sample")
    if str(row["kind"]) != "nominal":
        reasons.append("not_nominal")
    if str(row["close_et"]) != "13:00":
        reasons.append("close_not_1300")
    if day in screens["statement"]:
        reasons.append("fomc_statement")
    if day in screens["early"]:
        reasons.append("early_close")
    if day in screens["degraded"]:
        reasons.append("degraded")
    if day in screens["quality_exclude"]:
        reasons.append("quality_exclude")
    tenor = int(row["tenor_years"])
    if is_small_value_test(day, tenor):
        reasons.append("small_value_test")
    if tenor not in PRIMARY_ROOT:
        reasons.append("secondary_tenor")
    if (
        window_name(day) is None
        and "before_sample" not in reasons
        and "after_sample" not in reasons
    ):
        reasons.append("outside_windows")
    return reasons


def calendar_clean(row: pd.Series, screens: dict[str, Any]) -> bool:
    """Nominal 13:00 auction inside the sample, not on a statement, early, degraded or excluded day.

    Two- and three-year auctions pass this screen. They are secondary, not primary.
    FOMC minutes days pass. Price availability is checked later.
    """
    day = as_date(row["d"])
    if not (SAMPLE_START <= day <= SAMPLE_END):
        return False
    if str(row["kind"]) != "nominal" or str(row["close_et"]) != "13:00":
        return False
    if is_small_value_test(day, int(row["tenor_years"])):
        return False
    if day in screens["statement"] or day in screens["early"] or day in screens["degraded"]:
        return False
    return day not in screens["quality_exclude"]


def control_calendar(screens: dict[str, Any]) -> list[date]:
    """Trading days with no note or bond auction of any kind, no FOMC statement, no early close.

    ``any_auction`` includes nominal, TIPS and FRN dates. Degraded days and quality
    exclusions are removed as well: a control that is not tradable on the same data
    rules as an auction is not a control. The auction's own window is applied in
    :func:`assign_controls`.
    """
    blocked = (
        screens["any_auction"]
        | screens["statement"]
        | screens["early"]
        | screens["degraded"]
        | screens["quality_exclude"]
    )
    return [day for day in screens["sessions"] if day not in blocked]


def nearest_control(
    target: date, valid: list[date], earliest: date, latest: date, forward: bool
) -> date | None:
    """Nearest valid day on the indicated side of ``target``, inside the cap."""
    if forward:
        for day in valid:
            if day < target:
                continue
            if day > latest:
                return None
            return day
        return None
    found: date | None = None
    for day in valid:
        if day < earliest:
            continue
        if day > target:
            break
        found = day
    return found


def window_bounds(day: date) -> tuple[date, date] | None:
    """Inclusive calendar bounds of the window that contains ``day``."""
    name = window_name(day)
    if name == "development":
        return SAMPLE_START, DEV_END
    if name == "validation":
        return VAL_START, SAMPLE_END
    return None


def assign_controls(day: date, valid: list[date]) -> tuple[date | None, date | None, bool, bool]:
    """Week-before and week-after controls, kept inside the auction's own window.

    The before control starts at ``day - 7`` and moves only earlier. The after control
    starts at ``day + 7`` and moves only later. There is no extra calendar-day cap:
    the search stops at the window edge. The booleans say whether the week-offset
    itself was replaced.
    """
    bounds = window_bounds(day)
    if bounds is None:
        return None, None, False, False
    earliest, latest = bounds
    before_target = day - timedelta(days=7)
    after_target = day + timedelta(days=7)
    before = nearest_control(before_target, valid, earliest, before_target, False)
    after = nearest_control(after_target, valid, after_target, latest, True)
    return (
        before,
        after,
        before is not None and before != before_target,
        after is not None and after != after_target,
    )


def roots_for_auction(tenor: int, day: date) -> set[str]:
    """Roots whose prices this auction needs: its maps, plus 10y spillover roots."""
    roots: set[str] = set()
    if tenor in PRIMARY_ROOT:
        roots.add(PRIMARY_ROOT[tenor])
    for mapped_tenor, root in SECONDARY_MAP:
        if mapped_tenor == tenor:
            roots.add(root)
    if tenor == 10:
        roots.update(("ZF", "ZB", "UB"))
    if day < TN_START:
        roots.discard("TN")
    return roots


def load_price_book(needed: dict[str, set[date]]) -> dict[str, pd.DataFrame]:
    """Wide price tables keyed by root."""
    book: dict[str, pd.DataFrame] = {}
    for root in ROOTS:
        days = sorted(needed.get(root, set()))
        long = fetch_root_prices(root, days)
        book[root] = prices_wide(long)
        print(f"{root} dates {len(days)} priced {len(book[root])}", flush=True)
    return book


def lookup_prices(book: dict[str, pd.DataFrame], root: str, day: date) -> pd.Series | None:
    """One date's price row, or None when that root has no row."""
    table = book.get(root)
    if table is None or table.empty:
        return None
    hit = table.loc[table["d"].eq(day)]
    if hit.empty:
        return None
    return hit.iloc[0]


def label_price(row: pd.Series, day: date, label: str) -> float:
    """Price for ``label`` on ``day``, or NaN when the fill is missing or from another session.

    A fill timestamp is accepted only when its New York calendar date is ``day``. That keeps
    a fallback search from crossing into the next session if the clock were ever mis-set.
    """
    column = f"px_{label}"
    if column not in row.index or pd.isna(row[column]):
        return math.nan
    ts_col = f"ts_{label}"
    if ts_col in row.index and pd.notna(row[ts_col]):
        stamp = pd.Timestamp(row[ts_col])
        if stamp.tzinfo is None:
            stamp = stamp.tz_localize("UTC")
        if stamp.tz_convert(NY).date() != day:
            return math.nan
    value = float(row[column])
    if not math.isfinite(value) or value <= 0.0:
        return math.nan
    return value


def label_id(row: pd.Series, label: str) -> int | None:
    """Instrument id of a fill, or None when it is missing."""
    column = f"id_{label}"
    if column not in row.index or pd.isna(row[column]):
        return None
    return int(row[column])


def primary_price_ok(row: pd.Series) -> bool:
    """True when all four primary prices and the tick are finite and positive at entry."""
    needed = ("px_pre_e_180", "px_pre_x", "px_post_e_5", "px_post_x_5_180", "tick_points")
    for column in needed:
        value = row.get(column)
        if (
            value is None
            or not isinstance(value, (int, float, np.floating))
            or not math.isfinite(float(value))
        ):
            return False
    return (
        float(row["px_pre_e_180"]) > 0.0
        and float(row["px_post_e_5"]) > 0.0
        and float(row["tick_points"]) > 0.0
    )


def same_contract(row: pd.Series) -> bool:
    """The four primary fills are one instrument and it is the roll front."""
    ids = [
        row.get("id_pre_e_180"),
        row.get("id_pre_x"),
        row.get("id_post_e_5"),
        row.get("id_post_x_5_180"),
    ]
    if any(pd.isna(v) for v in ids):
        return False
    if len({int(v) for v in ids}) != 1:
        return False
    symbol = row.get("sym_pre_e_180")
    if pd.notna(symbol) and str(symbol) != str(row["roll_symbol"]):
        return False
    return int(ids[0]) == int(row["roll_id"])


def _fills_in_order(row: pd.Series) -> bool:
    """Entry fill strictly before the exit fill, on both legs."""
    pairs = (("ts_pre_e_180", "ts_pre_x"), ("ts_post_e_5", "ts_post_x_5_180"))
    for left, right in pairs:
        start, end = row.get(left), row.get(right)
        if pd.isna(start) or pd.isna(end) or pd.Timestamp(start) >= pd.Timestamp(end):
            return False
    return True


def build_event_frame(  # noqa: PLR0915
    screens: dict[str, Any],
    book: dict[str, pd.DataFrame],
    ticks: pd.DataFrame,
) -> tuple[pd.DataFrame, list[dict[str, Any]], dict[str, int]]:
    """Primary eligible auctions, the exclusion list, and price-failure counts."""
    valid = control_calendar(screens)
    rows: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    fail_counts = {"missing_price": 0, "missing_tick": 0, "contract_mismatch": 0}
    auctions = screens["auctions"]
    for record in auctions.itertuples(index=False):
        day = as_date(record.d)
        tenor = int(record.tenor_years)
        probe = pd.Series(
            {
                "d": day,
                "kind": str(record.kind),
                "close_et": str(record.close_et),
                "tenor_years": tenor,
            }
        )
        reasons = exclusion_reasons(probe, screens)
        clean = calendar_clean(probe, screens)
        item = {
            "auction_date": day.isoformat(),
            "tenor_years": tenor,
            "kind": str(record.kind),
            "close_et": str(record.close_et),
            "cusip": str(record.cusip),
            "reopening": bool(record.reopening),
            "reasons": reasons,
        }
        if not clean or tenor not in PRIMARY_ROOT:
            excluded.append(item)
            continue
        root = PRIMARY_ROOT[tenor]
        price = lookup_prices(book, root, day)
        tick_row = ticks.loc[ticks["root"].eq(root) & ticks["d"].eq(day)]
        if price is None or tick_row.empty:
            fail_counts["missing_price" if price is None else "missing_tick"] += 1
            excluded.append(
                {
                    **item,
                    "reasons": [*reasons, "missing_price" if price is None else "missing_tick"],
                }
            )
            continue
        tick_hit = tick_row.iloc[0]
        merged = price.copy()
        merged["tick_points"] = float(tick_hit["tick_points"])
        merged["roll_id"] = int(tick_hit["roll_id"])
        merged["roll_symbol"] = str(tick_hit["roll_symbol"])
        merged["tenor_years"] = tenor
        if not same_contract(merged):
            fail_counts["contract_mismatch"] += 1
            excluded.append({**item, "reasons": [*reasons, "contract_mismatch"]})
            continue
        for label, _hour, _minute, _side in label_spec():
            px_col = f"px_{label}"
            value = label_price(merged, day, label)
            ident = label_id(merged, label)
            symbol = merged.get(f"sym_{label}")
            bad_contract = ident is not None and ident != int(tick_hit["roll_id"])
            bad_symbol = pd.notna(symbol) and str(symbol) != str(tick_hit["roll_symbol"])
            if bad_contract or bad_symbol:
                value = math.nan
            if px_col in merged.index:
                merged[px_col] = value
        if not primary_price_ok(merged):
            fail_counts["missing_price"] += 1
            excluded.append({**item, "reasons": [*reasons, "missing_price"]})
            continue
        if not _fills_in_order(merged):
            fail_counts["missing_price"] += 1
            excluded.append({**item, "reasons": [*reasons, "fill_out_of_order"]})
            continue
        before, after, replaced_before, replaced_after = assign_controls(day, valid)
        share = dealer_share(
            float(record.primary_dealer_accepted),
            float(record.total_accepted),
            float(record.soma_accepted),
        )
        event = {
            "d": day,
            "tenor_years": tenor,
            "root": root,
            "cusip": str(record.cusip),
            "reopening": bool(record.reopening),
            "window": window_name(day),
            "offering_amt": float(record.offering_amt),
            "dealer_share": share,
            "primary_dealer_accepted": float(record.primary_dealer_accepted),
            "total_accepted": float(record.total_accepted),
            "soma_accepted": float(record.soma_accepted),
            "duration": DURATION[root],
            "point_value": POINT_VALUE[root],
            "tick_points": float(tick_row.iloc[0]["tick_points"]),
            "roll_id": int(tick_row.iloc[0]["roll_id"]),
            "roll_symbol": str(tick_row.iloc[0]["roll_symbol"]),
            "minutes_day": day in screens["minutes"],
            "month_end": day in screens["month_end"],
            "mdp2": day < MDP2_END,
            "control_before": before,
            "control_after": after,
            "control_before_replaced": replaced_before,
            "control_after_replaced": replaced_after,
        }
        for label, _hour, _minute, _side in label_spec():
            event[label] = (
                float(merged[f"px_{label}"])
                if f"px_{label}" in merged.index and pd.notna(merged[f"px_{label}"])
                else math.nan
            )
            ts_col = f"ts_{label}"
            event[f"ts_{label}"] = merged[ts_col] if ts_col in merged.index else pd.NaT
            id_col = f"id_{label}"
            event[f"id_{label}"] = merged[id_col] if id_col in merged.index else math.nan
        rows.append(event)
        # Eligible auctions are not listed as excluded.
    events = pd.DataFrame(rows)
    if not events.empty:
        events = attach_primary_pnl(events)
    return events, excluded, fail_counts


def cell_pnl(
    frame: pd.DataFrame, leg: str, width: int, start: int, tick_mult: float = 1.0
) -> pd.DataFrame:
    """Net and gross yield bp for one secondary cell. Missing prices become missing rows."""
    if frame.empty:
        return frame.copy()
    out = frame.copy()
    dur = out["duration"].to_numpy(dtype=np.float64)
    pre_entry = out[f"pre_e_{width}"].to_numpy(dtype=np.float64)
    pre_exit = out["pre_x"].to_numpy(dtype=np.float64)
    post_entry = out[f"post_e_{start}"].to_numpy(dtype=np.float64)
    post_exit = out[f"post_x_{start}_{width}"].to_numpy(dtype=np.float64)
    r_pre = leg_returns(pre_entry, pre_exit)
    r_post = leg_returns(post_entry, post_exit)
    pre_bp = -r_pre / dur
    post_bp = r_post / dur
    c_pre = cost_bp(
        pre_entry, out["tick_points"].to_numpy(), out["point_value"].to_numpy(), dur, tick_mult
    )
    c_post = cost_bp(
        post_entry, out["tick_points"].to_numpy(), out["point_value"].to_numpy(), dur, tick_mult
    )
    if leg == "pre":
        gross = pre_bp
        cost = c_pre
    elif leg == "post":
        gross = post_bp
        cost = c_post
    else:
        gross = pre_bp + post_bp
        cost = c_pre + c_post
    out["gross_bp"] = gross
    out["net_bp"] = gross - cost
    out["pre_leg_bp"] = pre_bp if leg != "post" else np.zeros(len(out))
    out["post_leg_bp"] = post_bp if leg != "pre" else np.zeros(len(out))
    out["cost_bp"] = cost
    keep = np.isfinite(out["net_bp"].to_numpy(dtype=np.float64))
    return out.loc[keep]


def prepare_mapped(
    screens: dict[str, Any],
    book: dict[str, pd.DataFrame],
    ticks: pd.DataFrame,
    tenor: int,
    root: str,
) -> pd.DataFrame:
    """Clean auctions of one tenor on one root, with that root's prices and tick. Not yet P&L."""
    rows: list[dict[str, Any]] = []
    auctions = screens["auctions"]
    part = auctions.loc[
        auctions["kind"].eq("nominal")
        & auctions["tenor_years"].eq(tenor)
        & auctions["close_et"].eq("13:00")
    ]
    for record in part.itertuples(index=False):
        day = as_date(record.d)
        probe = pd.Series({"d": day, "kind": "nominal", "close_et": "13:00", "tenor_years": tenor})
        if not calendar_clean(probe, screens):
            continue
        if root == "TN" and day < TN_START:
            continue
        price = lookup_prices(book, root, day)
        tick_row = ticks.loc[ticks["root"].eq(root) & ticks["d"].eq(day)]
        if price is None or tick_row.empty:
            continue
        roll_id = int(tick_row.iloc[0]["roll_id"])
        roll_symbol = str(tick_row.iloc[0]["roll_symbol"])
        share = dealer_share(
            float(record.primary_dealer_accepted),
            float(record.total_accepted),
            float(record.soma_accepted),
        )
        event: dict[str, Any] = {
            "d": day,
            "tenor_years": tenor,
            "root": root,
            "reopening": bool(record.reopening),
            "window": window_name(day),
            "offering_amt": float(record.offering_amt),
            "dealer_share": share,
            "duration": DURATION[root],
            "point_value": POINT_VALUE[root],
            "tick_points": float(tick_row.iloc[0]["tick_points"]),
            "minutes_day": day in screens["minutes"],
            "month_end": day in screens["month_end"],
        }
        for label, _h, _m, _s in label_spec():
            ident = label_id(price, label)
            symbol = price.get(f"sym_{label}")
            bad_contract = ident is not None and ident != roll_id
            bad_symbol = pd.notna(symbol) and str(symbol) != roll_symbol
            event[label] = (
                math.nan if bad_contract or bad_symbol else label_price(price, day, label)
            )
        rows.append(event)
    return pd.DataFrame(rows)


def secondary_family(
    screens: dict[str, Any], book: dict[str, pd.DataFrame], ticks: pd.DataFrame
) -> list[dict[str, Any]]:
    """224 distinct development cells. Validation is not consulted.

    A pre-only cell does not use the post-leg start, so it is stored once. Post-only
    and both-leg cells keep the three starts. That is 8 x 4 x 7 = 224, not 288.
    """
    cells: list[dict[str, Any]] = []
    cache: dict[tuple[int, str], pd.DataFrame] = {}
    for tenor, root in SECONDARY_MAP:
        cache[(tenor, root)] = prepare_mapped(screens, book, ticks, tenor, root)
    for leg in LEGS:
        post_starts: tuple[int | None, ...] = (None,) if leg == "pre" else POST_STARTS
        for tenor, root in SECONDARY_MAP:
            mapped = cache[(tenor, root)]
            dev = mapped.loc[mapped["window"].eq("development")] if not mapped.empty else mapped
            for width in WINDOW_MINS:
                for start in post_starts:
                    start_used = 5 if start is None else start
                    priced = cell_pnl(dev, leg, width, start_used) if not dev.empty else dev
                    net = (
                        priced["net_bp"].to_numpy(dtype=np.float64)
                        if not priced.empty and "net_bp" in priced.columns
                        else np.array([])
                    )
                    sr, skew, kurt = (
                        per_event_sr(net) if net.size else (math.nan, math.nan, math.nan)
                    )
                    t_stat = nw_t(net) if net.size else math.nan
                    cells.append(
                        {
                            "leg": leg,
                            "tenor_years": tenor,
                            "root": root,
                            "window_min": width,
                            "post_start_min": start,
                            "n_auctions": int(net.size),
                            "mean_net_bp": float(net.mean()) if net.size else None,
                            "mean_gross_bp": float(priced["gross_bp"].mean()) if net.size else None,
                            "nw_t": t_stat if net.size else None,
                            "p": two_sided_p(t_stat) if net.size >= 10 else None,
                            "per_event_sr": sr if net.size else None,
                            "skew": skew if net.size else None,
                            "kurtosis_pearson": kurt if net.size else None,
                            "sr_n": int(net.size),
                            "hit_rate": float(np.mean(net > 0.0)) if net.size else None,
                            "family": "secondary",
                            "sr_definition": "mean/sd of net yield bp",
                        }
                    )
    if len(cells) != N_GRID_CELLS:
        msg = f"expected {N_GRID_CELLS} distinct grid cells, got {len(cells)}"
        raise RuntimeError(msg)
    return cells


def _feature_frame(group: pd.DataFrame) -> pd.DataFrame:
    """Causal conditioner features for one tenor. ``group`` is ordered by date and close time.

    Share and offering use every nominal auction of the tenor, including 11:30 closes and
    days the futures trade does not take. The concession cut uses only auctions whose
    13:00 pre-leg printed. A missing value is skipped, so the window is the last 6 (or 12)
    auctions with a finite value, not a calendar count that reaches through a gap.
    """
    out = group.copy()
    share = out["dealer_share"].to_numpy(dtype=np.float64)
    trail = causal_trail(share, 6, "mean")
    out["hc1_trail"] = trail
    out["hc1_cut"] = causal_expanding_median(trail)
    concession = out["concession_pbps"].to_numpy(dtype=np.float64)
    out["hc2_cut"] = causal_trail(concession, 12, "median")
    out["hc3_cut"] = causal_trail(share, 6, "median")
    offer = out["offering_amt"].to_numpy(dtype=np.float64)
    out["hc4_cut"] = causal_trail(offer, 6, "mean")
    return out


def conditioners(events: pd.DataFrame, history: pd.DataFrame) -> list[dict[str, Any]]:
    """H-C1..H-C4 on development only. Cuts use earlier same-tenor auctions."""
    if events.empty or history.empty:
        return []
    pieces: list[pd.DataFrame] = []
    for tenor, part in history.groupby("tenor_years", sort=True):
        ordered = part.sort_values(["d", "close_et"], kind="mergesort")
        featured = _feature_frame(ordered)
        featured["tenor_years"] = int(tenor)
        pieces.append(featured)
    featured_all = pd.concat(pieces, ignore_index=True) if pieces else pd.DataFrame()
    featured_all = featured_all.loc[featured_all["close_et"].eq("13:00")]
    dev = events.loc[events["window"].eq("development")].merge(
        featured_all[
            [
                "d",
                "tenor_years",
                "root",
                "hc1_trail",
                "hc1_cut",
                "hc2_cut",
                "hc3_cut",
                "hc4_cut",
            ]
        ],
        on=["d", "tenor_years", "root"],
        how="left",
        validate="one_to_one",
    )
    dev = dev.copy()
    dev["hc2_concession"] = -dev["r_pre_pbps"].to_numpy(dtype=np.float64)
    specs = [
        (
            "H-C1",
            "hc1_trail",
            "hc1_cut",
            "gross_bp",
            "trailing mean dealer share above its within-tenor expanding median; target gross",
        ),
        (
            "H-C2",
            "hc2_concession",
            "hc2_cut",
            "post_leg_bp",
            "post-leg only when pre-leg concession exceeds the previous-12 median",
        ),
        (
            "H-C3",
            "dealer_share",
            "hc3_cut",
            "post_leg_bp",
            "post-leg only when this dealer share exceeds the previous-6 median",
        ),
        (
            "H-C4",
            "offering_amt",
            "hc4_cut",
            "gross_bp",
            "offering above the previous-6 same-tenor mean; target gross",
        ),
    ]
    out: list[dict[str, Any]] = []
    for name, feature, cut, target, text in specs:
        defined = dev.loc[
            np.isfinite(dev[feature].to_numpy(dtype=np.float64))
            & np.isfinite(dev[cut].to_numpy(dtype=np.float64))
        ].copy()
        defined = defined.sort_values(["d", "tenor_years"], kind="mergesort")
        high = defined[feature].to_numpy(dtype=np.float64) > defined[cut].to_numpy(dtype=np.float64)
        y = defined[target].to_numpy(dtype=np.float64)
        coef, t_stat, n = hac_diff(y, high.astype(np.float64))
        high_frame = defined.loc[high]
        low_frame = defined.loc[~high]
        if name in {"H-C2", "H-C3"} and len(high_frame):
            strategy = high_frame["post_leg_bp"].to_numpy(dtype=np.float64) - high_frame[
                "cost_post_bp"
            ].to_numpy(dtype=np.float64)
            sr_definition = "mean/sd of post-leg net yield bp on the high side"
        else:
            strategy = (
                high_frame["net_bp"].to_numpy(dtype=np.float64) if len(high_frame) else np.array([])
            )
            sr_definition = "mean/sd of two-leg net yield bp on the high side"
        sr, skew, kurt = per_event_sr(strategy) if strategy.size else (math.nan, math.nan, math.nan)
        cell: dict[str, Any] = {
            "id": name,
            "hypothesis": text,
            "n_defined": len(defined),
            "n_high": int(high.sum()),
            "n_low": int((~high).sum()),
            "diff": coef,
            "diff_nw_t": t_stat,
            "p": two_sided_p(t_stat) if n >= 10 else None,
            "mean_target_high": float(high_frame[target].mean()) if len(high_frame) else None,
            "mean_target_low": float(low_frame[target].mean()) if len(low_frame) else None,
            "target": target,
            "family": "conditioner",
            "median_scope": "within_tenor",
            "warmup": "nominal same-tenor auctions from 2009, missing values skipped",
            "per_event_sr": sr if strategy.size else None,
            "skew": skew if strategy.size else None,
            "kurtosis_pearson": kurt if strategy.size else None,
            "sr_n": int(np.isfinite(strategy).sum()) if strategy.size else 0,
            "sr_definition": sr_definition,
        }
        if name == "H-C2" and len(high_frame):
            for flag, label in ((False, "new_issue"), (True, "reopening")):
                slice_ = high_frame.loc[high_frame["reopening"].eq(flag), target]
                cell[label] = {
                    "n": int(slice_.shape[0]),
                    "mean_post_leg_bp": float(slice_.mean()) if len(slice_) else None,
                }
        out.append(cell)
    return out


def robustness(
    events: pd.DataFrame,
    screens: dict[str, Any],
    book: dict[str, pd.DataFrame],
    ticks: pd.DataFrame,
) -> dict[str, Any]:
    """Pre-registered robustness cuts. These are reports, not family members."""
    out: dict[str, Any] = {}
    if events.empty:
        return out
    pnl_cols = {
        "r_pre_pbps",
        "r_post_pbps",
        "pre_leg_bp",
        "post_leg_bp",
        "gross_bp",
        "gross_pbps",
        "cost_pre_bp",
        "cost_post_bp",
        "cost_bp",
        "net_bp",
        "gross_usd",
        "net_usd",
    }
    stressed = attach_primary_pnl(events.drop(columns=list(pnl_cols)), tick_mult=1.5)
    out["tick_1_5"] = {
        name: summarise(stressed.loc[stressed["window"].eq(name)])
        for name in ("development", "validation")
    }
    out["drop_minutes"] = {
        name: summarise(events.loc[events["window"].eq(name) & ~events["minutes_day"]])
        for name in ("development", "validation")
    }
    out["minutes_only"] = {
        name: summarise(events.loc[events["window"].eq(name) & events["minutes_day"]])
        for name in ("development", "validation")
    }
    out["drop_month_end"] = {
        name: summarise(events.loc[events["window"].eq(name) & ~events["month_end"]])
        for name in ("development", "validation")
    }
    out["new_issue"] = {
        name: summarise(events.loc[events["window"].eq(name) & ~events["reopening"]])
        for name in ("development", "validation")
    }
    out["reopening"] = {
        name: summarise(events.loc[events["window"].eq(name) & events["reopening"]])
        for name in ("development", "validation")
    }
    dev = events.loc[events["window"].eq("development")]
    out["y2010_2014"] = summarise(dev.loc[dev["d"].map(lambda d: as_date(d) <= date(2014, 12, 31))])
    out["y2015_2018"] = summarise(dev.loc[dev["d"].map(lambda d: as_date(d) >= date(2015, 1, 1))])
    spill: dict[str, Any] = {}
    for root in ("ZF", "ZB", "UB"):
        mapped = prepare_mapped(screens, book, ticks, 10, root)
        if mapped.empty:
            spill[root] = {name: summarise(mapped) for name in ("development", "validation")}
            continue
        priced = cell_pnl(mapped, "both", 180, 5)
        spill[root] = {
            name: summarise(priced.loc[priced["window"].eq(name)])
            for name in ("development", "validation")
        }
    out["spillover_10y"] = spill
    return out


def build_controls(
    events: pd.DataFrame, book: dict[str, pd.DataFrame], ticks: pd.DataFrame
) -> pd.DataFrame:
    """Matched control trades, two per auction when both days exist and have prices."""
    rows: list[dict[str, Any]] = []
    for record in events.itertuples(index=False):
        for which, day in (("before", record.control_before), ("after", record.control_after)):
            control_day = optional_date(day)
            if control_day is None:
                continue
            price = lookup_prices(book, str(record.root), control_day)
            tick_row = ticks.loc[ticks["root"].eq(record.root) & ticks["d"].eq(control_day)]
            if price is None or tick_row.empty:
                continue
            event: dict[str, Any] = {
                "auction_d": as_date(record.d),
                "d": control_day,
                "tenor_years": int(record.tenor_years),
                "root": str(record.root),
                "which": which,
                "window": record.window,
                "duration": float(record.duration),
                "point_value": float(record.point_value),
                "tick_points": float(tick_row.iloc[0]["tick_points"]),
            }
            ok = True
            roll_id = int(tick_row.iloc[0]["roll_id"])
            roll_symbol = str(tick_row.iloc[0]["roll_symbol"])
            for label in ("pre_e_180", "pre_x", "post_e_5", "post_x_5_180"):
                ident = label_id(price, label)
                symbol = price.get(f"sym_{label}")
                value = label_price(price, control_day, label)
                bad_contract = ident is not None and ident != roll_id
                bad_symbol = pd.notna(symbol) and str(symbol) != roll_symbol
                if bad_contract or bad_symbol or not math.isfinite(value):
                    ok = False
                    break
                event[label] = value
            if not ok:
                continue
            rows.append(event)
    controls = pd.DataFrame(rows)
    if controls.empty:
        return controls
    return attach_primary_pnl(controls)


def placebo_block(events: pd.DataFrame, controls: pd.DataFrame, name: str) -> dict[str, Any]:
    """Per-auction control mean and the paired difference, in auction time order.

    Each auction contributes the mean of the controls that actually priced (one or two).
    The Newey-West t is taken over that auction series, not over unique control dates.
    Auctions with no priced control are left out of both series. Shared control dates
    can therefore enter more than one auction; the lag only partly absorbs that.
    """
    ev = (
        events.loc[events["window"].eq(name)]
        .sort_values(["d", "tenor_years"], kind="mergesort")
        .copy()
    )
    ct = controls.loc[controls["window"].eq(name)].copy() if not controls.empty else controls
    if not ev.empty:
        ev["day_key"] = ev["d"].map(lambda v: as_date(v).isoformat())
    if not ct.empty:
        ct["auction_key"] = ct["auction_d"].map(lambda v: as_date(v).isoformat())
    control_g: list[float] = []
    control_n: list[float] = []
    diff_g_list: list[float] = []
    diff_n_list: list[float] = []
    n_controls_used: list[int] = []
    if not ct.empty:
        for record in ev.itertuples(index=False):
            match = ct.loc[
                ct["auction_key"].eq(record.day_key) & ct["tenor_years"].eq(int(record.tenor_years))
            ]
            if match.empty:
                continue
            gross_c = float(match["gross_bp"].mean())
            net_c = float(match["net_bp"].mean())
            control_g.append(gross_c)
            control_n.append(net_c)
            diff_g_list.append(float(record.gross_bp) - gross_c)
            diff_n_list.append(float(record.net_bp) - net_c)
            n_controls_used.append(len(match))
    control_g_arr = np.asarray(control_g, dtype=np.float64)
    control_n_arr = np.asarray(control_n, dtype=np.float64)
    diff_g = np.asarray(diff_g_list, dtype=np.float64)
    diff_n = np.asarray(diff_n_list, dtype=np.float64)
    used = np.asarray(n_controls_used, dtype=np.int64)
    return {
        "auction": summarise(ev),
        "control": {
            "n": int(control_g_arr.size),
            "n_with_one_control": int(np.sum(used == 1)) if used.size else 0,
            "n_with_two_controls": int(np.sum(used == 2)) if used.size else 0,
            "mean_gross_bp": float(control_g_arr.mean()) if control_g_arr.size else None,
            "mean_net_bp": float(control_n_arr.mean()) if control_n_arr.size else None,
            "gross_nw_t": nw_t(control_g_arr) if control_g_arr.size else None,
            "net_nw_t": nw_t(control_n_arr) if control_n_arr.size else None,
            "statistic": "per-auction mean of available controls, NW t in auction time order",
        },
        "difference": {
            "n": int(diff_g.size),
            "mean_gross_bp": float(diff_g.mean()) if diff_g.size else None,
            "gross_nw_t": nw_t(diff_g) if diff_g.size else None,
            "mean_net_bp": float(diff_n.mean()) if diff_n.size else None,
            "net_nw_t": nw_t(diff_n) if diff_n.size else None,
            "statistic": "auction minus per-auction control mean, NW t in auction time order",
        },
        "n_control_replaced_before": int(ev["control_before_replaced"].sum()) if len(ev) else 0,
        "n_control_replaced_after": int(ev["control_after_replaced"].sum()) if len(ev) else 0,
        "n_control_missing_before": int(
            sum(optional_date(v) is None for v in ev["control_before"].tolist())
        )
        if len(ev)
        else 0,
        "n_control_missing_after": int(
            sum(optional_date(v) is None for v in ev["control_after"].tolist())
        )
        if len(ev)
        else 0,
    }


def execution_decay(events: pd.DataFrame, name: str) -> dict[str, Any]:
    """Post-leg gross when entry moves from Tc+5 to Tc+15. Exit stays at Tc+185."""
    part = events.loc[events["window"].eq(name)].copy()
    if part.empty:
        return {"n": 0, "verdict": "not_applicable"}
    dur = part["duration"].to_numpy(dtype=np.float64)
    base = leg_returns(part["post_e_5"].to_numpy(), part["post_x_5_180"].to_numpy()) / dur
    late = leg_returns(part["post_e_15"].to_numpy(), part["post_x_5_180"].to_numpy()) / dur
    ok = np.isfinite(base) & np.isfinite(late)
    base, late = base[ok], late[ok]
    if base.size == 0 or float(base.mean()) <= 0.0:
        return {
            "n": int(base.size),
            "mean_post_5_bp": float(base.mean()) if base.size else None,
            "mean_post_15_bp": float(late.mean()) if late.size else None,
            "verdict": "not_applicable",
        }
    removed = 1.0 - float(late.mean()) / float(base.mean())
    return {
        "n": int(base.size),
        "mean_post_5_bp": float(base.mean()),
        "mean_post_15_bp": float(late.mean()),
        "fraction_removed": removed,
        "entry_clock": "13:15",
        "exit_clock": "16:05",
        "exit_label": "post_x_5_180",
        "verdict": "flag" if removed > 0.75 else "pass",
    }


def by_group(events: pd.DataFrame, name: str, column: str) -> dict[str, Any]:
    """Primary statistics split by one column, inside one window."""
    part = events.loc[events["window"].eq(name)]
    out: dict[str, Any] = {}
    if part.empty:
        return out
    for key, group in part.groupby(column, sort=True):
        stats_ = summarise(group)
        stats_["mean_gross_pbps"] = float(group["gross_pbps"].mean())
        stats_["mean_gross_usd"] = float(group["gross_usd"].mean())
        stats_["mean_net_usd"] = float(group["net_usd"].mean())
        if column == "tenor_years":
            stats_["root"] = str(group["root"].iloc[0])
        out[str(key)] = stats_
    return out


def minute_path_sums(bars: pd.DataFrame, events: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Sum of yield-equivalent bp and the count of auctions at each minute.

    Index 0 is 10:00 ET and is zero, using the open of the 10:00 one-minute bar.
    Each later point is the last trade before that clock: the close of the previous
    minute, carried forward when a minute has no trade. The 16:05 point does not use
    a bar that starts at 16:05. An auction with no 10:00 open is left out of every
    minute, so the cross-section does not change along the path. Trade P&L uses
    one-second bars and does not use this path.
    """
    offsets = np.arange(-180, 186)
    total = np.zeros(offsets.size)
    count = np.zeros(offsets.size)
    if events.empty or bars.empty:
        return total, count
    work = bars.sort_values("ts", kind="mergesort").copy()
    work["d"] = work["session_date"].map(as_date)
    clock = work["ts"]
    if clock.dt.tz is None:
        clock = clock.dt.tz_localize("UTC")
    ny = clock.dt.tz_convert(NY)
    work["mod"] = ny.dt.hour * 60 + ny.dt.minute
    days = set(events["d"].map(as_date))
    work = work.loc[work["d"].isin(days) & work["mod"].between(600, 964)]
    if work.empty:
        return total, count
    work = work.sort_values(["d", "ts"], kind="mergesort")
    first_open = work.pivot_table(index="d", columns="mod", values="open", aggfunc="first")
    last_close = work.pivot_table(index="d", columns="mod", values="close", aggfunc="last")
    level = last_close.reindex(columns=list(range(600, 965))).ffill(axis=1)
    anchor_col = first_open[600] if 600 in first_open.columns else pd.Series(dtype=np.float64)
    level_cols = level.columns.to_numpy()
    for record in events.itertuples(index=False):
        day = as_date(record.d)
        if day not in anchor_col.index or pd.isna(anchor_col.loc[day]):
            continue
        anchor = float(anchor_col.loc[day])
        if not math.isfinite(anchor) or anchor <= 0.0 or day not in level.index:
            continue
        row = level.loc[day].to_numpy(dtype=np.float64)
        total[0] += 0.0
        count[0] += 1.0
        duration = float(record.duration)
        for i in range(1, offsets.size):
            # Clock 600+i. The price is the last close of a bar that starts strictly earlier.
            source = 599 + i
            pos = int(np.searchsorted(level_cols, source))
            if pos >= row.size or int(level_cols[pos]) != source or not math.isfinite(row[pos]):
                continue
            total[i] += -1e4 * (float(row[pos]) / anchor - 1.0) / duration
            count[i] += 1.0
    return total, count


def make_figures(events: pd.DataFrame, controls: pd.DataFrame) -> dict[str, Any]:  # noqa: PLR0915
    """Auction-versus-control path, and cumulative net P&L by window."""
    summary: dict[str, Any] = {}
    bars_cache: dict[str, pd.DataFrame] = {}
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.8), sharey=True)
    offsets = np.arange(-180, 186)
    for ax, name in zip(axes, ("development", "validation"), strict=True):
        ev = events.loc[events["window"].eq(name)]
        ct = controls.loc[controls["window"].eq(name)].copy() if not controls.empty else controls
        if not ct.empty:
            ct = ct.drop_duplicates(["d", "root"], keep="first")
        ev_x = ev.loc[~ev["minutes_day"]] if "minutes_day" in ev.columns else ev.iloc[0:0]
        a_num = np.zeros(offsets.size)
        a_den = np.zeros(offsets.size)
        x_num = np.zeros(offsets.size)
        x_den = np.zeros(offsets.size)
        c_num = np.zeros(offsets.size)
        c_den = np.zeros(offsets.size)
        roots = set(ev["root"].unique())
        if not ct.empty:
            roots |= set(ct["root"].unique())
        for root in sorted(roots):
            if root not in bars_cache:
                bars_cache[root] = auc1.bars_1m(root)
            root_ev = ev.loc[ev["root"].eq(root), ["d", "duration"]]
            total, count = minute_path_sums(bars_cache[root], root_ev)
            a_num += total
            a_den += count
            if not ev_x.empty:
                root_x = ev_x.loc[ev_x["root"].eq(root), ["d", "duration"]]
                xtotal, xcount = minute_path_sums(bars_cache[root], root_x)
                x_num += xtotal
                x_den += xcount
            if not ct.empty:
                root_ct = ct.loc[ct["root"].eq(root), ["d", "duration"]]
                ctotal, ccount = minute_path_sums(bars_cache[root], root_ct)
                c_num += ctotal
                c_den += ccount
        a_mean = np.divide(a_num, a_den, out=np.full(offsets.size, np.nan), where=a_den > 0)
        x_mean = np.divide(x_num, x_den, out=np.full(offsets.size, np.nan), where=x_den > 0)
        c_mean = np.divide(c_num, c_den, out=np.full(offsets.size, np.nan), where=c_den > 0)
        ax.plot(offsets, a_mean, color="#1f4e79", lw=1.6, label="auction day")
        ax.plot(offsets, x_mean, color="#5b8c5a", lw=1.2, ls="--", label="auction, ex minutes")
        ax.plot(offsets, c_mean, color="#c47b2b", lw=1.4, label="control day")
        ax.axvline(0, color="0.5", lw=0.6)
        ax.axvline(5, color="0.5", lw=0.6, ls="--")
        ax.axhline(0, color="0.7", lw=0.5)
        ax.set_title(name)
        ax.set_xlabel("minutes from 13:00 ET close")
        ax.legend(frameon=False, fontsize=8)
        summary[name] = {
            "auction_bp_at_minus_1": _at(a_mean, -1),
            "auction_bp_at_plus_5": _at(a_mean, 5),
            "auction_bp_at_plus_180": _at(a_mean, 180),
            "ex_minutes_bp_at_minus_1": _at(x_mean, -1),
            "ex_minutes_bp_at_plus_5": _at(x_mean, 5),
            "ex_minutes_bp_at_plus_180": _at(x_mean, 180),
            "control_bp_at_minus_1": _at(c_mean, -1),
            "control_bp_at_plus_180": _at(c_mean, 180),
            "n_auctions": len(ev),
            "n_auctions_ex_minutes": len(ev_x),
            "n_controls": len(ct),
            "control_path": "unique (session, root), not the per-auction placebo mean",
        }
    axes[0].set_ylabel("yield-equivalent change, bp")
    fig.suptitle("Average futures path around the auction (1-minute bars; 10:00 open = 0)")
    fig.tight_layout()
    fig.savefig(OUT / "path_auction_vs_control.png", dpi=140)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.6), sharey=False)
    for ax, name in zip(axes, ("development", "validation"), strict=True):
        part = events.loc[events["window"].eq(name)].sort_values(
            ["d", "tenor_years"], kind="mergesort"
        )
        if part.empty:
            continue
        dates = pd.to_datetime(part["d"])
        ax.plot(dates, part["net_bp"].cumsum(), color="#1f4e79", lw=1.5, label="net")
        ax.plot(dates, part["gross_bp"].cumsum(), color="#7aa0c4", lw=1.1, label="gross")
        ax.axhline(0, color="0.6", lw=0.6)
        ax.set_title(name)
        ax.set_ylabel("cumulative yield-equivalent bp")
        ax.legend(frameon=False, fontsize=8)
    fig.suptitle("Cumulative primary P&L, one DV01 unit per eligible auction")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(OUT / "cumulative_net_pnl.png", dpi=140)
    plt.close(fig)
    return summary


def _at(series: np.ndarray, offset: int) -> float | None:
    """Path value at a minute offset from the close. Offset -180 is index 0."""
    idx = offset + 180
    if idx < 0 or idx >= series.size or not math.isfinite(float(series[idx])):
        return None
    return float(series[idx])


def fill_delay_report(events: pd.DataFrame) -> dict[str, Any]:
    """Seconds between the clock time and the trade that fills it."""
    clocks = {
        "pre_e_180": (10, 0, "entry"),
        "pre_x": (12, 59, "exit"),
        "post_e_5": (13, 5, "entry"),
        "post_x_5_180": (16, 5, "exit"),
    }
    out: dict[str, Any] = {}
    for label, (hour, minute, kind) in clocks.items():
        delays: list[float] = []
        for record in events.itertuples(index=False):
            stamp = getattr(record, f"ts_{label}")
            if pd.isna(stamp):
                continue
            target = clock_utc(as_date(record.d), hour, minute)
            delta = (pd.Timestamp(stamp) - target).total_seconds()
            delays.append(delta if kind == "entry" else -delta)
        arr = np.asarray(delays, dtype=np.float64)
        if arr.size == 0:
            continue
        out[label] = {
            "n": int(arr.size),
            "median_s": float(np.median(arr)),
            "p95_s": float(np.quantile(arr, 0.95)),
            "max_s": float(arr.max()),
            "n_over_60s": int(np.sum(arr > 60.0)),
        }
    return out


def assert_formulas() -> None:
    """Lock the cost identity and the Newey-West mean against statsmodels."""
    px = np.array([100.0, 125.0])
    tick = np.array([1.0 / 64.0, 1.0 / 64.0])
    pv = np.array([1000.0, 1000.0])
    dur = np.array([6.3, 6.3])
    got = cost_bp(px, tick, pv, dur, 1.0)
    # 1e4 * (1/64 + 2.50/1000) / 100 / 6.3
    manual = 1e4 * (1.0 / 64.0 + 0.0025) / 100.0 / 6.3
    if not math.isclose(float(got[0]), manual, rel_tol=1e-12):
        msg = "cost conversion does not match the hand calculation"
        raise RuntimeError(msg)
    if not (got[1] < got[0]):
        msg = "the same tick must cost fewer yield bp at a higher price"
        raise RuntimeError(msg)
    rng = np.random.default_rng(0)
    series = rng.normal(0.2, 1.0, size=400)
    lags = nw_lag(len(series))
    fit = sm.OLS(series, np.ones((len(series), 1))).fit(
        cov_type="HAC", cov_kwds={"maxlags": lags, "use_correction": False}
    )
    if not math.isclose(nw_t(series), float(fit.tvalues[0]), rel_tol=1e-10, abs_tol=1e-10):
        msg = "Newey-West t does not match statsmodels HAC"
        raise RuntimeError(msg)
    toy = np.array([10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0])
    trail = causal_trail(toy, 3, "mean")
    if not (math.isnan(trail[2]) and math.isclose(trail[3], 20.0) and math.isclose(trail[6], 50.0)):
        msg = "trailing mean includes the current auction or the wrong window"
        raise RuntimeError(msg)
    cut = causal_expanding_median(trail)
    if not (math.isnan(cut[3]) and math.isclose(cut[4], 20.0) and math.isclose(cut[6], 30.0)):
        msg = "expanding median includes the current trail value"
        raise RuntimeError(msg)
    if not math.isclose(dealer_share(70.0, 100.0, 10.0), 70.0 / 90.0):
        msg = "dealer share denominator is not total minus SOMA"
        raise RuntimeError(msg)
    valid = [date(2018, 12, 20), date(2018, 12, 27), date(2019, 1, 3), date(2019, 1, 10)]
    before, after, _replaced_before, _replaced_after = assign_controls(date(2018, 12, 27), valid)
    if before != date(2018, 12, 20) or after is not None:
        msg = "a development control crossed into validation"
        raise RuntimeError(msg)
    valid_late = [date(2018, 12, 31), date(2019, 1, 2), date(2019, 1, 8), date(2019, 1, 15)]
    before_v, after_v, _rb, _ra = assign_controls(date(2019, 1, 8), valid_late)
    if before_v is not None or after_v != date(2019, 1, 15):
        msg = "a validation control crossed into development"
        raise RuntimeError(msg)
    if not is_small_value_test(date(2021, 12, 2), 20):
        msg = "the 2021-12-02 20-year test was not recognised"
        raise RuntimeError(msg)
    if is_small_value_test(date(2021, 12, 2), 10):
        msg = "the small-value rule must stay on the 20-year"
        raise RuntimeError(msg)


def _picked_price(
    bars: pd.DataFrame, stamp: pd.Timestamp, side: str
) -> tuple[pd.Timestamp, float] | None:
    """Run the study's own first/last reducer on one window. None when no bar qualifies."""
    if bars.empty:
        return None
    work = bars.copy()
    work["key"] = "w"
    requests = pd.DataFrame(
        {
            "key": ["w"],
            "side": [side],
            "d": [stamp.tz_convert(NY).date()],
            "label": ["w"],
            "t": [stamp],
            "start": [stamp],
            "end": [stamp],
        }
    )
    # The reducer uses the side map and the already-filtered bars. Filter here so a
    # corrupted bar outside the rule cannot become the fill.
    work = work.loc[work["ts"] >= stamp] if side == "first" else work.loc[work["ts"] < stamp]
    if work.empty:
        return None
    picked = reduce_quotes(work, requests)
    if picked.empty:
        return None
    return pd.Timestamp(picked.iloc[0]["ts"]), float(picked.iloc[0]["price"])


def assert_no_lookahead(events: pd.DataFrame) -> dict[str, Any]:
    """Corrupt bars after each fill. The fill from :func:`reduce_quotes` must not move.

    The entry price is the open of the first one-second bar at or after the clock. Bars
    with a later timestamp are multiplied by 1.37. The exit price uses only bars starting
    strictly before the deadline. Three auctions are read back from the extract and
    compared to the stored prices.
    """
    if events.empty:
        msg = "no events to check"
        raise RuntimeError(msg)
    picks = events.sort_values(["d", "tenor_years"], kind="mergesort").iloc[
        [0, len(events) // 2, len(events) - 1]
    ]
    checked = 0
    examples: list[dict[str, Any]] = []
    for record in picks.itertuples(index=False):
        day = as_date(record.d)
        root = str(record.root)
        example: dict[str, Any] = {
            "auction_date": day.isoformat(),
            "tenor_years": int(record.tenor_years),
            "root": root,
            "tick_points": float(record.tick_points),
            "fills": {},
        }
        hand_pre = leg_returns(
            np.array([float(record.pre_e_180)]), np.array([float(record.pre_x)])
        )[0]
        hand_post = leg_returns(
            np.array([float(record.post_e_5)]), np.array([float(record.post_x_5_180)])
        )[0]
        dur = float(record.duration)
        hand_gross = (-float(hand_pre) + float(hand_post)) / dur
        if abs(hand_gross - float(record.gross_bp)) > 1e-9:
            msg = "stored gross does not match the hand calculation on the stored prices"
            raise RuntimeError(msg)
        example["gross_bp"] = hand_gross
        example["net_bp"] = float(record.net_bp)
        example["cost_bp"] = float(record.cost_bp)
        session = pd.DataFrame(
            {
                "key": ["session"],
                "start": [clock_utc(day, 9, 45)],
                "end": [clock_utc(day, 16, 30)],
            }
        )
        bars = auc1.bars_1s_windows(root, session)
        for label, hour, minute, side in (
            ("pre_e_180", 10, 0, "first"),
            ("post_e_5", 13, 5, "first"),
            ("pre_x", 12, 59, "last"),
            ("post_x_5_180", 16, 5, "last"),
        ):
            stamp = clock_utc(day, hour, minute)
            got = _picked_price(bars, stamp, side)
            if got is None:
                msg = f"fresh read found no {label} fill"
                raise RuntimeError(msg)
            fill_ts, fill_px = got
            bad = bars.copy()
            if side == "first":
                bad.loc[bad["ts"] > fill_ts, ["open", "high", "low", "close"]] *= 1.37
            else:
                bad.loc[bad["ts"] >= stamp, ["open", "high", "low", "close"]] *= 1.37
            again = _picked_price(bad, stamp, side)
            if again is None or again[0] != fill_ts or again[1] != fill_px:
                msg = f"{label} changed after corrupting bars outside the fill rule"
                raise RuntimeError(msg)
            if abs(fill_px - float(getattr(record, label))) > 1e-9:
                msg = f"stored {label} does not match a fresh bar read"
                raise RuntimeError(msg)
            if pd.Timestamp(fill_ts).tz_convert(NY).date() != day:
                msg = f"{label} fill is not on the auction's New York date"
                raise RuntimeError(msg)
            example["fills"][label] = {"ts": pd.Timestamp(fill_ts).isoformat(), "price": fill_px}
            checked += 1
        examples.append(example)
    if str(PRIMARY_ROOT[int(picks.iloc[0]["tenor_years"])]) != str(picks.iloc[0]["root"]):
        msg = "root map does not match the event"
        raise RuntimeError(msg)
    return {"bar_fills_checked": checked, "examples": examples, "passed": True}


def assert_results_ignored(
    screens: dict[str, Any],
    book: dict[str, pd.DataFrame],
    ticks: pd.DataFrame,
    events: pd.DataFrame,
) -> dict[str, Any]:
    """Rebuild the primary set with every auction result field overwritten.

    The pre-leg and the primary trade are calendar rules. They may read the tenor and
    the closing time. They may not read yields, allotments or offering size.
    """
    poisoned = dict(screens)
    auctions = screens["auctions"].copy()
    touched = [field for field in RESULT_FIELDS if field in auctions.columns]
    for field in touched:
        auctions[field] = -12345.0
    poisoned["auctions"] = auctions
    again, _, _ = build_event_frame(poisoned, book, ticks)
    left = events.sort_values(["d", "tenor_years"], kind="mergesort")
    right = again.sort_values(["d", "tenor_years"], kind="mergesort")
    if len(left) != len(right):
        msg = "poisoning auction results changed which auctions are traded"
        raise RuntimeError(msg)
    for column in ("pre_leg_bp", "post_leg_bp", "gross_bp", "net_bp", "pre_e_180", "post_e_5"):
        gap = np.nanmax(
            np.abs(
                left[column].to_numpy(dtype=np.float64) - right[column].to_numpy(dtype=np.float64)
            )
        )
        if not math.isfinite(float(gap)) or float(gap) > 1e-9:
            msg = f"poisoning auction results changed {column}"
            raise RuntimeError(msg)
    return {"result_fields_ignored": touched, "n_auctions": len(left), "passed": True}


def json_ready(value: Any) -> Any:  # noqa: PLR0911
    """Strict JSON: dates to ISO strings, non-finite floats to null."""
    if isinstance(value, dict):
        return {str(k): json_ready(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_ready(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    return value


def data_notes(
    events: pd.DataFrame, ticks: pd.DataFrame, screens: dict[str, Any], fail_counts: dict[str, int]
) -> dict[str, Any]:
    """Facts about the extract that a reader of the P&L should see."""
    zt = ticks.loc[ticks["root"].eq("ZT")].sort_values("d")
    old = zt.loc[zt["tick_points"] > 0.005]
    new = zt.loc[zt["tick_points"] < 0.005]
    notes: dict[str, Any] = {
        "price_failures": fail_counts,
        "n_degraded_dates": len(screens["degraded"]),
        "n_early_close_sessions": len(screens["early"]),
        "n_fomc_statement_dates": len(screens["statement"]),
        "n_primary": len(events),
        "n_mdp2_primary": int(events["mdp2"].sum()) if len(events) else 0,
        "n_roll_symbol_checked": len(events),
        "fill_delay": fill_delay_report(events) if len(events) else {},
        "zt_tick": {
            "old_points": float(old["tick_points"].median()) if len(old) else None,
            "old_last": old["d"].max().isoformat() if len(old) else None,
            "new_points": float(new["tick_points"].median()) if len(new) else None,
            "new_first": new["d"].min().isoformat() if len(new) else None,
        },
        "same_day_two_auctions_rule": (
            "A 13:00 auction is kept when the same day also has an 11:30 auction. "
            "Only the off-time auction is removed, by the close-time rule."
        ),
        "early_close_last_hour_counts": screens["early_hour_counts"],
        "early_close_rule": (
            "New York hour of the last ZN 1-minute bar is below 14. No session ends at 14 or 15."
        ),
        "control_bound": (
            "Same weekday, 7 days before and after; move only earlier or only later; "
            "stay inside the auction's window. No calendar-day cap. FRN dates are auction days."
        ),
        "n_frn": screens["n_frn"],
        "n_frn_only_dates": screens["n_frn_only_dates"],
        "small_value_test": {
            "auction_date": SMALL_VALUE_TEST_DAY.isoformat(),
            "tenor_years": SMALL_VALUE_TEST_TENOR,
            "offering_usd": 25_000_000,
            "filter": "date and tenor only; offering amount is not an input",
        },
        "mdp2_end": MDP2_END.isoformat(),
        "n_conditioner_warmup_before_sample": int(
            (
                screens["auctions"]["kind"].eq("nominal")
                & screens["auctions"]["tenor_years"].isin(PRIMARY_TENORS)
                & screens["auctions"]["d"].map(as_date).lt(SAMPLE_START)
            ).sum()
        ),
    }
    if len(events):
        sizes = events.groupby(events["d"].map(as_date)).size()
        notes["n_days_with_two_primary_auctions"] = int((sizes > 1).sum())
        notes["max_primary_auctions_on_a_day"] = int(sizes.max())
        before = events["control_before"].map(optional_date)
        after = events["control_after"].map(optional_date)
        auction_day = events["d"].map(as_date)
        before_lag = [
            (a - b).days for a, b in zip(auction_day, before, strict=True) if b is not None
        ]
        after_lag = [(b - a).days for a, b in zip(auction_day, after, strict=True) if b is not None]
        notes["control_before_lag_days"] = _lag_summary(before_lag)
        notes["control_after_lag_days"] = _lag_summary(after_lag)
    return notes


def _lag_summary(lags: list[int]) -> dict[str, float | int | None]:
    """How far a matched control sits from the auction, in calendar days."""
    if not lags:
        return {"n": 0, "median": None, "max": None}
    arr = np.asarray(lags, dtype=np.float64)
    return {"n": int(arr.size), "median": float(np.median(arr)), "max": int(arr.max())}


def kills(
    primary: dict[str, Any], placebo: dict[str, Any], decay: dict[str, Any]
) -> tuple[list[dict[str, Any]], str]:
    """Apply the five pre-registered kill criteria. Holdout data are not in the extract."""
    dev = primary["development"]
    val = primary["validation"]
    dev_t = dev["nw_t"]
    dev_net = dev["mean_net_bp"]
    k1_fail = (
        dev_net is None
        or not math.isfinite(float(dev_net))
        or float(dev_net) <= 0.0
        or dev_t is None
        or not math.isfinite(float(dev_t))
        or float(dev_t) < 2.0
    )
    val_net = val["mean_net_bp"]
    k2_fail = val_net is None or not math.isfinite(float(val_net)) or float(val_net) <= 0.0
    k3_windows: list[str] = []
    for name in ("development", "validation"):
        block = placebo[name]
        g_a = block["auction"]["mean_gross_bp"]
        g_c = block["control"]["mean_gross_bp"]
        t_c = block["control"]["gross_nw_t"]
        if g_a is None or g_c is None or t_c is None:
            continue
        # Literal rule, both windows. When auction gross is negative the inequality
        # is not "the control copies the auction", and existence already requires
        # development gross > 0, so the watch/reject split is unchanged by that case.
        if float(g_c) >= 0.5 * float(g_a) and float(t_c) >= 2.0:
            k3_windows.append(name)
    k3_fail = len(k3_windows) > 0
    exist_t = dev["gross_nw_t"]
    exist_g = dev["mean_gross_bp"]
    existence = (
        exist_g is not None
        and exist_t is not None
        and math.isfinite(float(exist_g))
        and math.isfinite(float(exist_t))
        and float(exist_g) > 0.0
        and float(exist_t) >= 2.0
        and not k3_fail
    )
    if k1_fail and existence:
        decision = "watch"
    elif (not k1_fail) and (not k2_fail) and (not k3_fail):
        decision = "pending_holdout"
    else:
        decision = "rejected"
    rows = [
        {
            "id": "K1_development",
            "verdict": "reject" if k1_fail else "pass",
            "evidence": f"development mean net {dev_net} bp, NW t {dev_t}, n {dev['n_auctions']}",
        },
        {
            "id": "K2_validation",
            "verdict": "reject" if k2_fail else "pass",
            "evidence": f"validation mean net {val_net} bp, n {val['n_auctions']}",
        },
        {
            "id": "K3_placebo",
            "verdict": "reject" if k3_fail else "pass",
            "evidence": (
                f"windows where control gross >= half of auction gross and control t >= 2: "
                f"{k3_windows or 'none'}. "
                "Control statistic is the per-auction mean of available controls, "
                "Newey-West t over auctions in time order, kept inside the window."
            ),
        },
        {
            "id": "K4_execution_decay",
            "verdict": decay["development"]["verdict"],
            "evidence": json.dumps(
                json_ready({"development": decay["development"], "validation": decay["validation"]})
            ),
        },
        {
            "id": "K5_holdout",
            "verdict": "not_run",
            "evidence": (
                "Extract removes every row from 2024-08-01 on. "
                "Holdout is Claude's, once, and only if K1-K3 pass."
            ),
        },
    ]
    return rows, decision


def needed_dates(screens: dict[str, Any]) -> dict[str, set[date]]:
    """Dates to price, by root: clean auctions (including FOMC days for history) and controls."""
    needed: dict[str, set[date]] = {root: set() for root in ROOTS}
    valid = control_calendar(screens)
    auctions = screens["auctions"]
    for record in auctions.itertuples(index=False):
        day = as_date(record.d)
        tenor = int(record.tenor_years)
        if str(record.kind) != "nominal" or str(record.close_et) != "13:00":
            continue
        if not (SAMPLE_START <= day <= SAMPLE_END):
            continue
        if (
            day in screens["early"]
            or day in screens["degraded"]
            or day in screens["quality_exclude"]
        ):
            continue
        roots = roots_for_auction(tenor, day)
        for root in roots:
            needed[root].add(day)
        # Controls for every root this auction can be traded on, including TN and the
        # 10-year spillover roots. AUC-1b reuses those control prices.
        if tenor not in PRIMARY_ROOT or day in screens["statement"]:
            continue
        before, after, _rb, _ra = assign_controls(day, valid)
        for root in roots:
            if before is not None:
                needed[root].add(before)
            if after is not None:
                needed[root].add(after)
    return needed


def history_frame(
    screens: dict[str, Any], book: dict[str, pd.DataFrame], ticks: pd.DataFrame
) -> pd.DataFrame:
    """Same-tenor history for the conditioners, with the 2009 auctions kept as warm-up.

    Dealer share and offering size come from every nominal auction of a primary tenor,
    including 2009, early closes, FOMC days and degraded days. TIPS and FRNs are not
    the same auction. The pre-leg concession is filled only when the 13:00 pre-leg
    printed on a session that is not early, degraded or quality-excluded. A 2009 row
    has no futures print in this extract, so its concession is missing and the trail
    skips it. ``ticks`` is unused: the concession is a price ratio.
    """
    del ticks
    rows: list[dict[str, Any]] = []
    auctions = screens["auctions"]
    keep = auctions["kind"].eq("nominal") & auctions["tenor_years"].isin(PRIMARY_TENORS)
    for record in auctions.loc[keep].itertuples(index=False):
        day = as_date(record.d)
        if day > SAMPLE_END:
            continue
        tenor = int(record.tenor_years)
        root = PRIMARY_ROOT[tenor]
        concession = math.nan
        tradable_clock = (
            str(record.close_et) == "13:00"
            and day not in screens["early"]
            and day not in screens["degraded"]
            and day not in screens["quality_exclude"]
        )
        if tradable_clock:
            price = lookup_prices(book, root, day)
            if price is not None:
                entry = label_price(price, day, "pre_e_180")
                exit_ = label_price(price, day, "pre_x")
                if math.isfinite(entry) and entry > 0.0 and math.isfinite(exit_):
                    concession = -float(leg_returns(np.array([entry]), np.array([exit_]))[0])
        rows.append(
            {
                "d": day,
                "close_et": str(record.close_et),
                "tenor_years": tenor,
                "root": root,
                "reopening": bool(record.reopening),
                "offering_amt": float(record.offering_amt),
                "dealer_share": dealer_share(
                    float(record.primary_dealer_accepted),
                    float(record.total_accepted),
                    float(record.soma_accepted),
                ),
                "concession_pbps": concession,
            }
        )
    return pd.DataFrame(rows)


def assert_control_calendar(events: pd.DataFrame, screens: dict[str, Any]) -> None:
    """Every matched control stays inside the window and off the auction calendar."""
    blocked = (
        screens["any_auction"]
        | screens["statement"]
        | screens["early"]
        | screens["degraded"]
        | screens["quality_exclude"]
    )
    for record in events.itertuples(index=False):
        auction_day = as_date(record.d)
        auction_window = window_name(auction_day)
        before = optional_date(record.control_before)
        after = optional_date(record.control_after)
        if before is not None and (
            before > auction_day - timedelta(days=7)
            or window_name(before) != auction_window
            or before in blocked
        ):
            msg = f"before control {before} is not a clean earlier day for {auction_day}"
            raise RuntimeError(msg)
        if after is not None and (
            after < auction_day + timedelta(days=7)
            or window_name(after) != auction_window
            or after in blocked
        ):
            msg = f"after control {after} is not a clean later day for {auction_day}"
            raise RuntimeError(msg)


def family_deflated_sharpe(
    cells: list[dict[str, Any]], cond: list[dict[str, Any]]
) -> dict[str, Any]:
    """Deflated Sharpe of the best of the 228 distinct trials.

    The selected trial is the one with the highest per-event Sharpe. Grid cells use
    net yield bp. Conditioner Sharpes use the high side's net, so they enter the same
    cross-section. N stays 228 when a Sharpe is missing.
    """
    trials = [*cells, *cond]
    if len(trials) != N_FAMILY:
        msg = f"expected {N_FAMILY} trials, got {len(trials)}"
        raise RuntimeError(msg)
    variance, n_finite = sharpe_cross_section_var([trial.get("per_event_sr") for trial in trials])
    best_i: int | None = None
    best_sr = -math.inf
    for i, trial in enumerate(trials):
        sharpe = _finite_number(trial.get("per_event_sr"))
        if sharpe is None or sharpe <= best_sr:
            continue
        best_sr = sharpe
        best_i = i
    if best_i is None:
        return {"cell": None, "sr_cross_section_var": variance, "n_finite_sharpes": n_finite}
    winner = trials[best_i]
    n_obs = int(winner.get("sr_n") or 0)
    skew = _finite_number(winner.get("skew"))
    kurt = _finite_number(winner.get("kurtosis_pearson"))
    payload = deflated_sharpe(
        best_sr,
        n_obs,
        N_FAMILY,
        math.nan if skew is None else skew,
        math.nan if kurt is None else kurt,
        sr_variance=variance,
    )
    payload["n_finite_sharpes"] = n_finite
    payload["cell"] = {
        "family": winner.get("family"),
        "id": winner.get("id"),
        "leg": winner.get("leg"),
        "tenor_years": winner.get("tenor_years"),
        "root": winner.get("root"),
        "window_min": winner.get("window_min"),
        "post_start_min": winner.get("post_start_min"),
        "n_auctions": winner.get("n_auctions", winner.get("n_high")),
        "mean_net_bp": winner.get("mean_net_bp"),
        "sr_definition": winner.get("sr_definition"),
    }
    return payload


def compact_stats(frame: pd.DataFrame) -> dict[str, float | int | None]:
    """The six AUC-1b fields. Means are per auction, in yield-equivalent bp."""
    stats = summarise(frame)
    return {key: stats[key] for key in COMPACT_KEYS}


def _raw_mapped(
    screens: dict[str, Any],
    book: dict[str, pd.DataFrame],
    ticks: pd.DataFrame,
    cache: dict[tuple[int, str], pd.DataFrame],
    pair: tuple[int, str],
) -> pd.DataFrame:
    """One tenor on one root, cached. TN is not spliced here."""
    if pair not in cache:
        tenor, root = pair
        cache[pair] = prepare_mapped(screens, book, ticks, tenor, root)
    return cache[pair]


def sleeve_frame(
    screens: dict[str, Any],
    book: dict[str, pd.DataFrame],
    ticks: pd.DataFrame,
    cache: dict[tuple[int, str], pd.DataFrame],
    sleeve: str,
) -> pd.DataFrame:
    """Auctions in one AUC-1b sleeve, minutes days removed.

    A TN sleeve uses ZN before 2016-01-12 and TN from that date. A missing TN print
    is not replaced with ZN. FOMC minutes days are dropped here; the other AUC-1
    screens, including the 2021-12-02 test, already ran inside ``prepare_mapped``.
    """
    parts: list[pd.DataFrame] = []
    for tenor, root in AUC1B_SLEEVES[sleeve]:
        if root == "TN":
            early = _raw_mapped(screens, book, ticks, cache, (tenor, "ZN"))
            late = _raw_mapped(screens, book, ticks, cache, (tenor, "TN"))
            if not early.empty:
                kept = early.loc[early["d"].map(as_date) < TN_START]
                if not kept.empty:
                    parts.append(kept)
            if not late.empty:
                parts.append(late)
            continue
        mapped = _raw_mapped(screens, book, ticks, cache, (tenor, root))
        if not mapped.empty:
            parts.append(mapped)
    if not parts:
        return pd.DataFrame()
    frame = pd.concat(parts, ignore_index=True)
    day = frame["d"].map(as_date)
    tenor_values = frame["tenor_years"].astype(int)
    test = [
        is_small_value_test(one_day, one_tenor)
        for one_day, one_tenor in zip(day, tenor_values, strict=True)
    ]
    keep = ~frame["minutes_day"].astype(bool) & ~np.asarray(test, dtype=bool)
    return frame.loc[keep].reset_index(drop=True)


def auc1b_specs() -> list[dict[str, Any]]:
    """The 50 AUC-1b variants. Pre-only cells are not repeated across post starts."""
    specs: list[dict[str, Any]] = []
    for sleeve, roots in AUC1B_SLEEVES.items():
        described = [{"tenor_years": tenor, "root": root} for tenor, root in roots]
        for leg in ("pre", "post", "both"):
            starts: tuple[int | None, ...] = (None,) if leg == "pre" else AUC1B_POST_STARTS
            for width in AUC1B_WIDTHS:
                for start in starts:
                    label = "na" if start is None else str(start)
                    specs.append(
                        {
                            "id": f"{sleeve}|{leg}|w{width}|s{label}",
                            "sleeve": sleeve,
                            "leg": leg,
                            "window_min": width,
                            "post_start_min": start,
                            "roots": described,
                        }
                    )
    if len(specs) != AUC1B_N_VARIANTS:
        msg = f"expected {AUC1B_N_VARIANTS} AUC-1b variants, got {len(specs)}"
        raise RuntimeError(msg)
    return specs


def _auc1b_eligible(row: dict[str, Any]) -> bool:
    """Development-only eligibility. Validation is not read."""
    dev = row["development"]
    late = row["development_2015_2018"]
    t_stat = _finite_number(dev["nw_t"])
    late_net = _finite_number(late["mean_net_bp"])
    return (
        int(dev["n_auctions"]) >= AUC1B_MIN_N
        and t_stat is not None
        and int(late["n_auctions"]) >= AUC1B_MIN_LATE_N
        and late_net is not None
        and late_net > 0.0
    )


def _auc1b_rank(row: dict[str, Any], sleeve_order: dict[str, int]) -> tuple[object, ...]:
    """Sort key. Reads development fields only."""
    dev = row["development"]
    t_stat = _finite_number(dev["nw_t"])
    start = row["post_start_min"]
    start_rank = -int(start) if isinstance(start, int) else 0
    return (
        bool(row["eligible"]),
        t_stat if t_stat is not None else -1e18,
        int(dev["n_auctions"]),
        -sleeve_order[str(row["sleeve"])],
        int(row["window_min"]),
        start_rank,
    )


def _between(frame: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Rows whose New York session date is inside ``start``..``end``."""
    if frame.empty:
        return frame
    days = frame["d"].map(as_date)
    return frame.loc[(days >= start) & (days <= end)]


def auc1b_spec(winner: dict[str, Any]) -> dict[str, Any]:
    """Machine-readable specification of the selected AUC-1b rule."""
    width = int(winner["window_min"])
    start = winner["post_start_min"]
    leg = str(winner["leg"])
    clocks: dict[str, str] = {}
    if leg in {"pre", "both"}:
        clocks["pre_entry"] = f"first trade at or after Tc-{width} min"
        clocks["pre_exit"] = "last trade before Tc-1 min"
        clocks["pre_position"] = "short one DV01"
    if leg in {"post", "both"}:
        clocks["post_entry"] = f"first trade at or after Tc+{start} min"
        clocks["post_exit"] = f"last trade before Tc+{int(start) + width} min"
        clocks["post_position"] = "long one DV01"
    return {
        "name": "AUC-1b",
        "events": (
            "Nominal fixed-coupon note and bond auctions with a 13:00 New York close, "
            "same screens as AUC-1, plus: drop FOMC minutes days, drop the 2021-12-02 "
            "20-year small-value test, and do not trade 7-year auctions."
        ),
        "sleeve": winner["sleeve"],
        "contracts": winner["roots"],
        "tn_rule": (
            "Where the sleeve names TN, use ZN before 2016-01-12 and TN on and after "
            "that date. A missing TN print is not filled with ZN."
        ),
        "leg": leg,
        "window_min": width,
        "post_start_min": start,
        "clocks": clocks,
        "sizing": "One DV01 unit per auction. No volatility target and no result-based size.",
        "costs": (
            "Each traded leg costs one tick of that contract on that date plus USD 2.50, "
            "converted at that leg's entry price and divided by the pre-registered duration."
        ),
        "pnl": "Yield-equivalent bp. Development and validation are never pooled.",
        "decision_time": (
            "Calendar, tenor and the sleeve are known before the close. "
            "No auction result field enters the decision."
        ),
        "selection_rule": (
            "50 variants: 5 sleeves, legs {pre, post, both}, widths {60, 180}, "
            "post starts {2, 5}. Pre-only is not repeated across starts. "
            "Eligible when development n >= 40, the net Newey-West t is finite, and "
            "2015-01-01..2018-12-31 has n >= 20 and mean net > 0. "
            "The winner maximises the full-development net Newey-West t. "
            "Ties: more auctions, earlier sleeve, longer window, earlier post start. "
            "Validation is not an input. If none are eligible, take the highest "
            "development t among variants with n >= 40 and mark the fallback."
        ),
    }


def _mechanism_sentence(leg: str) -> str:
    """Why this leg could, or could not, clear costs after 2024."""
    if leg == "pre":
        return (
            "The book is the pre-close concession only, so it pays one round trip. "
            "That flow is the hedge of supply the street already knows is coming, "
            "and it does not need the post-result rebound to stay open for hours."
        )
    if leg == "post":
        return (
            "The book is the post-result rebound only, one round trip. It clears costs "
            "after 2024 only if that rebound still exceeds one tick once the result is "
            "out. The long post-result window was the fragile leg in the pre-registered study."
        )
    return (
        "The book is short into the auction and long after the result. Both legs pay a "
        "round trip, so the gross move has to clear about two ticks in yield terms."
    )


def auc1b_why(winner: dict[str, Any], *, gate: bool, fallback: bool) -> str:
    """Why the selected rule should, or should not, be expected to clear costs after 2024."""
    dev = winner["development"]
    val = winner["validation"]
    late = winner["development_2015_2018"]
    sentences = [
        (
            "AUC-1b keeps a calendar rule and charges one tick plus USD 2.50 at each "
            f"leg's own entry price. The selected sleeve is {winner['sleeve']}, leg "
            f"{winner['leg']}, window {winner['window_min']} minutes"
            + (
                f", post start +{winner['post_start_min']} minutes."
                if winner["post_start_min"] is not None
                else "."
            )
        ),
        _mechanism_sentence(str(winner["leg"])),
        (
            "Seven-year auctions are out because there is no 7-year future. FOMC minutes "
            "days are out because the 14:00 release is a different event inside a long "
            "post-leg. The sleeve was chosen by the development rule above, not by "
            "sorting on validation."
        ),
        (
            f"Development net is {dev['mean_net_bp']} yield bp "
            f"(NW t {dev['nw_t']}, n {dev['n_auctions']}, cost {dev['mean_cost_bp']} bp). "
            f"The 2015-2018 slice of development is net {late['mean_net_bp']} bp "
            f"(n {late['n_auctions']})."
        ),
        (
            "A positive development number survives after 2024 only if dealers still "
            "hedge anticipated coupon supply in the front future by enough to clear one "
            "tick on the chosen contract. Staff Report 1188 already finds the cash "
            "pressure smaller after 2014, which is why the 2015-2018 sign is a filter."
        ),
        (
            f"Validation net is {val['mean_net_bp']} bp (NW t {val['nw_t']}, "
            f"n {val['n_auctions']}). This window was already seen in round 1, so a "
            "positive validation number is not clean evidence. A non-positive validation "
            "net is still a veto on opening the holdout."
        ),
        (
            "The holdout gate passes: development net NW t is at least 2.5 and "
            "validation net is positive."
            if gate
            else (
                "The holdout gate fails, so this proposal does not open the "
                "2024-08-01..2026-11-20 sample."
            )
        ),
    ]
    if fallback:
        sentences.append(
            "No searched variant had a positive 2015-2018 net with enough auctions, "
            "so the selection fell back to the highest full-development t. That is a "
            "further reason not to expect the edge after 2024."
        )
    return " ".join(sentences)


def auc1b_kills(winner: dict[str, Any]) -> list[dict[str, str]]:
    """Falsifiable kills. Holdout rows stay ``not_run``."""
    dev_t = _finite_number(winner["development"]["nw_t"])
    val_net = _finite_number(winner["validation"]["mean_net_bp"])
    late_net = _finite_number(winner["development_2015_2018"]["mean_net_bp"])
    return [
        {
            "id": "B1_development_t",
            "rule": "Development net Newey-West t < 2.5 → do not open the holdout.",
            "verdict_now": "pass" if dev_t is not None and dev_t >= 2.5 else "fail",
        },
        {
            "id": "B2_validation_net",
            "rule": (
                "Validation mean net <= 0 → do not open the holdout. "
                "A pass is not clean evidence: round 1 already saw this sample."
            ),
            "verdict_now": "pass" if val_net is not None and val_net > 0.0 else "fail",
        },
        {
            "id": "B3_late_development",
            "rule": (
                "Mean net over 2015-01-01..2018-12-31 <= 0 → the early sample carries "
                "the result; do not expect it after 2024."
            ),
            "verdict_now": "pass" if late_net is not None and late_net > 0.0 else "fail",
        },
        {
            "id": "B4_holdout_net",
            "rule": "Holdout mean net <= 0 → reject.",
            "verdict_now": "not_run",
        },
        {
            "id": "B5_holdout_gross",
            "rule": "Holdout mean gross <= 0 → reject.",
            "verdict_now": "not_run",
        },
        {
            "id": "B6_holdout_placebo",
            "rule": (
                "Holdout control-day mean gross >= 50% of auction-day gross and "
                "control Newey-West t >= 2 → reject, as a time-of-day pattern."
            ),
            "verdict_now": "not_run",
        },
        {
            "id": "B7_holdout_n",
            "rule": "Fewer than 30 holdout auctions → do not promote.",
            "verdict_now": "not_run",
        },
        {
            "id": "B8_holdout_one_year",
            "rule": (
                "If dropping any single calendar year from the holdout changes the sign "
                "of mean net → reject."
            ),
            "verdict_now": "not_run",
        },
        {
            "id": "B9_holdout_cost",
            "rule": (
                "If the traded leg's holdout mean gross does not exceed that leg's mean "
                "cost → reject."
            ),
            "verdict_now": "not_run",
        },
    ]


def tenor_breakdown(frame: pd.DataFrame) -> dict[str, Any]:
    """Per-tenor headline stats for one AUC-1b sample."""
    out: dict[str, Any] = {}
    if frame.empty or "tenor_years" not in frame.columns:
        return out
    for key, group in frame.groupby("tenor_years", sort=True):
        stats = summarise(group)
        stats["root"] = str(group["root"].iloc[0])
        stats["mean_gross_pbps"] = float((group["gross_bp"] * group["duration"]).mean())
        out[str(int(key))] = stats
    return out


def with_control_dates(frame: pd.DataFrame, screens: dict[str, Any]) -> pd.DataFrame:
    """Attach the same in-window controls the primary study uses."""
    valid = control_calendar(screens)
    out = frame.copy()
    befores: list[date | None] = []
    afters: list[date | None] = []
    replaced_before: list[bool] = []
    replaced_after: list[bool] = []
    for day in out["d"].tolist():
        before, after, flag_before, flag_after = assign_controls(as_date(day), valid)
        befores.append(before)
        afters.append(after)
        replaced_before.append(flag_before)
        replaced_after.append(flag_after)
    out["control_before"] = befores
    out["control_after"] = afters
    out["control_before_replaced"] = replaced_before
    out["control_after_replaced"] = replaced_after
    return out


def make_auc1b_figures(
    rows: list[dict[str, Any]], winner_frame: pd.DataFrame, winner_id: str
) -> None:
    """Development t across the 50 variants, and cumulative P&L of the winner."""
    fig, ax = plt.subplots(figsize=(11.5, 4.6))
    heights: list[float] = []
    colors: list[str] = []
    for row in rows:
        t_stat = _finite_number(row["development"]["nw_t"])
        heights.append(math.nan if t_stat is None else t_stat)
        colors.append("#1f4e79" if row["id"] == winner_id else "#b7c4d4")
    ax.bar(np.arange(len(heights)), heights, color=colors, width=0.8)
    ax.axhline(2.5, color="#9b2c2c", lw=0.8, label="holdout gate, t = 2.5")
    ax.axhline(0.0, color="0.5", lw=0.6)
    ax.set_xlabel("variant index, search order")
    ax.set_ylabel("development net Newey-West t")
    ax.set_title(f"AUC-1b search ({len(rows)} variants); selected bar in blue")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT / "auc1b_development_t.png", dpi=140)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.6), sharey=False)
    for axis, name in zip(axes, ("development", "validation"), strict=True):
        part = winner_frame.loc[winner_frame["window"].eq(name)].sort_values(
            ["d", "tenor_years"], kind="mergesort"
        )
        if part.empty:
            axis.set_title(name)
            continue
        dates = pd.to_datetime(part["d"])
        axis.plot(dates, part["net_bp"].cumsum(), color="#1f4e79", lw=1.5, label="net")
        axis.plot(dates, part["gross_bp"].cumsum(), color="#7aa0c4", lw=1.1, label="gross")
        axis.axhline(0.0, color="0.6", lw=0.6)
        axis.set_title(name)
        axis.set_ylabel("cumulative yield-equivalent bp")
        axis.legend(frameon=False, fontsize=8)
    fig.suptitle(f"AUC-1b cumulative P&L ({winner_id})")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(OUT / "auc1b_cumulative_net_pnl.png", dpi=140)
    plt.close(fig)


def build_auc1b(  # noqa: PLR0915
    screens: dict[str, Any], book: dict[str, pd.DataFrame], ticks: pd.DataFrame
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Search the 50 variants on development, then record validation.

    The rank uses only development objects. Validation columns are attached for the
    report and are not passed into the rank.
    """
    cache: dict[tuple[int, str], pd.DataFrame] = {}
    frames = {sleeve: sleeve_frame(screens, book, ticks, cache, sleeve) for sleeve in AUC1B_SLEEVES}
    rows: list[dict[str, Any]] = []
    priced_by_id: dict[str, pd.DataFrame] = {}
    for spec in auc1b_specs():
        raw = frames[str(spec["sleeve"])]
        start = 5 if spec["post_start_min"] is None else int(spec["post_start_min"])
        priced = cell_pnl(raw, str(spec["leg"]), int(spec["window_min"]), start)
        dev = priced.loc[priced["window"].eq("development")] if not priced.empty else priced
        val = priced.loc[priced["window"].eq("validation")] if not priced.empty else priced
        late = _between(dev, LATE_DEV_START, DEV_END)
        net = dev["net_bp"].to_numpy(dtype=np.float64) if not dev.empty else np.array([])
        sharpe, skew, kurt = per_event_sr(net) if net.size else (math.nan, math.nan, math.nan)
        row: dict[str, Any] = {
            **spec,
            "development": compact_stats(dev),
            "validation": compact_stats(val),
            "development_2015_2018": compact_stats(late),
            "development_per_event_sr": sharpe if net.size else None,
            "development_skew": skew if net.size else None,
            "development_kurtosis_pearson": kurt if net.size else None,
            "selected": False,
        }
        row["eligible"] = _auc1b_eligible(row)
        rows.append(row)
        priced_by_id[str(spec["id"])] = priced
    if len(rows) != AUC1B_N_VARIANTS:
        msg = f"scored {len(rows)} AUC-1b variants"
        raise RuntimeError(msg)
    sleeve_order = {name: i for i, name in enumerate(AUC1B_SLEEVES)}
    any_eligible = any(bool(row["eligible"]) for row in rows)
    best_i: int | None = None
    best_key: tuple[object, ...] | None = None
    for i, row in enumerate(rows):
        if not any_eligible and int(row["development"]["n_auctions"]) < AUC1B_MIN_N:
            continue
        # Rank sees sleeve, window, post start, eligibility and development stats only.
        key = _auc1b_rank(
            {
                "sleeve": row["sleeve"],
                "window_min": row["window_min"],
                "post_start_min": row["post_start_min"],
                "eligible": row["eligible"],
                "development": row["development"],
            },
            sleeve_order,
        )
        if best_key is None or key > best_key:
            best_key = key
            best_i = i
    if best_i is None:
        msg = "AUC-1b search did not select a variant"
        raise RuntimeError(msg)
    rows[best_i]["selected"] = True
    winner = rows[best_i]
    winner_frame = priced_by_id[str(winner["id"])]
    dev_t = _finite_number(winner["development"]["nw_t"])
    val_net = _finite_number(winner["validation"]["mean_net_bp"])
    gate = dev_t is not None and dev_t >= 2.5 and val_net is not None and val_net > 0.0
    fallback = not any_eligible
    variance, n_finite = sharpe_cross_section_var([row["development_per_event_sr"] for row in rows])
    sharpe = _finite_number(winner["development_per_event_sr"])
    skew = _finite_number(winner["development_skew"])
    kurt = _finite_number(winner["development_kurtosis_pearson"])
    dsr = deflated_sharpe(
        math.nan if sharpe is None else sharpe,
        int(winner["development"]["n_auctions"]),
        AUC1B_N_VARIANTS,
        math.nan if skew is None else skew,
        math.nan if kurt is None else kurt,
        sr_variance=variance,
    )
    dsr["n_finite_sharpes"] = n_finite
    dev_full = winner_frame.loc[winner_frame["window"].eq("development")]
    val_full = winner_frame.loc[winner_frame["window"].eq("validation")]
    marked = with_control_dates(winner_frame, screens) if not winner_frame.empty else winner_frame
    controls = build_controls(marked, book, ticks) if not marked.empty else pd.DataFrame()
    placebo = {
        name: placebo_block(marked, controls, name) for name in ("development", "validation")
    }
    multi = 0
    if not dev_full.empty:
        sizes = dev_full.groupby(dev_full["d"].map(as_date)).size()
        multi = int((sizes > 1).sum())
    proposal: dict[str, Any] = {
        "name": "AUC-1b",
        "spec": auc1b_spec(winner),
        "variants_searched": rows,
        "n_variants_searched": len(rows),
        "development": winner["development"],
        "validation": winner["validation"],
        "kill_list": auc1b_kills(winner),
        "why_it_should_survive_after_2024": auc1b_why(winner, gate=gate, fallback=fallback),
        "selection": {
            "variant_id": winner["id"],
            "used_validation": False,
            "fallback_no_eligible_variant": fallback,
            "meets_holdout_gate": gate,
            "rule": auc1b_spec(winner)["selection_rule"],
        },
        "development_2015_2018": winner["development_2015_2018"],
        "development_full": summarise(dev_full),
        "validation_full": summarise(val_full),
        "by_tenor": {
            "development": tenor_breakdown(dev_full),
            "validation": tenor_breakdown(val_full),
        },
        "placebo": placebo,
        "deflated_sharpe_best_of_search": dsr,
        "n_development_days_with_two_auctions": multi,
        "validation_already_seen_in_round_1": True,
    }
    return proposal, winner_frame


def main() -> None:  # noqa: PLR0912, PLR0915
    """Load the extract, score the pre-registered trade, and write results and figures."""
    assert_formulas()
    print("formulas ok", flush=True)
    screens = load_screens()
    ticks = load_ticks()
    print(
        f"ticks {len(ticks)} early {len(screens['early'])} degraded {len(screens['degraded'])}",
        flush=True,
    )
    needed = needed_dates(screens)
    book = load_price_book(needed)
    events, excluded, fail_counts = build_event_frame(screens, book, ticks)
    print(f"primary events {len(events)} excluded rows {len(excluded)}", flush=True)
    if events.empty:
        msg = "primary set is empty"
        raise RuntimeError(msg)
    if events["d"].max() > SAMPLE_END:
        msg = "a primary auction is after 2024-07-31"
        raise RuntimeError(msg)
    gap = np.abs(events["net_bp"].to_numpy() - (events["gross_bp"] - events["cost_bp"]).to_numpy())
    if float(np.nanmax(gap)) > 1e-9:
        msg = "net P&L is not gross minus cost"
        raise RuntimeError(msg)
    for column in ("pre_e_180", "pre_x", "post_e_5", "post_x_5_180"):
        px = events[column].to_numpy(dtype=np.float64)
        if np.any((px < 50.0) | (px > 300.0) | ~np.isfinite(px)):
            msg = f"a primary price in {column} is outside 50..300 points"
            raise RuntimeError(msg)
    primary = {
        name: summarise(events.loc[events["window"].eq(name)])
        for name in ("development", "validation")
    }
    for name in ("development", "validation"):
        part = events.loc[events["window"].eq(name)]
        primary[name]["mean_gross_pbps"] = float(part["gross_pbps"].mean()) if len(part) else None
        primary[name]["mean_gross_usd"] = float(part["gross_usd"].mean()) if len(part) else None
        primary[name]["mean_net_usd"] = float(part["net_usd"].mean()) if len(part) else None
    by_tenor = {
        name: by_group(events, name, "tenor_years") for name in ("development", "validation")
    }
    events = events.copy()
    events["year"] = events["d"].map(lambda d: as_date(d).year)
    by_year = {name: by_group(events, name, "year") for name in ("development", "validation")}
    by_root = {name: by_group(events, name, "root") for name in ("development", "validation")}
    assert_control_calendar(events, screens)
    test_in_primary = events["d"].map(as_date).eq(SMALL_VALUE_TEST_DAY) & events["tenor_years"].eq(
        SMALL_VALUE_TEST_TENOR
    )
    if bool(test_in_primary.any()):
        msg = "the 2021-12-02 small-value test is still in the primary set"
        raise RuntimeError(msg)
    controls = build_controls(events, book, ticks)
    placebo = {
        name: placebo_block(events, controls, name) for name in ("development", "validation")
    }
    ex_events = events.loc[~events["minutes_day"]].copy()
    ex_minutes: dict[str, Any] = {
        name: summarise(ex_events.loc[ex_events["window"].eq(name)])
        for name in ("development", "validation")
    }
    for name in ("development", "validation"):
        part = ex_events.loc[ex_events["window"].eq(name)]
        ex_minutes[name]["mean_gross_pbps"] = (
            float(part["gross_pbps"].mean()) if len(part) else None
        )
        ex_minutes[name]["mean_gross_usd"] = float(part["gross_usd"].mean()) if len(part) else None
        ex_minutes[name]["mean_net_usd"] = float(part["net_usd"].mean()) if len(part) else None
    ex_minutes["by_tenor"] = {
        name: by_group(ex_events, name, "tenor_years") for name in ("development", "validation")
    }
    ex_minutes["by_year"] = {
        name: by_group(ex_events, name, "year") for name in ("development", "validation")
    }
    ex_minutes["placebo"] = {
        name: placebo_block(ex_events, controls, name) for name in ("development", "validation")
    }
    print("secondary family", flush=True)
    cells = secondary_family(screens, book, ticks)
    print("conditioners", flush=True)
    history = history_frame(screens, book, ticks)
    cond = conditioners(events, history)
    if len(cond) != N_CONDITIONERS:
        msg = f"expected {N_CONDITIONERS} conditioners, got {len(cond)}"
        raise RuntimeError(msg)
    p_values = [cell["p"] if cell["p"] is not None else 1.0 for cell in cells]
    p_values.extend(cell["p"] if cell["p"] is not None else 1.0 for cell in cond)
    if len(p_values) != N_FAMILY:
        msg = f"Holm family is {len(p_values)}, expected {N_FAMILY}"
        raise RuntimeError(msg)
    adjusted = holm_adjust(np.asarray(p_values, dtype=np.float64))
    for cell, holm_p in zip([*cells, *cond], adjusted, strict=True):
        cell["holm_p"] = float(holm_p)
    dsr = family_deflated_sharpe(cells, cond)
    robust = robustness(events, screens, book, ticks)
    decay = {name: execution_decay(events, name) for name in ("development", "validation")}
    kill_rows, decision = kills(primary, placebo, decay)
    print("figures", flush=True)
    path_summary = make_figures(events, controls)
    print("self-check", flush=True)
    check = {
        "bars": assert_no_lookahead(events),
        "results": assert_results_ignored(screens, book, ticks, events),
    }
    dev_events = events.loc[events["window"].eq("development")]
    mdp_split = {
        "development_mdp2": summarise(dev_events.loc[dev_events["mdp2"]]),
        "development_after_mdp2": summarise(dev_events.loc[~dev_events["mdp2"]]),
    }
    n_variants = len(cells) + len(cond)
    print("AUC-1b search", flush=True)
    proposal, winner_frame = build_auc1b(screens, book, ticks)
    make_auc1b_figures(
        proposal["variants_searched"],
        winner_frame,
        str(proposal["selection"]["variant_id"]),
    )
    results: dict[str, Any] = {
        "signal": "AUC-1",
        "study": "grok",
        "round": 2,
        "decision": decision,
        "development": primary["development"],
        "validation": primary["validation"],
        "ex_minutes": ex_minutes,
        "by_tenor": by_tenor,
        "by_root": by_root,
        "by_year": by_year,
        "placebo": placebo,
        "secondary": cells,
        "conditioners": cond,
        "robustness": robust,
        "kill_criteria": kill_rows,
        "n_variants_evaluated": n_variants,
        "family_size_holm": len(p_values),
        "deflated_sharpe_best": dsr,
        "round2_proposal": proposal,
        "excluded_auctions": excluded,
        "execution_decay": decay,
        "path": path_summary,
        "self_check": check,
        "data_problems": {
            **data_notes(events, ticks, screens, fail_counts),
            "mdp2_split_development": mdp_split,
        },
        "methods": {
            "entry": "open of the first 1-second bar with ts >= clock",
            "exit": "close of the last 1-second bar with ts < clock",
            "cost": (
                "one tick of that contract on that date plus USD 2.50, "
                "at the leg entry price, divided by duration"
            ),
            "nw_lag": "floor(4 * (T/100) ** (2/9))",
            "p_values": "two-sided normal tail of the Newey-West t",
            "conditioners": (
                "development only; within-tenor cuts; 2009 nominal auctions warm the trail; "
                "missing values are skipped"
            ),
            "holdout": "not read",
            "path_figure": "1-minute bars; P&L uses 1-second bars",
            "control_days": (
                "per-auction mean of available controls inside the same window; "
                "FRN, TIPS and nominal auction days removed; degraded and quality-excluded removed"
            ),
            "family": "224 distinct grid cells plus 4 conditioners; Holm N = 228",
            "deflated_sharpe": (
                "Bailey and Lopez de Prado (2014) with the cross-sectional variance "
                "of the 228 per-event Sharpes"
            ),
        },
    }
    (OUT / "results.json").write_text(json.dumps(json_ready(results), indent=2) + "\n")
    print("decision", decision, flush=True)
    print("DEV", primary["development"], flush=True)
    print("VAL", primary["validation"], flush=True)
    print("DEV_EX_MIN", ex_minutes["development"], flush=True)
    print("VAL_EX_MIN", ex_minutes["validation"], flush=True)
    for row in kill_rows:
        print(row["id"], row["verdict"], flush=True)
    print("PLACEBO_DEV_CONTROL", placebo["development"]["control"], flush=True)
    print("PLACEBO_DEV_DIFF", placebo["development"]["difference"], flush=True)
    print("PLACEBO_VAL_CONTROL", placebo["validation"]["control"], flush=True)
    print("PLACEBO_VAL_DIFF", placebo["validation"]["difference"], flush=True)
    print("DSR", dsr, flush=True)
    print("AUC1B_SELECTION", proposal["selection"], flush=True)
    print("AUC1B_DEV", proposal["development"], flush=True)
    print("AUC1B_VAL", proposal["validation"], flush=True)
    print("AUC1B_LATE", proposal["development_2015_2018"], flush=True)
    kills_now = [(row["id"], row["verdict_now"]) for row in proposal["kill_list"]]
    print("AUC1B_KILLS", kills_now, flush=True)
    ranked = sorted(
        proposal["variants_searched"],
        key=lambda row: (
            _finite_number(row["development"]["nw_t"]) is not None,
            _finite_number(row["development"]["nw_t"]) or -1e18,
        ),
        reverse=True,
    )
    for row in ranked[:8]:
        print(
            "TOP",
            row["id"],
            "eligible",
            row["eligible"],
            "t",
            row["development"]["nw_t"],
            "net",
            row["development"]["mean_net_bp"],
            "val_net",
            row["validation"]["mean_net_bp"],
            flush=True,
        )


if __name__ == "__main__":
    main()
