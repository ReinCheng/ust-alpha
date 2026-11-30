"""EOM-1 month-end duration bid, recomputed from the study extract.

The pre-registration is ``research/signals/EOM-1/README.md``, including amendments 1-6 of
2026-11-30. This script is the whole study: the amended trading-day calendar, the
first-notice contract rule, costs, the primary trade, the secondary family, conditioners,
placebos, robustness, the round-2 refinement search and the causality self-check. It
writes ``results.json`` and two figures next to itself.

Run from the repo root:

    .venv/bin/python research/signals/EOM-1/grok/study.py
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

from ustalpha.studies import eom1  # noqa: E402

OUT_DIR = Path(__file__).resolve().parent
REPO_ROOT = OUT_DIR.parents[3]
NY = "America/New_York"

# Face is fixed by the brief. One point is one percent of face.
FACE_USD: dict[str, float] = {
    "ZT": 200_000.0,
    "ZF": 100_000.0,
    "ZN": 100_000.0,
    "TN": 100_000.0,
    "ZB": 100_000.0,
    "UB": 100_000.0,
}
POINT_VALUE_USD: dict[str, float] = {root: face / 100.0 for root, face in FACE_USD.items()}
# Fixed durations from the pre-registration (yield bp = price bps / duration).
DURATION: dict[str, float] = {
    "ZT": 1.9,
    "ZF": 4.1,
    "ZN": 6.3,
    "TN": 8.4,
    "ZB": 13.5,
    "UB": 18.5,
}
# Ranking weights for coupon-issue DV01. Tenors that match a futures root use that
# root's duration. 3-year and 20-year are not futures in this study: 2.8 and 14.0 are
# fixed assumptions, used only to rank months, never to mark P&L.
ISSUE_DURATION: dict[int, float] = {
    2: 1.9,
    3: 2.8,
    5: 4.1,
    7: 6.3,
    10: 8.4,
    20: 14.0,
    30: 18.5,
}
FEE_USD = 2.50
ROOTS: tuple[str, ...] = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
BASKET_ROOTS: tuple[str, ...] = ("ZF", "ZN", "ZB", "UB")
FAMILY_ROOTS: tuple[str, ...] = ("ZT", "ZF", "ZN", "TN", "ZB", "UB", "DV01")
HOLDS: tuple[int, ...] = (1, 2, 3, 4, 5)
CLOCKS: tuple[str, ...] = ("15:00", "16:00")
CLOCK_MINUTE: dict[str, int] = {"15:00": 15 * 60, "16:00": 16 * 60}
PRIMARY = ("ZN", 3, "15:00")
TN_START = date(2016, 1, 12)
DEV_START, DEV_END = date(2010, 6, 7), date(2018, 12, 31)
VAL_START, VAL_END = date(2019, 1, 1), date(2022, 6, 30)
# Vendor gap: a real payrolls session with no Treasury futures records.
VENDOR_GAPS: frozenset[date] = frozenset({date(2014, 10, 3)})
MDP2_END = date(2015, 11, 19)
PROFILE_OFFSETS: tuple[int, ...] = tuple(range(-9, 4))
H_E1_MIN_HISTORY = 12
H_E3_MIN_HISTORY = 12
RV_DAYS = 20
HOLM_ALPHA = 0.05
N_FAMILY_CELLS = len(FAMILY_ROOTS) * len(HOLDS) * len(CLOCKS)
N_CONDITIONERS = 4
N_HOLM = N_FAMILY_CELLS + N_CONDITIONERS
# Amendment 1: a regular session must trade until at least 13:00 New York.
MIN_LAST_MINUTE = 13 * 60
# Amendment 5: nominal offerings smaller than this are not the index-extension flow.
OFFERING_MIN_USD = 1_000_000_000.0
WARMUP_START = date(2008, 11, 3)
WARMUP_FIRST_MONTH = date(2009, 1, 1)
WARMUP_LAST_MONTH = date(2010, 5, 31)
REFINEMENT_MIN_N = 90
VOL_CLIP = (0.5, 2.0)


@dataclass(frozen=True, slots=True)
class Quote:
    """One clock price. ``early`` means the instrument's last bar starts before the clock."""

    price: float
    bar_ts: pd.Timestamp
    early: bool


def nw_lag(n: int) -> int:
    """Newey-West lag ``floor(4 * (T / 100) ** (2/9))``, capped at ``T - 2``.

    ``T`` is the number of monthly observations. The cap keeps every lag a pair of points.
    """
    if n < 3:
        return 0
    raw = math.floor(4.0 * (n / 100.0) ** (2.0 / 9.0))
    return max(0, min(raw, n - 2))


def nw_t(values: np.ndarray) -> float:
    """Newey-West t of the mean. Bartlett kernel, divisor T, no small-sample correction.

    The series is already in month order. Returns NaN with fewer than three finite points
    or a non-positive long-run variance.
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
    """Two-sided normal p-value. The Newey-West statistic is used as an asymptotic normal."""
    if not math.isfinite(t_stat):
        return math.nan
    return float(2.0 * stats.norm.sf(abs(t_stat)))


def holm_adjust(p_values: np.ndarray) -> np.ndarray:
    """Holm step-down adjusted p-values, same order as the input. Non-finite inputs become 1."""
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


def per_event_sr(net: np.ndarray) -> tuple[float, float, float]:
    """Per-month Sharpe (mean/sd), unbiased skew and Pearson kurtosis. Not annualised."""
    clean = np.asarray(net, dtype=np.float64)
    clean = clean[np.isfinite(clean)]
    if clean.size < 10 or float(clean.std(ddof=1)) == 0.0:
        return math.nan, math.nan, math.nan
    sharpe = float(clean.mean() / clean.std(ddof=1))
    skew = float(stats.skew(clean, bias=False))
    kurt = float(stats.kurtosis(clean, fisher=False, bias=False))
    return sharpe, skew, kurt


def sharpe_cross_section_var(values: list[float]) -> tuple[float, int]:
    """Unbiased variance of finite per-month Sharpes, and how many entered the variance."""
    clean = [float(v) for v in values if math.isfinite(v)]
    if len(clean) < 2:
        return math.nan, len(clean)
    return float(np.var(np.asarray(clean, dtype=np.float64), ddof=1)), len(clean)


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

    ``sharpe`` is the selected trial's mean/sd, not an annualised Sharpe. ``kurtosis`` is
    Pearson (normal = 3). ``sr_variance`` is the cross-sectional variance of the trials'
    Sharpes and replaces ``1 / (T - 1)`` inside the expected-maximum Sharpe.
    """
    payload: dict[str, float | int | None] = {
        "sr_per_month": sharpe,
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


def hac_diff(y: np.ndarray, high: np.ndarray) -> tuple[float, float, int]:
    """HAC slope of ``y`` on a high dummy. Returns (high minus low, t, n).

    ``use_correction`` is off so a constant-only regression matches :func:`nw_t`.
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
    fitted = sm.OLS(target, design).fit(
        cov_type="HAC", cov_kwds={"maxlags": nw_lag(n), "use_correction": False}
    )
    return float(fitted.params[1]), float(fitted.tvalues[1]), n


def price_return_pbps(entry: float, exit_: float) -> float:
    """Price return in bps, ``1e4 * (exit - entry) / entry``. Positive when price rises."""
    if not (math.isfinite(entry) and entry > 0.0 and math.isfinite(exit_)):
        return math.nan
    return 1e4 * (exit_ - entry) / entry


def cost_pbps(entry: float, tick: float, point_value: float, tick_mult: float = 1.0) -> float:
    """Round-trip cost in price bps at this entry price.

    Dollar cost is ``tick_mult`` ticks plus USD 2.50. The fee does not scale with the
    1.5-tick stress. Missing inputs return NaN.
    """
    if not (
        math.isfinite(entry)
        and entry > 0.0
        and math.isfinite(tick)
        and tick > 0.0
        and math.isfinite(point_value)
        and point_value > 0.0
    ):
        return math.nan
    return 1e4 * (tick_mult * tick + FEE_USD / point_value) / entry


def to_bp(pbps: float, duration: float) -> float:
    """Yield-equivalent bp, price bps divided by the fixed duration. Same sign as price."""
    if not (math.isfinite(pbps) and math.isfinite(duration) and duration > 0.0):
        return math.nan
    return pbps / duration


def window_of(day: date) -> str | None:
    """Development, validation, or None. Holdout dates are not in the extract."""
    if DEV_START <= day <= DEV_END:
        return "development"
    if VAL_START <= day <= VAL_END:
        return "validation"
    return None


def crosses_vendor_gap(start: date, end: date) -> bool:
    """True when a known missing session sits strictly between two session dates."""
    return any(start < gap < end for gap in VENDOR_GAPS)


class _TreasuryHolidayCalendar(AbstractHolidayCalendar):
    """Federal holidays plus Good Friday. Used only before the extract's first session."""

    rules: ClassVar[list[Any]] = [*USFederalHolidayCalendar.rules, GoodFriday]


def hm_to_minute(value: object) -> int:
    """``HH:MM`` on the session's own New York date, as minutes after midnight."""
    hour, minute = str(value).split(":", 1)
    return int(hour) * 60 + int(minute)


def synthetic_business_days(start: date, end: date) -> list[date]:
    """Weekdays from ``start`` through ``end`` that are not federal holidays or Good Friday.

    This calendar is the H-E1 warm-up and the first-notice fallback outside the extract.
    Inside the extract the trading-day list replaces it.
    """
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


def last_business_map(trading_days: list[date]) -> dict[tuple[int, int], date]:
    """Last business day of each month.

    Months covered by ``trading_days`` use that calendar, so a holiday half session is
    not the first-notice day. Months outside the extract use the synthetic calendar.
    """
    if not trading_days:
        return {}
    before = synthetic_business_days(WARMUP_START, trading_days[0] - timedelta(days=1))
    after = synthetic_business_days(
        trading_days[-1] + timedelta(days=1),
        date(trading_days[-1].year + 1, 6, 30),
    )
    last: dict[tuple[int, int], date] = {}
    for day in before + trading_days + after:
        last[(day.year, day.month)] = day
    return last


def first_notice_day(expiration: date, last_business: dict[tuple[int, int], date]) -> date:
    """Last business day of the month before the contract's expiry month.

    CME Treasury first notice is that date. ``expiration`` is the contract's expiry
    date; only its month is used.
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


@dataclass(frozen=True, slots=True)
class HeldContract:
    """Contract chosen at entry. ``slot`` is front, second, no_front or second_missing."""

    instrument_id: int | None
    symbol: str | None
    first_notice: date | None
    slot: str


def choose_contract(
    root: str,
    entry: date,
    exit_: date,
    fronts: dict[tuple[str, date], tuple[int, str]],
    seconds: dict[tuple[str, date], tuple[int, str]],
    *,
    expiries: dict[tuple[int, str], date],
    last_business: dict[tuple[int, int], date],
) -> HeldContract:
    """Entry front, or the entry second when first notice is on or before the exit.

    The choice uses the roll file and the expiry calendar only. Both are known at entry.
    The two legs are never spliced: one contract is held for the whole window.
    """
    front = fronts.get((root, entry))
    if front is None:
        return HeldContract(None, None, None, "no_front")
    expiry = expiries.get(front)
    notice = None if expiry is None else first_notice_day(expiry, last_business)
    if notice is not None and notice <= exit_:
        second = seconds.get((root, entry))
        if second is None:
            return HeldContract(None, None, notice, "second_missing")
        return HeldContract(second[0], second[1], notice, "second")
    return HeldContract(front[0], front[1], notice, "front")


def shift_month(month: str, steps: int) -> str:
    """Calendar month ``YYYY-MM`` shifted by ``steps`` months. ``steps`` may be negative."""
    year, mon = int(month[:4]), int(month[5:7])
    index = year * 12 + (mon - 1) + steps
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def summarise(
    net_pbps: np.ndarray,
    gross_pbps: np.ndarray,
    cost_pbps_: np.ndarray,
    duration: float,
) -> dict[str, float | int | None]:
    """Headline moments. Means are per month. ``nw_t`` is the t of net price bps.

    Yield bp is price bps divided by ``duration``. For a single contract that divisor is
    constant, so the yield t-statistic equals the price-bps t-statistic. The basket passes
    its harmonic duration, which is also constant, so the same identity holds.
    """
    net = np.asarray(net_pbps, dtype=np.float64)
    gross = np.asarray(gross_pbps, dtype=np.float64)
    cost = np.asarray(cost_pbps_, dtype=np.float64)
    mask = np.isfinite(net) & np.isfinite(gross) & np.isfinite(cost)
    net, gross, cost = net[mask], gross[mask], cost[mask]
    empty: dict[str, float | int | None] = {
        "n_months": 0,
        "mean_net_pbps": None,
        "mean_net_bp": None,
        "median_net_bp": None,
        "nw_t": None,
        "nw_lag": None,
        "hit_rate": None,
        "sharpe_ann": None,
        "mean_gross_pbps": None,
        "mean_gross_bp": None,
        "gross_nw_t": None,
        "mean_cost_pbps": None,
        "mean_cost_bp": None,
    }
    n = int(net.size)
    if n == 0:
        return empty
    std = float(net.std(ddof=1)) if n > 1 else math.nan
    sharpe = float(net.mean() / std * math.sqrt(12.0)) if std > 0.0 else math.nan
    t_net = nw_t(net)
    t_gross = nw_t(gross)
    return {
        "n_months": n,
        "mean_net_pbps": float(net.mean()),
        "mean_net_bp": float(net.mean() / duration),
        "median_net_bp": float(np.median(net / duration)),
        "nw_t": None if not math.isfinite(t_net) else float(t_net),
        "nw_lag": int(nw_lag(n)),
        "hit_rate": float(np.mean(net > 0.0)),
        "sharpe_ann": None if not math.isfinite(sharpe) else float(sharpe),
        "mean_gross_pbps": float(gross.mean()),
        "mean_gross_bp": float(gross.mean() / duration),
        "gross_nw_t": None if not math.isfinite(t_gross) else float(t_gross),
        "mean_cost_pbps": float(cost.mean()),
        "mean_cost_bp": float(cost.mean() / duration),
    }


def load_calendar() -> tuple[list[date], dict[str, Any]]:
    """Trading days under amendment 1, and the sessions that rule drops.

    A trading day is a regular ZN session (more than 300 one-minute bars) whose last bar
    on its own New York date starts at or after 13:00. That drops Globex holiday half
    sessions (last bar 12:59) and Good Friday sessions (11:14), and keeps a real early
    close (13:00 or 13:14).
    """
    sessions = eom1.sessions()
    sessions["session_date"] = pd.to_datetime(sessions["session_date"]).dt.date
    sessions["last_minute"] = sessions["last_hm_own_date"].map(hm_to_minute)
    regular = sessions.loc[sessions["regular"]].copy()
    keep = regular.loc[regular["last_minute"] >= MIN_LAST_MINUTE]
    drop = regular.loc[regular["last_minute"] < MIN_LAST_MINUTE]
    quiet = sessions.loc[~sessions["regular"]]
    days = sorted(keep["session_date"].tolist())
    info: dict[str, Any] = {
        "n_sessions": len(sessions),
        "n_regular": len(regular),
        "n_trading_days": len(days),
        "first": days[0].isoformat(),
        "last": days[-1].isoformat(),
        "not_regular": quiet.astype(str).to_dict(orient="records"),
        "regular_but_not_trading_day": drop.astype(str).to_dict(orient="records"),
        "trading_day_rule": (
            "regular session whose last bar on its own New York date starts at or after 13:00"
        ),
    }
    return days, info


def load_roll_contracts() -> tuple[
    dict[tuple[str, date], tuple[int, str]],
    dict[tuple[str, date], tuple[int, str]],
]:
    """Front and second contract of each root and session, from the volume roll file.

    The front is the previous session's volume leader. The id is not unique across
    decades; callers keep ``(instrument_id, symbol)`` together. A session with no second
    contract is absent from the second map.
    """
    rolls = pd.read_parquet(eom1.study_dir() / "rolls.parquet")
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


def load_ticks() -> dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]]:
    """Tick size by ``(instrument_id, raw_symbol)`` over ``first_seen`` .. ``last_seen``."""
    inst = pd.read_parquet(eom1.study_dir() / "instruments.parquet")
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


def load_expiries() -> tuple[dict[tuple[int, str], date], list[str]]:
    """Expiry date by ``(instrument_id, raw_symbol)``, in the New York calendar.

    Two rows for the same pair with different expiry dates are a data problem. The
    earlier date is kept and the pair is listed in the second return value.
    """
    inst = pd.read_parquet(eom1.study_dir() / "instruments.parquet")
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


def tick_on(
    ticks: dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]],
    instrument_id: int,
    symbol: str,
    day: date,
) -> float:
    """Tick valid on ``day``. The session date must sit inside ``first_seen`` .. ``last_seen``.

    A one-day tolerance is applied only when the strict window misses, and the caller
    counts those rows. Zero or several strict matches return NaN.
    """
    lives = ticks.get((instrument_id, symbol), [])
    start = pd.Timestamp(day, tz="UTC")
    end = start + pd.Timedelta(days=1)
    strict = [tick for first, last, tick in lives if first < end and last >= start]
    if len(strict) == 1:
        return strict[0]
    return math.nan


def load_degraded() -> set[date]:
    """UTC dates Databento marks degraded. The date is the vendor's day, not a session label."""
    cond = pd.read_parquet(eom1.study_dir() / "dataset_condition.parquet")
    bad = cond.loc[cond["condition"].ne("available"), "date"]
    return set(pd.to_datetime(bad).dt.date)


def load_event_dates() -> tuple[set[date], set[date]]:
    """FOMC statement dates and employment-situation (payrolls) dates.

    Minutes are not meetings. Unscheduled statements are. Payrolls are ``empsit`` only.
    Both release before 15:00 New York, so a release on the exit date is inside the hold
    and a release on the entry date is already in the entry price.
    """
    fomc = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "fomc_dates.csv")
    fomc["date"] = pd.to_datetime(fomc["date"]).dt.date
    meetings = set(
        fomc.loc[fomc["kind"].isin(["statement", "unscheduled_statement"]), "date"].tolist()
    )
    bls = pd.read_csv(REPO_ROOT / "configs" / "events" / "us_bls_0830_2009_2026.csv")
    bls["date"] = pd.to_datetime(bls["date"]).dt.date
    payrolls = set(bls.loc[bls["event"].eq("empsit"), "date"].tolist())
    return meetings, payrolls


def parse_tenor_years(term: object) -> int | None:
    """Leading integer of a term such as 10-Year. None when the term is not that shape."""
    head = str(term).split("-", 1)[0].strip()
    if head.isdigit():
        return int(head)
    return None


def load_auctions() -> pd.DataFrame:
    """Coupon notes and bonds. TIPS and floating-rate issues are out of the index extension."""
    frame = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "treasury_auctions_notes_bonds.csv")
    frame["issue_date"] = pd.to_datetime(frame["issue_date"]).dt.date
    frame["auction_date"] = pd.to_datetime(frame["auction_date"]).dt.date
    tips = frame["inflation_index_security"].astype(str).eq("Yes")
    floating = frame["floating_rate"].astype(str).eq("Yes")
    keep = frame.loc[~tips & ~floating].copy()
    keep["tenor_years"] = keep["original_security_term"].map(parse_tenor_years)
    keep["duration"] = keep["tenor_years"].map(ISSUE_DURATION)
    keep["offering_amt"] = pd.to_numeric(keep["offering_amt"], errors="coerce")
    return keep


def last_before(bars: pd.DataFrame, minute_limit: int) -> pd.DataFrame:
    """Close of the last bar whose start minute is strictly before ``minute_limit``.

    ``bars`` must already be one root and carry ``minute``, ``ts``, ``close``. The row kept
    is the last in time-sorted order. A session with no such bar is absent.
    """
    sub = bars.loc[
        bars["minute"] < minute_limit,
        ["session_date", "instrument_id", "symbol", "ts", "close", "minute"],
    ]
    sub = sub.sort_values(["session_date", "instrument_id", "symbol", "ts"], kind="mergesort")
    return sub.drop_duplicates(["session_date", "instrument_id", "symbol"], keep="last")


def session_last(bars: pd.DataFrame) -> pd.DataFrame:
    """Last bar of each instrument-session, used only to flag an early stop."""
    ordered = bars.sort_values(["session_date", "instrument_id", "symbol", "ts"], kind="mergesort")
    return ordered.drop_duplicates(["session_date", "instrument_id", "symbol"], keep="last")


def build_quotes(
    bars: pd.DataFrame,
) -> tuple[dict[str, dict[tuple[date, int, str], Quote]], set[tuple[date, int, str]]]:
    """Clock quotes for 15:00 and 16:00, and the instruments that traded at all.

    Quote keys are ``(session, instrument_id, symbol)``. The set is every instrument
    with a bar that session, including ones that print only after the clock.
    """
    last = session_last(bars)
    last_minute = {
        (row.session_date, int(row.instrument_id), str(row.symbol)): int(row.minute)
        for row in last.itertuples(index=False)
    }
    out: dict[str, dict[tuple[date, int, str], Quote]] = {}
    for clock, minute_limit in CLOCK_MINUTE.items():
        table: dict[tuple[date, int, str], Quote] = {}
        chosen = last_before(bars, minute_limit)
        for row in chosen.itertuples(index=False):
            key = (row.session_date, int(row.instrument_id), str(row.symbol))
            table[key] = Quote(
                price=float(row.close),
                bar_ts=pd.Timestamp(row.ts),
                early=last_minute.get(key, minute_limit) < minute_limit,
            )
        out[clock] = table
    return out, set(last_minute)


def month_table(calendar: list[date]) -> list[dict[str, Any]]:
    """One row per month-end whose exit session falls in development or validation."""
    by_month: dict[str, list[date]] = {}
    for day in calendar:
        by_month.setdefault(f"{day.year:04d}-{day.month:02d}", []).append(day)
    index = {day: i for i, day in enumerate(calendar)}
    rows: list[dict[str, Any]] = []
    for month, days in by_month.items():
        end = days[-1]
        window = window_of(end)
        if window is None:
            continue
        rows.append(
            {
                "month": month,
                "window": window,
                "exit": end,
                "exit_index": index[end],
                "n_trading_days": len(days),
                "month_days": days,
            }
        )
    rows.sort(key=lambda item: item["exit"])
    return rows


def event_inside(entry: date, exit_: date, events: set[date]) -> bool:
    """True when a pre-15:00 release falls after the entry date and on or before the exit."""
    return any(entry < day <= exit_ for day in events)


def missing_exit_reason(
    exit_day: date,
    instrument_id: int,
    symbol: str,
    clock: str,
    seen: set[tuple[date, int, str]],
) -> str:
    """Why the entry contract has no clock price on the exit session."""
    session_has_bars = any(key[0] == exit_day for key in seen)
    if not session_has_bars:
        return "exit session has no bars in the 11:00-17:00 extract"
    if (exit_day, instrument_id, symbol) not in seen:
        return (
            "entry contract is absent from the exit session "
            "(panel keeps only front and second; not spliced)"
        )
    return f"entry contract traded on the exit session but has no bar before {clock}"


def _assemble_trade(
    spec: dict[str, Any],
    *,
    root: str,
    hold: int,
    clock: str,
    exit_clock: str,
    held: HeldContract,
    entry_day: date,
    exit_day: date,
    entry_quote: Quote,
    exit_quote: Quote,
    tick: float,
    fronts: dict[tuple[str, date], tuple[int, str]],
    degraded: set[date],
    meetings: set[date],
    payrolls: set[date],
) -> dict[str, Any]:
    """One priced month. The contract and the two clocks are already chosen."""
    point_value = POINT_VALUE_USD[root]
    duration = DURATION[root]
    gross = price_return_pbps(entry_quote.price, exit_quote.price)
    cost = cost_pbps(entry_quote.price, tick, point_value, 1.0)
    cost_stress = cost_pbps(entry_quote.price, tick, point_value, 1.5)
    entry_front = fronts.get((root, entry_day))
    exit_front = fronts.get((root, exit_day))
    roll_crossed = entry_front is not None and exit_front is not None and exit_front != entry_front
    gross_usd = (exit_quote.price - entry_quote.price) * point_value
    notice = None if held.first_notice is None else held.first_notice.isoformat()
    return {
        "month": spec["month"],
        "window": spec["window"],
        "root": root,
        "hold": hold,
        "clock": clock,
        "exit_clock": exit_clock,
        "contract_slot": held.slot,
        "first_notice": notice,
        "entry_date": entry_day.isoformat(),
        "exit_date": exit_day.isoformat(),
        "instrument_id": int(held.instrument_id) if held.instrument_id is not None else None,
        "symbol": held.symbol,
        "entry_px": entry_quote.price,
        "exit_px": exit_quote.price,
        "entry_bar_ts": entry_quote.bar_ts.isoformat(),
        "exit_bar_ts": exit_quote.bar_ts.isoformat(),
        "tick": tick,
        "early_entry": entry_quote.early,
        "early_exit": exit_quote.early,
        "roll_crossed": roll_crossed,
        "quarter_month": exit_day.month in {3, 6, 9, 12},
        "degraded_entry": entry_day in degraded,
        "degraded_exit": exit_day in degraded,
        "fomc_inside": event_inside(entry_day, exit_day, meetings),
        "payrolls_inside": event_inside(entry_day, exit_day, payrolls),
        "mdp2_entry": entry_day <= MDP2_END,
        "gross_pbps": gross,
        "cost_pbps": cost,
        "cost_stress_pbps": cost_stress,
        "net_pbps": gross - cost,
        "net_stress_pbps": gross - cost_stress,
        "gross_bp": to_bp(gross, duration),
        "net_bp": to_bp(gross - cost, duration),
        "net_usd": gross_usd - (tick * point_value + FEE_USD),
        "gross_usd": gross_usd,
    }


def build_leg_trades(
    root: str,
    hold: int,
    clock: str,
    months: list[dict[str, Any]],
    calendar: list[date],
    *,
    fronts: dict[tuple[str, date], tuple[int, str]],
    seconds: dict[tuple[str, date], tuple[int, str]],
    expiries: dict[tuple[int, str], date],
    last_business: dict[tuple[int, int], date],
    quotes: dict[str, dict[tuple[date, int, str], Quote]],
    ticks: dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]],
    degraded: set[date],
    meetings: set[date],
    payrolls: set[date],
    seen: set[tuple[date, int, str]],
    exit_clock: str | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """One long hold per month under the amended contract rule.

    The contract is the entry session's front, unless its first notice day is on or before
    the exit day, in which case it is the entry session's second contract. ``exit_clock``
    defaults to ``clock``. The asymmetric round-2 variant sets them apart. Returns the
    priced trades and the months that were not priced, with a reason.
    """
    exit_clock = clock if exit_clock is None else exit_clock
    entry_book = quotes[clock]
    exit_book = quotes[exit_clock]
    trades: list[dict[str, Any]] = []
    excluded: list[dict[str, str]] = []
    for spec in months:
        exit_day: date = spec["exit"]
        exit_index = int(spec["exit_index"])
        entry_index = exit_index - hold
        if entry_index < 0:
            excluded.append({"month": spec["month"], "reason": "entry session before the extract"})
            continue
        entry_day = calendar[entry_index]
        if root == "TN" and entry_day < TN_START:
            excluded.append(
                {
                    "month": spec["month"],
                    "reason": "TN entry is before the 2016-01-12 Ultra 10-year launch",
                }
            )
            continue
        if crosses_vendor_gap(entry_day, exit_day):
            excluded.append(
                {"month": spec["month"], "reason": "hold contains the 2014-10-03 vendor gap"}
            )
            continue
        held = choose_contract(
            root,
            entry_day,
            exit_day,
            fronts,
            seconds,
            expiries=expiries,
            last_business=last_business,
        )
        if held.slot == "no_front":
            excluded.append(
                {"month": spec["month"], "reason": "no front contract on the entry session"}
            )
            continue
        if held.slot == "second_missing" or held.instrument_id is None or held.symbol is None:
            excluded.append(
                {
                    "month": spec["month"],
                    "reason": (
                        "first notice is on or before the exit and the entry session "
                        "has no second contract"
                    ),
                }
            )
            continue
        instrument_id = int(held.instrument_id)
        symbol = str(held.symbol)
        entry_quote = entry_book.get((entry_day, instrument_id, symbol))
        exit_quote = exit_book.get((exit_day, instrument_id, symbol))
        if entry_quote is None:
            excluded.append(
                {
                    "month": spec["month"],
                    "reason": (
                        f"no {clock} price for the chosen contract ({held.slot}) "
                        "on the entry session"
                    ),
                }
            )
            continue
        if exit_quote is None:
            excluded.append(
                {
                    "month": spec["month"],
                    "reason": missing_exit_reason(
                        exit_day, instrument_id, symbol, exit_clock, seen
                    ),
                }
            )
            continue
        tick = tick_on(ticks, instrument_id, symbol, entry_day)
        if not math.isfinite(tick):
            excluded.append(
                {
                    "month": spec["month"],
                    "reason": "tick not matched on instrument_id, symbol and entry date",
                }
            )
            continue
        trades.append(
            _assemble_trade(
                spec,
                root=root,
                hold=hold,
                clock=clock,
                exit_clock=exit_clock,
                held=held,
                entry_day=entry_day,
                exit_day=exit_day,
                entry_quote=entry_quote,
                exit_quote=exit_quote,
                tick=tick,
                fronts=fronts,
                degraded=degraded,
                meetings=meetings,
                payrolls=payrolls,
            )
        )
    return trades, excluded


def harmonic_duration() -> float:
    """Harmonic mean of the basket durations. Equal-DV01 price bps use this divisor."""
    total = sum(1.0 / DURATION[root] for root in BASKET_ROOTS)
    return len(BASKET_ROOTS) / total


def build_basket(
    legs: dict[str, list[dict[str, Any]]],
    hold: int,
    clock: str,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Equal-DV01 basket of ZF, ZN, ZB and UB.

    Yield bp is the mean of the four yield bps (each leg sized to the same DV01). Price bps
    are that yield bp times the harmonic mean of the four durations, so yield = price / D
    still holds. A month missing any leg is excluded.
    """
    duration = harmonic_duration()
    by_root = {
        root: {
            row["month"]: row for row in legs[root] if row["hold"] == hold and row["clock"] == clock
        }
        for root in BASKET_ROOTS
    }
    months = sorted(set.intersection(*(set(table) for table in by_root.values())))
    # Exclusions are months present in ZN (the primary calendar) but missing a leg.
    zn_months = set(by_root["ZN"])
    excluded: list[dict[str, str]] = []
    for month in sorted(zn_months - set(months)):
        missing = [root for root in BASKET_ROOTS if month not in by_root[root]]
        excluded.append({"month": month, "reason": "missing leg " + ",".join(missing)})
    trades: list[dict[str, Any]] = []
    for month in months:
        rows = [by_root[root][month] for root in BASKET_ROOTS]
        gross_bp = float(np.mean([row["gross_bp"] for row in rows]))
        cost_bp = float(np.mean([row["cost_pbps"] / DURATION[row["root"]] for row in rows]))
        net_bp = gross_bp - cost_bp
        zn = by_root["ZN"][month]
        trades.append(
            {
                "month": month,
                "window": zn["window"],
                "root": "DV01",
                "hold": hold,
                "clock": clock,
                "entry_date": zn["entry_date"],
                "exit_date": zn["exit_date"],
                "quarter_month": zn["quarter_month"],
                "roll_crossed": any(row["roll_crossed"] for row in rows),
                "early_entry": any(row["early_entry"] for row in rows),
                "early_exit": any(row["early_exit"] for row in rows),
                "fomc_inside": zn["fomc_inside"],
                "payrolls_inside": zn["payrolls_inside"],
                "mdp2_entry": zn["mdp2_entry"],
                "degraded_entry": any(row["degraded_entry"] for row in rows),
                "degraded_exit": any(row["degraded_exit"] for row in rows),
                "gross_pbps": gross_bp * duration,
                "cost_pbps": cost_bp * duration,
                "net_pbps": net_bp * duration,
                "gross_bp": gross_bp,
                "net_bp": net_bp,
                "net_usd": float(sum(row["net_usd"] for row in rows)),
                "symbols": {row["root"]: row["symbol"] for row in rows},
            }
        )
    return trades, excluded


def cell_record(
    root: str,
    hold: int,
    clock: str,
    trades: list[dict[str, Any]],
    excluded: list[dict[str, str]],
) -> dict[str, Any]:
    """Development statistics for one secondary-family cell, plus a validation echo.

    Holm and the deflated Sharpe use the development net price-bps series only.
    """
    dev = [row for row in trades if row["window"] == "development"]
    val = [row for row in trades if row["window"] == "validation"]
    duration = harmonic_duration() if root == "DV01" else DURATION[root]
    dev_stats = summarise(
        np.asarray([row["net_pbps"] for row in dev], dtype=np.float64),
        np.asarray([row["gross_pbps"] for row in dev], dtype=np.float64),
        np.asarray([row["cost_pbps"] for row in dev], dtype=np.float64),
        duration,
    )
    val_stats = summarise(
        np.asarray([row["net_pbps"] for row in val], dtype=np.float64),
        np.asarray([row["gross_pbps"] for row in val], dtype=np.float64),
        np.asarray([row["cost_pbps"] for row in val], dtype=np.float64),
        duration,
    )
    net = np.asarray([row["net_pbps"] for row in dev], dtype=np.float64)
    sharpe, skew, kurt = per_event_sr(net)
    p_value = two_sided_p(float(dev_stats["nw_t"])) if dev_stats["nw_t"] is not None else math.nan
    reasons: dict[str, int] = {}
    for row in excluded:
        reasons[row["reason"]] = reasons.get(row["reason"], 0) + 1
    return {
        "root": root,
        "hold": hold,
        "clock": clock,
        "development": dev_stats,
        "validation": val_stats,
        "per_month_sr": None if not math.isfinite(sharpe) else sharpe,
        "skew": None if not math.isfinite(skew) else skew,
        "kurtosis_pearson": None if not math.isfinite(kurt) else kurt,
        "p_value": None if not math.isfinite(p_value) else p_value,
        "n_excluded": len(excluded),
        "excluded_reasons": reasons,
    }


def _month_rows(days: list[date], first: date, last: date) -> list[dict[str, Any]]:
    """Month-ends whose exit lies in ``first`` .. ``last``, indexed on ``days``."""
    by_month: dict[str, list[date]] = {}
    for day in days:
        if first <= day <= last:
            by_month.setdefault(f"{day.year:04d}-{day.month:02d}", []).append(day)
    index = {day: i for i, day in enumerate(days)}
    rows = [
        {
            "month": month,
            "exit": month_days[-1],
            "exit_index": index[month_days[-1]],
        }
        for month, month_days in by_month.items()
    ]
    rows.sort(key=lambda item: item["exit"])
    return rows


def _window_end(days: list[date], exit_index: int, exit_day: date) -> date | None:
    """Session ``E+1``, or the next weekday when the extract has already ended."""
    if exit_index + 1 < len(days):
        return days[exit_index + 1]
    if exit_index >= len(days):
        return None
    cursor = exit_day + timedelta(days=1)
    while cursor.weekday() >= 5:
        cursor += timedelta(days=1)
    return cursor


def _issuance_one(
    spec: dict[str, Any],
    days: list[date],
    auctions: pd.DataFrame,
) -> tuple[dict[str, float | int | None], int]:
    """DV01-weighted nominal issuance settling on E-5..E+1 and auctioned by E+1.

    Treasury announces each note auction at least four business days ahead, so an
    auction on or before E+1 is public at the 15:00 entry on E-3. Offerings under
    USD 1 billion are excluded. The month is classified even when some auctions fall
    after the entry date. Returns the record and the count of unknown-tenor rows.
    """
    exit_index = int(spec["exit_index"])
    if exit_index < 5:
        return {
            "amount": None,
            "known": 0,
            "n_issues": 0,
            "n_auction_after_entry": None,
            "reason": "settlement window is not inside the calendar",
        }, 0
    entry_day = days[exit_index - 3]
    lo = days[exit_index - 5]
    hi = _window_end(days, exit_index, spec["exit"])
    if hi is None:
        return {
            "amount": None,
            "known": 0,
            "n_issues": 0,
            "reason": "E+1 is not defined",
        }, 0
    window = auctions.loc[(auctions["issue_date"] >= lo) & (auctions["issue_date"] <= hi)]
    nominal = window.loc[window["security_type"].isin(["Note", "Bond"])]
    large = nominal.loc[nominal["offering_amt"] >= OFFERING_MIN_USD]
    unknown = int((large["duration"].isna() & large["offering_amt"].notna()).sum())
    usable = large.loc[large["duration"].notna() & large["offering_amt"].notna()]
    usable = usable.loc[usable["auction_date"] <= hi]
    n_after = int((usable["auction_date"] > entry_day).sum()) if len(usable) else 0
    amount = float((usable["offering_amt"] * usable["duration"]).sum()) if len(usable) else 0.0
    return {
        "amount": amount,
        "known": 1,
        "n_issues": len(usable),
        "n_below_1bn": int(len(nominal) - len(large)),
        "n_auction_after_entry": n_after,
        "entry_date": entry_day.isoformat(),
        "issue_from": lo.isoformat(),
        "issue_to": hi.isoformat(),
    }, unknown


def causal_amounts(
    months: list[dict[str, Any]],
    auctions: pd.DataFrame,
    calendar: list[date],
) -> dict[str, dict[str, float | int | None]]:
    """Issuance DV01 proxy for the sample and for the 2009 warm-up.

    Sample months use the amended trading calendar. Months from 2009-01 through
    2010-05 use the synthetic business calendar, so June 2010 already has twelve
    earlier classified months. The DV01 proxy is ``offering_amt * duration``.
    """
    out: dict[str, dict[str, float | int | None]] = {}
    unknown_tenors = 0
    warmup_days = synthetic_business_days(WARMUP_START, WARMUP_LAST_MONTH)
    for spec in _month_rows(warmup_days, WARMUP_FIRST_MONTH, WARMUP_LAST_MONTH):
        record, unknown = _issuance_one(spec, warmup_days, auctions)
        unknown_tenors += unknown
        out[str(spec["month"])] = record
    for spec in months:
        record, unknown = _issuance_one(spec, calendar, auctions)
        unknown_tenors += unknown
        out[str(spec["month"])] = record
    out["_unknown_tenor_rows"] = {
        "amount": None,
        "known": unknown_tenors,
        "n_issues": unknown_tenors,
    }
    return out


def trailing_median_flag(values: list[float | None], min_history: int) -> list[bool | None]:
    """Above the median of earlier finite values. The current value is not in the median.

    Returns True, False, or None when fewer than ``min_history`` earlier values exist
    or the current value is missing. A tie (equal to the median) is False: the rule is
    strictly above.
    """
    history: list[float] = []
    flags: list[bool | None] = []
    for value in values:
        if len(history) >= min_history and value is not None and math.isfinite(value):
            flags.append(bool(value > float(np.median(np.asarray(history, dtype=np.float64)))))
        else:
            flags.append(None)
        if value is not None and math.isfinite(value):
            history.append(float(value))
    return flags


def realised_vol(
    trades: list[dict[str, Any]],
    calendar: list[date],
    quotes: dict[tuple[date, int, str], Quote],
) -> dict[str, float | None]:
    """Trailing 20-day close-to-close realised vol of the entry contract, known at entry.

    Each daily return uses that same contract on two consecutive regular sessions and the
    15:00 clock. A missing price or the vendor gap makes the month's vol missing.
    The vol is the sample standard deviation of the 20 price-bps returns, not annualised.
    """
    index = {day: i for i, day in enumerate(calendar)}
    out: dict[str, float | None] = {}
    for row in trades:
        if row["hold"] != 3 or row["clock"] != "15:00" or row["root"] != "ZN":
            continue
        entry = date.fromisoformat(row["entry_date"])
        start = index[entry] - RV_DAYS
        if start < 0:
            out[row["month"]] = None
            continue
        instrument_id = int(row["instrument_id"])
        symbol = str(row["symbol"])
        returns: list[float] = []
        failed = False
        for step in range(start, index[entry]):
            prev_day = calendar[step]
            day = calendar[step + 1]
            if crosses_vendor_gap(prev_day, day):
                failed = True
                break
            prev_quote = quotes.get((prev_day, instrument_id, symbol))
            day_quote = quotes.get((day, instrument_id, symbol))
            if prev_quote is None or day_quote is None:
                failed = True
                break
            returns.append(price_return_pbps(prev_quote.price, day_quote.price))
        if failed or len(returns) != RV_DAYS:
            out[row["month"]] = None
            continue
        out[row["month"]] = float(np.std(np.asarray(returns, dtype=np.float64), ddof=1))
    return out


def extreme_month(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Leave-one-out mean after dropping the month with the largest absolute net.

    This is a description of influence, not a sample that was selected for the headline.
    """
    if len(rows) < 3:
        return {"month": None}
    nets = np.asarray([row["net_pbps"] for row in rows], dtype=np.float64)
    pick = int(np.argmax(np.abs(nets)))
    kept = [row for i, row in enumerate(rows) if i != pick]
    stats_ = subset_stats(kept)
    return {
        "month": rows[pick]["month"],
        "net_pbps": float(nets[pick]),
        "mean_net_pbps_without": stats_["mean_net_pbps"],
        "nw_t_without": stats_["nw_t"],
        "n_months_without": stats_["n_months"],
    }


def subset_stats(
    rows: list[dict[str, Any]], *, stress: bool = False
) -> dict[str, float | int | None]:
    """Headline stats of a primary-trade slice. ``stress`` uses the 1.5-tick net."""
    if not rows:
        return summarise(
            np.asarray([], dtype=np.float64),
            np.asarray([], dtype=np.float64),
            np.asarray([], dtype=np.float64),
            DURATION["ZN"],
        )
    net_key = "net_stress_pbps" if stress else "net_pbps"
    cost_key = "cost_stress_pbps" if stress else "cost_pbps"
    return summarise(
        np.asarray([row[net_key] for row in rows], dtype=np.float64),
        np.asarray([row["gross_pbps"] for row in rows], dtype=np.float64),
        np.asarray([row[cost_key] for row in rows], dtype=np.float64),
        DURATION["ZN"],
    )


def _hold_prices(
    root: str,
    entry_day: date,
    exit_day: date,
    clock: str,
    *,
    fronts: dict[tuple[str, date], tuple[int, str]],
    seconds: dict[tuple[str, date], tuple[int, str]],
    expiries: dict[tuple[int, str], date],
    last_business: dict[tuple[int, int], date],
    quotes: dict[tuple[date, int, str], Quote],
    ticks: dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]],
) -> tuple[float, float] | None:
    """Gross and cost price bps of one hold, or None when the chosen contract has no price."""
    held = choose_contract(
        root,
        entry_day,
        exit_day,
        fronts,
        seconds,
        expiries=expiries,
        last_business=last_business,
    )
    if held.instrument_id is None or held.symbol is None or held.slot not in {"front", "second"}:
        return None
    entry_quote = quotes.get((entry_day, held.instrument_id, held.symbol))
    exit_quote = quotes.get((exit_day, held.instrument_id, held.symbol))
    if entry_quote is None or exit_quote is None:
        return None
    tick = tick_on(ticks, held.instrument_id, held.symbol, entry_day)
    gross = price_return_pbps(entry_quote.price, exit_quote.price)
    cost = cost_pbps(entry_quote.price, tick, POINT_VALUE_USD[root], 1.0)
    if not (math.isfinite(gross) and math.isfinite(cost)):
        return None
    return gross, cost


def other_day_placebo(
    months: list[dict[str, Any]],
    *,
    fronts: dict[tuple[str, date], tuple[int, str]],
    seconds: dict[tuple[str, date], tuple[int, str]],
    expiries: dict[tuple[int, str], date],
    last_business: dict[tuple[int, int], date],
    quotes: dict[tuple[date, int, str], Quote],
    ticks: dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]],
) -> dict[str, Any]:
    """Mean, by month, of 3-day ZN longs ending on interior days.

    End sessions run from the 6th trading day of the month through ``E-6`` inclusive.
    The return days therefore do not include the last three trading days and do not
    include the first three. Windows inside a month overlap; the month contributes
    their mean, and the Newey-West t is across months. The contract rule matches the
    primary. Gross and net are both kept: amendment 4 judges the placebo on gross.
    """
    gross_by: dict[str, list[float]] = {"development": [], "validation": []}
    net_by: dict[str, list[float]] = {"development": [], "validation": []}
    detail: list[dict[str, Any]] = []
    dropped = 0
    for spec in months:
        days: list[date] = spec["month_days"]
        n_days = len(days)
        first = 5
        last = n_days - 1 - 6
        window_gross: list[float] = []
        window_net: list[float] = []
        if last >= first:
            for end_offset in range(first, last + 1):
                entry_day = days[end_offset - 3]
                exit_day = days[end_offset]
                if crosses_vendor_gap(entry_day, exit_day):
                    dropped += 1
                    continue
                priced = _hold_prices(
                    "ZN",
                    entry_day,
                    exit_day,
                    "15:00",
                    fronts=fronts,
                    seconds=seconds,
                    expiries=expiries,
                    last_business=last_business,
                    quotes=quotes,
                    ticks=ticks,
                )
                if priced is None:
                    dropped += 1
                    continue
                gross, cost = priced
                window_gross.append(gross)
                window_net.append(gross - cost)
        if window_gross:
            mean_gross = float(np.mean(np.asarray(window_gross, dtype=np.float64)))
            mean_net = float(np.mean(np.asarray(window_net, dtype=np.float64)))
            gross_by[spec["window"]].append(mean_gross)
            net_by[spec["window"]].append(mean_net)
            detail.append(
                {
                    "month": spec["month"],
                    "window": spec["window"],
                    "n_windows": len(window_gross),
                    "mean_gross_pbps": mean_gross,
                    "mean_net_pbps": mean_net,
                }
            )
    out: dict[str, Any] = {"windows_dropped": dropped, "months": detail}
    for name in ("development", "validation"):
        gross = np.asarray(gross_by[name], dtype=np.float64)
        net = np.asarray(net_by[name], dtype=np.float64)
        t_gross = nw_t(gross) if gross.size else math.nan
        t_net = nw_t(net) if net.size else math.nan
        out[name] = {
            "n_months": int(gross.size),
            "mean_gross_pbps": None if gross.size == 0 else float(gross.mean()),
            "mean_gross_bp": None if gross.size == 0 else float(gross.mean() / DURATION["ZN"]),
            "gross_nw_t": None if not math.isfinite(t_gross) else float(t_gross),
            "mean_net_pbps": None if net.size == 0 else float(net.mean()),
            "mean_net_bp": None if net.size == 0 else float(net.mean() / DURATION["ZN"]),
            "nw_t": None if not math.isfinite(t_net) else float(t_net),
            "nw_lag": int(nw_lag(int(gross.size))) if gross.size else None,
            "hit_rate": None if net.size == 0 else float(np.mean(net > 0.0)),
        }
    return out


def reversal_placebo(
    months: list[dict[str, Any]],
    calendar: list[date],
    *,
    fronts: dict[tuple[str, date], tuple[int, str]],
    seconds: dict[tuple[str, date], tuple[int, str]],
    expiries: dict[tuple[int, str], date],
    last_business: dict[tuple[int, int], date],
    quotes: dict[tuple[date, int, str], Quote],
    ticks: dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]],
) -> dict[str, Any]:
    """Three-day ZN long over the first three trading days of the next month.

    Entry is the month-end clock, exit is three trading sessions later, in the contract
    chosen by the first-notice rule. A hold whose exit sits in another window is dropped
    and is not reassigned: December 2018 must not put January 2019 prices into development.
    """
    index = {day: i for i, day in enumerate(calendar)}
    by_window: dict[str, list[float]] = {"development": [], "validation": []}
    excluded: list[dict[str, str]] = []
    months_out: list[dict[str, Any]] = []
    for spec in months:
        exit_day: date = spec["exit"]
        exit_index = index[exit_day]
        if exit_index + 3 >= len(calendar):
            excluded.append(
                {
                    "month": spec["month"],
                    "reason": "exit of the next-month hold is outside the extract",
                }
            )
            continue
        next_exit = calendar[exit_index + 3]
        if window_of(next_exit) != spec["window"]:
            excluded.append(
                {
                    "month": spec["month"],
                    "reason": "next-month hold crosses a development/validation boundary",
                }
            )
            continue
        if crosses_vendor_gap(exit_day, next_exit):
            excluded.append(
                {
                    "month": spec["month"],
                    "reason": "reversal hold contains the 2014-10-03 gap",
                }
            )
            continue
        priced = _hold_prices(
            "ZN",
            exit_day,
            next_exit,
            "15:00",
            fronts=fronts,
            seconds=seconds,
            expiries=expiries,
            last_business=last_business,
            quotes=quotes,
            ticks=ticks,
        )
        if priced is None:
            excluded.append(
                {
                    "month": spec["month"],
                    "reason": "missing price for the chosen contract over the next three sessions",
                }
            )
            continue
        gross, cost = priced
        net = gross - cost
        held = choose_contract(
            "ZN",
            exit_day,
            next_exit,
            fronts,
            seconds,
            expiries=expiries,
            last_business=last_business,
        )
        by_window[spec["window"]].append(net)
        months_out.append(
            {
                "month": spec["month"],
                "window": spec["window"],
                "entry_date": exit_day.isoformat(),
                "exit_date": next_exit.isoformat(),
                "symbol": held.symbol,
                "net_pbps": net,
                "gross_pbps": gross,
            }
        )
    out: dict[str, Any] = {"excluded": excluded, "months": months_out}
    for name, series in by_window.items():
        arr = np.asarray(series, dtype=np.float64)
        t_stat = nw_t(arr) if arr.size else math.nan
        out[name] = {
            "n_months": int(arr.size),
            "mean_net_pbps": None if arr.size == 0 else float(arr.mean()),
            "mean_net_bp": None if arr.size == 0 else float(arr.mean() / DURATION["ZN"]),
            "mean_gross_pbps": None
            if not months_out
            else float(np.mean([row["gross_pbps"] for row in months_out if row["window"] == name])),
            "nw_t": None if not math.isfinite(t_stat) else float(t_stat),
            "nw_lag": int(nw_lag(int(arr.size))) if arr.size else None,
            "hit_rate": None if arr.size == 0 else float(np.mean(arr > 0.0)),
        }
    return out


def daily_profile(
    months: list[dict[str, Any]],
    calendar: list[date],
    *,
    fronts: dict[tuple[str, date], tuple[int, str]],
    seconds: dict[tuple[str, date], tuple[int, str]],
    expiries: dict[tuple[int, str], date],
    last_business: dict[tuple[int, int], date],
    quotes: dict[tuple[date, int, str], Quote],
) -> dict[str, Any]:
    """Mean gross close-to-close ZN return of each day from E-9 through E+3.

    Day ``E+k`` is the return from the previous trading session to that session, in the
    contract the first-notice rule would hold over that one day, at 15:00. Cost is not
    charged. A point with ``k > 0`` whose session lies in the other window is dropped
    rather than moved, so development statistics do not read validation prices.
    """
    buckets: dict[str, dict[int, list[float]]] = {
        "development": {k: [] for k in PROFILE_OFFSETS},
        "validation": {k: [] for k in PROFILE_OFFSETS},
    }
    dropped = 0
    dropped_boundary = 0
    for spec in months:
        end_index = int(spec["exit_index"])
        for offset in PROFILE_OFFSETS:
            day_index = end_index + offset
            prev_index = day_index - 1
            if prev_index < 0 or day_index >= len(calendar):
                dropped += 1
                continue
            prev_day = calendar[prev_index]
            day = calendar[day_index]
            if offset > 0 and window_of(day) != spec["window"]:
                dropped_boundary += 1
                continue
            if crosses_vendor_gap(prev_day, day):
                dropped += 1
                continue
            held = choose_contract(
                "ZN",
                prev_day,
                day,
                fronts,
                seconds,
                expiries=expiries,
                last_business=last_business,
            )
            if held.instrument_id is None or held.symbol is None:
                dropped += 1
                continue
            prev_quote = quotes.get((prev_day, held.instrument_id, held.symbol))
            day_quote = quotes.get((day, held.instrument_id, held.symbol))
            if prev_quote is None or day_quote is None:
                dropped += 1
                continue
            gross = price_return_pbps(prev_quote.price, day_quote.price)
            if not math.isfinite(gross):
                dropped += 1
                continue
            buckets[spec["window"]][offset].append(gross)
    out: dict[str, Any] = {
        "points_dropped": dropped,
        "points_dropped_window_boundary": dropped_boundary,
    }
    for name, offsets in buckets.items():
        block: dict[str, Any] = {}
        for offset, series in offsets.items():
            arr = np.asarray(series, dtype=np.float64)
            t_stat = nw_t(arr) if arr.size else math.nan
            label = f"E{offset:+d}"
            block[label] = {
                "n_months": int(arr.size),
                "mean_gross_pbps": None if arr.size == 0 else float(arr.mean()),
                "mean_gross_bp": None if arr.size == 0 else float(arr.mean() / DURATION["ZN"]),
                "nw_t": None if not math.isfinite(t_stat) else float(t_stat),
            }
        out[name] = block
    return out


def close_window_returns(
    calendar: list[date],
    fronts: dict[tuple[str, date], tuple[int, str]],
    quotes_15: dict[tuple[date, int, str], Quote],
    quotes_16: dict[tuple[date, int, str], Quote],
) -> dict[date, float]:
    """15:00 to 16:00 gross price bps of the session's front, when both clocks are real.

    An early stop makes the two clocks the same last trade. Those sessions are omitted
    so a zero is not treated as a close-window return.
    """
    out: dict[date, float] = {}
    for day in calendar:
        front = fronts.get(("ZN", day))
        if front is None:
            continue
        q15 = quotes_15.get((day, front[0], front[1]))
        q16 = quotes_16.get((day, front[0], front[1]))
        if q15 is None or q16 is None or q15.early or q16.early:
            continue
        if q16.bar_ts <= q15.bar_ts:
            continue
        ret = price_return_pbps(q15.price, q16.price)
        if math.isfinite(ret):
            out[day] = ret
    return out


def conditioner_h_e4(
    primary: list[dict[str, Any]],
    months: list[dict[str, Any]],
    close_returns: dict[date, float],
) -> dict[str, Any]:
    """Month-end 15:00-16:00 return minus the mean of the same window on other days.

    Other days are the rest of the same calendar month. One difference per month, then
    a Newey-West t across development months. The Holm test uses that difference.
    """
    by_month_days = {spec["month"]: spec["month_days"] for spec in months}
    diffs: list[float] = []
    month_rows: list[dict[str, Any]] = []
    for row in primary:
        if row["window"] != "development":
            continue
        exit_day = date.fromisoformat(row["exit_date"])
        if exit_day not in close_returns:
            continue
        others = [
            close_returns[day]
            for day in by_month_days[row["month"]]
            if day != exit_day and day in close_returns
        ]
        if not others:
            continue
        diff = close_returns[exit_day] - float(np.mean(np.asarray(others, dtype=np.float64)))
        diffs.append(diff)
        month_rows.append(
            {
                "month": row["month"],
                "month_end_pbps": close_returns[exit_day],
                "other_days_pbps": float(np.mean(np.asarray(others, dtype=np.float64))),
                "diff_pbps": diff,
            }
        )
    arr = np.asarray(diffs, dtype=np.float64)
    t_stat = nw_t(arr) if arr.size else math.nan
    return {
        "name": "H-E4",
        "definition": (
            "15:00 to 16:00 gross price bps on E_m minus the mean of that window on other "
            "regular days of the same month. Early closes omitted. Development only."
        ),
        "n_months": int(arr.size),
        "mean_diff_pbps": None if arr.size == 0 else float(arr.mean()),
        "mean_month_end_pbps": None
        if not month_rows
        else float(np.mean([row["month_end_pbps"] for row in month_rows])),
        "mean_other_days_pbps": None
        if not month_rows
        else float(np.mean([row["other_days_pbps"] for row in month_rows])),
        "nw_t": None if not math.isfinite(t_stat) else float(t_stat),
        "p_value": None if not math.isfinite(t_stat) else two_sided_p(t_stat),
        "months": month_rows,
    }


def group_difference(
    rows: list[dict[str, Any]],
    flag_key: str,
    value_key: str,
) -> dict[str, float | int | None]:
    """High minus low on a development slice, with a HAC t. Unflagged rows are dropped."""
    usable = [
        row for row in rows if row.get(flag_key) is not None and row["window"] == "development"
    ]
    high = [row for row in usable if row[flag_key] is True]
    low = [row for row in usable if row[flag_key] is False]
    y = np.asarray([row[value_key] for row in usable], dtype=np.float64)
    flag = np.asarray([1.0 if row[flag_key] else 0.0 for row in usable], dtype=np.float64)
    diff, t_stat, n = hac_diff(y, flag)
    return {
        "n": n,
        "n_high": len(high),
        "n_low": len(low),
        "mean_high": None if not high else float(np.mean([row[value_key] for row in high])),
        "mean_low": None if not low else float(np.mean([row[value_key] for row in low])),
        "diff": None if not math.isfinite(diff) else diff,
        "nw_t": None if not math.isfinite(t_stat) else t_stat,
        "p_value": None if not math.isfinite(t_stat) else two_sided_p(t_stat),
    }


def robustness(primary: list[dict[str, Any]]) -> dict[str, Any]:
    """Pre-registered slices of the primary trade. These are not family cells."""
    dev = [row for row in primary if row["window"] == "development"]
    val = [row for row in primary if row["window"] == "validation"]

    def years(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        found = sorted({row["exit_date"][:4] for row in rows})
        out = []
        for year in found:
            block = [row for row in rows if row["exit_date"].startswith(year)]
            stats_ = subset_stats(block)
            stats_["year"] = year
            out.append(stats_)
        return out

    def split(rows: list[dict[str, Any]], pred: Any) -> dict[str, Any]:
        yes = [row for row in rows if pred(row)]
        no = [row for row in rows if not pred(row)]
        return {"yes": subset_stats(yes), "no": subset_stats(no)}

    return {
        "by_year": {"development": years(dev), "validation": years(val)},
        "y2010_2014": subset_stats([row for row in dev if row["exit_date"] <= "2014-12-31"]),
        "y2015_2018": subset_stats(
            [row for row in dev if "2015-01-01" <= row["exit_date"] <= "2018-12-31"]
        ),
        "quarter_months_development": split(dev, lambda row: row["quarter_month"]),
        "roll_crossed_development": split(dev, lambda row: row["roll_crossed"]),
        "roll_crossed_validation": split(val, lambda row: row["roll_crossed"]),
        "cost_1_5_tick": {
            "development": subset_stats(dev, stress=True),
            "validation": subset_stats(val, stress=True),
            "note": "1.5 ticks plus the same USD 2.50 fee, at each month's entry price",
        },
        "drop_fomc_or_payrolls": {
            "development": subset_stats(
                [row for row in dev if not (row["fomc_inside"] or row["payrolls_inside"])]
            ),
            "validation": subset_stats(
                [row for row in val if not (row["fomc_inside"] or row["payrolls_inside"])]
            ),
            "n_dropped_development": int(
                sum(row["fomc_inside"] or row["payrolls_inside"] for row in dev)
            ),
            "n_dropped_validation": int(
                sum(row["fomc_inside"] or row["payrolls_inside"] for row in val)
            ),
        },
        "drop_early_clock": {
            "development": subset_stats(
                [row for row in dev if not (row["early_entry"] or row["early_exit"])]
            ),
            "validation": subset_stats(
                [row for row in val if not (row["early_entry"] or row["early_exit"])]
            ),
        },
        "influence": {
            "development": extreme_month(dev),
            "validation": extreme_month(val),
        },
        "mdp2_vs_later_development": split(dev, lambda row: row["mdp2_entry"]),
    }


def roll_completion(
    months: list[dict[str, Any]],
    excluded: list[dict[str, str]],
    calendar: list[date],
    fronts: dict[tuple[str, date], tuple[int, str]],
    quotes: dict[tuple[date, int, str], Quote],
    *,
    ticks: dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]],
    primary: list[dict[str, Any]],
) -> dict[str, Any]:
    """Exploratory: price a roll month in the contract that is front at the exit.

    The pre-registered contract is the entry-session front. After the roll that contract
    leaves the front/second panel, so the month is missing. This variant instead holds
    the exit-session front, which was the second contract on the entry day, from the
    entry clock to the exit clock. It is not the pre-registered trade and is not in the
    kill criteria.
    """
    index = {day: i for i, day in enumerate(calendar)}
    missing = {row["month"] for row in excluded}
    by_spec = {spec["month"]: spec for spec in months}
    filled: list[dict[str, Any]] = []
    still_missing: list[dict[str, str]] = []
    for month in sorted(missing):
        spec = by_spec[month]
        exit_day: date = spec["exit"]
        entry_day = calendar[index[exit_day] - 3]
        front = fronts.get(("ZN", exit_day))
        if front is None:
            still_missing.append({"month": month, "reason": "no front on the exit session"})
            continue
        entry_quote = quotes.get((entry_day, front[0], front[1]))
        exit_quote = quotes.get((exit_day, front[0], front[1]))
        if entry_quote is None or exit_quote is None:
            still_missing.append(
                {"month": month, "reason": "exit-session front has no price on entry or exit"}
            )
            continue
        tick = tick_on(ticks, front[0], front[1], entry_day)
        gross = price_return_pbps(entry_quote.price, exit_quote.price)
        cost = cost_pbps(entry_quote.price, tick, POINT_VALUE_USD["ZN"], 1.0)
        if not (math.isfinite(gross) and math.isfinite(cost)):
            still_missing.append({"month": month, "reason": "tick or price missing"})
            continue
        filled.append(
            {
                "month": month,
                "window": spec["window"],
                "symbol": front[1],
                "entry_date": entry_day.isoformat(),
                "exit_date": exit_day.isoformat(),
                "gross_pbps": gross,
                "cost_pbps": cost,
                "net_pbps": gross - cost,
            }
        )
    combined = [
        {
            "window": row["window"],
            "net_pbps": row["net_pbps"],
            "gross_pbps": row["gross_pbps"],
            "cost_pbps": row["cost_pbps"],
        }
        for row in primary
    ] + filled

    def _stats(rows: list[dict[str, Any]], window: str) -> dict[str, float | int | None]:
        block = [row for row in rows if row["window"] == window]
        return summarise(
            np.asarray([row["net_pbps"] for row in block], dtype=np.float64),
            np.asarray([row["gross_pbps"] for row in block], dtype=np.float64),
            np.asarray([row["cost_pbps"] for row in block], dtype=np.float64),
            DURATION["ZN"],
        )

    return {
        "label": "EXPLORATORY",
        "definition": (
            "Months the pre-registered contract cannot exit, repriced in the exit session's "
            "front contract from the entry clock to the exit clock. Not used for the kill criteria."
        ),
        "filled_months": filled,
        "still_missing": still_missing,
        "filled_only": {
            "development": _stats(filled, "development"),
            "validation": _stats(filled, "validation"),
        },
        "combined_with_primary": {
            "development": _stats(combined, "development"),
            "validation": _stats(combined, "validation"),
        },
    }


def kill_verdict(
    primary_stats: dict[str, dict[str, float | int | None]],
    placebo: dict[str, Any],
) -> dict[str, Any]:
    """Apply the three kill criteria this study can see. Holdout data are absent."""
    dev = primary_stats["development"]
    val = primary_stats["validation"]
    dev_mean = float(dev["mean_net_pbps"] or 0.0)
    dev_t = float(dev["nw_t"] or 0.0)
    val_mean = float(val["mean_net_pbps"] or 0.0)
    dev_gross = float(dev["mean_gross_pbps"] or 0.0)
    val_gross = float(val["mean_gross_pbps"] or 0.0)
    k1 = not (dev_mean > 0.0 and dev_t >= 2.0)
    k2 = not (val_mean > 0.0)
    plac = placebo["development"]["other_days"]
    plac_gross = plac["mean_gross_pbps"]
    plac_t = plac["gross_nw_t"]
    half = 0.5 * dev_gross
    k3 = bool(
        plac_gross is not None and plac_t is not None and plac_gross >= half and plac_t >= 2.0
    )
    val_plac = placebo["validation"]["other_days"]
    val_half = 0.5 * val_gross
    k3_validation = bool(
        val_plac["mean_gross_pbps"] is not None
        and val_plac["gross_nw_t"] is not None
        and val_plac["mean_gross_pbps"] >= val_half
        and val_plac["gross_nw_t"] >= 2.0
    )
    overall = "reject" if k1 or k2 or k3 else "passes_pending_holdout"
    return {
        "development": {
            "verdict": "reject" if k1 else "pass",
            "mean_net_pbps": dev["mean_net_pbps"],
            "nw_t": dev["nw_t"],
            "rule": "reject if mean net price bps <= 0 or Newey-West t < 2",
        },
        "validation": {
            "verdict": "reject" if k2 else "pass",
            "mean_net_pbps": val["mean_net_pbps"],
            "nw_t": val["nw_t"],
            "rule": "reject if mean net price bps <= 0",
        },
        "placebo": {
            "verdict": "reject" if k3 else "pass",
            "window": "development",
            "month_end_mean_gross_pbps": dev["mean_gross_pbps"],
            "half_month_end_mean_gross_pbps": half,
            "other_days_mean_gross_pbps": plac_gross,
            "other_days_gross_nw_t": plac_t,
            "other_days_mean_net_pbps": plac["mean_net_pbps"],
            "other_days_nw_t": plac["nw_t"],
            "rule": (
                "reject if the other-days 3-day hold earns at least half the development "
                "month-end mean gross and its gross Newey-West t is at least 2. "
                "Development decides. Net is reported and is not the kill."
            ),
        },
        "placebo_validation_diagnostic": {
            "would_reject": k3_validation,
            "month_end_mean_gross_pbps": val["mean_gross_pbps"],
            "half_month_end_mean_gross_pbps": val_half,
            "other_days_mean_gross_pbps": val_plac["mean_gross_pbps"],
            "other_days_gross_nw_t": val_plac["gross_nw_t"],
            "other_days_mean_net_pbps": val_plac["mean_net_pbps"],
            "note": (
                "Not a fourth kill. Gross is compared with gross, on validation, and "
                "does not decide the verdict."
            ),
        },
        "holdout": {
            "verdict": "not_run",
            "reason": "Every session from 2022-07-01 on is absent from the extract.",
        },
        "overall": overall,
    }


def json_ready(value: Any) -> Any:
    """Recursively replace numpy and date values with JSON types."""
    if isinstance(value, dict):
        return {str(key): json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_ready(item) for item in value]
    return _json_scalar(value)


def _json_scalar(value: Any) -> Any:
    """One numpy or date value as a JSON scalar. Other objects pass through."""
    if isinstance(value, (np.floating, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, date):
        return value.isoformat()
    return value


def plot_profile(profile: dict[str, Any], path: Path) -> None:
    """Average gross daily price-bps return around month-end, one line per window."""
    fig, ax = plt.subplots(figsize=(9.0, 4.8))
    offsets = list(PROFILE_OFFSETS)
    labels = [f"E{k:+d}" for k in offsets]
    for name, color in (("development", "#1f4e79"), ("validation", "#c65911")):
        means = [profile[name][label]["mean_gross_pbps"] or 0.0 for label in labels]
        ax.plot(offsets, means, marker="o", color=color, label=name)
    ax.axhline(0.0, color="black", linewidth=0.6)
    ax.axvline(0.0, color="grey", linewidth=0.6, linestyle="--")
    ax.set_xticks(offsets)
    ax.set_xticklabels(labels, rotation=45, ha="right")
    ax.set_xlabel("Trading day relative to the month-end session")
    ax.set_ylabel("Mean gross return (price bps)")
    ax.set_title("ZN close-to-close return around month-end, 15:00 New York")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def plot_cumulative(primary: list[dict[str, Any]], path: Path) -> None:
    """Cumulative sum of monthly net price bps, development and validation apart."""
    fig, axes = plt.subplots(1, 2, figsize=(10.0, 4.4), sharey=True)
    for ax, name in zip(axes, ("development", "validation"), strict=True):
        rows = [row for row in primary if row["window"] == name]
        dates = [date.fromisoformat(row["exit_date"]) for row in rows]
        cum = np.cumsum([row["net_pbps"] for row in rows])
        ax.plot(dates, cum, color="#1f4e79")
        ax.axhline(0.0, color="black", linewidth=0.6)
        ax.set_title(name)
        ax.set_ylabel("Cumulative net (price bps)" if name == "development" else "")
        ax.tick_params(axis="x", rotation=45)
    fig.suptitle("Primary trade: long ZN from E-3 to E, net of one tick plus USD 2.50")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def check_arithmetic() -> None:
    """Known values for the lag, Holm, cost, basket identity and the HAC match."""
    if nw_lag(100) != 4:
        msg = "nw_lag(100) must be 4"
        raise RuntimeError(msg)
    if nw_lag(103) != 4:
        msg = "nw_lag(103) must be 4"
        raise RuntimeError(msg)
    adjusted = holm_adjust(np.asarray([0.01, 0.04, 0.03], dtype=np.float64))
    if not np.allclose(adjusted, [0.03, 0.06, 0.06]):
        msg = f"Holm example failed: {adjusted}"
        raise RuntimeError(msg)
    price, tick, point = 128.0, 1.0 / 64.0, 1000.0
    expected = 1e4 * (tick + FEE_USD / point) / price
    if abs(cost_pbps(price, tick, point) - expected) > 1e-12:
        msg = "cost identity failed"
        raise RuntimeError(msg)
    # Yield bp is price bps over duration, and the basket scale is consistent.
    d_harm = harmonic_duration()
    gross_bp = float(np.mean([10.0 / DURATION[root] for root in BASKET_ROOTS]))
    gross_pbps = sum((10.0 / DURATION[root]) for root in BASKET_ROOTS) / sum(
        1.0 / DURATION[root] for root in BASKET_ROOTS
    )
    if abs(gross_bp * d_harm - gross_pbps) > 1e-9:
        msg = "basket duration identity failed"
        raise RuntimeError(msg)
    series = np.asarray([1.0, -0.5, 0.25, 0.5, -0.25, 0.75, 0.1, -0.2, 0.4], dtype=np.float64)
    manual = nw_t(series)
    fitted = sm.OLS(series, np.ones(series.size)).fit(
        cov_type="HAC", cov_kwds={"maxlags": nw_lag(series.size), "use_correction": False}
    )
    if abs(manual - float(fitted.tvalues[0])) > 1e-8:
        msg = "Newey-West t does not match statsmodels HAC"
        raise RuntimeError(msg)
    notice = first_notice_day(date(2021, 6, 18), {(2021, 5): date(2021, 5, 28)})
    if notice != date(2021, 5, 28):
        msg = "first notice of a June expiry must be the last business day of May"
        raise RuntimeError(msg)
    # Placebo end dates stay off the last three and the first three trading days.
    n_days = 22
    ends = list(range(5, (n_days - 1 - 6) + 1))
    if ends[0] != 5 or ends[-1] != 15:
        msg = "placebo end range failed"
        raise RuntimeError(msg)
    primary_days = {19, 20, 21}
    for end in ends:
        covered = {end - 2, end - 1, end}
        if covered & primary_days:
            msg = "placebo window overlaps the month-end return days"
            raise RuntimeError(msg)


def decides_to_trade(entry: date, exit_: date, calendar: list[date], month_ends: set[date]) -> bool:
    """Calendar decision: ``exit_`` is a month-end and ``entry`` is three sessions earlier.

    The function takes no prices. A bar can change the fill and cannot change this bit.
    """
    index = {day: i for i, day in enumerate(calendar)}
    if exit_ not in month_ends or entry not in index or exit_ not in index:
        return False
    return index[exit_] - index[entry] == 3


def check_causal(
    bars: pd.DataFrame,
    primary: list[dict[str, Any]],
    months: list[dict[str, Any]],
    calendar: list[date],
) -> dict[str, Any]:
    """Corrupt every bar after the entry minute. Entry price and the decision stay put.

    The exit price is recomputed from the corrupted bars and must move, otherwise the
    corruption did not reach the exit and the check would be vacuous.
    """
    check_arithmetic()
    indexed: dict[tuple[date, int, str], pd.DataFrame] = {}
    for key, group in bars.groupby(["session_date", "instrument_id", "symbol"], sort=False):
        indexed[(key[0], int(key[1]), str(key[2]))] = group
    month_ends = {spec["exit"] for spec in months}
    n_entry = 0
    n_decision = 0
    n_exit_moved = 0
    example: dict[str, Any] | None = None
    for row in primary:
        entry_day = date.fromisoformat(row["entry_date"])
        exit_day = date.fromisoformat(row["exit_date"])
        key_e = (entry_day, int(row["instrument_id"]), str(row["symbol"]))
        key_x = (exit_day, int(row["instrument_id"]), str(row["symbol"]))
        parts = [indexed[key] for key in (key_e, key_x) if key in indexed]
        if not parts:
            continue
        frame = pd.concat(parts, ignore_index=True)
        entry_ts = pd.Timestamp(row["entry_bar_ts"])
        decision_before = decides_to_trade(entry_day, exit_day, calendar, month_ends)
        original_entry = last_before(
            frame.loc[frame["session_date"].eq(entry_day)], CLOCK_MINUTE["15:00"]
        )
        corrupted = frame.copy()
        corrupted.loc[corrupted["ts"] > entry_ts, "close"] = -1.0
        rebuilt_entry = last_before(
            corrupted.loc[corrupted["session_date"].eq(entry_day)], CLOCK_MINUTE["15:00"]
        )
        decision_after = decides_to_trade(entry_day, exit_day, calendar, month_ends)
        if len(original_entry) != 1 or len(rebuilt_entry) != 1:
            msg = f"causal check could not price {row['month']}"
            raise RuntimeError(msg)
        if float(original_entry["close"].iloc[0]) != float(rebuilt_entry["close"].iloc[0]):
            msg = f"entry price moved after corrupting later bars in {row['month']}"
            raise RuntimeError(msg)
        if abs(float(original_entry["close"].iloc[0]) - float(row["entry_px"])) > 1e-9:
            msg = f"stored entry price does not match the bar close in {row['month']}"
            raise RuntimeError(msg)
        if not decision_before or decision_before != decision_after:
            msg = f"trade decision changed in {row['month']}"
            raise RuntimeError(msg)
        rebuilt_exit = last_before(
            corrupted.loc[corrupted["session_date"].eq(exit_day)], CLOCK_MINUTE["15:00"]
        )
        exit_moved = len(rebuilt_exit) == 1 and float(rebuilt_exit["close"].iloc[0]) == -1.0
        if not exit_moved:
            msg = f"corrupting post-entry bars did not change the exit in {row['month']}"
            raise RuntimeError(msg)
        n_entry += 1
        n_decision += 1
        n_exit_moved += 1
        if example is None:
            example = {
                "month": row["month"],
                "entry_px": row["entry_px"],
                "entry_bar_ts": row["entry_bar_ts"],
                "exit_px": row["exit_px"],
                "exit_px_after_corruption": -1.0,
                "decision_to_trade": True,
            }
    if n_entry == 0:
        msg = "causal self-check did not run on any month"
        raise RuntimeError(msg)
    return {
        "n_months_checked": n_entry,
        "n_entry_price_unchanged": n_entry,
        "n_decision_unchanged": n_decision,
        "n_exit_price_changed": n_exit_moved,
        "rule": (
            "Bars with ts strictly after the entry bar have close set to -1. "
            "The entry price is the close of the last bar starting before 15:00. "
            "The decision reads the session calendar only."
        ),
        "example": example,
    }


def spot_checks(primary: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Three months with the price-bps identity written out, for a hand check."""
    wanted = ("2015-06", "2018-12", "2021-03")
    by_month = {row["month"]: row for row in primary}
    rows = []
    for month in wanted:
        row = by_month.get(month)
        if row is None:
            continue
        gross = price_return_pbps(float(row["entry_px"]), float(row["exit_px"]))
        rows.append(
            {
                "month": month,
                "entry_date": row["entry_date"],
                "exit_date": row["exit_date"],
                "symbol": row["symbol"],
                "entry_px": row["entry_px"],
                "exit_px": row["exit_px"],
                "tick": row["tick"],
                "gross_pbps": row["gross_pbps"],
                "recomputed_gross_pbps": gross,
                "cost_pbps": row["cost_pbps"],
                "net_pbps": row["net_pbps"],
            }
        )
    return rows


def issuance_amount(info: dict[str, float | int | None]) -> float | None:
    """Causal issuance DV01 proxy, or None when the month is unclassified."""
    if info.get("known") != 1:
        return None
    raw = info.get("amount")
    if isinstance(raw, (int, float)) and math.isfinite(float(raw)):
        return float(raw)
    return None


def h_e1_flags(
    months: list[dict[str, Any]],
    amounts: dict[str, dict[str, float | int | None]],
) -> dict[str, bool | None]:
    """Strictly above the median of the previous 12 calendar months.

    History includes the 2009 warm-up. A month is unclassified only when it, or one of
    those 12 months, has no amount. The current month is not inside its own median.
    """
    flags: dict[str, bool | None] = {}
    for spec in months:
        key = str(spec["month"])
        current = issuance_amount(amounts.get(key, {}))
        history: list[float] = []
        missing = current is None
        for step in range(1, H_E1_MIN_HISTORY + 1):
            prior = issuance_amount(amounts.get(shift_month(key, -step), {}))
            if prior is None:
                missing = True
                break
            history.append(prior)
        if missing:
            flags[key] = None
            continue
        median = float(np.median(np.asarray(history, dtype=np.float64)))
        flags[key] = bool(float(current) > median)
    return flags


def attach_flags(
    primary: list[dict[str, Any]],
    months: list[dict[str, Any]],
    amounts: dict[str, dict[str, float | int | None]],
    vol: dict[str, float | None],
) -> None:
    """Add causal H-E1 and H-E3 flags onto the priced primary rows."""
    amount_flag = h_e1_flags(months, amounts)
    ordered = sorted(primary, key=lambda row: row["exit_date"])
    vol_values = [vol.get(row["month"]) for row in ordered]
    vol_flags = trailing_median_flag(vol_values, H_E3_MIN_HISTORY)
    for row, vol_flag, rv in zip(ordered, vol_flags, vol_values, strict=True):
        info = amounts.get(row["month"], {})
        row["h_e1_high"] = amount_flag.get(row["month"])
        row["h_e1_amount"] = issuance_amount(info)
        row["h_e3_high"] = vol_flag
        row["h_e3_rv"] = rv


def data_problem_block(
    primary: list[dict[str, Any]],
    excluded: list[dict[str, str]],
    calendar_info: dict[str, Any],
    amounts: dict[str, dict[str, float | int | None]],
) -> dict[str, Any]:
    """Facts the P&L depends on, with the months they touch."""
    early = [
        {
            "month": row["month"],
            "early_entry": row["early_entry"],
            "early_exit": row["early_exit"],
            "entry_date": row["entry_date"],
            "exit_date": row["exit_date"],
        }
        for row in primary
        if row["early_entry"] or row["early_exit"]
    ]
    crossed = [row["month"] for row in primary if row["roll_crossed"]]
    known = [
        info
        for key, info in amounts.items()
        if key != "_unknown_tenor_rows" and info.get("known") == 1
    ]
    n_after = sum(int(info.get("n_auction_after_entry") or 0) for info in known)
    n_issues = sum(int(info.get("n_issues") or 0) for info in known)
    return {
        "calendar": calendar_info,
        "excluded_primary": excluded,
        "early_clock_months": early,
        "roll_crossed_months": crossed,
        "n_roll_crossed": len(crossed),
        "degraded_in_priced_holds": [
            {
                "month": row["month"],
                "degraded_entry": row["degraded_entry"],
                "degraded_exit": row["degraded_exit"],
            }
            for row in primary
            if row["degraded_entry"] or row["degraded_exit"]
        ],
        "h_e1_issues_auctioned_after_entry": n_after,
        "h_e1_issues_in_known_months": n_issues,
        "h_e1_unclassified_development": int(
            sum(row["window"] == "development" and row.get("h_e1_high") is None for row in primary)
        ),
        "h_e1_development_priced": int(sum(row["window"] == "development" for row in primary)),
        "fnd_second_months": [
            row["month"] for row in primary if row.get("contract_slot") == "second"
        ],
        "n_contract_front": int(sum(row.get("contract_slot") == "front" for row in primary)),
        "n_contract_second": int(sum(row.get("contract_slot") == "second" for row in primary)),
        "unknown_tenor_rows": amounts.get("_unknown_tenor_rows", {}).get("known"),
        "vendor_gap": "2014-10-03 is not a session in the extract",
        "mdp2": "ohlcv-1m through 2015-11-19 can contain spread-leg prints (quality.csv flag)",
        "tn": "TN before 2016-01-12 is a different contract and is not traded",
        "zt_tick": (
            "ZT min_price_increment is 1/128 on contracts through ZTZ8 and 1/256 from ZTH9. "
            "Each trade uses the tick of its own contract."
        ),
    }


@dataclass(frozen=True, slots=True)
class Market:
    """Calendar, contracts and quotes, loaded once."""

    calendar: list[date]
    calendar_info: dict[str, Any]
    months: list[dict[str, Any]]
    fronts: dict[tuple[str, date], tuple[int, str]]
    seconds: dict[tuple[str, date], tuple[int, str]]
    expiries: dict[tuple[int, str], date]
    expiry_conflicts: list[str]
    last_business: dict[tuple[int, int], date]
    ticks: dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]]
    degraded: set[date]
    meetings: set[date]
    payrolls: set[date]
    auctions: pd.DataFrame
    quotes: dict[str, dict[str, dict[tuple[date, int, str], Quote]]]
    seen: dict[str, set[tuple[date, int, str]]]
    bars_zn: pd.DataFrame
    dup_counts: dict[str, int]


DEVIATIONS: list[str] = [
    (
        "research/trials.csv is outside the write path allowed by the brief, "
        "so every variant is counted here and not appended there."
    ),
    (
        "H-E1 keeps the pre-registered settlement window E-5..E+1. Amendment 5 "
        "is read as the known-at rule for that flow: nominal notes and bonds, "
        "offering at least USD 1 billion, auctioned on or before E+1, treated as "
        "public at the E-3 entry because the Treasury announces at least four "
        "business days ahead. A cumulative sum of every auction up to E+1 would "
        "be almost always above its own past median and is not used."
    ),
    (
        "The H-E1 warm-up (2009-01 through 2010-05) uses weekdays minus US federal "
        "holidays and Good Friday. The extract starts 2010-06-08, so those months "
        "have no CME session file. Sample months use the amended trading calendar."
    ),
    "The 1.5-tick stress multiplies the tick and not the USD 2.50 fee.",
    (
        "Placebo kill criterion 3 compares gross with gross, on development. "
        "The same comparison on validation is reported and is not a separate kill."
    ),
    (
        "Daily-profile points after E, and the next-month reversal, are dropped "
        "when they land in the other window. They are not reassigned."
    ),
    (
        "The one-day profile uses the first-notice contract rule, so a roll day "
        "can be priced. It is not the raw front of the previous session when that "
        "front's first notice is the session itself."
    ),
    (
        "Quarter months (Mar/Jun/Sep/Dec) are reported as written. The volume-front "
        "change during the hold is a separate slice and falls in Feb/May/Aug/Nov."
    ),
    (
        "Holm p-values are two-sided normal tails of the Newey-West t. The deflated "
        "Sharpe uses N = 74 and the cross-sectional variance of the 70 cells."
    ),
    (
        "The DV01 basket is equal risk across ZF, ZN, ZB and UB. Its price "
        "bps use the harmonic mean of those durations."
    ),
    (
        "2020-06-30 is a regular session whose last bar on its own date is 10:10, "
        "so amendment 1 drops it and June 2020's month-end moves to the previous "
        "trading day. That Tuesday is not a holiday. If the vendor file is truncated "
        "and the market traded the afternoon, this month-end is one day early."
    ),
    (
        "The round-2 refinement was chosen on the amended development window only. "
        "Validation of the literal round-1 rule had already been seen. The amended "
        "validation numbers were attached after the choice and were not an input to it."
    ),
]


def load_market() -> Market:
    """Calendar, contracts, quotes and the public event calendars."""
    calendar, calendar_info = load_calendar()
    months = month_table(calendar)
    fronts, seconds = load_roll_contracts()
    expiries, expiry_conflicts = load_expiries()
    calendar_info["expiry_conflicts"] = expiry_conflicts
    last_business = last_business_map(calendar)
    ticks = load_ticks()
    degraded = load_degraded()
    meetings, payrolls = load_event_dates()
    auctions = load_auctions()
    print(f"calendar {calendar_info['n_regular']} regular sessions, {len(months)} month-ends")
    quotes: dict[str, dict[str, dict[tuple[date, int, str], Quote]]] = {}
    seen: dict[str, set[tuple[date, int, str]]] = {}
    bars_zn: pd.DataFrame | None = None
    dup_counts: dict[str, int] = {}
    for root in ROOTS:
        bars = load_root_bars(root)
        dup_counts[root] = int(bars.duplicated(["ts", "instrument_id", "symbol"]).sum())
        if root == "ZN":
            bars_zn = bars
        quotes[root], seen[root] = build_quotes(bars)
        print(f"quotes {root} {len(quotes[root]['15:00'])} sessions at 15:00")
        del bars
    if bars_zn is None:
        msg = "ZN bars were not loaded"
        raise RuntimeError(msg)
    return Market(
        calendar=calendar,
        calendar_info=calendar_info,
        months=months,
        fronts=fronts,
        seconds=seconds,
        expiries=expiries,
        expiry_conflicts=expiry_conflicts,
        last_business=last_business,
        ticks=ticks,
        degraded=degraded,
        meetings=meetings,
        payrolls=payrolls,
        auctions=auctions,
        quotes=quotes,
        seen=seen,
        bars_zn=bars_zn,
        dup_counts=dup_counts,
    )


def _basket_legs(
    leg_trades: dict[tuple[str, int, str], list[dict[str, Any]]],
) -> dict[str, list[dict[str, Any]]]:
    """Every priced hold of ZF, ZN, ZB and UB, keyed by root."""
    return {
        root: [row for key, rows in leg_trades.items() if key[0] == root for row in rows]
        for root in BASKET_ROOTS
    }


def price_family(
    market: Market,
) -> tuple[
    list[dict[str, Any]],
    dict[tuple[str, int, str], list[dict[str, Any]]],
    dict[tuple[str, int, str], list[dict[str, str]]],
]:
    """The 70 pre-registered cells. Development statistics are attached later."""
    leg_trades: dict[tuple[str, int, str], list[dict[str, Any]]] = {}
    leg_excluded: dict[tuple[str, int, str], list[dict[str, str]]] = {}
    for root in ROOTS:
        for hold in HOLDS:
            for clock in CLOCKS:
                trades, excluded = build_leg_trades(
                    root,
                    hold,
                    clock,
                    market.months,
                    market.calendar,
                    fronts=market.fronts,
                    seconds=market.seconds,
                    expiries=market.expiries,
                    last_business=market.last_business,
                    quotes=market.quotes[root],
                    ticks=market.ticks,
                    degraded=market.degraded,
                    meetings=market.meetings,
                    payrolls=market.payrolls,
                    seen=market.seen[root],
                )
                leg_trades[(root, hold, clock)] = trades
                leg_excluded[(root, hold, clock)] = excluded
    cells = _contract_cells(leg_trades, leg_excluded)
    if len(cells) != N_FAMILY_CELLS:
        msg = f"expected {N_FAMILY_CELLS} cells, built {len(cells)}"
        raise RuntimeError(msg)
    return cells, leg_trades, leg_excluded


def _contract_cells(
    leg_trades: dict[tuple[str, int, str], list[dict[str, Any]]],
    leg_excluded: dict[tuple[str, int, str], list[dict[str, str]]],
) -> list[dict[str, Any]]:
    """One record per contract, hold and clock, including the DV01 basket."""
    cells: list[dict[str, Any]] = []
    for root in ROOTS:
        for hold in HOLDS:
            for clock in CLOCKS:
                cells.append(
                    cell_record(
                        root,
                        hold,
                        clock,
                        leg_trades[(root, hold, clock)],
                        leg_excluded[(root, hold, clock)],
                    )
                )
    legs = _basket_legs(leg_trades)
    for hold in HOLDS:
        for clock in CLOCKS:
            trades, excluded = build_basket(legs, hold, clock)
            cells.append(cell_record("DV01", hold, clock, trades, excluded))
    return cells


def build_conditioners(
    market: Market,
    primary: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """H-E1 through H-E4 on the development primary trade."""
    dev_rows = [row for row in primary if row["window"] == "development"]
    h_e1 = group_difference(dev_rows, "h_e1_high", "net_pbps")
    h_e1["name"] = "H-E1"
    h_e1["definition"] = (
        "Development months whose nominal note and bond issuance, DV01-weighted, is strictly "
        f"above the median of the previous {H_E1_MIN_HISTORY} calendar months. Issues settle "
        "on E-5..E+1, were auctioned on or before E+1, and are at least USD 1 billion. "
        "The Treasury announces at least four business days ahead, so those amounts are "
        "public at the E-3 entry. 2009-01..2010-05 warm the median up. Unclassified only "
        "when a month in that history has no amount."
    )
    h_e1["yield_bp"] = group_difference(dev_rows, "h_e1_high", "net_bp")
    h_e2 = group_difference(
        [{**row, "quarter_flag": row["quarter_month"]} for row in dev_rows],
        "quarter_flag",
        "net_pbps",
    )
    h_e2["name"] = "H-E2"
    h_e2["definition"] = "March, June, September and December month-ends versus the other months."
    h_e3 = group_difference(dev_rows, "h_e3_high", "net_pbps")
    h_e3["name"] = "H-E3"
    h_e3["definition"] = (
        "Trailing 20-day realised vol of the entry contract, known at entry, strictly above "
        f"the expanding median of earlier month-end vols once {H_E3_MIN_HISTORY} exist."
    )
    h_e3["yield_bp"] = group_difference(dev_rows, "h_e3_high", "net_bp")
    h_e3["net_usd"] = group_difference(dev_rows, "h_e3_high", "net_usd")
    h_e3["note"] = (
        "Yield bp is price bps divided by a fixed duration, so its difference t matches the "
        "price-bps t. net_usd is the dollar P&L and is not a constant rescaling."
    )
    close_returns = close_window_returns(
        market.calendar,
        market.fronts,
        market.quotes["ZN"]["15:00"],
        market.quotes["ZN"]["16:00"],
    )
    h_e4 = conditioner_h_e4(primary, market.months, close_returns)
    return {"H-E1": h_e1, "H-E2": h_e2, "H-E3": h_e3, "H-E4": h_e4}


def cell_rank(cell: dict[str, Any]) -> tuple[float, float]:
    """Per-month Sharpe, then Newey-West t. Missing values sort last."""
    sharpe = cell["per_month_sr"]
    t_stat = cell["development"]["nw_t"]
    return (
        -1.0 if sharpe is None else float(sharpe),
        -1.0 if t_stat is None else float(t_stat),
    )


def score_family(
    cells: list[dict[str, Any]],
    conditioners: dict[str, dict[str, Any]],
) -> tuple[np.ndarray, dict[str, Any]]:
    """Holm on the 74 tests, and the deflated Sharpe of the best of the 70 cells."""
    ordered = [conditioners[name] for name in ("H-E1", "H-E2", "H-E3", "H-E4")]
    p_values = np.asarray(
        [1.0 if cell["p_value"] is None else float(cell["p_value"]) for cell in cells]
        + [1.0 if block["p_value"] is None else float(block["p_value"]) for block in ordered],
        dtype=np.float64,
    )
    adjusted = holm_adjust(p_values)
    for cell, holm_p in zip(cells, adjusted[: len(cells)], strict=True):
        cell["holm_p"] = float(holm_p)
    for block, holm_p in zip(ordered, adjusted[len(cells) :], strict=True):
        block["holm_p"] = float(holm_p)
    sharpes = [
        math.nan if cell["per_month_sr"] is None else float(cell["per_month_sr"]) for cell in cells
    ]
    variance, n_finite = sharpe_cross_section_var(sharpes)
    best = max(cells, key=cell_rank)
    best_sr = math.nan if best["per_month_sr"] is None else float(best["per_month_sr"])
    best_skew = math.nan if best["skew"] is None else float(best["skew"])
    best_kurt = math.nan if best["kurtosis_pearson"] is None else float(best["kurtosis_pearson"])
    dsr = deflated_sharpe(
        best_sr,
        int(best["development"]["n_months"] or 0),
        N_HOLM,
        best_skew,
        best_kurt,
        sr_variance=variance,
    )
    dsr["cell"] = {"root": best["root"], "hold": best["hold"], "clock": best["clock"]}
    dsr["n_finite_sharpes"] = n_finite
    dsr["family"] = (
        "Cross-sectional variance is the 70 cells' per-month Sharpes. "
        "N is 74: those cells plus the four conditioners. "
        "The round-2 refinement search is not inside this deflated Sharpe."
    )
    return adjusted, dsr


@dataclass(frozen=True, slots=True)
class RefinementSpec:
    """One candidate in the round-2 search. Selection reads development only."""

    name: str
    kind: str
    root: str
    hold: int
    clock: str
    exit_clock: str
    complexity: int


REFINEMENT_SPECS: tuple[RefinementSpec, ...] = (
    RefinementSpec("ZN hold 2 at 15:00", "cell", "ZN", 2, "15:00", "15:00", 0),
    RefinementSpec("ZN hold 4 at 15:00", "cell", "ZN", 4, "15:00", "15:00", 0),
    RefinementSpec("ZN hold 5 at 15:00", "cell", "ZN", 5, "15:00", "15:00", 0),
    RefinementSpec("ZN hold 3 at 16:00", "cell", "ZN", 3, "16:00", "16:00", 0),
    RefinementSpec("ZN hold 4 at 16:00", "cell", "ZN", 4, "16:00", "16:00", 0),
    RefinementSpec("ZN hold 5 at 16:00", "cell", "ZN", 5, "16:00", "16:00", 0),
    RefinementSpec("DV01 basket hold 3 at 15:00", "cell", "DV01", 3, "15:00", "15:00", 0),
    RefinementSpec("DV01 basket hold 4 at 15:00", "cell", "DV01", 4, "15:00", "15:00", 0),
    RefinementSpec("DV01 basket hold 5 at 15:00", "cell", "DV01", 5, "15:00", "15:00", 0),
    RefinementSpec("DV01 basket hold 3 at 16:00", "cell", "DV01", 3, "16:00", "16:00", 0),
    RefinementSpec("ZF hold 3 at 15:00", "cell", "ZF", 3, "15:00", "15:00", 0),
    RefinementSpec("ZB hold 3 at 15:00", "cell", "ZB", 3, "15:00", "15:00", 0),
    RefinementSpec("UB hold 3 at 15:00", "cell", "UB", 3, "15:00", "15:00", 0),
    RefinementSpec(
        "ZN hold 3, enter 15:00 exit 16:00",
        "asymmetric",
        "ZN",
        3,
        "15:00",
        "16:00",
        1,
    ),
    RefinementSpec("ZN hold 3 at 15:00, vol-targeted", "vol_zn", "ZN", 3, "15:00", "15:00", 2),
    RefinementSpec(
        "DV01 basket hold 3 at 15:00, vol-targeted",
        "vol_basket",
        "DV01",
        3,
        "15:00",
        "15:00",
        2,
    ),
)
REFINEMENT_STAT_KEYS: tuple[str, ...] = (
    "n_months",
    "mean_net_pbps",
    "mean_net_bp",
    "nw_t",
    "sharpe_ann",
    "mean_cost_pbps",
)
N_NEW_REFINEMENTS = 3


def _window_slice(stats: dict[str, float | int | None]) -> dict[str, float | int | None]:
    """The six moments the round-2 refinement object has to publish."""
    return {key: stats[key] for key in REFINEMENT_STAT_KEYS}


def _stats_of(rows: list[dict[str, Any]], root: str) -> dict[str, dict[str, float | int | None]]:
    """Development and validation headline moments of one refinement variant."""
    duration = harmonic_duration() if root == "DV01" else DURATION[root]
    out: dict[str, dict[str, float | int | None]] = {}
    for window in ("development", "validation"):
        block = [row for row in rows if row["window"] == window]
        out[window] = summarise(
            np.asarray([row["net_pbps"] for row in block], dtype=np.float64),
            np.asarray([row["gross_pbps"] for row in block], dtype=np.float64),
            np.asarray([row["cost_pbps"] for row in block], dtype=np.float64),
            duration,
        )
    return out


def scale_by_vol(
    trades: list[dict[str, Any]],
    vol: dict[str, float | None],
) -> list[dict[str, Any]]:
    """Scale a hold by trailing realised vol, using only information known at entry.

    Size is 1 until twelve earlier month-end vols exist, then the expanding median of
    those vols divided by this month's vol, clipped to 0.5-2. A month with no vol is
    left out. Gross, cost and net all scale, because the fee is per contract.
    """
    ordered = sorted(trades, key=lambda row: str(row["exit_date"]))
    history: list[float] = []
    scaled: list[dict[str, Any]] = []
    lo, hi = VOL_CLIP
    for row in ordered:
        raw = vol.get(str(row["month"]))
        if raw is None or not math.isfinite(float(raw)) or float(raw) <= 0.0:
            continue
        rv = float(raw)
        if len(history) >= H_E3_MIN_HISTORY:
            median = float(np.median(np.asarray(history, dtype=np.float64)))
            size = min(hi, max(lo, median / rv))
        else:
            size = 1.0
        history.append(rv)
        copy = dict(row)
        for key in (
            "gross_pbps",
            "cost_pbps",
            "net_pbps",
            "gross_bp",
            "net_bp",
            "net_usd",
            "gross_usd",
        ):
            value = copy.get(key)
            if isinstance(value, (int, float)) and math.isfinite(float(value)):
                copy[key] = float(value) * size
        copy["vol_size"] = size
        scaled.append(copy)
    return scaled


def _trades_for_spec(
    spec: RefinementSpec,
    market: Market,
    leg_trades: dict[tuple[str, int, str], list[dict[str, Any]]],
    vol: dict[str, float | None],
) -> list[dict[str, Any]]:
    """Priced months of one refinement variant. Does not read validation statistics."""
    if spec.kind == "cell" and spec.root != "DV01":
        return leg_trades[(spec.root, spec.hold, spec.clock)]
    if spec.kind == "cell":
        trades, _excluded = build_basket(_basket_legs(leg_trades), spec.hold, spec.clock)
        return trades
    if spec.kind == "asymmetric":
        trades, _excluded = build_leg_trades(
            "ZN",
            spec.hold,
            spec.clock,
            market.months,
            market.calendar,
            fronts=market.fronts,
            seconds=market.seconds,
            expiries=market.expiries,
            last_business=market.last_business,
            quotes=market.quotes["ZN"],
            ticks=market.ticks,
            degraded=market.degraded,
            meetings=market.meetings,
            payrolls=market.payrolls,
            seen=market.seen["ZN"],
            exit_clock=spec.exit_clock,
        )
        return trades
    if spec.kind == "vol_zn":
        return scale_by_vol(leg_trades[("ZN", 3, "15:00")], vol)
    basket, _excluded = build_basket(_basket_legs(leg_trades), 3, "15:00")
    return scale_by_vol(basket, vol)


def select_refinement(rows: list[dict[str, Any]]) -> str:
    """Name of the development winner. The argument must not carry validation fields.

    Eligible variants have at least 90 development months and a positive mean yield bp.
    The score is the annualised Sharpe of net price bps, then the mean yield bp, then
    the simpler specification.
    """
    eligible: list[dict[str, Any]] = []
    for row in rows:
        dev = row["development"]
        n_months = int(dev["n_months"] or 0)
        mean_bp = dev["mean_net_bp"]
        sharpe = dev["sharpe_ann"]
        if n_months < REFINEMENT_MIN_N or not isinstance(mean_bp, (int, float)):
            continue
        if float(mean_bp) <= 0.0 or not isinstance(sharpe, (int, float)):
            continue
        if not math.isfinite(float(sharpe)):
            continue
        eligible.append(row)
    if not eligible:
        msg = "no refinement cleared 90 development months and a positive mean yield bp"
        raise RuntimeError(msg)

    def sort_key(row: dict[str, Any]) -> tuple[float, float, int]:
        dev = row["development"]
        return (float(dev["sharpe_ann"]), float(dev["mean_net_bp"]), -int(row["complexity"]))

    return str(max(eligible, key=sort_key)["name"])


def _fmt(value: float | int | None, digits: int) -> str:
    """Fixed-point text, or 'missing' when the moment was not computed."""
    if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        return "missing"
    return f"{float(value):.{digits}f}"


def refinement_spec_text(spec: RefinementSpec) -> str:
    """Full implementation sentence for the chosen variant."""
    contract = (
        "The contract is the entry session's front unless its first notice day is on or "
        "before the exit, in which case it is that session's second contract, held unspliced."
    )
    cost = (
        "Cost is one tick of the priced contract on the entry date plus USD 2.50, at the "
        "entry price, and it scales with the number of contracts."
    )
    if spec.kind == "asymmetric":
        return (
            "Long one ZN from the 15:00 New York clock on E-3 to the 16:00 New York clock "
            f"on E. {contract} {cost}"
        )
    if spec.kind == "vol_zn":
        return (
            "Long ZN from 15:00 New York on E-3 to 15:00 on E. "
            f"{contract} Size is 1 until 12 earlier month-end vols exist, then the expanding "
            "median of those trailing 20-day realised vols divided by the vol known at entry, "
            f"clipped to {VOL_CLIP[0]}-{VOL_CLIP[1]}. {cost}"
        )
    if spec.kind == "vol_basket":
        return (
            "Equal-DV01 long in ZF, ZN, ZB and UB from 15:00 New York on E-3 to 15:00 on E. "
            f"{contract} Size uses ZN trailing realised vol with the same 12-month burn-in and "
            f"clip {VOL_CLIP[0]}-{VOL_CLIP[1]}. {cost} Price bps use the harmonic mean duration."
        )
    if spec.root == "DV01":
        return (
            f"Equal-DV01 long in ZF, ZN, ZB and UB over the last {spec.hold} trading days, "
            f"both clocks {spec.clock} New York. {contract} {cost} One unit of basket risk."
        )
    return (
        f"Long one {spec.root} over the last {spec.hold} trading days, "
        f"entry and exit at {spec.clock} New York. {contract} {cost}"
    )


def desk_reason(
    spec: RefinementSpec,
    dev: dict[str, float | int | None],
    primary_dev: dict[str, float | int | None],
) -> str:
    """Why a desk would or would not replace the primary. Development numbers only."""
    sharpe = dev["sharpe_ann"]
    primary_sharpe = primary_dev["sharpe_ann"]
    beats = (
        isinstance(sharpe, (int, float))
        and isinstance(primary_sharpe, (int, float))
        and float(sharpe) >= float(primary_sharpe)
    )
    comparison = (
        f"On the amended development window this specification has annualised Sharpe "
        f"{_fmt(sharpe, 2)} against the primary's {_fmt(primary_sharpe, 2)}. "
        f"Mean net is {_fmt(dev['mean_net_pbps'], 2)} price bps "
        f"({_fmt(dev['mean_net_bp'], 2)} yield bp), Newey-West t {_fmt(dev['nw_t'], 2)}, "
        f"n {dev['n_months']}, mean cost {_fmt(dev['mean_cost_pbps'], 2)} price bps. "
    )
    if spec.kind == "vol_basket":
        mechanism = (
            "The month-end bid is a curve-wide duration extension, and equal DV01 across "
            "ZF, ZN, ZB and UB averages single-contract noise. The ZN vol scale keeps yield "
            "risk from ballooning in a violent month. "
        )
    elif spec.kind == "vol_zn":
        mechanism = (
            "The same ZN calendar is sized to a causal vol target so a quiet month and a "
            "violent month are not the same dollar risk. "
        )
    elif spec.kind == "asymmetric":
        mechanism = (
            "The entry stays at the paper's 15:00 clock and the exit moves to 16:00 on E, "
            "so the book keeps the three-day hold and adds the month-end close hour. "
        )
    elif spec.root == "DV01":
        mechanism = (
            "The month-end bid is a curve-wide duration extension. Equal DV01 across ZF, ZN, "
            "ZB and UB is that bet without concentrating the risk in ZN. "
        )
    elif spec.hold != 3 or spec.clock != "15:00":
        mechanism = (
            f"The hold is the last {spec.hold} trading days at {spec.clock}, the length and "
            "clock the development Sharpe ranked first inside the searched grid. "
        )
    elif spec.root == "ZF":
        mechanism = (
            "Outright ZF is the same three-day 15:00 calendar. The 5-year future is the "
            "liquid shorter expression of the index-extension bid, its yield-bp mean is at "
            "least as large as ZN, and its tick cost is about 0.9 price bps rather than 1.4. "
        )
    else:
        mechanism = (
            f"Outright {spec.root} is the same three-day 15:00 calendar with a different duration. "
        )
    verdict = (
        "A desk would trade this instead of the naked three-day ZN hold: development Sharpe "
        "is at least as high, on a rule fixed before this run. "
        if beats
        else (
            "Development Sharpe does not beat the primary, so a desk would not replace the "
            "pre-registered ZN hold with it. It is still the variant the pre-committed rule "
            "selects, and it is reported beside the primary. "
        )
    )
    seen = (
        "The holdout decision stays on the pre-registered primary. Round-1 validation of the "
        "literal contract rule was already known; this choice did not read the amended "
        "validation numbers."
    )
    return comparison + mechanism + verdict + seen


def assert_amended_coverage(primary: list[dict[str, Any]], excluded: list[dict[str, str]]) -> None:
    """Roll months the literal rule could not price should price under amendment 2.

    2020-02 is not required: that exit was a degraded session with no pre-15:00 ZN trade.
    """
    present = {row["month"] for row in primary}
    required = ("2014-11", "2016-05", "2019-05", "2021-11")
    missing = [month for month in required if month not in present]
    if missing:
        reasons = {row["month"]: row["reason"] for row in excluded}
        detail = ", ".join(f"{month} ({reasons.get(month, 'absent')})" for month in missing)
        msg = f"amended contract rule failed to price {detail}"
        raise RuntimeError(msg)
    if any(row.get("first_notice") is None for row in primary):
        msg = "a priced primary month has no first-notice date"
        raise RuntimeError(msg)


def search_refinements(
    market: Market,
    leg_trades: dict[tuple[str, int, str], list[dict[str, Any]]],
    vol: dict[str, float | None],
    primary_stats: dict[str, dict[str, float | int | None]],
) -> dict[str, Any]:
    """Search at most 20 variants and pick one on development Sharpe.

    Validation moments are stored after the name is chosen. ``select_refinement`` receives
    only the development slice.
    """
    if len(REFINEMENT_SPECS) > 20:
        msg = "the refinement grid is larger than 20"
        raise RuntimeError(msg)
    records: list[dict[str, Any]] = []
    for spec in REFINEMENT_SPECS:
        trades = _trades_for_spec(spec, market, leg_trades, vol)
        stats = _stats_of(trades, spec.root)
        records.append(
            {
                "name": spec.name,
                "kind": spec.kind,
                "root": spec.root,
                "hold": spec.hold,
                "clock": spec.clock,
                "exit_clock": spec.exit_clock,
                "complexity": spec.complexity,
                "spec": refinement_spec_text(spec),
                "development": _window_slice(stats["development"]),
                "validation": _window_slice(stats["validation"]),
            }
        )
    choice_rows = [
        {
            "name": row["name"],
            "complexity": row["complexity"],
            "development": row["development"],
        }
        for row in records
    ]
    chosen = select_refinement(choice_rows)
    winner = next(row for row in records if row["name"] == chosen)
    spec = next(item for item in REFINEMENT_SPECS if item.name == chosen)
    primary_dev = _window_slice(primary_stats["development"])
    return {
        "spec": winner["spec"],
        "name": winner["name"],
        "variants_searched": records,
        "n_variants_searched": len(records),
        "development": winner["development"],
        "validation": winner["validation"],
        "why_a_desk_would_trade_it": desk_reason(spec, winner["development"], primary_dev),
        "selection_rule": (
            "Maximise development annualised Sharpe of net price bps among variants with "
            "at least 90 development months and a positive mean yield bp. Tie-break is the "
            "mean yield bp, then the lower complexity. Validation is not an input."
        ),
        "selection_read_validation": False,
        "validation_of_the_literal_rule_was_seen_in_round_1": True,
        "primary_development": primary_dev,
    }


def primary_window_stats(
    primary: list[dict[str, Any]],
) -> dict[str, dict[str, float | int | None]]:
    """Headline moments of the pre-registered trade. Windows stay separate."""
    duration = DURATION["ZN"]
    out: dict[str, dict[str, float | int | None]] = {}
    for window in ("development", "validation"):
        rows = [row for row in primary if row["window"] == window]
        out[window] = summarise(
            np.asarray([row["net_pbps"] for row in rows], dtype=np.float64),
            np.asarray([row["gross_pbps"] for row in rows], dtype=np.float64),
            np.asarray([row["cost_pbps"] for row in rows], dtype=np.float64),
            duration,
        )
    return out


def run() -> dict[str, Any]:
    """Compute the study and return the JSON payload. Writes nothing."""
    market = load_market()
    cells, leg_trades, leg_excluded = price_family(market)
    primary = leg_trades[("ZN", 3, "15:00")]
    primary_excluded = leg_excluded[("ZN", 3, "15:00")]
    amounts = causal_amounts(market.months, market.auctions, market.calendar)
    vol = realised_vol(primary, market.calendar, market.quotes["ZN"]["15:00"])
    attach_flags(primary, market.months, amounts, vol)
    conditioners = build_conditioners(market, primary)
    adjusted, dsr = score_family(cells, conditioners)
    primary_stats = primary_window_stats(primary)
    assert_amended_coverage(primary, primary_excluded)
    zn_15 = market.quotes["ZN"]["15:00"]
    placebo_other = other_day_placebo(
        market.months,
        fronts=market.fronts,
        seconds=market.seconds,
        expiries=market.expiries,
        last_business=market.last_business,
        quotes=zn_15,
        ticks=market.ticks,
    )
    placebo_reverse = reversal_placebo(
        market.months,
        market.calendar,
        fronts=market.fronts,
        seconds=market.seconds,
        expiries=market.expiries,
        last_business=market.last_business,
        quotes=zn_15,
        ticks=market.ticks,
    )
    profile = daily_profile(
        market.months,
        market.calendar,
        fronts=market.fronts,
        seconds=market.seconds,
        expiries=market.expiries,
        last_business=market.last_business,
        quotes=zn_15,
    )
    refinement = search_refinements(market, leg_trades, vol, primary_stats)
    robust = robustness(primary)
    roll_fill = roll_completion(
        market.months,
        primary_excluded,
        market.calendar,
        market.fronts,
        zn_15,
        ticks=market.ticks,
        primary=primary,
    )
    kills = kill_verdict(
        primary_stats,
        {
            "development": {"other_days": placebo_other["development"]},
            "validation": {"other_days": placebo_other["validation"]},
        },
    )
    causal = check_causal(market.bars_zn, primary, market.months, market.calendar)
    return _payload(
        market=market,
        cells=cells,
        primary=primary,
        primary_excluded=primary_excluded,
        amounts=amounts,
        conditioners=conditioners,
        adjusted=adjusted,
        dsr=dsr,
        primary_stats=primary_stats,
        placebo_other=placebo_other,
        placebo_reverse=placebo_reverse,
        profile=profile,
        robust=robust,
        roll_fill=roll_fill,
        kills=kills,
        causal=causal,
        refinement=refinement,
    )


def _payload(
    *,
    market: Market,
    cells: list[dict[str, Any]],
    primary: list[dict[str, Any]],
    primary_excluded: list[dict[str, str]],
    amounts: dict[str, dict[str, float | int | None]],
    conditioners: dict[str, dict[str, Any]],
    adjusted: np.ndarray,
    dsr: dict[str, Any],
    primary_stats: dict[str, dict[str, float | int | None]],
    placebo_other: dict[str, Any],
    placebo_reverse: dict[str, Any],
    profile: dict[str, Any],
    robust: dict[str, Any],
    roll_fill: dict[str, Any],
    kills: dict[str, Any],
    causal: dict[str, Any],
    refinement: dict[str, Any],
) -> dict[str, Any]:
    """The published JSON object. Windows are already separate."""
    return {
        "signal": "EOM-1",
        "researcher": "grok",
        "round": 2,
        "primary_trade": {
            "root": "ZN",
            "hold_trading_days": 3,
            "clock": "15:00 America/New_York",
            "contract": (
                "entry session's front, unless its first notice day (last business day of "
                "the month before expiry) is on or before the exit; then the entry session's "
                "second contract, held unspliced"
            ),
            "trading_day": (
                "regular ZN session whose last own-date bar starts at or after 13:00 New York"
            ),
            "amendments": "1-5 of 2026-11-30; the holdout decision stays on this primary",
        },
        "primary": primary_stats,
        "primary_months": primary,
        "excluded": primary_excluded,
        "daily_profile": profile,
        "placebo": {
            "other_days": {
                "development": placebo_other["development"],
                "validation": placebo_other["validation"],
                "windows_dropped": placebo_other["windows_dropped"],
                "definition": (
                    "3-day ZN long ending on each trading day from the 6th of the month "
                    "through E-6, in the first-notice contract. Mean within the month, then "
                    "mean and Newey-West t across months. The kill uses gross versus gross."
                ),
            },
            "first_three_next_month": {
                "development": placebo_reverse["development"],
                "validation": placebo_reverse["validation"],
                "excluded": placebo_reverse["excluded"],
                "definition": (
                    "Long the first-notice contract from the month-end 15:00 clock to the "
                    "clock three trading sessions later. Holds that cross a window boundary "
                    "are dropped and not reassigned."
                ),
            },
        },
        "secondary": cells,
        "conditioners": conditioners,
        "robustness": robust,
        "exploratory_roll_completion": roll_fill,
        "kill_criteria": kills,
        "round2_refinement": refinement,
        "n_variants_evaluated": N_FAMILY_CELLS + N_CONDITIONERS + 2 + 1 + N_NEW_REFINEMENTS,
        "variant_count_detail": {
            "secondary_family_cells": N_FAMILY_CELLS,
            "conditioners_in_holm": N_CONDITIONERS,
            "robustness_respecifications": 2,
            "exploratory": 1,
            "exploratory_names": ["roll_completion_exit_front"],
            "robustness_respecification_names": ["cost_1_5_tick", "drop_fomc_or_payrolls"],
            "round2_new_implementations": N_NEW_REFINEMENTS,
            "round2_new_names": [
                "ZN hold 3, enter 15:00 exit 16:00",
                "ZN hold 3 at 15:00, vol-targeted",
                "DV01 basket hold 3 at 15:00, vol-targeted",
            ],
            "holm_family_size": N_HOLM,
            "deflated_sharpe_trials": N_HOLM,
            "note": (
                "The refinement search lists 16 variants. Thirteen are amended family cells "
                "re-read under a development Sharpe rule and are not counted a second time. "
                "Three are new implementations and are counted in n_variants_evaluated. "
                "Deflated Sharpe N stays 74."
            ),
            "slices_not_counted_as_variants": [
                "by_year",
                "y2010_2014_vs_y2015_2018",
                "quarter_months",
                "roll_crossed",
                "drop_early_clock",
                "influence",
                "mdp2_vs_later",
                "daily_profile",
                "placebos",
            ],
        },
        "deflated_sharpe_best": dsr,
        "holm_n_rejected_at_5pct": int(np.sum(adjusted <= HOLM_ALPHA)),
        "self_check": causal,
        "spot_checks": spot_checks(primary),
        "data_problems": data_problem_block(
            primary, primary_excluded, market.calendar_info, amounts
        ),
        "duplicate_bar_keys": market.dup_counts,
        "deviations": DEVIATIONS,
    }


def load_root_bars(root: str) -> pd.DataFrame:
    """1-minute bars of one root with the New York start-minute of each bar.

    ``minute`` is the bar's start in America/New_York. The clock price is the close of
    the last bar with ``minute`` strictly below the clock.
    """
    raw = eom1.bars_1m(root)
    ny = raw["ts"].dt.tz_convert(NY)
    out = pd.DataFrame(
        {
            "ts": raw["ts"],
            "session_date": pd.to_datetime(raw["session_date"]).dt.date,
            "instrument_id": raw["instrument_id"].astype("int64"),
            "symbol": raw["symbol"].astype(str),
            "close": raw["close"].astype("float64"),
            "minute": (ny.dt.hour * 60 + ny.dt.minute).astype("int16"),
        }
    )
    return out.loc[np.isfinite(out["close"].to_numpy(dtype=np.float64))].copy()


def _drop_scratch() -> None:
    """Remove round-2 probe scripts. The study directory is the only place they may live."""
    for path in OUT_DIR.glob("_probe_*.py"):
        path.unlink()


def main() -> None:
    """Recompute the study, write the JSON and the two figures, and drop the matplotlib cache."""
    _drop_scratch()
    try:
        payload = run()
        results_path = OUT_DIR / "results.json"
        results_path.write_text(json.dumps(json_ready(payload), indent=1) + "\n")
        plot_profile(payload["daily_profile"], OUT_DIR / "daily_profile.png")
        plot_cumulative(payload["primary_months"], OUT_DIR / "cumulative_net_pnl.png")
        kills = payload["kill_criteria"]
        primary = payload["primary"]
        print(
            json.dumps(
                {
                    "development": primary["development"],
                    "validation": primary["validation"],
                    "overall": kills["overall"],
                    "n_variants": payload["n_variants_evaluated"],
                    "excluded": payload["excluded"],
                    "best": payload["deflated_sharpe_best"].get("cell"),
                    "dsr": payload["deflated_sharpe_best"].get("dsr"),
                    "dsr_n_trials": payload["deflated_sharpe_best"].get("n_trials"),
                    "refinement": payload["round2_refinement"]["name"],
                    "refinement_development": payload["round2_refinement"]["development"],
                    "refinement_validation": payload["round2_refinement"]["validation"],
                    "kills": {
                        "development": kills["development"]["verdict"],
                        "validation": kills["validation"]["verdict"],
                        "placebo": kills["placebo"]["verdict"],
                    },
                    "n_excluded": len(payload["excluded"]),
                    "h_e1_unclassified": payload["data_problems"]["h_e1_unclassified_development"],
                    "n_second": payload["data_problems"]["n_contract_second"],
                },
                indent=1,
            )
        )
    finally:
        shutil.rmtree(_MPL_DIR, ignore_errors=True)


if __name__ == "__main__":
    main()
