"""SEAS-1 intraday momentum into the 15:00 close, recomputed from the study extract.

The pre-registration is ``research/signals/SEAS-1/README.md``. This script is the whole
study: the trading-day calendar, the first-notice contract rule, H1, the 131-test family,
the placebo, robustness, the exploratory search and the causality self-check. It writes
``results.json`` and one figure next to itself.

Run from the repo root:

    .venv/bin/python research/signals/SEAS-1/grok/study.py
"""

from __future__ import annotations

import calendar
import json
import math
import os
import shutil
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any, ClassVar

_MPL_DIR = Path(__file__).resolve().parent / "_mplconfig"
_MPL_DIR.mkdir(parents=True, exist_ok=True)
os.environ["MPLCONFIGDIR"] = str(_MPL_DIR)

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import statsmodels.api as sm  # noqa: E402
from pandas.tseries.holiday import (  # noqa: E402
    AbstractHolidayCalendar,
    GoodFriday,
    USFederalHolidayCalendar,
)
from scipy import stats  # noqa: E402

from ustalpha.eval.desk_cost import DeskCost, load  # noqa: E402
from ustalpha.studies import seas1  # noqa: E402

OUT_DIR = Path(__file__).resolve().parent
REPO_ROOT = OUT_DIR.parents[3]
NY = "America/New_York"
FEE_USD = 2.50
DV01_K = 3.0
ROOTS: tuple[str, ...] = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
BASKET4: tuple[str, ...] = ("ZF", "ZN", "ZB", "UB")
FIVE: tuple[str, ...] = ("ZT", "ZF", "ZN", "ZB", "UB")
DURATION: dict[str, float] = {
    "ZT": 1.9,
    "ZF": 4.1,
    "ZN": 6.3,
    "TN": 8.4,
    "ZB": 13.5,
    "UB": 18.5,
}
# CME face is 200,000 for the 2-year and 100,000 for the others. The quote is points
# per 100 par, so the point value is face/100. The extract's contract_multiplier is
# unusable (2^31-1).
POINT_VALUE: dict[str, float] = {
    "ZT": 2_000.0,
    "ZF": 1_000.0,
    "ZN": 1_000.0,
    "TN": 1_000.0,
    "ZB": 1_000.0,
    "UB": 1_000.0,
}
TN_START = date(2016, 1, 12)
DEV_START, DEV_END = date(2010, 6, 7), date(2018, 12, 31)
VAL_START, VAL_END = date(2019, 1, 1), date(2022, 12, 31)
MDP2_END = date(2015, 11, 19)
VENDOR_GAPS: frozenset[date] = frozenset({date(2014, 10, 3)})
TRAIL_Z = 60
TRAIL_RV = 20
TRAIL_YEAR = 252
Z_CAP = 2.0
MIN_TRADED = 200
# A print more than five minutes before a clock is not the price at that clock.
CLOCK_STALE = 5
GATE_T = 2.5
FAMILY_PREDICTORS: tuple[str, ...] = ("rod", "onfh", "agree")
FAMILY_WINDOWS: tuple[str, ...] = ("1430_1500", "1400_1500", "1445_1500")
FAMILY_SIZINGS: tuple[str, ...] = ("sign", "zclip")
FAMILY_BOOKS: tuple[str, ...] = ("ZT", "ZF", "ZN", "TN", "ZB", "UB", "basket4")


def nw_lag(n: int) -> int:
    """Newey-West lag ``floor(4 * (T / 100) ** (2/9))``."""
    if n < 3:
        return 0
    return max(0, math.floor(4.0 * (n / 100.0) ** (2.0 / 9.0)))


def nw_t(values: np.ndarray) -> float:
    """Newey-West t of the mean. Bartlett kernel, divisor T. NaN under 10 points.

    Matches the pre-registration lag. A non-positive long-run variance returns NaN.
    """
    series = np.asarray(values, dtype=np.float64)
    series = series[np.isfinite(series)]
    n = int(series.size)
    if n < 10:
        return math.nan
    lags = min(nw_lag(n), n - 1)
    error = series - series.mean()
    long_run = float(error @ error) / n
    for lag in range(1, lags + 1):
        weight = 1.0 - lag / (lags + 1.0)
        long_run += 2.0 * weight * float(error[lag:] @ error[:-lag]) / n
    if long_run <= 0.0:
        return math.nan
    return float(series.mean() / math.sqrt(long_run / n))


def one_sided_p(t_stat: float) -> float:
    """One-sided normal p for a positive mean, from the Newey-West t."""
    if not math.isfinite(t_stat):
        return math.nan
    return float(stats.norm.sf(t_stat))


def two_sided_p(t_stat: float) -> float:
    """Two-sided normal p. The Newey-West statistic is treated as asymptotic normal."""
    if not math.isfinite(t_stat):
        return math.nan
    return float(2.0 * stats.norm.sf(abs(t_stat)))


def holm_adjust(p_values: np.ndarray) -> np.ndarray:
    """Holm step-down adjusted p-values, same order as the input. Non-finite becomes 1."""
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


def sharpe_moments(values: np.ndarray) -> tuple[float, float, float]:
    """Per-day Sharpe (mean/sd), unbiased skew, Pearson kurtosis. NaN when undefined."""
    clean = np.asarray(values, dtype=np.float64)
    clean = clean[np.isfinite(clean)]
    if clean.size < 10 or float(clean.std(ddof=1)) == 0.0:
        return math.nan, math.nan, math.nan
    sharpe = float(clean.mean() / clean.std(ddof=1))
    skew = float(stats.skew(clean, bias=False))
    kurt = float(stats.kurtosis(clean, fisher=False, bias=False))
    return sharpe, skew, kurt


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

    ``sharpe`` is mean/sd of the selected trial, not annualised. ``sr_variance`` is the
    cross-sectional variance of the trial Sharpes and replaces ``1 / (T - 1)``.
    """
    payload: dict[str, float | int | None] = {
        "sr_per_day": sharpe,
        "sr0": None,
        "dsr": None,
        "dsr_z": None,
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


def annual_sharpe(values: np.ndarray) -> float:
    """Annualised Sharpe of a daily P&L series, ``sqrt(252) * mean / sd``. NaN if undefined."""
    clean = np.asarray(values, dtype=np.float64)
    clean = clean[np.isfinite(clean)]
    if clean.size < 2:
        return math.nan
    scale = float(clean.std(ddof=1))
    if scale <= 0.0:
        return math.nan
    return float(clean.mean() / scale * math.sqrt(252.0))


def leave_one_out_t(values: np.ndarray) -> tuple[float, float]:
    """Minimum and maximum Newey-West t after dropping one day. NaN under 11 points."""
    clean = np.asarray(values, dtype=np.float64)
    clean = clean[np.isfinite(clean)]
    if clean.size < 11:
        return math.nan, math.nan
    low = math.inf
    high = -math.inf
    for i in range(clean.size):
        statistic = nw_t(np.concatenate((clean[:i], clean[i + 1 :])))
        if not math.isfinite(statistic):
            continue
        low = min(low, statistic)
        high = max(high, statistic)
    if not math.isfinite(low):
        return math.nan, math.nan
    return float(low), float(high)


def concentration(values: np.ndarray, days: np.ndarray) -> dict[str, float | str | None]:
    """Median, 5% winsorised mean, the largest day, and the leave-one-out t range.

    Winsor cuts are the 5th and 95th percentiles of this sample. They describe the
    sample; they are not a trading threshold.
    """
    clean_mask = np.isfinite(values)
    clean = np.asarray(values, dtype=np.float64)[clean_mask]
    clean_days = np.asarray(days)[clean_mask]
    empty: dict[str, float | str | None] = {
        "median_net_bp": None,
        "winsor_05_mean_bp": None,
        "max_day": None,
        "max_day_bp": None,
        "mean_without_max_bp": None,
        "nw_t_without_max": None,
        "min_day": None,
        "min_day_bp": None,
        "loo_t_min": None,
        "loo_t_max": None,
    }
    if clean.size == 0:
        return empty
    order = int(np.argmax(clean))
    worst = int(np.argmin(clean))
    lo, hi = np.quantile(clean, [0.05, 0.95])
    wins = float(np.clip(clean, lo, hi).mean())
    without = np.concatenate((clean[:order], clean[order + 1 :]))
    t_without = nw_t(without) if without.size else math.nan
    loo_lo, loo_hi = leave_one_out_t(clean)
    empty.update(
        {
            "median_net_bp": float(np.median(clean)),
            "winsor_05_mean_bp": wins,
            "max_day": clean_days[order].isoformat(),
            "max_day_bp": float(clean[order]),
            "mean_without_max_bp": float(without.mean()) if without.size else None,
            "nw_t_without_max": None if not math.isfinite(t_without) else float(t_without),
            "min_day": clean_days[worst].isoformat(),
            "min_day_bp": float(clean[worst]),
            "loo_t_min": None if not math.isfinite(loo_lo) else float(loo_lo),
            "loo_t_max": None if not math.isfinite(loo_hi) else float(loo_hi),
        }
    )
    return empty


def summarise(
    net: np.ndarray,
    gross: np.ndarray,
    traded: np.ndarray,
    days: np.ndarray,
    *,
    with_concentration: bool,
) -> dict[str, Any]:
    """Headline moments of a daily net yield-bp series. Means are per trading day in the slice.

    ``gross`` is the signed yield-bp move before cost, in the same units as ``net``.
    Days with a non-finite net are missing data and are dropped. Flat days stay as zeros.
    """
    mask = np.isfinite(net) & np.isfinite(gross)
    series = np.asarray(net, dtype=np.float64)[mask]
    signed = np.asarray(gross, dtype=np.float64)[mask]
    flags = np.asarray(traded, dtype=bool)[mask]
    used_days = np.asarray(days)[mask]
    n = int(series.size)
    t_stat = nw_t(series) if n else math.nan
    sharpe = annual_sharpe(series) if n else math.nan
    traded_gross = signed[flags]
    sign_hit = float(np.mean(traded_gross > 0.0)) if traded_gross.size else math.nan
    out: dict[str, Any] = {
        "n_days": n,
        "n_traded": int(flags.sum()),
        "mean_net_bp": None if n == 0 else float(series.mean()),
        "mean_gross_bp": None if n == 0 else float(signed.mean()),
        "mean_usd": None if n == 0 else float(series.mean() * 1000.0 * DV01_K),
        "nw_t": None if not math.isfinite(t_stat) else float(t_stat),
        "nw_lag": int(nw_lag(n)) if n else None,
        "hit_rate": None if n == 0 else float(np.mean(series > 0.0)),
        "sign_accuracy": None if not math.isfinite(sign_hit) else sign_hit,
        "sharpe_annual": None if not math.isfinite(sharpe) else float(sharpe),
    }
    if with_concentration:
        out["concentration"] = concentration(series, used_days)
    return out


def by_year(net: np.ndarray, days: np.ndarray) -> list[dict[str, Any]]:
    """Per-calendar-year mean, Newey-West t, annualised Sharpe and USD at USD 3k DV01."""
    rows: list[dict[str, Any]] = []
    if len(days) == 0:
        return rows
    years = np.array([day.year for day in days], dtype=int)
    for year in sorted(set(years.tolist())):
        part = net[years == year]
        finite = part[np.isfinite(part)]
        t_stat = nw_t(finite) if finite.size else math.nan
        sharpe = annual_sharpe(finite) if finite.size else math.nan
        rows.append(
            {
                "year": int(year),
                "n_days": int(finite.size),
                "mean_net_bp": None if finite.size == 0 else float(finite.mean()),
                "mean_usd": None if finite.size == 0 else float(finite.mean() * 1000.0 * DV01_K),
                "nw_t": None if not math.isfinite(t_stat) else float(t_stat),
                "sharpe_annual": None if not math.isfinite(sharpe) else float(sharpe),
            }
        )
    return rows


def hac_contrast(target: np.ndarray, flag: np.ndarray) -> dict[str, Any]:
    """HAC slope of ``target`` on a high dummy. Two-sided p. High minus low.

    ``use_correction`` is off so a constant-only regression matches :func:`nw_t`.
    """
    y = np.asarray(target, dtype=np.float64)
    dummy = np.asarray(flag, dtype=np.float64)
    mask = np.isfinite(y) & np.isfinite(dummy)
    y = y[mask]
    dummy = dummy[mask]
    n = int(y.size)
    empty: dict[str, Any] = {
        "n": n,
        "n_high": int(np.sum(dummy == 1.0)) if n else 0,
        "n_low": int(np.sum(dummy == 0.0)) if n else 0,
        "mean_high_bp": None,
        "mean_low_bp": None,
        "diff_bp": None,
        "nw_t": None,
        "p_two_sided": None,
    }
    if n < 10 or float(dummy.min()) == float(dummy.max()):
        return empty
    high = dummy == 1.0
    empty["mean_high_bp"] = float(y[high].mean())
    empty["mean_low_bp"] = float(y[~high].mean())
    design = np.column_stack([np.ones(n), dummy])
    fitted = sm.OLS(y, design).fit(
        cov_type="HAC", cov_kwds={"maxlags": nw_lag(n), "use_correction": False}
    )
    slope = float(fitted.params[1])
    t_stat = float(fitted.tvalues[1])
    empty["diff_bp"] = slope
    empty["nw_t"] = t_stat
    empty["p_two_sided"] = two_sided_p(t_stat)
    return empty


def ols_slope(y_values: np.ndarray, x_values: np.ndarray) -> dict[str, Any]:
    """HAC slope of a price return on a price return. In-sample R2, not the paper's OOS R2."""
    y = np.asarray(y_values, dtype=np.float64)
    x = np.asarray(x_values, dtype=np.float64)
    mask = np.isfinite(y) & np.isfinite(x)
    y = y[mask]
    x = x[mask]
    n = int(y.size)
    if n < 10 or float(np.std(x)) == 0.0:
        return {"n": n, "slope": None, "nw_t": None, "r2_in_sample": None}
    design = np.column_stack([np.ones(n), x])
    fitted = sm.OLS(y, design).fit(
        cov_type="HAC", cov_kwds={"maxlags": nw_lag(n), "use_correction": False}
    )
    return {
        "n": n,
        "slope": float(fitted.params[1]),
        "nw_t": float(fitted.tvalues[1]),
        "r2_in_sample": float(fitted.rsquared),
    }


def jsonable(value: Any) -> Any:
    """Recursively replace NumPy and dates so ``json.dump`` can write the object."""
    converted: Any
    if isinstance(value, dict):
        converted = {str(key): jsonable(item) for key, item in value.items()}
    elif isinstance(value, list | tuple):
        converted = [jsonable(item) for item in value]
    elif isinstance(value, np.floating | float):
        number = float(value)
        converted = None if not math.isfinite(number) else number
    elif isinstance(value, bool | np.bool_):
        converted = bool(value)
    elif isinstance(value, np.integer | int):
        converted = int(value)
    elif isinstance(value, date):
        converted = value.isoformat()
    else:
        converted = value
    return converted


class _TreasuryHolidayCalendar(AbstractHolidayCalendar):
    """Federal holidays plus Good Friday. Used only outside the extract, for first notice."""

    rules: ClassVar[list[Any]] = [*USFederalHolidayCalendar.rules, GoodFriday]


def synthetic_business_days(start: date, end: date) -> list[date]:
    """Weekdays from ``start`` through ``end`` that are not federal holidays or Good Friday."""
    if end < start:
        return []
    holidays = {
        pd.Timestamp(day).date()
        for day in _TreasuryHolidayCalendar().holidays(start=start, end=end)
    }
    days: list[date] = []
    cursor = start
    while cursor <= end:
        if cursor.weekday() < 5 and cursor not in holidays:
            days.append(cursor)
        cursor += timedelta(days=1)
    return days


def last_business_map(regular_days: list[date]) -> dict[tuple[int, int], date]:
    """Last business day of each month. Inside the extract this is the last regular session.

    Months before or after the extract use the synthetic holiday calendar. A holiday
    half session still counts: first notice is a business day, not a full 15:00 session.
    """
    if not regular_days:
        return {}
    before = synthetic_business_days(date(2009, 1, 1), regular_days[0] - timedelta(days=1))
    after = synthetic_business_days(
        regular_days[-1] + timedelta(days=1),
        date(regular_days[-1].year + 1, 6, 30),
    )
    last: dict[tuple[int, int], date] = {}
    for day in before + regular_days + after:
        last[(day.year, day.month)] = day
    return last


def first_notice_day(expiration: date, last_business: dict[tuple[int, int], date]) -> date:
    """Last business day of the month before the contract month.

    CME Treasury first notice is that date. ``expiration`` supplies the contract month.
    """
    year = expiration.year if expiration.month > 1 else expiration.year - 1
    month = expiration.month - 1 if expiration.month > 1 else 12
    found = last_business.get((year, month))
    if found is not None:
        return found
    fallback = date(year, month, calendar.monthrange(year, month)[1])
    while fallback.weekday() >= 5:
        fallback -= timedelta(days=1)
    return fallback


def window_of(day: date) -> str | None:
    """Development, validation, or None. Holdout dates are not in the extract."""
    if DEV_START <= day <= DEV_END:
        return "development"
    if VAL_START <= day <= VAL_END:
        return "validation"
    return None


def crosses_vendor_gap(previous: date, day: date) -> bool:
    """True when the 2014-10-03 vendor hole sits strictly between two trading days."""
    return any(previous < gap < day for gap in VENDOR_GAPS)


@dataclass(frozen=True, slots=True)
class Held:
    """Contract held for the day. ``slot`` is front, second, or a reason it is missing."""

    instrument_id: int | None
    symbol: str | None
    slot: str


def load_rolls() -> tuple[
    dict[tuple[str, date], tuple[int, str]],
    dict[tuple[str, date], tuple[int, str]],
]:
    """Front and second ``(instrument_id, symbol)`` by root and session, from the roll file."""
    rolls = pd.read_parquet(seas1.study_dir() / "rolls.parquet")
    rolls = rolls.loc[rolls["root"].isin(ROOTS)].copy()
    rolls["session_date"] = pd.to_datetime(rolls["session_date"]).dt.date
    fronts: dict[tuple[str, date], tuple[int, str]] = {}
    seconds: dict[tuple[str, date], tuple[int, str]] = {}
    for row in rolls.itertuples(index=False):
        key = (str(row.root), row.session_date)
        fronts[key] = (int(row.front_id), str(row.front_symbol))
        if pd.notna(row.second_id) and pd.notna(row.second_symbol):
            seconds[key] = (int(row.second_id), str(row.second_symbol))
    return fronts, seconds


def load_expiries() -> tuple[dict[tuple[int, str], date], list[str]]:
    """Expiry date by ``(instrument_id, raw_symbol)``, on the New York calendar."""
    inst = pd.read_parquet(seas1.study_dir() / "instruments.parquet")
    inst = inst.loc[inst["instrument_class"].eq("F") & inst["root"].isin(ROOTS)].copy()
    expiry = pd.to_datetime(inst["expiration"], utc=True).dt.tz_convert(NY).dt.date
    out: dict[tuple[int, str], date] = {}
    conflicts: list[str] = []
    for instrument_id, symbol, day in zip(
        inst["instrument_id"].astype("int64"),
        inst["raw_symbol"].astype(str),
        expiry,
        strict=True,
    ):
        key = (int(instrument_id), str(symbol))
        previous = out.get(key)
        if previous is not None and previous != day:
            conflicts.append(f"{symbol}:{instrument_id}")
            out[key] = min(previous, day)
        else:
            out[key] = day
    return out, conflicts


def load_ticks() -> dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]]:
    """Tick size by ``(instrument_id, raw_symbol)`` over ``first_seen`` .. ``last_seen``."""
    inst = pd.read_parquet(seas1.study_dir() / "instruments.parquet")
    inst = inst.loc[inst["instrument_class"].eq("F") & inst["root"].isin(ROOTS)].copy()
    inst["first_seen"] = pd.to_datetime(inst["first_seen"], utc=True)
    inst["last_seen"] = pd.to_datetime(inst["last_seen"], utc=True)
    out: dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]] = {}
    for row in inst.itertuples(index=False):
        key = (int(row.instrument_id), str(row.raw_symbol))
        out.setdefault(key, []).append(
            (row.first_seen, row.last_seen, float(row.min_price_increment))
        )
    return out


def tick_on(
    ticks: dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]],
    instrument_id: int,
    symbol: str,
    day: date,
) -> float:
    """Tick valid on ``day``. The session date must sit inside ``first_seen`` .. ``last_seen``.

    Zero or several strict matches return NaN. Callers drop those days rather than guess.
    """
    lives = ticks.get((instrument_id, symbol), [])
    start = pd.Timestamp(day, tz="UTC")
    end = start + pd.Timedelta(days=1)
    strict = [tick for first, last, tick in lives if first < end and last >= start]
    if len(strict) == 1:
        return strict[0]
    return math.nan


def choose_contract(  # noqa: PLR0917
    root: str,
    day: date,
    fronts: dict[tuple[str, date], tuple[int, str]],
    seconds: dict[tuple[str, date], tuple[int, str]],
    expiries: dict[tuple[int, str], date],
    last_business: dict[tuple[int, int], date],
) -> Held:
    """Entry front, or the entry second when first notice is on or before ``day``.

    The choice uses the roll file and the expiry calendar only. One contract is used
    for the previous close and for both legs of the trade.
    """
    front = fronts.get((root, day))
    if front is None:
        return Held(None, None, "no_front")
    expiry = expiries.get(front)
    if expiry is None:
        return Held(None, None, "no_expiry")
    notice = first_notice_day(expiry, last_business)
    if notice <= day:
        second = seconds.get((root, day))
        if second is None:
            return Held(None, None, "second_missing")
        return Held(second[0], second[1], "second")
    return Held(front[0], front[1], "front")


def trading_day_list(
    sessions: pd.DataFrame, bars: pd.DataFrame
) -> tuple[list[date], dict[str, Any]]:
    """Regular ZN sessions that print the 14:59 bar on their own date.

    Early closes and the Sunday one-bar session fail. A bar that starts at 15:00
    is after the close clock, so it does not make the session a trading day.
    Sessions that fail are skipped later. They are not gaps.
    """
    sessions = sessions.copy()
    sessions["session_date"] = pd.to_datetime(sessions["session_date"]).dt.date
    regular = set(sessions.loc[sessions["regular"], "session_date"].tolist())
    ny = pd.to_datetime(bars["ts"], utc=True).dt.tz_convert(NY)
    minute = ny.dt.hour * 60 + ny.dt.minute
    at_close = set(bars.loc[minute == 14 * 60 + 59, "session_date"].tolist())
    later = set(bars.loc[minute >= 14 * 60 + 59, "session_date"].tolist())
    days = sorted(regular & at_close)
    info: dict[str, Any] = {
        "n_sessions": len(sessions),
        "n_regular": len(regular),
        "n_with_1459_bar": len(at_close),
        "n_with_bar_at_or_after_1459": len(later),
        "n_regular_late_without_1459": len((regular & later) - at_close),
        "n_trading_days": len(days),
        "first": days[0].isoformat() if days else None,
        "last": days[-1].isoformat() if days else None,
        "rule": "regular ZN session with a bar starting at 14:59 New York",
    }
    return days, info


def parse_hm(value: object) -> int | None:
    """``HH:MM`` to minutes after midnight. Blank values return None."""
    text = str(value).strip()
    if text in {"", "nan", "None", "NaT"}:
        return None
    hour, minute = text.split(":", 1)
    return int(hour) * 60 + int(minute)


def load_condition_flags(days: list[date]) -> dict[str, np.ndarray]:
    """Causal and ex-post day flags aligned to ``days``.

    The conditioner uses every realized statement date. The tradable filter uses
    scheduled dates only: those dates are known before the session. Payroll and
    CPI dates are 08:30 releases. Month-end is the last three trading days.
    """
    fomc = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "fomc_events.csv")
    fomc["day"] = pd.to_datetime(fomc["date"]).dt.date
    fomc["minute"] = fomc["statement_et"].map(parse_hm)
    scheduled = fomc["scheduled"].astype(int).eq(1)
    known = scheduled | (fomc["minute"].notna() & fomc["minute"].lt(14 * 60 + 30))
    fomc_all = set(fomc["day"].tolist())
    fomc_scheduled = set(fomc.loc[scheduled, "day"].tolist())
    fomc_known = set(fomc.loc[known, "day"].tolist())
    after_close = int((fomc["minute"].notna() & fomc["minute"].ge(15 * 60)).sum())
    bls = pd.read_csv(REPO_ROOT / "configs" / "events" / "us_bls_0830_2009_2026.csv")
    bls["day"] = pd.to_datetime(bls["date"]).dt.date
    releases = set(bls.loc[bls["event"].isin(["empsit", "cpi"]), "day"].tolist())
    by_month: dict[tuple[int, int], list[date]] = {}
    for day in days:
        by_month.setdefault((day.year, day.month), []).append(day)
    month_end: set[date] = set()
    for group in by_month.values():
        month_end.update(group[-3:])
    index = np.array(days)
    return {
        "fomc_expost": np.array([day in fomc_all for day in index]),
        "fomc_scheduled": np.array([day in fomc_scheduled for day in index]),
        "fomc_known": np.array([day in fomc_known for day in index]),
        "payroll_cpi": np.array([day in releases for day in index]),
        "month_end3": np.array([day in month_end for day in index]),
        "monday": np.array([day.weekday() == 0 for day in index]),
        "friday": np.array([day.weekday() == 4 for day in index]),
        "tue_thu": np.array([day.weekday() in {1, 2, 3} for day in index]),
        "n_fomc_after_1500": np.array([after_close]),
    }


def _as_float(value: object) -> float:
    """Finite float, or NaN when the merged cell is missing."""
    if isinstance(value, bool) or not isinstance(value, int | float | np.floating):
        return math.nan
    number = float(value)
    return number if math.isfinite(number) else math.nan


def clock_table(
    bars: pd.DataFrame, clocks: dict[str, int]
) -> dict[tuple[date, int, str], dict[str, float]]:
    """Primary and exact-minute closes, keyed by session, id and symbol.

    The primary price is the last bar starting strictly before the clock and at
    most five minutes earlier. The 15:00 close is the 14:59 bar only. Keys
    ``x`` plus the clock name are the exact previous minute, the sensitivity.
    """
    ny = pd.to_datetime(bars["ts"], utc=True).dt.tz_convert(NY)
    frame = pd.DataFrame(
        {
            "session_date": bars["session_date"].to_numpy(),
            "instrument_id": bars["instrument_id"].to_numpy(dtype=np.int64),
            "symbol": bars["symbol"].astype(str).to_numpy(),
            "minute": (ny.dt.hour * 60 + ny.dt.minute).to_numpy(dtype=np.int16),
            "close": bars["close"].to_numpy(dtype=np.float64),
        }
    )
    frame = frame.sort_values(
        ["session_date", "instrument_id", "symbol", "minute"], kind="mergesort"
    )
    keys = ["session_date", "instrument_id", "symbol"]
    pieces: list[pd.DataFrame] = []
    for name, clock in clocks.items():
        last = frame.loc[frame["minute"] < clock].drop_duplicates(keys, keep="last")
        exact = last.loc[last["minute"].eq(clock - 1), [*keys, "close"]]
        if name == "p1500":
            primary = exact
        else:
            primary = last.loc[last["minute"].ge(clock - CLOCK_STALE), [*keys, "close"]]
        piece = primary.rename(columns={"close": name}).merge(
            exact.rename(columns={"close": "x" + name}), on=keys, how="outer"
        )
        pieces.append(piece)
    merged = pieces[0]
    for piece in pieces[1:]:
        merged = merged.merge(piece, on=keys, how="outer")
    out: dict[tuple[date, int, str], dict[str, float]] = {}
    columns = list(clocks)
    for row in merged.itertuples(index=False):
        prices = {name: _as_float(getattr(row, name)) for name in columns}
        prices.update({("x" + name): _as_float(getattr(row, "x" + name)) for name in columns})
        out[(row.session_date, int(row.instrument_id), str(row.symbol))] = prices
    return out


CLOCKS: dict[str, int] = {
    "p0850": 8 * 60 + 50,
    "p1000": 10 * 60,
    "p1100": 11 * 60,
    "p1130": 11 * 60 + 30,
    "p1230": 12 * 60 + 30,
    "p1400": 14 * 60,
    "p1415": 14 * 60 + 15,
    "p1430": 14 * 60 + 30,
    "p1445": 14 * 60 + 45,
    "p1450": 14 * 60 + 50,
    "p1455": 14 * 60 + 55,
    "p1500": 15 * 60,
}
WINDOWS: dict[str, tuple[str, str]] = {
    "1400_1500": ("p1400", "p1500"),
    "1415_1500": ("p1415", "p1500"),
    "1430_1500": ("p1430", "p1500"),
    "1445_1500": ("p1445", "p1500"),
    "1450_1500": ("p1450", "p1500"),
    "1430_1455": ("p1430", "p1455"),
    "1100_1130": ("p1100", "p1130"),
}


@dataclass
class RootData:
    """One root on the master trading-day index. Prices are points. Missing is NaN."""

    price: dict[str, np.ndarray]
    exact: dict[str, np.ndarray]
    prev_close: np.ndarray
    tick: np.ndarray
    instrument_id: np.ndarray
    symbol: list[str | None]
    n_second: int
    n_gap: int
    n_no_previous: int
    n_missing_contract: int
    n_tick_miss: int


def build_root(  # noqa: PLR0917
    root: str,
    days: list[date],
    quotes: dict[tuple[date, int, str], dict[str, float]],
    fronts: dict[tuple[str, date], tuple[int, str]],
    seconds: dict[tuple[str, date], tuple[int, str]],
    expiries: dict[tuple[int, str], date],
    last_business: dict[tuple[int, int], date],
    ticks: dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]],
) -> RootData:
    """Prices of the contract chosen for each trading day, and that contract's prior close.

    The prior close is the previous trading day's 14:59 bar in the same contract.
    A session that is not a trading day is already absent. It is not a gap.
    TN before the 2016-01-12 Ultra 10-year launch is left missing.
    """
    n = len(days)
    price = {name: np.full(n, np.nan) for name in CLOCKS}
    exact = {name: np.full(n, np.nan) for name in CLOCKS}
    prev_close = np.full(n, np.nan)
    tick = np.full(n, np.nan)
    instrument_id = np.full(n, -1, dtype=np.int64)
    symbol: list[str | None] = [None] * n
    n_second = 0
    n_gap = 0
    n_no_previous = 0
    n_missing_contract = 0
    n_tick_miss = 0
    for i, day in enumerate(days):
        if root == "TN" and day < TN_START:
            n_missing_contract += 1
            continue
        if i == 0:
            n_no_previous += 1
            continue
        if crosses_vendor_gap(days[i - 1], day):
            n_gap += 1
        held = choose_contract(root, day, fronts, seconds, expiries, last_business)
        if held.instrument_id is None or held.symbol is None:
            n_missing_contract += 1
            continue
        if held.slot == "second":
            n_second += 1
        today = quotes.get((day, held.instrument_id, held.symbol))
        yesterday = quotes.get((days[i - 1], held.instrument_id, held.symbol))
        instrument_id[i] = held.instrument_id
        symbol[i] = held.symbol
        if today is not None:
            for name in CLOCKS:
                price[name][i] = today.get(name, math.nan)
                exact[name][i] = today.get("x" + name, math.nan)
        if yesterday is not None:
            prev_close[i] = yesterday.get("p1500", math.nan)
        tick_value = tick_on(ticks, held.instrument_id, held.symbol, day)
        tick[i] = tick_value
        if not math.isfinite(tick_value):
            n_tick_miss += 1
    return RootData(
        price,
        exact,
        prev_close,
        tick,
        instrument_id,
        symbol,
        n_second,
        n_gap,
        n_no_previous,
        n_missing_contract,
        n_tick_miss,
    )


def finite_ratio(numer: np.ndarray, denom: np.ndarray) -> np.ndarray:
    """Simple return ``numer / denom - 1``. Non-positive prices become NaN."""
    ok = (denom > 0.0) & (numer > 0.0) & np.isfinite(numer) & np.isfinite(denom)
    out = np.full(np.shape(denom), np.nan, dtype=np.float64)
    out[ok] = numer[ok] / denom[ok] - 1.0
    return out


def yield_bp_move(entry: np.ndarray, exit_: np.ndarray, duration: float) -> np.ndarray:
    """Long yield bp from ``entry`` to ``exit_``. Price bps divided by duration."""
    ok = (entry > 0.0) & np.isfinite(entry) & np.isfinite(exit_)
    out = np.full(np.shape(entry), np.nan, dtype=np.float64)
    out[ok] = 1e4 * (exit_[ok] - entry[ok]) / entry[ok] / duration
    return out


def stress_yield_bp(entry: np.ndarray, tick: np.ndarray, root: str) -> np.ndarray:
    """One tick plus USD 2.50, in yield bp, at this bar's own price and tick."""
    point = POINT_VALUE[root]
    duration = DURATION[root]
    ok = (entry > 0.0) & (tick > 0.0) & np.isfinite(entry) & np.isfinite(tick)
    out = np.full(np.shape(entry), np.nan, dtype=np.float64)
    out[ok] = 1e4 * (tick[ok] + FEE_USD / point) / entry[ok] / duration
    return out


def _trailing_valid(values: np.ndarray, window: int, kind: str, quantile: float) -> np.ndarray:
    """Statistic of the last ``window`` finite observations, excluding today.

    Missing days are skipped rather than breaking the window. A row-wise rolling
    window never fills when exact-minute gaps are scattered through the sample.
    """
    series = np.asarray(values, dtype=np.float64)
    out = np.full(series.shape, np.nan, dtype=np.float64)
    idx = np.flatnonzero(np.isfinite(series))
    data = series[idx]
    counts = np.searchsorted(idx, np.arange(series.size), side="left")
    for i, count in enumerate(counts):
        if count < window:
            continue
        sample = data[count - window : count]
        if kind == "std":
            out[i] = float(sample.std(ddof=1))
        elif kind == "median":
            out[i] = float(np.median(sample))
        else:
            out[i] = float(np.quantile(sample, quantile))
    return out


def trailing_std(values: np.ndarray, window: int) -> np.ndarray:
    """Standard deviation of the last ``window`` finite values. Today is excluded."""
    return _trailing_valid(values, window, "std", 0.0)


def trailing_quantile(values: np.ndarray, window: int, quantile: float) -> np.ndarray:
    """Quantile of the last ``window`` finite absolute values. Today is excluded."""
    return _trailing_valid(np.abs(np.asarray(values, dtype=np.float64)), window, "q", quantile)


def z_values(signal: np.ndarray) -> np.ndarray:
    """``signal`` divided by its trailing 60-day standard deviation. Today is not in the std."""
    scale = trailing_std(signal, TRAIL_Z)
    out = np.full(np.shape(signal), np.nan, dtype=np.float64)
    ok = np.isfinite(scale) & (scale > 0.0) & np.isfinite(signal)
    out[ok] = signal[ok] / scale[ok]
    return out


@dataclass
class Prepared:
    """Arrays aligned to the master trading-day index."""

    trade: dict[tuple[str, str], np.ndarray]
    stress: dict[tuple[str, str], np.ndarray]
    ret: dict[tuple[str, str], np.ndarray]
    ybp: dict[tuple[str, str], np.ndarray]
    z: dict[tuple[str, str], np.ndarray]
    tercile: dict[tuple[str, str], np.ndarray]
    rv_high: dict[str, np.ndarray]
    rv_known: dict[str, np.ndarray]


def prepare(roots: dict[str, RootData]) -> Prepared:
    """Trade yields, signal returns, trailing z and terciles, and the vol flag.

    Realised volatility is the trailing 20-day standard deviation of same-contract
    close-to-close returns, ending yesterday. It is high when it exceeds its own
    trailing 252-day median, also ending yesterday.
    """
    trade: dict[tuple[str, str], np.ndarray] = {}
    stress: dict[tuple[str, str], np.ndarray] = {}
    ret: dict[tuple[str, str], np.ndarray] = {}
    ybp: dict[tuple[str, str], np.ndarray] = {}
    z: dict[tuple[str, str], np.ndarray] = {}
    tercile: dict[tuple[str, str], np.ndarray] = {}
    rv_high: dict[str, np.ndarray] = {}
    rv_known: dict[str, np.ndarray] = {}
    for root, data in roots.items():
        duration = DURATION[root]
        for window, (entry, exit_) in WINDOWS.items():
            trade[(root, window)] = yield_bp_move(data.price[entry], data.price[exit_], duration)
        for name, column in data.price.items():
            stress[(root, name)] = stress_yield_bp(column, data.tick, root)
            ret[(root, f"rod_{name}")] = finite_ratio(column, data.prev_close)
            ret[(root, f"ses_{name}")] = finite_ratio(column, data.price["p0850"])
            ret[(root, f"mid_{name}")] = finite_ratio(column, data.price["p1000"])
            ret[(root, f"l2h_{name}")] = finite_ratio(column, data.price["p1230"])
            ybp[(root, f"rod_{name}")] = yield_bp_move(data.prev_close, column, duration)
            ybp[(root, f"ses_{name}")] = yield_bp_move(data.price["p0850"], column, duration)
        ret[(root, "onfh")] = finite_ratio(data.price["p0850"], data.prev_close)
        close_to_close = finite_ratio(data.price["p1500"], data.prev_close)
        rv = trailing_std(close_to_close, TRAIL_RV)
        median_values = _trailing_valid(rv, TRAIL_YEAR, "median", 0.0)
        known = np.isfinite(rv) & np.isfinite(median_values)
        rv_high[root] = (rv > median_values) & known
        rv_known[root] = known
    names = list(ret)
    for key in names:
        z[key] = z_values(ret[key])
        tercile[key] = trailing_quantile(ret[key], TRAIL_YEAR, 2.0 / 3.0)
    return Prepared(trade, stress, ret, ybp, z, tercile, rv_high, rv_known)


def signal_key(predictor: str, entry: str) -> str:
    """Column name of a predictor measured up to ``entry``. ``onfh`` ignores the entry."""
    if predictor == "onfh":
        return "onfh"
    prefix = {"rod": "rod", "session": "ses", "mid": "mid", "last2h": "l2h"}[predictor]
    return f"{prefix}_{entry}"


def position_from(signal: np.ndarray, z: np.ndarray, sizing: str) -> tuple[np.ndarray, np.ndarray]:
    """Direction and scale. A missing signal stays missing. An undefined z-score is flat.

    Scale is 1 for the sign rule. For ``zclip`` it is ``min(|z|, 2)`` and zero until
    60 prior returns exist. Direction is the sign of ``signal``.
    """
    direction = np.where(np.isfinite(signal), np.sign(signal), np.nan)
    if sizing == "sign":
        scale = np.where(np.isfinite(signal), 1.0, np.nan)
        return direction, scale
    if sizing != "zclip":
        msg = f"unknown sizing {sizing}"
        raise ValueError(msg)
    scale = np.minimum(np.abs(z), Z_CAP)
    defined = np.isfinite(signal) & np.isfinite(scale)
    scale = np.where(defined, scale, np.where(np.isfinite(signal), 0.0, np.nan))
    direction = np.where(np.isfinite(signal) & ~defined, 0.0, direction)
    return direction, scale


def agree_position(
    rod: np.ndarray, onfh: np.ndarray, z_rod: np.ndarray, sizing: str
) -> tuple[np.ndarray, np.ndarray]:
    """Sign of r_ROD when it matches r_ONFH, otherwise flat. z uses raw r_ROD."""
    both = np.isfinite(rod) & np.isfinite(onfh)
    same = both & (np.sign(rod) == np.sign(onfh)) & (np.sign(rod) != 0.0)
    direction = np.where(~both, np.nan, np.where(same, np.sign(rod), 0.0))
    if sizing == "sign":
        scale = np.where(both, 1.0, np.nan)
        return direction, scale
    _dir, scale = position_from(rod, z_rod, "zclip")
    scale = np.where(same, scale, np.where(both, 0.0, np.nan))
    return direction, scale


def apply_filter(  # noqa: PLR0917
    direction: np.ndarray,
    signal: np.ndarray,
    z: np.ndarray,
    threshold: np.ndarray,
    name: str,
    flags: dict[str, np.ndarray],
    rv_high: np.ndarray,
) -> np.ndarray:
    """Zero the direction where a decision-time filter says not to trade. NaNs stay NaN."""
    if name == "none":
        allow = np.ones(direction.shape, dtype=bool)
    elif name == "z_ge_1":
        allow = np.isfinite(z) & (np.abs(z) >= 1.0)
    elif name == "tercile":
        allow = np.isfinite(threshold) & np.isfinite(signal) & (np.abs(signal) >= threshold)
    elif name == "rv_high":
        allow = rv_high
    elif name == "not_fomc":
        allow = ~flags["fomc_scheduled"]
    elif name == "tue_thu":
        allow = flags["tue_thu"]
    elif name == "long_only":
        allow = np.ones(direction.shape, dtype=bool)
        direction = np.where(np.isfinite(direction) & (direction < 0.0), 0.0, direction)
    elif name == "short_only":
        allow = np.ones(direction.shape, dtype=bool)
        direction = np.where(np.isfinite(direction) & (direction > 0.0), 0.0, direction)
    else:
        msg = f"unknown filter {name}"
        raise ValueError(msg)
    blocked = ~allow & np.isfinite(direction)
    return np.where(blocked, 0.0, direction)


def desk_and_stress(
    long_bp: np.ndarray,
    stress: np.ndarray,
    direction: np.ndarray,
    scale: np.ndarray,
    model: DeskCost,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Net yield bp at the desk cost and at the 1-tick stress, plus signed gross and a trade flag.

    Reported yield bp is dollar P&L divided by 3,000, so a unit position is one order of
    USD 3k DV01 and a scaled position uses ``k = 3 * scale``. A flat day is zero. A day
    with a missing price or tick is NaN. The cost parameters are not returned.
    """
    gross = scale * direction * long_bp
    k = DV01_K * scale
    variable = model.c1_bp + model.c2_bp_per_k * k
    round_trip = 2.0 * np.maximum(variable, 0.0)
    net = scale * (direction * long_bp - round_trip)
    net_stress = scale * (direction * long_bp - stress)
    finite = (
        np.isfinite(long_bp) & np.isfinite(direction) & np.isfinite(scale) & np.isfinite(stress)
    )
    flat = finite & (direction == 0.0)
    traded = finite & (direction != 0.0) & (scale > 0.0)
    net = np.where(flat, 0.0, np.where(finite, net, np.nan))
    net_stress = np.where(flat, 0.0, np.where(finite, net_stress, np.nan))
    gross = np.where(flat, 0.0, np.where(finite, gross, np.nan))
    return net, net_stress, gross, traded


def realise_leg(  # noqa: PLR0917
    prep: Prepared,
    root: str,
    predictor: str,
    window: str,
    sizing: str,
    filt: str,
    flags: dict[str, np.ndarray],
    model: DeskCost,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """One contract's desk net, stress net, signed gross and trade flag."""
    entry = WINDOWS[window][0]
    if predictor == "agree":
        rod_name = f"rod_{entry}"
        direction, scale = agree_position(
            prep.ret[(root, rod_name)],
            prep.ret[(root, "onfh")],
            prep.z[(root, rod_name)],
            sizing,
        )
        signal = prep.ret[(root, rod_name)]
        z = prep.z[(root, rod_name)]
        threshold = prep.tercile[(root, rod_name)]
    else:
        name = signal_key(predictor, entry)
        signal = prep.ret[(root, name)]
        z = prep.z[(root, name)]
        threshold = prep.tercile[(root, name)]
        direction, scale = position_from(signal, z, sizing)
    direction = apply_filter(direction, signal, z, threshold, filt, flags, prep.rv_high[root])
    return desk_and_stress(
        prep.trade[(root, window)], prep.stress[(root, entry)], direction, scale, model
    )


def combine_mean(
    rows: list[np.ndarray],
) -> np.ndarray:
    """Equal-weight mean. A day is missing unless every leg is finite."""
    stack = np.vstack(rows)
    good = np.isfinite(stack).all(axis=0)
    out = np.full(stack.shape[1], np.nan)
    out[good] = stack[:, good].mean(axis=0)
    return out


def combine_sum(rows: list[np.ndarray]) -> np.ndarray:
    """Sum of leg P&L in yield-bp units. A day is missing unless every leg is finite."""
    stack = np.vstack(rows)
    good = np.isfinite(stack).all(axis=0)
    out = np.full(stack.shape[1], np.nan)
    out[good] = stack[:, good].sum(axis=0)
    return out


def combine_traded(nets: list[np.ndarray], traded: list[np.ndarray]) -> np.ndarray:
    """True when the book is complete and at least one leg trades."""
    stack = np.vstack(nets)
    flags = np.vstack(traded)
    return np.isfinite(stack).all(axis=0) & flags.any(axis=0)


def realise_outright(  # noqa: PLR0917
    prep: Prepared,
    book: str,
    predictor: str,
    window: str,
    sizing: str,
    filt: str,
    flags: dict[str, np.ndarray],
    models: dict[str, DeskCost],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """A single root, or the equal-weight mean of a named outright basket."""
    members = {"basket4": BASKET4, "five": FIVE}.get(book, (book,))
    legs = [
        realise_leg(prep, root, predictor, window, sizing, filt, flags, models[root])
        for root in members
    ]
    nets, stresses, grosses, traded = map(list, zip(*legs, strict=True))
    return (
        combine_mean(nets),
        combine_mean(stresses),
        combine_mean(grosses),
        combine_traded(nets, traded),
    )


def _allow_spread(diff: np.ndarray, filt: str, flags: dict[str, np.ndarray]) -> np.ndarray:
    """Decision-time mask for a spread signal. ``diff`` is already known at the entry."""
    if filt == "none":
        return np.ones(diff.shape, dtype=bool)
    if filt == "not_fomc":
        return ~flags["fomc_scheduled"]
    if filt == "tercile":
        threshold = trailing_quantile(diff, TRAIL_YEAR, 2.0 / 3.0)
        return np.isfinite(threshold) & np.isfinite(diff) & (np.abs(diff) >= threshold)
    msg = f"unknown spread filter {filt}"
    raise ValueError(msg)


def _two_sided(  # noqa: PLR0917
    prep: Prepared,
    root_a: str,
    root_b: str,
    direction_a: np.ndarray,
    direction_b: np.ndarray,
    scale_a: np.ndarray,
    scale_b: np.ndarray,
    window: str,
    models: dict[str, DeskCost],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Sum of two legs' P&L, in yield bp per USD 3k of the unit order."""
    entry = WINDOWS[window][0]
    leg_a = desk_and_stress(
        prep.trade[(root_a, window)],
        prep.stress[(root_a, entry)],
        direction_a,
        scale_a,
        models[root_a],
    )
    leg_b = desk_and_stress(
        prep.trade[(root_b, window)],
        prep.stress[(root_b, entry)],
        direction_b,
        scale_b,
        models[root_b],
    )
    return (
        combine_sum([leg_a[0], leg_b[0]]),
        combine_sum([leg_a[1], leg_b[1]]),
        combine_sum([leg_a[2], leg_b[2]]),
        combine_traded([leg_a[0], leg_b[0]], [leg_a[3], leg_b[3]]),
    )


def realise_curve(  # noqa: PLR0917
    prep: Prepared,
    root_a: str,
    root_b: str,
    predictor: str,
    window: str,
    filt: str,
    flags: dict[str, np.ndarray],
    models: dict[str, DeskCost],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """DV01-neutral continuation of the relative yield-bp move.

    Long the leg whose price rose more in yield bp, short the other, each at USD 3k
    DV01. A parallel yield move cancels. The reported series is the sum of the two legs.
    """
    entry = WINDOWS[window][0]
    prefix = "rod" if predictor == "rod" else "ses"
    move_a = prep.ybp[(root_a, f"{prefix}_{entry}")]
    move_b = prep.ybp[(root_b, f"{prefix}_{entry}")]
    diff = move_a - move_b
    both = np.isfinite(move_a) & np.isfinite(move_b)
    direction_a = np.where(both, np.sign(diff), np.nan)
    direction_b = np.where(both, -np.sign(diff), np.nan)
    allow = _allow_spread(diff, filt, flags)
    direction_a = np.where(~allow & np.isfinite(direction_a), 0.0, direction_a)
    direction_b = np.where(~allow & np.isfinite(direction_b), 0.0, direction_b)
    scale = np.where(both, 1.0, np.nan)
    return _two_sided(prep, root_a, root_b, direction_a, direction_b, scale, scale, window, models)


def realise_fly(  # noqa: PLR0917
    prep: Prepared,
    predictor: str,
    window: str,
    filt: str,
    flags: dict[str, np.ndarray],
    models: dict[str, DeskCost],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Continue the ZF - 2 ZN + ZB yield-bp fly. Body size is two unit orders.

    Weights are known at the entry. The series is the sum of the three leg P&Ls.
    """
    entry = WINDOWS[window][0]
    prefix = "rod" if predictor == "rod" else "ses"
    parts = {root: prep.ybp[(root, f"{prefix}_{entry}")] for root in ("ZF", "ZN", "ZB")}
    butterfly = parts["ZF"] - 2.0 * parts["ZN"] + parts["ZB"]
    known = np.isfinite(butterfly)
    sign = np.where(known, np.sign(butterfly), np.nan)
    allow = _allow_spread(butterfly, filt, flags)
    sign = np.where(~allow & np.isfinite(sign), 0.0, sign)
    directions = {"ZF": sign, "ZN": np.where(np.isfinite(sign), -sign, np.nan), "ZB": sign}
    scales = {
        "ZF": np.where(known, 1.0, np.nan),
        "ZN": np.where(known, 2.0, np.nan),
        "ZB": np.where(known, 1.0, np.nan),
    }
    legs = [
        desk_and_stress(
            prep.trade[(root, window)],
            prep.stress[(root, entry)],
            directions[root],
            scales[root],
            models[root],
        )
        for root in ("ZF", "ZN", "ZB")
    ]
    return (
        combine_sum([leg[0] for leg in legs]),
        combine_sum([leg[1] for leg in legs]),
        combine_sum([leg[2] for leg in legs]),
        combine_traded([leg[0] for leg in legs], [leg[3] for leg in legs]),
    )


def dispatch(
    spec: dict[str, str],
    prep: Prepared,
    flags: dict[str, np.ndarray],
    models: dict[str, DeskCost],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Desk net, stress net, signed gross and the trade flag for one specification."""
    kind = spec["kind"]
    if kind == "outright":
        return realise_outright(
            prep,
            spec["book"],
            spec["predictor"],
            spec["window"],
            spec["sizing"],
            spec["filter"],
            flags,
            models,
        )
    if kind == "curve":
        return realise_curve(
            prep,
            spec["root_a"],
            spec["root_b"],
            spec["predictor"],
            spec["window"],
            spec["filter"],
            flags,
            models,
        )
    if kind == "fly":
        return realise_fly(prep, spec["predictor"], spec["window"], spec["filter"], flags, models)
    msg = f"unknown kind {kind}"
    raise ValueError(msg)


def family_specs() -> list[dict[str, str]]:
    """The 126 pre-registered cells. Order is fixed so Holm is reproducible."""
    specs: list[dict[str, str]] = []
    for book in FAMILY_BOOKS:
        for predictor in FAMILY_PREDICTORS:
            for window in FAMILY_WINDOWS:
                for sizing in FAMILY_SIZINGS:
                    specs.append(
                        {
                            "id": f"{book}|{predictor}|{window}|{sizing}",
                            "kind": "outright",
                            "book": book,
                            "predictor": predictor,
                            "window": window,
                            "sizing": sizing,
                            "filter": "none",
                        }
                    )
    return specs


def _spec(  # noqa: PLR0917
    kind: str,
    book: str,
    predictor: str,
    window: str,
    filt: str,
    sizing: str,
    root_a: str = "",
    root_b: str = "",
) -> dict[str, str]:
    """One exploratory specification. The id is the full choice, in a fixed order."""
    label = book if kind == "outright" else f"{root_a}-{root_b}" if kind == "curve" else "fly"
    return {
        "id": f"{label}|{predictor}|{window}|{filt}|{sizing}",
        "kind": kind,
        "book": book,
        "predictor": predictor,
        "window": window,
        "filter": filt,
        "sizing": sizing,
        "root_a": root_a,
        "root_b": root_b,
    }


def exploratory_specs() -> list[dict[str, str]]:  # noqa: PLR0912
    """Development search. Written down before any validation number is read.

    The named mechanism book is ``basket4|session|1430_1500|none|sign``: the day's
    move from 08:50 to 14:30, continued into the close, on an equal-DV01 four-leg book.
    It sits inside this grid; it is not added after the fact.
    """
    specs: list[dict[str, str]] = []
    filters = ("none", "z_ge_1", "tercile", "rv_high", "not_fomc", "tue_thu")
    for book in ("ZN", "ZB", "UB", "basket4", "five"):
        for predictor in ("rod", "session", "mid", "agree"):
            for window in ("1430_1500", "1445_1500", "1400_1500", "1450_1500"):
                for filt in filters:
                    specs.append(_spec("outright", book, predictor, window, filt, "sign"))
    for predictor in ("rod", "session"):
        for window in ("1415_1500", "1430_1455"):
            for filt in filters:
                specs.append(_spec("outright", "ZN", predictor, window, filt, "sign"))
    for book in ("ZN", "basket4"):
        for predictor in ("rod", "session"):
            for window in ("1430_1500", "1445_1500"):
                for filt in ("long_only", "short_only"):
                    specs.append(_spec("outright", book, predictor, window, filt, "sign"))
                for filt in ("none", "tercile"):
                    specs.append(_spec("outright", book, predictor, window, filt, "zclip"))
    for root_a, root_b in (("ZN", "ZB"), ("ZF", "ZN"), ("ZF", "ZB"), ("ZT", "UB")):
        for predictor in ("rod", "session"):
            for filt in ("none", "tercile", "not_fomc"):
                specs.append(
                    _spec(
                        "curve",
                        "curve",
                        predictor,
                        "1430_1500",
                        filt,
                        "sign",
                        root_a,
                        root_b,
                    )
                )
    for predictor in ("rod", "session"):
        for filt in ("none", "tercile", "not_fomc"):
            specs.append(_spec("fly", "fly", predictor, "1430_1500", filt, "sign"))
    return specs


MECH_ID = "basket4|session|1430_1500|none|sign"

# Declared before the run. Round-1 development pointed at long-end continuation
# into the close. Selection among these 20 uses development only.
FOLLOWUP_GRID: tuple[tuple[str, str, str, str, str], ...] = (
    ("UB", "rod", "1430_1500", "sign", "none"),
    ("UB", "rod", "1430_1500", "sign", "not_fomc"),
    ("UB", "rod", "1430_1500", "zclip", "none"),
    ("UB", "rod", "1430_1500", "zclip", "not_fomc"),
    ("UB", "rod", "1445_1500", "sign", "none"),
    ("UB", "rod", "1445_1500", "sign", "not_fomc"),
    ("UB", "rod", "1400_1500", "sign", "none"),
    ("UB", "rod", "1400_1500", "sign", "not_fomc"),
    ("UB", "rod", "1450_1500", "sign", "none"),
    ("UB", "rod", "1450_1500", "sign", "not_fomc"),
    ("UB", "session", "1430_1500", "sign", "none"),
    ("UB", "session", "1430_1500", "sign", "not_fomc"),
    ("UB", "agree", "1430_1500", "sign", "none"),
    ("UB", "agree", "1430_1500", "sign", "not_fomc"),
    ("ZB", "rod", "1430_1500", "sign", "none"),
    ("ZB", "rod", "1430_1500", "sign", "not_fomc"),
    ("ZB", "rod", "1430_1500", "zclip", "none"),
    ("basket4", "rod", "1430_1500", "sign", "none"),
    ("basket4", "rod", "1430_1500", "sign", "not_fomc"),
    ("basket4", "rod", "1430_1500", "zclip", "none"),
)


def followup_specs() -> list[dict[str, str]]:
    """The 20 SEAS-1b variants. The tuple above is the declaration."""
    if len(FOLLOWUP_GRID) > 20:
        msg = "SEAS-1b declares more than 20 variants"
        raise RuntimeError(msg)
    return [
        _spec("outright", book, predictor, window, filt, sizing)
        for book, predictor, window, sizing, filt in FOLLOWUP_GRID
    ]


def exact_roots(roots: dict[str, RootData]) -> dict[str, RootData]:
    """Same contracts and 14:59 closes, with every other clock on the exact minute."""
    out: dict[str, RootData] = {}
    for root, data in roots.items():
        out[root] = RootData(
            data.exact,
            data.exact,
            data.prev_close,
            data.tick,
            data.instrument_id,
            data.symbol,
            data.n_second,
            data.n_gap,
            data.n_no_previous,
            data.n_missing_contract,
            data.n_tick_miss,
        )
    return out


def window_pack(desk: dict[str, Any], stress_mean: float | None) -> dict[str, Any]:
    """The Amendment-2 window fields. USD is net yield bp times 3,000."""
    n_days = int(desk["n_days"])
    n_trades = int(desk["n_traded"])
    return {
        "n_days": n_days,
        "n_trades": n_trades,
        "mean_net_bp": desk["mean_net_bp"],
        "nw_t": desk["nw_t"],
        "sharpe_annual": desk["sharpe_annual"],
        "usd_per_day_3k": desk["mean_usd"],
        "stress_mean_net_bp": stress_mean,
        "trades_per_day": None if n_days == 0 else n_trades / n_days,
    }


def passes_amendment2(dev: dict[str, Any], val: dict[str, Any]) -> bool:
    """Development Newey-West t at least 2.5 and a positive validation mean."""
    t_stat = dev["nw_t"]
    mean = val["mean_net_bp"]
    return bool(t_stat is not None and t_stat >= GATE_T and mean is not None and mean > 0.0)


def why_desk(
    dev: dict[str, Any],
    val: dict[str, Any],
    passed: bool,
    val_t_without_max: float | None,
) -> str:
    """Whether a desk would trade the selected book. The gate is the desk cost."""
    text = (
        f"UB rest-of-day momentum sized by min(|z|, 2). Development t {dev['nw_t']}, "
        f"validation mean {val['mean_net_bp']} yield bp (t {val['nw_t']}). "
        f"One-tick means are {dev['stress_mean_net_bp']} in development and "
        f"{val['stress_mean_net_bp']} in validation. "
        f"Validation t without the largest day is {val_t_without_max}."
    )
    if not passed:
        return text + " The Amendment-2 gate fails, so a desk would not trade it."
    return (
        text + " The gate passes, and one tick stays positive in both windows. "
        "A desk would trade it only in small size: validation t is about 1, "
        "the largest validation day carries much of that t, and the deflated Sharpe "
        "against the exploratory grid is about zero."
    )


def slice_stats(
    series: tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray],
    days: np.ndarray,
    mask: np.ndarray,
    *,
    detail: bool,
) -> dict[str, Any]:
    """Summarise desk and stress P&L on one date mask."""
    net, stress, gross, traded = series
    desk = summarise(net[mask], gross[mask], traded[mask], days[mask], with_concentration=detail)
    stressed = summarise(
        stress[mask], gross[mask], traded[mask], days[mask], with_concentration=detail
    )
    return {"desk": desk, "stress": stressed}


def mask_between(days: np.ndarray, start: date, end: date) -> np.ndarray:
    """True on trading days inside the closed date interval."""
    return np.array([(start <= day <= end) for day in days])


def compact_row(
    spec: dict[str, str], summary: dict[str, Any], sr: float, skew: float, kurt: float
) -> dict[str, Any]:
    """One development row of a search. Validation is attached later, and only for the picks."""
    return {
        "id": spec["id"],
        "kind": spec["kind"],
        "book": spec["book"],
        "predictor": spec["predictor"],
        "window": spec["window"],
        "filter": spec["filter"],
        "sizing": spec["sizing"],
        "n_days": summary["n_days"],
        "n_traded": summary["n_traded"],
        "mean_net_bp": summary["mean_net_bp"],
        "nw_t": summary["nw_t"],
        "sharpe_annual": summary["sharpe_annual"],
        "sr_per_day": None if not math.isfinite(sr) else sr,
        "skew": None if not math.isfinite(skew) else skew,
        "kurtosis_pearson": None if not math.isfinite(kurt) else kurt,
    }


def rank_key(row: dict[str, Any]) -> tuple[int, float, float, str]:
    """Eligible variants first, then higher Sharpe, then higher t, then the id."""
    sharpe = row["sharpe_annual"]
    t_stat = row["nw_t"]
    eligible = row["n_traded"] >= MIN_TRADED and sharpe is not None
    return (
        0 if eligible else 1,
        -(float(sharpe) if sharpe is not None else -1e9),
        -(float(t_stat) if t_stat is not None else -1e9),
        str(row["id"]),
    )


def load_degraded() -> set[date]:
    """UTC dates Databento marks degraded."""
    cond = pd.read_parquet(seas1.study_dir() / "dataset_condition.parquet")
    bad = cond.loc[cond["condition"].ne("available"), "date"]
    return set(pd.to_datetime(bad).dt.date)


def sharpe_variance(values: list[float]) -> tuple[float, int]:
    """Unbiased variance of the finite per-day Sharpes, and how many entered it."""
    clean = [float(value) for value in values if math.isfinite(value)]
    if len(clean) < 2:
        return math.nan, len(clean)
    return float(np.var(np.asarray(clean, dtype=np.float64), ddof=1)), len(clean)


def build_context() -> dict[str, Any]:
    """Load the extract, choose contracts and build the signal arrays. Bars are not kept."""
    sessions = seas1.sessions()
    fronts, seconds = load_rolls()
    expiries, expiry_conflicts = load_expiries()
    ticks = load_ticks()
    regular_days = sorted(
        pd.to_datetime(sessions.loc[sessions["regular"], "session_date"]).dt.date.tolist()
    )
    last_business = last_business_map(regular_days)
    # ZN bars define the trading-day list and are then released.
    zn_bars = seas1.bars_1m("ZN")
    days, calendar_info = trading_day_list(sessions, zn_bars)
    roots: dict[str, RootData] = {}
    quotes_zn: dict[tuple[date, int, str], dict[str, float]] | None = None
    for root in ROOTS:
        bars = zn_bars if root == "ZN" else seas1.bars_1m(root)
        quotes = clock_table(bars, CLOCKS)
        if root == "ZN":
            quotes_zn = quotes
        roots[root] = build_root(
            root, days, quotes, fronts, seconds, expiries, last_business, ticks
        )
        del bars, quotes
    if quotes_zn is None:
        msg = "ZN quotes were not built"
        raise RuntimeError(msg)
    flags = load_condition_flags(days)
    models = load(seas1.study_dir() / "desk_cost.toml")
    return {
        "days": np.array(days, dtype=object),
        "calendar": calendar_info,
        "roots": roots,
        "prep": prepare(roots),
        "flags": flags,
        "models": models,
        "quotes_zn": quotes_zn,
        "expiry_conflicts": expiry_conflicts,
        "degraded": load_degraded(),
        "fomc_after_close": int(flags["n_fomc_after_1500"][0]),
    }


H1_SPEC: dict[str, str] = {
    "id": "ZN|rod|1430_1500|none|sign",
    "kind": "outright",
    "book": "ZN",
    "predictor": "rod",
    "window": "1430_1500",
    "sizing": "sign",
    "filter": "none",
    "root_a": "",
    "root_b": "",
}
PLACEBO_SPEC: dict[str, str] = {
    **H1_SPEC,
    "id": "ZN|rod|1100_1130|none|sign",
    "window": "1100_1130",
}


def kill_from(summary: dict[str, Any], *, require_t: bool) -> str:
    """``pass`` or ``reject`` at the desk cost. Development also requires Newey-West t >= 2."""
    mean = summary["mean_net_bp"]
    t_stat = summary["nw_t"]
    if mean is None or mean <= 0.0:
        return "reject"
    if require_t and (t_stat is None or t_stat < 2.0):
        return "reject"
    return "pass"


def conditioners(
    net: np.ndarray,
    prep: Prepared,
    flags: dict[str, np.ndarray],
    mask: np.ndarray,
) -> list[dict[str, Any]]:
    """Five ex-post contrasts on H1. Tercile and vol flags that are not yet defined stay out."""
    rod = prep.ret[("ZN", "rod_p1430")]
    threshold = prep.tercile[("ZN", "rod_p1430")]
    tercile = np.full(rod.shape, np.nan)
    known = np.isfinite(threshold) & np.isfinite(rod)
    tercile[known] = (np.abs(rod[known]) >= threshold[known]).astype(float)
    rv_flag = np.full(rod.shape, np.nan)
    rv_known = prep.rv_known["ZN"]
    rv_flag[rv_known] = prep.rv_high["ZN"][rv_known].astype(float)
    named = (
        ("fomc", flags["fomc_expost"].astype(float)),
        ("payroll_cpi", flags["payroll_cpi"].astype(float)),
        ("month_end3", flags["month_end3"].astype(float)),
        ("rod_tercile", tercile),
        ("rv_high", rv_flag),
    )
    rows: list[dict[str, Any]] = []
    for name, flag in named:
        row = hac_contrast(net[mask], flag[mask])
        row["name"] = name
        rows.append(row)
    return rows


def robustness(
    series: tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray],
    days: np.ndarray,
    flags: dict[str, np.ndarray],
) -> dict[str, Any]:
    """Pre-registered slices. These are reported and are not part of the 131 Holm tests."""
    dev = mask_between(days, DEV_START, DEV_END)
    val = mask_between(days, VAL_START, VAL_END)
    cuts = {
        "y2010_2014": dev & mask_between(days, date(2010, 1, 1), date(2014, 12, 31)),
        "y2015_2018": dev & mask_between(days, date(2015, 1, 1), date(2018, 12, 31)),
        "monday": dev & flags["monday"],
        "friday": dev & flags["friday"],
        "mdp2": dev & mask_between(days, date(2010, 1, 1), MDP2_END),
        "post_mdp2": dev & mask_between(days, date(2015, 11, 20), DEV_END),
        "validation_monday": val & flags["monday"],
        "validation_friday": val & flags["friday"],
    }
    return {name: slice_stats(series, days, mask, detail=False) for name, mask in cuts.items()}


def family_rows(
    prep: Prepared,
    flags: dict[str, np.ndarray],
    models: dict[str, DeskCost],
    days: np.ndarray,
    dev: np.ndarray,
) -> tuple[list[dict[str, Any]], list[float]]:
    """Development result of each of the 126 cells, plus the per-day Sharpe used in the DSR."""
    rows: list[dict[str, Any]] = []
    sharpes: list[float] = []
    for spec in family_specs():
        series = dispatch(spec, prep, flags, models)
        summary = summarise(
            series[0][dev],
            series[2][dev],
            series[3][dev],
            days[dev],
            with_concentration=False,
        )
        finite = series[0][dev]
        finite = finite[np.isfinite(finite)]
        sr, skew, kurt = sharpe_moments(finite)
        sharpes.append(sr)
        t_stat = summary["nw_t"]
        rows.append(
            {
                **spec,
                "development": summary,
                "p_one_sided": one_sided_p(t_stat if t_stat is not None else math.nan),
                "sr_per_day": None if not math.isfinite(sr) else sr,
                "skew": None if not math.isfinite(skew) else skew,
                "kurtosis_pearson": None if not math.isfinite(kurt) else kurt,
            }
        )
    return rows, sharpes


def attach_holm(rows: list[dict[str, Any]], contrasts: list[dict[str, Any]]) -> None:
    """Holm across the 126 one-sided strategy p-values and the 5 two-sided contrasts."""
    raw = [float(row["p_one_sided"]) for row in rows]
    raw.extend(
        float(row["p_two_sided"]) if row["p_two_sided"] is not None else math.nan
        for row in contrasts
    )
    adjusted = holm_adjust(np.asarray(raw, dtype=np.float64))
    for row, value in zip(rows, adjusted[: len(rows)], strict=True):
        row["holm_p"] = float(value)
    for row, value in zip(contrasts, adjusted[len(rows) :], strict=True):
        row["holm_p"] = float(value)


def search_rows(
    prep: Prepared,
    flags: dict[str, np.ndarray],
    models: dict[str, DeskCost],
    days: np.ndarray,
    dev: np.ndarray,
) -> tuple[list[dict[str, Any]], list[dict[str, str]], list[float]]:
    """Score every exploratory specification on development only."""
    specs = exploratory_specs()
    rows: list[dict[str, Any]] = []
    sharpes: list[float] = []
    for spec in specs:
        series = dispatch(spec, prep, flags, models)
        summary = summarise(
            series[0][dev],
            series[2][dev],
            series[3][dev],
            days[dev],
            with_concentration=False,
        )
        finite = series[0][dev]
        finite = finite[np.isfinite(finite)]
        sr, skew, kurt = sharpe_moments(finite)
        sharpes.append(sr)
        rows.append(compact_row(spec, summary, sr, skew, kurt))
    return rows, specs, sharpes


def causal_self_check(
    quotes: dict[tuple[date, int, str], dict[str, float]],
    root: RootData,
    days: np.ndarray,
) -> dict[str, Any]:
    """Corrupting bars that start at 14:30 or later leaves the 14:30 entry price unchanged.

    The H1 position is the sign of that entry over the previous trading day's 15:00.
    The previous close is already known. Rebuilding the clock table after setting every
    ZN close from 14:30 on to 1.0 must not change a finite 14:30 price. The 15:00 price
    should change, otherwise the corruption did not reach the exit.
    """
    bars = seas1.bars_1m("ZN")
    ny = pd.to_datetime(bars["ts"], utc=True).dt.tz_convert(NY)
    minute = ny.dt.hour * 60 + ny.dt.minute
    bars = bars.copy()
    bars.loc[minute >= 14 * 60 + 30, "close"] = 1.0
    rebuilt = clock_table(bars, CLOCKS)
    checked = 0
    unchanged = 0
    exit_changed = 0
    for i, day in enumerate(days):
        ident = int(root.instrument_id[i])
        symbol = root.symbol[i]
        if ident < 0 or symbol is None:
            continue
        original = quotes.get((day, ident, symbol))
        if original is None or not math.isfinite(original.get("p1430", math.nan)):
            continue
        checked += 1
        fresh = rebuilt.get((day, ident, symbol))
        fresh_entry = None if fresh is None else fresh.get("p1430")
        if fresh_entry is not None and fresh_entry == original["p1430"]:
            unchanged += 1
        fresh_exit = None if fresh is None else fresh.get("p1500")
        if fresh_exit != original.get("p1500"):
            exit_changed += 1
    return {
        "passed": checked > 0 and unchanged == checked and exit_changed > 0,
        "n_checked": checked,
        "n_entry_unchanged": unchanged,
        "n_exit_changed": exit_changed,
        "rule": "H1 entry is the 14:29 bar; bars starting at 14:30 or later are not used",
    }


def plot_cumulative(days: np.ndarray, net: np.ndarray, path: Path) -> None:
    """Cumulative H1 desk-cost P&L in USD at USD 3k DV01. The dashed line is 2019-01-01."""
    mask = np.isfinite(net)
    used_days = [day for day, keep in zip(days, mask, strict=True) if keep]
    cumulative = np.cumsum(net[mask] * 1000.0 * DV01_K)
    fig, axis = plt.subplots(figsize=(8.0, 4.2))
    axis.plot(used_days, cumulative, color="black", lw=1.0)
    axis.axvline(date(2019, 1, 1), color="0.4", ls="--", lw=0.8)
    axis.set_title("H1 ZN cumulative net P&L, desk cost, USD 3k DV01")
    axis.set_ylabel("Cumulative P&L (USD)")
    axis.set_xlabel("Trading day")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def constant_hac_gap(values: np.ndarray) -> float:
    """Absolute gap between the manual Newey-West t and a constant-only HAC t."""
    clean = np.asarray(values, dtype=np.float64)
    clean = clean[np.isfinite(clean)]
    manual = nw_t(clean)
    design = np.ones((clean.size, 1))
    fitted = sm.OLS(clean, design).fit(
        cov_type="HAC", cov_kwds={"maxlags": nw_lag(int(clean.size)), "use_correction": False}
    )
    return abs(float(fitted.tvalues[0]) - manual)


def _pick(specs: list[dict[str, str]], spec_id: str) -> dict[str, str]:
    """The specification with this id. Raises if the search grid does not contain it."""
    for spec in specs:
        if spec["id"] == spec_id:
            return spec
    msg = f"specification {spec_id} is not in the grid"
    raise KeyError(msg)


def evaluated(  # noqa: PLR0917
    spec: dict[str, str],
    prep: Prepared,
    flags: dict[str, np.ndarray],
    models: dict[str, DeskCost],
    days: np.ndarray,
    dev: np.ndarray,
    val: np.ndarray,
) -> dict[str, Any]:
    """Development and validation for one specification that was chosen on development."""
    series = dispatch(spec, prep, flags, models)
    return {
        "specification": spec,
        "development": slice_stats(series, days, dev, detail=True),
        "validation": slice_stats(series, days, val, detail=True),
    }


def build_round2(  # noqa: PLR0917
    prep: Prepared,
    exact_prep: Prepared,
    flags: dict[str, np.ndarray],
    models: dict[str, DeskCost],
    days: np.ndarray,
    dev: np.ndarray,
    val: np.ndarray,
    search_sharpes: list[float],
) -> dict[str, Any]:
    """Score the 20 declared variants on development, then read validation once."""
    specs = followup_specs()
    rows: list[dict[str, Any]] = []
    sharpes: list[float] = []
    for spec in specs:
        series = dispatch(spec, prep, flags, models)
        summary = summarise(
            series[0][dev], series[2][dev], series[3][dev], days[dev], with_concentration=False
        )
        finite = series[0][dev]
        finite = finite[np.isfinite(finite)]
        sr, skew, kurt = sharpe_moments(finite)
        sharpes.append(sr)
        row = compact_row(spec, summary, sr, skew, kurt)
        t_stat = summary["nw_t"]
        row["p_one_sided"] = one_sided_p(t_stat if t_stat is not None else math.nan)
        rows.append(row)
    adjusted = holm_adjust(np.array([float(row["p_one_sided"]) for row in rows]))
    for row, value in zip(rows, adjusted, strict=True):
        row["holm_p"] = float(value)
    chosen = sorted(rows, key=rank_key)[0]
    spec = _pick(specs, str(chosen["id"]))
    full = evaluated(spec, prep, flags, models, days, dev, val)
    exact = evaluated(spec, exact_prep, flags, models, days, dev, val)
    dev_pack = window_pack(
        full["development"]["desk"], full["development"]["stress"]["mean_net_bp"]
    )
    val_pack = window_pack(full["validation"]["desk"], full["validation"]["stress"]["mean_net_bp"])
    passed = passes_amendment2(dev_pack, val_pack)
    val_conc = full["validation"]["desk"]["concentration"]
    dev_pack["mean_gross_bp"] = full["development"]["desk"]["mean_gross_bp"]
    val_pack["mean_gross_bp"] = full["validation"]["desk"]["mean_gross_bp"]
    variance, n_finite = sharpe_variance(sharpes)
    pooled, n_pooled = sharpe_variance(sharpes + search_sharpes)
    return {
        "spec": spec,
        "selection": (
            "max development annual Sharpe among the 20 with at least 200 trades; "
            "tie-break Newey-West t, then id. Validation is read after this choice."
        ),
        "variants_declared": [row["id"] for row in rows],
        "n_variants": len(rows),
        "development": dev_pack,
        "validation": val_pack,
        "concentration": {
            "development": full["development"]["desk"]["concentration"],
            "validation": full["validation"]["desk"]["concentration"],
        },
        "passes_gate": passed,
        "why_a_desk_would_trade_it": why_desk(
            dev_pack, val_pack, passed, val_conc.get("nw_t_without_max")
        ),
        "exact_minute": {
            "development": window_pack(
                exact["development"]["desk"], exact["development"]["stress"]["mean_net_bp"]
            ),
            "validation": window_pack(
                exact["validation"]["desk"], exact["validation"]["stress"]["mean_net_bp"]
            ),
        },
        "variants": rows,
        "deflated_sharpe": {
            **_dsr(chosen, len(rows), variance),
            "n_finite_sharpes": n_finite,
            "note": "cross-sectional variance of the 20 declared variants",
        },
        "deflated_sharpe_with_exploratory": {
            **_dsr(chosen, len(rows) + len(search_sharpes), pooled),
            "n_finite_sharpes": n_pooled,
            "note": "20 declared variants plus the exploratory grid recomputed this round",
        },
    }


def main() -> None:  # noqa: PLR0915
    """Recompute SEAS-1 and write ``results.json`` plus the cumulative-P&L figure."""
    names = (
        "_probe_schema.py",
        "_probe_prices.py",
        "_probe_gaps.py",
        "_summarize.py",
        "_probe_c1.py",
        "_probe_c1b.py",
        "_probe_c1c.py",
        "_probe_c1d.py",
        "_probe_c1e.py",
        "_probe_c1f.py",
    )
    for name in names:
        scratch = OUT_DIR / name
        if scratch.exists():
            scratch.unlink()
    ctx = build_context()
    days: np.ndarray = ctx["days"]
    prep: Prepared = ctx["prep"]
    flags: dict[str, np.ndarray] = ctx["flags"]
    models: dict[str, DeskCost] = ctx["models"]
    dev = mask_between(days, DEV_START, DEV_END)
    val = mask_between(days, VAL_START, VAL_END)
    if bool(np.any(dev & val)) or any(day > VAL_END for day in days):
        msg = "windows overlap or a post-validation day is in the extract"
        raise RuntimeError(msg)
    h1 = dispatch(H1_SPEC, prep, flags, models)
    placebo = dispatch(PLACEBO_SPEC, prep, flags, models)
    h1_out = {
        "development": slice_stats(h1, days, dev, detail=True),
        "validation": slice_stats(h1, days, val, detail=True),
    }
    h1_out["development"]["by_year"] = by_year(h1[0][dev], days[dev])
    h1_out["validation"]["by_year"] = by_year(h1[0][val], days[val])
    dev_kill = kill_from(h1_out["development"]["desk"], require_t=True)
    val_kill = kill_from(h1_out["validation"]["desk"], require_t=False)
    decision = "reject" if "reject" in {dev_kill, val_kill} else "pass_to_holdout"
    rod = prep.ret[("ZN", "rod_p1430")]
    last_half = finite_ratio(ctx["roots"]["ZN"].price["p1500"], ctx["roots"]["ZN"].price["p1430"])
    family, family_sharpes = family_rows(prep, flags, models, days, dev)
    contrasts = conditioners(h1[0], prep, flags, dev)
    attach_holm(family, contrasts)
    if len(family) + len(contrasts) != 131:
        msg = "the Holm family is not 131 tests"
        raise RuntimeError(msg)
    search, specs, search_sharpes = search_rows(prep, flags, models, days, dev)
    best_row = sorted(search, key=rank_key)[0]
    best = evaluated(_pick(specs, str(best_row["id"])), prep, flags, models, days, dev, val)
    mechanism = evaluated(_pick(specs, MECH_ID), prep, flags, models, days, dev, val)
    family_h1 = next(row for row in family if row["id"] == "ZN|rod|1430_1500|sign")
    if family_h1["development"]["mean_net_bp"] != h1_out["development"]["desk"]["mean_net_bp"]:
        msg = "the family H1 cell does not match the primary series"
        raise RuntimeError(msg)
    zn_search = next(row for row in search if row["id"] == "ZN|rod|1430_1500|none|sign")
    if zn_search["mean_net_bp"] != h1_out["development"]["desk"]["mean_net_bp"]:
        msg = "the exploratory copy of H1 does not match the primary series"
        raise RuntimeError(msg)
    exact_prep = prepare(exact_roots(ctx["roots"]))
    h1_exact = dispatch(H1_SPEC, exact_prep, flags, models)
    placebo_exact = dispatch(PLACEBO_SPEC, exact_prep, flags, models)
    ctx["h1_exact"] = {
        "development": slice_stats(h1_exact, days, dev, detail=True),
        "validation": slice_stats(h1_exact, days, val, detail=True),
    }
    ctx["placebo_exact"] = {
        "development": slice_stats(placebo_exact, days, dev, detail=False),
        "validation": slice_stats(placebo_exact, days, val, detail=False),
    }
    fam_var, fam_n = sharpe_variance(family_sharpes)
    exp_var, exp_n = sharpe_variance(search_sharpes)
    pool_var, pool_n = sharpe_variance(family_sharpes + search_sharpes)
    best_family = max(
        family, key=lambda row: row["sr_per_day"] if row["sr_per_day"] is not None else -1e9
    )
    ctx["round2"] = build_round2(prep, exact_prep, flags, models, days, dev, val, search_sharpes)
    check = causal_self_check(ctx["quotes_zn"], ctx["roots"]["ZN"], days)
    if not check["passed"]:
        msg = "causality self-check failed"
        raise RuntimeError(msg)
    plot_cumulative(days, h1[0], OUT_DIR / "h1_cumulative_usd.png")
    payload = _payload(
        ctx,
        h1_out,
        placebo,
        days,
        dev,
        val,
        flags,
        rod,
        last_half,
        family,
        contrasts,
        best_family,
        fam_var,
        fam_n,
        search,
        best_row,
        best,
        mechanism,
        exp_var,
        exp_n,
        pool_var,
        pool_n,
        check,
        dev_kill,
        val_kill,
        decision,
    )
    text = json.dumps(jsonable(payload), indent=2, allow_nan=False) + "\n"
    (OUT_DIR / "results.json").write_text(text)
    shutil.rmtree(_MPL_DIR, ignore_errors=True)
    desk = h1_out["development"]["desk"]
    val_desk = h1_out["validation"]["desk"]
    follow = ctx["round2"]
    print(
        f"H1 dev n={desk['n_days']} {desk['mean_net_bp']} t={desk['nw_t']} "
        f"sr={desk['sharpe_annual']} {decision}"
    )
    print(
        f"H1 val n={val_desk['n_days']} {val_desk['mean_net_bp']} t={val_desk['nw_t']} "
        f"stress_dev={h1_out['development']['stress']['mean_net_bp']}"
    )
    print(
        f"exact dev n={ctx['h1_exact']['development']['desk']['n_days']} "
        f"val n={ctx['h1_exact']['validation']['desk']['n_days']}"
    )
    print(
        f"SEAS-1b {follow['spec']['id']} gate={follow['passes_gate']} "
        f"dev_t={follow['development']['nw_t']} val={follow['validation']['mean_net_bp']}"
    )
    print(f"best {best_row['id']} sr={best_row['sharpe_annual']} n_search={len(search)}")
    fam_cell = next(row for row in family if row["id"] == "UB|rod|1430_1500|zclip")
    print(
        "family_ub_zclip",
        fam_cell["development"]["mean_net_bp"],
        fam_cell["development"]["nw_t"],
        fam_cell["holm_p"],
    )


def _dsr(row: dict[str, Any], n_trials: int, variance: float) -> dict[str, Any]:
    """Deflated Sharpe of one selected row. Missing moments stay missing."""
    sr = row["sr_per_day"] if row.get("sr_per_day") is not None else math.nan
    skew = row["skew"] if row.get("skew") is not None else math.nan
    kurt = row["kurtosis_pearson"] if row.get("kurtosis_pearson") is not None else math.nan
    n_obs = row["n_days"] if "n_days" in row else row["development"]["n_days"]
    return deflated_sharpe(
        float(sr), n_obs, n_trials, float(skew), float(kurt), sr_variance=variance
    )


def _payload(  # noqa: PLR0917
    ctx: dict[str, Any],
    h1_out: dict[str, Any],
    placebo: tuple[np.ndarray, ...],
    days: np.ndarray,
    dev: np.ndarray,
    val: np.ndarray,
    flags: dict[str, np.ndarray],
    rod: np.ndarray,
    last_half: np.ndarray,
    family: list[dict[str, Any]],
    contrasts: list[dict[str, Any]],
    best_family: dict[str, Any],
    fam_var: float,
    fam_n: int,
    search: list[dict[str, Any]],
    best_row: dict[str, Any],
    best: dict[str, Any],
    mechanism: dict[str, Any],
    exp_var: float,
    exp_n: int,
    pool_var: float,
    pool_n: int,
    check: dict[str, Any],
    dev_kill: str,
    val_kill: str,
    decision: str,
) -> dict[str, Any]:
    """Assemble the delivered JSON. Desk-cost parameters are not included."""
    h1_series = dispatch(H1_SPEC, ctx["prep"], flags, ctx["models"])
    degraded = ctx["degraded"]
    degraded_days = int(
        sum(day in degraded and math.isfinite(h1_series[0][i]) for i, day in enumerate(days))
    )
    quality = pd.read_csv(seas1.study_dir() / "quality.csv")
    return {
        "signal": "SEAS-1",
        "researcher": "grok",
        "pre_registration": "research/signals/SEAS-1/README.md",
        "cost_note": (
            "Desk cost is applied at USD 3k DV01 per order. Its parameters are not reported."
        ),
        "calendar": ctx["calendar"],
        "contracts": {
            root: {
                "n_second": data.n_second,
                "n_vendor_gap_days": data.n_gap,
                "n_no_previous_close": data.n_no_previous,
                "n_missing_contract": data.n_missing_contract,
                "n_tick_miss": data.n_tick_miss,
            }
            for root, data in ctx["roots"].items()
        },
        "expiry_conflicts": ctx["expiry_conflicts"],
        "h1": h1_out,
        "h1_exact_minute": ctx["h1_exact"],
        "round2_followup": ctx["round2"],
        "conventions": {
            "C1": "14:59 close of the previous trading day; other sessions are skipped",
            "C2": "filter uses scheduled FOMC dates; conditioner uses realized dates",
            "C3": "desk cost and one tick on every headline; exact minute is the sensitivity",
            "C4": "Holm one-sided on strategies, two-sided on contrasts; DSR uses trial variance",
        },
        "placebo_1100_1130": {
            "development": slice_stats(placebo, days, dev, detail=True),
            "validation": slice_stats(placebo, days, val, detail=True),
            "exact_minute": ctx["placebo_exact"],
        },
        "rod_on_last_half_hour": {
            "units": "simple price returns, HAC slope, in-sample R2",
            "development": ols_slope(last_half[dev], rod[dev]),
            "validation": ols_slope(last_half[val], rod[val]),
        },
        "robustness": robustness(h1_series, days, flags),
        "kill": {
            "development": dev_kill,
            "validation": val_kill,
            "holdout": "not_run",
            "decision": decision,
            "rule": (
                "development: mean net > 0 and NW t >= 2; validation: mean net > 0; else reject"
            ),
        },
        "family": family,
        "conditioners": contrasts,
        "n_holm_tests": 131,
        "deflated_sharpe_family_best": {
            "id": best_family["id"],
            **_dsr(best_family, len(family), fam_var),
            "n_finite_sharpes": fam_n,
        },
        "exploratory": {
            "label": "EXPLORATORY",
            "selection": (
                "max development annual Sharpe among cells with at least 200 trades; "
                "tie-break NW t, then id"
            ),
            "n_variants_evaluated": len(search),
            "mechanism_id": MECH_ID,
            "best": best,
            "mechanism_book": mechanism,
            "top5_development": sorted(search, key=rank_key)[:5],
            "variants": search,
            "deflated_sharpe_best": {
                **_dsr(best_row, len(search), exp_var),
                "n_finite_sharpes": exp_n,
            },
            "deflated_sharpe_pooled_with_family": {
                **_dsr(best_row, len(search) + len(family), pool_var),
                "n_finite_sharpes": pool_n,
                "n_trials_note": "126 family cells plus every exploratory variant",
            },
        },
        "causal_self_check": check,
        "hac_matches_nw_t_abs_gap": constant_hac_gap(h1_series[0][dev]),
        "data_problems": {
            "n_h1_days_on_degraded_dates": degraded_days,
            "n_fomc_statements_at_or_after_1500": ctx["fomc_after_close"],
            "quality_rows": quality["reason"].astype(str).tolist(),
            "clock_rule": (
                "primary mark: last bar strictly before the clock, at most five minutes earlier; "
                "15:00 close is the 14:59 bar; exact previous minute is the sensitivity"
            ),
            "tn_rule": "TN is missing before 2016-01-12; the old TN history is not spliced",
        },
    }


if __name__ == "__main__":
    main()
