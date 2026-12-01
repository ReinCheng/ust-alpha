"""FOMC-1 Treasury returns around scheduled FOMC meetings.

The pre-registration is ``research/signals/FOMC-1/README.md``. This script recomputes both
hypotheses from the study extract: H1, the three-day long in ZN, and H2, the press-conference
rule. It writes ``results.json`` and two figures next to itself.

Run from the repo root:

    .venv/bin/python research/signals/FOMC-1/grok/study.py
"""

from __future__ import annotations

import calendar
import json
import math
import os
import shutil
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import pairwise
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

from ustalpha.studies import fomc1  # noqa: E402

OUT_DIR = Path(__file__).resolve().parent
REPO_ROOT = OUT_DIR.parents[3]
NY = "America/New_York"

FACE_USD: dict[str, float] = {
    "ZT": 200_000.0,
    "ZF": 100_000.0,
    "ZN": 100_000.0,
    "TN": 100_000.0,
    "ZB": 100_000.0,
    "UB": 100_000.0,
}
POINT_VALUE_USD: dict[str, float] = {root: face / 100.0 for root, face in FACE_USD.items()}
DURATION: dict[str, float] = {
    "ZT": 1.9,
    "ZF": 4.1,
    "ZN": 6.3,
    "TN": 8.4,
    "ZB": 13.5,
    "UB": 18.5,
}
FEE_USD = 2.50
ROOTS: tuple[str, ...] = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
BASKET_ROOTS: tuple[str, ...] = ("ZF", "ZN", "ZB", "UB")
H1_ROOTS: tuple[str, ...] = ("ZT", "ZF", "ZN", "TN", "ZB", "UB", "DV01")
H2_ROOTS: tuple[str, ...] = ("ZT", "ZF", "ZN", "ZB", "UB")
# Close-to-close spans named in the pre-registration. Entry is 15:00 on the day before
# the first named day; exit is 15:00 on the last named day. "T-1..T+1" is the primary.
H1_WINDOWS: tuple[tuple[str, int, int], ...] = (
    ("T", -1, 0),
    ("T-1..T", -2, 0),
    ("T..T+1", -1, 1),
    ("T-1..T+1", -2, 1),
    ("T-2..T+2", -3, 2),
)
PRIMARY_LABEL = "T-1..T+1"
PRIMARY_ENTRY_OFFSET = -2
PRIMARY_EXIT_OFFSET = 1
H2_EXITS: tuple[int, ...] = (30, 60, 90)
H2_RULES: tuple[str, ...] = ("regime", "follow", "fade")
PRIMARY_LOOKBACK = 8
PRIMARY_MIN_HISTORY = 6
TN_START = date(2016, 1, 12)
DEV_START, DEV_END = date(2010, 6, 7), date(2018, 12, 31)
VAL_START, VAL_END = date(2019, 1, 1), date(2022, 12, 31)
VENDOR_GAP = date(2014, 10, 3)
MDP2_END = date(2015, 11, 19)
MIN_LAST_MINUTE = 13 * 60
CLOCK_15 = 15 * 60
CLOCK_16 = 16 * 60
HOLM_ALPHA = 0.05
N_H1_CELLS = len(H1_ROOTS) * len(H1_WINDOWS)
N_H1_CONDITIONERS = 4
N_H1_HOLM = N_H1_CELLS + N_H1_CONDITIONERS
N_H2_GRID = len(H2_ROOTS) * len(H2_RULES) * len(H2_EXITS)
N_H2_HOLM = N_H2_GRID + 2
PATH_OFFSETS: tuple[int, ...] = tuple(range(-5, 6))
ZT_TRAIL_DAYS = 20
PLACEBO_HOLD = 3
PLACEBO_BUFFER = 2


@dataclass(frozen=True, slots=True)
class Quote:
    """Clock price. ``early`` means the session's last bar starts before the clock."""

    price: float
    bar_ns: int
    early: bool


@dataclass(slots=True)
class BarSeries:
    """One instrument-session, sorted by bar start. Closes stay in memory only."""

    minutes: np.ndarray
    closes: np.ndarray
    ts_ns: np.ndarray


@dataclass(frozen=True, slots=True)
class HeldContract:
    """Contract chosen at entry. ``slot`` is front, second, no_front or second_missing."""

    instrument_id: int | None
    symbol: str | None
    first_notice: date | None
    slot: str


def nw_lag(n: int) -> int:
    """Newey-West lag ``floor(4 * (T / 100) ** (2/9))``, capped at ``T - 2``."""
    if n < 3:
        return 0
    raw = math.floor(4.0 * (n / 100.0) ** (2.0 / 9.0))
    return max(0, min(raw, n - 2))


def nw_t(values: np.ndarray) -> float:
    """Newey-West t of the mean. Bartlett kernel, divisor T, no small-sample correction.

    Returns NaN with fewer than three finite points or a non-positive long-run variance.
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
    """Two-sided normal p-value of a Newey-West statistic."""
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
    """Per-event Sharpe (mean/sd), unbiased skew and Pearson kurtosis. Not annualised."""
    clean = np.asarray(net, dtype=np.float64)
    clean = clean[np.isfinite(clean)]
    if clean.size < 10 or float(clean.std(ddof=1)) == 0.0:
        return math.nan, math.nan, math.nan
    sharpe = float(clean.mean() / clean.std(ddof=1))
    skew = float(stats.skew(clean, bias=False))
    kurt = float(stats.kurtosis(clean, fisher=False, bias=False))
    return sharpe, skew, kurt


def sharpe_cross_section_var(values: list[float]) -> tuple[float, int]:
    """Unbiased variance of finite Sharpes, and how many entered the variance."""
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
    Pearson (normal = 3). ``sr_variance`` replaces ``1 / (T - 1)`` inside the expected maximum.
    """
    payload: dict[str, float | int | None] = {
        "sr_per_event": sharpe,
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
    """HAC slope of ``y`` on a high dummy. Returns (high minus low, t, n)."""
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


def cost_parts(entry: float, tick: float, point_value: float) -> tuple[float, float]:
    """Tick and fee in price bps at this entry price. The fee does not scale in the stress."""
    if not (
        math.isfinite(entry)
        and entry > 0.0
        and math.isfinite(tick)
        and tick > 0.0
        and math.isfinite(point_value)
        and point_value > 0.0
    ):
        return math.nan, math.nan
    tick_pbps = 1e4 * tick / entry
    fee_pbps = 1e4 * (FEE_USD / point_value) / entry
    return tick_pbps, fee_pbps


def to_bp(pbps: float, duration: float) -> float:
    """Yield-equivalent bp, price bps divided by the fixed duration. Same sign as price."""
    if not (math.isfinite(pbps) and math.isfinite(duration) and duration > 0.0):
        return math.nan
    return pbps / duration


def harmonic_duration() -> float:
    """Harmonic mean of ZF, ZN, ZB and UB durations. Equal-DV01 price bps use this divisor."""
    total = sum(1.0 / DURATION[root] for root in BASKET_ROOTS)
    return len(BASKET_ROOTS) / total


def window_of(day: date) -> str | None:
    """Development or validation. Holdout dates are not priced in the extract."""
    if DEV_START <= day <= DEV_END:
        return "development"
    if VAL_START <= day <= VAL_END:
        return "validation"
    return None


def hm_to_minute(value: object) -> int:
    """``HH:MM`` as minutes after midnight. Empty or missing returns -1."""
    raw = str(value).strip()
    if raw in {"", "nan", "None"}:
        return -1
    hour, minute = raw.split(":", 1)
    return int(hour) * 60 + int(minute)


def clock_ns(day: date, minute: int) -> int:
    """UTC nanoseconds of a New York clock on ``day``. DST follows the timezone database."""
    local = pd.Timestamp(year=day.year, month=day.month, day=day.day, tz=NY) + pd.Timedelta(
        minutes=minute
    )
    return int(local.tz_convert("UTC").value)


def sign_of(value: float) -> int:
    """Sign of a finite number, else 0. A exact zero is flat."""
    if not math.isfinite(value) or value == 0.0:
        return 0
    return 1 if value > 0.0 else -1


def pearson(left: np.ndarray, right: np.ndarray) -> float:
    """Pearson correlation. NaN when fewer than three points or either side is constant."""
    x = np.asarray(left, dtype=np.float64)
    y = np.asarray(right, dtype=np.float64)
    mask = np.isfinite(x) & np.isfinite(y)
    x, y = x[mask], y[mask]
    if x.size < 3 or float(x.std()) == 0.0 or float(y.std()) == 0.0:
        return math.nan
    return float(np.corrcoef(x, y)[0, 1])


class _TreasuryHolidayCalendar(AbstractHolidayCalendar):
    """Federal holidays plus Good Friday. Used only outside the extract."""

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


def last_business_map(trading_days: list[date]) -> dict[tuple[int, int], date]:
    """Last business day of each month, from the trading calendar inside the extract."""
    if not trading_days:
        return {}
    before = synthetic_business_days(date(2009, 1, 1), trading_days[0] - timedelta(days=1))
    after = synthetic_business_days(
        trading_days[-1] + timedelta(days=1),
        date(trading_days[-1].year + 2, 6, 30),
    )
    last: dict[tuple[int, int], date] = {}
    for day in before + trading_days + after:
        last[(day.year, day.month)] = day
    return last


def first_notice_day(expiration: date, last_business: dict[tuple[int, int], date]) -> date:
    """Last business day of the month before the contract's expiry month."""
    year = expiration.year if expiration.month > 1 else expiration.year - 1
    month = expiration.month - 1 if expiration.month > 1 else 12
    found = last_business.get((year, month))
    if found is not None:
        return found
    fallback = date(year, month, calendar.monthrange(year, month)[1])
    while fallback.weekday() >= 5:
        fallback -= timedelta(days=1)
    return fallback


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

    The choice uses the roll file and the expiry calendar only. One contract is held
    for the whole window; the legs are never spliced.
    """
    front = fronts.get((root, entry))
    if front is None:
        return HeldContract(None, None, None, "no_front")
    expiry = expiries.get(front)
    if expiry is None:
        return HeldContract(None, None, None, "expiry_unknown")
    notice = first_notice_day(expiry, last_business)
    if notice is not None and notice <= exit_:
        second = seconds.get((root, entry))
        if second is None:
            return HeldContract(None, None, notice, "second_missing")
        return HeldContract(second[0], second[1], notice, "second")
    return HeldContract(front[0], front[1], notice, "front")


def load_calendar() -> tuple[list[date], dict[str, Any]]:
    """Trading days: regular sessions whose last own-date bar starts at or after 13:00."""
    sessions = fomc1.sessions()
    sessions["session_date"] = pd.to_datetime(sessions["session_date"]).dt.date
    sessions["last_minute"] = sessions["last_hm_own_date"].map(hm_to_minute)
    regular = sessions.loc[sessions["regular"]].copy()
    keep = regular.loc[regular["last_minute"] >= MIN_LAST_MINUTE]
    drop = regular.loc[regular["last_minute"] < MIN_LAST_MINUTE]
    quiet = sessions.loc[~sessions["regular"]]
    days = sorted(keep["session_date"].tolist())
    gaps: list[dict[str, object]] = []
    for left, right in pairwise(days):
        span = (right - left).days
        if span > 4:
            gaps.append({"from": left.isoformat(), "to": right.isoformat(), "calendar_days": span})
    early = keep.loc[keep["last_minute"] < CLOCK_15]
    info: dict[str, Any] = {
        "n_sessions": len(sessions),
        "n_regular": len(regular),
        "n_trading_days": len(days),
        "first": days[0].isoformat(),
        "last": days[-1].isoformat(),
        "n_not_regular": len(quiet),
        "n_regular_before_1300": len(drop),
        "n_trading_days_last_bar_before_1500": len(early),
        "long_gaps": gaps,
        "trading_day_rule": (
            "regular session whose last bar on its own New York date starts at or after 13:00"
        ),
    }
    return days, info


def load_roll_contracts() -> tuple[
    dict[tuple[str, date], tuple[int, str]],
    dict[tuple[str, date], tuple[int, str]],
]:
    """Front and second contract of each root and session. Ids are kept with symbols."""
    rolls = pd.read_parquet(fomc1.study_dir() / "rolls.parquet")
    rolls = rolls.loc[rolls["root"].isin(ROOTS)].copy()
    rolls["session_date"] = pd.to_datetime(rolls["session_date"]).dt.date
    fronts: dict[tuple[str, date], tuple[int, str]] = {}
    seconds: dict[tuple[str, date], tuple[int, str]] = {}
    for row in rolls.itertuples(index=False):
        key = (str(row.root), row.session_date)
        fronts[key] = (int(row.front_id), str(row.front_symbol))
        if pd.notna(row.second_id) and str(row.second_symbol) not in {"", "nan", "None"}:
            seconds[key] = (int(row.second_id), str(row.second_symbol))
    return fronts, seconds


def load_ticks() -> dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]]:
    """Tick size by ``(instrument_id, raw_symbol)`` over ``first_seen`` .. ``last_seen``."""
    inst = pd.read_parquet(fomc1.study_dir() / "instruments.parquet")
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
    """Expiry date by ``(instrument_id, raw_symbol)`` on the New York calendar."""
    inst = pd.read_parquet(fomc1.study_dir() / "instruments.parquet")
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
    """Tick valid on ``day``. Zero or several matches return NaN. No reference tick."""
    lives = ticks.get((instrument_id, symbol), [])
    start = pd.Timestamp(day, tz="UTC")
    end = start + pd.Timedelta(days=1)
    strict = [tick for first, last, tick in lives if first < end and last >= start]
    if len(strict) == 1:
        return strict[0]
    return math.nan


def tick_regimes() -> dict[str, list[float]]:
    """Distinct tick sizes by root. ZT is the root whose tick changes across contracts."""
    inst = pd.read_parquet(fomc1.study_dir() / "instruments.parquet")
    inst = inst.loc[inst["instrument_class"].eq("F") & inst["root"].isin(ROOTS)].copy()
    out: dict[str, set[float]] = {root: set() for root in ROOTS}
    for row in inst.itertuples(index=False):
        out[str(row.root)].add(float(row.min_price_increment))
    return {root: sorted(values) for root, values in out.items()}


def load_root_bars(root: str) -> dict[tuple[date, int, str], BarSeries]:
    """1-minute bars keyed by session, instrument id and symbol. Prices stay in this map."""
    raw = fomc1.bars_1m(root)
    ny = raw["ts"].dt.tz_convert(NY)
    frame = pd.DataFrame(
        {
            "ts": raw["ts"],
            "session_date": pd.to_datetime(raw["session_date"]).dt.date,
            "instrument_id": raw["instrument_id"].astype("int64"),
            "symbol": raw["symbol"].astype(str),
            "close": raw["close"].astype("float64"),
            "minute": (ny.dt.hour * 60 + ny.dt.minute).astype("int16"),
        }
    )
    finite = np.isfinite(frame["close"].to_numpy(dtype=np.float64))
    frame = frame.loc[finite].sort_values(
        ["session_date", "instrument_id", "symbol", "minute", "ts"], kind="mergesort"
    )
    median = float(frame["close"].median()) if len(frame) else math.nan
    if not (40.0 < median < 250.0):
        msg = f"{root} close scale is outside the futures-point range"
        raise RuntimeError(msg)
    out: dict[tuple[date, int, str], BarSeries] = {}
    grouped = frame.groupby(["session_date", "instrument_id", "symbol"], sort=False)
    for key, sub in grouped:
        out[(key[0], int(key[1]), str(key[2]))] = BarSeries(
            minutes=sub["minute"].to_numpy(dtype=np.int32, copy=True),
            closes=sub["close"].to_numpy(dtype=np.float64, copy=True),
            ts_ns=sub["ts"].astype("int64").to_numpy(copy=True),
        )
    return out


def quote_before(
    book: dict[tuple[date, int, str], BarSeries],
    day: date,
    instrument_id: int,
    symbol: str,
    minute: int,
    *,
    zero_from_ns: int | None = None,
) -> Quote | None:
    """Close of the last bar starting strictly before ``minute``.

    On an early close the day's last bar is that close. ``zero_from_ns`` is the causality
    probe: bars at or after that UTC timestamp are treated as 0 and must not move a price
    whose bar starts earlier.
    """
    series = book.get((day, instrument_id, symbol))
    if series is None or series.minutes.size == 0:
        return None
    closes = series.closes
    if zero_from_ns is not None:
        closes = np.where(series.ts_ns >= zero_from_ns, 0.0, series.closes)
    idx = int(np.searchsorted(series.minutes, minute, side="left") - 1)
    if idx < 0 or not math.isfinite(float(closes[idx])) or float(closes[idx]) <= 0.0:
        return None
    return Quote(
        price=float(closes[idx]),
        bar_ns=int(series.ts_ns[idx]),
        early=bool(int(series.minutes[-1]) < minute),
    )


def load_fomc_events() -> pd.DataFrame:
    """Scheduled and unscheduled statements. Times are New York ``HH:MM`` from the USMPD file."""
    frame = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "fomc_events.csv")
    frame["date"] = pd.to_datetime(frame["date"]).dt.date
    frame["scheduled"] = frame["scheduled"].astype(int)
    frame["sep"] = frame["sep"].astype(int)
    frame["statement_minute"] = frame["statement_et"].map(hm_to_minute)
    frame["press_minute"] = frame["press_conference_et"].map(hm_to_minute)
    return frame.sort_values("date", kind="mergesort").reset_index(drop=True)


def load_macro_dates() -> set[date]:
    """Payrolls and CPI release dates. Both print at 08:30 New York, before the 15:00 clock."""
    frame = pd.read_csv(REPO_ROOT / "configs" / "events" / "us_bls_0830_2009_2026.csv")
    frame["date"] = pd.to_datetime(frame["date"]).dt.date
    keep = frame["event"].isin(["empsit", "cpi"])
    return set(frame.loc[keep, "date"].tolist())


def macro_inside(entry: date, exit_: date, macros: set[date]) -> bool:
    """True when an 08:30 release falls after the entry date and on or before the exit date."""
    return any(entry < day <= exit_ for day in macros)


def eom_intervals(trading_days: list[date]) -> list[tuple[date, date]]:
    """EOM-1 windows as ``(E-3, E)`` at the 15:00 clock, for months with at least four sessions."""
    by_month: dict[tuple[int, int], list[date]] = {}
    for day in trading_days:
        by_month.setdefault((day.year, day.month), []).append(day)
    intervals: list[tuple[date, date]] = []
    for days in by_month.values():
        if len(days) < 4:
            continue
        intervals.append((days[-4], days[-1]))
    return intervals


def clocks_overlap(entry: date, exit_: date, intervals: list[tuple[date, date]]) -> bool:
    """True when ``[15:00 entry, 15:00 exit)`` overlaps any EOM-1 window at the same clock.

    Touching at 15:00 is not an overlap. This is the count that matches the pre-registered
    25 of 69 development meetings; the four calendar dates of each window would flag 30.
    """
    return any(entry < other_exit and other_entry < exit_ for other_entry, other_exit in intervals)


def day_at(days: list[date], index: dict[date, int], anchor: date, offset: int) -> date | None:
    """Trading day ``offset`` steps from ``anchor``. None at either edge of the calendar."""
    i = index.get(anchor)
    if i is None:
        return None
    j = i + offset
    if j < 0 or j >= len(days):
        return None
    return days[j]


def crosses_vendor_gap(entry: date, exit_: date) -> bool:
    """True when the known empty session 2014-10-03 sits strictly inside the hold."""
    return entry < VENDOR_GAP < exit_


def crosses_long_gap(entry: date, exit_: date, gaps: list[tuple[date, date]]) -> bool:
    """True when a trading-day hole longer than four calendar days sits inside the hold."""
    return any(entry <= left and right <= exit_ for left, right in gaps)


def json_ready(value: Any) -> Any:
    """Replace non-finite floats and NumPy scalars so the file is strict JSON."""
    out: Any
    if isinstance(value, dict):
        out = {str(key): json_ready(item) for key, item in value.items()}
    elif isinstance(value, list | tuple):
        out = [json_ready(item) for item in value]
    elif isinstance(value, np.floating | float):
        number = float(value)
        out = None if not math.isfinite(number) else number
    elif isinstance(value, np.integer):
        out = int(value)
    elif isinstance(value, np.bool_):
        out = bool(value)
    elif isinstance(value, date):
        out = value.isoformat()
    else:
        out = value
    return out


def summarise_long(trades: list[dict[str, Any]], duration: float) -> dict[str, float | int | None]:
    """Headline moments of a long-only sample. Means are per event. Windows are not pooled."""
    if not trades:
        return {
            "n_events": 0,
            "mean_net_pbps": None,
            "mean_net_bp": None,
            "median_net_bp": None,
            "nw_t": None,
            "hit_rate": None,
            "mean_gross_pbps": None,
            "gross_nw_t": None,
            "mean_cost_pbps": None,
        }
    net = np.array([row["net_pbps"] for row in trades], dtype=np.float64)
    gross = np.array([row["gross_pbps"] for row in trades], dtype=np.float64)
    cost = np.array([row["cost_pbps"] for row in trades], dtype=np.float64)
    t_net = nw_t(net)
    t_gross = nw_t(gross)
    return {
        "n_events": int(net.size),
        "mean_net_pbps": float(net.mean()),
        "mean_net_bp": float(net.mean() / duration),
        "median_net_bp": float(np.median(net / duration)),
        "nw_t": None if not math.isfinite(t_net) else float(t_net),
        "nw_lag": int(nw_lag(int(net.size))),
        "hit_rate": float(np.mean(net > 0.0)),
        "mean_gross_pbps": float(gross.mean()),
        "gross_nw_t": None if not math.isfinite(t_gross) else float(t_gross),
        "mean_cost_pbps": float(cost.mean()),
    }


def leg_summary(values: list[float]) -> dict[str, float | int | None]:
    """Mean and Newey-West t of one decomposition leg. Gross, per event."""
    series = np.asarray(values, dtype=np.float64)
    series = series[np.isfinite(series)]
    if series.size == 0:
        return {"n": 0, "mean_gross_pbps": None, "nw_t": None}
    t_stat = nw_t(series)
    return {
        "n": int(series.size),
        "mean_gross_pbps": float(series.mean()),
        "nw_t": None if not math.isfinite(t_stat) else float(t_stat),
    }


def summarise_arrays(
    net: np.ndarray,
    gross: np.ndarray,
    cost: np.ndarray,
    duration: float,
) -> dict[str, float | int | None]:
    """Headline moments from aligned net, gross and cost arrays, in price bps."""
    mask = np.isfinite(net) & np.isfinite(gross) & np.isfinite(cost)
    net, gross, cost = net[mask], gross[mask], cost[mask]
    if net.size == 0:
        return summarise_long([], duration)
    t_net = nw_t(net)
    t_gross = nw_t(gross)
    return {
        "n_events": int(net.size),
        "mean_net_pbps": float(net.mean()),
        "mean_net_bp": float(net.mean() / duration),
        "median_net_bp": float(np.median(net / duration)),
        "nw_t": None if not math.isfinite(t_net) else float(t_net),
        "nw_lag": int(nw_lag(int(net.size))),
        "hit_rate": float(np.mean(net > 0.0)),
        "mean_gross_pbps": float(gross.mean()),
        "gross_nw_t": None if not math.isfinite(t_gross) else float(t_gross),
        "mean_cost_pbps": float(cost.mean()),
    }


def build_market() -> dict[str, Any]:
    """Calendar, contracts, ticks and one-minute books. Prices never leave this object."""
    print("loading calendar", flush=True)
    days, info = load_calendar()
    fronts, seconds = load_roll_contracts()
    ticks = load_ticks()
    expiries, expiry_conflicts = load_expiries()
    print("loading bars", flush=True)
    books: dict[str, dict[tuple[date, int, str], BarSeries]] = {}
    for root in ROOTS:
        books[root] = load_root_bars(root)
        print(root, "series", len(books[root]), flush=True)
    gaps = [
        (date.fromisoformat(str(row["from"])), date.fromisoformat(str(row["to"])))
        for row in info["long_gaps"]
    ]
    return {
        "days": days,
        "index": {day: i for i, day in enumerate(days)},
        "calendar_info": info,
        "fronts": fronts,
        "seconds": seconds,
        "ticks": ticks,
        "expiries": expiries,
        "expiry_conflicts": expiry_conflicts,
        "last_business": last_business_map(days),
        "books": books,
        "events": load_fomc_events(),
        "macros": load_macro_dates(),
        "eom": eom_intervals(days),
        "gaps": gaps,
        "tick_sizes": tick_regimes(),
    }


def hold_contract(market: dict[str, Any], root: str, entry: date, exit_: date) -> HeldContract:
    """Contract for one hold. First notice on or before the exit day selects the second."""
    return choose_contract(
        root,
        entry,
        exit_,
        market["fronts"],
        market["seconds"],
        expiries=market["expiries"],
        last_business=market["last_business"],
    )


def evaluate_hold(
    market: dict[str, Any],
    root: str,
    entry: date,
    exit_: date,
    *,
    entry_minute: int,
    exit_minute: int,
    position: int = 1,
    zero_from_ns: int | None = None,
) -> dict[str, Any]:
    """One round trip in a single contract. ``reason`` is set when the trade cannot be marked.

    Gross price bps are ``position`` times the raw price return. Cost is one tick plus
    USD 2.50 at the entry price, and is subtracted for a long or a short. No price is stored.
    """
    blank: dict[str, Any] = {
        "root": root,
        "symbol": None,
        "slot": None,
        "instrument_id": None,
        "entry_date": entry.isoformat(),
        "exit_date": exit_.isoformat(),
        "entry_minute": entry_minute,
        "exit_minute": exit_minute,
        "position": position,
        "gross_pbps": math.nan,
        "tick_pbps": math.nan,
        "fee_pbps": math.nan,
        "cost_pbps": math.nan,
        "net_pbps": math.nan,
        "early_entry": False,
        "early_exit": False,
        "reason": None,
    }
    reason = _hold_reason(
        market,
        root,
        entry,
        exit_,
        blank,
        entry_minute=entry_minute,
        exit_minute=exit_minute,
        position=position,
        zero_from_ns=zero_from_ns,
    )
    blank["reason"] = reason
    return blank


def _hold_reason(
    market: dict[str, Any],
    root: str,
    entry: date,
    exit_: date,
    blank: dict[str, Any],
    *,
    entry_minute: int,
    exit_minute: int,
    position: int,
    zero_from_ns: int | None,
) -> str | None:
    """Why a hold cannot be marked, or None after ``blank`` is filled. Priority is fixed."""
    if root == "TN" and entry < TN_START:
        return "tn_before_launch"
    if crosses_vendor_gap(entry, exit_):
        return "vendor_gap_2014_10_03"
    held = hold_contract(market, root, entry, exit_)
    blank["slot"] = held.slot
    blank["symbol"] = held.symbol
    blank["instrument_id"] = held.instrument_id
    blocked = _contract_block(held)
    if blocked is not None:
        return blocked
    return _fill_hold(
        market,
        root,
        entry,
        exit_,
        blank,
        held=held,
        entry_minute=entry_minute,
        exit_minute=exit_minute,
        position=position,
        zero_from_ns=zero_from_ns,
    )


def _contract_block(held: HeldContract) -> str | None:
    """Slot or identity failure. Anything else is an unknown expiry."""
    identified = (
        held.slot in {"front", "second"}
        and held.instrument_id is not None
        and held.symbol is not None
    )
    if identified:
        return None
    if held.slot in {"no_front", "second_missing"}:
        return held.slot
    return "expiry_unknown"


def _fill_hold(
    market: dict[str, Any],
    root: str,
    entry: date,
    exit_: date,
    blank: dict[str, Any],
    *,
    held: HeldContract,
    entry_minute: int,
    exit_minute: int,
    position: int,
    zero_from_ns: int | None,
) -> str | None:
    """Mark the round trip. Returns the failure reason, or None when ``blank`` is filled."""
    instrument = held.instrument_id
    symbol = held.symbol
    if instrument is None or symbol is None:
        return "expiry_unknown"
    book = market["books"][root]
    entry_quote = quote_before(
        book, entry, instrument, symbol, entry_minute, zero_from_ns=zero_from_ns
    )
    exit_quote = quote_before(
        book, exit_, instrument, symbol, exit_minute, zero_from_ns=zero_from_ns
    )
    if entry_quote is None:
        return "no_entry_price"
    if exit_quote is None:
        return "no_exit_price"
    tick = tick_on(market["ticks"], instrument, symbol, entry)
    if not math.isfinite(tick):
        return "tick_not_matched"
    raw = price_return_pbps(entry_quote.price, exit_quote.price)
    tick_pbps, fee_pbps = cost_parts(entry_quote.price, tick, POINT_VALUE_USD[root])
    if not (math.isfinite(raw) and math.isfinite(tick_pbps) and math.isfinite(fee_pbps)):
        return "non_finite_return"
    gross = position * raw
    cost = tick_pbps + fee_pbps
    blank.update(
        {
            "gross_pbps": gross,
            "tick_pbps": tick_pbps,
            "fee_pbps": fee_pbps,
            "cost_pbps": cost,
            "net_pbps": gross - cost,
            "early_entry": entry_quote.early,
            "early_exit": exit_quote.early,
        }
    )
    return None


def raw_span(
    market: dict[str, Any],
    root: str,
    entry: date,
    exit_: date,
    *,
    entry_minute: int,
    exit_minute: int,
    zero_from_ns: int | None = None,
) -> float:
    """Gross price bps of a long span, without costs. NaN when it cannot be marked."""
    trade = evaluate_hold(
        market,
        root,
        entry,
        exit_,
        entry_minute=entry_minute,
        exit_minute=exit_minute,
        position=1,
        zero_from_ns=zero_from_ns,
    )
    if trade["reason"] is not None:
        return math.nan
    return float(trade["gross_pbps"])


def meeting_rows(market: dict[str, Any]) -> list[dict[str, Any]]:
    """One row per scheduled in-sample meeting, with the primary-window calendar attached."""
    days: list[date] = market["days"]
    index: dict[date, int] = market["index"]
    rows: list[dict[str, Any]] = []
    for event in market["events"].itertuples(index=False):
        sample = window_of(event.date)
        if int(event.scheduled) != 1 or sample is None:
            continue
        entry = day_at(days, index, event.date, PRIMARY_ENTRY_OFFSET)
        exit_ = day_at(days, index, event.date, PRIMARY_EXIT_OFFSET)
        if entry is None or exit_ is None:
            continue
        rows.append(
            {
                "date": event.date,
                "window": sample,
                "statement_minute": int(event.statement_minute),
                "press_minute": int(event.press_minute),
                "sep": int(event.sep) == 1,
                "statement_et": str(event.statement_et),
                "entry": entry,
                "exit": exit_,
                "month_end": clocks_overlap(entry, exit_, market["eom"]),
            }
        )
    return rows


def calendar_overlap_counts(market: dict[str, Any]) -> dict[str, dict[str, int]]:
    """Meetings whose 15:00 window overlaps an EOM-1 window, before any price filter."""
    counts = {
        name: {"n": 0, "overlap": 0, "non_overlap": 0} for name in ("development", "validation")
    }
    for row in meeting_rows(market):
        bucket = counts[row["window"]]
        bucket["n"] += 1
        bucket["overlap" if row["month_end"] else "non_overlap"] += 1
    return counts


def attach_flags(
    trade: dict[str, Any], row: dict[str, Any], market: dict[str, Any]
) -> dict[str, Any]:
    """Calendar flags that do not depend on the fill. Dates stay as ISO strings."""
    entry = date.fromisoformat(trade["entry_date"])
    exit_ = date.fromisoformat(trade["exit_date"])
    trade["date"] = row["date"].isoformat()
    trade["window"] = row["window"]
    trade["statement_et"] = row["statement_et"]
    trade["sep"] = row["sep"]
    trade["has_press_conference"] = row["press_minute"] >= 0
    trade["month_end_overlap"] = row["month_end"]
    trade["macro_inside"] = macro_inside(entry, exit_, market["macros"])
    trade["mdp2_entry"] = entry <= MDP2_END
    trade["crossed_long_gap"] = crosses_long_gap(entry, exit_, market["gaps"])
    trade["year"] = row["date"].year
    return trade


def primary_trades(
    market: dict[str, Any], minute: int
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Long ZN from the primary entry clock to the primary exit clock."""
    filled: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    for row in meeting_rows(market):
        trade = evaluate_hold(
            market,
            "ZN",
            row["entry"],
            row["exit"],
            entry_minute=minute,
            exit_minute=minute,
            position=1,
        )
        attach_flags(trade, row, market)
        if trade["reason"] is not None:
            failed.append({"date": trade["date"], "reason": str(trade["reason"]), "leg": "H1"})
            continue
        filled.append(trade)
    return filled, failed


def zt_trail_by_entry(market: dict[str, Any]) -> dict[date, float]:
    """Sum of the 20 one-day ZT price-bps returns that end at or before the entry clock.

    Each day is marked in its own contract. A missing day makes every trail that needs it NaN.
    The sign is known at the entry clock: the last leg ends at that clock.
    """
    days: list[date] = market["days"]
    one_day: dict[date, float] = {}
    for prev, day in pairwise(days):
        one_day[day] = raw_span(
            market, "ZT", prev, day, entry_minute=CLOCK_15, exit_minute=CLOCK_15
        )
    trail: dict[date, float] = {}
    for i, day in enumerate(days):
        if i < ZT_TRAIL_DAYS:
            trail[day] = math.nan
            continue
        legs = [one_day[days[i - ZT_TRAIL_DAYS + step + 1]] for step in range(ZT_TRAIL_DAYS)]
        trail[day] = float(np.sum(legs)) if np.isfinite(legs).all() else math.nan
    return trail


def add_rates_flag(trades: list[dict[str, Any]], trail: dict[date, float]) -> None:
    """H-F3 flag: trailing 20-day ZT price return strictly positive (yields fell into entry)."""
    for trade in trades:
        entry = date.fromisoformat(str(trade["entry_date"]))
        value = trail.get(entry, math.nan)
        trade["zt_trail_pbps"] = value
        trade["rates_falling"] = bool(math.isfinite(value) and value > 0.0)
        trade["rates_known"] = bool(math.isfinite(value))


def by_window(trades: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Split a trade list. Development and validation are never concatenated for a mean."""
    out = {"development": [], "validation": []}
    for trade in trades:
        out[str(trade["window"])].append(trade)
    return out


def public_h1_event(trade: dict[str, Any]) -> dict[str, Any]:
    """Event row safe to publish: dates, symbol and derived returns, no prices."""
    duration = DURATION["ZN"]
    return {
        "date": trade["date"],
        "window": trade["window"],
        "symbol": trade["symbol"],
        "slot": trade["slot"],
        "entry_date": trade["entry_date"],
        "exit_date": trade["exit_date"],
        "gross_pbps": trade["gross_pbps"],
        "tick_pbps": trade["tick_pbps"],
        "fee_pbps": trade["fee_pbps"],
        "cost_pbps": trade["cost_pbps"],
        "net_pbps": trade["net_pbps"],
        "net_bp": to_bp(float(trade["net_pbps"]), duration),
        "month_end_overlap": trade["month_end_overlap"],
        "sep": trade["sep"],
        "has_press_conference": trade["has_press_conference"],
        "macro_inside": trade["macro_inside"],
        "rates_falling": trade["rates_falling"],
        "rates_known": trade["rates_known"],
        "early_entry": trade["early_entry"],
        "early_exit": trade["early_exit"],
        "mdp2_entry": trade["mdp2_entry"],
        "crossed_long_gap": trade["crossed_long_gap"],
        "year": trade["year"],
        "statement_et": trade["statement_et"],
    }


def cell_trades(
    market: dict[str, Any],
    root: str,
    entry_offset: int,
    exit_offset: int,
    minute: int,
) -> tuple[list[dict[str, Any]], int]:
    """Development and validation fills for one secondary cell. The second value is exclusions."""
    days: list[date] = market["days"]
    index: dict[date, int] = market["index"]
    filled: list[dict[str, Any]] = []
    excluded = 0
    for row in meeting_rows(market):
        anchor = row["date"]
        entry = day_at(days, index, anchor, entry_offset)
        exit_ = day_at(days, index, anchor, exit_offset)
        if entry is None or exit_ is None:
            excluded += 1
            continue
        if root == "DV01":
            trade = basket_trade(market, entry, exit_, minute, row)
        else:
            trade = evaluate_hold(
                market,
                root,
                entry,
                exit_,
                entry_minute=minute,
                exit_minute=minute,
                position=1,
            )
            attach_flags(trade, row, market)
        if trade["reason"] is not None:
            if row["window"] == "development":
                excluded += 1
            continue
        filled.append(trade)
    return filled, excluded


def basket_trade(
    market: dict[str, Any],
    entry: date,
    exit_: date,
    minute: int,
    row: dict[str, Any],
) -> dict[str, Any]:
    """Equal-DV01 basket of ZF, ZN, ZB and UB. A missing leg drops the meeting."""
    legs = [
        evaluate_hold(
            market, root, entry, exit_, entry_minute=minute, exit_minute=minute, position=1
        )
        for root in BASKET_ROOTS
    ]
    failed = [leg for leg in legs if leg["reason"] is not None]
    duration = harmonic_duration()
    if failed:
        return {"reason": "missing leg " + ",".join(str(leg["root"]) for leg in failed)}
    gross_bp = float(np.mean([leg["gross_pbps"] / DURATION[leg["root"]] for leg in legs]))
    tick_bp = float(np.mean([leg["tick_pbps"] / DURATION[leg["root"]] for leg in legs]))
    fee_bp = float(np.mean([leg["fee_pbps"] / DURATION[leg["root"]] for leg in legs]))
    trade = dict(legs[BASKET_ROOTS.index("ZN")])
    trade["root"] = "DV01"
    trade["symbol"] = "ZF+ZN+ZB+UB"
    trade["slot"] = "basket"
    trade["instrument_id"] = None
    trade["gross_pbps"] = gross_bp * duration
    trade["tick_pbps"] = tick_bp * duration
    trade["fee_pbps"] = fee_bp * duration
    trade["cost_pbps"] = trade["tick_pbps"] + trade["fee_pbps"]
    trade["net_pbps"] = trade["gross_pbps"] - trade["cost_pbps"]
    trade["reason"] = None
    trade["early_entry"] = any(leg["early_entry"] for leg in legs)
    trade["early_exit"] = any(leg["early_exit"] for leg in legs)
    return attach_flags(trade, row, market)


def h1_family(
    market: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """35 development cells plus four conditioners. Holm is applied by the caller."""
    cells: list[dict[str, Any]] = []
    sharpes: list[float] = []
    for root in H1_ROOTS:
        for label, entry_offset, exit_offset in H1_WINDOWS:
            filled, excluded = cell_trades(market, root, entry_offset, exit_offset, CLOCK_15)
            dev = [row for row in filled if row["window"] == "development"]
            duration = harmonic_duration() if root == "DV01" else DURATION[root]
            summary = summarise_long(dev, duration)
            net = np.array([row["net_pbps"] for row in dev], dtype=np.float64)
            sharpe, skew, kurt = per_event_sr(net)
            sharpes.append(sharpe)
            t_stat = summary["nw_t"]
            cells.append(
                {
                    "root": root,
                    "window": label,
                    "entry_offset": entry_offset,
                    "exit_offset": exit_offset,
                    "clock": "15:00",
                    "n_events": summary["n_events"],
                    "n_excluded": excluded,
                    "mean_net_pbps": summary["mean_net_pbps"],
                    "mean_net_bp": summary["mean_net_bp"],
                    "nw_t": t_stat,
                    "hit_rate": summary["hit_rate"],
                    "p": two_sided_p(float(t_stat) if t_stat is not None else math.nan),
                    "sharpe": sharpe,
                    "skew": skew,
                    "kurtosis_pearson": kurt,
                    "duration": duration,
                }
            )
    return cells, [], {"sharpes": sharpes}


def conditioner_tests(trades: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Four development contrasts. Each contrast is one Holm test, the high-minus-low slope."""
    dev = [row for row in trades if row["window"] == "development"]
    specs = [
        ("H-F1", "SEP meetings versus the rest", dev, lambda row: bool(row["sep"])),
        (
            "H-F2",
            "2011-2018 press conference versus none",
            [row for row in dev if int(row["year"]) >= 2011],
            lambda row: bool(row["has_press_conference"]),
        ),
        (
            "H-F3",
            "trailing 20-day ZT return positive (yields fell into the entry)",
            [row for row in dev if row["rates_known"]],
            lambda row: bool(row["rates_falling"]),
        ),
        (
            "H-F4",
            "month-end overlap versus none",
            dev,
            lambda row: bool(row["month_end_overlap"]),
        ),
    ]
    out: list[dict[str, Any]] = []
    for name, description, sample, flag in specs:
        high = np.array([1.0 if flag(row) else 0.0 for row in sample], dtype=np.float64)
        net = np.array([row["net_pbps"] for row in sample], dtype=np.float64)
        diff, t_stat, n = hac_diff(net, high)
        high_mean = float(net[high == 1.0].mean()) if np.any(high == 1.0) else math.nan
        low_mean = float(net[high == 0.0].mean()) if np.any(high == 0.0) else math.nan
        out.append(
            {
                "id": name,
                "description": description,
                "n": n,
                "n_high": int(np.sum(high == 1.0)),
                "n_low": int(np.sum(high == 0.0)),
                "high_mean_net_pbps": high_mean,
                "low_mean_net_pbps": low_mean,
                "diff_pbps": diff,
                "hac_t": t_stat,
                "p": two_sided_p(t_stat),
            }
        )
    return out


def apply_holm(records: list[dict[str, Any]]) -> None:
    """Write ``holm_p`` in place. Non-finite raw p-values enter Holm as 1."""
    raw = np.array(
        [row["p"] if row["p"] is not None else math.nan for row in records], dtype=np.float64
    )
    adjusted = holm_adjust(raw)
    for row, value in zip(records, adjusted, strict=True):
        row["holm_p"] = float(value)


def best_cell_dsr(cells: list[dict[str, Any]]) -> dict[str, Any]:
    """Deflated Sharpe of the development cell with the highest per-event Sharpe."""
    ranked = [row for row in cells if math.isfinite(float(row["sharpe"]))]
    variance, n_var = sharpe_cross_section_var([float(row["sharpe"]) for row in cells])
    if not ranked:
        payload = deflated_sharpe(math.nan, 0, N_H1_CELLS, math.nan, math.nan, sr_variance=variance)
        payload["cell"] = None
        payload["n_sharpes_in_variance"] = n_var
        return payload
    best = max(ranked, key=lambda row: (float(row["sharpe"]), str(row["root"]), str(row["window"])))
    payload = deflated_sharpe(
        float(best["sharpe"]),
        int(best["n_events"]),
        N_H1_CELLS,
        float(best["skew"]),
        float(best["kurtosis_pearson"]),
        sr_variance=variance,
    )
    payload["cell"] = f"{best['root']}|{best['window']}|15:00"
    payload["mean_net_pbps"] = best["mean_net_pbps"]
    payload["nw_t"] = best["nw_t"]
    payload["n_sharpes_in_variance"] = n_var
    payload["selection"] = "highest development per-event Sharpe among the 35 grid cells"
    return payload


def placebo_sample(
    market: dict[str, Any],
    contaminated: set[int],
    *,
    drop_month_end: bool,
) -> dict[str, dict[str, float | int | None]]:
    """Three-day ZN long on days whose window is clear of every statement by two trading days.

    Gross is compared with gross. A start whose exit leaves its window is dropped so the
    development mean does not use a validation price.
    """
    days: list[date] = market["days"]
    out: dict[str, list[dict[str, float]]] = {"development": [], "validation": []}
    for i in range(len(days) - PLACEBO_HOLD):
        if any((i + step) in contaminated for step in range(PLACEBO_HOLD + 1)):
            continue
        entry, exit_ = days[i], days[i + PLACEBO_HOLD]
        sample = window_of(entry)
        if sample is None or window_of(exit_) != sample:
            continue
        if drop_month_end and clocks_overlap(entry, exit_, market["eom"]):
            continue
        trade = evaluate_hold(
            market,
            "ZN",
            entry,
            exit_,
            entry_minute=CLOCK_15,
            exit_minute=CLOCK_15,
            position=1,
        )
        if trade["reason"] is not None:
            continue
        out[sample].append(trade)
    return {name: summarise_long(rows, DURATION["ZN"]) for name, rows in out.items()}


def contaminated_indices(market: dict[str, Any]) -> set[int]:
    """Trading-day indexes within two sessions of any statement, scheduled or not.

    A statement that is not itself a trading day contaminates the previous session and the
    next one, each with the same two-day buffer. That keeps Sunday announcements out of
    the placebo without treating them as tradable entries.
    """
    days: list[date] = market["days"]
    index: dict[date, int] = market["index"]
    bad: set[int] = set()
    for event in market["events"].itertuples(index=False):
        centers: list[int] = []
        if event.date in index:
            centers.append(index[event.date])
        else:
            prev = max((i for i, day in enumerate(days) if day < event.date), default=None)
            nxt = next((i for i, day in enumerate(days) if day > event.date), None)
            if prev is not None:
                centers.append(prev)
            if nxt is not None:
                centers.append(nxt)
        for center in centers:
            for j in range(center - PLACEBO_BUFFER, center + PLACEBO_BUFFER + 1):
                if 0 <= j < len(days):
                    bad.add(j)
    return bad


def span_in_held(
    market: dict[str, Any],
    root: str,
    held: HeldContract,
    day0: date,
    *,
    minute0: int,
    day1: date,
    minute1: int,
) -> float:
    """Gross price bps in a contract already chosen. NaN when either clock is missing."""
    if held.instrument_id is None or held.symbol is None or held.slot not in {"front", "second"}:
        return math.nan
    book = market["books"][root]
    start = quote_before(book, day0, held.instrument_id, held.symbol, minute0)
    end = quote_before(book, day1, held.instrument_id, held.symbol, minute1)
    if start is None or end is None:
        return math.nan
    return price_return_pbps(start.price, end.price)


def decomposition(market: dict[str, Any]) -> dict[str, dict[str, dict[str, float | int | None]]]:
    """Close-to-close gross ZN returns of T-2..T+2, and the statement-day split on T.

    Each close-to-close day is its own one-day contract. The two statement pieces share
    the contract of the T close-to-close leg, so they are marks in one instrument.
    """
    days: list[date] = market["days"]
    index: dict[date, int] = market["index"]
    labels = ("T-2", "T-1", "T", "T+1", "T+2")
    buckets: dict[str, dict[str, list[float]]] = {
        name: {label: [] for label in (*labels, "T_pre_statement", "T_statement_to_1500")}
        for name in ("development", "validation")
    }
    for row in meeting_rows(market):
        anchor = row["date"]
        i = index[anchor]
        for offset, label in zip(range(-2, 3), labels, strict=True):
            if i + offset - 1 < 0 or i + offset >= len(days):
                continue
            value = raw_span(
                market,
                "ZN",
                days[i + offset - 1],
                days[i + offset],
                entry_minute=CLOCK_15,
                exit_minute=CLOCK_15,
            )
            if math.isfinite(value):
                buckets[row["window"]][label].append(value)
        statement = row["statement_minute"]
        if statement < 0 or i - 1 < 0:
            continue
        held = hold_contract(market, "ZN", days[i - 1], anchor)
        pre = span_in_held(
            market, "ZN", held, days[i - 1], minute0=CLOCK_15, day1=anchor, minute1=statement - 10
        )
        post = span_in_held(
            market, "ZN", held, anchor, minute0=statement - 10, day1=anchor, minute1=CLOCK_15
        )
        if math.isfinite(pre):
            buckets[row["window"]]["T_pre_statement"].append(pre)
        if math.isfinite(post):
            buckets[row["window"]]["T_statement_to_1500"].append(post)
    return {
        name: {label: leg_summary(values) for label, values in legs.items()}
        for name, legs in buckets.items()
    }


def average_path(market: dict[str, Any]) -> dict[str, Any]:
    """Mean cumulative ZN price bps from 15:00 on T-5, one contract through T+5."""
    days: list[date] = market["days"]
    index: dict[date, int] = market["index"]
    store: dict[str, list[list[float]]] = {"development": [], "validation": []}
    skipped = {"development": 0, "validation": 0}
    for row in meeting_rows(market):
        anchor = row["date"]
        i = index[anchor]
        if i - 5 < 0 or i + 5 >= len(days):
            skipped[row["window"]] += 1
            continue
        entry, exit_ = days[i - 5], days[i + 5]
        if crosses_vendor_gap(entry, exit_):
            skipped[row["window"]] += 1
            continue
        held = hold_contract(market, "ZN", entry, exit_)
        if (
            held.instrument_id is None
            or held.symbol is None
            or held.slot not in {"front", "second"}
        ):
            skipped[row["window"]] += 1
            continue
        quotes = [
            quote_before(
                market["books"]["ZN"], days[i + offset], held.instrument_id, held.symbol, CLOCK_15
            )
            for offset in PATH_OFFSETS
        ]
        if any(quote is None for quote in quotes):
            skipped[row["window"]] += 1
            continue
        base = quotes[0].price if quotes[0] is not None else math.nan
        path = [price_return_pbps(base, quote.price) for quote in quotes if quote is not None]
        store[row["window"]].append(path)
    means: dict[str, list[float | None]] = {}
    counts: dict[str, int] = {}
    for name, paths in store.items():
        counts[name] = len(paths)
        if not paths:
            means[name] = [None] * len(PATH_OFFSETS)
            continue
        matrix = np.asarray(paths, dtype=np.float64)
        means[name] = [
            float(value) if math.isfinite(value) else None for value in matrix.mean(axis=0)
        ]
    return {
        "offsets": list(PATH_OFFSETS),
        "mean_gross_pbps": means,
        "n": counts,
        "n_skipped": skipped,
    }


def grouped_summary(
    trades: list[dict[str, Any]],
    key_fn: Any,
    duration: float,
) -> dict[str, dict[str, float | int | None]]:
    """Per-event summary inside each key. Used for years and the two regime slices."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for trade in trades:
        groups.setdefault(str(key_fn(trade)), []).append(trade)
    return {name: summarise_long(rows, duration) for name, rows in sorted(groups.items())}


def stressed_summary(
    trades: list[dict[str, Any]], duration: float
) -> dict[str, float | int | None]:
    """Same gross P&L with the tick charged at 1.5. The USD 2.50 fee is not scaled."""
    if not trades:
        return summarise_long([], duration)
    gross = np.array([row["gross_pbps"] for row in trades], dtype=np.float64)
    cost = np.array([1.5 * row["tick_pbps"] + row["fee_pbps"] for row in trades], dtype=np.float64)
    return summarise_arrays(gross - cost, gross, cost, duration)


def robustness(market: dict[str, Any], trades: list[dict[str, Any]]) -> dict[str, Any]:
    """Pre-registered checks that are not in the Holm family."""
    duration = DURATION["ZN"]
    split = by_window(trades)
    clock16, failed16 = primary_trades(market, CLOCK_16)
    no_macro = {
        name: [row for row in rows if not row["macro_inside"]] for name, rows in split.items()
    }
    dropped = {name: sum(1 for row in rows if row["macro_inside"]) for name, rows in split.items()}
    dev = split["development"]
    return {
        "by_year": {
            name: grouped_summary(rows, lambda row: row["year"], duration)
            for name, rows in split.items()
        },
        "zlb": {
            "y2010_2015": summarise_long(
                [row for row in dev if int(row["year"]) <= 2015], duration
            ),
            "y2016_2018": summarise_long(
                [row for row in dev if int(row["year"]) >= 2016], duration
            ),
        },
        "cost_1_5_tick": {name: stressed_summary(rows, duration) for name, rows in split.items()},
        "drop_payroll_cpi": {
            "development": summarise_long(no_macro["development"], duration),
            "validation": summarise_long(no_macro["validation"], duration),
            "n_dropped": dropped,
        },
        "clock_16:00": {
            "development": summarise_long(by_window(clock16)["development"], duration),
            "validation": summarise_long(by_window(clock16)["validation"], duration),
            "n_excluded": len(failed16),
        },
        "mdp2": {
            "entry_on_or_before_2015_11_19": summarise_long(
                [row for row in dev if row["mdp2_entry"]], duration
            ),
            "entry_after_2015_11_19": summarise_long(
                [row for row in dev if not row["mdp2_entry"]], duration
            ),
        },
    }


def overlap_block(
    trades: list[dict[str, Any]], calendar_counts: dict[str, dict[str, int]]
) -> dict[str, Any]:
    """Traded overlapping and non-overlapping meetings, plus the calendar count of 25."""
    duration = DURATION["ZN"]
    block: dict[str, Any] = {
        "definition": (
            "15:00 on T-2 to 15:00 on T+1 overlaps 15:00 on E-3 to 15:00 on E; "
            "touching at 15:00 does not count"
        ),
        "calendar": calendar_counts,
    }
    for name in ("development", "validation"):
        rows = [row for row in trades if row["window"] == name]
        block[f"{name}_overlapping"] = summarise_long(
            [row for row in rows if row["month_end_overlap"]], duration
        )
        block[f"{name}_non_overlapping"] = summarise_long(
            [row for row in rows if not row["month_end_overlap"]], duration
        )
    return block


def h1_self_check(market: dict[str, Any], trades: list[dict[str, Any]]) -> dict[str, Any]:
    """Corrupt every bar from the entry minute on. Entry price and the long decision stay put."""
    dev = next(row for row in trades if row["window"] == "development")
    entry = date.fromisoformat(str(dev["entry_date"]))
    exit_ = date.fromisoformat(str(dev["exit_date"]))
    instrument = int(dev["instrument_id"])
    symbol = str(dev["symbol"])
    cutoff = clock_ns(entry, int(dev["entry_minute"]))
    book = market["books"]["ZN"]
    before = quote_before(book, entry, instrument, symbol, int(dev["entry_minute"]))
    after = quote_before(
        book, entry, instrument, symbol, int(dev["entry_minute"]), zero_from_ns=cutoff
    )
    exit_before = quote_before(book, exit_, instrument, symbol, int(dev["exit_minute"]))
    exit_after = quote_before(
        book, exit_, instrument, symbol, int(dev["exit_minute"]), zero_from_ns=cutoff
    )
    if before is None or after is None or exit_before is None:
        msg = "H1 self-check could not reprice the probe meeting"
        raise RuntimeError(msg)
    entry_same = before.price == after.price
    exit_changed = exit_after is None or exit_after.price != exit_before.price
    if not entry_same or not exit_changed:
        msg = "H1 causality self-check failed"
        raise RuntimeError(msg)
    return {
        "date": dev["date"],
        "entry_price_unchanged": True,
        "decision": "long",
        "decision_unchanged": True,
        "exit_price_changed": True,
        "note": (
            "Prices are not written out. Bars at or after 15:00 on T-2 were zeroed, "
            "including later sessions; the entry close and the long decision did not change."
        ),
    }


def kill_h1(
    primary: dict[str, dict[str, Any]],
    placebo: dict[str, Any],
    overlap: dict[str, Any],
) -> dict[str, Any]:
    """Four gates that decide H1. The holdout is not in this extract."""
    dev = primary["development"]
    val = primary["validation"]
    dev_mean = dev["mean_net_pbps"]
    dev_t = dev["nw_t"]
    dev_pass = dev_mean is not None and dev_mean > 0.0 and dev_t is not None and dev_t >= 1.0
    val_mean = val["mean_net_pbps"]
    val_pass = val_mean is not None and val_mean > 0.0
    fomc_gross = dev["mean_gross_pbps"]
    plac = placebo["development"]
    plac_gross = plac["mean_gross_pbps"]
    plac_t = plac["gross_nw_t"]
    placebo_ready = fomc_gross is not None and plac_gross is not None and plac_t is not None
    placebo_reject = bool(
        placebo_ready and plac_gross >= 0.5 * float(fomc_gross) and float(plac_t) >= 2.0
    )
    nonoverlap = overlap["development_non_overlapping"]["mean_net_pbps"]
    month_pass = nonoverlap is not None and nonoverlap > 0.0
    gates = {
        "development": {
            "verdict": "pass" if dev_pass else "reject",
            "rule": "mean net > 0 and NW t >= 1",
            "mean_net_pbps": dev_mean,
            "nw_t": dev_t,
        },
        "validation": {
            "verdict": "pass" if val_pass else "reject",
            "rule": "mean net > 0",
            "mean_net_pbps": val_mean,
        },
        "placebo": {
            "verdict": "reject" if (not placebo_ready or placebo_reject) else "pass",
            "rule": (
                "reject when other-days gross mean is at least half the FOMC gross mean and t >= 2"
            ),
            "fomc_mean_gross_pbps": fomc_gross,
            "placebo_mean_gross_pbps": plac_gross,
            "placebo_gross_nw_t": plac_t,
            "half_fomc_gross_pbps": None if fomc_gross is None else 0.5 * float(fomc_gross),
        },
        "month_end": {
            "verdict": "pass" if month_pass else "reject",
            "rule": "non-overlapping development mean net > 0",
            "mean_net_pbps": nonoverlap,
            "n_events": overlap["development_non_overlapping"]["n_events"],
        },
        "holdout": {
            "verdict": "not_run",
            "rule": "run once by Claude, only if the four gates pass",
            "evidence": "the extract has no prices from 2023-01-01 on",
        },
    }
    passed = all(
        gates[name]["verdict"] == "pass"
        for name in ("development", "validation", "placebo", "month_end")
    )
    gates["overall"] = "pending_holdout" if passed else "reject"
    return gates


def press_rows(market: dict[str, Any]) -> list[dict[str, Any]]:
    """Scheduled press conferences inside the priced sample, in statement order."""
    rows: list[dict[str, Any]] = []
    for event in market["events"].itertuples(index=False):
        sample = window_of(event.date)
        if int(event.scheduled) != 1 or sample is None or int(event.press_minute) < 0:
            continue
        rows.append(
            {
                "date": event.date,
                "window": sample,
                "statement_minute": int(event.statement_minute),
                "press_minute": int(event.press_minute),
                "year": event.date.year,
            }
        )
    return rows


def h2_observations(market: dict[str, Any], root: str) -> list[dict[str, Any]]:
    """Statement move and press-conference returns for one root. No position yet.

    The statement move is the price return from S-10 to the press-conference start.
    Each exit is the return from that start to P+30, P+60 or P+90 in the same contract.
    """
    out: list[dict[str, Any]] = []
    for row in press_rows(market):
        day = row["date"]
        start = row["statement_minute"] - 10
        press = row["press_minute"]
        record: dict[str, Any] = {
            "date": day.isoformat(),
            "window": row["window"],
            "year": row["year"],
            "root": root,
            "m_s_pbps": math.nan,
            "r_pbps": {},
            "cost_pbps": math.nan,
            "tick_pbps": math.nan,
            "fee_pbps": math.nan,
            "symbol": None,
            "slot": None,
            "instrument_id": None,
            "press_minute": press,
            "reason": None,
        }
        if start < 11 * 60 or press < 11 * 60:
            record["reason"] = "clock_outside_extract"
            out.append(record)
            continue
        held = hold_contract(market, root, day, day)
        record["symbol"] = held.symbol
        record["slot"] = held.slot
        record["instrument_id"] = held.instrument_id
        if (
            held.instrument_id is None
            or held.symbol is None
            or held.slot not in {"front", "second"}
        ):
            record["reason"] = held.slot if held.slot else "no_contract"
            out.append(record)
            continue
        book = market["books"][root]
        entry_s = quote_before(book, day, held.instrument_id, held.symbol, start)
        at_press = quote_before(book, day, held.instrument_id, held.symbol, press)
        if entry_s is None or at_press is None:
            record["reason"] = "no_statement_price"
            out.append(record)
            continue
        record["m_s_pbps"] = price_return_pbps(entry_s.price, at_press.price)
        tick = tick_on(market["ticks"], held.instrument_id, held.symbol, day)
        tick_pbps, fee_pbps = cost_parts(at_press.price, tick, POINT_VALUE_USD[root])
        record["tick_pbps"] = tick_pbps
        record["fee_pbps"] = fee_pbps
        record["cost_pbps"] = tick_pbps + fee_pbps
        if not math.isfinite(record["cost_pbps"]):
            record["reason"] = "tick_not_matched"
            out.append(record)
            continue
        for horizon in H2_EXITS:
            exit_quote = quote_before(book, day, held.instrument_id, held.symbol, press + horizon)
            record["r_pbps"][horizon] = (
                math.nan
                if exit_quote is None
                else price_return_pbps(at_press.price, exit_quote.price)
            )
        out.append(record)
    return out


def trailing_corr(rows: list[dict[str, Any]], i: int, lookback: int, minimum: int) -> float:
    """Correlation of statement and P+60 moves over the previous ``lookback`` press conferences.

    The window is the previous meetings, not the previous finite pairs. At least ``minimum``
    finite pairs are required. Later meetings, including the holdout, are never read.
    """
    window = rows[max(0, i - lookback) : i]
    left = [float(row["m_s_pbps"]) for row in window]
    right = [float(row["r_pbps"].get(60, math.nan)) for row in window]
    finite = [
        (x, y) for x, y in zip(left, right, strict=True) if math.isfinite(x) and math.isfinite(y)
    ]
    if len(finite) < minimum:
        return math.nan
    return pearson(
        np.array([pair[0] for pair in finite]),
        np.array([pair[1] for pair in finite]),
    )


def h2_position(rule: str, m_s: float, corr: float) -> int:
    """Follow, fade, or the regime rule. Zero is flat: no cost and no trade."""
    statement = sign_of(m_s)
    if statement == 0:
        return 0
    if rule == "follow":
        return statement
    if rule == "fade":
        return -statement
    regime = sign_of(corr)
    if regime == 0:
        return 0
    return regime * statement


def apply_h2_rule(
    rows: list[dict[str, Any]],
    *,
    rule: str,
    horizon: int,
    lookback: int,
    minimum: int,
    sample: str | None,
) -> list[dict[str, Any]]:
    """Trades for one rule. ``sample`` restricts the P&L; history still uses earlier rows."""
    trades: list[dict[str, Any]] = []
    for i, row in enumerate(rows):
        if sample is not None and row["window"] != sample:
            continue
        if row["reason"] is not None:
            continue
        corr = trailing_corr(rows, i, lookback, minimum) if rule == "regime" else math.nan
        position = h2_position(rule, float(row["m_s_pbps"]), corr)
        raw = float(row["r_pbps"].get(horizon, math.nan))
        cost = float(row["cost_pbps"])
        if position == 0 or not math.isfinite(raw) or not math.isfinite(cost):
            continue
        gross = position * raw
        regime = sign_of(corr) if rule == "regime" else (1 if rule == "follow" else -1)
        trades.append(
            {
                "date": row["date"],
                "window": row["window"],
                "year": row["year"],
                "symbol": row["symbol"],
                "slot": row["slot"],
                "instrument_id": row["instrument_id"],
                "press_minute": row["press_minute"],
                "m_s_pbps": row["m_s_pbps"],
                "r_pbps": raw,
                "position": position,
                "regime_sign": regime,
                "regime_corr": corr if rule == "regime" else None,
                "gross_pbps": gross,
                "cost_pbps": cost,
                "tick_pbps": row["tick_pbps"],
                "fee_pbps": row["fee_pbps"],
                "net_pbps": gross - cost,
                "rule": rule,
                "horizon": horizon,
            }
        )
    return trades


def summarise_h2(rows: list[dict[str, Any]], n_events: int) -> dict[str, float | int | None]:
    """Primary H2 moments. ``n_events`` counts press conferences, ``n_traded`` the fills."""
    if not rows:
        return {
            "n_events": n_events,
            "n_traded": 0,
            "mean_net_pbps": None,
            "nw_t": None,
            "hit_rate": None,
            "mean_gross_pbps": None,
            "mean_cost_pbps": None,
            "n_follow": 0,
            "n_fade": 0,
        }
    net = np.array([row["net_pbps"] for row in rows], dtype=np.float64)
    gross = np.array([row["gross_pbps"] for row in rows], dtype=np.float64)
    cost = np.array([row["cost_pbps"] for row in rows], dtype=np.float64)
    t_stat = nw_t(net)
    return {
        "n_events": n_events,
        "n_traded": int(net.size),
        "mean_net_pbps": float(net.mean()),
        "nw_t": None if not math.isfinite(t_stat) else float(t_stat),
        "nw_lag": int(nw_lag(int(net.size))),
        "hit_rate": float(np.mean(net > 0.0)),
        "mean_gross_pbps": float(gross.mean()),
        "mean_cost_pbps": float(cost.mean()),
        "n_follow": int(sum(1 for row in rows if int(row["regime_sign"]) > 0)),
        "n_fade": int(sum(1 for row in rows if int(row["regime_sign"]) < 0)),
    }


def correlation_block(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Pearson correlation of the ZN statement move and the 60-minute press move."""
    usable = [
        row
        for row in rows
        if math.isfinite(float(row["m_s_pbps"]))
        and math.isfinite(float(row["r_pbps"].get(60, math.nan)))
    ]
    by_year: dict[str, dict[str, float | int | None]] = {}
    years = sorted({int(row["year"]) for row in usable})
    for year in years:
        subset = [row for row in usable if int(row["year"]) == year]
        by_year[str(year)] = {
            "n": len(subset),
            "corr": pearson(
                np.array([row["m_s_pbps"] for row in subset]),
                np.array([row["r_pbps"][60] for row in subset]),
            ),
        }
    windows = {}
    for name in ("development", "validation"):
        subset = [row for row in usable if row["window"] == name]
        windows[name] = {
            "n": len(subset),
            "corr": pearson(
                np.array([row["m_s_pbps"] for row in subset], dtype=np.float64),
                np.array([row["r_pbps"][60] for row in subset], dtype=np.float64),
            ),
        }
    after = [row for row in usable if row["date"] >= "2022-03-01" and row["window"] == "validation"]
    before = [row for row in usable if row["date"] < "2022-03-01" and row["window"] == "validation"]
    return {
        "by_year": by_year,
        "by_window": windows,
        "validation_before_2022_03": {
            "n": len(before),
            "corr": pearson(
                np.array([row["m_s_pbps"] for row in before], dtype=np.float64),
                np.array([row["r_pbps"][60] for row in before], dtype=np.float64),
            ),
        },
        "validation_from_2022_03": {
            "n": len(after),
            "corr": pearson(
                np.array([row["m_s_pbps"] for row in after], dtype=np.float64),
                np.array([row["r_pbps"][60] for row in after], dtype=np.float64),
            ),
        },
    }


def h2_family(observations: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """47 development tests: 5 contracts, 3 rules, 3 exits, plus two ZN lookbacks."""
    cells: list[dict[str, Any]] = []
    for root in H2_ROOTS:
        rows = observations[root]
        n_dev = sum(1 for row in rows if row["window"] == "development")
        for rule in H2_RULES:
            for horizon in H2_EXITS:
                lookback = PRIMARY_LOOKBACK if rule == "regime" else 0
                minimum = PRIMARY_MIN_HISTORY if rule == "regime" else 0
                trades = apply_h2_rule(
                    rows,
                    rule=rule,
                    horizon=horizon,
                    lookback=lookback,
                    minimum=minimum,
                    sample="development",
                )
                cells.append(
                    _h2_cell(
                        root,
                        rule,
                        horizon,
                        lookback,
                        minimum=minimum,
                        n_events=n_dev,
                        trades=trades,
                    )
                )
    zn = observations["ZN"]
    n_dev_zn = sum(1 for row in zn if row["window"] == "development")
    for lookback, minimum in ((4, 4), (12, 12)):
        trades = apply_h2_rule(
            zn,
            rule="regime",
            horizon=60,
            lookback=lookback,
            minimum=minimum,
            sample="development",
        )
        cells.append(
            _h2_cell(
                "ZN",
                "regime",
                60,
                lookback,
                minimum=minimum,
                n_events=n_dev_zn,
                trades=trades,
            )
        )
    return cells


def _h2_cell(
    root: str,
    rule: str,
    horizon: int,
    lookback: int,
    *,
    minimum: int,
    n_events: int,
    trades: list[dict[str, Any]],
) -> dict[str, Any]:
    """One H2 family row. The p-value is the two-sided normal p of the Newey-West t."""
    summary = summarise_h2(trades, n_events)
    t_stat = summary["nw_t"]
    return {
        "root": root,
        "rule": rule,
        "exit_minutes": horizon,
        "lookback": lookback if rule == "regime" else None,
        "min_history": minimum if rule == "regime" else None,
        "n_events": n_events,
        "n_traded": summary["n_traded"],
        "mean_net_pbps": summary["mean_net_pbps"],
        "nw_t": t_stat,
        "hit_rate": summary["hit_rate"],
        "p": two_sided_p(float(t_stat) if t_stat is not None else math.nan),
        "n_follow": summary["n_follow"],
        "n_fade": summary["n_fade"],
    }


def h2_self_check(market: dict[str, Any], trades: list[dict[str, Any]]) -> dict[str, Any]:
    """Zero bars from the press-conference minute on. The direction uses only earlier prices."""
    dev = next(row for row in trades if row["window"] == "development")
    day = date.fromisoformat(str(dev["date"]))
    instrument = int(dev["instrument_id"])
    symbol = str(dev["symbol"])
    press = int(dev["press_minute"])
    cutoff = clock_ns(day, press)
    book = market["books"]["ZN"]
    # The stored statement move was marked without corruption. Re-mark both clocks.
    obs = next(row for row in h2_observations(market, "ZN") if row["date"] == dev["date"])
    held_id, held_symbol = instrument, symbol
    event = next(row for row in press_rows(market) if row["date"] == day)
    start_minute = int(event["statement_minute"]) - 10
    clean_s = quote_before(book, day, held_id, held_symbol, start_minute)
    clean_p = quote_before(book, day, held_id, held_symbol, press)
    dirty_s = quote_before(book, day, held_id, held_symbol, start_minute, zero_from_ns=cutoff)
    dirty_p = quote_before(book, day, held_id, held_symbol, press, zero_from_ns=cutoff)
    clean_x = quote_before(book, day, held_id, held_symbol, press + 60)
    dirty_x = quote_before(book, day, held_id, held_symbol, press + 60, zero_from_ns=cutoff)
    if clean_s is None or clean_p is None or dirty_s is None or dirty_p is None or clean_x is None:
        msg = "H2 self-check could not reprice the probe meeting"
        raise RuntimeError(msg)
    clean_move = price_return_pbps(clean_s.price, clean_p.price)
    dirty_move = price_return_pbps(dirty_s.price, dirty_p.price)
    entry_same = clean_p.price == dirty_p.price and clean_s.price == dirty_s.price
    move_same = clean_move == dirty_move
    exit_changed = dirty_x is None or dirty_x.price != clean_x.price
    direction = "follow" if int(dev["regime_sign"]) > 0 else "fade"
    if not entry_same or not move_same or not exit_changed:
        msg = "H2 causality self-check failed"
        raise RuntimeError(msg)
    if abs(clean_move - float(obs["m_s_pbps"])) > 1e-9:
        msg = "H2 self-check statement move does not match the stored observation"
        raise RuntimeError(msg)
    return {
        "date": dev["date"],
        "entry_price_unchanged": True,
        "statement_move_unchanged": True,
        "direction": direction,
        "direction_unchanged": True,
        "exit_price_changed": True,
        "note": (
            "Prices are not written out. Bars at or after the press-conference start were "
            "zeroed; the entry, the statement move and the follow-or-fade decision did not change."
        ),
    }


def kill_h2(primary: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """H2 gates. A non-positive development or validation mean rejects."""
    dev_mean = primary["development"]["mean_net_pbps"]
    val_mean = primary["validation"]["mean_net_pbps"]
    dev_pass = dev_mean is not None and dev_mean > 0.0
    val_pass = val_mean is not None and val_mean > 0.0
    gates: dict[str, Any] = {
        "development": {
            "verdict": "pass" if dev_pass else "reject",
            "rule": "mean net > 0",
            "mean_net_pbps": dev_mean,
            "nw_t": primary["development"]["nw_t"],
            "n_traded": primary["development"]["n_traded"],
        },
        "validation": {
            "verdict": "pass" if val_pass else "reject",
            "rule": "mean net > 0",
            "mean_net_pbps": val_mean,
            "nw_t": primary["validation"]["nw_t"],
            "n_traded": primary["validation"]["n_traded"],
        },
        "holdout": {
            "verdict": "not_run",
            "rule": "run once by Claude, only if development and validation pass",
            "evidence": "the extract has no prices from 2023-01-01 on",
        },
    }
    gates["overall"] = "pending_holdout" if dev_pass and val_pass else "reject"
    return gates


def public_h2_event(trade: dict[str, Any]) -> dict[str, Any]:
    """H2 event row without prices or instrument ids."""
    return {
        "date": trade["date"],
        "window": trade["window"],
        "symbol": trade["symbol"],
        "slot": trade["slot"],
        "m_s_pbps": trade["m_s_pbps"],
        "r_pbps": trade["r_pbps"],
        "position": trade["position"],
        "regime_sign": trade["regime_sign"],
        "regime_corr": trade["regime_corr"],
        "gross_pbps": trade["gross_pbps"],
        "cost_pbps": trade["cost_pbps"],
        "net_pbps": trade["net_pbps"],
        "rule": trade["rule"],
    }


def plot_path(path: dict[str, Any], out: Path) -> None:
    """Average cumulative ZN return from T-5 to T+5, one line per window."""
    fig, ax = plt.subplots(figsize=(8.0, 4.6))
    offsets = path["offsets"]
    for name in ("development", "validation"):
        series = path["mean_gross_pbps"][name]
        ax.plot(offsets, series, marker="o", label=f"{name} (n={path['n'][name]})")
    ax.axhline(0.0, color="0.5", linewidth=0.8)
    ax.axvline(0.0, color="0.7", linewidth=0.8)
    ax.set_xlabel("Trading days from the statement day")
    ax.set_ylabel("Mean cumulative ZN return (price bps)")
    ax.set_title("Average ZN path, 15:00 on T-5 to 15:00 on T+5")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)


def plot_cumulative(events: list[dict[str, Any]], out: Path) -> None:
    """Cumulative net price bps of the primary H1 trade, each window starting at zero."""
    fig, axes = plt.subplots(1, 2, figsize=(10.0, 4.2), sharey=False)
    for ax, name in zip(axes, ("development", "validation"), strict=True):
        rows = [row for row in events if row["window"] == name]
        nets = np.array([row["net_pbps"] for row in rows], dtype=np.float64)
        cumulative = np.cumsum(nets) if nets.size else np.array([])
        ax.plot(np.arange(1, nets.size + 1), cumulative, color="C0")
        ax.axhline(0.0, color="0.5", linewidth=0.8)
        ax.set_title(name)
        ax.set_xlabel("Event order")
        ax.set_ylabel("Cumulative net P&L (price bps)")
    fig.suptitle("FOMC-1 H1 primary, long ZN 15:00 T-2 to 15:00 T+1")
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)


def data_problems(market: dict[str, Any], trades: list[dict[str, Any]]) -> dict[str, Any]:
    """Facts a reader needs before trusting a fill. No prices."""
    inst = pd.read_parquet(fomc1.study_dir() / "instruments.parquet")
    fut = inst.loc[inst["instrument_class"].eq("F") & inst["root"].isin(ROOTS)]
    pairs = fut[["instrument_id", "raw_symbol"]].drop_duplicates()
    reuse = int(pairs.groupby("instrument_id").size().gt(1).sum())
    cond = pd.read_parquet(fomc1.study_dir() / "dataset_condition.parquet")
    degraded = set(pd.to_datetime(cond.loc[cond["condition"].ne("available"), "date"]).dt.date)
    touched = {date.fromisoformat(str(row["entry_date"])) for row in trades} | {
        date.fromisoformat(str(row["exit_date"])) for row in trades
    }
    dates = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "fomc_dates.csv")
    dates["date"] = pd.to_datetime(dates["date"]).dt.date
    event_dates = set(market["events"]["date"].tolist())
    date_stmt = set(
        dates.loc[dates["kind"].isin(["statement", "unscheduled_statement"]), "date"].tolist()
    )
    odd_statement = [
        {"date": row.date.isoformat(), "statement_et": str(row.statement_et)}
        for row in market["events"].itertuples(index=False)
        if int(row.scheduled) == 1
        and int(row.statement_minute) not in {12 * 60 + 30, 14 * 60, 14 * 60 + 15}
    ]
    odd_press = [
        {"date": row.date.isoformat(), "press_conference_et": str(row.press_conference_et)}
        for row in market["events"].itertuples(index=False)
        if int(row.scheduled) == 1
        and int(row.press_minute) >= 0
        and int(row.press_minute) not in {14 * 60 + 15, 14 * 60 + 30}
    ]
    return {
        "zt_tick_sizes": market["tick_sizes"].get("ZT", []),
        "tick_sizes": market["tick_sizes"],
        "instrument_ids_reused_across_symbols": reuse,
        "expiry_conflicts": market["expiry_conflicts"],
        "vendor_gap": (
            "2014-10-03 has no Treasury futures records; holds that contain it are excluded"
        ),
        "long_gaps": market["calendar_info"]["long_gaps"],
        "n_trading_days_last_bar_before_1500": market["calendar_info"][
            "n_trading_days_last_bar_before_1500"
        ],
        "n_regular_sessions_ending_before_1300": market["calendar_info"]["n_regular_before_1300"],
        "n_not_regular": market["calendar_info"]["n_not_regular"],
        "degraded_dates_on_primary_entry_or_exit": sorted(
            day.isoformat() for day in touched & degraded
        ),
        "in_events_not_in_fomc_dates": sorted(day.isoformat() for day in event_dates - date_stmt),
        "in_fomc_dates_not_in_events": sorted(day.isoformat() for day in date_stmt - event_dates),
        "scheduled_statement_times_outside_1230_1400_1415": odd_statement,
        "scheduled_press_times_outside_1415_1430": odd_press,
        "holdouts_toml_comment": (
            "configs/holdouts.toml comments 32 validation meetings and 33 press conferences; "
            "fomc_events.csv has 31 and 31. This study uses the file."
        ),
        "primary_trades_crossing_a_long_gap": [
            row["date"] for row in trades if row["crossed_long_gap"]
        ],
    }


def dispositions(
    market: dict[str, Any],
    h1_failed: list[dict[str, str]],
    h2_rows: list[dict[str, Any]],
    h2_trades: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Every calendar row that is not a completed primary trade, with one reason."""
    failed = {row["date"]: row["reason"] for row in h1_failed}
    h2_done = {row["date"] for row in h2_trades}
    h2_reason = {row["date"]: row["reason"] for row in h2_rows if row["reason"]}
    excluded: list[dict[str, str]] = []
    for event in market["events"].itertuples(index=False):
        day = event.date.isoformat()
        sample = window_of(event.date)
        scheduled = int(event.scheduled) == 1
        if not scheduled:
            reason = "unscheduled_not_knowable_in_advance"
        elif event.date < DEV_START:
            reason = "before_development"
        elif sample is None:
            reason = "holdout_no_prices"
        elif day in failed:
            reason = failed[day]
        else:
            reason = ""
        if reason:
            excluded.append({"date": day, "leg": "H1", "reason": reason})
        has_press = int(event.press_minute) >= 0
        if not has_press or not scheduled:
            continue
        if sample is None or event.date < DEV_START:
            excluded.append(
                {
                    "date": day,
                    "leg": "H2",
                    "reason": "holdout_no_prices" if sample is None else "before_development",
                }
            )
            continue
        if day in h2_done:
            continue
        excluded.append(
            {
                "date": day,
                "leg": "H2",
                "reason": h2_reason.get(day) or "not_traded_warmup_flat_or_missing_exit",
            }
        )
    return excluded


def variant_inventory() -> dict[str, Any]:
    """Every specification on which a performance number was computed."""
    h1_cells = [f"H1:{root}:{label}" for root in H1_ROOTS for label, _, _ in H1_WINDOWS]
    conditioners = ["H1:H-F1", "H1:H-F2", "H1:H-F3", "H1:H-F4"]
    h2_cells = [
        f"H2:{root}:{rule}:P+{horizon}"
        for root in H2_ROOTS
        for rule in H2_RULES
        for horizon in H2_EXITS
    ]
    h2_cells.extend(["H2:ZN:regime:P+60:lb4", "H2:ZN:regime:P+60:lb12"])
    robustness_names = [
        "H1:cost_1_5_tick",
        "H1:clock_16:00",
        "H1:drop_payroll_cpi",
        "H1:zlb_2010_2015_vs_2016_2018",
        "H1:by_year",
        "H1:mdp2_split",
    ]
    exploratory = [
        "EXPLORATORY:H2:ZN:follow:P+60:matched_to_regime_dates",
        "EXPLORATORY:H2:ZN:fade:P+60:matched_to_regime_dates",
    ]
    names = h1_cells + conditioners + h2_cells + robustness_names + exploratory
    return {
        "n_variants_evaluated": len(names),
        "n_h1_holm": N_H1_HOLM,
        "n_h1_cells_for_deflated_sharpe": N_H1_CELLS,
        "n_h2_holm": N_H2_HOLM,
        "names": names,
        "not_counted_as_variants": [
            "H1 primary is the ZN T-1..T+1 cell and is not counted twice",
            "placebo, decomposition and the T-5..T+5 path are pre-registered diagnostics",
            "H2 correlation by year and the 2022-03 split are diagnostics, not trades",
            "validation of the two primary rules is the confirmation window, not a new variant",
        ],
    }


def _drop_scratch() -> None:
    """Remove probe scripts and the matplotlib cache. Deliverables stay."""
    for path in OUT_DIR.glob("_probe_*.py"):
        path.unlink()
    if _MPL_DIR.exists():
        shutil.rmtree(_MPL_DIR)


def _require_calendar(counts: dict[str, Any]) -> None:
    """The pre-registration fixed 69 development meetings, 25 of them overlapping month end."""
    if counts["development"] != {"n": 69, "overlap": 25, "non_overlap": 44}:
        msg = f"development overlap count drifted from the pre-registration: {counts}"
        raise RuntimeError(msg)
    if counts["validation"]["n"] != 31:
        msg = f"validation meeting count drifted: {counts['validation']}"
        raise RuntimeError(msg)


def _build_h1(market: dict[str, Any], counts: dict[str, Any]) -> dict[str, Any]:
    """Primary H1 book, the 39-test family, and the pre-registered diagnostics."""
    trades, failed = primary_trades(market, CLOCK_15)
    add_rates_flag(trades, zt_trail_by_entry(market))
    split = by_window(trades)
    primary = {name: summarise_long(rows, DURATION["ZN"]) for name, rows in split.items()}
    cost = primary["development"]["mean_cost_pbps"]
    if cost is None or not 0.4 < float(cost) < 4.0:
        msg = f"ZN development cost {cost} pbps is off the one-tick scale"
        raise RuntimeError(msg)
    cells, _, _ = h1_family(market)
    zn_cell = next(row for row in cells if row["root"] == "ZN" and row["window"] == PRIMARY_LABEL)
    cell_mean = zn_cell["mean_net_pbps"]
    primary_mean = primary["development"]["mean_net_pbps"]
    if (
        cell_mean is None
        or primary_mean is None
        or abs(float(cell_mean) - float(primary_mean)) > 1e-9
    ):
        msg = "primary mean does not match the ZN T-1..T+1 development cell"
        raise RuntimeError(msg)
    conditioners = conditioner_tests(trades)
    apply_holm([*cells, *conditioners])
    clean = contaminated_indices(market)
    placebo = {
        "all_clean_days": placebo_sample(market, clean, drop_month_end=False),
        "clean_days_ex_month_end": placebo_sample(market, clean, drop_month_end=True),
    }
    return {
        "trades": trades,
        "failed": failed,
        "primary": primary,
        "cells": cells,
        "conditioners": conditioners,
        "dsr": best_cell_dsr(cells),
        "placebo": placebo,
        "overlap": overlap_block(trades, counts),
        "checks": robustness(market, trades),
        "path": average_path(market),
        "causal": h1_self_check(market, trades),
    }


def _h2_exploratory(
    zn_obs: list[dict[str, Any]],
    matched_dates: set[str],
    h2_dev_n: int,
    h2_val_n: int,
) -> dict[str, Any]:
    """Always-follow and always-fade, on every press conference and on the regime dates."""
    exploratory: dict[str, Any] = {}
    for rule in ("follow", "fade"):
        natural = apply_h2_rule(
            zn_obs, rule=rule, horizon=60, lookback=0, minimum=0, sample="development"
        )
        matched = [row for row in natural if row["date"] in matched_dates]
        validation = apply_h2_rule(
            zn_obs, rule=rule, horizon=60, lookback=0, minimum=0, sample="validation"
        )
        exploratory[rule] = {
            "development_natural_sample": summarise_h2(natural, h2_dev_n),
            "development_matched_to_regime_dates": summarise_h2(matched, len(matched_dates)),
            "validation_natural_sample": summarise_h2(validation, h2_val_n),
        }
    return exploratory


def _build_h2(market: dict[str, Any]) -> dict[str, Any]:
    """Primary H2 rule, the 47-test family, and the follow/fade diagnostics."""
    observations = {root: h2_observations(market, root) for root in H2_ROOTS}
    zn_obs = observations["ZN"]
    h2_dev_n = sum(1 for row in zn_obs if row["window"] == "development")
    h2_val_n = sum(1 for row in zn_obs if row["window"] == "validation")
    h2_primary_trades = {
        name: apply_h2_rule(
            zn_obs,
            rule="regime",
            horizon=60,
            lookback=PRIMARY_LOOKBACK,
            minimum=PRIMARY_MIN_HISTORY,
            sample=name,
        )
        for name in ("development", "validation")
    }
    h2_primary = {
        name: summarise_h2(h2_primary_trades[name], n_events)
        for name, n_events in (("development", h2_dev_n), ("validation", h2_val_n))
    }
    h2_cells = h2_family(observations)
    apply_holm(h2_cells)
    matched_dates = {row["date"] for row in h2_primary_trades["development"]}
    traded = h2_primary_trades["development"] + h2_primary_trades["validation"]
    return {
        "zn_obs": zn_obs,
        "h2_dev_n": h2_dev_n,
        "h2_val_n": h2_val_n,
        "h2_primary_trades": h2_primary_trades,
        "h2_primary": h2_primary,
        "h2_cells": h2_cells,
        "exploratory": _h2_exploratory(zn_obs, matched_dates, h2_dev_n, h2_val_n),
        "causal": h2_self_check(market, h2_primary_trades["development"]),
        "traded": traded,
    }


def _deviations() -> list[str]:
    """Implementation choices that the pre-registration left open. The text is the record."""
    return [
        "Secondary windows are close-to-close spans: T only is 15:00 on T-1 "
        "to 15:00 on T. T-1..T+1 is the primary.",
        "Month-end overlap is the half-open 15:00 interval. A four-date "
        "intersection would flag 30 development meetings, not the pre-registered 25.",
        "H-F3 sums 20 one-day ZT price-bps returns, each in that day's own "
        "contract, ending at the entry clock.",
        "The H2 regime for every exit uses the correlation of the statement "
        "move with the P+60 return.",
        "Lookbacks of 4 and 12 require that many finite pairs inside the "
        "previous 4 or 12 meetings. The primary 8 requires at least 6.",
        "A development placebo exit must stay inside development, and the same for validation.",
        "TN cells start on the entry date 2016-01-12. Earlier TN history is a different contract.",
        "The DV01 basket's price bps are the mean yield bp times the harmonic "
        "mean of ZF, ZN, ZB and UB durations.",
        "Self-check results are booleans. Raw prices are not written to any delivered file.",
        "Holdout meetings are listed as excluded. No holdout return was computed.",
        "Two exploratory H2 cells repeat follow and fade on the dates the "
        "regime rule traded. They are outside the Holm 47.",
    ]


def _study_payload(
    market: dict[str, Any], h1: dict[str, Any], h2: dict[str, Any]
) -> dict[str, Any]:
    """Assemble the published document. Means stay inside their own window."""
    primary = h1["primary"]
    placebo = h1["placebo"]
    placebo_for_kill = placebo["all_clean_days"]
    trades = h1["trades"]
    inventory = variant_inventory()
    events = [public_h1_event(row) for row in trades]
    h2_events = [
        public_h2_event(row)
        for name in ("development", "validation")
        for row in h2["h2_primary_trades"][name]
    ]
    return {
        "study": "FOMC-1",
        "researcher": "grok",
        "h1": {
            "development": primary["development"],
            "validation": primary["validation"],
            "decomposition": decomposition(market),
            "placebo": {
                "development": placebo_for_kill["development"],
                "validation": placebo_for_kill["validation"],
                "development_ex_month_end": placebo["clean_days_ex_month_end"]["development"],
                "validation_ex_month_end": placebo["clean_days_ex_month_end"]["validation"],
                "comparison": "gross versus gross",
            },
            "month_end_overlap": h1["overlap"],
            "secondary": h1["cells"],
            "conditioners": h1["conditioners"],
            "robustness": h1["checks"],
            "kill_criteria": kill_h1(primary, placebo_for_kill, h1["overlap"]),
            "deflated_sharpe_best": h1["dsr"],
            "average_path": h1["path"],
            "events": events,
        },
        "h2": {
            "development": h2["h2_primary"]["development"],
            "validation": h2["h2_primary"]["validation"],
            "correlation": correlation_block(h2["zn_obs"]),
            "secondary": h2["h2_cells"],
            "diagnostics_follow_fade": h2["exploratory"],
            "kill_criteria": kill_h2(h2["h2_primary"]),
            "events": h2_events,
            "n_press_conferences": {
                "development": h2["h2_dev_n"],
                "validation": h2["h2_val_n"],
            },
        },
        "n_variants_evaluated": inventory["n_variants_evaluated"],
        "variants": inventory,
        "excluded": dispositions(market, h1["failed"], h2["zn_obs"], h2["traded"]),
        "self_check": {"h1": h1["causal"], "h2": h2["causal"]},
        "data_problems": data_problems(market, trades),
        "calendar": market["calendar_info"],
        "deviations": _deviations(),
    }


def run() -> dict[str, Any]:
    """Recompute both hypotheses. Development and validation means are never pooled."""
    market = build_market()
    counts = calendar_overlap_counts(market)
    _require_calendar(counts)
    h1 = _build_h1(market, counts)
    print("H1 done", flush=True)
    return _study_payload(market, h1, _build_h2(market))


def main() -> None:
    """Write results and figures, then drop scratch files."""
    payload = run()
    text = json.dumps(json_ready(payload), indent=1)
    (OUT_DIR / "results.json").write_text(text + "\n")
    plot_path(payload["h1"]["average_path"], OUT_DIR / "zn_path_t5.png")
    plot_cumulative(payload["h1"]["events"], OUT_DIR / "h1_cumulative_net.png")
    h1 = payload["h1"]["kill_criteria"]
    h2 = payload["h2"]["kill_criteria"]
    print(
        json.dumps(
            {
                "h1_development": payload["h1"]["development"],
                "h1_validation": payload["h1"]["validation"],
                "h1_overall": h1["overall"],
                "h2_development": payload["h2"]["development"],
                "h2_validation": payload["h2"]["validation"],
                "h2_overall": h2["overall"],
                "n_variants": payload["n_variants_evaluated"],
                "dsr": payload["h1"]["deflated_sharpe_best"].get("dsr"),
                "dsr_cell": payload["h1"]["deflated_sharpe_best"].get("cell"),
                "n_excluded": len(payload["excluded"]),
            }
        ),
        flush=True,
    )
    _drop_scratch()


if __name__ == "__main__":
    main()
