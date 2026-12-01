"""CRV-1 intraday curve and butterfly mean reversion, recomputed from the extract.

The pre-registration is ``research/signals/CRV-1/README.md``. Decisions use only bars that
have ended; the entry is the open of the bar that starts at the decision. Development and
validation are never pooled. Desk-cost parameters are read and applied, never written out.

Run from the repo root::

    .venv/bin/python research/signals/CRV-1/grok/study.py

That command recomputes H1 under conventions C1-C4 and the pre-declared CRV-1b
variants. ``main`` rebuilds the round-1 family as well.
"""

from __future__ import annotations

import calendar
import json
import math
import os
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any, ClassVar

import numpy as np
import pandas as pd
import statsmodels.api as sm
from pandas.tseries.holiday import (
    AbstractHolidayCalendar,
    GoodFriday,
    USFederalHolidayCalendar,
)
from scipy import stats

from ustalpha.eval.desk_cost import DeskCost, load, nw_t
from ustalpha.studies import crv1

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
NY = "America/New_York"
SEED = 20261201
FEE_USD = 2.50
K_UNIT = 3.0
N_MIN = 540  # 07:00 through 15:59 New York
K_OPEN = 95  # 08:35
K_LAST = 475  # 14:55
K_FOMC0 = 419  # 13:59
K_FOMC1 = 450  # 14:30
K_1500 = 480
STALE = 5
STD_DAYS = 20
MIN_DAYS = 10
RV_DAYS = 20
RV_MED = 252
TN_FROM = date(2016, 1, 12)
DEV = (date(2010, 6, 7), date(2018, 12, 31))
VAL = (date(2019, 1, 1), date(2022, 12, 31))
MDP2_END = date(2015, 11, 19)
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
# Quote is points per 100 par. Face is 200,000 for ZT and 100,000 otherwise.
POINT = {"ZT": 2000.0, "ZF": 1000.0, "ZN": 1000.0, "TN": 1000.0, "ZB": 1000.0, "UB": 1000.0}
TENOR = {
    "ZT": "2-Year",
    "ZF": "5-Year",
    "ZN": "10-Year",
    "TN": "10-Year",
    "ZB": "30-Year",
    "UB": "30-Year",
}


def minute_k(hour: int, minute: int) -> int:
    """Minutes after 07:00 New York. 07:00 is 0."""
    return hour * 60 + minute - 7 * 60


def window_of(day: date) -> str | None:
    """Development, validation, or none. The holdout is not in the extract."""
    if DEV[0] <= day <= DEV[1]:
        return "development"
    if VAL[0] <= day <= VAL[1]:
        return "validation"
    return None


def nw_lag(n: int) -> int:
    """Newey-West lag ``floor(4 * (T / 100) ** (2/9))``."""
    if n < 3:
        return 0
    return max(0, math.floor(4.0 * (n / 100.0) ** (2.0 / 9.0)))


def one_sided_p(t_stat: float) -> float:
    """One-sided normal p of a positive mean, from the Newey-West t."""
    if not math.isfinite(t_stat):
        return math.nan
    return float(stats.norm.sf(t_stat))


def two_sided_p(t_stat: float) -> float:
    """Two-sided normal p. The Newey-West t is treated as asymptotic normal."""
    if not math.isfinite(t_stat):
        return math.nan
    return float(2.0 * stats.norm.sf(abs(t_stat)))


def holm_adjust(p_values: np.ndarray) -> np.ndarray:
    """Holm step-down p-values, same order as the input. Non-finite becomes 1."""
    raw = np.asarray(p_values, dtype=np.float64)
    safe = np.clip(np.where(np.isfinite(raw), raw, 1.0), 0.0, 1.0)
    order = np.argsort(safe, kind="mergesort")
    adjusted = np.empty(safe.size, dtype=np.float64)
    running = 0.0
    width = int(safe.size)
    for rank, idx in enumerate(order):
        running = max(running, (width - rank) * float(safe[idx]))
        adjusted[idx] = min(1.0, running)
    return adjusted


def annual_sharpe(values: np.ndarray) -> float:
    """``sqrt(252) * mean / sd`` of a daily P&L series. NaN if undefined."""
    clean = np.asarray(values, dtype=np.float64)
    clean = clean[np.isfinite(clean)]
    if clean.size < 2:
        return math.nan
    scale = float(clean.std(ddof=1))
    if scale <= 0.0:
        return math.nan
    return float(clean.mean() / scale * math.sqrt(252.0))


def per_day_sharpe(values: np.ndarray) -> float:
    """Mean / sample sd, not annualised. NaN under 10 points or zero variance."""
    clean = np.asarray(values, dtype=np.float64)
    clean = clean[np.isfinite(clean)]
    if clean.size < 10:
        return math.nan
    scale = float(clean.std(ddof=1))
    if scale <= 0.0:
        return math.nan
    return float(clean.mean() / scale)


def deflated_sharpe(  # noqa: PLR0917
    sharpe: float,
    n_obs: int,
    n_trials: int,
    skew: float,
    kurtosis: float,
    sr_variance: float,
) -> dict[str, float | int | None]:
    """Bailey and Lopez de Prado (2014). ``sharpe`` is per day, not annualised.

    ``sr_variance`` is the cross-sectional variance of the trial Sharpes.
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
    ok = (
        n_obs >= 10
        and n_trials >= 2
        and math.isfinite(sharpe)
        and math.isfinite(skew)
        and math.isfinite(kurtosis)
        and math.isfinite(sr_variance)
        and sr_variance > 0.0
    )
    if not ok:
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


def moments(values: np.ndarray) -> tuple[float, float]:
    """Unbiased skew and Pearson kurtosis. NaN when undefined."""
    clean = np.asarray(values, dtype=np.float64)
    clean = clean[np.isfinite(clean)]
    if clean.size < 10 or float(clean.std(ddof=1)) == 0.0:
        return math.nan, math.nan
    skew = float(stats.skew(clean, bias=False))
    kurt = float(stats.kurtosis(clean, fisher=False, bias=False))
    return skew, kurt


def jsonable(value: Any) -> Any:  # noqa: PLR0911
    """Replace NumPy and dates so ``json.dump`` can write the object."""
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [jsonable(item) for item in value]
    if isinstance(value, np.floating | float):
        number = float(value)
        return None if not math.isfinite(number) else number
    if isinstance(value, bool | np.bool_):
        return bool(value)
    if isinstance(value, np.integer | int):
        return int(value)
    if isinstance(value, date):
        return value.isoformat()
    return value


def leave_one_out_t(values: np.ndarray) -> tuple[float, float]:
    """Minimum and maximum Newey-West t after dropping one day."""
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
    """Median, 5% winsorised mean, the largest day, and the leave-one-out t range."""
    mask = np.isfinite(values)
    clean = np.asarray(values, dtype=np.float64)[mask]
    clean_days = np.asarray(days)[mask]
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
    without = np.concatenate((clean[:order], clean[order + 1 :]))
    t_without = nw_t(without) if without.size else math.nan
    loo_lo, loo_hi = leave_one_out_t(clean)
    empty.update(
        {
            "median_net_bp": float(np.median(clean)),
            "winsor_05_mean_bp": float(np.clip(clean, lo, hi).mean()),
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


def by_year(
    net: np.ndarray, count: np.ndarray, days: np.ndarray, k_unit: float
) -> list[dict[str, Any]]:
    """Per-calendar-year mean, Newey-West t, Sharpe and USD at ``k_unit`` DV01."""
    rows: list[dict[str, Any]] = []
    if len(days) == 0:
        return rows
    years = np.array([day.year for day in days], dtype=int)
    for year in sorted(set(years.tolist())):
        pick = years == year
        part = net[pick]
        finite = np.isfinite(part)
        used = part[finite]
        t_stat = nw_t(used) if used.size else math.nan
        sharpe = annual_sharpe(used) if used.size else math.nan
        trades = int(count[pick][finite].sum()) if used.size else 0
        mean = None if used.size == 0 else float(used.mean())
        rows.append(
            {
                "year": int(year),
                "n_days": int(used.size),
                "n_trades": trades,
                "mean_net_bp": mean,
                "usd_per_day": None if mean is None else float(mean * 1000.0 * k_unit),
                "nw_t": None if not math.isfinite(t_stat) else float(t_stat),
                "sharpe_annual": None if not math.isfinite(sharpe) else float(sharpe),
            }
        )
    return rows


def summarise(
    net: np.ndarray,
    gross: np.ndarray,
    count: np.ndarray,
    days: np.ndarray,
    k_unit: float,
    *,
    sum_gross: float,
    sum_net: float,
    n_trades: int,
    hits: int,
    with_concentration: bool,
) -> dict[str, Any]:
    """Daily and per-trade moments. Yield bp is per ``k_unit`` thousand DV01.

    USD = bp * 1000 * ``k_unit``. A day with no trade is zero. Missing days are already out.
    """
    series = np.asarray(net, dtype=np.float64)
    signed = np.asarray(gross, dtype=np.float64)
    trades = np.asarray(count, dtype=np.float64)
    n = int(series.size)
    t_stat = nw_t(series) if n else math.nan
    sharpe = annual_sharpe(series) if n else math.nan
    g_t = nw_t(signed) if n else math.nan
    g_sharpe = annual_sharpe(signed) if n else math.nan
    mean = float(series.mean()) if n else math.nan
    mean_g = float(signed.mean()) if n else math.nan
    per_gross = (sum_gross / n_trades) if n_trades else math.nan
    per_net = (sum_net / n_trades) if n_trades else math.nan
    out: dict[str, Any] = {
        "n_days": n,
        "n_trades": int(n_trades),
        "trades_per_day": (n_trades / n) if n else math.nan,
        "mean_gross_per_trade_bp": per_gross,
        "mean_net_per_trade_bp": per_net,
        "hit_rate": None if hits < 0 else ((hits / n_trades) if n_trades else math.nan),
        "daily_net_bp": mean,
        "daily_gross_bp": mean_g,
        "usd_per_day": mean * 1000.0 * k_unit if n else math.nan,
        "usd_per_day_gross": mean_g * 1000.0 * k_unit if n else math.nan,
        "nw_t": t_stat,
        "nw_lag": int(nw_lag(n)) if n else None,
        "gross_nw_t": g_t,
        "sharpe_annual": sharpe,
        "gross_sharpe_annual": g_sharpe,
        "k_dv01": k_unit,
        "traded_days": int(np.sum(trades > 0)),
    }
    if with_concentration:
        out["concentration"] = concentration(series, days)
        out["by_year"] = by_year(series, count, days, k_unit)
    return out


def kill_verdict(dev_net: float, dev_t: float, val_net: float) -> dict[str, str]:
    """Pre-registered kill rules at the desk cost. Holdout is not run here."""
    dev_fail = (
        (not math.isfinite(dev_net)) or dev_net <= 0.0 or (not math.isfinite(dev_t)) or dev_t < 2.0
    )
    val_fail = (not math.isfinite(val_net)) or val_net <= 0.0
    if dev_fail:
        reason = "development daily net <= 0 or Newey-West t < 2"
        decision = "reject"
    elif val_fail:
        reason = "validation daily net <= 0"
        decision = "reject"
    else:
        reason = "development and validation pass; holdout is not this study's job"
        decision = "passes_dev_and_validation"
    return {
        "decision": decision,
        "reason": reason,
        "development_fail": str(dev_fail),
        "validation_fail": str(val_fail),
    }


class _HolidayCalendar(AbstractHolidayCalendar):
    """Federal holidays plus Good Friday. Used only to date first-notice days."""

    rules: ClassVar[list[Any]] = [*USFederalHolidayCalendar.rules, GoodFriday]


def _business_days(start: date, end: date) -> list[date]:
    """Weekdays in ``start``..``end`` that are not federal holidays or Good Friday."""
    if end < start:
        return []
    holidays = {
        pd.Timestamp(day).date() for day in _HolidayCalendar().holidays(start=start, end=end)
    }
    days: list[date] = []
    cursor = start
    while cursor <= end:
        if cursor.weekday() < 5 and cursor not in holidays:
            days.append(cursor)
        cursor += timedelta(days=1)
    return days


def last_business_map(regular_days: list[date]) -> dict[tuple[int, int], date]:
    """Last business day of each month. Inside the extract this is the last regular session."""
    if not regular_days:
        return {}
    before = _business_days(date(2009, 1, 1), regular_days[0] - timedelta(days=1))
    after = _business_days(
        regular_days[-1] + timedelta(days=1), date(regular_days[-1].year + 1, 6, 30)
    )
    last: dict[tuple[int, int], date] = {}
    for day in before + regular_days + after:
        last[(day.year, day.month)] = day
    return last


def first_notice_day(expiration: date, last_business: dict[tuple[int, int], date]) -> date:
    """Last business day of the month before the contract month."""
    year = expiration.year if expiration.month > 1 else expiration.year - 1
    month = expiration.month - 1 if expiration.month > 1 else 12
    found = last_business.get((year, month))
    if found is not None:
        return found
    fallback = date(year, month, calendar.monthrange(year, month)[1])
    while fallback.weekday() >= 5:
        fallback -= timedelta(days=1)
    return fallback


def _as_date(column: pd.Series) -> pd.Series:
    """Calendar date, whatever the parquet stored."""
    return pd.to_datetime(column).dt.date


def load_trading_days() -> tuple[list[date], dict[str, Any], list[date]]:
    """Regular ZN sessions that print the 14:59 bar on their own date, inside the windows.

    The third value is every regular session, including half days, for first-notice dating.
    """
    sessions = crv1.sessions()
    sessions["session_date"] = _as_date(sessions["session_date"])
    regular_days = sorted(sessions.loc[sessions["regular"], "session_date"].tolist())
    regular = set(regular_days)
    late_mask = sessions["regular"] & sessions["last_hm_own_date"].ge("14:59")
    late = set(sessions.loc[late_mask, "session_date"])
    bars = crv1.bars_1m("ZN")
    ny = pd.to_datetime(bars["ts"], utc=True).dt.tz_convert(NY)
    minute = (ny.dt.hour * 60 + ny.dt.minute).to_numpy()
    session_dates = _as_date(bars["session_date"]).to_numpy()
    own = ny.dt.date.to_numpy() == session_dates
    at = (minute == 14 * 60 + 59) & own
    at_close = set(pd.to_datetime(bars.loc[at, "session_date"]).dt.date.tolist())
    days = [day for day in sorted(regular & at_close) if window_of(day) is not None]
    info: dict[str, Any] = {
        "n_sessions": len(sessions),
        "n_regular": len(regular),
        "n_regular_last_hm_ge_1459": len(late),
        "n_with_1459_bar": len(at_close),
        "n_trading_days": len(days),
        "first": days[0].isoformat() if days else None,
        "last": days[-1].isoformat() if days else None,
        "rule": (
            "regular ZN session with a bar starting at 14:59 New York, inside dev or validation"
        ),
    }
    return days, info, regular_days


def load_event_flags(days: list[date]) -> dict[str, np.ndarray]:
    """Day flags aligned to ``days``. Auction and release dates are known before the open.

    The FOMC trading blackout uses scheduled dates. The conditioner uses every realized
    statement date. Month-end is the last trading day of the month in this calendar.
    """
    fomc = pd.read_csv(REPO / "configs" / "calendars" / "fomc_events.csv")
    fomc["day"] = pd.to_datetime(fomc["date"]).dt.date
    scheduled = fomc["scheduled"].astype(int).eq(1)
    fomc_all = set(fomc["day"].tolist())
    fomc_sched = set(fomc.loc[scheduled, "day"].tolist())
    bls = pd.read_csv(REPO / "configs" / "events" / "us_bls_0830_2009_2026.csv")
    releases = set(pd.to_datetime(bls["date"]).dt.date.tolist())
    auctions = pd.read_csv(REPO / "configs" / "calendars" / "treasury_auctions_notes_bonds.csv")
    keep = auctions["floating_rate"].astype(str).str.lower().ne("yes")
    auctions = auctions.loc[keep]
    by_term: dict[str, set[date]] = {}
    for term, frame in auctions.groupby("original_security_term"):
        by_term[str(term)] = set(pd.to_datetime(frame["auction_date"]).dt.date.tolist())
    by_month: dict[tuple[int, int], list[date]] = {}
    for day in days:
        by_month.setdefault((day.year, day.month), []).append(day)
    month_end = {group[-1] for group in by_month.values()}
    index = np.array(days)
    flags: dict[str, np.ndarray] = {
        "fomc_scheduled": np.array([day in fomc_sched for day in index]),
        "fomc_realized": np.array([day in fomc_all for day in index]),
        "release_0830": np.array([day in releases for day in index]),
        "month_end": np.array([day in month_end for day in index]),
    }
    for term, bucket in by_term.items():
        flags[f"auction_{term}"] = np.array([day in bucket for day in index])
    return flags


@dataclass(frozen=True, slots=True)
class Held:
    """Contract used for one session. ``slot`` records why it is the front or the second."""

    instrument_id: int | None
    symbol: str | None
    slot: str


def load_rolls() -> tuple[
    dict[tuple[str, date], tuple[int, str]], dict[tuple[str, date], tuple[int, str]]
]:
    """Front and second ``(instrument_id, symbol)`` by root and session."""
    rolls = pd.read_parquet(crv1.study_dir() / "rolls.parquet")
    rolls = rolls.loc[rolls["root"].isin(ROOTS)].copy()
    rolls["session_date"] = _as_date(rolls["session_date"])
    fronts: dict[tuple[str, date], tuple[int, str]] = {}
    seconds: dict[tuple[str, date], tuple[int, str]] = {}
    for row in rolls.itertuples(index=False):
        key = (str(row.root), row.session_date)
        fronts[key] = (int(row.front_id), str(row.front_symbol))
        if pd.notna(row.second_id) and pd.notna(row.second_symbol):
            seconds[key] = (int(row.second_id), str(row.second_symbol))
    return fronts, seconds


def load_expiries() -> dict[tuple[int, str], date]:
    """Expiry date by ``(instrument_id, raw_symbol)``, New York calendar."""
    inst = pd.read_parquet(crv1.study_dir() / "instruments.parquet")
    inst = inst.loc[inst["instrument_class"].eq("F") & inst["root"].isin(ROOTS)].copy()
    expiry = pd.to_datetime(inst["expiration"], utc=True).dt.tz_convert(NY).dt.date
    out: dict[tuple[int, str], date] = {}
    for instrument_id, symbol, day in zip(
        inst["instrument_id"].astype("int64"), inst["raw_symbol"].astype(str), expiry, strict=True
    ):
        key = (int(instrument_id), str(symbol))
        previous = out.get(key)
        out[key] = day if previous is None else min(previous, day)
    return out


def load_ticks() -> dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]]:
    """Tick size by instrument over ``first_seen`` .. ``last_seen``."""
    inst = pd.read_parquet(crv1.study_dir() / "instruments.parquet")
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
    """Tick valid on ``day``. Zero or several matches return NaN rather than a guess."""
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
    """Front, or the second once the front's first notice day has arrived."""
    if root == "TN" and day < TN_FROM:
        return Held(None, None, "tn_before_launch")
    front = fronts.get((root, day))
    if front is None:
        return Held(None, None, "no_front")
    expiry = expiries.get(front)
    if expiry is None:
        return Held(None, None, "no_expiry")
    if first_notice_day(expiry, last_business) <= day:
        second = seconds.get((root, day))
        if second is None:
            return Held(None, None, "second_missing")
        return Held(second[0], second[1], "second")
    return Held(front[0], front[1], "front")


@dataclass
class LegGrid:
    """One root on the master day index. Prices are the chosen contract only."""

    root: str
    open: np.ndarray
    close: np.ndarray
    tick: np.ndarray
    instrument_id: np.ndarray
    n_second: int
    n_missing: int
    n_tick_miss: int
    settle: dict[tuple[date, int], float]


def _session_frame(root: str) -> pd.DataFrame:
    """Own-date bars from 07:00 to 15:59, one row per instrument and minute."""
    bars = crv1.bars_1m(root)
    ny = pd.to_datetime(bars["ts"], utc=True).dt.tz_convert(NY)
    clock = (ny.dt.hour * 60 + ny.dt.minute - 7 * 60).to_numpy()
    session = _as_date(bars["session_date"]).to_numpy()
    keep = (clock >= 0) & (clock < N_MIN) & (ny.dt.date.to_numpy() == session)
    frame = pd.DataFrame(
        {
            "day": session[keep],
            "k": clock[keep].astype(np.int16),
            "instrument_id": bars["instrument_id"].to_numpy()[keep].astype(np.int64),
            "open": bars["open"].to_numpy()[keep],
            "close": bars["close"].to_numpy()[keep],
        }
    )
    return frame.drop_duplicates(["day", "instrument_id", "k"], keep="last")


def _settle_prices(frame: pd.DataFrame) -> dict[tuple[date, int], float]:
    """Exit price at 15:00: the open of that bar, else the last close before it."""
    before = frame.loc[frame["k"] < K_1500].sort_values("k")
    last = before.groupby(["day", "instrument_id"], sort=False)["close"].last()
    opened = frame.loc[frame["k"] == K_1500].drop_duplicates(["day", "instrument_id"], keep="last")
    opened = opened.set_index(["day", "instrument_id"])["open"]
    out: dict[tuple[date, int], float] = {}
    for (day, instrument_id), price in last.items():
        if np.isfinite(price):
            out[(day, int(instrument_id))] = float(price)
    for (day, instrument_id), price in opened.items():
        if np.isfinite(price):
            out[(day, int(instrument_id))] = float(price)
    return out


def build_leg(  # noqa: PLR0917
    root: str,
    master: list[date],
    fronts: dict[tuple[str, date], tuple[int, str]],
    seconds: dict[tuple[str, date], tuple[int, str]],
    expiries: dict[tuple[int, str], date],
    last_business: dict[tuple[int, int], date],
    ticks: dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]],
) -> LegGrid:
    """Open and close of the contract chosen for each master day. One contract per day."""
    frame = _session_frame(root)
    settle = _settle_prices(frame)
    n = len(master)
    opened = np.full((n, N_MIN), np.nan)
    closed = np.full((n, N_MIN), np.nan)
    tick = np.full(n, np.nan)
    iid = np.full(n, -1, dtype=np.int64)
    n_second = 0
    n_missing = 0
    n_tick_miss = 0
    chosen_day: list[date] = []
    chosen_id: list[int] = []
    row = {day: i for i, day in enumerate(master)}
    for i, day in enumerate(master):
        held = choose_contract(root, day, fronts, seconds, expiries, last_business)
        if held.instrument_id is None or held.symbol is None:
            n_missing += 1
            continue
        iid[i] = held.instrument_id
        n_second += int(held.slot == "second")
        tick[i] = tick_on(ticks, held.instrument_id, held.symbol, day)
        n_tick_miss += int(not math.isfinite(tick[i]))
        chosen_day.append(day)
        chosen_id.append(held.instrument_id)
    want = pd.DataFrame({"day": chosen_day, "instrument_id": chosen_id})
    merged = frame.merge(want, on=["day", "instrument_id"], how="inner")
    ri = merged["day"].map(row).to_numpy()
    ci = merged["k"].to_numpy()
    opened[ri, ci] = merged["open"].to_numpy()
    closed[ri, ci] = merged["close"].to_numpy()
    return LegGrid(root, opened, closed, tick, iid, n_second, n_missing, n_tick_miss, settle)


def load_degraded() -> set[date]:
    """Dates the extract marks as something other than ``available``."""
    cond = pd.read_parquet(crv1.study_dir() / "dataset_condition.parquet")
    bad = cond.loc[cond["condition"].ne("available"), "date"]
    return set(pd.to_datetime(bad).dt.date.tolist())


def mark_from_close(close: np.ndarray, stale: int) -> np.ndarray:
    """Price known at the decision of minute ``k``: last close at or before ``k-1``.

    A gap longer than ``stale`` minutes leaves the mark missing. ``stale`` of 0 keeps
    only the bar that ended on the decision.
    """
    filled = close if stale <= 0 else pd.DataFrame(close).ffill(axis=1, limit=stale).to_numpy()
    out = np.full(close.shape, np.nan)
    out[:, 1:] = filled[:, :-1]
    return out


def yield_move(mark: np.ndarray, lookback: int, duration: float) -> np.ndarray:
    """Yield bp of a long leg from the mark ``lookback`` minutes earlier to the mark now."""
    out = np.full(mark.shape, np.nan)
    earlier = mark[:, :-lookback]
    now = mark[:, lookback:]
    ok = (earlier > 0.0) & (now > 0.0) & np.isfinite(earlier) & np.isfinite(now)
    with np.errstate(divide="ignore", invalid="ignore"):
        moved = 1e4 * (now / earlier - 1.0) / duration
    out[:, lookback:] = np.where(ok, moved, np.nan)
    return out


def forward_hold(
    open_: np.ndarray, close: np.ndarray, hold: int, duration: float, *, strict: bool = False
) -> np.ndarray:
    """Yield bp from the open of minute ``k`` to the open of ``k+hold``, else the last close."""
    filled = pd.DataFrame(close).ffill(axis=1).to_numpy()
    opened = np.full(open_.shape, np.nan)
    fallback = np.full(open_.shape, np.nan)
    opened[:, : N_MIN - hold] = open_[:, hold:]
    fallback[:, : N_MIN - hold] = filled[:, hold - 1 : N_MIN - 1]
    exit_px = opened if strict else np.where(np.isfinite(opened), opened, fallback)
    out = np.full(open_.shape, np.nan)
    ok = np.isfinite(exit_px) & (open_ > 0.0) & np.isfinite(open_)
    with np.errstate(divide="ignore", invalid="ignore"):
        moved = 1e4 * (exit_px / open_ - 1.0) / duration
    out[ok] = moved[ok]
    return out


def forward_clock(open_: np.ndarray, close: np.ndarray, exit_k: int, duration: float) -> np.ndarray:
    """Yield bp from the open of minute ``k`` to a fixed exit clock on the same day."""
    filled = pd.DataFrame(close).ffill(axis=1).to_numpy()
    exit_px = np.where(np.isfinite(open_[:, exit_k]), open_[:, exit_k], filled[:, exit_k - 1])
    out = np.full(open_.shape, np.nan)
    entry = open_[:, :exit_k]
    ok = np.isfinite(exit_px)[:, None] & (entry > 0.0) & np.isfinite(entry)
    with np.errstate(divide="ignore", invalid="ignore"):
        moved = 1e4 * (exit_px[:, None] / entry - 1.0) / duration
    out[:, :exit_k] = np.where(ok, moved, np.nan)
    return out


def stress_bp(open_: np.ndarray, tick: np.ndarray, root: str) -> np.ndarray:
    """One tick plus USD 2.50 per contract, in yield bp, at this minute's own open and tick."""
    point = POINT[root]
    duration = DURATION[root]
    price = open_
    ok = (price > 0.0) & np.isfinite(price) & np.isfinite(tick)[:, None] & (tick[:, None] > 0.0)
    out = np.full(price.shape, np.nan)
    with np.errstate(divide="ignore", invalid="ignore"):
        raw = 1e4 * (tick[:, None] + FEE_USD / point) / price / duration
    out[ok] = raw[ok]
    return out


def _previous_window(series: np.ndarray, window: int, min_days: int) -> np.ndarray:
    """Sum of the previous ``window`` observations, excluding today. NaN before ``min_days``."""
    total = np.cumsum(series)
    n = int(series.size)
    out = np.full(n, np.nan)
    if n <= min_days:
        return out
    prev = np.zeros(n)
    prev[1:] = total[:-1]
    left = np.arange(n) - window
    base = np.zeros(n)
    use = left > 0
    base[use] = total[left[use] - 1]
    out[min_days:] = (prev - base)[min_days:]
    return out


def pooled_std(values: np.ndarray, decision: np.ndarray, window: int, min_days: int) -> np.ndarray:
    """Sample std of decision-clock values over the previous ``window`` days.

    Today is not in the window. At least ``min_days`` earlier days must have a finite value.
    """
    finite = decision & np.isfinite(values)
    clean = np.where(finite, values, 0.0)
    count = finite.sum(axis=1).astype(np.float64)
    total = clean.sum(axis=1)
    squares = (clean * clean).sum(axis=1)
    day_has = (count > 0.0).astype(np.float64)
    sum_w = _previous_window(total, window, min_days)
    sq_w = _previous_window(squares, window, min_days)
    cnt_w = _previous_window(count, window, min_days)
    days_w = _previous_window(day_has, window, min_days)
    std = np.full(values.shape[0], np.nan)
    ok = (days_w >= min_days) & (cnt_w >= 2.0) & np.isfinite(sum_w)
    var = (sq_w[ok] - (sum_w[ok] ** 2) / cnt_w[ok]) / (cnt_w[ok] - 1.0)
    std[ok] = np.where(var > 1e-18, np.sqrt(var), np.nan)
    return std


def zscore(values: np.ndarray, decision: np.ndarray, window: int = STD_DAYS) -> np.ndarray:
    """``values / pooled std``. Non-decision clocks and an undefined scale stay NaN."""
    scale = pooled_std(values, decision, window, MIN_DAYS)
    out = np.full(values.shape, np.nan)
    ok = decision & np.isfinite(values) & np.isfinite(scale)[:, None] & (scale[:, None] > 0.0)
    out[ok] = values[ok] / np.broadcast_to(scale[:, None], values.shape)[ok]
    return out


def decision_mask(n_days: int, fomc_scheduled: np.ndarray) -> np.ndarray:
    """08:35-14:55, dropping 13:59-14:30 on scheduled FOMC statement days."""
    mask = np.zeros((n_days, N_MIN), dtype=bool)
    mask[:, K_OPEN : K_LAST + 1] = True
    if np.any(fomc_scheduled):
        mask[fomc_scheduled, K_FOMC0 : K_FOMC1 + 1] = False
    return mask


def assert_causal(close: np.ndarray, decision: np.ndarray) -> None:
    """Corrupting every bar from the decision onward must leave the decision unchanged."""
    mark = mark_from_close(close, STALE)
    move = yield_move(mark, 60, DURATION["ZN"])
    z = zscore(move, decision)
    clock = 200
    corrupted = close.copy()
    corrupted[:, clock:] = 17.0
    mark2 = mark_from_close(corrupted, STALE)
    move2 = yield_move(mark2, 60, DURATION["ZN"])
    if not np.allclose(mark[:, clock], mark2[:, clock], equal_nan=True):
        msg = "mark at the decision uses a bar that has not ended"
        raise AssertionError(msg)
    if not np.allclose(move[:, clock], move2[:, clock], equal_nan=True):
        msg = "the 60-minute move uses a bar that has not ended"
        raise AssertionError(msg)
    scrambled = move.copy()
    scrambled[40, :] = 3.0
    std = pooled_std(move, decision, STD_DAYS, MIN_DAYS)
    std2 = pooled_std(scrambled, decision, STD_DAYS, MIN_DAYS)
    if not np.allclose(std[40], std2[40], equal_nan=True):
        msg = "today's move entered today's standard deviation"
        raise AssertionError(msg)
    day = 80
    one = close.copy()
    one[day, clock:] = 17.0
    z_one = zscore(yield_move(mark_from_close(one, STALE), 60, DURATION["ZN"]), decision)
    if not np.allclose(z[day, clock], z_one[day, clock], equal_nan=True):
        msg = "corrupting bars from the decision on changed that decision"
        raise AssertionError(msg)


FAMILY_WEIGHTS: dict[str, tuple[tuple[str, float], ...]] = {
    "2s10s": (("ZT", -1.0), ("ZN", 1.0)),
    "2s5s": (("ZT", -1.0), ("ZF", 1.0)),
    "5s10s": (("ZF", -1.0), ("ZN", 1.0)),
    "10s30s": (("ZN", -1.0), ("ZB", 1.0)),
    "5s30s": (("ZF", -1.0), ("UB", 1.0)),
    "2s5s10s": (("ZT", -1.0), ("ZF", 2.0), ("ZN", -1.0)),
    "5s10s30s": (("ZF", -1.0), ("ZN", 2.0), ("ZB", -1.0)),
}
EXTRA_WEIGHTS: dict[str, tuple[tuple[str, float], ...]] = {
    "2s10s_tn": (("ZT", -1.0), ("TN", 1.0)),
    "5s10s_tn": (("ZF", -1.0), ("TN", 1.0)),
    "10s_ub": (("ZN", -1.0), ("UB", 1.0)),
    "tn_zb": (("TN", -1.0), ("ZB", 1.0)),
    "fly_zf_zn_ub": (("ZF", -1.0), ("ZN", 2.0), ("UB", -1.0)),
    "fly_zt_zf_tn": (("ZT", -1.0), ("ZF", 2.0), ("TN", -1.0)),
}


def weighted(
    parts: dict[str, np.ndarray], weights: tuple[tuple[str, float], ...], *, absolute: bool
) -> np.ndarray:
    """Sum of leg arrays. ``absolute`` uses the DV01 weight and ignores the sign."""
    acc: np.ndarray | None = None
    for root, weight in weights:
        scale = abs(weight) if absolute else weight
        part = scale * parts[root]
        acc = part if acc is None else acc + part
    if acc is None:
        msg = "a structure needs a leg"
        raise ValueError(msg)
    return acc


def desk_cost_bp(
    weights: tuple[tuple[str, float], ...], models: dict[str, DeskCost], k_unit: float
) -> float:
    """Round-trip desk cost in yield bp per ``k_unit`` thousand DV01. Raises outside the fit."""
    total = 0.0
    for root, weight in weights:
        size = abs(weight) * k_unit
        total += abs(weight) * models[root].round_trip_bp(size)
    return total


def eligible_days(weights: tuple[tuple[str, float], ...], legs: dict[str, LegGrid]) -> np.ndarray:
    """Days on which every leg has a chosen contract."""
    n_days = next(iter(legs.values())).open.shape[0]
    ok = np.ones(n_days, dtype=bool)
    for root, _weight in weights:
        ok &= legs[root].instrument_id >= 0
    return ok


@dataclass
class Sim:
    """One rule, in yield bp per ``k_unit``. Daily arrays include zero-trade days."""

    daily_gross: np.ndarray
    daily_net: np.ndarray
    daily_stress: np.ndarray
    count: np.ndarray
    cost: float
    k_unit: float
    n_trades: np.ndarray
    sum_gross: np.ndarray
    sum_net: np.ndarray
    sum_stress_net: np.ndarray
    hits: np.ndarray
    hits_stress: np.ndarray


def simulate(  # noqa: PLR0917
    take: np.ndarray,
    gross: np.ndarray,
    stress: np.ndarray,
    cost: float | np.ndarray,
    windows: np.ndarray,
    hold: int,
    stop: int | None,
    k_unit: float,
) -> Sim:
    """Non-overlapping entries. ``stop`` holds the book to that clock (one trade).

    ``gross`` is the signed structure yield bp. ``stress`` is the positive tick cost.
    """
    n_days = take.shape[0]
    daily_gross = np.zeros(n_days)
    daily_net = np.zeros(n_days)
    daily_stress = np.zeros(n_days)
    count = np.zeros(n_days, dtype=np.int32)
    scalar = float(cost) if np.isscalar(cost) else math.nan
    n_trades = np.zeros(2)
    sum_gross = np.zeros(2)
    sum_net = np.zeros(2)
    sum_stress_net = np.zeros(2)
    hits = np.zeros(2)
    hits_stress = np.zeros(2)
    until = np.zeros(n_days, dtype=np.int32)
    for clock in range(N_MIN):
        enter = take[:, clock] & (until <= clock)
        if not np.any(enter):
            continue
        g = gross[enter, clock]
        s = stress[enter, clock]
        paid = np.full(g.shape, scalar) if np.isscalar(cost) else np.asarray(cost)[enter, clock]
        daily_gross[enter] += g
        daily_net[enter] += g - paid
        daily_stress[enter] += s
        count[enter] += 1
        until[enter] = stop if stop is not None else clock + hold
        for window in (0, 1):
            picked = enter & (windows == window)
            if not np.any(picked):
                continue
            gg = gross[picked, clock]
            ss = stress[picked, clock]
            cc = np.full(gg.shape, scalar) if np.isscalar(cost) else np.asarray(cost)[picked, clock]
            n_trades[window] += float(picked.sum())
            sum_gross[window] += float(gg.sum())
            sum_net[window] += float((gg - cc).sum())
            sum_stress_net[window] += float((gg - ss).sum())
            hits[window] += float(np.sum((gg - cc) > 0.0))
            hits_stress[window] += float(np.sum((gg - ss) > 0.0))
    return Sim(
        daily_gross,
        daily_net,
        daily_stress,
        count,
        scalar,
        k_unit,
        n_trades,
        sum_gross,
        sum_net,
        sum_stress_net,
        hits,
        hits_stress,
    )


def window_pack(
    sim: Sim, mask: np.ndarray, days: np.ndarray, window: int, *, stress: bool, conc: bool
) -> dict[str, Any]:
    """Statistics of one window. ``mask`` already restricts the window and eligible days."""
    if stress:
        net = sim.daily_gross[mask] - sim.daily_stress[mask]
        sum_net = float(sim.sum_stress_net[window])
        hits = int(sim.hits_stress[window])
    else:
        net = sim.daily_net[mask]
        sum_net = float(sim.sum_net[window])
        hits = int(sim.hits[window])
    return summarise(
        net,
        sim.daily_gross[mask],
        sim.count[mask],
        days[mask],
        sim.k_unit,
        sum_gross=float(sim.sum_gross[window]),
        sum_net=sum_net,
        n_trades=int(sim.n_trades[window]),
        hits=hits,
        with_concentration=conc,
    )


@dataclass
class Book:
    """Shared inputs. Marks and stress are known at the decision and at the entry open."""

    days: list[date]
    day_arr: np.ndarray
    windows: np.ndarray
    decision: np.ndarray
    flags: dict[str, np.ndarray]
    legs: dict[str, LegGrid]
    marks: dict[str, np.ndarray]
    stress: dict[str, np.ndarray]
    models: dict[str, DeskCost]
    info: dict[str, Any]


def prepare() -> Book:
    """Trading calendar, chosen contracts, causal marks and the per-leg tick stress."""
    assert minute_k(8, 35) == K_OPEN
    assert minute_k(14, 55) == K_LAST
    assert minute_k(13, 59) == K_FOMC0
    assert minute_k(14, 30) == K_FOMC1
    assert minute_k(15, 0) == K_1500
    master, info, regular_days = load_trading_days()
    flags = load_event_flags(master)
    fronts, seconds = load_rolls()
    expiries = load_expiries()
    ticks = load_ticks()
    last_business = last_business_map(regular_days)
    legs = {
        root: build_leg(root, master, fronts, seconds, expiries, last_business, ticks)
        for root in ROOTS
    }
    marks = {root: mark_from_close(leg.close, STALE) for root, leg in legs.items()}
    stress = {root: stress_bp(leg.open, leg.tick, root) for root, leg in legs.items()}
    windows = np.array([0 if window_of(day) == "development" else 1 for day in master], dtype=int)
    info["n_development"] = int(np.sum(windows == 0))
    info["n_validation"] = int(np.sum(windows == 1))
    info["n_fomc_scheduled"] = int(flags["fomc_scheduled"].sum())
    info["contracts"] = {
        root: {"n_second": leg.n_second, "n_missing": leg.n_missing, "n_tick_miss": leg.n_tick_miss}
        for root, leg in legs.items()
    }
    return Book(
        master,
        np.array(master),
        windows,
        decision_mask(len(master), flags["fomc_scheduled"]),
        flags,
        legs,
        marks,
        stress,
        load(crv1.study_dir() / "desk_cost.toml"),
        info,
    )


def structure_move(book: Book, weights: tuple[tuple[str, float], ...], lookback: int) -> np.ndarray:
    """Structure yield bp over ``lookback`` minutes ending at the decision."""
    parts = {
        root: yield_move(book.marks[root], lookback, DURATION[root]) for root, _weight in weights
    }
    return weighted(parts, weights, absolute=False)


def structure_forward(
    book: Book,
    weights: tuple[tuple[str, float], ...],
    hold: int,
    stop: int | None,
    *,
    strict: bool = False,
) -> np.ndarray:
    """Forward structure yield bp from the entry open to the exit.

    ``strict`` drops a trade whose exit bar is missing instead of using the last close.
    """
    parts: dict[str, np.ndarray] = {}
    for root, _weight in weights:
        leg = book.legs[root]
        if stop is None:
            parts[root] = forward_hold(leg.open, leg.close, hold, DURATION[root], strict=strict)
        else:
            parts[root] = forward_clock(leg.open, leg.close, stop, DURATION[root])
    return weighted(parts, weights, absolute=False)


def _fills(  # noqa: PLR0917
    book: Book,
    z: np.ndarray,
    fwd: np.ndarray,
    stress: np.ndarray,
    thr: float,
    side: float,
    elig: np.ndarray,
    gate: np.ndarray | None,
    cost_grid: np.ndarray | None,
    scale: np.ndarray | None,
    entry_delay: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Entries and signed gross, indexed on the fill clock.

    Delay 0 is the registered fill, the open of the decision minute. A positive
    delay keeps the sign from the decision and fills that many minutes later.
    The fill minute must itself be a decision clock, so the FOMC blackout binds
    on the order. Yield bp uses the entry open and the exit of that fill.
    """
    sign = np.sign(z)
    if entry_delay <= 0:
        gross = np.full(z.shape, np.nan)
        known = np.isfinite(z) & (sign != 0.0) & np.isfinite(fwd)
        if scale is None:
            gross[known] = side * sign[known] * fwd[known]
        else:
            gross[known] = side * sign[known] * scale[known] * fwd[known]
        take = book.decision & elig[:, None] & np.isfinite(gross) & np.isfinite(stress)
        take = take & (np.abs(z) >= thr)
        if gate is not None:
            take = take & gate
        if cost_grid is not None:
            take = take & np.isfinite(cost_grid)
        return take, gross
    fired = book.decision & elig[:, None] & np.isfinite(z) & (sign != 0.0)
    fired = fired & (np.abs(z) >= thr)
    if gate is not None:
        fired = fired & gate
    if cost_grid is not None:
        fired = fired & np.isfinite(cost_grid)
    take = np.zeros(z.shape, dtype=bool)
    sign_e = np.zeros(z.shape, dtype=np.float64)
    take[:, entry_delay:] = fired[:, :-entry_delay]
    sign_e[:, entry_delay:] = sign[:, :-entry_delay]
    take = take & book.decision & elig[:, None]
    if scale is None:
        scale_e = np.ones(z.shape)
    else:
        scale_e = np.zeros(z.shape, dtype=np.float64)
        scale_e[:, entry_delay:] = scale[:, :-entry_delay]
    gross = np.full(z.shape, np.nan)
    known = take & np.isfinite(fwd) & np.isfinite(stress) & np.isfinite(scale_e)
    gross[known] = side * sign_e[known] * scale_e[known] * fwd[known]
    return known, gross


def run_rule(  # noqa: PLR0917
    book: Book,
    weights: tuple[tuple[str, float], ...],
    z: np.ndarray,
    fwd: np.ndarray,
    thr: float,
    side: float,
    hold: int,
    stop: int | None,
    k_unit: float,
    conc: bool,
    gate: np.ndarray | None = None,
    cost_grid: np.ndarray | None = None,
    stress_grid: np.ndarray | None = None,
    scale: np.ndarray | None = None,
    entry_delay: int = 0,
) -> tuple[dict[str, Any], Sim]:
    """Fade (``side`` -1) or follow (``side`` +1) when ``|z|`` clears ``thr``.

    ``gate`` is an extra causal mask (time of day or a known-before-the-open day flag).
    ``cost_grid`` overrides the flat desk cost when size varies inside the day.
    ``entry_delay`` of 0 fills at the decision minute. A positive value fills later.
    """
    cost: float | np.ndarray = (
        desk_cost_bp(weights, book.models, k_unit) if cost_grid is None else cost_grid
    )
    if stress_grid is None:
        leg_stress = {root: book.stress[root] for root, _weight in weights}
        stress = weighted(leg_stress, weights, absolute=True)
    else:
        stress = stress_grid
    elig = eligible_days(weights, book.legs)
    take, gross = _fills(book, z, fwd, stress, thr, side, elig, gate, cost_grid, scale, entry_delay)
    sim = simulate(take, gross, stress, cost, book.windows, hold, stop, k_unit)
    out: dict[str, Any] = {}
    for name, window in (("development", 0), ("validation", 1)):
        mask = elig & (book.windows == window)
        out[name] = {
            "desk": window_pack(sim, mask, book.day_arr, window, stress=False, conc=conc),
            "stress": window_pack(sim, mask, book.day_arr, window, stress=True, conc=conc),
        }
    return out, sim


def hac_contrast(target: np.ndarray, flag: np.ndarray) -> dict[str, Any]:
    """HAC slope of daily P&L on a high dummy. Two-sided. High minus low."""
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
    t_stat = float(fitted.tvalues[1])
    empty["diff_bp"] = float(fitted.params[1])
    empty["nw_t"] = t_stat
    empty["p_two_sided"] = two_sided_p(t_stat)
    return empty


def pack_slice(sim: Sim, mask: np.ndarray, days: np.ndarray, *, stress: bool) -> dict[str, Any]:
    """Daily moments on an arbitrary slice. Hit rate is not recoverable and stays null."""
    net = sim.daily_gross[mask] - sim.daily_stress[mask] if stress else sim.daily_net[mask]
    gross = sim.daily_gross[mask]
    count = sim.count[mask]
    return summarise(
        net,
        gross,
        count,
        days[mask],
        sim.k_unit,
        sum_gross=float(np.nansum(gross)),
        sum_net=float(np.nansum(net)),
        n_trades=int(np.nansum(count)),
        hits=-1,
        with_concentration=False,
    )


def shift_signal(z: np.ndarray, decision: np.ndarray) -> np.ndarray:
    """Z of a random earlier day (1-20 back, or as far as history allows) at the same clock.

    The draw is fixed by ``SEED``. Days without that much history stay missing.
    """
    rng = np.random.default_rng(SEED)
    n_days, n_min = z.shape
    offsets = np.ones((n_days, n_min), dtype=np.int16)
    for i in range(1, n_days):
        offsets[i] = rng.integers(1, min(20, i) + 1, size=n_min)
    out = np.full(z.shape, np.nan)
    for off in range(1, 21):
        selected = offsets == off
        selected[:off, :] = False
        shifted = np.full(z.shape, np.nan)
        shifted[off:] = z[:-off]
        out[selected] = shifted[selected]
    out[~decision] = np.nan
    return out


def _headline(block: dict[str, Any]) -> dict[str, Any]:
    """The fields the family table keeps. Concentration is dropped."""
    keep = (
        "n_days",
        "n_trades",
        "trades_per_day",
        "mean_net_per_trade_bp",
        "mean_gross_per_trade_bp",
        "hit_rate",
        "daily_net_bp",
        "daily_gross_bp",
        "usd_per_day",
        "nw_t",
        "sharpe_annual",
        "gross_nw_t",
        "gross_sharpe_annual",
    )
    return {key: block[key] for key in keep}


def _brief(block: dict[str, Any]) -> str:
    """One line of the headline numbers. No prices and no cost parameters."""
    desk = block["desk"]
    stress = block["stress"]
    return (
        f"days {desk['n_days']} trades {desk['n_trades']} tpd {desk['trades_per_day']:.3f} "
        f"net/tr {desk['mean_net_per_trade_bp']:.4f} day {desk['daily_net_bp']:.4f} "
        f"t {desk['nw_t']:.2f} sharpe {desk['sharpe_annual']:.2f} "
        f"gross/day {desk['daily_gross_bp']:.4f} stress/day {stress['daily_net_bp']:.4f} "
        f"stress_t {stress['nw_t']:.2f}"
    )


def _dev_moments(
    sim: Sim, elig: np.ndarray, windows: np.ndarray
) -> tuple[float, float, float, int]:
    """Per-day Sharpe, skew and Pearson kurtosis of development desk-cost P&L."""
    net = sim.daily_net[elig & (windows == 0)]
    sharpe = per_day_sharpe(net)
    skew, kurt = moments(net)
    return sharpe, skew, kurt, int(net.size)


def run_family(book: Book) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """252 pre-registered cells. Holm is filled in later, with the five conditioners."""
    horizons = (("15", 15, None), ("60", 60, None), ("to_1500", 60, K_1500))
    cells: list[dict[str, Any]] = []
    positive: list[dict[str, Any]] = []
    for name, weights in FAMILY_WEIGHTS.items():
        z_by_l = {
            lookback: zscore(structure_move(book, weights, lookback), book.decision)
            for lookback in (15, 60, 180)
        }
        fwd_by_h = {
            label: structure_forward(book, weights, hold, stop) for label, hold, stop in horizons
        }
        elig = eligible_days(weights, book.legs)
        for lookback, z in z_by_l.items():
            for label, hold, stop in horizons:
                for thr in (1.5, 2.5):
                    for side, direction in ((-1.0, "fade"), (1.0, "follow")):
                        result, sim = run_rule(
                            book, weights, z, fwd_by_h[label], thr, side, hold, stop, K_UNIT, False
                        )
                        sharpe, skew, kurt, n_obs = _dev_moments(sim, elig, book.windows)
                        dev = result["development"]["desk"]
                        val = result["validation"]["desk"]
                        row = {
                            "name": f"{name}|L{lookback}|h{label}|z{thr}|{direction}",
                            "structure": name,
                            "L": lookback,
                            "h": label,
                            "threshold": thr,
                            "direction": direction,
                            "p_one_sided": one_sided_p(float(dev["nw_t"])),
                            "sr_per_day": sharpe,
                            "skew": skew,
                            "kurtosis_pearson": kurt,
                            "n_obs": n_obs,
                            "development": _headline(dev),
                            "validation": _headline(val),
                            "stress_development_daily_net_bp": result["development"]["stress"][
                                "daily_net_bp"
                            ],
                            "stress_development_nw_t": result["development"]["stress"]["nw_t"],
                            "stress_validation_daily_net_bp": result["validation"]["stress"][
                                "daily_net_bp"
                            ],
                            "stress_validation_nw_t": result["validation"]["stress"]["nw_t"],
                        }
                        cells.append(row)
                        dev_mean = float(dev["daily_net_bp"])
                        val_mean = float(val["daily_net_bp"])
                        if dev_mean > 0.0 and val_mean > 0.0:
                            positive.append(
                                {
                                    "name": row["name"],
                                    "weights": weights,
                                    "gross": sim.daily_gross.copy(),
                                    "count": sim.count.copy(),
                                    "elig": elig.copy(),
                                    "mean_gross_per_trade_bp": dev["mean_gross_per_trade_bp"],
                                }
                            )
        print("family", name, "cells", len(cells), flush=True)
    return cells, positive


def from_anchor(book: Book, weights: tuple[tuple[str, float], ...], anchor: int) -> np.ndarray:
    """Structure yield bp from the mark at ``anchor`` to the mark at each later minute."""
    parts: dict[str, np.ndarray] = {}
    for root, _weight in weights:
        mark = book.marks[root]
        base = mark[:, anchor]
        part = np.full(mark.shape, np.nan)
        ok = (base[:, None] > 0.0) & (mark > 0.0) & np.isfinite(mark)
        with np.errstate(divide="ignore", invalid="ignore"):
            raw = 1e4 * (mark / base[:, None] - 1.0) / DURATION[root]
        part[ok] = raw[ok]
        parts[root] = part
    return weighted(parts, weights, absolute=False)


def same_clock_z(level: np.ndarray, window: int, decision: np.ndarray) -> np.ndarray:
    """Z of a level against its own trailing mean and std at the same clock. Today is out."""
    finite = np.isfinite(level)
    clean = np.where(finite, level, 0.0)
    count = finite.astype(np.float64)
    cs = np.cumsum(clean, axis=0)
    cc = np.cumsum(count, axis=0)
    cq = np.cumsum(clean * clean, axis=0)
    n_days = level.shape[0]

    def previous(cum: np.ndarray) -> np.ndarray:
        out = np.full(cum.shape, np.nan)
        prior = np.vstack([np.zeros((1, cum.shape[1])), cum[:-1]])
        left = np.arange(n_days) - window
        base = np.zeros_like(cum)
        use = left > 0
        base[use] = cum[left[use] - 1]
        out[MIN_DAYS:] = (prior - base)[MIN_DAYS:]
        return out

    sum_w = previous(cs)
    cnt = previous(cc)
    sq = previous(cq)
    mean = np.full(level.shape, np.nan)
    std = np.full(level.shape, np.nan)
    ok = (cnt >= float(MIN_DAYS)) & np.isfinite(cnt) & np.isfinite(sum_w) & np.isfinite(sq)
    mean[ok] = sum_w[ok] / cnt[ok]
    var = np.full(level.shape, np.nan)
    var[ok] = (sq[ok] - (sum_w[ok] ** 2) / cnt[ok]) / (cnt[ok] - 1.0)
    good = np.isfinite(var) & (var > 1e-18)
    std[good] = np.sqrt(var[good])
    z = np.full(level.shape, np.nan)
    use = decision & np.isfinite(level) & np.isfinite(mean) & (std > 0.0)
    z[use] = (level[use] - mean[use]) / std[use]
    return z


def from_prev_settle(book: Book, weights: tuple[tuple[str, float], ...]) -> np.ndarray:
    """Structure yield bp from the previous session's 15:00 price of the same contract."""
    parts: dict[str, np.ndarray] = {}
    for root, _weight in weights:
        leg = book.legs[root]
        prev = np.full(len(book.days), np.nan)
        for i in range(1, len(book.days)):
            ident = int(leg.instrument_id[i])
            if ident < 0:
                continue
            for back in range(1, 6):
                price = leg.settle.get((book.days[i - back], ident))
                if price is not None and price > 0.0:
                    prev[i] = price
                    break
        mark = book.marks[root]
        part = np.full(mark.shape, np.nan)
        ok = (prev[:, None] > 0.0) & (mark > 0.0) & np.isfinite(mark)
        with np.errstate(divide="ignore", invalid="ignore"):
            raw = 1e4 * (mark / prev[:, None] - 1.0) / DURATION[root]
        part[ok] = raw[ok]
        parts[root] = part
    return weighted(parts, weights, absolute=False)


def forward_next(book: Book, weights: tuple[tuple[str, float], ...]) -> np.ndarray:
    """Yield bp from today's entry open to the next session's 15:00 price, same contract."""
    parts: dict[str, np.ndarray] = {}
    n_days = len(book.days)
    for root, _weight in weights:
        leg = book.legs[root]
        nxt = np.full(n_days, np.nan)
        for i in range(n_days - 1):
            ident = int(leg.instrument_id[i])
            if ident < 0:
                continue
            price = leg.settle.get((book.days[i + 1], ident))
            if price is not None and price > 0.0:
                nxt[i] = price
        entry = leg.open
        part = np.full(entry.shape, np.nan)
        ok = np.isfinite(nxt)[:, None] & (entry > 0.0) & np.isfinite(entry)
        with np.errstate(divide="ignore", invalid="ignore"):
            raw = 1e4 * (nxt[:, None] / entry - 1.0) / DURATION[root]
        part[ok] = raw[ok]
        parts[root] = part
    return weighted(parts, weights, absolute=False)


def rolling_beta(y: np.ndarray, x: np.ndarray, decision: np.ndarray) -> np.ndarray:
    """One-factor hedge ratio from the previous 20 days of 1-minute yield bp. Today is out.

    Ratios outside (-5, 5) are dropped: they are not a curve hedge.
    """
    both = decision & np.isfinite(y) & np.isfinite(x)
    yy = np.where(both, y, 0.0)
    xx = np.where(both, x, 0.0)
    count = both.sum(axis=1).astype(np.float64)
    sx = xx.sum(axis=1)
    sy = yy.sum(axis=1)
    sxy = (yy * xx).sum(axis=1)
    sxx = (xx * xx).sum(axis=1)
    has = (count > 0.0).astype(np.float64)
    n = _previous_window(count, STD_DAYS, MIN_DAYS)
    days = _previous_window(has, STD_DAYS, MIN_DAYS)
    sum_x = _previous_window(sx, STD_DAYS, MIN_DAYS)
    sum_y = _previous_window(sy, STD_DAYS, MIN_DAYS)
    num = n * _previous_window(sxy, STD_DAYS, MIN_DAYS) - sum_x * sum_y
    den = n * _previous_window(sxx, STD_DAYS, MIN_DAYS) - sum_x**2
    beta = np.full(y.shape[0], np.nan)
    ok = (days >= MIN_DAYS) & (den > 1e-8) & np.isfinite(num)
    beta[ok] = num[ok] / den[ok]
    return np.where(np.isfinite(beta) & (np.abs(beta) < 5.0), beta, np.nan)


def session_move(book: Book, weights: tuple[tuple[str, float], ...]) -> np.ndarray:
    """Structure yield bp from the 08:35 mark to the 15:00 mark, one number per day."""
    level = from_anchor(book, weights, K_OPEN)
    return level[:, K_1500]


def rv_high_flag(day_move: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Trailing 20-day vol above its trailing 252-day median. Both end yesterday."""
    scale = pd.Series(day_move).rolling(RV_DAYS, min_periods=MIN_DAYS).std(ddof=1).shift(1)
    median = scale.rolling(RV_MED, min_periods=60).median()
    known = (scale.notna() & median.notna()).to_numpy()
    high = known & (scale.to_numpy() > median.to_numpy())
    return high, known


def auction_flag(book: Book, weights: tuple[tuple[str, float], ...]) -> np.ndarray:
    """Days with an auction of any leg's original tenor, including TIPS, excluding floaters."""
    flag = np.zeros(len(book.days), dtype=bool)
    for root, _weight in weights:
        column = book.flags.get(f"auction_{TENOR[root]}")
        if column is not None:
            flag |= column
    return flag


def make_gate(
    book: Book,
    name: str | None,
    weights: tuple[tuple[str, float], ...],
    rv: tuple[np.ndarray, np.ndarray],
) -> np.ndarray | None:
    """A mask known at the decision. ``None`` leaves the pre-registered clocks unchanged."""
    if name is None:
        return None
    n_days = len(book.days)
    gate = np.ones((n_days, N_MIN), dtype=bool)
    high, known = rv
    if name == "morning":
        gate[:, :] = False
        gate[:, K_OPEN : minute_k(11, 0) + 1] = True
    elif name == "midday":
        gate[:, :] = False
        gate[:, minute_k(11, 0) : minute_k(13, 30) + 1] = True
    elif name == "afternoon":
        gate[:, :] = False
        gate[:, minute_k(13, 30) : K_LAST + 1] = True
    elif name == "close_only":
        gate[:, :] = False
        gate[:, K_LAST] = True
    elif name == "skip_fomc":
        gate[book.flags["fomc_scheduled"], :] = False
    elif name == "skip_release":
        gate[book.flags["release_0830"], :] = False
    elif name == "skip_auction":
        gate[auction_flag(book, weights), :] = False
    elif name == "skip_events":
        busy = (
            book.flags["fomc_scheduled"] | book.flags["release_0830"] | auction_flag(book, weights)
        )
        gate[busy, :] = False
    elif name == "high_rv":
        gate[~high, :] = False
    elif name == "low_rv":
        gate[high | ~known, :] = False
    else:
        msg = f"unknown filter {name}"
        raise ValueError(msg)
    return gate


HORIZONS: dict[str, tuple[int, int | None]] = {
    "15": (15, None),
    "30": (30, None),
    "60": (60, None),
    "120": (120, None),
    "to_1500": (60, K_1500),
    "next": (60, K_1500),
}


def all_weights() -> dict[str, tuple[tuple[str, float], ...]]:
    """Pre-registered structures plus the TN and UB variants used only in the search."""
    return {**FAMILY_WEIGHTS, **EXTRA_WEIGHTS}


def build_specs() -> list[dict[str, Any]]:
    """Exploratory grid, fixed before any of these variants is run. Every row is counted."""
    specs: list[dict[str, Any]] = []

    def add(name: str, **fields: Any) -> None:
        specs.append(
            {"name": name, "side": -1.0, "std": 20, "filt": None, "strength": False, **fields}
        )

    for thr, horizon, k_unit in (
        (1.0, "60", 3.0),
        (3.0, "60", 3.0),
        (2.0, "15", 3.0),
        (2.0, "30", 3.0),
        (2.0, "120", 3.0),
        (2.0, "to_1500", 3.0),
        (1.0, "to_1500", 3.0),
        (3.0, "to_1500", 3.0),
        (3.0, "120", 3.0),
        (1.0, "120", 3.0),
        (2.0, "60", 1.0),
        (2.0, "to_1500", 1.0),
        (3.0, "60", 1.0),
        (2.0, "to_1500", 10.0),
    ):
        add(
            f"2s10s|L60|h{horizon}|z{thr}|k{k_unit}",
            structure="2s10s",
            kind="move",
            L=60,
            h=horizon,
            thr=thr,
            k=k_unit,
        )
    for std in (60, 120):
        add(
            f"2s10s|L60|h60|z2|std{std}",
            structure="2s10s",
            kind="move",
            L=60,
            h="60",
            thr=2.0,
            k=3.0,
            std=std,
        )
    for lookback in (30, 90, 120):
        add(
            f"2s10s|L{lookback}|h60|z2",
            structure="2s10s",
            kind="move",
            L=lookback,
            h="60",
            thr=2.0,
            k=3.0,
        )
    for horizon in ("60", "to_1500"):
        add(
            f"2s10s|level20|h{horizon}|z2",
            structure="2s10s",
            kind="level",
            L=60,
            h=horizon,
            thr=2.0,
            k=3.0,
            std=20,
        )
        add(
            f"2s10s|level60|h{horizon}|z2",
            structure="2s10s",
            kind="level",
            L=60,
            h=horizon,
            thr=2.0,
            k=3.0,
            std=60,
        )
        add(
            f"2s10s|day|h{horizon}|z2",
            structure="2s10s",
            kind="day",
            L=60,
            h=horizon,
            thr=2.0,
            k=3.0,
        )
        add(
            f"2s10s|prev|h{horizon}|z2",
            structure="2s10s",
            kind="prev",
            L=60,
            h=horizon,
            thr=2.0,
            k=3.0,
        )
    add(
        "2s10s|strength|h60|z2|k3",
        structure="2s10s",
        kind="move",
        L=60,
        h="60",
        thr=2.0,
        k=3.0,
        strength=True,
    )
    add(
        "2s10s|strength|h60|z2|k1",
        structure="2s10s",
        kind="move",
        L=60,
        h="60",
        thr=2.0,
        k=1.0,
        strength=True,
    )
    for filt in (
        "morning",
        "midday",
        "afternoon",
        "skip_fomc",
        "skip_release",
        "skip_auction",
        "skip_events",
        "high_rv",
        "low_rv",
    ):
        add(
            f"2s10s|L60|h60|z2|{filt}",
            structure="2s10s",
            kind="move",
            L=60,
            h="60",
            thr=2.0,
            k=3.0,
            filt=filt,
        )
    for structure in EXTRA_WEIGHTS:
        for horizon in ("60", "to_1500"):
            add(
                f"{structure}|L60|h{horizon}|z2",
                structure=structure,
                kind="move",
                L=60,
                h=horizon,
                thr=2.0,
                k=3.0,
            )
    for structure in ("2s5s10s", "5s10s30s"):
        add(
            f"{structure}|L180|hto_1500|z3",
            structure=structure,
            kind="move",
            L=180,
            h="to_1500",
            thr=3.0,
            k=3.0,
        )
    for y_root, x_root in (("ZN", "ZT"), ("ZN", "ZF"), ("ZB", "ZN"), ("UB", "ZN")):
        for horizon in ("60", "to_1500"):
            add(
                f"hedge_{y_root}_{x_root}|h{horizon}|z2",
                structure="2s10s",
                kind="hedge",
                y=y_root,
                x=x_root,
                L=60,
                h=horizon,
                thr=2.0,
                k=3.0,
            )
    for structure, lookback in (("2s10s", 60), ("2s10s", 180), ("2s5s10s", 60)):
        add(
            f"{structure}|L{lookback}|hnext|z2",
            structure=structure,
            kind="move",
            L=lookback,
            h="next",
            thr=2.0,
            k=3.0,
        )
    add(
        "2s10s|L60|hnext|z2|1455",
        structure="2s10s",
        kind="move",
        L=60,
        h="next",
        thr=2.0,
        k=3.0,
        filt="close_only",
    )
    return specs


def _signal_z(
    book: Book,
    spec: dict[str, Any],
    weights: tuple[tuple[str, float], ...],
    cache: dict[Any, np.ndarray],
) -> np.ndarray:
    """Causal z for a non-hedge exploratory spec. Cached by structure, kind, L and std window."""
    key = (spec["structure"], spec["kind"], spec["L"], spec["std"])
    cached = cache.get(key)
    if cached is not None:
        return cached
    kind = str(spec["kind"])
    if kind == "move":
        signal = zscore(
            structure_move(book, weights, int(spec["L"])), book.decision, int(spec["std"])
        )
    elif kind == "day":
        signal = zscore(from_anchor(book, weights, K_OPEN), book.decision, int(spec["std"]))
    elif kind == "level":
        signal = same_clock_z(from_anchor(book, weights, K_OPEN), int(spec["std"]), book.decision)
    elif kind == "prev":
        signal = zscore(from_prev_settle(book, weights), book.decision, int(spec["std"]))
    else:
        msg = f"unknown kind {kind}"
        raise ValueError(msg)
    cache[key] = signal
    return signal


def _forward_for(
    book: Book,
    weights: tuple[tuple[str, float], ...],
    horizon: str,
    cache: dict[Any, np.ndarray],
    tag: str,
) -> tuple[np.ndarray, int, int | None]:
    """Forward structure yield bp and the hold used to stop a second entry."""
    hold, stop = HORIZONS[horizon]
    key = ("fwd", tag, horizon)
    cached = cache.get(key)
    if cached is None:
        cached = (
            forward_next(book, weights)
            if horizon == "next"
            else structure_forward(book, weights, hold, stop)
        )
        cache[key] = cached
    return cached, hold, stop


def _strength_inputs(
    z: np.ndarray,
    weights: tuple[tuple[str, float], ...],
    models: dict[str, DeskCost],
    k_unit: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Scale ``min(|z|/2, 1)`` and the quoted desk cost at that scaled size."""
    scale = np.minimum(np.abs(z) / 2.0, 1.0)
    scale = np.where(np.isfinite(z), scale, np.nan)
    bins = np.round(np.where(np.isfinite(scale), scale, -1.0) * 20.0) / 20.0
    cost = np.full(z.shape, np.nan)
    for bucket in np.unique(bins):
        level = float(bucket)
        if level <= 0.0:
            continue
        try:
            flat = desk_cost_bp(weights, models, k_unit * level)
        except ValueError:
            continue
        cost[np.isclose(bins, level)] = level * flat
    return scale, cost


def _hedge_inputs(
    book: Book, spec: dict[str, Any]
) -> tuple[
    np.ndarray, np.ndarray, np.ndarray, np.ndarray, tuple[tuple[str, float], ...], int, int | None
]:
    """Residual z, forward, stress and quoted cost for a one-factor regression hedge."""
    y_root = str(spec["y"])
    x_root = str(spec["x"])
    y_min = yield_move(book.marks[y_root], 1, DURATION[y_root])
    x_min = yield_move(book.marks[x_root], 1, DURATION[x_root])
    beta = rolling_beta(y_min, x_min, book.decision)
    resid = yield_move(book.marks[y_root], int(spec["L"]), DURATION[y_root]) - beta[
        :, None
    ] * yield_move(book.marks[x_root], int(spec["L"]), DURATION[x_root])
    signal = zscore(resid, book.decision, int(spec["std"]))
    hold, stop = HORIZONS[str(spec["h"])]
    if spec["h"] == "next":
        y_fwd = forward_next(book, ((y_root, 1.0),))
        x_fwd = forward_next(book, ((x_root, 1.0),))
    elif stop is None:
        y_fwd = forward_hold(
            book.legs[y_root].open, book.legs[y_root].close, hold, DURATION[y_root]
        )
        x_fwd = forward_hold(
            book.legs[x_root].open, book.legs[x_root].close, hold, DURATION[x_root]
        )
    else:
        y_fwd = forward_clock(
            book.legs[y_root].open, book.legs[y_root].close, stop, DURATION[y_root]
        )
        x_fwd = forward_clock(
            book.legs[x_root].open, book.legs[x_root].close, stop, DURATION[x_root]
        )
    fwd = y_fwd - beta[:, None] * x_fwd
    stress = book.stress[y_root] + np.abs(beta)[:, None] * book.stress[x_root]
    k_unit = float(spec["k"])
    cost = np.full(signal.shape, np.nan)
    for i, slope in enumerate(beta):
        if not math.isfinite(float(slope)):
            continue
        try:
            paid = book.models[y_root].round_trip_bp(k_unit) + abs(float(slope)) * book.models[
                x_root
            ].round_trip_bp(abs(float(slope)) * k_unit)
        except ValueError:
            continue
        cost[i, :] = paid
    return signal, fwd, stress, cost, ((y_root, 1.0), (x_root, -1.0)), hold, stop


def evaluate_spec(
    book: Book, spec: dict[str, Any], cache: dict[Any, Any], *, conc: bool
) -> tuple[dict[str, Any], Sim | None]:
    """One exploratory variant. An infeasible size is counted and not selected."""
    weights = all_weights()[str(spec["structure"])]
    if spec["kind"] == "hedge":
        weights = ((str(spec["y"]), 1.0), (str(spec["x"]), -1.0))
    try:
        if spec["kind"] != "hedge" and not spec["strength"]:
            desk_cost_bp(weights, book.models, float(spec["k"]))
    except ValueError:
        return {"name": spec["name"], "spec": spec, "infeasible": True}, None
    if spec["kind"] == "hedge":
        signal, fwd, stress, cost, weights, hold, stop = _hedge_inputs(book, spec)
        result, sim = run_rule(
            book,
            weights,
            signal,
            fwd,
            float(spec["thr"]),
            float(spec["side"]),
            hold,
            stop,
            float(spec["k"]),
            conc,
            cost_grid=cost,
            stress_grid=stress,
        )
    else:
        signal = _signal_z(book, spec, weights, cache)
        fwd, hold, stop = _forward_for(book, weights, str(spec["h"]), cache, str(spec["structure"]))
        rv_key = ("rv", spec["structure"])
        if rv_key not in cache:
            cache[rv_key] = rv_high_flag(session_move(book, weights))
        gate = make_gate(book, spec["filt"], weights, cache[rv_key])
        scale = None
        cost_grid = None
        if spec["strength"]:
            scale, cost_grid = _strength_inputs(signal, weights, book.models, float(spec["k"]))
        result, sim = run_rule(
            book,
            weights,
            signal,
            fwd,
            float(spec["thr"]),
            float(spec["side"]),
            hold,
            stop,
            float(spec["k"]),
            conc,
            gate=gate,
            cost_grid=cost_grid,
            scale=scale,
        )
    elig = eligible_days(weights, book.legs)
    sharpe, skew, kurt, n_obs = _dev_moments(sim, elig, book.windows)
    dev = result["development"]["desk"]
    val = result["validation"]["desk"]
    row: dict[str, Any] = {
        "name": spec["name"],
        "spec": spec,
        "infeasible": False,
        "sr_per_day": sharpe,
        "skew": skew,
        "kurtosis_pearson": kurt,
        "n_obs": n_obs,
        "development": result["development"] if conc else _headline(dev),
        "validation": result["validation"] if conc else _headline(val),
        "stress_development_daily_net_bp": result["development"]["stress"]["daily_net_bp"],
        "stress_development_nw_t": result["development"]["stress"]["nw_t"],
        "stress_development_sharpe": result["development"]["stress"]["sharpe_annual"],
        "stress_validation_daily_net_bp": result["validation"]["stress"]["daily_net_bp"],
        "stress_validation_nw_t": result["validation"]["stress"]["nw_t"],
        "stress_validation_sharpe": result["validation"]["stress"]["sharpe_annual"],
    }
    return row, sim


def _finite(value: object) -> float:
    """A float, or a sentinel that sorts last, when the moment is missing."""
    if isinstance(value, bool) or not isinstance(value, int | float | np.floating):
        return -1.0e9
    number = float(value)
    return number if math.isfinite(number) else -1.0e9


def attach_holm(cells: list[dict[str, Any]], contrasts: list[dict[str, Any]]) -> None:
    """Holm across the 252 one-sided strategy cells and the two-sided contrasts."""

    def _p(value: object) -> float:
        if isinstance(value, bool) or not isinstance(value, int | float | np.floating):
            return 1.0
        number = float(value)
        return number if math.isfinite(number) else 1.0

    raw = [_p(cell["p_one_sided"]) for cell in cells] + [
        _p(row["p_two_sided"]) for row in contrasts
    ]
    adjusted = holm_adjust(np.asarray(raw, dtype=np.float64))
    for i, cell in enumerate(cells):
        cell["holm_p"] = float(adjusted[i])
    offset = len(cells)
    for j, row in enumerate(contrasts):
        row["holm_p"] = float(adjusted[offset + j])


def family_dsr(cells: list[dict[str, Any]]) -> dict[str, Any]:
    """Deflated Sharpe of the best development per-day Sharpe in the 252-cell family."""
    scores = np.array([_finite(cell["sr_per_day"]) for cell in cells], dtype=np.float64)
    usable = np.array([math.isfinite(float(cell["sr_per_day"])) for cell in cells])
    variance = float(np.var(scores[usable], ddof=1)) if int(usable.sum()) > 1 else math.nan
    best = max(cells, key=lambda cell: _finite(cell["sr_per_day"]))
    return {
        "selected": best["name"],
        "deflated_sharpe": deflated_sharpe(
            float(best["sr_per_day"]) if math.isfinite(float(best["sr_per_day"])) else math.nan,
            int(best["n_obs"]),
            len(cells),
            float(best["skew"]) if math.isfinite(float(best["skew"])) else math.nan,
            float(best["kurtosis_pearson"])
            if math.isfinite(float(best["kurtosis_pearson"]))
            else math.nan,
            variance,
        ),
    }


def desk_sizes(book: Book, item: dict[str, Any]) -> dict[str, Any]:
    """Sharpe at USD 1k-10k per leg, and the size that maximises development USD per trade.

    Sizes outside the fitted cost range are omitted. Cost parameters are not returned.
    """
    weights = item["weights"]
    gross = item["gross"]
    count = item["count"]
    elig = item["elig"]
    sizes: list[dict[str, Any]] = []
    for k_unit in range(1, 11):
        try:
            cost = desk_cost_bp(weights, book.models, float(k_unit))
        except ValueError:
            continue
        block: dict[str, Any] = {"k_dv01": k_unit}
        for name, window in (("development", 0), ("validation", 1)):
            mask = elig & (book.windows == window)
            net = gross[mask] - count[mask] * cost
            mean = float(net.mean()) if net.size else math.nan
            block[name] = {
                "sharpe_annual": annual_sharpe(net),
                "daily_net_bp": mean,
                "usd_per_day": mean * 1000.0 * k_unit if math.isfinite(mean) else math.nan,
                "nw_t": nw_t(net),
            }
        sizes.append(block)
    best_k: float | None = None
    best_usd: float | None = None
    mean_g = item["mean_gross_per_trade_bp"]
    if isinstance(mean_g, int | float) and math.isfinite(float(mean_g)):
        for step in np.arange(1.0, 10.0 + 1e-9, 0.25):
            try:
                cost = desk_cost_bp(weights, book.models, float(step))
            except ValueError:
                continue
            usd = 1000.0 * float(step) * (float(mean_g) - cost)
            if best_usd is None or usd > best_usd:
                best_k = float(step)
                best_usd = float(usd)
    return {
        "name": item["name"],
        "sizes_1k_to_10k": sizes,
        "max_pnl_k_dv01": best_k,
        "max_pnl_usd_per_trade": best_usd,
    }


def plot_h1(days: np.ndarray, net: np.ndarray, path: Path) -> None:
    """Cumulative H1 desk-cost P&L in USD at USD 3k per leg. The line marks 2019."""
    os.environ["MPLCONFIGDIR"] = str(HERE / "_mplconfig")
    (HERE / "_mplconfig").mkdir(parents=True, exist_ok=True)
    import matplotlib  # noqa: PLC0415

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    usd = np.cumsum(net * 1000.0 * K_UNIT)
    fig, ax = plt.subplots(figsize=(8.0, 4.4))
    ax.plot(pd.to_datetime(list(days)), usd, color="#1f4e79", lw=1.2)
    ax.axvline(pd.Timestamp("2019-01-01"), color="#888888", ls="--", lw=1.0)
    ax.axhline(0.0, color="#bbbbbb", lw=0.8)
    ax.set_title("H1 2s10s fade, desk cost, USD 3k DV01 per leg")
    ax.set_ylabel("Cumulative net P&L (USD)")
    ax.set_xlabel("Trading day")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _h1_rule(book: Book, fwd: np.ndarray, z: np.ndarray, conc: bool) -> tuple[dict[str, Any], Sim]:
    """The pre-registered 2s10s fade."""
    return run_rule(book, FAMILY_WEIGHTS["2s10s"], z, fwd, 2.0, -1.0, 60, None, K_UNIT, conc)


def main() -> None:  # noqa: PLR0915
    """H1, the 257-test family, the exploratory search, and the delivered files."""
    book = prepare()
    assert_causal(book.legs["ZN"].close, book.decision)
    print("causal pass", book.info["n_trading_days"], "days", flush=True)
    weights = FAMILY_WEIGHTS["2s10s"]
    signal = zscore(structure_move(book, weights, 60), book.decision, STD_DAYS)
    fwd = structure_forward(book, weights, 60, None)
    h1, h1_sim = _h1_rule(book, fwd, signal, True)
    print("H1 dev", _brief(h1["development"]), flush=True)
    print("H1 val", _brief(h1["validation"]), flush=True)
    placebo, _placebo_sim = _h1_rule(book, fwd, shift_signal(signal, book.decision), True)
    print("placebo dev", _brief(placebo["development"]), flush=True)
    saved_marks = book.marks
    book.marks = {root: mark_from_close(leg.close, 0) for root, leg in book.legs.items()}
    exact_z = zscore(structure_move(book, weights, 60), book.decision, STD_DAYS)
    exact_fwd = structure_forward(book, weights, 60, None)
    exact, _exact_sim = _h1_rule(book, exact_fwd, exact_z, False)
    book.marks = saved_marks
    strict_fwd = structure_forward(book, weights, 60, None, strict=True)
    strict, _strict_sim = _h1_rule(book, strict_fwd, signal, False)
    degraded = load_degraded()
    bad = np.array([day in degraded for day in book.days])
    elig = eligible_days(weights, book.legs)
    sensitivities = {
        "exact_minute_mark": {
            "development": exact["development"]["desk"],
            "validation": exact["validation"]["desk"],
            "stress_development_daily_net_bp": exact["development"]["stress"]["daily_net_bp"],
            "stress_validation_daily_net_bp": exact["validation"]["stress"]["daily_net_bp"],
        },
        "strict_exit_open": {
            "development": strict["development"]["desk"],
            "validation": strict["validation"]["desk"],
            "stress_development_daily_net_bp": strict["development"]["stress"]["daily_net_bp"],
            "stress_validation_daily_net_bp": strict["validation"]["stress"]["daily_net_bp"],
        },
        "n_degraded_days_in_sample": int(bad.sum()),
        "drop_degraded": {},
        "mdp2": {},
    }
    for name, window in (("development", 0), ("validation", 1)):
        mask = elig & (book.windows == window) & ~bad
        sensitivities["drop_degraded"][name] = pack_slice(h1_sim, mask, book.day_arr, stress=False)
    early = np.array([day <= MDP2_END for day in book.days])
    dev = elig & (book.windows == 0)
    sensitivities["mdp2"]["through_2015_11_19"] = pack_slice(
        h1_sim, dev & early, book.day_arr, stress=False
    )
    sensitivities["mdp2"]["after_2015_11_19"] = pack_slice(
        h1_sim, dev & ~early, book.day_arr, stress=False
    )
    day_rv = rv_high_flag(session_move(book, weights))
    dev_net = h1_sim.daily_net[book.windows == 0]
    contrast_specs = (
        ("auction_2y_or_10y", auction_flag(book, weights)),
        ("release_0830", book.flags["release_0830"]),
        ("fomc_realized", book.flags["fomc_realized"]),
        ("month_end", book.flags["month_end"]),
        ("rv_above_median", day_rv[0]),
    )
    contrasts = []
    for name, flag in contrast_specs:
        row = hac_contrast(dev_net, flag[book.windows == 0])
        row["name"] = name
        contrasts.append(row)
    cells, positive = run_family(book)
    attach_holm(cells, contrasts)
    print("family done", len(cells), "positive both windows", len(positive), flush=True)
    specs = build_specs()
    cache: dict[Any, Any] = {}
    explored: list[dict[str, Any]] = []
    for spec in specs:
        row, sim = evaluate_spec(book, spec, cache, conc=False)
        explored.append(row)
        if sim is None or spec["kind"] == "hedge" or spec["strength"]:
            continue
        dev_mean = _finite(row["development"]["daily_net_bp"])
        val_mean = _finite(row["validation"]["daily_net_bp"])
        if dev_mean > 0.0 and val_mean > 0.0:
            held = all_weights()[str(spec["structure"])]
            positive.append(
                {
                    "name": spec["name"],
                    "weights": held,
                    "gross": sim.daily_gross.copy(),
                    "count": sim.count.copy(),
                    "elig": eligible_days(held, book.legs).copy(),
                    "mean_gross_per_trade_bp": row["development"]["mean_gross_per_trade_bp"],
                }
            )
    print("explored", len(explored), flush=True)
    ranked = sorted(
        explored,
        key=lambda row: _finite(row.get("development", {}).get("sharpe_annual")),
        reverse=True,
    )
    eligible_best = [
        row
        for row in ranked
        if not row.get("infeasible") and int(row["development"]["n_trades"]) >= 200
    ]
    chosen = eligible_best[0] if eligible_best else (ranked[0] if ranked else None)
    best_full = None
    if chosen is not None and not chosen.get("infeasible"):
        match = next(spec for spec in specs if spec["name"] == chosen["name"])
        best_full, _best_sim = evaluate_spec(book, match, cache, conc=True)
    exp_scores = np.array(
        [_finite(row.get("sr_per_day")) for row in explored if not row.get("infeasible")]
    )
    exp_var = (
        float(np.var(exp_scores[np.isfinite(exp_scores)], ddof=1))
        if np.isfinite(exp_scores).sum() > 1
        else math.nan
    )
    family_scores = np.array(
        [float(cell["sr_per_day"]) for cell in cells if math.isfinite(float(cell["sr_per_day"]))]
    )
    both_scores = np.concatenate([family_scores, exp_scores[np.isfinite(exp_scores)]])
    both_var = float(np.var(both_scores, ddof=1)) if both_scores.size > 1 else math.nan
    best_dsr = None
    if best_full is not None:
        best_dsr = {
            "search_only": deflated_sharpe(
                float(best_full["sr_per_day"]),
                int(best_full["n_obs"]),
                len(explored),
                float(best_full["skew"]),
                float(best_full["kurtosis_pearson"]),
                exp_var,
            ),
            "family_plus_search": deflated_sharpe(
                float(best_full["sr_per_day"]),
                int(best_full["n_obs"]),
                len(cells) + len(explored),
                float(best_full["skew"]),
                float(best_full["kurtosis_pearson"]),
                both_var,
            ),
        }
    dev_desk = h1["development"]["desk"]
    val_desk = h1["validation"]["desk"]
    verdict = kill_verdict(
        float(dev_desk["daily_net_bp"]), float(dev_desk["nw_t"]), float(val_desk["daily_net_bp"])
    )
    figure = HERE / "h1_cumulative_net.png"
    plot_h1(book.day_arr, h1_sim.daily_net, figure)
    payload = {
        "signal": "CRV-1",
        "researcher": "grok",
        "causal_self_check": "pass",
        "data": book.info,
        "h1": {
            "spec": {
                "structure": "2s10s",
                "L": 60,
                "h": 60,
                "threshold": 2.0,
                "direction": "fade",
                "k_dv01": K_UNIT,
            },
            "development": h1["development"],
            "validation": h1["validation"],
            "placebo": placebo,
            "sensitivities": sensitivities,
            "kill": verdict,
        },
        "conditioners": contrasts,
        "family": {
            "n_cells": len(cells),
            "n_tests": len(cells) + len(contrasts),
            "cells": cells,
            "deflated_sharpe": family_dsr(cells),
        },
        "desk_view": [desk_sizes(book, item) for item in positive],
        "exploratory": {
            "label": "EXPLORATORY",
            "n_variants_evaluated": len(explored),
            "selection": (
                "highest development annual Sharpe among variants "
                "with at least 200 development trades"
            ),
            "best": best_full,
            "top": [
                {
                    "name": row["name"],
                    "development_sharpe": row.get("development", {}).get("sharpe_annual"),
                    "development_nw_t": row.get("development", {}).get("nw_t"),
                    "development_daily_net_bp": row.get("development", {}).get("daily_net_bp"),
                    "development_n_trades": row.get("development", {}).get("n_trades"),
                    "validation_sharpe": row.get("validation", {}).get("sharpe_annual"),
                    "validation_daily_net_bp": row.get("validation", {}).get("daily_net_bp"),
                    "validation_nw_t": row.get("validation", {}).get("nw_t"),
                    "stress_development_daily_net_bp": row.get("stress_development_daily_net_bp"),
                    "stress_validation_daily_net_bp": row.get("stress_validation_daily_net_bp"),
                }
                for row in ranked[:8]
            ],
            "variants": explored,
            "deflated_sharpe": best_dsr,
        },
    }
    (HERE / "results.json").write_text(json.dumps(jsonable(payload), indent=2) + "\n")
    print("wrote", HERE / "results.json", "kill", verdict["decision"], flush=True)


CRV1B_SPEC: dict[str, Any] = {
    "name": "CRV-1b",
    "idea": (
        "Fade a large, slow, DV01-neutral dislocation, and skip days with a scheduled "
        "FOMC statement, an 08:30 release, or an auction of a leg's tenor. Unit size is "
        "USD 1k DV01, with one fly also at USD 3k. Holds are 60 minutes, the same-day "
        "15:00 open, or the next session's 15:00. One row is the round-1 2s10s |z|>=3 "
        "cell with no day filter, so the filter is not free."
    ),
    "direction": "fade",
    "c1": (
        "No new entry from 13:59 through 14:30 on a scheduled FOMC day. The trailing "
        "z scale and the PCA window use only decision clocks, so those minutes are "
        "out of the scale as well as out of the entries."
    ),
    "c2": (
        "The fill is the open of the decision minute. A variant with entry_delay_min 1 "
        "fills one minute later and keeps the sign from the decision. The chosen row "
        "is also reported at the other delay. That row is a bounce check."
    ),
    "c3": "Every row is at the desk cost, each leg at its own DV01, and at one tick.",
    "c4": (
        "Holm is one-sided across the 20 variants. Deflated Sharpe uses their "
        "per-day Sharpe cross-section and, separately, the full searched count."
    ),
    "selection": (
        "Highest development Newey-West t of daily desk-net P&L among rows with at "
        "least 100 development trades. Ties break to the higher development Sharpe, "
        "then to the earlier declaration index. Validation is not an input."
    ),
    "min_development_trades": 100,
    "gate": "development daily-net Newey-West t >= 2.5 and validation daily net > 0",
}


def _crv1b_spec(row: tuple[Any, ...], index: int) -> dict[str, Any]:
    """One declared variant. Hedge and PCA fields are fixed by the structure name."""
    name, structure, kind, lookback, horizon, thr, k_unit, delay, filt, close_only = row
    label = filt if isinstance(filt, str) else "none"
    spec: dict[str, Any] = {
        "id": name,
        "index": index,
        "name": (f"{name}|{structure}|L{lookback}|h{horizon}|z{thr}|k{k_unit}|d{delay}|{label}"),
        "structure": structure,
        "kind": kind,
        "L": int(lookback),
        "h": str(horizon),
        "thr": float(thr),
        "k": float(k_unit),
        "delay": int(delay),
        "filt": filt,
        "close_only": bool(close_only),
        "side": -1.0,
        "std": STD_DAYS,
        "direction": "fade",
        "y": "ZN" if kind == "hedge" else None,
        "x": "ZT" if kind == "hedge" else None,
        "component": 1 if structure == "pca_curve" else 0,
    }
    if bool(close_only):
        spec["name"] = str(spec["name"]) + "|close"
    return spec


def _declared_row(spec: dict[str, Any]) -> dict[str, Any]:
    """The variant list as it is written before any P&L."""
    return {
        "id": spec["id"],
        "name": spec["name"],
        "structure": spec["structure"],
        "kind": spec["kind"],
        "L": spec["L"],
        "h": spec["h"],
        "threshold": spec["thr"],
        "direction": "fade",
        "k_dv01": spec["k"],
        "entry_delay_min": spec["delay"],
        "filter": spec["filt"],
        "close_only": spec["close_only"],
    }


def crv1b_catalog() -> list[dict[str, Any]]:
    """Twenty CRV-1b variants in tie-break order. Fixed before any of them is run."""
    rows: tuple[tuple[Any, ...], ...] = (
        ("v01", "2s10s", "move", 60, "60", 3.0, 1.0, 0, None, False),
        ("v02", "2s10s", "move", 60, "60", 3.0, 1.0, 0, "skip_events", False),
        ("v03", "2s10s", "move", 60, "60", 3.0, 1.0, 1, "skip_events", False),
        ("v04", "2s10s", "move", 180, "to_1500", 2.5, 1.0, 0, "skip_events", False),
        ("v05", "2s10s", "move", 180, "to_1500", 2.5, 1.0, 1, "skip_events", False),
        ("v06", "2s5s", "move", 180, "60", 2.5, 1.0, 0, "skip_events", False),
        ("v07", "2s5s", "move", 180, "60", 2.5, 1.0, 1, "skip_events", False),
        ("v08", "2s5s", "move", 180, "to_1500", 2.5, 1.0, 0, "skip_events", False),
        ("v09", "5s30s", "move", 180, "60", 2.5, 1.0, 0, "skip_events", False),
        ("v10", "5s30s", "move", 180, "to_1500", 2.5, 1.0, 0, "skip_events", False),
        ("v11", "5s30s", "move", 180, "to_1500", 2.5, 1.0, 1, "skip_events", False),
        ("v12", "2s5s10s", "move", 180, "to_1500", 2.5, 1.0, 0, "skip_events", False),
        ("v13", "2s5s10s", "move", 180, "to_1500", 2.5, 1.0, 1, "skip_events", False),
        ("v14", "2s5s10s", "move", 180, "to_1500", 3.0, 1.0, 0, "skip_events", False),
        ("v15", "5s10s30s", "move", 180, "to_1500", 2.5, 1.0, 0, "skip_events", False),
        ("v16", "2s5s10s", "move", 180, "to_1500", 2.5, 3.0, 0, "skip_events", False),
        ("v17", "2s10s", "move", 180, "next", 2.5, 1.0, 0, "skip_events", True),
        ("v18", "hedge_ZN_ZT", "hedge", 180, "to_1500", 2.5, 1.0, 0, "skip_events", False),
        ("v19", "pca_curve", "pca", 180, "to_1500", 2.5, 1.0, 0, "skip_events", False),
        ("v20", "pca_curvature", "pca", 180, "to_1500", 2.5, 1.0, 0, "skip_events", False),
    )
    if len(rows) != 20:
        msg = "CRV-1b declares 20 variants"
        raise AssertionError(msg)
    specs: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(rows):
        spec = _crv1b_spec(row, index)
        if spec["id"] in seen:
            msg = f"duplicate variant {spec['id']}"
            raise AssertionError(msg)
        seen.add(str(spec["id"]))
        specs.append(spec)
    return specs


def _pca_loadings(moves: list[np.ndarray], decision: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Causal correlation-PCA weights for ZT, ZF, ZN. Today is not in the window.

    The first array is the smallest component (curvature). The second is the middle
    component (curve). Each row has L1 norm 2, in yield-bp weights. A short window
    stays missing.
    """
    finite = decision.copy()
    for move in moves:
        finite &= np.isfinite(move)
    count = finite.sum(axis=1).astype(np.float64)
    sums = [np.where(finite, move, 0.0).sum(axis=1) for move in moves]
    prods = [
        [np.where(finite, moves[i] * moves[j], 0.0).sum(axis=1) for j in range(3)] for i in range(3)
    ]
    total_n = _previous_window(count, STD_DAYS, MIN_DAYS)
    total_s = [_previous_window(item, STD_DAYS, MIN_DAYS) for item in sums]
    total_p = [
        [_previous_window(prods[i][j], STD_DAYS, MIN_DAYS) for j in range(3)] for i in range(3)
    ]
    days = _previous_window((count > 0.0).astype(np.float64), STD_DAYS, MIN_DAYS)
    curve = np.full((moves[0].shape[0], 3), np.nan)
    fly = np.full_like(curve, np.nan)
    for day in range(moves[0].shape[0]):
        if not (np.isfinite(days[day]) and days[day] >= MIN_DAYS and total_n[day] >= 2.0):
            continue
        width = float(total_n[day])
        cov = np.empty((3, 3))
        for i in range(3):
            for j in range(3):
                cov[i, j] = (total_p[i][j][day] - total_s[i][day] * total_s[j][day] / width) / (
                    width - 1.0
                )
        scale = np.sqrt(np.diag(cov))
        if not np.isfinite(scale).all() or float(scale.min()) <= 1e-8:
            continue
        corr = (cov / scale[:, None]) / scale[None, :]
        corr = 0.5 * (corr + corr.T)
        values, vectors = np.linalg.eigh(corr)
        if not np.isfinite(values).all():
            continue
        fly[day] = _orient_loading(vectors[:, 0] / scale, belly=True)
        curve[day] = _orient_loading(vectors[:, 1] / scale, belly=False)
    return fly, curve


def _combine(weights: np.ndarray, parts: list[np.ndarray]) -> np.ndarray:
    """Weighted sum of leg arrays. A day with a missing weight is missing."""
    acc = np.zeros(parts[0].shape, dtype=np.float64)
    ok = np.isfinite(weights).all(axis=1)
    for index, part in enumerate(parts):
        acc = acc + np.where(ok[:, None], weights[:, index : index + 1], np.nan) * part
    acc[~ok] = np.nan
    return acc


def _sized_cost(
    book: Book, weights: np.ndarray, roots: tuple[str, ...], k_unit: float
) -> np.ndarray:
    """Desk round-trip in yield bp. A size outside the fit leaves that day missing."""
    out = np.full((weights.shape[0], N_MIN), np.nan)
    for day, row in enumerate(weights):
        if not np.isfinite(row).all():
            continue
        total = 0.0
        try:
            for index, root in enumerate(roots):
                size = abs(float(row[index])) * k_unit
                total += abs(float(row[index])) * book.models[root].round_trip_bp(size)
        except ValueError:
            continue
        out[day, :] = total
    return out


def _pca_pack(
    book: Book, spec: dict[str, Any], loadings: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, tuple[tuple[str, float], ...]]:
    """Signal, forward, stress and cost for one PCA component. Weights are causal."""
    roots = ("ZT", "ZF", "ZN")
    held = tuple((root, 1.0) for root in roots)
    lookback = int(spec["L"])
    moves = [yield_move(book.marks[root], lookback, DURATION[root]) for root in roots]
    signal = zscore(_combine(loadings, moves), book.decision, int(spec["std"]))
    hold, stop = HORIZONS[str(spec["h"])]
    forwards: list[np.ndarray] = []
    stress = np.zeros(book.legs["ZN"].open.shape, dtype=np.float64)
    for index, root in enumerate(roots):
        leg = book.legs[root]
        if stop is None:
            forwards.append(forward_hold(leg.open, leg.close, hold, DURATION[root]))
        else:
            forwards.append(forward_clock(leg.open, leg.close, stop, DURATION[root]))
        column = np.abs(loadings[:, index : index + 1])
        stress = stress + column * book.stress[root]
    missing = ~np.isfinite(loadings).all(axis=1)
    stress[missing] = np.nan
    fwd = _combine(loadings, forwards)
    cost = _sized_cost(book, loadings, roots, float(spec["k"]))
    return signal, fwd, stress, cost, held


def _orient_loading(raw: np.ndarray, *, belly: bool) -> np.ndarray:
    """L1-norm 2. Curvature is positive on the belly. The curve is positive on ZN vs ZT."""
    loading = np.asarray(raw, dtype=np.float64).copy()
    if belly and loading[1] < 0.0:
        loading = -loading
    if not belly and (loading[2] - loading[0]) < 0.0:
        loading = -loading
    denom = float(np.abs(loading).sum())
    if denom <= 0.0 or not np.isfinite(denom):
        return np.full(3, np.nan)
    return loading * (2.0 / denom)


def _assert_pca_causal(moves: list[np.ndarray], decision: np.ndarray, curve: np.ndarray) -> None:
    """A corrupted day may change later weights and must not change that day's weight."""
    day = 120
    corrupted = [item.copy() for item in moves]
    corrupted[0][day, :] = 25.0
    _fly2, curve2 = _pca_loadings(corrupted, decision)
    if not np.allclose(curve[day], curve2[day], equal_nan=True):
        msg = "PCA weight at t uses the move at t"
        raise AssertionError(msg)
    if not np.isfinite(curve[day + 1]).all():
        msg = "PCA weight missing where a window exists"
        raise AssertionError(msg)
    if np.allclose(curve[day + 1], curve2[day + 1], equal_nan=True):
        msg = "PCA weight ignored a completed day"
        raise AssertionError(msg)


def _crv_gate(
    book: Book, spec: dict[str, Any], weights: tuple[tuple[str, float], ...]
) -> np.ndarray | None:
    """Day filter known before the session, optionally restricted to the 14:55 clock."""
    filt = spec["filt"]
    close_only = bool(spec["close_only"])
    if filt is None and not close_only:
        return None
    blank = np.zeros(len(book.days), dtype=bool)
    if filt is None:
        gate = np.ones((len(book.days), N_MIN), dtype=bool)
    else:
        made = make_gate(book, str(filt), weights, (blank, blank))
        gate = np.ones((len(book.days), N_MIN), dtype=bool) if made is None else made
    if close_only:
        column = gate[:, K_LAST].copy()
        gate = np.zeros_like(gate)
        gate[:, K_LAST] = column
    return gate


def _crv_inputs(
    book: Book,
    spec: dict[str, Any],
    cache: dict[Any, Any],
    fly: np.ndarray,
    curve: np.ndarray,
) -> tuple[Any, ...]:
    """Signal, forward, stress grid, cost grid, weights, hold and stop."""
    kind = str(spec["kind"])
    if kind == "pca":
        loadings = curve if spec["structure"] == "pca_curve" else fly
        signal, fwd, stress, cost, weights = _pca_pack(book, spec, loadings)
        hold, stop = HORIZONS[str(spec["h"])]
        return signal, fwd, stress, cost, weights, hold, stop
    if kind == "hedge":
        return _hedge_inputs(book, spec)
    weights = all_weights()[str(spec["structure"])]
    signal = _signal_z(book, spec, weights, cache)
    fwd, hold, stop = _forward_for(book, weights, str(spec["h"]), cache, str(spec["structure"]))
    return signal, fwd, None, None, weights, hold, stop


def _short_window(block: dict[str, Any]) -> dict[str, Any]:
    """The round-2 headline. Yield bp is per declared unit of DV01."""
    desk = block["desk"]
    stress = block["stress"]
    return {
        "n_days": desk["n_days"],
        "n_trades": desk["n_trades"],
        "trades_per_day": desk["trades_per_day"],
        "mean_net_per_trade_bp": desk["mean_net_per_trade_bp"],
        "daily_net_bp": desk["daily_net_bp"],
        "nw_t": desk["nw_t"],
        "sharpe_annual": desk["sharpe_annual"],
        "usd_per_day": desk["usd_per_day"],
        "stress_daily_net_bp": stress["daily_net_bp"],
    }


def _empty_window() -> dict[str, Any]:
    """A variant the cost model refused. It stays in the trial count."""
    return {
        "n_days": 0,
        "n_trades": 0,
        "trades_per_day": None,
        "mean_net_per_trade_bp": None,
        "daily_net_bp": None,
        "nw_t": None,
        "sharpe_annual": None,
        "usd_per_day": None,
        "stress_daily_net_bp": None,
    }


def _eligibility(spec: dict[str, Any]) -> tuple[tuple[str, float], ...]:
    """Legs that must have a contract. PCA and hedge sizes live in the cost grid."""
    if spec["kind"] == "hedge":
        return ((str(spec["y"]), 1.0), (str(spec["x"]), -1.0))
    if spec["kind"] == "pca":
        return (("ZT", 1.0), ("ZF", 1.0), ("ZN", 1.0))
    return all_weights()[str(spec["structure"])]


def _refused(spec: dict[str, Any]) -> dict[str, Any]:
    """A flat size outside the fitted cost range. Counted, never selected."""
    return {
        "id": spec["id"],
        "name": spec["name"],
        "index": spec["index"],
        "spec": spec,
        "infeasible": True,
        "sr_per_day": None,
        "skew": None,
        "kurtosis_pearson": None,
        "n_obs": 0,
        "p_one_sided": 1.0,
        "development": _empty_window(),
        "validation": _empty_window(),
        "daily_gross_development_bp": None,
        "daily_gross_validation_bp": None,
        "stress_development_nw_t": None,
        "stress_validation_nw_t": None,
    }


def _run_crv1b(
    book: Book,
    spec: dict[str, Any],
    cache: dict[Any, Any],
    fly: np.ndarray,
    curve: np.ndarray,
    *,
    conc: bool,
) -> dict[str, Any]:
    """One declared variant. An infeasible flat size is counted and not selected."""
    weights = _eligibility(spec)
    if spec["kind"] == "move":
        try:
            desk_cost_bp(weights, book.models, float(spec["k"]))
        except ValueError:
            return _refused(spec)
    signal, fwd, stress, cost, weights, hold, stop = _crv_inputs(book, spec, cache, fly, curve)
    result, sim = run_rule(
        book,
        weights,
        signal,
        fwd,
        float(spec["thr"]),
        float(spec["side"]),
        int(hold),
        None if stop is None else int(stop),
        float(spec["k"]),
        conc,
        gate=_crv_gate(book, spec, weights),
        cost_grid=cost,
        stress_grid=stress,
        entry_delay=int(spec["delay"]),
    )
    elig = eligible_days(weights, book.legs)
    sharpe, skew, kurt, n_obs = _dev_moments(sim, elig, book.windows)
    dev = result["development"]
    val = result["validation"]
    t_stat = dev["desk"]["nw_t"]
    row: dict[str, Any] = {
        "id": spec["id"],
        "name": spec["name"],
        "index": spec["index"],
        "spec": spec,
        "infeasible": False,
        "sr_per_day": sharpe,
        "skew": skew,
        "kurtosis_pearson": kurt,
        "n_obs": n_obs,
        "p_one_sided": one_sided_p(float(t_stat)) if math.isfinite(float(t_stat)) else 1.0,
        "development": _short_window(dev),
        "validation": _short_window(val),
        "daily_gross_development_bp": dev["desk"]["daily_gross_bp"],
        "daily_gross_validation_bp": val["desk"]["daily_gross_bp"],
        "stress_development_nw_t": dev["stress"]["nw_t"],
        "stress_validation_nw_t": val["stress"]["nw_t"],
    }
    if conc:
        row["concentration"] = {
            "development": dev["desk"].get("concentration"),
            "validation": val["desk"].get("concentration"),
        }
    return row


def _attach_holm_rows(rows: list[dict[str, Any]]) -> None:
    """One-sided Holm across the declared CRV-1b variants."""
    raw = np.array([float(row["p_one_sided"]) for row in rows], dtype=np.float64)
    adjusted = holm_adjust(raw)
    for row, value in zip(rows, adjusted, strict=True):
        row["holm_p"] = float(value)


def _choose_crv1b(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Highest development t with enough trades. Validation is not an input."""
    floor = int(CRV1B_SPEC["min_development_trades"])
    pool = [
        row
        for row in rows
        if not row["infeasible"] and int(row["development"]["n_trades"]) >= floor
    ]
    if not pool:
        pool = [row for row in rows if not row["infeasible"]]
    if not pool:
        msg = "no feasible CRV-1b variant"
        raise RuntimeError(msg)

    def _rank(row: dict[str, Any]) -> tuple[float, float, int]:
        dev = row["development"]
        return (_finite(dev["nw_t"]), _finite(dev["sharpe_annual"]), -int(row["index"]))

    return max(pool, key=_rank)


def _design_key(spec: dict[str, Any], delay: int) -> tuple[Any, ...]:
    """Identity of a variant ignoring its id, so a delay twin can be found."""
    return (
        spec["structure"],
        spec["kind"],
        spec["L"],
        spec["h"],
        spec["thr"],
        spec["k"],
        spec["filt"],
        bool(spec["close_only"]),
        delay,
    )


def _find_delay(
    rows: list[dict[str, Any]], spec: dict[str, Any], delay: int
) -> dict[str, Any] | None:
    """The declared row with the same design and this entry delay, if it was run."""
    target = _design_key(spec, delay)
    for row in rows:
        if row["infeasible"]:
            continue
        if _design_key(row["spec"], int(row["spec"]["delay"])) == target:
            return row
    return None


def _h1_pair(book: Book) -> tuple[dict[str, Any], dict[str, Any]]:
    """Registered H1 and the same rule filled one minute later."""
    weights = FAMILY_WEIGHTS["2s10s"]
    signal = zscore(structure_move(book, weights, 60), book.decision, STD_DAYS)
    fwd = structure_forward(book, weights, 60, None)
    base, _sim = run_rule(book, weights, signal, fwd, 2.0, -1.0, 60, None, K_UNIT, False)
    late, _late = run_rule(
        book, weights, signal, fwd, 2.0, -1.0, 60, None, K_UNIT, False, entry_delay=1
    )
    return base, late


def _write_followup(fragment: dict[str, Any]) -> None:
    """Insert ``round2_followup`` without rewriting the round-1 document."""
    path = HERE / "results.json"
    text = path.read_text()
    marker = '\n  "round2_followup":'
    if marker in text:
        text = text[: text.index(marker)].rstrip()
        if text.endswith(","):
            text = text[:-1].rstrip()
    else:
        text = text.rstrip()
        if not text.endswith("}"):
            msg = "results.json has no root object"
            raise RuntimeError(msg)
        text = text[:-1].rstrip()
    raw = json.dumps(jsonable(fragment), indent=2)
    lines = raw.split("\n")
    nested = lines[0] + "\n" + "\n".join("  " + line for line in lines[1:])
    path.write_text(text + ',\n  "round2_followup": ' + nested + "\n}\n")


def _pending_followup(specs: list[dict[str, Any]]) -> dict[str, Any]:
    """The declaration written before any variant P&L is computed."""
    return {
        "spec": CRV1B_SPEC,
        "variants_declared": [_declared_row(spec) for spec in specs],
        "n_variants": len(specs),
        "development": None,
        "validation": None,
        "concentration": None,
        "passes_gate": None,
        "why_a_desk_would_trade_it": None,
        "status": "declared_not_run",
    }


def _load_prior() -> dict[str, Any]:
    """Round-1 Sharpes and the stored H1 headlines. Read before round 2 is inserted."""
    payload = json.loads((HERE / "results.json").read_text())
    sharpes: list[float] = []
    for cell in payload["family"]["cells"]:
        value = cell.get("sr_per_day")
        if isinstance(value, int | float) and math.isfinite(float(value)):
            sharpes.append(float(value))
    for row in payload["exploratory"]["variants"]:
        if row.get("infeasible"):
            continue
        value = row.get("sr_per_day")
        if isinstance(value, int | float) and math.isfinite(float(value)):
            sharpes.append(float(value))
    desk_dev = payload["h1"]["development"]["desk"]
    desk_val = payload["h1"]["validation"]["desk"]
    return {
        "sharpes": sharpes,
        "n_family": len(payload["family"]["cells"]),
        "n_explored": int(payload["exploratory"]["n_variants_evaluated"]),
        "h1_dev_net": float(desk_dev["daily_net_bp"]),
        "h1_dev_t": float(desk_dev["nw_t"]),
        "h1_val_net": float(desk_val["daily_net_bp"]),
        "h1_val_t": float(desk_val["nw_t"]),
    }


def _why_trade(
    name: str,
    passes: bool,
    dev: dict[str, Any],
    val: dict[str, Any],
    *,
    late_dev: dict[str, Any],
    late_val: dict[str, Any],
) -> str:
    """Whether a desk would trade the chosen row. The stress can veto a passed gate."""
    dev_stress = float(dev["stress_daily_net_bp"])
    val_stress = float(val["stress_daily_net_bp"])
    stress_ok = dev_stress > 0.0 and val_stress > 0.0
    if passes and stress_ok:
        stance = "A desk would trade"
    elif passes:
        stance = "The amendment-2 gate passes, but a desk would not trade"
    else:
        stance = "A desk would not trade"
    return (
        f"{stance} {name}. Development daily net is {float(dev['daily_net_bp']):.4f} bp "
        f"(t {float(dev['nw_t']):.2f}, Sharpe {float(dev['sharpe_annual']):.2f}, "
        f"{float(dev['usd_per_day']):.0f} USD a day, "
        f"{float(dev['trades_per_day']):.3f} trades a day). "
        f"Validation daily net is {float(val['daily_net_bp']):.4f} bp "
        f"(t {float(val['nw_t']):.2f}, {float(val['usd_per_day']):.0f} USD a day). "
        f"One-tick stress is {dev_stress:.4f} bp a day in development and "
        f"{val_stress:.4f} in validation. "
        f"The one-minute-later fill is {float(late_dev['daily_net_bp']):.4f} bp a day "
        f"in development (t {float(late_dev['nw_t']):.2f}) and "
        f"{float(late_val['daily_net_bp']):.4f} in validation. "
        f"The gate needs development t >= 2.5 and a positive validation mean."
    )


def _late_of(
    book: Book,
    rows: list[dict[str, Any]],
    spec: dict[str, Any],
    cache: dict[Any, Any],
    loadings: tuple[np.ndarray, np.ndarray],
) -> tuple[dict[str, Any], bool]:
    """Delay-1 row of the chosen design. The boolean is true when it is an extra trial."""
    fly, curve = loadings
    found = _find_delay(rows, spec, 1)
    if found is not None:
        return found, False
    other = dict(spec)
    other["delay"] = 1
    other["id"] = str(spec["id"]) + "_d1"
    other["name"] = str(spec["name"]) + "|d1"
    other["index"] = -1
    return _run_crv1b(book, other, cache, fly, curve, conc=False), True


def _round_dsr(
    chosen: dict[str, Any],
    rows: list[dict[str, Any]],
    prior: dict[str, Any],
    late: dict[str, Any],
    extra: bool,
) -> dict[str, Any]:
    """Deflated Sharpe inside the 20 and across every variant this question has searched."""
    scores = [
        float(row["sr_per_day"])
        for row in rows
        if isinstance(row["sr_per_day"], int | float) and math.isfinite(float(row["sr_per_day"]))
    ]
    n_round = len(rows)
    if extra and isinstance(late["sr_per_day"], int | float):
        if math.isfinite(float(late["sr_per_day"])):
            scores.append(float(late["sr_per_day"]))
        n_round += 1
    variance = float(np.var(np.asarray(scores), ddof=1)) if len(scores) > 1 else math.nan
    pooled = list(prior["sharpes"]) + scores
    full_var = float(np.var(np.asarray(pooled), ddof=1)) if len(pooled) > 1 else math.nan
    n_full = int(prior["n_family"]) + int(prior["n_explored"]) + n_round
    sharpe = float(chosen["sr_per_day"])
    n_obs = int(chosen["n_obs"])
    skew = float(chosen["skew"])
    kurt = float(chosen["kurtosis_pearson"])
    return {
        "declared": deflated_sharpe(sharpe, n_obs, n_round, skew, kurt, variance),
        "full_search": deflated_sharpe(sharpe, n_obs, n_full, skew, kurt, full_var),
    }


def _h1_block(base: dict[str, Any], late: dict[str, Any], prior: dict[str, Any]) -> dict[str, Any]:
    """C1-C4 headlines for the pre-registered rule, plus the match to round 1."""
    dev = _short_window(base["development"])
    val = _short_window(base["validation"])
    matched = (
        abs(float(dev["daily_net_bp"]) - float(prior["h1_dev_net"])) < 1e-8
        and abs(float(dev["nw_t"]) - float(prior["h1_dev_t"])) < 1e-6
        and abs(float(val["daily_net_bp"]) - float(prior["h1_val_net"])) < 1e-8
        and abs(float(val["nw_t"]) - float(prior["h1_val_t"])) < 1e-6
    )
    return {
        "conventions": {
            "c1": CRV1B_SPEC["c1"],
            "c2": "Fill is the open of the decision minute. entry_plus_1min is one minute later.",
            "c3": CRV1B_SPEC["c3"],
            "c4": "H1 is pre-registered. Holm and deflated Sharpe cover the searched variants.",
        },
        "matches_round1": matched,
        "development": dev,
        "validation": val,
        "entry_plus_1min": {
            "development": _short_window(late["development"]),
            "validation": _short_window(late["validation"]),
        },
        "daily_gross_development_bp": base["development"]["desk"]["daily_gross_bp"],
        "daily_gross_validation_bp": base["validation"]["desk"]["daily_gross_bp"],
        "gross_plus_1min_development_bp": late["development"]["desk"]["daily_gross_bp"],
        "gross_plus_1min_validation_bp": late["validation"]["desk"]["daily_gross_bp"],
        "kill": kill_verdict(
            float(dev["daily_net_bp"]), float(dev["nw_t"]), float(val["daily_net_bp"])
        ),
    }


def main_round2() -> None:
    """Write the CRV-1b list, then compute H1 under C1-C4 and the twenty variants."""
    specs = crv1b_catalog()
    prior = _load_prior()
    _write_followup(_pending_followup(specs))
    json.loads((HERE / "results.json").read_text())
    print("declared", len(specs), flush=True)
    book = prepare()
    assert_causal(book.legs["ZN"].close, book.decision)
    roots = ("ZT", "ZF", "ZN")
    moves = [yield_move(book.marks[root], 1, DURATION[root]) for root in roots]
    fly, curve = _pca_loadings(moves, book.decision)
    _assert_pca_causal(moves, book.decision, curve)
    print("pca causal pass", flush=True)
    base, late_h1 = _h1_pair(book)
    print("H1 dev", _brief(base["development"]), flush=True)
    print("H1 val", _brief(base["validation"]), flush=True)
    print("H1+1 dev", _brief(late_h1["development"]), flush=True)
    print("H1+1 val", _brief(late_h1["validation"]), flush=True)
    cache: dict[Any, Any] = {}
    rows: list[dict[str, Any]] = []
    for spec in specs:
        row = _run_crv1b(book, spec, cache, fly, curve, conc=False)
        rows.append(row)
        dev = row["development"]
        val = row["validation"]
        print(
            f"{row['id']} net {dev['daily_net_bp']} t {dev['nw_t']} "
            f"val {val['daily_net_bp']} n {dev['n_trades']}",
            flush=True,
        )
    _attach_holm_rows(rows)
    picked = _choose_crv1b(rows)
    full = _run_crv1b(book, picked["spec"], cache, fly, curve, conc=True)
    late, extra = _late_of(book, rows, picked["spec"], cache, (fly, curve))
    dev_t = float(full["development"]["nw_t"])
    val_net = float(full["validation"]["daily_net_bp"])
    passes = dev_t >= 2.5 and val_net > 0.0
    fragment: dict[str, Any] = {
        "spec": CRV1B_SPEC,
        "variants_declared": [_declared_row(spec) for spec in specs],
        "n_variants": len(specs),
        "development": full["development"],
        "validation": full["validation"],
        "concentration": full.get("concentration"),
        "passes_gate": passes,
        "why_a_desk_would_trade_it": _why_trade(
            str(full["name"]),
            passes,
            full["development"],
            full["validation"],
            late_dev=late["development"],
            late_val=late["validation"],
        ),
        "chosen_id": full["id"],
        "entry_plus_1min": {
            "development": late["development"],
            "validation": late["validation"],
            "extra_trial": extra,
        },
        "h1": _h1_block(base, late_h1, prior),
        "variants": rows,
        "deflated_sharpe": _round_dsr(full, rows, prior, late, extra),
        "selection_rule": CRV1B_SPEC["selection"],
        "status": "complete",
    }
    _write_followup(fragment)
    print("gate", passes, full["id"], flush=True)


if __name__ == "__main__":
    main_round2()
