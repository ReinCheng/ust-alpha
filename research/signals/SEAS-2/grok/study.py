"""SEAS-2 time-of-day drift, recomputed from the study extract.

The pre-registration is ``research/signals/SEAS-2/README.md``. Run from the repo root:

    .venv/bin/python research/signals/SEAS-2/grok/study.py
"""

from __future__ import annotations

import calendar
import json
import math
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
from ustalpha.studies import seas2

OUT_DIR = Path(__file__).resolve().parent
REPO_ROOT = OUT_DIR.parents[3]
NY = "America/New_York"
FEE_USD = 2.50
DV01_K = 3.0
STALE_MIN = 5
ROOTS: tuple[str, ...] = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
DURATION: dict[str, float] = {
    "ZT": 1.9,
    "ZF": 4.1,
    "ZN": 6.3,
    "TN": 8.4,
    "ZB": 13.5,
    "UB": 18.5,
}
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
MIN_BARS = 1200
SESSION_OPEN = 18 * 60
SESSION_CLOSE = 17 * 60
HALT_LO, HALT_HI = 17 * 60, 18 * 60
TRAIL_VOL = 20
MIN_VOL = 10


def nw_lag(n: int) -> int:
    """Newey-West lag ``floor(4 * (T / 100) ** (2/9))``."""
    if n < 3:
        return 0
    return max(0, math.floor(4.0 * (n / 100.0) ** (2.0 / 9.0)))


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


def annual_sharpe(values: np.ndarray) -> float:
    """Annualised Sharpe of a daily P&L series, ``sqrt(252) * mean / sd``."""
    clean = np.asarray(values, dtype=np.float64)
    clean = clean[np.isfinite(clean)]
    if clean.size < 2:
        return math.nan
    scale = float(clean.std(ddof=1))
    if scale <= 0.0:
        return math.nan
    return float(clean.mean() / scale * math.sqrt(252.0))


def sharpe_moments(values: np.ndarray) -> tuple[float, float, float]:
    """Per-day Sharpe (mean/sd), unbiased skew, Pearson kurtosis."""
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
    cross-sectional variance of the trial Sharpes.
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


def jsonable(value: Any) -> Any:
    """Replace NumPy scalars and dates so ``json.dump`` can write the object."""
    out: Any
    if isinstance(value, dict):
        out = {str(key): jsonable(item) for key, item in value.items()}
    elif isinstance(value, list | tuple):
        out = [jsonable(item) for item in value]
    elif isinstance(value, np.floating | float):
        number = float(value)
        out = None if not math.isfinite(number) else number
    elif isinstance(value, bool | np.bool_):
        out = bool(value)
    elif isinstance(value, np.integer | int):
        out = int(value)
    elif isinstance(value, date):
        out = value.isoformat()
    else:
        out = value
    return out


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


def last_business_map(session_days: list[date]) -> dict[tuple[int, int], date]:
    """Last business day of each month. Half sessions count; Sundays do not.

    Months outside the extract use the synthetic holiday calendar.
    """
    inside = [day for day in session_days if day.weekday() < 5]
    if not inside:
        return {}
    before = synthetic_business_days(date(2009, 1, 1), inside[0] - timedelta(days=1))
    after = synthetic_business_days(
        inside[-1] + timedelta(days=1), date(inside[-1].year + 1, 6, 30)
    )
    last: dict[tuple[int, int], date] = {}
    for day in before + inside + after:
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


@dataclass(frozen=True, slots=True)
class Held:
    """Contract held for one session. ``slot`` records why it is the front or the second."""

    instrument_id: int | None
    symbol: str | None
    slot: str


def choose_contract(  # noqa: PLR0917
    root: str,
    day: date,
    fronts: dict[tuple[str, date], tuple[int, str]],
    seconds: dict[tuple[str, date], tuple[int, str]],
    expiries: dict[tuple[int, str], date],
    last_business: dict[tuple[int, int], date],
) -> Held:
    """Front contract, or the second from the front's first notice day (SEAS-1 rule)."""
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


def load_rolls() -> tuple[
    dict[tuple[str, date], tuple[int, str]],
    dict[tuple[str, date], tuple[int, str]],
]:
    """Front and second ``(instrument_id, symbol)`` by root and session."""
    rolls = pd.read_parquet(seas2.study_dir() / "rolls.parquet")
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


def load_expiry_and_ticks() -> tuple[
    dict[tuple[int, str], date],
    dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]],
    list[str],
]:
    """Expiry and tick schedules keyed by ``(instrument_id, raw_symbol)``."""
    inst = pd.read_parquet(seas2.study_dir() / "instruments.parquet")
    inst = inst.loc[inst["instrument_class"].eq("F") & inst["root"].isin(ROOTS)].copy()
    expiry_ny = pd.to_datetime(inst["expiration"], utc=True).dt.tz_convert(NY).dt.date
    expiries: dict[tuple[int, str], date] = {}
    conflicts: list[str] = []
    ticks: dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]] = {}
    first_seen = pd.to_datetime(inst["first_seen"], utc=True)
    last_seen = pd.to_datetime(inst["last_seen"], utc=True)
    for instrument_id, symbol, day, seen_first, seen_last, tick in zip(
        inst["instrument_id"].astype("int64"),
        inst["raw_symbol"].astype(str),
        expiry_ny,
        first_seen,
        last_seen,
        inst["min_price_increment"].astype(float),
        strict=True,
    ):
        key = (int(instrument_id), str(symbol))
        previous = expiries.get(key)
        if previous is not None and previous != day:
            conflicts.append(f"{symbol}:{instrument_id}")
            expiries[key] = min(previous, day)
        else:
            expiries[key] = day
        ticks.setdefault(key, []).append((seen_first, seen_last, float(tick)))
    return expiries, ticks, conflicts


def tick_on(
    ticks: dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]],
    instrument_id: int,
    symbol: str,
    day: date,
) -> float:
    """Tick valid on ``day``. Zero or several matches return NaN."""
    lives = ticks.get((instrument_id, symbol), [])
    start = pd.Timestamp(day, tz="UTC")
    end = start + pd.Timedelta(days=1)
    strict = [tick for first, last, tick in lives if first < end and last >= start]
    if len(strict) == 1:
        return strict[0]
    return math.nan


def eligible_sessions() -> tuple[list[date], dict[str, Any]]:
    """Full CME sessions: at least 1,200 ZN bars and bars in the first and last hours."""
    sessions = seas2.sessions()
    sessions["session_date"] = pd.to_datetime(sessions["session_date"]).dt.date
    full = (
        sessions["n_bars"].ge(MIN_BARS)
        & sessions["has_first_hour"].astype(bool)
        & sessions["has_last_hour"].astype(bool)
    )
    days = sorted(sessions.loc[full, "session_date"].tolist())
    info: dict[str, Any] = {
        "n_sessions_in_extract": len(sessions),
        "n_full": len(days),
        "n_dropped_short_or_partial": int((~full).sum()),
        "first": days[0].isoformat() if days else None,
        "last": days[-1].isoformat() if days else None,
        "rule": "ZN n_bars >= 1200 and bars in 18:00-19:00 and 16:00-17:00 New York",
    }
    return days, info


@dataclass
class RootData:
    """One root on the shared session index. Prices stay in memory and are not written out."""

    open_px: np.ndarray
    close_px: np.ndarray
    tick: np.ndarray
    instrument_id: np.ndarray
    symbol: list[str | None]
    settle: dict[tuple[date, int, str], float]
    n_second: int
    n_missing: int
    n_tick_miss: int
    n_rows: int


def _day_index(days: list[date], values: np.ndarray) -> np.ndarray:
    """Row index of each bar's session, or -1 when the session is not eligible."""
    master = np.array(days, dtype="datetime64[D]")
    rows = np.searchsorted(master, values)
    clipped = np.clip(rows, 0, len(days) - 1)
    ok = (rows < len(days)) & (master[clipped] == values)
    out = np.full(values.shape, -1, dtype=np.int32)
    out[ok] = rows[ok]
    return out


def _scatter(grid: np.ndarray, rows: np.ndarray, minute: np.ndarray, values: np.ndarray) -> None:
    """Write ``values`` into ``grid``. Later rows overwrite, so the caller sorts by time."""
    grid[rows, minute] = values


def _settlement_lookup(frame: pd.DataFrame) -> dict[tuple[date, int, str], float]:
    """15:00 price of every contract: open of 15:00, else the last close in the prior five minutes.

    The 15:00 open is rarely the settlement print. The fallback is the 14:59 close when the
    15:00 bar is missing, which is the SEAS-1 14:59 rule inside the five-minute window.
    """
    minute = frame["minute"].to_numpy()
    window = (minute >= 14 * 60 + 55) & (minute < 15 * 60)
    sub = frame.loc[window, ["session_date", "instrument_id", "symbol", "minute", "close"]]
    last = (
        sub.sort_values("minute", kind="mergesort")
        .groupby(["session_date", "instrument_id", "symbol"], sort=False)
        .tail(1)
    )
    opens = frame.loc[minute == 15 * 60, ["session_date", "instrument_id", "symbol", "open"]]
    merged = opens.merge(
        last, on=["session_date", "instrument_id", "symbol"], how="outer", suffixes=("_o", "_c")
    )
    out: dict[tuple[date, int, str], float] = {}
    for row in merged.itertuples(index=False):
        raw_open = row.open
        raw_close = row.close
        price = raw_open if isinstance(raw_open, float) and math.isfinite(raw_open) else raw_close
        if not isinstance(price, float) or not math.isfinite(price):
            continue
        day = row.session_date
        if isinstance(day, pd.Timestamp):
            day = day.date()
        out[(day, int(row.instrument_id), str(row.symbol))] = float(price)
    return out


def build_root(  # noqa: PLR0917
    root: str,
    days: list[date],
    fronts: dict[tuple[str, date], tuple[int, str]],
    seconds: dict[tuple[str, date], tuple[int, str]],
    expiries: dict[tuple[int, str], date],
    last_business: dict[tuple[int, int], date],
    ticks: dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]],
) -> RootData:
    """Open and close grids of the contract held that session. One row per eligible session.

    TN before 2016-01-12 is left empty. The settlement lookup keeps every front and second
    contract so the next session can read the same instrument without splicing.
    """
    n = len(days)
    held_id = np.full(n, -1, dtype=np.int64)
    held_sym: list[str | None] = [None] * n
    tick = np.full(n, np.nan)
    n_second = 0
    n_missing = 0
    n_tick_miss = 0
    for i, day in enumerate(days):
        if root == "TN" and day < TN_START:
            n_missing += 1
            continue
        held = choose_contract(root, day, fronts, seconds, expiries, last_business)
        if held.instrument_id is None or held.symbol is None:
            n_missing += 1
            continue
        held_id[i] = held.instrument_id
        held_sym[i] = held.symbol
        if held.slot == "second":
            n_second += 1
        tick_value = tick_on(ticks, held.instrument_id, held.symbol, day)
        tick[i] = tick_value
        if not math.isfinite(tick_value):
            n_tick_miss += 1
    bars = seas2.bars_1m(root)
    session = pd.to_datetime(bars["session_date"]).dt.date.to_numpy()
    ny = pd.to_datetime(bars["ts"], utc=True).dt.tz_convert(NY)
    minute = (ny.dt.hour * 60 + ny.dt.minute).to_numpy(dtype=np.int16)
    frame = pd.DataFrame(
        {
            "session_date": session,
            "instrument_id": bars["instrument_id"].to_numpy(dtype=np.int64),
            "symbol": bars["symbol"].astype(str).to_numpy(),
            "minute": minute,
            "open": bars["open"].to_numpy(dtype=np.float64),
            "close": bars["close"].to_numpy(dtype=np.float64),
            "ts": pd.to_datetime(bars["ts"], utc=True).to_numpy(),
        }
    )
    settle = _settlement_lookup(frame)
    day_values = np.array(session, dtype="datetime64[D]")
    rows = _day_index(days, day_values)
    keep = rows >= 0
    frame = frame.iloc[np.flatnonzero(keep)].copy()
    rows = rows[keep]
    held_at_row = held_id[rows]
    sym_at_row = np.array([held_sym[int(i)] for i in rows], dtype=object)
    same = (frame["instrument_id"].to_numpy() == held_at_row) & (
        frame["symbol"].to_numpy() == sym_at_row
    )
    picked = np.flatnonzero(same)
    use = frame.iloc[picked]
    use_rows = rows[same]
    order = np.argsort(use["ts"].to_numpy(), kind="mergesort")
    open_px = np.full((n, 1440), np.nan)
    close_px = np.full((n, 1440), np.nan)
    _scatter(
        open_px,
        use_rows[order],
        use["minute"].to_numpy()[order],
        use["open"].to_numpy(dtype=np.float64)[order],
    )
    _scatter(
        close_px,
        use_rows[order],
        use["minute"].to_numpy()[order],
        use["close"].to_numpy(dtype=np.float64)[order],
    )
    return RootData(
        open_px,
        close_px,
        tick,
        held_id,
        held_sym,
        settle,
        n_second,
        n_missing,
        n_tick_miss,
        int(same.sum()),
    )


def last_close_before(close_px: np.ndarray, clock: int, stale: int = STALE_MIN) -> np.ndarray:
    """Last finite close in the ``stale`` minutes before ``clock``, inside this session.

    The 17:00-18:00 halt is not a price source. Midnight looks back into the same session's
    evening. 18:00 does not look back into the halt.
    """
    n = close_px.shape[0]
    columns: list[int] = []
    for step in range(1, stale + 1):
        minute = clock - step
        if minute < 0:
            minute += 1440
            if clock >= SESSION_OPEN:
                continue
        if HALT_LO <= minute < HALT_HI:
            continue
        columns.append(minute)
    out = np.full(n, np.nan)
    if not columns:
        return out
    window = close_px[:, columns]
    finite = np.isfinite(window)
    has = finite.any(axis=1)
    pos = finite.argmax(axis=1)
    found = np.flatnonzero(has)
    out[found] = window[found, pos[found]]
    return out


def price_at(open_px: np.ndarray, close_px: np.ndarray, clock: int) -> np.ndarray:
    """Open of ``clock``, else the last close in the five minutes before it."""
    out = open_px[:, clock].copy()
    missing = ~np.isfinite(out)
    if bool(missing.any()):
        fallback = last_close_before(close_px, clock)
        out[missing] = fallback[missing]
    return out


def yield_bp(entry: np.ndarray, exit_: np.ndarray, duration: float) -> np.ndarray:
    """Long yield bp. Price bps of ``exit / entry - 1``, divided by the fixed duration."""
    ok = (entry > 0.0) & np.isfinite(entry) & np.isfinite(exit_) & (exit_ > 0.0)
    out = np.full(np.shape(entry), np.nan, dtype=np.float64)
    out[ok] = 1e4 * (exit_[ok] - entry[ok]) / entry[ok] / duration
    return out


def bucket_clocks(width: int, offset: int) -> tuple[np.ndarray, np.ndarray]:
    """Start and end clocks, in minutes after midnight, for buckets inside 18:00-17:00.

    ``offset`` is the phase in minutes. A bucket is kept only when it ends at or before 17:00.
    """
    if width <= 0 or offset < 0 or offset >= width:
        msg = f"bad bucket width={width} offset={offset}"
        raise ValueError(msg)
    span = (24 * 60 - SESSION_OPEN) + SESSION_CLOSE
    starts: list[int] = []
    ends: list[int] = []
    cursor = offset
    while cursor + width <= span:
        starts.append((SESSION_OPEN + cursor) % 1440)
        ends.append((SESSION_OPEN + cursor + width) % 1440)
        cursor += width
    return np.asarray(starts, dtype=int), np.asarray(ends, dtype=int)


def marked(panel: RootData, clock: int, *, exact: bool) -> np.ndarray:
    """Open of ``clock``. ``exact`` refuses the five-minute fallback."""
    if exact:
        return panel.open_px[:, clock].copy()
    return price_at(panel.open_px, panel.close_px, clock)


def bucket_returns(
    panel: RootData, width: int, offset: int, duration: float, *, exact: bool = False
) -> tuple[np.ndarray, np.ndarray]:
    """Yield bp and entry price for each bucket. Shape ``(n_sessions, n_buckets)``."""
    starts, ends = bucket_clocks(width, offset)
    entry = np.column_stack([marked(panel, int(c), exact=exact) for c in starts])
    exit_ = np.column_stack([marked(panel, int(c), exact=exact) for c in ends])
    return yield_bp(entry, exit_, duration), entry


def window_mask(days: list[date], start: date, end: date) -> np.ndarray:
    """True on sessions inside ``start`` .. ``end`` inclusive."""
    return np.array([(start <= day <= end) for day in days], dtype=bool)


def hour_label(clock: int) -> str:
    """``HH:MM`` New York label of a minute-of-day clock."""
    return f"{clock // 60:02d}:{clock % 60:02d}"


def select_buckets(
    ret: np.ndarray, rule: str, threshold: float, min_abs_mean: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Signs, Newey-West t and means. ``ret`` is the development slice only."""
    width = ret.shape[1]
    means = np.full(width, np.nan)
    tvals = np.full(width, np.nan)
    for j in range(width):
        col = ret[:, j]
        col = col[np.isfinite(col)]
        if col.size < 10:
            continue
        means[j] = float(col.mean())
        tvals[j] = nw_t(col)
    finite = np.isfinite(tvals) & np.isfinite(means) & (means != 0.0)
    if rule == "abs_t":
        take = finite & (np.abs(tvals) >= threshold) & (np.abs(means) >= min_abs_mean)
    elif rule == "long_only":
        take = finite & (tvals >= threshold)
    elif rule == "short_only":
        take = finite & (tvals <= -threshold)
    elif rule.startswith("top"):
        count = int(rule.removeprefix("top"))
        order = np.argsort(np.where(np.isfinite(tvals), -np.abs(tvals), np.inf), kind="mergesort")
        take = np.zeros(width, dtype=bool)
        take[order[:count]] = np.isfinite(tvals[order[:count]])
    else:
        msg = f"unknown selection rule {rule}"
        raise ValueError(msg)
    signs = np.zeros(width, dtype=np.float64)
    signs[take] = np.sign(means[take])
    return signs, tvals, means


def stress_bp(entry: np.ndarray, tick: np.ndarray, root: str) -> np.ndarray:
    """One tick plus USD 2.50 per round trip, in yield bp, at each entry's own price and tick."""
    point = POINT_VALUE[root]
    duration = DURATION[root]
    tick_b = np.broadcast_to(tick, entry.shape)
    ok = (entry > 0.0) & (tick_b > 0.0) & np.isfinite(entry) & np.isfinite(tick_b)
    out = np.full(entry.shape, np.nan, dtype=np.float64)
    out[ok] = 1e4 * (tick_b[ok] + FEE_USD / point) / entry[ok] / duration
    return out


def cell_pnl(  # noqa: PLR0917
    move: np.ndarray,
    direction: np.ndarray,
    entry: np.ndarray,
    tick: np.ndarray,
    weight: np.ndarray,
    model: DeskCost,
    root: str,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Gross yield bp, desk USD and stress USD. ``direction`` is the side, shape of ``move``.

    A zero direction or a non-finite move is not a trade. ``weight`` is relative to a USD 3k
    order and may vary by session. Sizes are clipped to the fitted range inside this function.
    """
    active = (direction != 0.0) & np.isfinite(move) & np.isfinite(entry) & (weight > 0.0)
    signed = np.where(active, direction * move, np.nan)
    k = np.clip(DV01_K * weight, model.dv01_min_k, model.dv01_max_k)
    rt = 2.0 * np.maximum(model.c1_bp + model.c2_bp_per_k * k, 0.0)
    usd = np.where(active, 1000.0 * k * (signed - rt), np.nan)
    stress = stress_bp(entry, tick, root)
    stress_usd = np.where(active & np.isfinite(stress), 1000.0 * k * (signed - stress), np.nan)
    return signed, usd, stress_usd


def collapse_daily(
    gross: np.ndarray,
    usd: np.ndarray,
    stress_usd: np.ndarray,
    intended: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Sum trades within a session. Deliberate flat days are zeros; missing fills stay NaN."""
    traded = np.isfinite(usd)
    count = traded.sum(axis=1).astype(np.float64)
    gross_day = np.where(traded, gross, 0.0).sum(axis=1)
    usd_day = np.where(traded, usd, 0.0).sum(axis=1)
    stress_day = np.where(np.isfinite(stress_usd) & traded, stress_usd, 0.0).sum(axis=1)
    missing_stress = traded & ~np.isfinite(stress_usd)
    stress_day = np.where(missing_stress.any(axis=1), np.nan, stress_day)
    gross_day = np.where(count > 0.0, gross_day, np.nan)
    usd_day = np.where(count > 0.0, usd_day, np.nan)
    stress_day = np.where(count > 0.0, stress_day, np.nan)
    flat = ~intended
    gross_day[flat] = 0.0
    usd_day[flat] = 0.0
    stress_day[flat] = 0.0
    count[flat] = 0.0
    return usd_day, gross_day, stress_day, count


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


def concentration(
    values: np.ndarray, days: np.ndarray, *, loo: bool
) -> dict[str, float | str | None]:
    """Median, winsorised mean, the largest day, and optionally the leave-one-out t range."""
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
    without = np.concatenate((clean[:order], clean[order + 1 :]))
    t_without = nw_t(without) if without.size else math.nan
    loo_lo, loo_hi = leave_one_out_t(clean) if loo else (math.nan, math.nan)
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


def by_year(net_bp: np.ndarray, days: list[date], mask: np.ndarray) -> list[dict[str, Any]]:
    """Per-calendar-year mean, Newey-West t, Sharpe and USD at a USD 3k DV01 scale."""
    rows: list[dict[str, Any]] = []
    years = np.array([day.year for day, keep in zip(days, mask, strict=True) if keep])
    values = net_bp[mask]
    for year in sorted(set(years.tolist())):
        part = values[years == year]
        finite = part[np.isfinite(part)]
        t_stat = nw_t(finite) if finite.size else math.nan
        sharpe = annual_sharpe(finite) if finite.size else math.nan
        rows.append(
            {
                "year": int(year),
                "n_days": int(finite.size),
                "mean_net_bp": None if finite.size == 0 else float(finite.mean()),
                "usd_per_day_3k": None
                if finite.size == 0
                else float(finite.mean() * 1000.0 * DV01_K),
                "nw_t": None if not math.isfinite(t_stat) else float(t_stat),
                "sharpe_annual": None if not math.isfinite(sharpe) else float(sharpe),
            }
        )
    return rows


def pack_window(  # noqa: PLR0917
    usd: np.ndarray,
    gross_bp: np.ndarray,
    stress_usd: np.ndarray,
    n_trades: np.ndarray,
    cell_gross: np.ndarray,
    cell_usd: np.ndarray,
    days: list[date],
    mask: np.ndarray,
    *,
    detail: bool,
    loo: bool = False,
) -> dict[str, Any]:
    """Headline moments on one window. ``mean_net_bp`` is daily USD divided by 3,000.

    That equals yield bp when every order is exactly USD 3k DV01.
    """
    used = mask & (np.isfinite(usd) | (n_trades == 0.0))
    series_usd = usd[used]
    # A day that is neither flat nor filled is already NaN and dropped by the finite filter below.
    finite = np.isfinite(series_usd)
    series_usd = series_usd[finite]
    gross = gross_bp[used][finite]
    stress = stress_usd[used][finite]
    trades = n_trades[used][finite]
    used_days = np.array(days, dtype=object)[used][finite]
    n = int(series_usd.size)
    net_bp = series_usd / (1000.0 * DV01_K) if n else np.array([])
    stress_bp_day = stress / (1000.0 * DV01_K) if n else np.array([])
    t_stat = nw_t(net_bp) if n else math.nan
    t_stress = nw_t(stress_bp_day) if n else math.nan
    n_sessions = int(mask.sum())
    cell_g = cell_gross[mask]
    cell_u = cell_usd[mask]
    traded = np.isfinite(cell_u)
    trade_gross = cell_g[traded]
    trade_usd = cell_u[traded]
    trade_net = trade_usd / (1000.0 * DV01_K) if trade_usd.size else np.array([])
    out: dict[str, Any] = {
        "n_sessions": n_sessions,
        "n_days": n,
        "n_trades": int(traded.sum()),
        "trades_per_session": None if n_sessions == 0 else float(traded.sum() / n_sessions),
        "mean_net_per_trade_bp": None if trade_net.size == 0 else float(trade_net.mean()),
        "mean_gross_per_trade_bp": None if trade_gross.size == 0 else float(trade_gross.mean()),
        "hit_rate_trades": None if trade_net.size == 0 else float(np.mean(trade_net > 0.0)),
        "sign_accuracy": None if trade_gross.size == 0 else float(np.mean(trade_gross > 0.0)),
        "mean_net_bp": None if n == 0 else float(net_bp.mean()),
        "mean_gross_bp": None if n == 0 else float(np.nanmean(gross)),
        "usd_per_day_3k": None if n == 0 else float(series_usd.mean()),
        "nw_t": None if not math.isfinite(t_stat) else float(t_stat),
        "nw_lag": int(nw_lag(n)) if n else None,
        "hit_rate_days": None if n == 0 else float(np.mean(net_bp > 0.0)),
        "sharpe_annual": None if n == 0 else _finite(annual_sharpe(net_bp)),
        "sharpe_gross_annual": None if n == 0 else _finite(annual_sharpe(gross)),
        "stress_mean_net_bp": None
        if n == 0 or not np.isfinite(stress_bp_day).any()
        else float(np.nanmean(stress_bp_day)),
        "stress_usd_per_day": None
        if n == 0 or not np.isfinite(stress).any()
        else float(np.nanmean(stress)),
        "stress_nw_t": None if not math.isfinite(t_stress) else float(t_stress),
        "stress_sharpe_annual": None if n == 0 else _finite(annual_sharpe(stress_bp_day)),
        "n_traded_days": int(np.sum(trades > 0.0)),
    }
    if detail:
        out["concentration"] = concentration(net_bp, used_days, loo=loo)
        out["by_year"] = by_year(usd / (1000.0 * DV01_K), days, mask)
        out["stress_concentration"] = concentration(stress_bp_day, used_days, loo=False)
    return out


def _finite(value: float) -> float | None:
    """None when a Sharpe is undefined."""
    return None if not math.isfinite(value) else float(value)


def crosses_gap(previous: date, day: date) -> bool:
    """True when a known vendor hole sits strictly between two sessions."""
    return any(previous < gap < day for gap in VENDOR_GAPS)


def prepare() -> tuple[
    list[date], dict[str, RootData], dict[str, DeskCost], np.ndarray, np.ndarray
]:
    """Eligible sessions, one price grid per root, and the desk model. Prices stay in memory."""
    days, info = eligible_sessions()
    print("sessions", info["n_full"], info["first"], info["last"])
    fronts, seconds = load_rolls()
    expiries, ticks, conflicts = load_expiry_and_ticks()
    print("expiry_conflicts", len(conflicts))
    calendar_days = sorted({day for (_root, day) in fronts})
    last_business = last_business_map(calendar_days)
    panels = {
        root: build_root(root, days, fronts, seconds, expiries, last_business, ticks)
        for root in ROOTS
    }
    for root, panel in panels.items():
        print(
            root,
            "rows",
            panel.n_rows,
            "second",
            panel.n_second,
            "missing",
            panel.n_missing,
            "tick_miss",
            panel.n_tick_miss,
        )
    models = load(seas2.study_dir() / "desk_cost.toml")
    dev = window_mask(days, DEV_START, DEV_END)
    val = window_mask(days, VAL_START, VAL_END)
    return days, panels, models, dev, val


def load_flags(days: list[date]) -> dict[str, np.ndarray]:
    """Session flags. FOMC realised dates label the conditioner; scheduled dates are the filter.

    08:30 days are every date in the BLS 08:30 calendar. Month-end is the last three eligible
    sessions of each calendar month. Monday is the session date's weekday.
    """
    fomc = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "fomc_events.csv")
    fomc["day"] = pd.to_datetime(fomc["date"]).dt.date
    scheduled = fomc["scheduled"].astype(int).eq(1)
    fomc_all = set(fomc["day"].tolist())
    fomc_sched = set(fomc.loc[scheduled, "day"].tolist())
    bls = pd.read_csv(REPO_ROOT / "configs" / "events" / "us_bls_0830_2009_2026.csv")
    bls["day"] = pd.to_datetime(bls["date"]).dt.date
    releases = set(bls["day"].tolist())
    by_month: dict[tuple[int, int], list[date]] = {}
    for day in days:
        by_month.setdefault((day.year, day.month), []).append(day)
    month_end: set[date] = set()
    for group in by_month.values():
        month_end.update(group[-3:])
    index = np.array(days)
    return {
        "fomc": np.array([day in fomc_all for day in index]),
        "fomc_scheduled": np.array([day in fomc_sched for day in index]),
        "release_0830": np.array([day in releases for day in index]),
        "month_end3": np.array([day in month_end for day in index]),
        "monday": np.array([day.weekday() == 0 for day in index]),
        "friday": np.array([day.weekday() == 4 for day in index]),
        "bls_events": np.array(sorted(bls["event"].astype(str).unique())),
    }


def day_intended(name: str, flags: dict[str, np.ndarray], n: int) -> np.ndarray:
    """Sessions the book is allowed to trade. Other sessions are deliberate flats."""
    yes = np.ones(n, dtype=bool)
    if name == "all":
        return yes
    table = {
        "skip_mon": ~flags["monday"],
        "skip_fri": ~flags["friday"],
        "tue_thu": ~(flags["monday"] | flags["friday"]),
        "mon_only": flags["monday"],
        "fri_only": flags["friday"],
        "skip_fomc": ~flags["fomc_scheduled"],
        "skip_0830": ~flags["release_0830"],
        "skip_me": ~flags["month_end3"],
        "skip_event": ~(flags["fomc_scheduled"] | flags["release_0830"]),
    }
    if name not in table:
        msg = f"unknown day filter {name}"
        raise ValueError(msg)
    return np.asarray(table[name], dtype=bool)


def session_return(panel: RootData, root: str) -> np.ndarray:
    """Yield bp from the 18:00 mark to the 17:00 mark of the same contract."""
    entry = price_at(panel.open_px, panel.close_px, SESSION_OPEN)
    exit_ = price_at(panel.open_px, panel.close_px, SESSION_CLOSE)
    return yield_bp(entry, exit_, DURATION[root])


def trailing_std(values: np.ndarray, window: int = TRAIL_VOL, min_obs: int = MIN_VOL) -> np.ndarray:
    """Sample standard deviation of the previous finite observations. Today is excluded."""
    out = np.full(values.shape, np.nan)
    idx = np.flatnonzero(np.isfinite(values))
    data = values[idx]
    if data.size < min_obs:
        return out
    csum = np.cumsum(data)
    csum2 = np.cumsum(data * data)
    counts = np.searchsorted(idx, np.arange(values.size), side="left")
    for i, count in enumerate(counts):
        if count < min_obs:
            continue
        start = max(0, int(count) - window)
        n = int(count) - start
        total = csum[count - 1] - (csum[start - 1] if start else 0.0)
        total2 = csum2[count - 1] - (csum2[start - 1] if start else 0.0)
        var = (total2 - total * total / n) / (n - 1)
        if var > 0.0:
            out[i] = math.sqrt(var)
    return out


def shift_prev(values: np.ndarray, days: list[date]) -> np.ndarray:
    """Previous eligible session's value. A vendor hole breaks the link."""
    out = np.full(values.shape, np.nan)
    for i in range(1, len(days)):
        if crosses_gap(days[i - 1], days[i]):
            continue
        out[i] = values[i - 1]
    return out


def h2_parts(
    panel: RootData, days: list[date], root: str, entry_clock: int, exit_clock: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray, int]:
    """Overnight return, US-session move and entry price. The signal ends at 08:19.

    ``r_on`` uses the previous session's 15:00 price of today's contract. A vendor hole or a
    missing print leaves the day untraded. Entry is never before 08:20.
    """
    if entry_clock < 8 * 60 + 20:
        msg = "H2 entry is before the 08:20 decision"
        raise ValueError(msg)
    entry = price_at(panel.open_px, panel.close_px, entry_clock)
    exit_ = price_at(panel.open_px, panel.close_px, exit_clock)
    move = yield_bp(entry, exit_, DURATION[root])
    end = last_close_before(panel.close_px, 8 * 60 + 20)
    prev = np.full(len(days), np.nan)
    hits = 0
    for i in range(1, len(days)):
        if crosses_gap(days[i - 1], days[i]):
            continue
        instrument = int(panel.instrument_id[i])
        symbol = panel.symbol[i]
        if instrument < 0 or symbol is None:
            continue
        price = panel.settle.get((days[i - 1], instrument, symbol))
        if price is None:
            continue
        prev[i] = price
        hits += 1
    r_on = yield_bp(prev, end, DURATION[root])
    return r_on, move, entry, hits


def hac_contrast(target: np.ndarray, flag: np.ndarray) -> dict[str, Any]:
    """HAC slope of daily net on a high dummy. Two-sided p. High minus low."""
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


def _safe_mean(stacked: np.ndarray) -> np.ndarray:
    """Mean across roots. An all-missing bucket stays missing."""
    count = np.isfinite(stacked).sum(axis=0)
    total = np.where(np.isfinite(stacked), stacked, 0.0).sum(axis=0)
    out = np.full(count.shape, np.nan, dtype=np.float64)
    ok = count > 0
    out[ok] = total[ok] / count[ok]
    return out


def merge_runs(
    panel: RootData, root: str, width: int, offset: int, signs: np.ndarray, *, exact: bool
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Collapse adjacent same-sign buckets into one round trip."""
    starts, ends = bucket_clocks(width, offset)
    groups: list[tuple[float, int, int]] = []
    j = 0
    while j < len(signs):
        if signs[j] == 0.0:
            j += 1
            continue
        k = j
        while (
            k + 1 < len(signs) and signs[k + 1] == signs[j] and int(ends[k]) == int(starts[k + 1])
        ):
            k += 1
        groups.append((float(signs[j]), int(starts[j]), int(ends[k])))
        j = k + 1
    n = panel.open_px.shape[0]
    if not groups:
        zeros = np.zeros((n, 1))
        return zeros, zeros, np.zeros(1), np.array([0])
    columns_e = [marked(panel, start, exact=exact) for _sign, start, _end in groups]
    columns_x = [marked(panel, end, exact=exact) for _sign, _start, end in groups]
    entry = np.column_stack(columns_e)
    exit_ = np.column_stack(columns_x)
    ret = yield_bp(entry, exit_, DURATION[root])
    run_signs = np.array([group[0] for group in groups])
    run_starts = np.array([group[1] for group in groups])
    return ret, entry, run_signs, run_starts


def apply_prev(  # noqa: PLR0917
    direction: np.ndarray,
    weight: np.ndarray,
    intended: np.ndarray,
    prev: np.ndarray,
    mode: str,
    median: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Gate trades on the previous session's move. The gate uses only earlier sessions."""
    if mode == "none":
        direction = np.where(intended[:, None], direction, 0.0)
        weight = np.where(direction != 0.0, weight, 0.0)
        return direction, weight, intended
    sign_prev = np.sign(prev)
    sign_prev = np.where(np.isfinite(prev), sign_prev, 0.0)
    if mode == "agree":
        keep = sign_prev[:, None] == np.sign(direction)
        direction = np.where(keep, direction, 0.0)
    elif mode == "oppose":
        keep = sign_prev[:, None] == -np.sign(direction)
        direction = np.where(keep, direction, 0.0)
    elif mode == "up":
        intended = intended & (prev > 0.0)
    elif mode == "down":
        intended = intended & (prev < 0.0)
    elif mode == "large":
        intended = intended & np.isfinite(prev) & (np.abs(prev) > median)
    elif mode == "small":
        intended = intended & np.isfinite(prev) & (np.abs(prev) <= median)
    else:
        msg = f"unknown prev mode {mode}"
        raise ValueError(msg)
    direction = np.where(intended[:, None], direction, 0.0)
    weight = np.where(direction != 0.0, weight, 0.0)
    return direction, weight, intended


RET_CACHE: dict[tuple[str, int, int, bool], tuple[np.ndarray, np.ndarray]] = {}


def cached_buckets(
    panels: dict[str, RootData], root: str, width: int, offset: int, *, exact: bool
) -> tuple[np.ndarray, np.ndarray]:
    """Hour-bucket yield bp, cached per root and grid."""
    key = (root, width, offset, exact)
    if key not in RET_CACHE:
        RET_CACHE[key] = bucket_returns(panels[root], width, offset, DURATION[root], exact=exact)
    return RET_CACHE[key]


def _weights(signs: np.ndarray, tvals: np.ndarray, sizing: str) -> np.ndarray:
    """Relative size of each bucket. ``t_clip`` is frozen from the development t."""
    if sizing == "sign":
        return np.where(signs != 0.0, 1.0, 0.0)
    if sizing == "t_clip":
        scale = np.clip(np.abs(tvals) / 2.0, 0.5, 2.0)
        scale = np.where(np.isfinite(scale), scale, 0.0)
        return np.where(signs != 0.0, scale, 0.0)
    msg = f"unknown sizing {sizing}"
    raise ValueError(msg)


def _stack_legs(
    legs: list[tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Average daily P&L across legs. Trade cells are pooled."""
    usd = _safe_mean(np.stack([leg[0] for leg in legs]))
    gross = _safe_mean(np.stack([leg[1] for leg in legs]))
    stress = _safe_mean(np.stack([leg[2] for leg in legs]))
    count = _safe_mean(np.stack([leg[3] for leg in legs]))
    cell_g = np.hstack([leg[4] for leg in legs])
    cell_u = np.hstack([leg[5] for leg in legs])
    return usd, gross, stress, count, cell_g, cell_u


def _leg_matrices(  # noqa: PLR0917
    panel: RootData,
    model: DeskCost,
    root: str,
    ret: np.ndarray,
    entry: np.ndarray,
    signs: np.ndarray,
    tvals: np.ndarray,
    intended: np.ndarray,
    prev: np.ndarray,
    median: float,
    sizing: str,
    prev_mode: str,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """One root's daily series and trade cells."""
    base_w = _weights(signs, tvals, sizing)
    direction = np.broadcast_to(signs, ret.shape).copy()
    weight = np.broadcast_to(base_w, ret.shape).copy()
    direction, weight, intended = apply_prev(direction, weight, intended, prev, prev_mode, median)
    gross, usd, stress = cell_pnl(ret, direction, entry, panel.tick[:, None], weight, model, root)
    daily = collapse_daily(gross, usd, stress, intended)
    return *daily, gross, usd


def execute(  # noqa: PLR0912, PLR0915, PLR0917
    spec: dict[str, Any],
    panels: dict[str, RootData],
    models: dict[str, DeskCost],
    days: list[date],
    dev: np.ndarray,
    val: np.ndarray,
    flags: dict[str, np.ndarray],
    prev: dict[str, np.ndarray],
    prev_med: dict[str, float],
    *,
    detail: bool,
    loo: bool = False,
    exact: bool = False,
    frozen_signs: np.ndarray | None = None,
) -> dict[str, Any]:
    """One book. Selection, when it happens, uses development rows only."""
    roots = tuple(spec["roots"])
    intended0 = day_intended(str(spec["day_filter"]), flags, len(days))
    kind = str(spec["kind"])
    labels: list[str] = []
    if kind == "h2":
        root = roots[0]
        r_on, move, entry, _hits = h2_parts(
            panels[root], days, root, int(spec["entry"]), int(spec["exit"])
        )
        sigma = trailing_std(r_on)
        known = np.isfinite(r_on) & (r_on != 0.0) & np.isfinite(move)
        side = -np.sign(r_on)
        if spec["sizing"] == "zclip":
            scale = np.clip(np.abs(r_on) / sigma, 0.0, 2.0)
            known = known & np.isfinite(sigma) & (sigma > 0.0)
        else:
            scale = np.ones(len(days))
        intended = intended0.copy()
        if spec["prev_mode"] == "large":
            med = float(np.nanmedian(np.abs(r_on[dev])))
            intended = intended & np.isfinite(r_on) & (np.abs(r_on) > med)
        direction = np.zeros((len(days), 1))
        weight = np.zeros((len(days), 1))
        direction[known, 0] = side[known]
        weight[known, 0] = scale[known]
        direction[~intended, 0] = 0.0
        weight[~intended, 0] = 0.0
        gross, usd, stress = cell_pnl(
            move[:, None],
            direction,
            entry[:, None],
            panels[root].tick[:, None],
            weight,
            models[root],
            root,
        )
        usd_d, gr_d, st_d, n_d = collapse_daily(gross, usd, stress, intended)
        cell_g, cell_u = gross, usd
        labels = [f"{hour_label(int(spec['entry']))}->{hour_label(int(spec['exit']))}"]
        tvals = np.array([np.nan])
        means = np.array([np.nan])
        signs = np.array([np.nan])
    else:
        built: list[tuple[np.ndarray, np.ndarray]] = []
        for root in roots:
            built.append(
                cached_buckets(panels, root, int(spec["width"]), int(spec["offset"]), exact=exact)
            )
        stacked = np.stack([item[0] for item in built])
        sel = stacked[0] if len(roots) == 1 else _safe_mean(stacked)
        rows = dev & intended0 if spec["reselect"] else dev
        if frozen_signs is None:
            signs, tvals, means = select_buckets(
                sel[rows], str(spec["rule"]), float(spec["threshold"]), float(spec["min_abs_mean"])
            )
        else:
            signs, tvals, means = (
                frozen_signs,
                np.full(frozen_signs.shape, np.nan),
                np.full(frozen_signs.shape, np.nan),
            )
        if spec["hurdle"] and frozen_signs is None:
            hurdle = models[roots[0]].round_trip_bp(DV01_K)
            signs = np.where(np.isfinite(means) & (np.abs(means) > hurdle), signs, 0.0)
        starts, _ends = bucket_clocks(int(spec["width"]), int(spec["offset"]))
        legs = []
        if spec["merge"]:
            for root, _item in zip(roots, built, strict=True):
                ret, entry, run_signs, run_starts = merge_runs(
                    panels[root], root, int(spec["width"]), int(spec["offset"]), signs, exact=exact
                )
                run_t = np.where(run_signs != 0.0, 2.0, np.nan)
                legs.append(
                    _leg_matrices(
                        panels[root],
                        models[root],
                        root,
                        ret,
                        entry,
                        run_signs,
                        run_t,
                        intended0.copy(),
                        prev[root],
                        prev_med[root],
                        str(spec["sizing"]),
                        str(spec["prev_mode"]),
                    )
                )
            labels = [hour_label(int(c)) for c in run_starts]
        else:
            for root, item in zip(roots, built, strict=True):
                legs.append(
                    _leg_matrices(
                        panels[root],
                        models[root],
                        root,
                        item[0],
                        item[1],
                        signs,
                        tvals,
                        intended0.copy(),
                        prev[root if len(roots) == 1 else "ZN"],
                        prev_med[root if len(roots) == 1 else "ZN"],
                        str(spec["sizing"]),
                        str(spec["prev_mode"]),
                    )
                )
            labels = [hour_label(int(c)) for c, s in zip(starts, signs, strict=True) if s != 0.0]
        usd_d, gr_d, st_d, n_d, cell_g, cell_u = _stack_legs(legs)
    dev_pack = pack_window(
        usd_d, gr_d, st_d, n_d, cell_g, cell_u, days, dev, detail=detail, loo=loo
    )
    val_pack = pack_window(
        usd_d, gr_d, st_d, n_d, cell_g, cell_u, days, val, detail=detail, loo=loo
    )
    net = usd_d / (1000.0 * DV01_K)
    sr, skew, kurt = sharpe_moments(net[dev])
    t_val = val_pack["nw_t"]
    return {
        "name": spec["name"],
        "kind": kind,
        "family": bool(spec["family"]),
        "development": dev_pack,
        "validation": val_pack,
        "p_one_sided": one_sided_p(float(t_val) if t_val is not None else math.nan),
        "sr_per_day": None if not math.isfinite(sr) else sr,
        "skew": None if not math.isfinite(skew) else skew,
        "kurtosis_pearson": None if not math.isfinite(kurt) else kurt,
        "selected": labels,
        "n_selected": int(np.sum(signs != 0.0)) if kind != "h2" else 1,
        "daily_net_bp": net,
        "signs": signs,
        "tvals": tvals,
        "means": means,
    }


def _name(row: dict[str, Any]) -> str:
    """Stable name. The hurdle is not written as a number."""
    roots = "+".join(str(root) for root in row["roots"])
    if row["kind"] == "h2":
        return (
            f"h2_{roots}_{hour_label(int(row['entry']))}_{hour_label(int(row['exit']))}"
            f"_{row['sizing']}_{row['day_filter']}_{row['prev_mode']}"
        )
    flag = ""
    if row["hurdle"]:
        flag += "_hurdle"
    if row["merge"]:
        flag += "_merge"
    if row["reselect"]:
        flag += "_reselect"
    mean = f"_m{row['min_abs_mean']}" if row["min_abs_mean"] else ""
    return (
        f"hour_{roots}_w{int(row['width'])}_o{int(row['offset'])}_{row['rule']}"
        f"{row['threshold']}{mean}_{row['day_filter']}_{row['prev_mode']}_{row['sizing']}{flag}"
    )


def spec(**kwargs: Any) -> dict[str, Any]:
    """One fully specified book. Missing fields take the pre-registered H1 defaults."""
    row: dict[str, Any] = {
        "kind": "hour",
        "roots": ("ZN",),
        "width": 60,
        "offset": 0,
        "threshold": 2.0,
        "rule": "abs_t",
        "min_abs_mean": 0.0,
        "day_filter": "all",
        "reselect": False,
        "prev_mode": "none",
        "sizing": "sign",
        "entry": 8 * 60 + 20,
        "exit": 15 * 60,
        "hurdle": False,
        "merge": False,
        "family": False,
    }
    row.update(kwargs)
    row["name"] = _name(row)
    return row


def family_specs() -> list[dict[str, Any]]:
    """The 24 hour books and 18 overnight books named in the pre-registration."""
    rows: list[dict[str, Any]] = []
    for root in ROOTS:
        for width in (60, 30):
            for threshold in (2.0, 3.0):
                rows.append(spec(roots=(root,), width=width, threshold=threshold, family=True))
    for root in ROOTS:
        for exit_clock in (10 * 60, 12 * 60, 15 * 60):
            rows.append(spec(kind="h2", roots=(root,), exit=exit_clock, family=True))
    if len(rows) != 42:
        msg = f"family has {len(rows)} books, the pre-registration fixes 42"
        raise RuntimeError(msg)
    return rows


def exploratory_specs() -> list[dict[str, Any]]:  # noqa: PLR0912
    """Development search. None of these is a copy of a pre-registered family cell."""
    rows: list[dict[str, Any]] = []
    for root in ROOTS:
        for threshold in (1.5, 2.0, 2.5, 3.0):
            rows.append(spec(roots=(root,), width=15, threshold=threshold))
        for width in (30, 60):
            for threshold in (1.5, 2.5):
                rows.append(spec(roots=(root,), width=width, threshold=threshold))
        for width in (120, 180):
            for threshold in (2.0, 3.0):
                rows.append(spec(roots=(root,), width=width, threshold=threshold))
    for root in ("ZN", "UB"):
        for offset in (5, 10, 15):
            for threshold in (2.0, 3.0):
                rows.append(spec(roots=(root,), width=60, offset=offset, threshold=threshold))
    for rule in ("top1", "top2", "top3", "long_only", "short_only"):
        rows.append(spec(rule=rule, threshold=2.0))
    rows.append(spec(min_abs_mean=0.05, threshold=2.0))
    for day_filter in (
        "skip_mon",
        "skip_fri",
        "tue_thu",
        "mon_only",
        "fri_only",
        "skip_fomc",
        "skip_0830",
        "skip_me",
        "skip_event",
    ):
        rows.append(spec(day_filter=day_filter))
    for day_filter in ("mon_only", "fri_only", "tue_thu", "skip_fomc", "skip_0830", "skip_event"):
        rows.append(spec(day_filter=day_filter, reselect=True))
    for prev_mode in ("up", "down", "large", "small", "agree", "oppose"):
        rows.append(spec(prev_mode=prev_mode))
    for root in ("ZN", "UB"):
        for threshold in (2.0, 3.0):
            rows.append(spec(roots=(root,), threshold=threshold, sizing="t_clip"))
    for root in ("ZN", "UB", "ZB"):
        for width in (60, 120):
            rows.append(spec(roots=(root,), width=width, hurdle=True))
    for root in ROOTS:
        rows.append(spec(roots=(root,), merge=True))
    rows.append(spec(width=30, merge=True))
    rows.append(spec(width=15, merge=True))
    baskets = (
        ("ZF", "ZN", "ZB", "UB"),
        ("ZF", "ZN", "TN"),
        ("ZB", "UB"),
        ("ZT", "ZF", "ZN", "TN", "ZB", "UB"),
    )
    for roots in baskets:
        for width in (30, 60):
            for threshold in (2.0, 3.0):
                rows.append(spec(roots=roots, width=width, threshold=threshold))
        rows.append(spec(roots=roots, width=15, threshold=2.0))
    for root in ("ZN", "ZF", "ZB", "UB"):
        for entry in (8 * 60 + 30, 9 * 60):
            for exit_clock in (12 * 60, 15 * 60):
                rows.append(spec(kind="h2", roots=(root,), entry=entry, exit=exit_clock))
    for root in ("ZN", "UB"):
        rows.append(spec(kind="h2", roots=(root,), sizing="zclip"))
        rows.append(spec(kind="h2", roots=(root,), entry=8 * 60 + 50))
        for day_filter in ("skip_fomc", "skip_0830", "skip_event"):
            rows.append(spec(kind="h2", roots=(root,), day_filter=day_filter))
    rows.append(spec(kind="h2", prev_mode="large"))
    return rows


def assert_unit_fixture() -> None:
    """A 0.063 point rise on a price of 100 with duration 6.3 is one yield bp."""
    got = float(yield_bp(np.array([100.0]), np.array([100.063]), 6.3)[0])
    if abs(got - 1.0) > 1e-9:
        msg = "yield-bp conversion failed its fixture"
        raise RuntimeError(msg)


def assert_causal(panel: RootData, dev: np.ndarray, val: np.ndarray) -> dict[str, int | bool]:
    """Decisions ignore bars that are not yet known. The fill price is allowed to change."""
    ret, _entry = bucket_returns(panel, 60, 0, DURATION["ZN"])
    signs, _tvals, _means = select_buckets(ret[dev], "abs_t", 2.0, 0.0)
    corrupted = RootData(
        open_px=panel.open_px.copy(),
        close_px=panel.close_px.copy(),
        tick=panel.tick,
        instrument_id=panel.instrument_id,
        symbol=panel.symbol,
        settle=panel.settle,
        n_second=panel.n_second,
        n_missing=panel.n_missing,
        n_tick_miss=panel.n_tick_miss,
        n_rows=panel.n_rows,
    )
    corrupted.open_px[val] = np.nan
    corrupted.close_px[val] = np.nan
    ret2, _entry2 = bucket_returns(corrupted, 60, 0, DURATION["ZN"])
    signs2, _, _ = select_buckets(ret2[dev], "abs_t", 2.0, 0.0)
    if not np.array_equal(signs, signs2):
        msg = "H1 selection changed after validation bars were removed"
        raise RuntimeError(msg)
    end = last_close_before(panel.close_px, 8 * 60 + 20)
    cut = panel.close_px.copy()
    cut[:, 8 * 60 + 20 : 18 * 60] = np.nan
    if not np.allclose(end, last_close_before(cut, 8 * 60 + 20), equal_nan=True):
        msg = "H2 signal changed when bars from 08:20 onward were removed"
        raise RuntimeError(msg)
    cut2 = panel.close_px.copy()
    cut2[:, 8 * 60 + 19] = np.nan
    moved = int(np.sum(~np.isclose(end, last_close_before(cut2, 8 * 60 + 20), equal_nan=True)))
    finite = int(np.isfinite(end).sum())
    if moved < 0.5 * finite:
        msg = "removing the 08:19 close did not move H2; the self-check is vacuous"
        raise RuntimeError(msg)
    later = RootData(
        open_px=panel.open_px.copy(),
        close_px=panel.close_px.copy(),
        tick=panel.tick,
        instrument_id=panel.instrument_id,
        symbol=panel.symbol,
        settle=panel.settle,
        n_second=0,
        n_missing=0,
        n_tick_miss=0,
        n_rows=0,
    )
    later.open_px[:, 11 * 60 + 1 : 18 * 60] = np.nan
    later.close_px[:, 11 * 60 + 1 : 18 * 60] = np.nan
    if not np.allclose(
        marked(panel, 11 * 60, exact=False), marked(later, 11 * 60, exact=False), equal_nan=True
    ):
        msg = "the 11:00 mark used a bar from later in the hour"
        raise RuntimeError(msg)
    return {"passed": True, "h2_days_moved_by_removing_0819": moved, "n_signal_marks": finite}


def _num(value: object) -> float | None:
    """Finite float, else None."""
    if isinstance(value, bool) or not isinstance(value, int | float | np.floating):
        return None
    number = float(value)
    return None if not math.isfinite(number) else number


def book_verdict(
    kind: str, dev: dict[str, Any], val: dict[str, Any], n_selected: int
) -> dict[str, Any]:
    """Pre-registered kill rules. Holdout is not in this extract."""
    dev_fail: list[str] = []
    if kind == "h1" and n_selected == 0:
        dev_fail.append("no development hour with absolute Newey-West t at least 2")
    if kind == "h2" and (_num(dev.get("nw_t")) is None or float(dev["nw_t"]) < 2.0):
        dev_fail.append("development Newey-West t below 2")
    if _num(dev.get("mean_net_bp")) is None or float(dev["mean_net_bp"]) <= 0.0:
        dev_fail.append("development daily net is not positive")
    val_fail: list[str] = []
    if _num(val.get("mean_net_bp")) is None or float(val["mean_net_bp"]) <= 0.0:
        val_fail.append("validation daily net is not positive")
    if _num(val.get("stress_mean_net_bp")) is None or float(val["stress_mean_net_bp"]) <= 0.0:
        val_fail.append("validation net at the one-tick stress is not positive")
    decision = "reject" if dev_fail or val_fail else "pass_to_holdout"
    return {
        "decision": decision,
        "development_failures": dev_fail,
        "validation_failures": val_fail,
        "holdout": "not_run",
    }


def choose_best(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Highest development annual Sharpe among books that actually trade.

    The gate is fixed before validation is consulted: at least 200 traded development
    sessions and at least 0.2 trades per session.
    """
    best: dict[str, Any] | None = None
    best_key = (-1e18, -1e18)
    for row in rows:
        dev = row["development"]
        sharpe = _num(dev.get("sharpe_annual"))
        trades = _num(dev.get("trades_per_session")) or 0.0
        traded_days = int(dev.get("n_traded_days") or 0)
        if sharpe is None or trades < 0.2 or traded_days < 200:
            continue
        key = (sharpe, _num(dev.get("nw_t")) or -1e18)
        if key > best_key:
            best_key = key
            best = row
    return best


def window_public(pack: dict[str, Any], *, full: bool) -> dict[str, Any]:
    """The fields that leave the process. Arrays and cost parameters stay out."""
    keys = (
        "n_sessions",
        "n_days",
        "n_trades",
        "trades_per_session",
        "n_traded_days",
        "mean_net_per_trade_bp",
        "mean_gross_per_trade_bp",
        "hit_rate_trades",
        "sign_accuracy",
        "mean_net_bp",
        "mean_gross_bp",
        "usd_per_day_3k",
        "nw_t",
        "nw_lag",
        "hit_rate_days",
        "sharpe_annual",
        "sharpe_gross_annual",
        "stress_mean_net_bp",
        "stress_usd_per_day",
        "stress_nw_t",
        "stress_sharpe_annual",
    )
    out = {key: pack.get(key) for key in keys}
    if full:
        out["concentration"] = pack.get("concentration")
        out["by_year"] = pack.get("by_year")
        out["stress_concentration"] = pack.get("stress_concentration")
    return out


def row_public(row: dict[str, Any], *, full: bool) -> dict[str, Any]:
    """One book, without the daily arrays used to build it."""
    out: dict[str, Any] = {
        "name": row["name"],
        "kind": row["kind"],
        "family": row["family"],
        "selected": row["selected"],
        "n_selected": row["n_selected"],
        "development": window_public(row["development"], full=full),
        "validation": window_public(row["validation"], full=full),
        "p_one_sided": row["p_one_sided"],
        "sr_per_day": row["sr_per_day"],
        "skew": row["skew"],
        "kurtosis_pearson": row["kurtosis_pearson"],
    }
    if "holm_p" in row:
        out["holm_p"] = row["holm_p"]
    return out


def quick_slice(net: np.ndarray, mask: np.ndarray) -> dict[str, Any]:
    """Mean, t and Sharpe of a daily net series on a mask. Flats stay in."""
    finite = np.asarray(net, dtype=np.float64)[mask]
    finite = finite[np.isfinite(finite)]
    t_stat = nw_t(finite) if finite.size else math.nan
    sharpe = annual_sharpe(finite) if finite.size else math.nan
    mean = float(finite.mean()) if finite.size else math.nan
    return {
        "n_days": int(finite.size),
        "mean_net_bp": _finite(mean),
        "usd_per_day_3k": None if not math.isfinite(mean) else mean * 1000.0 * DV01_K,
        "nw_t": _finite(t_stat),
        "sharpe_annual": _finite(sharpe),
    }


def _dsr(winner: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, float | int | None]:
    """Deflated Sharpe. Trial count is every searched book, including those with no Sharpe."""
    srs = [float(row["sr_per_day"]) for row in rows if row["sr_per_day"] is not None]
    variance = float(np.var(np.asarray(srs), ddof=1)) if len(srs) > 1 else math.nan
    sharpe = float(winner["sr_per_day"]) if winner["sr_per_day"] is not None else math.nan
    skew = float(winner["skew"]) if winner["skew"] is not None else math.nan
    kurt = float(winner["kurtosis_pearson"]) if winner["kurtosis_pearson"] is not None else math.nan
    return deflated_sharpe(
        sharpe, int(winner["development"]["n_days"]), len(rows), skew, kurt, sr_variance=variance
    )


def _contrasts(
    net: np.ndarray, flags: dict[str, np.ndarray], dev: np.ndarray, val: np.ndarray
) -> list[dict[str, Any]]:
    """Five pre-registered splits. Holm is across the five validation contrasts only."""
    named = (
        ("fomc_realised", flags["fomc"].astype(float)),
        ("release_0830", flags["release_0830"].astype(float)),
        ("month_end3", flags["month_end3"].astype(float)),
        ("monday", flags["monday"].astype(float)),
        ("rv_high", np.asarray(flags["rv_high"], dtype=float)),
    )
    rows: list[dict[str, Any]] = []
    for window, mask in (("development", dev), ("validation", val)):
        for name, flag in named:
            row = hac_contrast(net[mask], flag[mask])
            row["name"] = name
            row["window"] = window
            rows.append(row)
    validation = [row for row in rows if row["window"] == "validation"]
    raw = [
        float(row["p_two_sided"]) if row["p_two_sided"] is not None else math.nan
        for row in validation
    ]
    adjusted = holm_adjust(np.asarray(raw, dtype=np.float64))
    for row, value in zip(validation, adjusted, strict=True):
        row["holm_p"] = float(value)
    return rows


def _desk_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validation cells with positive desk-cost net, sorted by validation Sharpe."""
    kept: list[dict[str, Any]] = []
    for row in rows:
        val = row["validation"]
        mean = _num(val.get("mean_net_bp"))
        if mean is None or mean <= 0.0:
            continue
        kept.append(
            {
                "name": row["name"],
                "family": row["family"],
                "validation_mean_net_bp": val["mean_net_bp"],
                "validation_nw_t": val["nw_t"],
                "validation_sharpe": val["sharpe_annual"],
                "validation_usd_per_day": val["usd_per_day_3k"],
                "validation_stress_mean_net_bp": val["stress_mean_net_bp"],
                "validation_stress_sharpe": val["stress_sharpe_annual"],
                "trades_per_session": val["trades_per_session"],
                "development_mean_net_bp": row["development"]["mean_net_bp"],
                "development_sharpe": row["development"]["sharpe_annual"],
                "development_nw_t": row["development"]["nw_t"],
            }
        )
    kept.sort(key=lambda item: item["validation_sharpe"] or -1e9, reverse=True)
    return kept


def _write_results(  # noqa: PLR0917
    days: list[date],
    panels: dict[str, RootData],
    models: dict[str, DeskCost],
    dev: np.ndarray,
    val: np.ndarray,
    flags: dict[str, np.ndarray],
    prev: dict[str, np.ndarray],
    prev_med: dict[str, float],
    events: list[str],
    causal: dict[str, int | bool],
    family_runs: list[dict[str, Any]],
    search_runs: list[dict[str, Any]],
    h1: dict[str, Any],
    h2: dict[str, Any],
    winner: dict[str, Any] | None,
    by_spec: dict[str, dict[str, Any]],
) -> None:
    """Assemble the delivered file. No raw marks and no cost parameters."""
    _ = (models, prev, prev_med)
    base = spec()
    starts, _ends = bucket_clocks(60, 0)
    selection = [
        {
            "clock": hour_label(int(clock)),
            "sign": float(h1["signs"][j]),
            "development_mean_bp": _finite(float(h1["means"][j])),
            "development_nw_t": _finite(float(h1["tvals"][j])),
            "selected": bool(h1["signs"][j] != 0.0),
        }
        for j, clock in enumerate(starts)
    ]
    per_hour: list[dict[str, Any]] = []
    for j, sign in enumerate(h1["signs"]):
        if float(sign) == 0.0:
            continue
        frozen = np.zeros_like(h1["signs"])
        frozen[j] = sign
        one = execute(
            base,
            panels,
            models,
            days,
            dev,
            val,
            flags,
            prev,
            prev_med,
            detail=True,
            frozen_signs=frozen,
        )
        packed = row_public(one, full=True)
        packed["clock"] = hour_label(int(starts[j]))
        per_hour.append(packed)
    exact = execute(
        base,
        panels,
        models,
        days,
        dev,
        val,
        flags,
        prev,
        prev_med,
        detail=False,
        exact=True,
        frozen_signs=np.asarray(h1["signs"], dtype=float),
    )
    score = np.where(np.isfinite(h1["tvals"]), np.abs(h1["tvals"]), np.inf)
    null_at = int(np.argmin(score))
    null_signs = np.zeros_like(h1["signs"])
    null_signs[null_at] = np.sign(h1["means"][null_at])
    placebo_null = execute(
        base,
        panels,
        models,
        days,
        dev,
        val,
        flags,
        prev,
        prev_med,
        detail=False,
        frozen_signs=null_signs,
    )
    placebo_shift = execute(
        base,
        panels,
        models,
        days,
        dev,
        val,
        flags,
        prev,
        prev_med,
        detail=False,
        frozen_signs=np.roll(np.asarray(h1["signs"], dtype=float), 12),
    )
    net = np.asarray(h1["daily_net_bp"], dtype=np.float64)
    mdp2 = np.array([day <= MDP2_END for day in days])
    robustness = {
        "development_through_2015_11_19": quick_slice(net, dev & mdp2),
        "development_after_2015_11_19": quick_slice(net, dev & ~mdp2),
        "development_monday": quick_slice(net, dev & flags["monday"]),
        "development_not_monday": quick_slice(net, dev & ~flags["monday"]),
        "validation_monday": quick_slice(net, val & flags["monday"]),
    }
    census = []
    for clock in [*list(starts), 17 * 60]:
        exact_n = int(np.isfinite(panels["ZN"].open_px[:, int(clock)]).sum())
        mark_n = int(np.isfinite(marked(panels["ZN"], int(clock), exact=False)).sum())
        census.append({"clock": hour_label(int(clock)), "n_exact_open": exact_n, "n_mark": mark_n})
    _r_on, _move, _entry, hits = h2_parts(panels["ZN"], days, "ZN", 8 * 60 + 20, 15 * 60)
    cond = pd.read_parquet(seas2.study_dir() / "dataset_condition.parquet")
    bad_dates = set(pd.to_datetime(cond.loc[cond["condition"].ne("available"), "date"]).dt.date)
    quality = pd.read_csv(seas2.study_dir() / "quality.csv")
    quality_rows = [
        {
            "date_from": str(row.date_from),
            "date_to": str(row.date_to),
            "root": str(row.root),
            "action": str(row.action),
            "reason": str(row.reason),
        }
        for row in quality.itertuples(index=False)
    ]
    _session_days, session_info = eligible_sessions()
    overlap = [label for label in h1["selected"] if label.startswith(("11:", "14:"))]
    search_public = [row_public(row, full=False) for row in search_runs]
    family_public = [row_public(row, full=False) for row in family_runs]
    positive = _desk_rows(family_runs + search_runs)
    winner_public = None if winner is None else row_public(winner, full=True)
    if winner is not None:
        winner_public["specification"] = {
            "kind": by_spec[str(winner["name"])]["kind"],
            "roots": list(by_spec[str(winner["name"])]["roots"]),
            "width": by_spec[str(winner["name"])]["width"],
            "offset": by_spec[str(winner["name"])]["offset"],
            "threshold": by_spec[str(winner["name"])]["threshold"],
            "rule": by_spec[str(winner["name"])]["rule"],
            "day_filter": by_spec[str(winner["name"])]["day_filter"],
            "prev_mode": by_spec[str(winner["name"])]["prev_mode"],
            "sizing": by_spec[str(winner["name"])]["sizing"],
            "hurdle": by_spec[str(winner["name"])]["hurdle"],
            "merge": by_spec[str(winner["name"])]["merge"],
            "selected": winner["selected"],
        }
    payload: dict[str, Any] = {
        "signal": "SEAS-2",
        "researcher": "grok",
        "definitions": {
            "session": session_info["rule"],
            "contract": "front, or the second from the front's first notice day",
            "hour_mark": (
                "open of the clock minute, else the last close in the prior five "
                "minutes, never the halt"
            ),
            "hour_return": (
                "yield bp per unit long, price change over entry divided by the fixed duration"
            ),
            "h1": (
                "development |Newey-West t| >= 2, hold sign(mean) for that hour, "
                "every session, each hour is its own entry and exit"
            ),
            "h2": (
                "ZN, position minus sign of the previous session 15:00 mark to the "
                "08:19 close, held from the 08:20 mark to the 15:00 mark"
            ),
            "desk": "all-in desk model, two orders, USD 3k DV01, parameters not written here",
            "stress": (
                "one tick plus USD 2.50 per entry-and-exit, converted at that trade's "
                "own mark and the tick valid that day"
            ),
            "daily_net_bp": (
                "daily USD divided by 3000, which is yield bp when every order is USD 3k DV01"
            ),
            "sharpe": (
                "sqrt(252) * mean / sample sd of the daily series, flats included, "
                "missing days dropped"
            ),
            "holm": (
                "one-sided normal p on the 42 validation books; conditioners have "
                "their own two-sided Holm"
            ),
            "exploratory_rule": (
                "highest development annual Sharpe among books with at least 200 "
                "traded development sessions and 0.2 trades per session"
            ),
        },
        "sample": {
            **session_info,
            "n_development": int(dev.sum()),
            "n_validation": int(val.sum()),
            "development": [DEV_START.isoformat(), DEV_END.isoformat()],
            "validation": [VAL_START.isoformat(), VAL_END.isoformat()],
            "holdout": "absent from the extract",
        },
        "self_check": causal,
        "h1": {
            **row_public(h1, full=True),
            "hour_selection_development": selection,
            "per_hour": per_hour,
            "exact_minute": row_public(exact, full=False),
            "placebo_null_hour": {
                "clock": hour_label(int(starts[null_at])),
                **row_public(placebo_null, full=False),
            },
            "placebo_rotate_12": row_public(placebo_shift, full=False),
            "robustness": robustness,
            "holdout_overlap_hours": overlap,
            "kill": book_verdict("h1", h1["development"], h1["validation"], int(h1["n_selected"])),
        },
        "h2": {
            **row_public(h2, full=True),
            "n_previous_settle_found": hits,
            "kill": book_verdict("h2", h2["development"], h2["validation"], 1),
        },
        "family": family_public,
        "conditioners": _contrasts(net, flags, dev, val),
        "exploratory": {
            "n_variants_evaluated": len(search_runs),
            "ranking_rule": (
                "development annual Sharpe, gate 200 traded days and 0.2 trades per session"
            ),
            "best": winner_public,
            "deflated_sharpe": None if winner is None else _dsr(winner, search_runs),
            "deflated_sharpe_including_family_cells": None
            if winner is None
            else _dsr(winner, search_runs + family_runs),
            "variants": search_public,
        },
        "desk_view_positive_validation": positive,
        "n_validation_positive": len(positive),
        "data_notes": {
            "contracts": {
                root: {
                    "n_second": panels[root].n_second,
                    "n_missing": panels[root].n_missing,
                    "n_tick_miss": panels[root].n_tick_miss,
                    "n_rows": panels[root].n_rows,
                }
                for root in ROOTS
            },
            "zn_clock_coverage": census,
            "n_degraded_dates_in_sample": sum(day in bad_dates for day in days),
            "quality_rows": quality_rows,
            "bls_0830_events": events,
            "tn_from": TN_START.isoformat(),
            "vendor_gap": "2014-10-03 breaks the previous-session link",
            "vol_median_fixed_on_development": True,
        },
    }
    text = json.dumps(jsonable(payload), indent=1) + "\n"
    for banned in ("c1_bp", "c2_bp", "cost1", "cost2", "dv01_min", "dv01_max", "round_trip"):
        if banned in text:
            msg = f"delivered file contains {banned}"
            raise RuntimeError(msg)
    (OUT_DIR / "results.json").write_text(text)
    print("wrote", OUT_DIR / "results.json", "bytes", len(text))


def main() -> None:
    """Recompute SEAS-2 and write ``results.json`` next to this file."""
    assert_unit_fixture()
    days, panels, models, dev, val = prepare()
    for root in ROOTS:
        models[root].round_trip_bp(DV01_K)
    flags = load_flags(days)
    events = [str(item) for item in flags.pop("bls_events").tolist()]
    causal = assert_causal(panels["ZN"], dev, val)
    print("self_check", causal)
    session = {root: session_return(panels[root], root) for root in ROOTS}
    prev = {root: shift_prev(session[root], days) for root in ROOTS}
    prev_med = {root: float(np.nanmedian(np.abs(prev[root][dev]))) for root in ROOTS}
    vol = trailing_std(session["ZN"])
    vol_med = float(np.nanmedian(vol[dev]))
    rv = np.full(len(days), np.nan)
    known_vol = np.isfinite(vol)
    rv[known_vol] = (vol[known_vol] > vol_med).astype(float)
    flags["rv_high"] = rv
    family = family_specs()
    search = exploratory_specs()
    names = [row["name"] for row in family + search]
    if len(names) != len(set(names)):
        msg = "two books share a name"
        raise RuntimeError(msg)
    if set(row["name"] for row in family) & set(row["name"] for row in search):
        msg = "an exploratory book copies a family cell"
        raise RuntimeError(msg)
    h1_name = spec()["name"]
    h2_name = spec(kind="h2")["name"]
    detailed = {h1_name, h2_name}
    runs: list[dict[str, Any]] = []
    for row in family + search:
        runs.append(
            execute(
                row,
                panels,
                models,
                days,
                dev,
                val,
                flags,
                prev,
                prev_med,
                detail=row["name"] in detailed,
                loo=row["name"] in detailed,
            )
        )
    family_runs = [row for row in runs if row["family"]]
    search_runs = [row for row in runs if not row["family"]]
    adjusted = holm_adjust(np.array([float(row["p_one_sided"]) for row in family_runs]))
    for row, value in zip(family_runs, adjusted, strict=True):
        row["holm_p"] = float(value)
    h1 = next(row for row in family_runs if row["name"] == h1_name)
    h2 = next(row for row in family_runs if row["name"] == h2_name)
    best = choose_best(search_runs)
    by_spec = {row["name"]: row for row in search}
    winner = (
        None
        if best is None
        else execute(
            by_spec[str(best["name"])],
            panels,
            models,
            days,
            dev,
            val,
            flags,
            prev,
            prev_med,
            detail=True,
            loo=True,
        )
    )
    _write_results(
        days,
        panels,
        models,
        dev,
        val,
        flags,
        prev,
        prev_med,
        events,
        causal,
        family_runs,
        search_runs,
        h1,
        h2,
        winner,
        by_spec,
    )
    print("H1", h1["selected"], h1["development"]["mean_net_bp"], h1["validation"]["mean_net_bp"])
    print(
        "H2",
        h2["development"]["mean_net_bp"],
        h2["development"]["nw_t"],
        h2["validation"]["mean_net_bp"],
    )
    print("best", None if winner is None else winner["name"])


if __name__ == "__main__":
    main()
