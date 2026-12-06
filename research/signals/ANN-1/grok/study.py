"""ANN-1 round 1: the announcement-day premium in ZN, pre-registration as written.

H1 is long the release day's front contract from the previous CME session's 15:00 mark
(close of the 14:59 New York bar) to the release day's 15:00 mark. Yield bp use the
TSM-1 identity ``(P_exit / P_entry - 1) * 1e4 / D``. The holdout is not read.

Values at a decision use the published calendars and the existence of marks, not later
prices. A return uses the entry mark and the exit mark of one contract only.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from scipy import stats

from ustalpha.eval.desk_cost import load as load_desk_cost
from ustalpha.studies import ann1

RUN_ID = "grok-r1-20261206"
COST_ID = "desk-v1"
STRESS_ID = "tick-v1"
DECISION_DV01_USD = 3000.0
DV01_K = 3.0
FEE_USD = 2.50
NY = "America/New_York"
# CME face is USD 100,000; one point is one percent of face, so USD 1,000 per point.
# The extract's contract_multiplier is the int32 missing sentinel and is not used.
# https://www.cmegroup.com/markets/interest-rates/us-treasury/10-year-us-treasury-note.contractSpecs.html
POINT_VALUE_USD = {"ZN": 1000.0, "ZF": 1000.0, "ZB": 1000.0}
DURATION = {"ZN": 6.3, "ZF": 4.1, "ZB": 13.5}
H1_SERIES = frozenset({"empsit", "cpi", "ppi"})
ALL_RELEASE_SERIES = frozenset({"empsit", "cpi", "ppi", "eci", "ximpim"})
ROOTS = ("ZN", "ZF", "ZB")
DEV_START, DEV_END = date(2010, 6, 7), date(2018, 12, 31)
VAL_START, VAL_END = date(2019, 1, 1), date(2023, 12, 31)
HOLDOUT_START = date(2024, 1, 1)
# FOMC-1 trading day, via EOM-1 amendment 1: last own-date bar starts at or after 13:00.
MIN_LAST_MINUTE = 13 * 60
MARK_MINUTE = 14 * 60 + 59
OPEN_MINUTE = 8 * 60 + 29
FALLBACK_LO = 14 * 60
# One tick of a front outright, converted at a price inside the extract's point range,
# is a fraction of a yield bp. Outside this band the point value, tick or duration is wrong.
STRESS_BP_BAND = (0.02, 2.0)
# On the ZN, ZF and ZB tick grids, and inside the stress band at each root's duration.
# Used only to show that membership does not depend on the price level.
CORRUPT_PRICE = 120.0
EWMA_EULER = 0.5772156649015329
WINDOWS = {"development": (DEV_START, DEV_END), "validation": (VAL_START, VAL_END)}
CANDIDATES = (
    "ANN-1/H1/base",
    "ANN-1/S1/nfp",
    "ANN-1/S2/cpi",
    "ANN-1/S3/zf",
    "ANN-1/S4/zb",
    "ANN-1/S5/noexcl",
    "ANN-1/S6/prerelease",
    "ANN-1/B/nonrelease",
)
N_SECONDARY = 6
NW_REFERENCE_T = 0.39035755
NW_REFERENCE_LAG = 4
WELCH_REFERENCE_T = 2.982405

type ExitClock = Literal["1500", "0829"]
type MarkKey = tuple[date, int, str]


@dataclass(frozen=True, slots=True, kw_only=True)
class ClockMark:
    """One clock price. ``bar_ts`` is the minute-start UTC timestamp of the bar used."""

    price: float
    bar_ts: pd.Timestamp


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One long hold. Prices stay out of this record; only yield-bp results are kept."""

    release_date: date
    entry_session: date
    series: tuple[str, ...]
    gross_bp: float
    net_bp: float
    stress_net_bp: float
    position: int
    window: str
    used_fallback: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Drop:
    """A calendar day that was not excluded and could not be priced. Nothing is silent."""

    release_date: date
    entry_session: date | None
    series: tuple[str, ...]
    reason: str
    window: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Exclusion:
    """A day removed by the pre-registered FOMC or month-end rule."""

    release_date: date
    series: tuple[str, ...]
    reasons: tuple[str, ...]
    window: str


@dataclass(frozen=True, slots=True, kw_only=True)
class RootBook:
    """Front contracts and clock marks of one root. Keys are session, id and symbol."""

    root: str
    front: dict[date, tuple[int, str]]
    exact_1500: dict[MarkKey, ClockMark]
    fallback_1500: dict[MarkKey, ClockMark]
    at_0829: dict[MarkKey, ClockMark]
    duplicate_1459: int
    duplicate_0829: int


@dataclass(frozen=True, slots=True, kw_only=True)
class SpecResult:
    """Traded, excluded and dropped days of one candidate. The three sets partition its calendar."""

    candidate_id: str
    trades: tuple[Trade, ...]
    exclusions: tuple[Exclusion, ...]
    drops: tuple[Drop, ...]


def _assert_reference_stats() -> None:
    """Lock the Newey-West and Welch implementations to a fixed known answer."""
    sample = np.random.default_rng(0).normal(size=180)
    got, lag = nw_t(sample)
    if lag != NW_REFERENCE_LAG or got is None or abs(got - NW_REFERENCE_T) > 1e-6:
        msg = f"Newey-West reference failed: lag={lag} t={got}"
        raise AssertionError(msg)
    left = np.array([1.0, 2.0, 3.0, 4.0])
    right = np.array([0.0, 0.0, 1.0])
    welch = welch_t(left, right)
    if welch["t"] is None or abs(welch["t"] - WELCH_REFERENCE_T) > 1e-4:
        msg = f"Welch reference failed: {welch['t']}"
        raise AssertionError(msg)


def nw_t(values: np.ndarray | list[float]) -> tuple[float | None, int | None]:
    """Newey-West t of the mean. Lag is max(floor(4 (T/100)^(2/9)), 2), Bartlett weights.

    The variance uses the 1/T normalisation and matches statsmodels HAC at the same lag
    with ``use_correction=False``. Returns ``(None, None)`` when T < 2 or the long-run
    variance is not positive. The lag is capped at T - 1, which does not bind at the
    sample sizes of this study.
    """
    v = np.asarray(values, dtype=float)
    n = int(v.size)
    if n < 2 or not bool(np.isfinite(v).all()):
        return None, None
    lag = max(math.floor(4.0 * (n / 100.0) ** (2.0 / 9.0)), 2)
    lag = min(lag, n - 1)
    demeaned = v - float(v.mean())
    variance = float(demeaned @ demeaned) / n
    for k in range(1, lag + 1):
        weight = 1.0 - k / (lag + 1.0)
        variance += 2.0 * weight * float(demeaned[k:] @ demeaned[:-k]) / n
    if variance <= 1e-18:
        return None, lag
    return float(v.mean() / math.sqrt(variance / n)), lag


def sharpe_annual(daily: np.ndarray) -> float | None:
    """Annualised Sharpe of a daily P&L series, sqrt(252), sample standard deviation."""
    if int(daily.size) < 2:
        return None
    scale = float(daily.std(ddof=1))
    if not scale > 0.0:
        return None
    return float(daily.mean() / scale * math.sqrt(252.0))


def one_sided_p(t_stat: float | None) -> float | None:
    """One-sided normal p-value for a positive mean, from a Newey-West t."""
    if t_stat is None or not math.isfinite(t_stat):
        return None
    return float(stats.norm.sf(t_stat))


def holm(p_values: list[float]) -> list[float]:
    """Holm step-down adjusted p-values, returned in input order."""
    order = np.argsort(np.asarray(p_values, dtype=float))
    adjusted = np.empty(len(p_values))
    running = 0.0
    trials = len(p_values)
    for rank, index in enumerate(order):
        running = max(running, min(1.0, (trials - rank) * p_values[int(index)]))
        adjusted[int(index)] = running
    return [float(v) for v in adjusted]


def welch_t(left: np.ndarray, right: np.ndarray) -> dict[str, float | int | None]:
    """Welch t of mean(left) - mean(right). Two-sided p. Not a Newey-West test."""
    n_left, n_right = int(left.size), int(right.size)
    if n_left < 2 or n_right < 2:
        return {"difference_bp": None, "t": None, "p_two_sided": None,
                "n_left": n_left, "n_right": n_right}  # fmt: skip
    if not (float(left.std(ddof=1)) > 0.0 and float(right.std(ddof=1)) > 0.0):
        return {"difference_bp": float(left.mean() - right.mean()), "t": None, "p_two_sided": None,
                "n_left": n_left, "n_right": n_right}  # fmt: skip
    result = stats.ttest_ind(left, right, equal_var=False, alternative="two-sided")
    return {
        "difference_bp": float(left.mean() - right.mean()),
        "t": float(result.statistic),
        "p_two_sided": float(result.pvalue),
        "n_left": n_left,
        "n_right": n_right,
    }


def yield_bp(entry: float, exit_price: float, duration: float) -> float:
    """Single-contract yield-bp P&L. Positive when the futures price rises."""
    return (exit_price / entry - 1.0) * 10_000.0 / duration


def stress_cost_bp(entry: float, tick: float, point_value: float, duration: float) -> float:
    """One tick plus USD 2.50 per contract, one round trip, in yield bp at the entry price.

    The per-contract fee converts at the contract's own DV01, so the yield-bp cost does
    not depend on the order's DV01. The tick is the contract's tick on the entry date.
    """
    price_bps = 10_000.0 * (tick + FEE_USD / point_value) / entry
    return price_bps / duration


def on_tick_grid(price: float, tick: float) -> bool:
    """True when ``price`` is a whole number of ticks, within float noise."""
    units = price / tick
    return abs(units - round(units)) < 1e-4


def window_of(day: date) -> str | None:
    """Development or validation by the release (or session) date. Holdout is out of sample."""
    for name, (start, end) in WINDOWS.items():
        if start <= day <= end:
            return name
    return None


def to_date(value: object) -> date:
    """Calendar date of a label. A zoned timestamp keeps its own civil date.

    Session dates and release dates are labels, not instants, so this does not
    convert them to New York. ``datetime`` is checked before ``date`` because a
    timestamp is a date subclass; ``Timestamp.date()`` is the civil date in its
    own zone, and a UTC midnight stays on that calendar day.
    """
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    stamp = pd.Timestamp(value)
    return stamp.date()


def repo_root() -> Path:
    """Repository root, four levels above this file. Not written into any output."""
    return Path(__file__).resolve().parents[4]


def load_session_calendar() -> tuple[list[date], dict[date, int], set[date]]:
    """CME sessions, the New York minute of the last bar, and the eligible trading days.

    Eligible means the last bar on the session's own date starts at or after 13:00.
    A Globex half-session that stops at 12:59 is a CME session and is not eligible.
    """
    raw = ann1.sessions()
    days = [to_date(v) for v in raw["session_date"].tolist()]
    if len(days) != len(set(days)):
        msg = "duplicate CME session dates"
        raise AssertionError(msg)
    last = pd.to_datetime(raw["last_bar_ny"])
    minute = (last.dt.hour * 60 + last.dt.minute).to_numpy()
    last_minute = {day: int(value) for day, value in zip(days, minute, strict=True)}
    eligible = {day for day, value in last_minute.items() if value >= MIN_LAST_MINUTE}
    order = sorted(days)
    if order[0] > DEV_START or order[-1] >= HOLDOUT_START:
        msg = "session calendar does not match the pre-registered extract span"
        raise AssertionError(msg)
    return order, last_minute, eligible


def _close_conflicts(frame: pd.DataFrame) -> int:
    """Contract-sessions whose clock minute has two different closes."""
    if frame.empty:
        return 0
    varied = frame.groupby(["session_date", "instrument_id", "symbol"], observed=True)[
        "close"
    ].nunique()
    return int((varied > 1).sum())


def _marks_from(frame: pd.DataFrame, *, prefer_minute: int | None) -> dict[MarkKey, ClockMark]:
    """Last bar of each contract-session in ``frame``. Optionally prefer one minute."""
    if frame.empty:
        return {}
    work = frame
    if prefer_minute is not None:
        work = frame.loc[frame["minute"].eq(prefer_minute)]
        if work.empty:
            return {}
    ordered = work.sort_values(["session_date", "instrument_id", "symbol", "minute", "ts"])
    last = ordered.drop_duplicates(["session_date", "instrument_id", "symbol"], keep="last")
    out: dict[MarkKey, ClockMark] = {}
    for row in last.itertuples(index=False):
        key = (to_date(row.session_date), int(row.instrument_id), str(row.symbol))
        out[key] = ClockMark(price=float(row.close), bar_ts=pd.Timestamp(row.ts))
    return out


def _clock_frame(bars: pd.DataFrame) -> pd.DataFrame:
    """Same-calendar-day bars with a New York minute-of-day column. No prices are dropped."""
    ny = bars["ts"].dt.tz_convert(NY)
    minute = ny.dt.hour * 60 + ny.dt.minute
    session = pd.to_datetime(bars["session_date"]).dt.date
    same_day = ny.dt.date.eq(session)
    kept = bars.loc[same_day, ["ts", "session_date", "instrument_id", "symbol", "close"]].copy()
    return kept.assign(minute=minute.loc[same_day].to_numpy())


def load_root(root: str) -> RootBook:
    """Front map and 15:00 / 08:29 marks for ``root``. The 15:00 mark prefers 14:59.

    The fallback is the last bar in the 14:00-14:59 window of the same session and
    contract, and only when the 14:59 bar is absent (TSM-1 section 1). A half-session
    that stops at 13:00 has neither and has no mark.
    """
    bars = ann1.bars_1m(root)
    session_days = pd.to_datetime(bars["session_date"]).dt.date
    if any(day >= HOLDOUT_START for day in session_days):
        msg = f"{root} bars include the holdout; refusing to price it"
        raise AssertionError(msg)
    front_rows = bars.loc[
        bars["is_front"].eq(True), ["session_date", "instrument_id", "symbol"]
    ].drop_duplicates()
    sizes = front_rows.groupby("session_date", observed=True).size()
    if not sizes.empty and int(sizes.max()) != 1:
        msg = f"{root} has a session with more than one front contract"
        raise AssertionError(msg)
    front = {
        to_date(row.session_date): (int(row.instrument_id), str(row.symbol))
        for row in front_rows.itertuples(index=False)
    }
    clock = _clock_frame(bars)
    conflict_1500 = _close_conflicts(clock.loc[clock["minute"].eq(MARK_MINUTE)])
    conflict_0829 = _close_conflicts(clock.loc[clock["minute"].eq(OPEN_MINUTE)])
    if conflict_1500 or conflict_0829:
        msg = (
            f"{root} has two closes at one clock minute "
            f"(14:59={conflict_1500}, 08:29={conflict_0829})"
        )
        raise AssertionError(msg)
    exact = _marks_from(clock, prefer_minute=MARK_MINUTE)
    afternoon = clock.loc[clock["minute"].ge(FALLBACK_LO) & clock["minute"].le(MARK_MINUTE)]
    fallback_all = _marks_from(afternoon, prefer_minute=None)
    fallback = {key: mark for key, mark in fallback_all.items() if key not in exact}
    at_0829 = _marks_from(clock, prefer_minute=OPEN_MINUTE)
    duplicate_1459 = int(clock["minute"].eq(MARK_MINUTE).sum()) - len(exact)
    duplicate_0829 = int(clock["minute"].eq(OPEN_MINUTE).sum()) - len(at_0829)
    if root == "ZN":
        _assert_mark_ignores_other_bars(clock, exact, at_0829)
    return RootBook(
        root=root,
        front=front,
        exact_1500=exact,
        fallback_1500=fallback,
        at_0829=at_0829,
        duplicate_1459=duplicate_1459,
        duplicate_0829=duplicate_0829,
    )


def _assert_mark_ignores_other_bars(
    clock: pd.DataFrame,
    exact: dict[MarkKey, ClockMark],
    at_0829: dict[MarkKey, ClockMark],
) -> None:
    """Replacing every non-clock close leaves the 14:59 and 08:29 marks unchanged."""
    mutated = clock.copy()
    other = mutated["minute"].ne(MARK_MINUTE) & mutated["minute"].ne(OPEN_MINUTE)
    mutated.loc[other, "close"] = -1.0
    rebuilt_exact = _marks_from(mutated, prefer_minute=MARK_MINUTE)
    rebuilt_open = _marks_from(mutated, prefer_minute=OPEN_MINUTE)
    if rebuilt_exact.keys() != exact.keys() or rebuilt_open.keys() != at_0829.keys():
        msg = "clock-mark keys changed when non-clock bars were corrupted"
        raise AssertionError(msg)
    for key, mark in exact.items():
        if rebuilt_exact[key].price != mark.price:
            msg = "14:59 mark changed when other bars were corrupted"
            raise AssertionError(msg)
    for key, mark in at_0829.items():
        if rebuilt_open[key].price != mark.price:
            msg = "08:29 mark changed when other bars were corrupted"
            raise AssertionError(msg)


def _as_utc(value: object) -> pd.Timestamp:
    """Definition timestamp as UTC. Naive values in this extract are stored UTC."""
    stamp = pd.Timestamp(value)
    if stamp.tzinfo is None:
        return stamp.tz_localize("UTC")
    return stamp.tz_convert("UTC")


def load_tick_table() -> dict[tuple[int, str], tuple[pd.Timestamp, pd.Timestamp, float]]:
    """One tick per (instrument id, symbol), with the definition window it was seen in.

    Outright fronts are instrument class F. Ids and symbols are both part of the key
    because both are reused. ``first_seen`` and ``last_seen`` are UTC; this extract
    stores them naive, so a naive value is localized to UTC and not shifted.
    """
    path = ann1.study_dir() / "instruments.parquet"
    columns = [
        "instrument_id",
        "raw_symbol",
        "root",
        "instrument_class",
        "min_price_increment",
        "first_seen",
        "last_seen",
    ]
    raw = pd.read_parquet(path, columns=columns)
    kept = raw.loc[raw["root"].isin(ROOTS) & raw["instrument_class"].eq("F")]
    table: dict[tuple[int, str], tuple[pd.Timestamp, pd.Timestamp, float]] = {}
    for row in kept.itertuples(index=False):
        key = (int(row.instrument_id), str(row.raw_symbol))
        if key in table:
            msg = f"duplicate instrument definition for id {key[0]}"
            raise AssertionError(msg)
        table[key] = (
            _as_utc(row.first_seen),
            _as_utc(row.last_seen),
            float(row.min_price_increment),
        )
    return table


def _tick_pair(
    table: dict[tuple[int, str], tuple[pd.Timestamp, pd.Timestamp, float]],
    instrument: tuple[int, str],
    entry_session: date,
    release: date,
) -> tuple[float, str]:
    """Tick on the entry date and the release date. The one definition must agree."""
    tick_entry, status_entry = tick_on(table, instrument[0], instrument[1], entry_session)
    tick_exit, status_exit = tick_on(table, instrument[0], instrument[1], release)
    if tick_entry != tick_exit:
        msg = f"tick changed inside the hold ending {release.isoformat()}"
        raise AssertionError(msg)
    if status_entry == "strict" and status_exit == "strict":
        return tick_entry, "strict"
    return tick_entry, "outside_window"


def tick_on(
    table: dict[tuple[int, str], tuple[pd.Timestamp, pd.Timestamp, float]],
    instrument_id: int,
    symbol: str,
    day: date,
) -> tuple[float, str]:
    """Tick of this contract on ``day``. Strict window first; one row outside it is flagged."""
    row = table.get((instrument_id, symbol))
    if row is None:
        msg = f"no future definition for an outright used on {day.isoformat()}"
        raise AssertionError(msg)
    first, last, tick = row
    start = pd.Timestamp(day, tz="UTC")
    end = start + pd.Timedelta(days=1)
    if first < end and last >= start:
        return tick, "strict"
    return tick, "outside_window"


def mark_1500(
    book: RootBook, session: date, instrument: tuple[int, str]
) -> tuple[ClockMark | None, bool]:
    """15:00 mark of one contract on one session, and whether the 14:00 fallback was used."""
    key: MarkKey = (session, instrument[0], instrument[1])
    found = book.exact_1500.get(key)
    if found is not None:
        return found, False
    fallback = book.fallback_1500.get(key)
    if fallback is None:
        return None, False
    return fallback, True


def load_series_by_day() -> dict[date, tuple[str, ...]]:
    """BLS calendar grouped by release date. A day with two releases keeps every code."""
    events = ann1.events()
    times = {str(v).strip() for v in events["time_et"].tolist()}
    if times != {"08:30"}:
        msg = f"release clock is not 08:30: {sorted(times)}"
        raise AssertionError(msg)
    codes = {str(v) for v in events["event"].tolist()}
    if not codes <= ALL_RELEASE_SERIES or not codes >= H1_SERIES:
        msg = f"unexpected release codes: {sorted(codes)}"
        raise AssertionError(msg)
    events = events.assign(day=[to_date(v) for v in events["date"].tolist()])
    grouped: dict[date, set[str]] = {}
    for row in events.itertuples(index=False):
        grouped.setdefault(row.day, set()).add(str(row.event))
    return {day: tuple(sorted(codes)) for day, codes in grouped.items()}


def load_fomc() -> tuple[set[date], set[date], list[dict[str, str]]]:
    """Scheduled-statement dates, every statement date, and the unscheduled rows.

    Exclusions use the file's ``date`` column. Meeting labels that name a different
    day are recorded and do not move the date.
    """
    frame = pd.read_csv(repo_root() / "configs" / "calendars" / "fomc_dates.csv")
    kinds = set(frame["kind"].astype(str))
    known = {"statement", "minutes", "unscheduled_statement"}
    if not kinds <= known:
        msg = f"unexpected FOMC kinds: {sorted(kinds - known)}"
        raise AssertionError(msg)
    frame["day"] = [to_date(v) for v in frame["date"].tolist()]
    scheduled = set(frame.loc[frame["kind"].eq("statement"), "day"].tolist())
    unscheduled_rows = frame.loc[frame["kind"].eq("unscheduled_statement")]
    unscheduled = set(unscheduled_rows["day"].tolist())
    listed = [
        {"date": day.isoformat(), "meeting": str(meeting)}
        for day, meeting in zip(
            unscheduled_rows["day"].tolist(),
            unscheduled_rows["meeting"].astype(str).tolist(),
            strict=True,
        )
    ]
    return scheduled, scheduled | unscheduled, listed


def fomc_hold_days(eligible: list[date], scheduled: set[date]) -> tuple[set[date], list[str]]:
    """Sessions from T-2 through T+1 of each scheduled statement, on the eligible calendar.

    T is the statement date when that date is an eligible session. A statement that is
    not eligible uses the second eligible session strictly before it through the first
    eligible session strictly after it. Truncated edges of the extract are listed.
    """
    index = {day: i for i, day in enumerate(eligible)}
    hold: set[date] = set()
    notes: list[str] = []
    margin = timedelta(days=10)
    first, last = eligible[0], eligible[-1]
    for statement in sorted(scheduled):
        # A window is at most two sessions before the statement. Statements further
        # than ten calendar days outside the extract cannot mark an in-sample day.
        if statement < first - margin or statement > last + margin:
            continue
        if statement in index:
            i = index[statement]
            lo = i - 2
            hi = i + 1
            if lo < 0 or hi >= len(eligible):
                notes.append(f"truncated window around {statement.isoformat()}")
            for j in range(max(0, lo), min(len(eligible) - 1, hi) + 1):
                hold.add(eligible[j])
            continue
        before = [day for day in eligible if day < statement]
        after = [day for day in eligible if day > statement]
        if not before:
            notes.append(f"no eligible session before {statement.isoformat()}")
            continue
        start = before[-2] if len(before) >= 2 else before[0]
        end = after[0] if after else before[-1]
        notes.append(f"statement {statement.isoformat()} is not an eligible session")
        hold.update(day for day in eligible if start <= day <= end)
    return hold, notes


def month_end_days(eligible: list[date]) -> set[date]:
    """Last three eligible sessions of each calendar month. EOM-1's hold ends on the last."""
    by_month: dict[tuple[int, int], list[date]] = {}
    for day in eligible:
        by_month.setdefault((day.year, day.month), []).append(day)
    out: set[date] = set()
    for days in by_month.values():
        out.update(days[-3:])
    return out


def exclusion_reasons(
    day: date,
    *,
    statement_days: set[date],
    fomc_hold: set[date],
    month_end: set[date],
) -> tuple[str, ...]:
    """Rule 3 reasons for ``day``. Empty when the day is tradable on the calendar."""
    reasons: list[str] = []
    if day in statement_days:
        reasons.append("fomc_statement")
    if day in fomc_hold:
        reasons.append("fomc_window")
    if day in month_end:
        reasons.append("month_end")
    return tuple(reasons)


def _price_hold(
    *,
    release: date,
    entry_session: date,
    instrument: tuple[int, str],
    book: RootBook,
    exit_clock: ExitClock,
    ticks: dict[tuple[int, str], tuple[pd.Timestamp, pd.Timestamp, float]],
    desk_rt: float,
) -> tuple[Trade, str] | str:
    """Price one hold, or return a drop reason. The trade carries no raw price."""
    entry, entry_fallback = mark_1500(book, entry_session, instrument)
    if entry is None:
        return "no_entry_mark"
    if exit_clock == "1500":
        exit_mark, exit_fallback = mark_1500(book, release, instrument)
        if exit_mark is None:
            return "no_exit_mark"
    else:
        exit_mark = book.at_0829.get((release, instrument[0], instrument[1]))
        exit_fallback = False
        if exit_mark is None:
            return "no_0829_mark"
    if not (entry.price > 0.0 and exit_mark.price > 0.0):
        msg = f"non-positive mark on {release.isoformat()}"
        raise AssertionError(msg)
    if entry.bar_ts >= exit_mark.bar_ts:
        msg = f"exit mark is not after the entry mark on {release.isoformat()}"
        raise AssertionError(msg)
    tick, tick_status = _tick_pair(ticks, instrument, entry_session, release)
    if not (on_tick_grid(entry.price, tick) and on_tick_grid(exit_mark.price, tick)):
        msg = f"mark off the tick grid on {release.isoformat()}"
        raise AssertionError(msg)
    duration = DURATION[book.root]
    gross = yield_bp(entry.price, exit_mark.price, duration)
    stress = stress_cost_bp(entry.price, tick, POINT_VALUE_USD[book.root], duration)
    if not (STRESS_BP_BAND[0] < stress < STRESS_BP_BAND[1]):
        msg = f"stress bp {stress:.4f} outside the unit band on {release.isoformat()}"
        raise AssertionError(msg)
    trade = Trade(
        release_date=release,
        entry_session=entry_session,
        series=(),
        gross_bp=gross,
        net_bp=gross - desk_rt,
        stress_net_bp=gross - stress,
        position=1,
        window=window_of(release) or "",
        used_fallback=entry_fallback or exit_fallback,
    )
    return trade, tick_status


def classify_release(
    release: date,
    series: tuple[str, ...],
    *,
    book: RootBook,
    previous: dict[date, date],
    sessions: set[date],
    reasons: tuple[str, ...],
    apply_exclusions: bool,
    exit_clock: ExitClock,
    ticks: dict[tuple[int, str], tuple[pd.Timestamp, pd.Timestamp, float]],
    desk_rt: float,
) -> tuple[Trade | Exclusion | Drop, str | None]:
    """One release day: exclusion, a listed drop, or a trade. Tick status is the second item."""
    window = window_of(release)
    if window is None:
        msg = f"release {release.isoformat()} is outside development and validation"
        raise AssertionError(msg)
    if apply_exclusions and reasons:
        return Exclusion(release_date=release, series=series, reasons=reasons, window=window), None
    if release not in sessions:
        return Drop(
            release_date=release, entry_session=None, series=series,
            reason="no_session", window=window,
        ), None  # fmt: skip
    instrument = book.front.get(release)
    if instrument is None:
        return Drop(
            release_date=release, entry_session=previous.get(release), series=series,
            reason="no_front", window=window,
        ), None  # fmt: skip
    entry_session = previous.get(release)
    if entry_session is None:
        return Drop(
            release_date=release, entry_session=None, series=series,
            reason="no_previous_session", window=window,
        ), None  # fmt: skip
    priced = _price_hold(
        release=release,
        entry_session=entry_session,
        instrument=instrument,
        book=book,
        exit_clock=exit_clock,
        ticks=ticks,
        desk_rt=desk_rt,
    )
    if isinstance(priced, str):
        return Drop(
            release_date=release, entry_session=entry_session, series=series,
            reason=priced, window=window,
        ), None  # fmt: skip
    trade, tick_status = priced
    return (
        Trade(
            release_date=trade.release_date,
            entry_session=trade.entry_session,
            series=series,
            gross_bp=trade.gross_bp,
            net_bp=trade.net_bp,
            stress_net_bp=trade.stress_net_bp,
            position=1,
            window=window,
            used_fallback=trade.used_fallback,
        ),
        tick_status,
    )


def run_releases(
    candidate_id: str,
    days: list[date],
    series_of: dict[date, tuple[str, ...]],
    *,
    book: RootBook,
    previous: dict[date, date],
    sessions: set[date],
    reason_of: dict[date, tuple[str, ...]],
    apply_exclusions: bool,
    exit_clock: ExitClock,
    ticks: dict[tuple[int, str], tuple[pd.Timestamp, pd.Timestamp, float]],
    desk_rt: float,
) -> tuple[SpecResult, dict[str, int]]:
    """Classify every day in ``days``. The tick-status counts are for the data note."""
    trades: list[Trade] = []
    exclusions: list[Exclusion] = []
    drops: list[Drop] = []
    tick_counts = {"strict": 0, "outside_window": 0}
    for release in days:
        item, tick_status = classify_release(
            release,
            series_of[release],
            book=book,
            previous=previous,
            sessions=sessions,
            reasons=reason_of.get(release, ()),
            apply_exclusions=apply_exclusions,
            exit_clock=exit_clock,
            ticks=ticks,
            desk_rt=desk_rt,
        )
        if isinstance(item, Trade):
            trades.append(item)
            if tick_status is not None:
                tick_counts[tick_status] += 1
        elif isinstance(item, Exclusion):
            exclusions.append(item)
        else:
            drops.append(item)
    result = SpecResult(
        candidate_id=candidate_id,
        trades=tuple(sorted(trades, key=lambda t: t.release_date)),
        exclusions=tuple(sorted(exclusions, key=lambda t: t.release_date)),
        drops=tuple(sorted(drops, key=lambda t: t.release_date)),
    )
    _assert_partition(days, result)
    return result, tick_counts


def _assert_partition(days: list[date], result: SpecResult) -> None:
    """Calendar days equal traded plus excluded plus listed drops, with no overlap."""
    traded = {t.release_date for t in result.trades}
    excluded = {t.release_date for t in result.exclusions}
    dropped = {t.release_date for t in result.drops}
    if traded & excluded or traded & dropped or excluded & dropped:
        msg = f"{result.candidate_id} partitions overlap"
        raise AssertionError(msg)
    if traded | excluded | dropped != set(days):
        msg = f"{result.candidate_id} dropped a calendar day silently"
        raise AssertionError(msg)


def run_benchmark(
    sessions: list[date],
    *,
    book: RootBook,
    previous: dict[date, date],
    session_set: set[date],
    release_any: set[date],
    reason_of: dict[date, tuple[str, ...]],
    ticks: dict[tuple[int, str], tuple[pd.Timestamp, pd.Timestamp, float]],
    desk_rt: float,
) -> SpecResult:
    """15:00-to-15:00 long ZN on sessions that are not a five-series release and not rule 3."""
    trades: list[Trade] = []
    exclusions: list[Exclusion] = []
    drops: list[Drop] = []
    classified: list[date] = []
    for session in sessions:
        if session in release_any:
            continue
        reasons = reason_of.get(session, ())
        if reasons:
            exclusions.append(
                Exclusion(
                    release_date=session,
                    series=(),
                    reasons=reasons,
                    window=window_of(session) or "",
                )
            )
            classified.append(session)
            continue
        classified.append(session)
        item, _status = classify_release(
            session,
            (),
            book=book,
            previous=previous,
            sessions=session_set,
            reasons=(),
            apply_exclusions=False,
            exit_clock="1500",
            ticks=ticks,
            desk_rt=desk_rt,
        )
        if isinstance(item, Trade):
            trades.append(item)
        elif isinstance(item, Drop):
            drops.append(item)
        else:
            msg = "benchmark produced an exclusion after the exclusion screen"
            raise AssertionError(msg)
    result = SpecResult(
        candidate_id="ANN-1/B/nonrelease",
        trades=tuple(sorted(trades, key=lambda t: t.release_date)),
        exclusions=tuple(exclusions),
        drops=tuple(drops),
    )
    _assert_partition(classified, result)
    return result


def daily_pnl(trades: tuple[Trade, ...] | list[Trade], sessions: list[date]) -> np.ndarray:
    """Desk-net yield bp on event sessions and zero on every other session in the window."""
    index = {day: i for i, day in enumerate(sessions)}
    out = np.zeros(len(sessions), dtype=float)
    seen: set[date] = set()
    for trade in trades:
        if trade.release_date in seen:
            msg = f"two trades booked on {trade.release_date.isoformat()}"
            raise AssertionError(msg)
        seen.add(trade.release_date)
        slot = index.get(trade.release_date)
        if slot is None:
            msg = f"trade {trade.release_date.isoformat()} is outside its window calendar"
            raise AssertionError(msg)
        out[slot] = trade.net_bp
    return out


def _mean(values: np.ndarray) -> float | None:
    """Sample mean, or None when empty."""
    if int(values.size) == 0:
        return None
    return float(values.mean())


def _hit_rate(values: np.ndarray) -> float | None:
    """Share of observations strictly above zero."""
    if int(values.size) == 0:
        return None
    return float(np.mean(values > 0.0))


def core_stats(trades: list[Trade], sessions: list[date]) -> dict[str, object]:
    """Pre-registered per-window statistics of one already-sorted trade list."""
    gross = np.array([t.gross_bp for t in trades], dtype=float)
    net = np.array([t.net_bp for t in trades], dtype=float)
    stress = np.array([t.stress_net_bp for t in trades], dtype=float)
    t_net, lag = nw_t(net) if len(trades) else (None, None)
    t_gross, _lag_g = nw_t(gross) if len(trades) else (None, None)
    t_stress, _lag_s = nw_t(stress) if len(trades) else (None, None)
    daily = daily_pnl(trades, sessions)
    n_sessions = len(sessions)
    years = n_sessions / 252.0 if n_sessions else None
    mean_net = _mean(net)
    usd_per_event = None if mean_net is None else mean_net * DECISION_DV01_USD
    usd_per_year = (
        None
        if years in (None, 0.0) or mean_net is None
        else (float(net.sum()) / years * DECISION_DV01_USD)
    )
    mean_stress = _mean(stress)
    return {
        "n_events": len(trades),
        "n_sessions_in_window": n_sessions,
        "mean_gross_bp": _mean(gross),
        "mean_net_bp": mean_net,
        "sd_net_bp": None if len(trades) < 2 else float(net.std(ddof=1)),
        "nw_t_gross": t_gross,
        "nw_t_net": t_net,
        "nw_lag": lag,
        "hit_rate_net": _hit_rate(net),
        "sharpe_annual_daily": sharpe_annual(daily),
        "usd_per_event": usd_per_event,
        "usd_per_year": usd_per_year,
        "stress": {
            "cost_id": STRESS_ID,
            "mean_net_bp": mean_stress,
            "nw_t_net": t_stress,
            "hit_rate_net": _hit_rate(stress),
            "usd_per_event": None if mean_stress is None else mean_stress * DECISION_DV01_USD,
        },
        "concentration": concentration(trades),
        "by_year": by_year(trades),
    }


def concentration(trades: list[Trade]) -> dict[str, object]:
    """Best and worst event, the mean without each, and the leave-one-year-out t range."""
    if not trades:
        return {"best": None, "worst": None, "leave_one_year_out": None}
    ordered = sorted(trades, key=lambda t: (t.net_bp, t.release_date))
    worst, best = ordered[0], ordered[-1]

    def _without(day: date) -> float | None:
        kept = [t.net_bp for t in trades if t.release_date != day]
        if not kept:
            return None
        return float(np.mean(kept))

    loyo: list[dict[str, object]] = []
    for year in sorted({t.release_date.year for t in trades}):
        kept = [t for t in trades if t.release_date.year != year]
        t_stat, _lag = nw_t([t.net_bp for t in kept]) if len(kept) >= 2 else (None, None)
        loyo.append(
            {
                "year_omitted": year,
                "n_remaining": len(kept),
                "mean_net_bp": None if not kept else float(np.mean([t.net_bp for t in kept])),
                "nw_t_net": t_stat,
            }
        )
    t_values = [row["nw_t_net"] for row in loyo if isinstance(row["nw_t_net"], float)]
    return {
        "best": _event_brief(best),
        "worst": _event_brief(worst),
        "mean_net_bp_without_best": _without(best.release_date),
        "mean_net_bp_without_worst": _without(worst.release_date),
        "leave_one_year_out_t_min": None if not t_values else float(min(t_values)),
        "leave_one_year_out_t_max": None if not t_values else float(max(t_values)),
        "leave_one_year_out": loyo,
    }


def _event_brief(trade: Trade) -> dict[str, object]:
    """Date, series, position and yield-bp results of one event. No price."""
    return {
        "release_date": trade.release_date.isoformat(),
        "entry_session": trade.entry_session.isoformat(),
        "position": trade.position,
        "series": list(trade.series),
        "gross_bp": trade.gross_bp,
        "net_bp": trade.net_bp,
    }


def by_year(trades: list[Trade]) -> list[dict[str, object]]:
    """Mean gross, mean net, Newey-West t and hit rate inside each calendar year."""
    rows: list[dict[str, object]] = []
    for year in sorted({t.release_date.year for t in trades}):
        subset = [t for t in trades if t.release_date.year == year]
        net = np.array([t.net_bp for t in subset], dtype=float)
        gross = np.array([t.gross_bp for t in subset], dtype=float)
        t_stat, _lag = nw_t(net)
        rows.append(
            {
                "year": year,
                "n_events": len(subset),
                "mean_gross_bp": float(gross.mean()),
                "mean_net_bp": float(net.mean()),
                "nw_t_net": t_stat,
                "hit_rate_net": float(np.mean(net > 0.0)),
                "usd_per_event": float(net.mean() * DECISION_DV01_USD),
            }
        )
    return rows


def by_series(trades: list[Trade], sessions: list[date]) -> dict[str, dict[str, object]]:
    """H1 sliced by release code. A day with two codes would be reported in both slices."""
    out: dict[str, dict[str, object]] = {}
    for code in ("empsit", "cpi", "ppi"):
        subset = [t for t in trades if code in t.series]
        stats_row = core_stats(subset, sessions)
        # The slice's daily Sharpe is not the strategy that trades only that code on a
        # shared calendar of zeros: core_stats zeros only the slice's own non-events
        # inside the window, which is what "NFP days only" means. Keep it.
        out[code] = {
            "n_events": stats_row["n_events"],
            "mean_gross_bp": stats_row["mean_gross_bp"],
            "mean_net_bp": stats_row["mean_net_bp"],
            "nw_t_net": stats_row["nw_t_net"],
            "nw_lag": stats_row["nw_lag"],
            "hit_rate_net": stats_row["hit_rate_net"],
            "sharpe_annual_daily": stats_row["sharpe_annual_daily"],
            "concentration": stats_row["concentration"],
        }
    return out


def public_trades(trades: tuple[Trade, ...]) -> list[dict[str, object]]:
    """Event table allowed in a public file: dates, position, series, derived returns."""
    return [
        {
            "release_date": t.release_date.isoformat(),
            "entry_session": t.entry_session.isoformat(),
            "position": t.position,
            "series": list(t.series),
            "gross_bp": t.gross_bp,
            "net_bp": t.net_bp,
            "window": t.window,
            "used_fallback_mark": t.used_fallback,
        }
        for t in trades
    ]


def public_exclusions(rows: tuple[Exclusion, ...]) -> list[dict[str, object]]:
    """Excluded release days and which rule removed them."""
    return [
        {
            "release_date": row.release_date.isoformat(),
            "series": list(row.series),
            "reasons": list(row.reasons),
            "window": row.window,
        }
        for row in rows
    ]


def public_drops(rows: tuple[Drop, ...]) -> list[dict[str, object]]:
    """Listed data drops. A missing 15:00 mark is a drop, not a skipped session."""
    return [
        {
            "release_date": row.release_date.isoformat(),
            "entry_session": None if row.entry_session is None else row.entry_session.isoformat(),
            "series": list(row.series),
            "reason": row.reason,
            "window": row.window,
        }
        for row in rows
    ]


def pack_window(
    result: SpecResult,
    window: str,
    sessions: list[date],
    *,
    with_series: bool,
    with_events: bool = True,
) -> dict[str, object]:
    """One candidate in one window, with headline statistics and the membership lists."""
    trades = [t for t in result.trades if t.window == window]
    exclusions = tuple(row for row in result.exclusions if row.window == window)
    drops = tuple(row for row in result.drops if row.window == window)
    stats_row = core_stats(trades, sessions)
    if with_series:
        stats_row["by_series"] = by_series(trades, sessions)
    reason_counts: dict[str, int] = {}
    for row in exclusions:
        for reason in row.reasons:
            reason_counts[reason] = reason_counts.get(reason, 0) + 1
    drop_counts: dict[str, int] = {}
    for row in drops:
        drop_counts[row.reason] = drop_counts.get(row.reason, 0) + 1
    payload: dict[str, object] = {
        "sample": window,
        "stats": stats_row,
        "n_excluded": len(exclusions),
        "exclusion_reason_counts": reason_counts,
        "n_dropped": len(drops),
        "drop_reason_counts": drop_counts,
        "exclusions": public_exclusions(exclusions),
        "drops": public_drops(drops),
    }
    if with_events:
        payload["events"] = public_trades(tuple(trades))
    return payload


def deflated_sharpe(
    primary: np.ndarray, trial_daily: list[np.ndarray], candidate_ids: list[str]
) -> dict[str, object]:
    """Bailey and Lopez de Prado (2014) deflated Sharpe of the primary daily net series.

    Trial Sharpes are the non-annualised daily Sharpes. The primary series is first.
    The benchmark is not a trial. Skew and kurtosis are scipy's biased estimators;
    kurtosis is the raw moment (normal equals 3).
    """

    def _sr(series: np.ndarray) -> float:
        scale = float(series.std(ddof=1))
        if not scale > 0.0:
            return math.nan
        return float(series.mean() / scale)

    if len(candidate_ids) != len(trial_daily):
        msg = "deflated Sharpe ids do not match the trial series"
        raise AssertionError(msg)
    sharpes = [_sr(series) for series in trial_daily]
    finite = [value for value in sharpes if math.isfinite(value)]
    n_trials = len(sharpes)
    n_obs = int(primary.size)
    sr_hat = sharpes[0]
    dispersion = float(np.std(finite, ddof=1)) if len(finite) >= 2 else math.nan
    z_one = float(stats.norm.ppf(1.0 - 1.0 / n_trials))
    z_two = float(stats.norm.ppf(1.0 - 1.0 / (n_trials * math.e)))
    sr0 = dispersion * ((1.0 - EWMA_EULER) * z_one + EWMA_EULER * z_two)
    skew = float(stats.skew(primary, bias=True))
    kurtosis = float(stats.kurtosis(primary, fisher=False, bias=True))
    inside = 1.0 - skew * sr_hat + ((kurtosis - 1.0) / 4.0) * sr_hat**2
    payload: dict[str, object] = {
        "trials": n_trials,
        "candidate_ids": candidate_ids,
        "counted": "H1 and the six secondaries; the benchmark is not a test",
        "sr_daily": sr_hat,
        "sr_annual": None if not math.isfinite(sr_hat) else sr_hat * math.sqrt(252.0),
        "sr0_daily": sr0,
        "trial_sr_daily": sharpes,
        "trial_sr_dispersion": dispersion,
        "n_obs": n_obs,
        "skew": skew,
        "kurtosis_raw": kurtosis,
        "dsr": None,
    }
    if inside <= 0.0 or not math.isfinite(sr_hat) or n_obs < 2:
        return payload
    z_stat = (sr_hat - sr0) * math.sqrt(n_obs - 1.0) / math.sqrt(inside)
    payload["dsr_z"] = float(z_stat)
    payload["dsr"] = float(stats.norm.cdf(z_stat))
    return payload


def _replace_after(
    marks: dict[MarkKey, ClockMark], after: pd.Timestamp
) -> dict[MarkKey, ClockMark]:
    """Same keys. Every price strictly after ``after`` becomes ``CORRUPT_PRICE``."""
    return {
        key: ClockMark(price=CORRUPT_PRICE, bar_ts=mark.bar_ts) if mark.bar_ts > after else mark
        for key, mark in marks.items()
    }


def _statuses(
    days: list[date],
    series_of: dict[date, tuple[str, ...]],
    *,
    book: RootBook,
    previous: dict[date, date],
    sessions: set[date],
    reason_of: dict[date, tuple[str, ...]],
    apply_exclusions: bool,
    exit_clock: ExitClock,
    ticks: dict[tuple[int, str], tuple[pd.Timestamp, pd.Timestamp, float]],
    desk_rt: float,
) -> list[tuple[str, str, int]]:
    """(date, kind, position) of one classification. Kind carries the drop or exclusion reason."""
    out: list[tuple[str, str, int]] = []
    for release in days:
        item, _status = classify_release(
            release,
            series_of[release],
            book=book,
            previous=previous,
            sessions=sessions,
            reasons=reason_of.get(release, ()),
            apply_exclusions=apply_exclusions,
            exit_clock=exit_clock,
            ticks=ticks,
            desk_rt=desk_rt,
        )
        if isinstance(item, Trade):
            out.append((release.isoformat(), "trade", item.position))
        elif isinstance(item, Exclusion):
            out.append((release.isoformat(), "excluded:" + "+".join(item.reasons), 0))
        else:
            out.append((release.isoformat(), "drop:" + item.reason, 0))
    return out


def causality_check(
    *,
    days: list[date],
    series_of: dict[date, tuple[str, ...]],
    book: RootBook,
    previous: dict[date, date],
    sessions: set[date],
    reason_of: dict[date, tuple[str, ...]],
    ticks: dict[tuple[int, str], tuple[pd.Timestamp, pd.Timestamp, float]],
    desk_rt: float,
    trades: tuple[Trade, ...],
    exit_clock: ExitClock,
    apply_exclusions: bool,
) -> dict[str, object]:
    """Corrupt prices after each entry and require the same event list, exclusions and positions.

    Returns of holds that have already exited by that entry are unchanged, so a return
    does not read a bar after its own exit mark.
    """
    common = {
        "days": days,
        "series_of": series_of,
        "previous": previous,
        "sessions": sessions,
        "reason_of": reason_of,
        "apply_exclusions": apply_exclusions,
        "exit_clock": exit_clock,
        "ticks": ticks,
        "desk_rt": desk_rt,
    }
    base = _statuses(book=book, **common)
    flat_exact = {
        key: ClockMark(price=CORRUPT_PRICE, bar_ts=m.bar_ts) for key, m in book.exact_1500.items()
    }
    flat_fallback = {
        key: ClockMark(price=CORRUPT_PRICE, bar_ts=m.bar_ts)
        for key, m in book.fallback_1500.items()
    }
    flat_open = {
        key: ClockMark(price=CORRUPT_PRICE, bar_ts=m.bar_ts) for key, m in book.at_0829.items()
    }
    flat_book = RootBook(
        root=book.root,
        front=book.front,
        exact_1500=flat_exact,
        fallback_1500=flat_fallback,
        at_0829=flat_open,
        duplicate_1459=book.duplicate_1459,
        duplicate_0829=book.duplicate_0829,
    )
    if _statuses(book=flat_book, **common) != base:
        msg = "event list changed when every mark price was replaced"
        raise AssertionError(msg)
    checked = 0
    returns_locked = 0
    for trade in trades:
        instrument = book.front[trade.release_date]
        entry_mark, _fallback = mark_1500(book, trade.entry_session, instrument)
        if entry_mark is None:
            msg = "traded event has no entry mark during the causality check"
            raise AssertionError(msg)
        corrupted = RootBook(
            root=book.root,
            front=book.front,
            exact_1500=_replace_after(book.exact_1500, entry_mark.bar_ts),
            fallback_1500=_replace_after(book.fallback_1500, entry_mark.bar_ts),
            at_0829=_replace_after(book.at_0829, entry_mark.bar_ts),
            duplicate_1459=book.duplicate_1459,
            duplicate_0829=book.duplicate_0829,
        )
        if _statuses(book=corrupted, **common) != base:
            msg = (
                f"event list changed after corrupting prices past {trade.release_date.isoformat()}"
            )
            raise AssertionError(msg)
        checked += 1
        for earlier in trades:
            if earlier.release_date > trade.entry_session:
                continue
            exit_mark = _exit_mark(book, earlier, exit_clock)
            if exit_mark.bar_ts > entry_mark.bar_ts:
                continue
            rerun, _status = classify_release(
                earlier.release_date,
                earlier.series,
                book=corrupted,
                previous=previous,
                sessions=sessions,
                reasons=reason_of.get(earlier.release_date, ()),
                apply_exclusions=apply_exclusions,
                exit_clock=exit_clock,
                ticks=ticks,
                desk_rt=desk_rt,
            )
            if not isinstance(rerun, Trade) or rerun.gross_bp != earlier.gross_bp:
                msg = "a completed hold changed when only later prices were corrupted"
                raise AssertionError(msg)
            returns_locked += 1
    return {
        "passed": True,
        "entries_checked": checked,
        "completed_returns_locked": returns_locked,
        "price_level_replacement_leaves_membership_unchanged": True,
        "rule": (
            "membership uses the calendars and whether a mark exists; a return uses the "
            "entry and exit marks of the release day's front contract only"
        ),
    }


def _exit_mark(book: RootBook, trade: Trade, exit_clock: ExitClock) -> ClockMark:
    """Exit mark of a trade already known to have one."""
    instrument = book.front[trade.release_date]
    if exit_clock == "0829":
        found = book.at_0829.get((trade.release_date, instrument[0], instrument[1]))
    else:
        found, _fallback = mark_1500(book, trade.release_date, instrument)
    if found is None:
        msg = f"missing exit mark for {trade.release_date.isoformat()}"
        raise AssertionError(msg)
    return found


def _assert_named_releases(result: SpecResult) -> None:
    """Amendment 1 on the two July NFP dates, checked against this extract."""
    trades = {t.release_date: t for t in result.trades}
    drops = {t.release_date: t for t in result.drops}
    july_2013 = date(2013, 7, 5)
    july_2019 = date(2019, 7, 5)
    if july_2013 not in trades:
        msg = "2013-07-05 has a 15:00 mark on the previous CME session and must be priced"
        raise AssertionError(msg)
    if trades[july_2013].entry_session != date(2013, 7, 3):
        msg = "2013-07-05 previous CME session is 2013-07-03; 2013-07-04 is not a session"
        raise AssertionError(msg)
    row = drops.get(july_2019)
    if row is None or row.reason != "no_entry_mark" or row.entry_session != date(2019, 7, 4):
        msg = "2019-07-05 must be listed and dropped: 2019-07-04 has no 15:00 mark"
        raise AssertionError(msg)


def _assert_slices(h1: SpecResult, s1: SpecResult, s2: SpecResult, s5: SpecResult) -> None:
    """S1 and S2 are the NFP and CPI slices of H1. S5 drops no day for rule 3."""
    nfp = [t.net_bp for t in h1.trades if "empsit" in t.series]
    cpi = [t.net_bp for t in h1.trades if "cpi" in t.series]
    if nfp != [t.net_bp for t in s1.trades] or cpi != [t.net_bp for t in s2.trades]:
        msg = "S1 or S2 is not the corresponding slice of H1"
        raise AssertionError(msg)
    if s5.exclusions:
        msg = "S5 applied an exclusion"
        raise AssertionError(msg)
    if len(s5.trades) < len(h1.trades):
        msg = "dropping exclusions removed trades"
        raise AssertionError(msg)


def _assert_units(result: SpecResult) -> None:
    """Development gross dispersion must sit near the pre-registered 6-7 bp.

    A result a factor of ten away means the yield-bp conversion is wrong.
    """
    dev = np.array([t.gross_bp for t in result.trades if t.window == "development"], dtype=float)
    if dev.size < 2:
        msg = "development has fewer than two priced events"
        raise AssertionError(msg)
    scale = float(dev.std(ddof=1))
    if not 1.5 < scale < 25.0:
        msg = f"development gross sd {scale:.3f} bp is outside the unit check"
        raise AssertionError(msg)
    # Desk cost is one constant per root. Every event's gross-net gap equals the first event's.
    gaps = [t.gross_bp - t.net_bp for t in result.trades]
    if max(gaps) - min(gaps) > 1e-9:
        msg = "desk cost is not a constant yield-bp round trip on this root"
        raise AssertionError(msg)


def kill_criteria(dev: dict[str, object], val: dict[str, object]) -> dict[str, object]:
    """Section 7. Development fails on a non-positive net mean or NW t below 1.5.

    Validation fails on a non-positive net mean. The holdout is not run.
    """
    dev_mean = dev["mean_net_bp"]
    dev_t = dev["nw_t_net"]
    val_mean = val["mean_net_bp"]
    dev_fail_mean = not isinstance(dev_mean, float) or dev_mean <= 0.0
    dev_fail_t = not isinstance(dev_t, float) or dev_t < 1.5
    val_fail = not isinstance(val_mean, float) or val_mean <= 0.0
    if dev_fail_mean and dev_fail_t:
        dev_reason = "mean net <= 0 and NW t < 1.5"
    elif dev_fail_mean:
        dev_reason = "mean net <= 0"
    elif dev_fail_t:
        dev_reason = "NW t < 1.5"
    else:
        dev_reason = "passes"
    val_reason = "mean net <= 0" if val_fail else "passes"
    rejected = dev_fail_mean or dev_fail_t or val_fail
    return {
        "development": {
            "rule": "mean net per event <= 0 or NW t < 1.5",
            "mean_net_bp": dev_mean,
            "nw_t_net": dev_t,
            "reject": dev_fail_mean or dev_fail_t,
            "reason": dev_reason,
        },
        "validation": {
            "rule": "mean net per event <= 0",
            "mean_net_bp": val_mean,
            "reject": val_fail,
            "reason": val_reason,
        },
        "holdout": "not run",
        "verdict": "rejected" if rejected else "passes_development_and_validation",
    }


def secondary_rows(
    specs: list[tuple[SpecResult, list[date], list[date]]],
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Development family with Holm p-values, and the same frozen rules on validation."""
    dev_stats: list[dict[str, object]] = []
    val_stats: list[dict[str, object]] = []
    p_values: list[float] = []
    for result, dev_sessions, val_sessions in specs:
        dev = pack_window(result, "development", dev_sessions, with_series=False, with_events=False)
        val = pack_window(result, "validation", val_sessions, with_series=False, with_events=False)
        dev_t = dev["stats"]["nw_t_net"]  # type: ignore[index]
        p_value = one_sided_p(dev_t if isinstance(dev_t, float) else None)
        p_values.append(1.0 if p_value is None else p_value)
        dev_stats.append({"candidate_id": result.candidate_id, "p_one_sided": p_value, **dev})
        val_stats.append({"candidate_id": result.candidate_id, **val})
    adjusted = holm(p_values)
    for row, p_adj in zip(dev_stats, adjusted, strict=True):
        row["p_holm"] = p_adj
    return dev_stats, val_stats


def trial_lines(
    specs: list[tuple[str, dict[str, object], dict[str, object]]],
    *,
    code: str,
    per_session: set[str],
) -> list[dict[str, object]]:
    """One JSON object per candidate, window and required metric."""
    lines: list[dict[str, object]] = []
    for candidate_id, dev, val in specs:
        for sample, block in (("development", dev), ("validation", val)):
            stats_row = block["stats"]
            metric = "net_bp_per_session" if candidate_id in per_session else "net_bp_per_event"
            mean = stats_row["mean_net_bp"]  # type: ignore[index]
            t_stat = stats_row["nw_t_net"]  # type: ignore[index]
            n_obs = stats_row["n_events"]  # type: ignore[index]
            for name, value, unit in (
                (metric, mean, "bp"),
                ("nw_t", t_stat, "t"),
            ):
                ok = isinstance(value, float) and math.isfinite(value)
                lines.append(
                    {
                        "candidate_id": candidate_id,
                        "run_id": RUN_ID,
                        "sample": sample,
                        "metric": name,
                        "value": value if ok else None,
                        "unit": unit,
                        "n_obs": n_obs,
                        "cost_id": COST_ID,
                        "code": code,
                        "status": "ok" if ok else "failed",
                        "note": "desk-v1 at USD 3k DV01, two orders; holdout not run",
                    }
                )
    return lines


def clean(value: object) -> object:
    """JSON-safe numbers. Non-finite floats become null. No paths and no prices are passed in."""
    result: object
    if isinstance(value, dict):
        result = {str(key): clean(item) for key, item in value.items()}
    elif isinstance(value, list | tuple):
        result = [clean(item) for item in value]
    elif isinstance(value, np.bool_ | bool):
        result = bool(value)
    elif isinstance(value, np.integer | int):
        result = int(value)
    elif isinstance(value, np.floating | float):
        number = float(value)
        result = round(number, 8) if math.isfinite(number) else None
    elif isinstance(value, date):
        result = value.isoformat()
    else:
        result = value
    return result


def degraded_release_dates(trades: tuple[Trade, ...]) -> list[str]:
    """Release dates whose UTC day Databento marks as not ``available``. Listed, not dropped."""
    frame = pd.read_parquet(
        ann1.study_dir() / "dataset_condition.parquet", columns=["date", "condition"]
    )
    bad = {to_date(v) for v in frame.loc[frame["condition"].ne("available"), "date"].tolist()}
    return sorted(t.release_date.isoformat() for t in trades if t.release_date in bad)


def code_hash() -> str:
    """SHA-256 of this file, so the trials name the code that produced them."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def consecutive_releases(trades: tuple[Trade, ...]) -> list[dict[str, str]]:
    """Pairs whose exit session is the next pair's entry. Each still pays its own round trip."""
    ordered = sorted(trades, key=lambda trade: trade.release_date)
    return [
        {
            "first_release": left.release_date.isoformat(),
            "second_release": right.release_date.isoformat(),
        }
        for left, right in pairwise(ordered)
        if left.release_date == right.entry_session
    ]


def session_gaps(trades: tuple[Trade, ...]) -> list[dict[str, object]]:
    """Holds that are not the next weekday and not a Friday-to-Monday step."""
    rows: list[dict[str, object]] = []
    for trade in trades:
        gap = (trade.release_date - trade.entry_session).days
        weekend = (
            gap == 3 and trade.entry_session.weekday() == 4 and trade.release_date.weekday() == 0
        )
        if gap == 1 or weekend:
            continue
        rows.append(
            {
                "release_date": trade.release_date.isoformat(),
                "entry_session": trade.entry_session.isoformat(),
                "calendar_days": gap,
            }
        )
    return rows


def roll_releases(trades: tuple[Trade, ...], front: dict[date, tuple[int, str]]) -> list[str]:
    """Release dates whose front is not the entry session's front."""
    return [
        trade.release_date.isoformat()
        for trade in trades
        if front.get(trade.entry_session) != front.get(trade.release_date)
    ]


def _assert_specs(
    books: dict[str, RootBook],
    table: dict[tuple[int, str], tuple[pd.Timestamp, pd.Timestamp, float]],
) -> None:
    """Front ticks are the CME outrights, and the multiplier column is not a price input.

    Databento stores a missing ``contract_multiplier`` as the int32 sentinel. The
    dollar value of one point is the CME face, USD 1,000, for ZN, ZF and ZB.
    """
    columns = ["instrument_id", "raw_symbol", "root", "display_factor", "contract_multiplier"]
    raw = pd.read_parquet(ann1.study_dir() / "instruments.parquet", columns=columns)
    expected = {"ZN": 0.015625, "ZF": 0.0078125, "ZB": 0.03125}
    sentinel = 2_147_483_647
    for root, book in books.items():
        seen = {
            tick_on(table, instrument_id, symbol, date(2016, 6, 15))[0]
            for instrument_id, symbol in set(book.front.values())
        }
        if seen != {expected[root]}:
            msg = f"{root} front tick is not the CME outright tick"
            raise AssertionError(msg)
        if not on_tick_grid(CORRUPT_PRICE, expected[root]):
            msg = f"corruption price is off the {root} tick grid"
            raise AssertionError(msg)
        keys = pd.DataFrame(list(set(book.front.values())), columns=["instrument_id", "raw_symbol"])
        used = raw.merge(keys, on=["instrument_id", "raw_symbol"], how="inner")
        if len(used) != len(keys):
            msg = f"{root} front contract is missing an instrument definition"
            raise AssertionError(msg)
        displays = {float(value) for value in used["display_factor"].dropna().tolist()}
        if displays != {1.0}:
            msg = f"{root} display factor is not 1"
            raise AssertionError(msg)
        multipliers = {int(value) for value in used["contract_multiplier"].dropna().tolist()}
        if not multipliers <= {1000, sentinel}:
            msg = f"{root} contract multiplier is not 1000 or the missing sentinel"
            raise AssertionError(msg)


def _year_mean(trades: tuple[Trade, ...], year: int) -> float:
    """Mean desk-net yield bp of the trades in one calendar year, or NaN if there are none."""
    values = [trade.net_bp for trade in trades if trade.release_date.year == year]
    if not values:
        return math.nan
    return float(np.mean(values))


def write_figure(h1: SpecResult, benchmark: SpecResult, path: Path) -> None:
    """Year means and the cumulative H1 net, in yield bp. The file contains no prices."""
    cache = path.parent / ".mplconfig"
    cache.mkdir(exist_ok=True)
    os.environ["MPLCONFIGDIR"] = str(cache)
    import matplotlib as mpl  # noqa: PLC0415

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    years = sorted(
        {trade.release_date.year for trade in h1.trades}
        | {trade.release_date.year for trade in benchmark.trades}
    )
    h1_mean = [_year_mean(h1.trades, year) for year in years]
    bench_mean = [_year_mean(benchmark.trades, year) for year in years]
    ordered = sorted(h1.trades, key=lambda trade: trade.release_date)
    cumulative = np.cumsum([trade.net_bp for trade in ordered])
    fig, axes = plt.subplots(2, 1, figsize=(7.4, 6.6), layout="constrained")
    year_axis, cumulative_axis = axes
    positions = np.arange(len(years))
    year_axis.bar(positions - 0.18, h1_mean, width=0.36, color="#1f4e79", label="H1 release days")
    year_axis.bar(
        positions + 0.18, bench_mean, width=0.36, color="#b7c4d1", label="Non-release sessions"
    )
    year_axis.axhline(0.0, color="#333333", linewidth=0.6)
    year_axis.set_xticks(positions, [str(year) for year in years])
    year_axis.tick_params(axis="x", labelsize=8)
    year_axis.set_ylabel("Mean net (yield bp per event)")
    year_axis.set_title("ANN-1 desk net at USD 3k DV01")
    year_axis.legend(frameon=False, fontsize=8)
    cumulative_axis.plot(
        [trade.release_date for trade in ordered], cumulative, color="#1f4e79", linewidth=1.2
    )
    cumulative_axis.axhline(0.0, color="#333333", linewidth=0.6)
    cumulative_axis.axvline(date(2019, 1, 1), color="#8c4a32", linewidth=0.8, linestyle="--")
    cumulative_axis.set_ylabel("Cumulative H1 net (yield bp)")
    cumulative_axis.set_xlabel("Release date")
    cumulative_axis.set_title("Dashed line: validation starts")
    fig.savefig(path, dpi=140)
    plt.close(fig)
    shutil.rmtree(cache)


def publish(
    *,
    h1: SpecResult,
    s1: SpecResult,
    s2: SpecResult,
    s3: SpecResult,
    s4: SpecResult,
    s5: SpecResult,
    s6: SpecResult,
    benchmark_all: SpecResult,
    dev_sessions: list[date],
    val_sessions: list[date],
    h1_days: list[date],
    series_of: dict[date, tuple[str, ...]],
    zn: RootBook,
    previous: dict[date, date],
    session_set: set[date],
    reason_of: dict[date, tuple[str, ...]],
    ticks: dict[tuple[int, str], tuple[pd.Timestamp, pd.Timestamp, float]],
    desk_rt_zn: float,
    before_sample: int,
    tick_counts: dict[str, int],
    tick_zf: dict[str, int],
    tick_zb: dict[str, int],
    unscheduled: list[dict[str, str]],
    fomc_notes: list[str],
) -> None:
    """Statistics, causality check, and the public files. Holds no raw prices."""
    h1_dev = pack_window(h1, "development", dev_sessions, with_series=True)
    h1_val = pack_window(h1, "validation", val_sessions, with_series=True)
    b_dev = pack_window(
        benchmark_all, "development", dev_sessions, with_series=False, with_events=False
    )
    b_val = pack_window(
        benchmark_all, "validation", val_sessions, with_series=False, with_events=False
    )
    welch = {
        "development": welch_t(
            np.array([t.net_bp for t in h1.trades if t.window == "development"]),
            np.array([t.net_bp for t in benchmark_all.trades if t.window == "development"]),
        ),
        "validation": welch_t(
            np.array([t.net_bp for t in h1.trades if t.window == "validation"]),
            np.array([t.net_bp for t in benchmark_all.trades if t.window == "validation"]),
        ),
        "note": (
            "Welch t of release net minus non-release net. The desk round trip is a "
            "constant yield-bp cost, so this difference equals the gross difference. "
            "Sessions are treated as independent. This is not a Newey-West test and "
            "it is not a kill criterion."
        ),
    }
    family = (s1, s2, s3, s4, s5, s6)
    secondary_dev, secondary_val = secondary_rows(
        [(spec, dev_sessions, val_sessions) for spec in family]
    )
    dsr_specs = (h1, *family)
    trial_daily = [
        daily_pnl([t for t in spec.trades if t.window == "development"], dev_sessions)
        for spec in dsr_specs
    ]
    dsr = deflated_sharpe(trial_daily[0], trial_daily, [spec.candidate_id for spec in dsr_specs])
    causal = causality_check(
        days=h1_days,
        series_of=series_of,
        book=zn,
        previous=previous,
        sessions=session_set,
        reason_of=reason_of,
        ticks=ticks,
        desk_rt=desk_rt_zn,
        trades=h1.trades,
        exit_clock="1500",
        apply_exclusions=True,
    )
    causal_s6 = causality_check(
        days=h1_days,
        series_of=series_of,
        book=zn,
        previous=previous,
        sessions=session_set,
        reason_of=reason_of,
        ticks=ticks,
        desk_rt=desk_rt_zn,
        trades=s6.trades,
        exit_clock="0829",
        apply_exclusions=True,
    )
    dev_stats = h1_dev["stats"]
    val_stats = h1_val["stats"]
    if not isinstance(dev_stats, dict) or not isinstance(val_stats, dict):
        msg = "window statistics are not a mapping"
        raise TypeError(msg)
    gates = kill_criteria(dev_stats, val_stats)
    digest = code_hash()
    n_fallback = sum(1 for t in h1.trades if t.used_fallback)
    multi = sum(1 for day in h1_days if len(H1_SERIES.intersection(series_of[day])) > 1)
    gaps = session_gaps(h1.trades)
    rolls = roll_releases(h1.trades, zn.front)
    joined = consecutive_releases(h1.trades)
    results = _document(
        digest=digest,
        h1_dev=h1_dev,
        h1_val=h1_val,
        b_dev=b_dev,
        b_val=b_val,
        welch=welch,
        secondary_dev=secondary_dev,
        secondary_val=secondary_val,
        dsr=dsr,
        gates=gates,
        causal=causal,
        causal_s6=causal_s6,
        h1_days=h1_days,
        h1=h1,
        before_sample=before_sample,
        multi=multi,
        tick_counts=tick_counts,
        tick_zf=tick_zf,
        tick_zb=tick_zb,
        n_fallback=n_fallback,
        rolls=rolls,
        gaps=gaps,
        joined=joined,
        unscheduled=unscheduled,
        fomc_notes=fomc_notes,
        zn=zn,
    )
    out_dir = Path(__file__).resolve().parent
    (out_dir / "results.json").write_text(json.dumps(clean(results), indent=1) + "\n")
    (out_dir / "trials.jsonl").write_text(
        _trial_text(
            digest=digest,
            h1_dev=h1_dev,
            h1_val=h1_val,
            secondary_dev=secondary_dev,
            secondary_val=secondary_val,
            b_dev=b_dev,
            b_val=b_val,
        )
    )
    write_figure(h1, benchmark_all, out_dir / "h1_net.png")
    print(
        f"verdict={gates['verdict']} "
        f"dev_net={dev_stats['mean_net_bp']} t={dev_stats['nw_t_net']} n={dev_stats['n_events']} "
        f"val_net={val_stats['mean_net_bp']} t={val_stats['nw_t_net']} n={val_stats['n_events']}"
    )


def _trial_text(
    *,
    digest: str,
    h1_dev: dict[str, object],
    h1_val: dict[str, object],
    secondary_dev: list[dict[str, object]],
    secondary_val: list[dict[str, object]],
    b_dev: dict[str, object],
    b_val: dict[str, object],
) -> str:
    """JSONL text of the pre-registered metrics. One object per candidate, window and metric."""
    lines = trial_lines(
        [
            ("ANN-1/H1/base", h1_dev, h1_val),
            ("ANN-1/S1/nfp", secondary_dev[0], secondary_val[0]),
            ("ANN-1/S2/cpi", secondary_dev[1], secondary_val[1]),
            ("ANN-1/S3/zf", secondary_dev[2], secondary_val[2]),
            ("ANN-1/S4/zb", secondary_dev[3], secondary_val[3]),
            ("ANN-1/S5/noexcl", secondary_dev[4], secondary_val[4]),
            ("ANN-1/S6/prerelease", secondary_dev[5], secondary_val[5]),
            ("ANN-1/B/nonrelease", b_dev, b_val),
        ],
        code=digest,
        per_session={"ANN-1/B/nonrelease"},
    )
    return "\n".join(json.dumps(clean(line)) for line in lines) + "\n"


def _document(
    *,
    digest: str,
    h1_dev: dict[str, object],
    h1_val: dict[str, object],
    b_dev: dict[str, object],
    b_val: dict[str, object],
    welch: dict[str, object],
    secondary_dev: list[dict[str, object]],
    secondary_val: list[dict[str, object]],
    dsr: dict[str, object],
    gates: dict[str, object],
    causal: dict[str, object],
    causal_s6: dict[str, object],
    h1_days: list[date],
    h1: SpecResult,
    before_sample: int,
    multi: int,
    tick_counts: dict[str, int],
    tick_zf: dict[str, int],
    tick_zb: dict[str, int],
    n_fallback: int,
    rolls: list[str],
    gaps: list[dict[str, object]],
    joined: list[dict[str, str]],
    unscheduled: list[dict[str, str]],
    fomc_notes: list[str],
    zn: RootBook,
) -> dict[str, object]:
    """The public results document. Dates, positions and derived returns only."""
    return {
        "signal": "ANN-1",
        "run_id": RUN_ID,
        "code_sha256": digest,
        "cost_id": COST_ID,
        "decision_dv01_usd": int(DECISION_DV01_USD),
        "n_variants_evaluated": len(CANDIDATES),
        "candidates": list(CANDIDATES),
        "holdout": "not run",
        "h1": {"development": h1_dev, "validation": h1_val},
        "benchmark": {
            "development": b_dev,
            "validation": b_val,
            "welch_release_minus_nonrelease": welch,
        },
        "secondary_development": secondary_dev,
        "secondary_validation_frozen": secondary_val,
        "holm": {
            "family": "six pre-registered secondaries, development only, one-sided normal p",
            "n_tests": N_SECONDARY,
        },
        "deflated_sharpe_development": dsr,
        "kill_criteria": gates,
        "causality": {"h1": causal, "s6_prerelease": causal_s6},
        "accounting": {
            "h1_calendar_days": len(h1_days),
            "h1_traded": len(h1.trades),
            "h1_excluded": len(h1.exclusions),
            "h1_dropped": len(h1.drops),
            "releases_before_sample": before_sample,
            "multi_series_h1_days": multi,
            "tick_lookups_h1": tick_counts,
            "tick_lookups_zf": tick_zf,
            "tick_lookups_zb": tick_zb,
            "h1_fallback_marks": n_fallback,
            "n_roll_releases": len(rolls),
            "roll_release_dates": rolls,
            "consecutive_release_pairs": joined,
            "nonstandard_session_gaps": gaps,
            "zn_duplicate_1459_bars": zn.duplicate_1459,
            "zn_duplicate_0829_bars": zn.duplicate_0829,
            "degraded_h1_release_dates": degraded_release_dates(h1.trades),
        },
        "data_notes": _data_notes(unscheduled, fomc_notes),
        "deviations": _deviations(n_fallback),
    }


def _data_notes(unscheduled: list[dict[str, str]], fomc_notes: list[str]) -> dict[str, object]:
    """Calendar and contract facts that a reader needs and that are not results."""
    return {
        "july_2013": (
            "2013-07-04 is not a CME session in the extract. The previous session of "
            "2013-07-05 is 2013-07-03, which has a 15:00 mark in the held contract, so "
            "the event is priced. Amendment 1 names this date as an illustrative drop; "
            "the registered rule, applied to this extract, does not drop it."
        ),
        "july_2019": (
            "2019-07-04 is a half-session whose last bar starts at 12:59. "
            "2019-07-05 is listed and dropped for no entry mark."
        ),
        "october_2019_statement": (
            "fomc_dates.csv dates an unscheduled row 2019-10-11 and labels the meeting "
            "October 4. 2019-10-04 is an Employment Situation day and is not a statement "
            "date in that file, so it is eligible for H1. 2019-10-11 is an import-price "
            "release, already outside H1 and outside the non-release benchmark."
        ),
        "unscheduled_statements_as_filed": unscheduled,
        "fomc_window_notes": fomc_notes,
        "eligible_rule": (
            "An eligible session is one whose last bar on the session's own New York "
            "date starts at or after 13:00. That set is used for FOMC T-2 through T+1 "
            "and for the last three sessions of the month. The previous session of a "
            "release is the previous CME session, half-sessions included."
        ),
        "roll_rule": (
            "Each hold uses the release day's front contract. The extract's front for "
            "a session is the previous session's volume leader, and that volume is "
            "final at 17:00 New York, two hours after the 15:00 entry. On a day the "
            "front changes, the pre-registration still names the release day's front."
        ),
        "point_value": (
            "USD 1000 per point for ZN, ZF and ZB, the CME face of USD 100,000. "
            "The extract's contract_multiplier column is not used."
        ),
        "desk_cost": (
            "The desk-v1 round trip at USD 3k DV01 is a constant yield-bp cost on "
            "each root, two orders. It does not depend on the event price. The "
            "stress, one tick plus USD 2.50 per contract, does."
        ),
        "consecutive_holds": (
            "When one release is the next session after another, the first exit and "
            "the second entry are the same mark. Each event is still charged its own "
            "round trip, as specified."
        ),
    }


def _deviations(n_fallback: int) -> list[str]:
    """Where the implementation had to choose a reading. The registered rule still binds."""
    fallback = (
        f"H1 used the 14:00-14:59 fallback on {n_fallback} holds."
        if n_fallback
        else "H1 did not use the 14:00-14:59 fallback."
    )
    return [
        "The holdout 2024-01-01 through 2025-07-31 was not priced. Those bars are absent.",
        "The 15:00 mark is the 14:59 close. If that bar is missing, the mark is the last "
        f"bar from 14:00 to 14:59 in the same session and contract, as in TSM-1. {fallback}",
        "2013-07-05 is traded. Its previous CME session is 2013-07-03, not a July 4 session.",
        "2019-07-05 is listed and dropped. Its previous session is the 2019-07-04 half-session.",
        "FOMC exclusions use the date column of fomc_dates.csv. An unscheduled row keeps "
        "that date when the meeting label names a different day.",
        "The six secondary rules were also scored on validation. Holm and the deflated "
        "Sharpe use the development sample only. Validation did not choose a rule.",
        "The deflated Sharpe counts H1 and the six secondaries. The benchmark is reported "
        "and is not a trial.",
        "S6 pays the same desk round trip as H1. Its exit is the 08:29 bar, one minute "
        "before the release.",
        "No cut point was estimated. No expanding statistic enters the decision.",
    ]


def main() -> None:
    """Price ANN-1 and write results.json, trials.jsonl and the figure beside this file."""
    _assert_reference_stats()
    order, _last_minute, eligible_set = load_session_calendar()
    eligible = [day for day in order if day in eligible_set]
    previous = {order[i]: order[i - 1] for i in range(1, len(order))}
    session_set = set(order)
    books = {root: load_root(root) for root in ROOTS}
    for root, book in books.items():
        bar_days = set(book.front)
        if not bar_days <= session_set:
            msg = f"{root} front sessions are missing from the CME calendar"
            raise AssertionError(msg)
    ticks = load_tick_table()
    _assert_specs(books, ticks)
    desk = load_desk_cost(ann1.study_dir() / "desk_cost.toml")
    desk_rt = {root: desk[root].round_trip_bp(DV01_K) for root in ROOTS}
    series_of = load_series_by_day()
    if any(day >= HOLDOUT_START for day in series_of):
        msg = "release calendar includes the holdout"
        raise AssertionError(msg)
    scheduled, statement_days, unscheduled = load_fomc()
    fomc_hold, fomc_notes = fomc_hold_days(eligible, scheduled)
    month_end = month_end_days(eligible)
    reason_of = {
        day: exclusion_reasons(
            day,
            statement_days=statement_days,
            fomc_hold=fomc_hold,
            month_end=month_end,
        )
        for day in set(series_of) | session_set
    }
    reason_of = {day: reasons for day, reasons in reason_of.items() if reasons}
    h1_days = sorted(
        day
        for day, codes in series_of.items()
        if H1_SERIES.intersection(codes) and DEV_START <= day <= VAL_END
    )
    before_sample = sum(
        1 for day, codes in series_of.items() if H1_SERIES.intersection(codes) and day < DEV_START
    )
    release_any = {
        day for day, codes in series_of.items() if ALL_RELEASE_SERIES.intersection(codes)
    }
    zn = books["ZN"]
    h1, tick_counts = run_releases(
        "ANN-1/H1/base",
        h1_days,
        series_of,
        book=zn,
        previous=previous,
        sessions=session_set,
        reason_of=reason_of,
        apply_exclusions=True,
        exit_clock="1500",
        ticks=ticks,
        desk_rt=desk_rt["ZN"],
    )
    _assert_named_releases(h1)
    _assert_units(h1)
    s1_days = [day for day in h1_days if "empsit" in series_of[day]]
    s2_days = [day for day in h1_days if "cpi" in series_of[day]]
    s1, _tc1 = run_releases(
        "ANN-1/S1/nfp",
        s1_days,
        series_of,
        book=zn,
        previous=previous,
        sessions=session_set,
        reason_of=reason_of,
        apply_exclusions=True,
        exit_clock="1500",
        ticks=ticks,
        desk_rt=desk_rt["ZN"],
    )
    s2, _tc2 = run_releases(
        "ANN-1/S2/cpi",
        s2_days,
        series_of,
        book=zn,
        previous=previous,
        sessions=session_set,
        reason_of=reason_of,
        apply_exclusions=True,
        exit_clock="1500",
        ticks=ticks,
        desk_rt=desk_rt["ZN"],
    )
    s3, tick_zf = run_releases(
        "ANN-1/S3/zf",
        h1_days,
        series_of,
        book=books["ZF"],
        previous=previous,
        sessions=session_set,
        reason_of=reason_of,
        apply_exclusions=True,
        exit_clock="1500",
        ticks=ticks,
        desk_rt=desk_rt["ZF"],
    )
    s4, tick_zb = run_releases(
        "ANN-1/S4/zb",
        h1_days,
        series_of,
        book=books["ZB"],
        previous=previous,
        sessions=session_set,
        reason_of=reason_of,
        apply_exclusions=True,
        exit_clock="1500",
        ticks=ticks,
        desk_rt=desk_rt["ZB"],
    )
    s5, _tc5 = run_releases(
        "ANN-1/S5/noexcl",
        h1_days,
        series_of,
        book=zn,
        previous=previous,
        sessions=session_set,
        reason_of=reason_of,
        apply_exclusions=False,
        exit_clock="1500",
        ticks=ticks,
        desk_rt=desk_rt["ZN"],
    )
    _assert_slices(h1, s1, s2, s5)
    s6, _tc6 = run_releases(
        "ANN-1/S6/prerelease",
        h1_days,
        series_of,
        book=zn,
        previous=previous,
        sessions=session_set,
        reason_of=reason_of,
        apply_exclusions=True,
        exit_clock="0829",
        ticks=ticks,
        desk_rt=desk_rt["ZN"],
    )
    dev_sessions = [day for day in order if DEV_START <= day <= DEV_END]
    val_sessions = [day for day in order if VAL_START <= day <= VAL_END]
    benchmark = {
        name: run_benchmark(
            sessions,
            book=zn,
            previous=previous,
            session_set=session_set,
            release_any=release_any,
            reason_of=reason_of,
            ticks=ticks,
            desk_rt=desk_rt["ZN"],
        )
        for name, sessions in (("development", dev_sessions), ("validation", val_sessions))
    }
    benchmark_all = SpecResult(
        candidate_id="ANN-1/B/nonrelease",
        trades=benchmark["development"].trades + benchmark["validation"].trades,
        exclusions=benchmark["development"].exclusions + benchmark["validation"].exclusions,
        drops=benchmark["development"].drops + benchmark["validation"].drops,
    )
    publish(
        h1=h1,
        s1=s1,
        s2=s2,
        s3=s3,
        s4=s4,
        s5=s5,
        s6=s6,
        benchmark_all=benchmark_all,
        dev_sessions=dev_sessions,
        val_sessions=val_sessions,
        h1_days=h1_days,
        series_of=series_of,
        zn=zn,
        previous=previous,
        session_set=session_set,
        reason_of=reason_of,
        ticks=ticks,
        desk_rt_zn=desk_rt["ZN"],
        before_sample=before_sample,
        tick_counts=tick_counts,
        tick_zf=tick_zf,
        tick_zb=tick_zb,
        unscheduled=unscheduled,
        fomc_notes=fomc_notes,
    )


if __name__ == "__main__":
    main()
