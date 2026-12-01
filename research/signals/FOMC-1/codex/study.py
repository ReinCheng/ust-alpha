"""Recompute FOMC-1 v1 from the holdout-redacted extract and public calendars.

Run from the worktree with ``.venv/bin/python research/signals/FOMC-1/codex/study.py``.
The only written outputs are derived returns, test results, the trial ledger and two figures.
"""

from __future__ import annotations

import csv
import json
import math
import os
import tomllib
from bisect import bisect_left
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.tseries.holiday import GoodFriday, USFederalHolidayCalendar
from scipy import stats

from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import fomc1

NY = "America/New_York"
DAILY = 15 * 60
FEE_USD = 2.50
TN_START = date(2016, 1, 12)
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
BASKET = ("ZF", "ZN", "ZB", "UB")
H1_WINDOWS = {
    "T": (0, 0),
    "T-1..T": (-1, 0),
    "T..T+1": (0, 1),
    "T-1..T+1": (-1, 1),
    "T-2..T+2": (-2, 2),
}
PRIMARY_WINDOW = "T-1..T+1"
ZT_TREND_SESSIONS = 20
REFINEMENT_ROOTS = ("ZF", "ZN")
REFINEMENT_WINDOWS = ("T-1..T", PRIMARY_WINDOW)
STRESS_TICK_MULTIPLIER = 1.5
H2_ROOTS = ("ZT", "ZF", "ZN", "ZB", "UB")
H2_HORIZONS = (30, 60, 90)
H2_RULES = ("regime", "always_follow", "always_fade")
REGISTERED_DATE = "2026-11-30"

type Json = dict[str, Any]
type Floats = npt.NDArray[np.float64]
type Contract = tuple[int, str]
type MarkKey = tuple[date, Contract, int]
type Pair = tuple[float, float] | None


@dataclass(frozen=True, slots=True)
class Window:
    """Inclusive calendar dates from the registered study split."""

    name: str
    start: date
    end: date

    def has(self, day: date) -> bool:
        """Return whether a New York date falls inside this split."""
        return self.start <= day <= self.end


@dataclass(frozen=True, slots=True)
class Meeting:
    """Public event with its New York date and minute-of-day clocks."""

    day: date
    statement: int
    scheduled: bool
    sep: bool
    press: int | None


@dataclass(frozen=True, slots=True)
class Calendar:
    """Qualified session dates, with EOM-1's three return days each month."""

    days: tuple[date, ...]
    index: dict[date, int]
    month_end_indices: frozenset[int]

    def overlaps_eom(self, start: date, end: date) -> bool:
        """Check for a shared close-to-close return day, excluding each entry day."""
        return any(
            i in self.month_end_indices for i in range(self.index[start] + 1, self.index[end] + 1)
        )


@dataclass(frozen=True, slots=True)
class Roles:
    """Front and optional second outright, ranked on the prior session's volume."""

    front: Contract
    second: Contract | None


@dataclass(frozen=True, slots=True)
class Terms:
    """Dated contract terms, with tick size in quoted price points."""

    first: date
    last: date
    tick_points: float
    first_notice: date


@dataclass(frozen=True, slots=True)
class Mark:
    """A close in futures price points and its UTC bar start strictly before the clock."""

    ts: pd.Timestamp
    points: float


@dataclass(frozen=True, slots=True)
class Book:
    """One root's causal roll roles, dated terms and observed clock prices."""

    root: str
    roles: dict[date, Roles]
    terms: dict[Contract, list[Terms]]
    marks: dict[MarkKey, Mark]


@dataclass(frozen=True, slots=True)
class Missing:
    """An unavailable input with its date and optional entry contract and observed roles."""

    reason: str
    day: date
    root: str | None = None
    contract: str | None = None
    roles: Roles | None = None
    clock_ny_min: int | None = None

    def record(self) -> Json:
        """Serialize metadata sufficient to diagnose a missing price or input."""
        out: Json = {"reason": self.reason, "affected_date": self.day.isoformat()}
        if self.root is not None:
            out["root"] = self.root
        if self.contract is not None:
            out["contract"] = self.contract
        if self.roles is not None:
            out["session_front"] = self.roles.front[1]
            out["session_second"] = self.roles.second[1] if self.roles.second else None
        if self.clock_ny_min is not None:
            out["clock_et"] = f"{self.clock_ny_min // 60:02}:{self.clock_ny_min % 60:02}"
        return out


@dataclass(frozen=True, slots=True)
class Entry:
    """A selected contract with its pre-clock price and dated tick."""

    contract: Contract
    mark: Mark
    tick_points: float
    used_second: bool


@dataclass(frozen=True, slots=True)
class Pnl:
    """Entry-notional price bps and fixed duration for signed P&L and cost."""

    gross_pbps: float
    tick_cost_pbps: float
    fee_pbps: float
    duration: float

    @property
    def cost_pbps(self) -> float:
        """Return the all-in round-trip cost in price bps."""
        return self.tick_cost_pbps + self.fee_pbps

    @property
    def net_pbps(self) -> float:
        """Return net P&L in price bps."""
        return self.gross_pbps - self.cost_pbps

    @property
    def net_bp(self) -> float:
        """Return long-positive yield-equivalent bp (price bps divided by duration)."""
        return self.net_pbps / self.duration


@dataclass(frozen=True, slots=True)
class Trade:
    """Pricing of one round trip, in the contract selected at its entry."""

    entry: Entry
    exit_mark: Mark
    pnl: Pnl


@dataclass(frozen=True, slots=True)
class Holding:
    """One meeting/control's scheduled entry and exit, identified by New York dates."""

    day: date
    start: date
    end: date
    clock: int


@dataclass(frozen=True, slots=True)
class H1Event:
    """Priced H1 holding, retaining legs for decomposition and data checks."""

    holding: Holding
    legs: tuple[Trade, ...]
    pnl: Pnl


@dataclass(frozen=True, slots=True)
class RefinementEvent:
    """One scheduled opportunity, including flat instructions and the trend in price bps."""

    holding: Holding
    zt_trend_pbps: float
    trade: Trade | None
    pnl: Pnl


@dataclass(frozen=True, slots=True)
class PressEntry:
    """Information at P just before the chair starts, including the move since S-10."""

    entry: Entry
    statement_pbps: float


@dataclass(frozen=True, slots=True)
class PressSample:
    """A press entry and all observed outcomes, with a slot for every scheduled presser."""

    event: Meeting
    signal: PressEntry | Missing
    exits: dict[int, Mark | Missing]

    def pair(self) -> Pair:
        """Return a completed statement/P+60 pair in price bps, or a missing slot."""
        end = self.exits.get(60)
        if isinstance(self.signal, PressEntry) and isinstance(end, Mark):
            return self.signal.statement_pbps, return_pbps(self.signal.entry.mark, end)
        return None


@dataclass(frozen=True, slots=True)
class Decision:
    """Causal presser instruction, with position in {-1, 0, +1}."""

    side: int
    mode: str
    n_history: int
    trailing_r: float | None
    flat_reason: str | None = None


@dataclass(frozen=True, slots=True)
class H2Event:
    """A priced press-conference event, including flat instructions as zero return."""

    sample: PressSample
    decision: Decision
    trade: Trade


@dataclass(frozen=True, slots=True)
class Test:
    """One registered development hypothesis and its per-event strategy returns if available."""

    key: str
    params: Json
    stats: Json
    p: float
    returns: Floats | None = None


def minute(hm: str) -> int:
    """Convert an HH:MM New York clock to its minute of day."""
    parsed = time.fromisoformat(hm)
    return parsed.hour * 60 + parsed.minute


def clock_utc(day: date, clock: int) -> pd.Timestamp:
    """Convert a New York date and minute of day to a timezone-aware UTC instant."""
    stamp = pd.Timestamp(datetime.combine(day, time(clock // 60, clock % 60)))
    return stamp.tz_localize(NY).tz_convert("UTC")


def meeting_calendar(path: Path) -> list[Meeting]:
    """Load and validate the unique, New York-dated USMPD statement times."""
    with path.open(newline="") as input_file:
        rows = list(csv.DictReader(input_file))
    events = [
        Meeting(
            date.fromisoformat(row["date"]),
            minute(row["statement_et"]),
            row["scheduled"] == "1",
            row["sep"] == "1",
            minute(row["press_conference_et"]) if row["press_conference_et"] else None,
        )
        for row in rows
    ]
    if [event.day for event in events] != sorted({event.day for event in events}):
        msg = "USMPD calendar must contain unique statements in chronological order"
        raise ValueError(msg)
    if any(r[flag] not in ("0", "1") for r in rows for flag in ("scheduled", "sep")):
        msg = "USMPD calendar has a nonbinary event flag"
        raise ValueError(msg)
    return events


def trading_calendar(sessions: pd.DataFrame) -> Calendar:
    """Use regular ZN sessions with a bar starting at or after 13:00 ET on their own date."""
    if (
        sessions["session_date"].duplicated().any()
        or not sessions["regular"].eq(sessions["n_bars"].gt(300)).all()
    ):
        msg = "Session dates are duplicated or regular disagrees with the >300-bar rule"
        raise ValueError(msg)
    qualified = sessions["regular"] & sessions["last_hm_own_date"].ge("13:00")
    days = tuple(sorted(sessions.loc[qualified, "session_date"].tolist()))
    month_end = {(day.year, day.month): idx for idx, day in enumerate(days)}
    return Calendar(
        days,
        {day: i for i, day in enumerate(days)},
        frozenset(i for end in month_end.values() for i in range(max(0, end - 2), end + 1)),
    )


def parse_roles(rolls: pd.DataFrame) -> dict[date, Roles]:
    """Index a root's front and second by entry session date."""
    cols = ["session_date", "front_id", "front_symbol", "second_id", "second_symbol"]
    if rolls["session_date"].duplicated().any():
        msg = "Duplicate roll rows for a root/session"
        raise ValueError(msg)
    return {
        pd.Timestamp(day).date(): Roles(
            (int(front), str(symbol)), (int(second), str(other)) if pd.notna(second) else None
        )
        for day, front, symbol, second, other in rolls[cols].itertuples(index=False, name=None)
    }


def first_notice(expiration: pd.Timestamp, holidays: set[date]) -> date:
    """Use the business day before the expiry month, excluding Good Friday and federal holidays."""
    day = expiration.date().replace(day=1) - timedelta(days=1)
    while day.weekday() >= 5 or day in holidays:
        day -= timedelta(days=1)
    return day


def parse_terms(instruments: pd.DataFrame) -> dict[Contract, list[Terms]]:
    """Keep the tick and expiry from definitions indexed by joint ID, symbol and date."""
    start = pd.Timestamp("2009-01-01")
    end = pd.Timestamp("2024-12-31")
    holidays = {t.date() for t in USFederalHolidayCalendar().holidays(start, end)}
    holidays.update(t.date() for t in GoodFriday.dates(start, end))
    terms: dict[Contract, list[Terms]] = defaultdict(list)
    for ident, symbol, first, last, tick, expiry in instruments.itertuples(index=False, name=None):
        interval = Terms(first.date(), last.date(), float(tick), first_notice(expiry, holidays))
        terms[(int(ident), str(symbol))].append(interval)
    return dict(terms)


def dated_terms(book: Book, day: date, contract: Contract) -> tuple[float, date] | Missing:
    """Return tick points and notice day from a definition valid at the entry date."""
    active = {
        (t.tick_points, t.first_notice)
        for t in book.terms.get(contract, ())
        if t.first <= day <= t.last
    }
    if len(active) != 1 or any(not math.isfinite(tick) or tick <= 0 for tick, _ in active):
        return Missing("missing_or_conflicting_dated_terms", day, book.root, contract[1])
    return next(iter(active))


def special_clocks(events: Sequence[Meeting]) -> dict[int, set[date]]:
    """Build only the statement and press-conference clock queries required by the design."""
    clocks: dict[int, set[date]] = defaultdict(set)
    for event in events:
        clocks[event.statement - 10].add(event.day)
        if event.press is not None:
            for offset in (0, *H2_HORIZONS):
                clocks[event.press + offset].add(event.day)
    return dict(clocks)


def clock_marks(bars: pd.DataFrame, requests: dict[int, set[date] | None]) -> dict[MarkKey, Mark]:
    """Get the close of each dated contract's last bar whose start is strictly pre-clock.

    Args:
        bars: UTC, time-sorted trade bars with price points and session dates.
        requests: New York minute clocks mapped to requested dates, or None for all dates.

    Returns:
        Marks keyed by session date, (instrument ID, raw symbol), and New York clock minute.
    """
    keys = ["session_date", "instrument_id", "symbol"]
    local = bars["ts"].dt.tz_convert(NY)
    bar_minute = local.dt.hour * 60 + local.dt.minute
    marks: dict[MarkKey, Mark] = {}
    for clock, dates in requests.items():
        eligible = bar_minute.lt(clock)
        if dates is not None:
            eligible &= bars["session_date"].isin(dates)
        last = bars.loc[eligible, [*keys, "ts", "close"]].drop_duplicates(keys, keep="last")
        marks.update(
            {
                (day, (int(ident), str(symbol)), clock): Mark(ts, float(close))
                for day, ident, symbol, ts, close in last.itertuples(index=False, name=None)
            }
        )
    return marks


def price_at(book: Book, day: date, contract: Contract, clock: int, phase: str) -> Mark | Missing:
    """Look up a pre-clock mark for the exact dated contract, retaining absence reasons."""
    mark = book.marks.get((day, contract, clock))
    if mark is not None:
        return mark
    roles = book.roles.get(day)
    reason = f"no_{phase}_bar_before_clock"
    if roles is None:
        reason = f"no_{phase}_roll_row"
    elif contract not in (roles.front, roles.second):
        reason = f"{phase}_contract_outside_front_second"
    return Missing(reason, day, book.root, contract[1], roles, clock)


def contract_at_entry(
    book: Book, roles: Roles, start: date, end: date
) -> tuple[Contract, float] | Missing:
    """Select the entry contract and tick using dated terms and the scheduled exit day."""
    terms = dated_terms(book, start, roles.front)
    if isinstance(terms, Missing):
        return terms
    tick_points, notice = terms
    if notice > end:
        return roles.front, tick_points
    if roles.second is None:
        return Missing("no_entry_second_for_first_notice", start, book.root, roles.front[1], roles)
    terms = dated_terms(book, start, roles.second)
    if isinstance(terms, Missing):
        return terms
    tick_points, notice = terms
    if notice <= end:
        return Missing(
            "entry_second_reaches_first_notice", start, book.root, roles.second[1], roles
        )
    return roles.second, tick_points


def enter(book: Book, start: date, end: date, clock: int) -> Entry | Missing:
    """Decide at the stated clock using the selected contract's strictly earlier bar."""
    if book.root == "TN" and start < TN_START:
        return Missing("tn_before_ultra_launch", start, book.root)
    roles = book.roles.get(start)
    if roles is None:
        return Missing("no_entry_roll_row", start, book.root)
    selection = contract_at_entry(book, roles, start, end)
    if isinstance(selection, Missing):
        return selection
    selected, tick_points = selection
    entry = price_at(book, start, selected, clock, "entry")
    if isinstance(entry, Missing):
        return entry
    return Entry(selected, entry, tick_points, selected != roles.front)


def return_pbps(start: Mark, end: Mark) -> float:
    """Return 10,000 times the same contract's fractional price change."""
    return 10_000.0 * (end.points - start.points) / start.points


def priced_trade(root: str, entry: Entry, exit_mark: Mark, side: int) -> Trade:
    """Apply the signed price change and the entry-based tick and USD fee in price bps."""
    assert entry.mark.ts <= exit_mark.ts
    dollars_per_point = 2_000 if root == "ZT" else 1_000
    scale = 10_000.0 / entry.mark.points
    pnl = Pnl(
        side * return_pbps(entry.mark, exit_mark),
        abs(side) * entry.tick_points * scale,
        abs(side) * FEE_USD / dollars_per_point * scale,
        DURATION[root],
    )
    return Trade(entry, exit_mark, pnl)


def long_trade(book: Book, holding: Holding) -> Trade | Missing:
    """Price a long from the same entry-selected contract at both scheduled clocks."""
    entry = enter(book, holding.start, holding.end, holding.clock)
    if isinstance(entry, Missing):
        return entry
    end = price_at(book, holding.end, entry.contract, holding.clock, "exit")
    if isinstance(end, Missing):
        return end
    return priced_trade(book.root, entry, end, 1)


def basket_pnl(legs: Sequence[Trade]) -> Pnl:
    """Combine fixed equal dollar DV01 legs, giving notional weight proportional to 1/duration."""
    inverse_duration = [1 / leg.pnl.duration for leg in legs]
    total = sum(inverse_duration)
    weights = [inverse / total for inverse in inverse_duration]
    return Pnl(
        sum(w * leg.pnl.gross_pbps for w, leg in zip(weights, legs, strict=True)),
        sum(w * leg.pnl.tick_cost_pbps for w, leg in zip(weights, legs, strict=True)),
        sum(w * leg.pnl.fee_pbps for w, leg in zip(weights, legs, strict=True)),
        len(legs) / total,
    )


def meeting_holding(calendar: Calendar, day: date, window: str, clock: int) -> Holding | Missing:
    """Turn a range of close-to-close return days into entry and exit dates."""
    i = calendar.index.get(day)
    if i is None:
        return Missing("statement_day_not_qualified_session", day)
    first, last = H1_WINDOWS[window]
    start, end = i + first - 1, i + last
    if start < 0 or end >= len(calendar.days):
        return Missing("holding_outside_extract_calendar", day)
    return Holding(day, calendar.days[start], calendar.days[end], clock)


def exclusion(analysis: str, day: date, missing: Missing) -> Json:
    """Attach the affected event date and analysis to an exclusion record."""
    return {"analysis": analysis, "event_date": day.isoformat(), **missing.record()}


def h1_events(
    books: dict[str, Book],
    calendar: Calendar,
    events: Sequence[Meeting],
    root: str,
    window: str,
    *,
    clock: int,
    key: str,
) -> tuple[list[H1Event], list[Json]]:
    """Price scheduled multi-day holds or retain dated reasons by missing leg."""
    legs = BASKET if root == "DV01 basket" else (root,)
    priced: list[H1Event] = []
    excluded: list[Json] = []
    for event in events:
        holding = meeting_holding(calendar, event.day, window, clock)
        if isinstance(holding, Missing):
            excluded.append(exclusion(key, event.day, holding))
            continue
        outcomes = [long_trade(books[leg], holding) for leg in legs]
        reasons = [x for x in outcomes if isinstance(x, Missing)]
        if reasons:
            excluded.extend(exclusion(key, event.day, missing) for missing in reasons)
            continue
        trades = tuple(x for x in outcomes if isinstance(x, Trade))
        pnl = trades[0].pnl if len(trades) == 1 else basket_pnl(trades)
        priced.append(H1Event(holding, trades, pnl))
    return priced, excluded


def press_entry(book: Book, event: Meeting) -> PressEntry | Missing:
    """Read only pre-P bars for the H2 contract, entry mark and statement return."""
    assert event.press is not None
    assert event.statement - 10 < event.press
    entry = enter(book, event.day, event.day, event.press)
    if isinstance(entry, Missing):
        return entry
    start = price_at(book, event.day, entry.contract, event.statement - 10, "pre_statement")
    if isinstance(start, Missing):
        return start
    return PressEntry(entry, return_pbps(start, entry.mark))


def observe_press(book: Book, event: Meeting, calendar: Calendar) -> PressSample:
    """Collect T's causal entry inputs and exits without altering the scheduled sequence."""
    assert event.press is not None
    if event.day not in calendar.index:
        return PressSample(event, Missing("statement_day_not_qualified_session", event.day), {})
    signal = press_entry(book, event)
    exits = (
        {}
        if isinstance(signal, Missing)
        else {
            h: price_at(book, event.day, signal.entry.contract, event.press + h, "exit")
            for h in H2_HORIZONS
        }
    )
    return PressSample(event, signal, exits)


def pearson(pairs: Sequence[tuple[float, float]]) -> float | None:
    """Return Pearson's correlation when both series have at least two varying moves."""
    if len(pairs) < 2:
        return None
    values = np.asarray(pairs)
    if np.ptp(values, axis=0).min() == 0:
        return None
    return float(np.corrcoef(values.T)[0, 1])


def press_decision(move_pbps: float, prior: Sequence[Pair], rule: str, lookback: int) -> Decision:
    """Classify at P using only prior completed P+60 pairs within the last K pressers."""
    side = int(np.sign(move_pbps))
    if rule != "regime":
        sign = 1 if rule == "always_follow" else -1
        mode = "follow" if sign == 1 else "fade"
        return Decision(
            side * sign, mode if side else "flat", 0, None, None if side else "zero_statement_move"
        )
    paired = [p for p in prior[-lookback:] if p is not None]
    n = len(paired)
    if n < min(6, lookback):
        return Decision(0, "flat", n, None, "insufficient_trailing_pairs")
    corr = pearson(paired)
    if corr is None or corr == 0:
        return Decision(0, "flat", n, corr, "undefined_or_zero_trailing_correlation")
    if side == 0:
        return Decision(0, "flat", n, corr, "zero_statement_move")
    return Decision(side if corr > 0 else -side, "follow" if corr > 0 else "fade", n, corr)


def h2_events(
    root: str,
    observations: Sequence[PressSample],
    rule: str,
    horizon: int,
    lookback: int,
    *,
    key: str,
) -> tuple[list[H2Event], list[Json]]:
    """Compute position before reading its exit and update history only after the event."""
    priced: list[H2Event] = []
    excluded: list[Json] = []
    history: list[Pair] = []
    for row in observations:
        if isinstance(row.signal, Missing):
            excluded.append(exclusion(key, row.event.day, row.signal))
        else:
            decision = press_decision(row.signal.statement_pbps, history, rule, lookback)
            end = row.exits[horizon]
            if isinstance(end, Missing):
                excluded.append(exclusion(key, row.event.day, end))
            else:
                trade = priced_trade(root, row.signal.entry, end, decision.side)
                priced.append(H2Event(row, decision, trade))
        history.append(row.pair())
    return priced, excluded


def average(values: Sequence[float] | Floats) -> float:
    """Return a plain float mean, or NaN for an empty sample."""
    return float(np.mean(values)) if len(values) else math.nan


def nw_lag(n: int) -> int:
    """Return the registered Newey-West bandwidth, capped by observable lags."""
    lag = math.floor(4 * (n / 100) ** (2 / 9))
    return int(max(0, min(n - 1, lag)))


def nw_se(scores: Floats, lag: int) -> float:
    """Calculate Bartlett HAC standard error from chronological influence scores."""
    var = float(scores @ scores)
    for i in range(1, lag + 1):
        var += 2 * (1 - i / (lag + 1)) * float(scores[i:] @ scores[:-i])
    return math.sqrt(max(0.0, var))


def inference(
    mean: float, se: float, df: int, *, two_sided: bool
) -> tuple[float, float, list[float]]:
    """Return a t-statistic, its tail probability and a two-sided 95% interval."""
    t = mean / se if se > 0 else math.nan
    p = 2 * stats.t.sf(abs(t), df) if two_sided else stats.t.sf(t, df)
    critical = float(stats.t.ppf(0.975, df))
    return t, float(p), [mean - critical * se, mean + critical * se]


def mean_nw(values: Sequence[float] | Floats) -> Json:
    """Summarize a chronological sample; p-value is for a positive mean."""
    array = np.asarray(values, dtype=np.float64)
    n = len(array)
    mean, lag = average(array), nw_lag(n)
    se = nw_se((array - mean) / n, lag) if n > 1 else math.nan
    t, p, ci = inference(mean, se, n - 1, two_sided=False)
    return {
        "n": n,
        "mean_pbps": mean,
        "nw_t": t,
        "nw_lag": lag,
        "nw_se_pbps": se,
        "ci95_pbps": ci,
        "p_greater": p,
    }


def pnl_summary(pnls: Sequence[Pnl]) -> Json:
    """Summarize gross and net economics per event, with flats in the denominator."""
    net = np.asarray([pnl.net_pbps for pnl in pnls], dtype=np.float64)
    net_bp = [pnl.net_bp for pnl in pnls]
    measured = mean_nw(net)
    gross = mean_nw([pnl.gross_pbps for pnl in pnls])
    return {
        "n_events": len(pnls),
        "mean_net_pbps": measured["mean_pbps"],
        "mean_net_bp": average(net_bp),
        "median_net_bp": float(np.median(net_bp)) if pnls else math.nan,
        "median_net_pbps": float(np.median(net)) if pnls else math.nan,
        "nw_t": measured["nw_t"],
        "nw_lag": measured["nw_lag"],
        "net_ci95_pbps": measured["ci95_pbps"],
        "raw_p_greater": measured["p_greater"],
        "hit_rate": average(np.asarray(net > 0, dtype=np.float64)),
        "mean_gross_pbps": gross["mean_pbps"],
        "gross_nw_t": gross["nw_t"],
        "mean_cost_pbps": average([pnl.cost_pbps for pnl in pnls]),
        "sd_net_pbps": float(net.std(ddof=1)) if len(net) > 1 else math.nan,
    }


def press_summary(rows: Sequence[H2Event], tick_multiplier: float = 1.0) -> Json:
    """Headline H2 per trade and report eligible-meeting results with zero-return flats."""
    outcomes = [
        replace(row.trade.pnl, tick_cost_pbps=row.trade.pnl.tick_cost_pbps * tick_multiplier)
        for row in rows
    ]
    traded = [pnl for row, pnl in zip(rows, outcomes, strict=True) if row.decision.side]
    counts = Counter(row.decision.mode for row in rows)
    return {
        **pnl_summary(traded),
        "n_events": len(rows),
        "n_traded": len(traded),
        "n_follow": counts["follow"],
        "n_fade": counts["fade"],
        "n_flat": counts["flat"],
        "per_eligible": pnl_summary(outcomes),
    }


def h1_summary(rows: Sequence[H1Event], tick_multiplier: float = 1.0) -> Json:
    """Summarize H1 per meeting, optionally stressing the tick component only."""
    return pnl_summary(
        [replace(row.pnl, tick_cost_pbps=row.pnl.tick_cost_pbps * tick_multiplier) for row in rows]
    )


def loo_t(values: Floats) -> list[float]:
    """Recompute the chronological Newey-West t after omitting each event in turn."""
    return [float(mean_nw(np.delete(values, i))["nw_t"]) for i in range(len(values))]


def finite_range(values: Sequence[float]) -> list[float]:
    """Return the range of defined statistics, or two undefined bounds."""
    finite = [value for value in values if math.isfinite(value)]
    return [min(finite), max(finite)] if finite else [math.nan, math.nan]


def concentration(days: Sequence[date], net_pbps: Sequence[float]) -> Json:
    """Summarize median, window-specific winsorization and omission sensitivity (C5)."""
    net = np.asarray(net_pbps, dtype=np.float64)
    assert len(days) == len(net)
    if len(net) == 0:
        return {
            "median_net_pbps": math.nan,
            "winsorized_5pct": None,
            "largest_event": None,
            "largest_absolute_event": None,
            "leave_one_out_nw_t_range": [math.nan, math.nan],
        }
    limits = np.quantile(net, (0.05, 0.95), method="linear")
    winsorized = mean_nw(np.clip(net, *limits))
    omission_t = loo_t(net)

    def omission(i: int) -> Json:
        return {
            "event_date": days[i].isoformat(),
            "net_pbps": float(net[i]),
            "mean_without_net_pbps": average(np.delete(net, i)),
            "nw_t_without": omission_t[i],
        }

    return {
        "median_net_pbps": float(np.median(net)),
        "winsorized_5pct": {
            "cutoffs_net_pbps": limits.tolist(),
            "mean_net_pbps": winsorized["mean_pbps"],
            "nw_t": winsorized["nw_t"],
        },
        "largest_event": omission(int(np.argmax(net))),
        "largest_absolute_event": omission(int(np.argmax(np.abs(net)))),
        "leave_one_out_nw_t_range": finite_range(omission_t),
    }


def holm(tests: Sequence[Test]) -> list[Json]:
    """Adjust one registered family of distinct tests using Holm's step-down procedure."""
    raw = np.asarray([test.p if math.isfinite(test.p) else 1.0 for test in tests])
    order = np.argsort(raw, kind="stable")
    adjusted = np.empty_like(raw)
    adjusted[order] = np.minimum(1, np.maximum.accumulate(raw[order] * np.arange(len(raw), 0, -1)))
    return [
        {
            "id": test.key,
            "parameters": test.params,
            **test.stats,
            "raw_p": test.p,
            "holm_p": float(adjusted[i]),
        }
        for i, test in enumerate(tests)
    ]


def strategy_test(key: str, params: Json, summary: Json, pnls: Sequence[Pnl]) -> Test:
    """Package a long or directional rule's prespecified one-sided net-profit test."""
    net = np.asarray([x.net_pbps for x in pnls], dtype=np.float64)
    return Test(key, params, summary, float(summary["raw_p_greater"]), net)


def h1_grid(
    books: dict[str, Book],
    calendar: Calendar,
    events: list[Meeting],
    primary: list[H1Event],
) -> tuple[list[Test], list[Json]]:
    """Evaluate the 35 development instrument/window settings, reusing the H1 primary cell."""
    tests: list[Test] = []
    dropped: list[Json] = []
    for root in (*fomc1.ROOTS, "DV01 basket"):
        for window, (first, last) in H1_WINDOWS.items():
            key = f"H1/{root}/{window}"
            if (root, window) == ("ZN", PRIMARY_WINDOW):
                rows = primary
            else:
                rows, missing = h1_events(
                    books, calendar, events, root, window, clock=DAILY, key=key
                )
                dropped.extend(missing)
            params = {
                "root": root,
                "return_days": window,
                "entry_offset": first - 1,
                "exit_offset": last,
                "clock_et": "15:00",
                "side": "long",
            }
            tests.append(strategy_test(key, params, h1_summary(rows), [row.pnl for row in rows]))
    return tests, dropped


def h2_grid(
    observations: dict[str, list[PressSample]],
    primary: list[H2Event],
    unconditional: dict[str, list[H2Event]],
) -> tuple[list[Test], list[Json]]:
    """Evaluate the 47 development rules, counting each distinct parameter cell once."""
    cells = [(root, rule, h, 8) for root in H2_ROOTS for rule in H2_RULES for h in H2_HORIZONS]
    cells.extend(("ZN", "regime", 60, size) for size in (4, 12))
    tests: list[Test] = []
    skipped: list[Json] = []
    for root, rule, horizon, lookback in cells:
        key = f"H2/{root}/{rule}/{horizon}" + (f"/L{lookback}" if lookback != 8 else "")
        if (root, rule, horizon, lookback) == ("ZN", "regime", 60, 8):
            rows = primary
        elif root == "ZN" and horizon == 60 and rule in unconditional:
            rows = unconditional[rule]
        else:
            rows, missing = h2_events(root, observations[root], rule, horizon, lookback, key=key)
            skipped.extend(missing)
        params = {
            "root": root,
            "rule": rule,
            "exit_minutes": horizon,
            "lookback_meetings": lookback if rule == "regime" else None,
            "minimum_completed_pairs": min(6, lookback) if rule == "regime" else None,
            "regime_label_minutes": 60 if rule == "regime" else None,
        }
        tests.append(
            strategy_test(
                key, params, press_summary(rows), [r.trade.pnl for r in rows if r.decision.side]
            )
        )
    return tests, skipped


def statement_blackout(calendar: Calendar, events: Sequence[Meeting]) -> dict[int, list[str]]:
    """Map ±2 trading days around each USMPD statement, anchoring non-session dates forward."""
    forbidden: dict[int, list[str]] = defaultdict(list)
    for event in events:
        index = bisect_left(calendar.days, event.day)
        if index == len(calendar.days):
            continue
        for i in range(max(0, index - 2), min(len(calendar.days), index + 3)):
            forbidden[i].append(event.day.isoformat())
    return dict(forbidden)


def placebo(
    book: Book,
    calendar: Calendar,
    forbidden: dict[int, list[str]],
    window: Window,
    primary: Sequence[H1Event],
) -> tuple[Json, list[Json]]:
    """Use the same three-day, same-contract long hold on all uncontaminated start dates."""
    gross, other_gross = [], []
    excluded, n_candidates = [], 0
    for i, start in enumerate(calendar.days[:-3]):
        end = calendar.days[i + 3]
        if not (window.has(start) and window.has(end)):
            continue
        n_candidates += 1
        near = sorted({statement for j in range(i, i + 4) for statement in forbidden.get(j, ())})
        key = f"H1/placebo/{window.name}"
        if near:
            row = exclusion(key, start, Missing("within_two_trading_days_of_statement", start))
            excluded.append({**row, "nearby_statements": near, "exit_date": end.isoformat()})
            continue
        trade = long_trade(book, Holding(start, start, end, DAILY))
        if isinstance(trade, Missing):
            excluded.append(exclusion(key, start, trade))
            continue
        gross.append(trade.pnl.gross_pbps)
        if not calendar.overlaps_eom(start, end):
            other_gross.append(trade.pnl.gross_pbps)
        else:
            excluded.append(
                exclusion(
                    f"{key}/excluding_month_end",
                    start,
                    Missing("overlaps_eom_1_return_days", start),
                )
            )
    return {
        "candidate_start_days": n_candidates,
        "fomc_window": mean_nw([row.pnl.gross_pbps for row in primary]),
        "other_days": mean_nw(gross),
        "excluding_month_end": mean_nw(other_gross),
    }, excluded


def decomposition(
    book: Book,
    calendar: Calendar,
    events: dict[date, Meeting],
    rows: Sequence[H1Event],
    key: str,
) -> tuple[Json, list[Json]]:
    """Decompose long returns using the H1 contract, repricing each subperiod at its own base."""
    pieces: dict[str, tuple[tuple[int, int | None], tuple[int, int | None]]] = {
        f"T{offset:+d}" if offset else "T": ((offset - 1, DAILY), (offset, DAILY))
        for offset in range(-2, 3)
    }
    pieces.update(
        {
            "T_pre_statement": ((-1, DAILY), (0, None)),
            "T_statement_to_close": ((0, None), (0, DAILY)),
        }
    )
    output: Json = {}
    missed: list[Json] = []
    for label, endpoints in pieces.items():
        values, contributions = [], []
        for row in rows:
            day = row.holding.day
            i = calendar.index[day]
            entry = row.legs[0].entry
            marks = []
            for offset, minute_et in endpoints:
                j = i + offset
                clock = events[day].statement - 10 if minute_et is None else minute_et
                mark = (
                    price_at(book, calendar.days[j], entry.contract, clock, "decomposition")
                    if 0 <= j < len(calendar.days)
                    else Missing("outside_calendar", day)
                )
                marks.append(mark)
            start, end = marks
            if isinstance(start, Missing) or isinstance(end, Missing):
                for mark in marks:
                    if isinstance(mark, Missing):
                        missed.append(exclusion(f"{key}/{label}", day, mark))
                continue
            values.append(return_pbps(start, end))
            contributions.append(10_000.0 * (end.points - start.points) / entry.mark.points)
        output[label] = {
            **mean_nw(values),
            "mean_yield_equivalent_bp": average(values) / DURATION["ZN"],
            "mean_contribution_on_h1_entry_notional_pbps": average(contributions),
        }
    return output, missed


def path_profile(
    book: Book,
    calendar: Calendar,
    rows: Sequence[H1Event],
    key: str,
) -> tuple[Json, list[Json]]:
    """Follow the primary selected contract on complete T-5 to T+5 event paths."""
    values, excluded = [], []
    offsets = list(range(-5, 6))
    for row in rows:
        day = row.holding.day
        i = calendar.index[day]
        if i - 5 < 0 or i + 5 >= len(calendar.days):
            excluded.append(exclusion(key, day, Missing("path_outside_calendar", day)))
            continue
        contract = row.legs[0].entry.contract
        queried = [price_at(book, calendar.days[i + j], contract, DAILY, "path") for j in offsets]
        marks = [mark for mark in queried if isinstance(mark, Mark)]
        if len(marks) < len(offsets):
            excluded.extend(
                exclusion(key, day, miss) for miss in queried if isinstance(miss, Missing)
            )
            continue
        values.append([return_pbps(marks[0], mark) for mark in marks])
    means = np.mean(values, axis=0).tolist() if values else [math.nan] * len(offsets)
    return {
        "n_events": len(values),
        "trading_day_offset": offsets,
        "mean_cumulative_return_pbps": means,
    }, excluded


def zt_trend_factor(frame: pd.DataFrame) -> pd.Series:
    """Sum the 20 one-session returns in price bps ending at the 15:00 ET decision."""
    return frame["link_pbps"].rolling(ZT_TREND_SESSIONS, min_periods=ZT_TREND_SESSIONS).sum()


def zt_links(book: Book, days: Sequence[date]) -> tuple[pd.DataFrame, dict[date, Missing]]:
    """Price 15:00-to-15:00 links in their entry-selected contracts, indexed by end clock."""
    links = [math.nan]
    missing: dict[date, Missing] = {}
    for start, end in pairwise(days):
        trade = long_trade(book, Holding(end, start, end, DAILY))
        if isinstance(trade, Missing):
            missing[end] = trade
        links.append(trade.pnl.gross_pbps if isinstance(trade, Trade) else math.nan)
    times = pd.DatetimeIndex([clock_utc(day, DAILY) for day in days])
    return pd.DataFrame({"link_pbps": links}, index=times), missing


def zt_trend(
    book: Book, calendar: Calendar, latest_entry: date
) -> tuple[dict[date, float], dict[date, Missing]]:
    """Compute the C2 trend through the latest study entry and retain unpriceable links."""
    days = calendar.days[: calendar.index[latest_entry] + 1]
    frame, missing = zt_links(book, days)
    assert_causal(zt_trend_factor, frame)
    return dict(zip(days, map(float, zt_trend_factor(frame)), strict=True)), missing


def missing_trend_links(
    calendar: Calendar, entry: date, gaps: dict[date, Missing]
) -> list[Missing]:
    """Explain an incomplete trend using the 20 link end dates through entry, inclusive."""
    stop = calendar.index[entry]
    if stop < ZT_TREND_SESSIONS:
        return [Missing("insufficient_20_trading_day_zt_history", entry, "ZT")]
    days = calendar.days[stop - ZT_TREND_SESSIONS + 1 : stop + 1]
    missing = [gaps[day] for day in days if day in gaps]
    assert missing
    return missing


def refinement_spec(root: str, window: str) -> Json:
    """Describe one of the four refinement candidates declared in REPORT.md."""
    first, last = H1_WINDOWS[window]
    return {
        "id": f"R2/{root}/{window}",
        "root": root,
        "return_days": window,
        "entry_offset": first - 1,
        "exit_offset": last,
        "clock_et": "15:00",
        "eligible": "scheduled FOMC meetings on the qualified trading calendar",
        "position": "Long one contract when the ZT trend is strictly positive. Otherwise flat.",
        "feature": {
            "root": "ZT",
            "lookback_trading_days": ZT_TREND_SESSIONS,
            "method": "sum of gross one-session price-bps returns, all links required",
            "threshold_pbps": 0,
            "end": "15:00 ET on T-2 inclusive",
        },
        "contract_rule": "Each hold and ZT link uses its entry front unless first notice "
        "is on or before exit, in which case it uses its entry second. First notice is the "
        "last business day of the month before expiration. Both marks use the selected contract.",
        "mark_rule": "Close of the last one-minute bar starting strictly before the clock, "
        "including the day's last trade on an early close.",
        "cost_ticks": 1.0,
        "stress_cost_ticks": STRESS_TICK_MULTIPLIER,
        "fee_usd": FEE_USD,
        "missing_data": "Go flat and log the reason if the trend is unavailable. "
        "Exclude and log unpriceable trades.",
    }


def refinement_events(
    book: Book,
    calendar: Calendar,
    meetings: Sequence[Meeting],
    zt_returns: dict[date, float],
    zt_gaps: dict[date, Missing],
    *,
    window: str,
    key: str,
) -> tuple[list[RefinementEvent], list[Json]]:
    """Take the conditional long at the entry clock and retain flats as zero outcomes."""
    rows, exclusions = [], []
    for meeting in meetings:
        hold = meeting_holding(calendar, meeting.day, window, DAILY)
        if isinstance(hold, Missing):
            exclusions.append(exclusion(key, meeting.day, hold))
            continue
        move = zt_returns[hold.start]
        trade = None
        if not math.isfinite(move):
            exclusions.extend(
                {**exclusion(key, meeting.day, gap), "disposition": "flat"}
                for gap in missing_trend_links(calendar, hold.start, zt_gaps)
            )
        elif move > 0:
            outcome = long_trade(book, hold)
            if isinstance(outcome, Missing):
                exclusions.append(exclusion(key, meeting.day, outcome))
                continue
            trade = outcome
        pnl = Pnl(0.0, 0.0, 0.0, DURATION[book.root]) if trade is None else trade.pnl
        rows.append(RefinementEvent(hold, move, trade, pnl))
    return rows, exclusions


def refinement_summary(rows: Sequence[RefinementEvent]) -> Json:
    """Report the opportunity and trade returns in price and yield bp under both cost models."""
    outcomes = [row.pnl for row in rows]
    stressed = [
        replace(pnl, tick_cost_pbps=pnl.tick_cost_pbps * STRESS_TICK_MULTIPLIER) for pnl in outcomes
    ]
    traded = [i for i, row in enumerate(rows) if row.trade is not None]
    stressed_stats = pnl_summary(stressed)
    stressed_loo = loo_t(np.asarray([pnl.net_pbps for pnl in stressed]))
    return {
        **pnl_summary(outcomes),
        "n_traded": len(traded),
        "n_flat": len(rows) - len(traded),
        "n_flat_trend_unavailable": sum(not math.isfinite(r.zt_trend_pbps) for r in rows),
        "per_trade": pnl_summary([outcomes[i] for i in traded]),
        "tick_cost_1_5x": {
            **stressed_stats,
            "per_trade": pnl_summary([stressed[i] for i in traded]),
            "minimum_leave_one_out_nw_t": (
                min(stressed_loo)
                if stressed_loo and all(map(math.isfinite, stressed_loo))
                else math.nan
            ),
        },
    }


def refinement_concentration(rows: Sequence[RefinementEvent]) -> Json:
    """Show C5 both across eligible meetings and conditional on taking the long."""
    trades = [r for r in rows if r.trade is not None]
    return {
        **concentration([r.holding.day for r in rows], [r.pnl.net_pbps for r in rows]),
        "per_trade": concentration(
            [r.holding.day for r in trades], [r.pnl.net_pbps for r in trades]
        ),
    }


def refinement_rows(rows: Sequence[RefinementEvent]) -> list[Json]:
    """Record entry-observable trend, direction and derived results without raw marks."""
    return [
        {
            "event_date": row.holding.day.isoformat(),
            "entry_date": row.holding.start.isoformat(),
            "exit_date": row.holding.end.isoformat(),
            "zt_20day_sum_pbps": row.zt_trend_pbps,
            "side": int(row.trade is not None),
            "contract": row.trade.entry.contract[1] if row.trade is not None else None,
            "net_pbps": row.pnl.net_pbps,
            "net_bp": row.pnl.net_bp,
            "cost_pbps": row.pnl.cost_pbps,
        }
        for row in rows
    ]


def refinement_rank(trial: Json) -> tuple[float, int, int, str]:
    """Order development trials by stressed worst omission, breadth, exit and ID."""
    score = float(trial["selection_score"])
    return (
        -score if math.isfinite(score) else math.inf,
        -int(trial["development"]["n_traded"]),
        int(trial["parameters"]["exit_offset"]),
        str(trial["id"]),
    )


def analyze_refinement(
    books: dict[str, Book],
    calendar: Calendar,
    meetings: Sequence[Meeting],
    windows: Sequence[Window],
    *,
    zt_returns: dict[date, float],
    zt_gaps: dict[date, Missing],
) -> tuple[Json, list[Json], RefinementEvent]:
    """Rank the declared grid in development before pricing the winner in seen validation."""
    development = [event for event in meetings if windows[0].has(event.day)]
    candidates: list[Json] = []
    samples: dict[str, list[RefinementEvent]] = {}
    exclusions: list[Json] = []
    for root in REFINEMENT_ROOTS:
        for window in REFINEMENT_WINDOWS:
            spec = refinement_spec(root, window)
            key = str(spec["id"])
            rows, missing = refinement_events(
                books[root], calendar, development, zt_returns, zt_gaps, window=window, key=key
            )
            exclusions.extend(missing)
            samples[key] = rows
            summary = refinement_summary(rows)
            candidates.append(
                {
                    "id": key,
                    "parameters": spec,
                    "development": summary,
                    "selection_score": summary["tick_cost_1_5x"]["minimum_leave_one_out_nw_t"],
                }
            )
    ranked = sorted(candidates, key=refinement_rank)
    selected = ranked[0]
    if not math.isfinite(selected["selection_score"]):
        msg = "No refinement candidate has a defined stressed development leave-one-out score"
        raise ValueError(msg)
    for rank, trial in enumerate(ranked, 1):
        trial["development_rank"] = rank
        trial["selected"] = rank == 1
    spec = selected["parameters"]
    dev_rows = samples[selected["id"]]
    val_rows, missing = refinement_events(
        books[spec["root"]],
        calendar,
        [event for event in meetings if windows[1].has(event.day)],
        zt_returns,
        zt_gaps,
        window=spec["return_days"],
        key=selected["id"],
    )
    exclusions.extend(missing)
    for sample, rows in zip(windows, (dev_rows, val_rows), strict=True):
        assert all(sample.has(row.holding.start) and sample.has(row.holding.end) for row in rows)
    return (
        {
            "spec": spec,
            "variants_searched": candidates,
            "n_variants_searched": len(candidates),
            "development": selected["development"],
            "validation": refinement_summary(val_rows),
            "validation_previously_seen": True,
            "selection_rule": "Largest minimum development Newey-West t across single-meeting "
            "omissions at 1.5 ticks plus the fee per round trip, with flats at zero. Ties favor "
            "more trades, earlier exit, then ascending ID.",
            "concentration": {
                "development": refinement_concentration(dev_rows),
                "validation": refinement_concentration(val_rows),
            },
            "events": {
                "development": refinement_rows(dev_rows),
                "validation": refinement_rows(val_rows),
            },
            "why_a_desk_would_trade_it": "The ZT trend gates duration exposure in the direction "
            "the short end has already repriced. Entry and exit use a scheduled clock, a single "
            "listed future and no trade on missing trend history. The design is exploratory and "
            "its execution and later-event returns still need confirmation.",
        },
        exclusions,
        next(row for row in dev_rows if row.trade is not None),
    )


def contrast(
    key: str,
    params: Json,
    paired: Sequence[tuple[H1Event, bool]],
) -> Test:
    """Test the two-sided net-price-bps gap with Bartlett HAC over the event sequence."""
    yes = [row for row, included in paired if included]
    no = [row for row, included in paired if not included]
    means = h1_summary(yes), h1_summary(no)
    hi, lo = (float(summary["mean_net_pbps"]) for summary in means)
    gap = hi - lo
    n = len(paired)
    lag = nw_lag(n)
    se = math.nan
    if min(len(yes), len(no)) > 1:
        scores = np.asarray(
            [
                (row.pnl.net_pbps - hi) / len(yes)
                if included
                else -(row.pnl.net_pbps - lo) / len(no)
                for row, included in paired
            ]
        )
        se = nw_se(scores, lag)
    t, p, ci = inference(gap, se, n - 2, two_sided=True)
    result = {
        "n_events": n,
        "nw_t": t,
        "nw_lag": lag,
        "gap_net_pbps": gap,
        "gap_ci95_pbps": ci,
        "true": means[0],
        "false": means[1],
    }
    return Test(key, params, result, p)


def conditioners(
    calendar: Calendar,
    events: dict[date, Meeting],
    primary: Sequence[H1Event],
    zt_returns: dict[date, float],
    zt_gaps: dict[date, Missing],
) -> tuple[list[Test], list[Json], dict[date, float]]:
    """Compare the four registered H1 groups using features observable by entry."""
    press: list[tuple[H1Event, bool]] = []
    trend: list[tuple[H1Event, bool]] = []
    history: dict[date, float] = {}
    excluded: list[Json] = []
    for row in primary:
        day = row.holding.day
        if day.year >= 2011:
            press.append((row, events[day].press is not None))
        else:
            excluded.append(exclusion("H-F2", day, Missing("outside_2011_to_2018", day)))
        entry = row.holding.start
        move = zt_returns[entry]
        if math.isfinite(move):
            history[day] = move
            trend.append((row, move > 0))
        else:
            excluded.extend(
                exclusion("H-F3", day, gap) for gap in missing_trend_links(calendar, entry, zt_gaps)
            )
    tests = [
        contrast(
            "H-F1",
            {"feature": "SEP", "true": "SEP", "false": "no SEP"},
            [(r, events[r.holding.day].sep) for r in primary],
        ),
        contrast("H-F2", {"feature": "press conference", "years": [2011, 2018]}, press),
        contrast(
            "H-F3",
            {
                "feature": "sum of 20 one-session ZT returns",
                "threshold_pbps": 0,
                "ends": "15:00 ET on the H1 entry session (T-2)",
            },
            trend,
        ),
        contrast(
            "H-F4",
            {"feature": "EOM-1 overlap"},
            [(r, calendar.overlaps_eom(r.holding.start, r.holding.end)) for r in primary],
        ),
    ]
    return tests, excluded, history


def deflated_sharpe(grid: Sequence[Test], adjusted: Sequence[Json]) -> Json:
    """Compute the Bailey and López de Prado DSR using grid Sharpe dispersion and family size."""
    pairs = [(test, test.returns) for test in grid if test.returns is not None]
    sharpes = [
        (test, values, float(values.mean() / values.std(ddof=1)))
        for test, values in pairs
        if len(values) > 1 and np.ptp(values) > 0
    ]
    n = len(adjusted)
    assert len(sharpes) == len(grid)
    assert n > 1
    best, sample, sr = max(sharpes, key=lambda cell: cell[2])
    var = float(np.var([value for _, _, value in sharpes], ddof=1))
    gamma = float(np.euler_gamma)
    null_max = math.sqrt(var) * (
        (1 - gamma) * stats.norm.ppf(1 - 1 / n) + gamma * stats.norm.ppf(1 - 1 / (n * math.e))
    )
    skew = float(stats.skew(sample, bias=False))
    kurtosis = float(stats.kurtosis(sample, fisher=False, bias=False))
    z = (
        (sr - null_max)
        * math.sqrt(len(sample) - 1)
        / math.sqrt(1 - skew * sr + (kurtosis - 1) * sr * sr / 4)
    )
    return {
        "id": best.key,
        "n_events": len(sample),
        "n_trials": n,
        "family_n": n,
        "n_cell_sharpes": len(sharpes),
        "per_event_sharpe": sr,
        "cross_sectional_per_event_sharpe_variance": var,
        "expected_max_null_per_event_sharpe": float(null_max),
        "skew": skew,
        "pearson_kurtosis": kurtosis,
        "probability": float(stats.norm.cdf(z)),
        "holm_p": next(row["holm_p"] for row in adjusted if row["id"] == best.key),
    }


def load_bls(path: Path) -> list[tuple[pd.Timestamp, str]]:
    """Read timezone-aware timestamps for BLS payroll and CPI releases."""
    with path.open(newline="") as input_file:
        return sorted(
            (clock_utc(date.fromisoformat(row["date"]), minute(row["time_et"])), row["event"])
            for row in csv.DictReader(input_file)
            if row["event"] in ("empsit", "cpi")
        )


def without_bls(
    rows: Sequence[H1Event],
    releases: Sequence[tuple[pd.Timestamp, str]],
) -> tuple[list[H1Event], list[Json]]:
    """Drop a meeting if a payroll or CPI release occurred inside its clock-to-clock hold."""
    kept, excluded = [], []
    for row in rows:
        hold = row.holding
        start, end = clock_utc(hold.start, hold.clock), clock_utc(hold.end, hold.clock)
        hits = [
            {"date_et": ts.tz_convert(NY).date().isoformat(), "event": name}
            for ts, name in releases
            if start <= ts < end
        ]
        if hits:
            record = exclusion(
                "H1/robustness/excluding_bls",
                hold.day,
                Missing("payroll_or_cpi_inside_holding_period", hold.day),
            )
            excluded.append({**record, "releases": hits})
        else:
            kept.append(row)
    return kept, excluded


def h1_robustness(
    primary: dict[str, list[H1Event]],
    later_clock: Sequence[H1Event],
    releases: Sequence[tuple[pd.Timestamp, str]],
    windows: Sequence[Window],
) -> tuple[Json, list[Json]]:
    """Tabulate year, rate era, cost stress, macro-release exclusions and the later clock."""
    output: Json = {}
    excluded: list[Json] = []
    for window in windows:
        rows = primary[window.name]
        years = sorted({row.holding.day.year for row in rows})
        without, skipped = without_bls(rows, releases)
        excluded.extend(skipped)
        output[window.name] = {
            "by_year": {
                str(y): h1_summary([r for r in rows if r.holding.day.year == y]) for y in years
            },
            "tick_cost_1_5x": h1_summary(rows, 1.5),
            "excluding_bls_payroll_cpi": h1_summary(without),
            "clock_16_et": h1_summary([r for r in later_clock if window.has(r.holding.day)]),
            "n_removed_bls": len(skipped),
        }
    dev = primary["development"]
    output["development"]["2010_2015"] = h1_summary([r for r in dev if r.holding.day.year <= 2015])
    output["development"]["2016_2018"] = h1_summary([r for r in dev if r.holding.day.year >= 2016])
    return output, excluded


def correlation_record(observations: Sequence[PressSample]) -> Json:
    """Count complete scheduled pressers and correlate their unpositioned ZN price changes."""
    pairs = [p for row in observations if (p := row.pair()) is not None]
    return {"n": len(pairs), "pearson_r": pearson(pairs)}


def h2_diagnostics(observations: Sequence[PressSample], windows: Sequence[Window]) -> Json:
    """Show statement/presser correlations by year, split and the published liftoff boundary."""
    years = sorted({row.event.day.year for row in observations})
    validation = [row for row in observations if windows[1].has(row.event.day)]
    liftoff = date(2022, 3, 16)
    return {
        "by_year": {
            str(y): correlation_record([r for r in observations if r.event.day.year == y])
            for y in years
        },
        "by_window": {
            w.name: correlation_record([r for r in observations if w.has(r.event.day)])
            for w in windows
        },
        "validation_before_liftoff": correlation_record(
            [r for r in validation if r.event.day < liftoff]
        ),
        "validation_from_liftoff": correlation_record(
            [r for r in validation if r.event.day >= liftoff]
        ),
    }


def gate(decisive: bool | None, evidence: Json) -> Json:
    """Record an observed gate as triggered, passed, or indeterminate with evidence."""
    verdict = "indeterminate" if decisive is None else ("triggered" if decisive else "passed")
    return {"verdict": verdict, "evidence": evidence}


def compare_gate(actual: float, limit: float) -> bool | None:
    """Evaluate the registered nonpositive-mean gate or indicate missing evidence."""
    return actual <= limit if math.isfinite(actual) else None


def holdout_gate(earlier: dict[str, Json]) -> Json:
    """Mark whether the untouched holdout can be reached under the preceding gates."""
    required = [name for name, result in earlier.items() if result["verdict"] != "passed"]
    return {
        "verdict": "not_reached" if required else "not_run",
        "evidence": {"blocking_gates": required, "extract_ends_before_holdout": True},
    }


def kills_h1(development: Json, validation: Json, control: Json, non_eom: Json) -> Json:
    """Apply the four observed H1 gates as written and reserve holdout for the owner."""
    dev_mean, dev_t = float(development["mean_net_pbps"]), float(development["nw_t"])
    val_mean, non_mean = float(validation["mean_net_pbps"]), float(non_eom["mean_net_pbps"])
    control_mean, control_t = float(control["mean_pbps"]), float(control["nw_t"])
    threshold = float(development["mean_gross_pbps"]) / 2
    first = (dev_mean <= 0 or dev_t < 1) if all(map(math.isfinite, (dev_mean, dev_t))) else None
    third = (
        control_mean >= threshold and control_t >= 2
        if all(map(math.isfinite, (control_mean, threshold, control_t)))
        else None
    )
    results = {
        "1_development": gate(
            first,
            {
                "mean_net_pbps": dev_mean,
                "nw_t": dev_t,
                "thresholds": {"mean_net_pbps_strictly_above": 0, "nw_t_at_least": 1},
            },
        ),
        "2_validation": gate(compare_gate(val_mean, 0), {"mean_net_pbps": val_mean}),
        "3_placebo": gate(
            third,
            {
                "other_days_mean_gross_pbps": control_mean,
                "other_days_nw_t": control_t,
                "half_development_fomc_mean_gross_pbps": threshold,
            },
        ),
        "4_month_end": gate(
            compare_gate(non_mean, 0),
            {"n_events": non_eom["n_events"], "mean_net_pbps": non_mean, "nw_t": non_eom["nw_t"]},
        ),
    }
    return {**results, "5_holdout": holdout_gate(results)}


def kills_h2(development: Json, validation: Json) -> Json:
    """Apply the registered H2 sign gates on P&L per traded press conference."""
    results = {}
    for index, (name, row) in enumerate(
        (("development", development), ("validation", validation)), 1
    ):
        value = float(row["mean_net_pbps"])
        results[f"{index}_{name}"] = gate(
            compare_gate(value, 0),
            {
                "mean_net_pbps": value,
                "n_traded": row["n_traded"],
                "mean_net_pbps_per_eligible": row["per_eligible"]["mean_net_pbps"],
            },
        )
    return {**results, "3_holdout": holdout_gate(results)}


def status(gates: Json) -> str:
    """Summarize the observed rejection, pending holdout, or indeterminate gate state."""
    outcomes = {row["verdict"] for row in gates.values()}
    if "triggered" in outcomes:
        return "reject"
    return "indeterminate" if "indeterminate" in outcomes else "awaiting_holdout"


def calendar_crosscheck(path: Path, events: Sequence[Meeting]) -> Json:
    """Cross-check dates against the Federal Reserve archive while keeping USMPD release dates."""
    with path.open(newline="") as input_file:
        official = [row for row in csv.DictReader(input_file) if row["kind"] != "minutes"]
    dates = {event.day.isoformat(): event for event in events}
    official_dates = {row["date"] for row in official}
    return {
        "scheduled_missing_in_fed": [
            s for s, e in dates.items() if e.scheduled and s not in official_dates
        ],
        "unscheduled_only_in_usmpd": [
            s for s, e in dates.items() if not e.scheduled and s not in official_dates
        ],
        "fed_only": [row for row in official if row["date"] not in dates],
        "scheduled_flag_differences_on_shared_dates": [
            row
            for row in official
            if row["date"] in dates and (row["kind"] == "statement") != dates[row["date"]].scheduled
        ],
    }


def verify_bars(
    root: str, bars: pd.DataFrame, roles: dict[date, Roles], windows: Sequence[Window]
) -> Json:
    """Fail on duplicates, bad prices, impossible timestamps or mismatched causal roll roles."""
    ts = bars["ts"]
    ny = ts.dt.tz_convert(NY)
    days = bars["session_date"]
    good_clock = ny.dt.hour.between(11, 16) & ny.dt.second.eq(0) & ny.dt.microsecond.eq(0)
    if (
        bars.empty
        or not ts.is_monotonic_increasing
        or str(ts.dt.tz) != "UTC"
        or not ny.dt.date.eq(days).all()
        or not ny.dt.day_of_week.lt(5).all()
        or not good_clock.all()
        or bars.duplicated(["ts", "instrument_id", "symbol"]).any()
        or not np.isfinite(bars["close"]).all()
        or not bars["close"].gt(0).all()
        or not (windows[0].start <= days.min() <= days.max() <= windows[1].end)
    ):
        msg = f"Invalid, duplicated or out-of-sample one-minute records for {root}"
        raise ValueError(msg)
    cols = ["session_date", "instrument_id", "symbol", "is_front"]
    listed = bars[cols].drop_duplicates()
    for day, ident, symbol, is_front in listed.itertuples(index=False, name=None):
        ref = roles[day].front if is_front else roles[day].second
        if (int(ident), str(symbol)) != ref:
            msg = f"Bar / roll role mismatch for {root} on {day}: {symbol}"
            raise ValueError(msg)
    return {
        "rows": len(bars),
        "first_session": days.min().isoformat(),
        "last_session": days.max().isoformat(),
        "front_rows": int(bars["is_front"].sum()),
        "distinct_dated_contracts": len(listed),
    }


def load_books(
    windows: Sequence[Window],
    events: Sequence[Meeting],
    manifest: Json,
) -> tuple[dict[str, Book], Json]:
    """Load one root at a time and keep only the clock marks used by the registered study."""
    extract = fomc1.study_dir()
    rolls = pd.read_parquet(extract / "rolls.parquet")
    roles = {root: parse_roles(rolls.loc[rolls["root"].eq(root)]) for root in fomc1.ROOTS}
    pairs = {
        contract
        for by_day in roles.values()
        for r in by_day.values()
        for contract in (r.front, r.second)
        if contract is not None
    }
    columns = [
        "instrument_id",
        "raw_symbol",
        "first_seen",
        "last_seen",
        "min_price_increment",
        "expiration",
    ]
    instruments = pd.read_parquet(extract / "instruments.parquet", columns=columns)
    ids = pd.MultiIndex.from_frame(instruments[["instrument_id", "raw_symbol"]])
    relevant = instruments.loc[ids.isin(pairs)]
    if relevant[["expiration", "first_seen", "last_seen"]].isna().any(axis=None):
        msg = "Dated instrument definitions have invalid expiry or lifecycle bounds"
        raise ValueError(msg)
    terms = parse_terms(relevant)
    stats_by_root: Json = {}
    requests: dict[int, set[date] | None] = {
        **special_clocks(events),
        DAILY: None,
        DAILY + 60: None,
    }
    books = {}
    for root in fomc1.ROOTS:
        bars = fomc1.bars_1m(root)
        stats_by_root[root] = verify_bars(root, bars, roles[root], windows)
        assert len(bars) == manifest["counts"][f"bars_1m/{root}"]
        books[root] = Book(root, roles[root], terms, clock_marks(bars, requests))
    by_id = Counter(contract[0] for contract in terms)
    vendor_symbols = (
        instruments.loc[instruments["instrument_id"].isin(by_id)]
        .groupby("instrument_id")["raw_symbol"]
        .nunique()
    )
    return books, {
        "bars": stats_by_root,
        "instrument_ids_with_multiple_symbols_in_roll_map": sum(n > 1 for n in by_id.values()),
        "roll_map_ids_with_multiple_symbols_in_vendor_definitions": int(vendor_symbols.gt(1).sum()),
    }


def h1_rows(rows: Sequence[H1Event], calendar: Calendar) -> list[Json]:
    """Serialize H1 dates, contracts and derived economics without any price levels."""
    records = []
    for row in rows:
        hold, trade = row.holding, row.legs[0]
        records.append(
            {
                "event_date": hold.day.isoformat(),
                "entry_date": hold.start.isoformat(),
                "exit_date": hold.end.isoformat(),
                "contract": trade.entry.contract[1],
                "entry_second_for_first_notice": trade.entry.used_second,
                "month_end_overlap": calendar.overlaps_eom(hold.start, hold.end),
                "gross_pbps": row.pnl.gross_pbps,
                "cost_pbps": row.pnl.cost_pbps,
                "net_pbps": row.pnl.net_pbps,
                "net_bp": row.pnl.net_bp,
            }
        )
    return records


def h2_rows(rows: Sequence[H2Event]) -> list[Json]:
    """Serialize H2 decisions, calendar dates, symbols and derived returns only."""
    records = []
    for row in rows:
        trade, decision = row.trade, row.decision
        pair = row.sample.pair()
        assert pair is not None
        records.append(
            {
                "event_date": row.sample.event.day.isoformat(),
                "contract": trade.entry.contract[1],
                "entry_second_for_first_notice": trade.entry.used_second,
                "side": decision.side,
                "mode": decision.mode,
                "trailing_pairs": decision.n_history,
                "trailing_r": decision.trailing_r,
                "flat_reason": decision.flat_reason,
                "statement_move_pbps": pair[0],
                "presser_move_pbps": pair[1],
                "gross_pbps": trade.pnl.gross_pbps,
                "cost_pbps": trade.pnl.cost_pbps,
                "net_pbps": trade.pnl.net_pbps,
            }
        )
    return records


def age_minutes(day: date, clock: int, mark: Mark) -> int:
    """Count from a mark's bar start to the decision clock; one minute is immediately prior."""
    return int((clock_utc(day, clock) - mark.ts).total_seconds() / 60)


def primary_quality(
    first: Sequence[H1Event],
    second: Sequence[H2Event],
    degraded_dates: set[str],
    book: Book,
    events: dict[date, Meeting],
) -> Json:
    """Audit stale primary marks, notice switches and vendor-degraded holding dates."""
    ages: dict[str, list[tuple[date, int]]] = defaultdict(list)
    h1_degraded, h2_degraded = [], []
    for row in first:
        hold, trade = row.holding, row.legs[0]
        ages["h1_entry"].append((hold.day, age_minutes(hold.start, hold.clock, trade.entry.mark)))
        ages["h1_exit"].append((hold.day, age_minutes(hold.end, hold.clock, trade.exit_mark)))
        degraded = [
            day
            for day in sorted(degraded_dates)
            if hold.start.isoformat() <= day <= hold.end.isoformat()
        ]
        if degraded:
            h1_degraded.append({"event_date": hold.day.isoformat(), "degraded_dates_utc": degraded})
    for presser in second:
        event = events[presser.sample.event.day]
        assert event.press is not None
        trade = presser.trade
        start = price_at(
            book, event.day, trade.entry.contract, event.statement - 10, "pre_statement"
        )
        assert isinstance(start, Mark)
        ages["h2_pre_statement"].append(
            (event.day, age_minutes(event.day, event.statement - 10, start))
        )
        ages["h2_entry"].append((event.day, age_minutes(event.day, event.press, trade.entry.mark)))
        ages["h2_exit"].append(
            (event.day, age_minutes(event.day, event.press + 60, trade.exit_mark))
        )
        if event.day.isoformat() in degraded_dates:
            h2_degraded.append(event.day.isoformat())
    return {
        "mark_ages": {
            phase: {
                "max_minutes_from_bar_start": max(age for _, age in values),
                "older_than_one_minute": [
                    {"event_date": d.isoformat(), "age_minutes": age}
                    for d, age in values
                    if age > 1
                ],
            }
            for phase, values in ages.items()
        },
        "h1_second_for_notice": [
            r.holding.day.isoformat() for r in first if r.legs[0].entry.used_second
        ],
        "h2_second_for_notice": [
            r.sample.event.day.isoformat() for r in second if r.trade.entry.used_second
        ],
        "h1_holds_touching_degraded_utc_date": h1_degraded,
        "h2_dates_marked_degraded": h2_degraded,
    }


def synthetic_checks() -> None:
    """Check strict clock boundaries, same-contract pricing, date keys and H2 sign logic."""
    day = date(2018, 3, 28)
    end = date(2018, 3, 29)
    front, other = (1, "ZNH8"), (1, "ZNM8")
    bars = pd.DataFrame(
        [
            (clock_utc(day, DAILY - 1), day, *front, 100.0),
            (clock_utc(day, DAILY - 1), day, *other, 110.0),
            (clock_utc(day, DAILY), day, *other, 120.0),
            (clock_utc(end, DAILY - 1), end, *other, 111.0),
            (clock_utc(end, DAILY), end, *other, 140.0),
        ],
        columns=["ts", "session_date", "instrument_id", "symbol", "close"],
    )
    good_friday = date(2018, 3, 30)
    assert first_notice(pd.Timestamp("2018-04-30"), {good_friday}) == end
    assert first_notice(pd.Timestamp("2021-06-30"), {date(2021, 5, 31)}) == date(2021, 5, 28)
    terms = {
        front: [Terms(day, end, 0.01, end)],
        other: [
            Terms(date(2008, 3, 28), date(2008, 3, 29), 0.5, end),
            Terms(day, end, 0.02, date(2018, 5, 31)),
        ],
    }
    book = Book(
        "ZN",
        {day: Roles(front, other), end: Roles(other, None)},
        terms,
        clock_marks(bars, {DAILY: None}),
    )
    before, at = enter(book, day, day, DAILY), long_trade(book, Holding(end, day, end, DAILY))
    assert isinstance(before, Entry)
    assert before.contract == front
    assert isinstance(at, Trade)
    assert at.entry.used_second
    assert at.entry.contract == other
    assert (at.entry.mark.points, at.exit_mark.points, at.entry.tick_points) == (110, 111, 0.02)
    assert math.isclose(at.pnl.gross_pbps, 10_000 / 110)
    assert math.isclose(at.pnl.cost_pbps, 225 / 110)
    positive: list[Pair] = [(float(x), float(x)) for x in range(6)]
    negative: list[Pair] = [(float(x), float(-x)) for x in range(6)]
    assert press_decision(1, positive[:5], "regime", 8).side == 0
    assert press_decision(1, [None, *positive], "regime", 8).side == 1
    assert press_decision(1, [*positive, None, None, None], "regime", 8).side == 0
    assert press_decision(1, negative, "regime", 8).side == -1
    assert press_decision(0, negative, "regime", 8).side == 0
    assert press_decision(1, positive[:4], "regime", 4).side == 1


def synthetic_round2_checks() -> None:
    """Verify the weekend blackout, earned-day overlap and inclusive 20-link sum."""
    days = pd.bdate_range("2021-01-25", "2021-02-05").date.tolist()
    calendar = trading_calendar(
        pd.DataFrame(
            {"session_date": days, "regular": True, "n_bars": 360, "last_hm_own_date": "16:59"}
        )
    )
    saturday = Meeting(date(2021, 1, 30), 14 * 60, False, False, None)
    beyond_extract = replace(saturday, day=date(2021, 2, 6))
    assert statement_blackout(calendar, [saturday, beyond_extract]) == {
        i: ["2021-01-30"] for i in range(3, 8)
    }
    assert not calendar.overlaps_eom(days[0], days[1])
    assert calendar.overlaps_eom(days[1], days[2])
    assert not calendar.overlaps_eom(days[4], days[5])

    links = [math.nan, *map(float, range(1, ZT_TREND_SESSIONS + 2))]
    trend = zt_trend_factor(pd.DataFrame({"link_pbps": links}))
    assert math.isnan(float(trend.iloc[19]))
    assert trend.iloc[20] == sum(links[1:21])
    assert trend.iloc[21] == sum(links[2:22])
    links[20] = math.nan
    assert zt_trend_factor(pd.DataFrame({"link_pbps": links})).isna().all()


def regime_factor(frame: pd.DataFrame) -> pd.DataFrame:
    """Compute the H2 decisions and correlations on a time-ordered history for assert_causal."""
    history: list[Pair] = []
    records: list[tuple[float, float, float | None]] = []
    for statement, response in frame.itertuples(index=False, name=None):
        if pd.isna(statement):
            records.append((math.nan, math.nan, math.nan))
        else:
            decision = press_decision(float(statement), history, "regime", 8)
            records.append((float(decision.side), float(decision.n_history), decision.trailing_r))
        history.append(
            (float(statement), float(response))
            if pd.notna(statement) and pd.notna(response)
            else None
        )
    return pd.DataFrame(
        records, index=frame.index, columns=["side", "n_history", "trailing_r"], dtype=float
    )


def corrupt_and_check(
    book: Book,
    bars: pd.DataFrame,
    clock: pd.Timestamp,
    requests: dict[int, set[date] | None],
    snapshot: Callable[[Book], object],
) -> int:
    """Verify the entry snapshot after corruption and truncation from the entry minute on."""
    prices = ["open", "high", "low", "close"]
    future = bars["ts"].ge(clock)
    changed = bars.copy(deep=True)
    changed.loc[future, prices] = changed.loc[future, prices] * 2 + 128
    changed.loc[future, "volume"] = changed.loc[future, "volume"] + 1
    baseline = snapshot(book)
    corrupted = replace(book, marks=clock_marks(changed, requests))
    truncated = replace(book, marks=clock_marks(bars.loc[~future], requests))
    assert corrupted.marks != truncated.marks
    assert baseline == snapshot(corrupted) == snapshot(truncated)
    return int(future.sum())


def h1_probe(book: Book, bars: pd.DataFrame, row: H1Event) -> Json:
    """Check H1's scheduled instruction and pre-entry mark on a real meeting."""
    hold = row.holding

    def snapshot(candidate: Book) -> tuple[Entry | Missing, int]:
        entry = enter(candidate, hold.start, hold.end, hold.clock)
        return entry, int(isinstance(entry, Entry))

    assert snapshot(book) == (row.legs[0].entry, 1)
    n = corrupt_and_check(
        book,
        bars,
        clock_utc(hold.start, hold.clock),
        {hold.clock: {hold.start, hold.end}},
        snapshot,
    )
    return {
        "event_date": hold.day.isoformat(),
        "entry_clock_utc": clock_utc(hold.start, hold.clock).isoformat(),
        "contract": row.legs[0].entry.contract[1],
        "used_second": row.legs[0].entry.used_second,
        "side": 1,
        "bars_corrupted": n,
    }


def h2_probe(
    book: Book,
    bars: pd.DataFrame,
    calendar: Calendar,
    meetings: Sequence[Meeting],
    row: H2Event,
) -> Json:
    """Rebuild the raw inputs and the causal H2 decision around a real meeting."""
    event = row.sample.event
    assert event.press is not None
    prior = [meeting for meeting in meetings if meeting.day < event.day][-8:]

    def snapshot(candidate: Book) -> tuple[PressEntry, Decision]:
        inputs = press_entry(candidate, event)
        assert isinstance(inputs, PressEntry)
        history = [observe_press(candidate, past, calendar).pair() for past in prior]
        return inputs, press_decision(inputs.statement_pbps, history, "regime", 8)

    assert snapshot(book) == (row.sample.signal, row.decision)
    n = corrupt_and_check(
        book, bars, clock_utc(event.day, event.press), {**special_clocks([*prior, event])}, snapshot
    )
    return {
        "event_date": event.day.isoformat(),
        "entry_clock_utc": clock_utc(event.day, event.press).isoformat(),
        "contract": row.trade.entry.contract[1],
        "side": row.decision.side,
        "mode": row.decision.mode,
        "bars_corrupted": n,
    }


def refinement_trend_probe(book: Book, calendar: Calendar, chosen: RefinementEvent) -> Json:
    """Freeze the C2 trend and its long instruction under raw ZT future-bar changes."""
    hold = chosen.holding
    stop = calendar.index[hold.start]
    days = calendar.days[stop - ZT_TREND_SESSIONS : stop + 2]
    clock = clock_utc(hold.start, DAILY)

    def snapshot(candidate: Book) -> tuple[float, bool]:
        links, _ = zt_links(candidate, days)
        move = float(zt_trend_factor(links).loc[clock])
        return move, move > 0

    move, long = snapshot(book)
    assert long
    assert math.isclose(move, chosen.zt_trend_pbps, abs_tol=1e-10)
    count = corrupt_and_check(book, fomc1.bars_1m("ZT"), clock, {DAILY: set(days)}, snapshot)
    return {
        "event_date": hold.day.isoformat(),
        "entry_clock_utc": clock.isoformat(),
        "zt_20day_sum_pbps": move,
        "side": int(long),
        "bars_corrupted": count,
    }


def causal_checks(
    books: dict[str, Book],
    calendar: Calendar,
    h1: Sequence[H1Event],
    h2: Sequence[H2Event],
    observations: Sequence[PressSample],
    *,
    refinement_root: str,
    refinement: RefinementEvent,
) -> Json:
    """Verify the clock fits and freeze H1 and H2 decisions against raw future-bar corruption."""
    synthetic_checks()
    synthetic_round2_checks()
    bars = fomc1.bars_1m("ZN")
    targets_h1: dict[bool, H1Event] = {}
    for row in h1:
        targets_h1.setdefault(row.legs[0].entry.used_second, row)
    targets_h2: dict[str, H2Event] = {}
    for event in h2:
        targets_h2.setdefault(event.decision.mode, event)
    rows: list[tuple[float, float]] = []
    clocks = []
    for sample in observations:
        pair = sample.pair()
        assert sample.event.press is not None
        clocks.append(clock_utc(sample.event.day, sample.event.press))
        rows.append(pair if pair is not None else (math.nan, math.nan))
    frame = pd.DataFrame(
        rows, index=pd.DatetimeIndex(clocks), columns=["statement_pbps", "response_pbps"]
    )
    assert_causal(regime_factor, frame)
    meetings = [sample.event for sample in observations]
    assert refinement.trade is not None
    traded_bars = bars if refinement_root == "ZN" else fomc1.bars_1m(refinement_root)
    refinement_entry = h1_probe(
        books[refinement_root],
        traded_bars,
        H1Event(refinement.holding, (refinement.trade,), refinement.pnl),
    )
    return {
        "synthetic_clock_notice_cost_and_sign": "passed",
        "synthetic_blackout_overlap_and_zt_sum": "passed",
        "h2_regime_assert_causal": "passed",
        "h_f3_zt_trend_assert_causal": "passed",
        "h1_raw_future_bar_probes": [h1_probe(books["ZN"], bars, r) for r in targets_h1.values()],
        "h2_raw_future_bar_probes": [
            h2_probe(books["ZN"], bars, calendar, meetings, r) for r in targets_h2.values()
        ],
        "refinement_raw_future_bar_probes": {
            "zt_trend": refinement_trend_probe(books["ZT"], calendar, refinement),
            "traded_contract_entry": refinement_entry,
        },
        "held_fixed": "published schedule, dated specifications and prior-volume session roles",
    }


def overlap_groups(calendar: Calendar, rows: Sequence[H1Event]) -> Json:
    """Summarize H1 separately for overlaps and non-overlaps with EOM-1's return days."""
    classified = [(row, calendar.overlaps_eom(row.holding.start, row.holding.end)) for row in rows]
    return {
        label: {
            **(summary := h1_summary([r for r, present in classified if present == flag])),
            "n": summary["n_events"],
        }
        for label, flag in (("overlapping", True), ("non_overlapping", False))
    }


def h1_window_results(
    book: Book,
    calendar: Calendar,
    all_events: Sequence[Meeting],
    windows: Sequence[Window],
    holds: dict[str, list[H1Event]],
) -> tuple[Json, list[Json]]:
    """Produce H1's diagnostics by window and retain each unpriced mark or control."""
    event_dates = {event.day: event for event in all_events}
    active = [event for event in all_events if any(window.has(event.day) for window in windows)]
    forbidden = statement_blackout(calendar, active)
    sections: Json = {
        name: {} for name in ("decomposition", "placebo", "month_end_overlap", "path_profile")
    }
    exclusions = []
    for window in windows:
        name = window.name
        rows = holds[name]
        assert all(window.has(row.holding.start) and window.has(row.holding.end) for row in rows)
        sections["decomposition"][name], missing = decomposition(
            book, calendar, event_dates, rows, f"H1/decomposition/{name}"
        )
        exclusions.extend(missing)
        sections["placebo"][name], missing = placebo(book, calendar, forbidden, window, rows)
        exclusions.extend(missing)
        sections["month_end_overlap"][name] = overlap_groups(calendar, rows)
        sections["path_profile"][name], missing = path_profile(
            book, calendar, rows, f"H1/path/{name}"
        )
        exclusions.extend(missing)
    return sections, exclusions


def analyze_h1(
    books: dict[str, Book],
    calendar: Calendar,
    events: list[Meeting],
    scheduled: list[Meeting],
    windows: Sequence[Window],
    *,
    releases: Sequence[tuple[pd.Timestamp, str]],
    zt_returns: dict[date, float],
    zt_gaps: dict[date, Missing],
) -> tuple[Json, list[H1Event], list[Json]]:
    """Run H1, its fixed falsifications, 35 secondary strategy cells and four contrasts."""
    primary, exclusions = h1_events(
        books, calendar, scheduled, "ZN", PRIMARY_WINDOW, clock=DAILY, key=f"H1/ZN/{PRIMARY_WINDOW}"
    )
    holds = {w.name: [r for r in primary if w.has(r.holding.day)] for w in windows}
    summaries = {name: h1_summary(rows) for name, rows in holds.items()}
    dev = holds["development"]
    event_map = {event.day: event for event in scheduled}
    tests, missing = h1_grid(books, calendar, [e for e in scheduled if windows[0].has(e.day)], dev)
    exclusions.extend(missing)
    groups, missing, zt_history = conditioners(calendar, event_map, dev, zt_returns, zt_gaps)
    exclusions.extend(missing)
    family = holm(tests + groups)
    later, missing = h1_events(
        books,
        calendar,
        scheduled,
        "ZN",
        PRIMARY_WINDOW,
        clock=DAILY + 60,
        key="H1/robustness/16_et",
    )
    exclusions.extend(missing)
    robustness, dropped = h1_robustness(holds, later, releases, windows)
    exclusions.extend(dropped)
    sections, missing = h1_window_results(books["ZN"], calendar, events, windows, holds)
    exclusions.extend(missing)
    gates = kills_h1(
        summaries["development"],
        summaries["validation"],
        sections["placebo"]["development"]["other_days"],
        sections["month_end_overlap"]["development"]["non_overlapping"],
    )
    return (
        {
            **summaries,
            **sections,
            "secondary": family[: len(tests)],
            "conditioners": {group["id"]: group for group in family[len(tests) :]},
            "robustness": robustness,
            "kill_criteria": gates,
            "status": status(gates),
            "deflated_sharpe_best": deflated_sharpe(tests, family),
            "concentration": {
                name: concentration([r.holding.day for r in rows], [r.pnl.net_pbps for r in rows])
                for name, rows in holds.items()
            },
            "primary_events": {name: h1_rows(rows, calendar) for name, rows in holds.items()},
            "h_f3_inputs": [
                {"event_date": day.isoformat(), "prior_20_trading_day_zt_return_pbps": move}
                for day, move in zt_history.items()
            ],
        },
        primary,
        exclusions,
    )


def analyze_h2(
    books: dict[str, Book],
    calendar: Calendar,
    press: list[Meeting],
    windows: Sequence[Window],
) -> tuple[Json, list[H2Event], list[PressSample], list[Json]]:
    """Run H2 across both windows with causal history, and its 47-cell development family."""
    zn = [observe_press(books["ZN"], event, calendar) for event in press]
    primary, exclusions = h2_events("ZN", zn, "regime", 60, 8, key="H2/ZN/regime/60")
    rows = {w.name: [row for row in primary if w.has(row.sample.event.day)] for w in windows}
    summaries = {name: press_summary(sample) for name, sample in rows.items()}
    unconditional_by_window: Json = {}
    dev_controls: dict[str, list[H2Event]] = {}
    for rule in H2_RULES[1:]:
        control, missing = h2_events("ZN", zn, rule, 60, 8, key=f"H2/ZN/{rule}/60")
        exclusions.extend(missing)
        dev_controls[rule] = [row for row in control if windows[0].has(row.sample.event.day)]
        unconditional_by_window[rule] = {
            w.name: press_summary([row for row in control if w.has(row.sample.event.day)])
            for w in windows
        }
    dev_observations = {
        root: [
            observe_press(books[root], event, calendar)
            for event in press
            if windows[0].has(event.day)
        ]
        for root in H2_ROOTS
        if root != "ZN"
    }
    dev_observations["ZN"] = [row for row in zn if windows[0].has(row.event.day)]
    tests, skipped = h2_grid(dev_observations, rows["development"], dev_controls)
    exclusions.extend(skipped)
    corr = h2_diagnostics(zn, windows)
    gates = kills_h2(summaries["development"], summaries["validation"])
    return (
        {
            **summaries,
            "correlation_by_year": corr["by_year"],
            "correlation_diagnostics": corr,
            "unconditional": unconditional_by_window,
            "secondary": holm(tests),
            "kill_criteria": gates,
            "status": status(gates),
            "primary_events": {name: h2_rows(sample) for name, sample in rows.items()},
            "robustness": {
                name: {
                    "tick_cost_1_5x": press_summary(sample, 1.5),
                    "by_year": {
                        str(y): press_summary([r for r in sample if r.sample.event.day.year == y])
                        for y in sorted({r.sample.event.day.year for r in sample})
                    },
                }
                for name, sample in rows.items()
            },
        },
        primary,
        zn,
        exclusions,
    )


def sample_events(
    events: Sequence[Meeting],
    windows: Sequence[Window],
    holdout: Window,
) -> tuple[list[Meeting], list[Meeting], list[Json]]:
    """Keep the registered scheduled samples and explain all calendar ineligibility."""
    scheduled, press, excluded = [], [], []
    for event in events:
        if not any(w.has(event.day) for w in windows):
            reason = "holdout_reserved" if holdout.has(event.day) else "outside_study_dates"
            excluded.append(exclusion("H1 and H2", event.day, Missing(reason, event.day)))
        elif not event.scheduled:
            excluded.append(
                exclusion("H1 and H2", event.day, Missing("unscheduled_statement", event.day))
            )
        else:
            scheduled.append(event)
            if event.press is not None:
                press.append(event)
            else:
                excluded.append(
                    exclusion("H2", event.day, Missing("no_scheduled_press_conference", event.day))
                )
    return scheduled, press, excluded


def read_windows(config: Path, manifest: Json) -> tuple[list[Window], Window]:
    """Verify the market-data cutoff and derive inclusive development and validation bounds."""
    with (config / "holdouts.toml").open("rb") as src:
        raw = tomllib.load(src)["fomc1"]
    names = ("development", "validation", "holdout")
    if (
        manifest["study"] != "FOMC-1"
        or manifest["windows"] != raw
        or manifest["span"] != [raw["development"][0], raw["holdout"][0]]
    ):
        msg = "FOMC-1 manifest does not match the registered, holdout-redacted study"
        raise ValueError(msg)
    windows = [Window(name, *map(date.fromisoformat, raw[name])) for name in names]
    assert windows[0].end < windows[1].start <= windows[1].end < windows[2].start
    return windows[:2], windows[2]


def audit_quality(
    config: Path, windows: Sequence[Window], sessions: pd.DataFrame
) -> tuple[Json, set[str]]:
    """Summarize the qualification rule and in-sample vendor flags, without reading other data."""
    start, end = windows[0].start.isoformat(), windows[1].end.isoformat()
    extract = fomc1.study_dir()
    condition = pd.read_parquet(
        extract / "dataset_condition.parquet",
        columns=["date", "condition"],
        filters=[("date", ">=", start), ("date", "<=", end)],
    )
    degraded = set(condition.loc[condition["condition"].eq("degraded"), "date"])
    with (extract / "quality.csv").open(newline="") as file:
        flags = [
            row
            for row in csv.DictReader(file)
            if row["date_from"] <= end and row["date_to"] >= start
        ]
    quality_day = "2014-10-03"
    bar_session = date.fromisoformat(quality_day) in set(sessions["session_date"])
    return {
        "calendar_crosscheck_source": str(config.name + "/calendars/fomc_dates.csv"),
        "session_rows": len(sessions),
        "sessions_not_regular": int((~sessions["regular"]).sum()),
        "regular_but_last_bar_before_13_et": int(
            (sessions["regular"] & sessions["last_hm_own_date"].lt("13:00")).sum()
        ),
        "vendor_condition_counts": dict(Counter(condition["condition"])),
        "extract_quality_flags": flags,
        "2014_10_03_vendor_condition": condition.loc[
            condition["date"].eq(quality_day), "condition"
        ].item(),
        "2014_10_03_in_session_table": bar_session,
    }, degraded


def build_results(config: Path) -> Json:
    """Recompute the amended study and declared refinement using only the redacted sample."""
    manifest = fomc1.manifest()
    windows, holdout = read_windows(config, manifest)
    all_events = meeting_calendar(config / "calendars" / "fomc_events.csv")
    scheduled, press, exclusions = sample_events(all_events, windows, holdout)
    sessions = fomc1.sessions()
    assert len(sessions) == manifest["counts"]["sessions"]
    assert (
        windows[0].start
        <= sessions["session_date"].min()
        <= sessions["session_date"].max()
        <= windows[1].end
    )
    calendar = trading_calendar(sessions)
    books, roll_audit = load_books(windows, scheduled, manifest)
    last_meeting = max(calendar.index[e.day] for e in scheduled if e.day in calendar.index)
    zt_returns, zt_gaps = zt_trend(books["ZT"], calendar, calendar.days[last_meeting - 2])
    refinement, refinement_exclusions, probe = analyze_refinement(
        books, calendar, scheduled, windows, zt_returns=zt_returns, zt_gaps=zt_gaps
    )
    releases = load_bls(config / "events" / "us_bls_0830_2009_2026.csv")
    h1, multi_day, h1_exclusions = analyze_h1(
        books,
        calendar,
        all_events,
        scheduled,
        windows,
        releases=releases,
        zt_returns=zt_returns,
        zt_gaps=zt_gaps,
    )
    h2, press_events, observations, h2_exclusions = analyze_h2(books, calendar, press, windows)
    data_quality, degraded = audit_quality(config, windows, sessions)
    checks = causal_checks(
        books,
        calendar,
        multi_day,
        press_events,
        observations,
        refinement_root=refinement["spec"]["root"],
        refinement=probe,
    )
    count_h1, count_conditions, count_h2 = (
        len(h1["secondary"]),
        len(h1["conditioners"]),
        len(h2["secondary"]),
    )
    assert (count_h1, count_conditions, count_h2) == (35, 4, 47)
    count_refinement = refinement["n_variants_searched"]
    assert 1 <= count_refinement <= 20
    return {
        "study": "FOMC-1",
        "version": "v1",
        "round": 2,
        "status": h1["status"],
        "n_variants_evaluated": count_h1 + count_conditions + count_h2 + count_refinement,
        "variant_counts": {
            "h1_holm": count_h1 + count_conditions,
            "h2_holm": count_h2,
            "exploratory_strategy_variants": count_refinement,
            "nonfamily_sensitivity_settings": 4,
            "nonfamily_placebo_definitions": 2,
        },
        "windows": manifest["windows"],
        "manifest": manifest,
        "h1": h1,
        "h2": h2,
        "round2_refinement": refinement,
        "calendar_counts": {
            w.name: {
                "h1_scheduled": sum(w.has(e.day) for e in scheduled),
                "h2_scheduled_press_conferences": sum(w.has(e.day) for e in press),
            }
            for w in windows
        },
        "causality": checks,
        "data_quality": {
            **data_quality,
            **roll_audit,
            "qualified_sessions": len(calendar.days),
            "calendar_crosscheck": calendar_crosscheck(
                config / "calendars" / "fomc_dates.csv", all_events
            ),
            **primary_quality(
                multi_day, press_events, degraded, books["ZN"], {e.day: e for e in scheduled}
            ),
        },
        "exclusions": sorted(
            [*exclusions, *h1_exclusions, *h2_exclusions, *refinement_exclusions],
            key=lambda row: (row["event_date"], row["analysis"], row.get("root", "")),
        ),
    }


def trial_row(
    signal: str, key: str, kind: str, window: str, stats_row: Json, *, params: Json | None = None
) -> Json:
    """Write a reproducible study-scoped trial record, including failed or empty tests."""
    return {
        "date": REGISTERED_DATE,
        "signal": signal,
        "version": "v1",
        "id": key,
        "kind": kind,
        "window": window,
        "params": json.dumps(params or {}, sort_keys=True),
        "n_obs": (
            stats_row["n_traded"]
            if signal == "FOMC-1 H2"
            else stats_row.get("n_events", stats_row.get("n"))
        ),
        "mean_net_pbps": stats_row.get("mean_net_pbps"),
        "mean_net_bp": stats_row.get("mean_net_bp"),
        "gap_net_pbps": stats_row.get("gap_net_pbps"),
        "mean_gross_pbps": stats_row.get("mean_gross_pbps", stats_row.get("mean_pbps")),
        "nw_t": stats_row["nw_t"],
        "raw_p": stats_row.get("raw_p", stats_row.get("raw_p_greater")),
        "holm_p": stats_row.get("holm_p"),
    }


def trial_ledger(results: Json) -> list[Json]:
    """List the 86 registered tests, four refinement candidates and separate diagnostics."""
    first, second = results["h1"], results["h2"]
    families = {
        "FOMC-1 H1": [*first["secondary"], *first["conditioners"].values()],
        "FOMC-1 H2": second["secondary"],
    }
    rows = [
        trial_row(signal, trial["id"], "family", "development", trial, params=trial["parameters"])
        for signal, tests in families.items()
        for trial in tests
    ]
    for window in ("development", "validation"):
        rows.append(trial_row("FOMC-1 H1", "H1/ZN/T-1..T+1", "primary", window, first[window]))
        rows.append(trial_row("FOMC-1 H2", "H2/ZN/regime/60", "primary", window, second[window]))
        for key in ("other_days", "excluding_month_end"):
            rows.append(
                trial_row("FOMC-1 H1", key, "gross_placebo", window, first["placebo"][window][key])
            )
        for key in ("tick_cost_1_5x", "excluding_bls_payroll_cpi", "clock_16_et"):
            rows.append(
                trial_row("FOMC-1 H1", key, "robustness", window, first["robustness"][window][key])
            )
        stress = second["robustness"][window]["tick_cost_1_5x"]
        rows.append(trial_row("FOMC-1 H2", "tick_cost_1_5x", "robustness", window, stress))
    refinement = results["round2_refinement"]
    rows.extend(
        trial_row(
            "FOMC-1 H1",
            candidate["id"],
            "round2_exploratory",
            "development",
            candidate["development"],
            params=candidate["parameters"],
        )
        for candidate in refinement["variants_searched"]
    )
    spec = refinement["spec"]
    rows.append(
        trial_row(
            "FOMC-1 H1",
            spec["id"],
            "round2_exploratory",
            "validation",
            refinement["validation"],
            params=spec,
        )
    )
    return rows


def clean(value: Any) -> Any:
    """Convert undefined numerical statistics to JSON null and leave metadata intact."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    return value


def write_results(output: Path, results: Json) -> None:
    """Write deterministic JSON and a separate CSV trial ledger in the study directory."""
    (output / "results.json").write_text(
        json.dumps(clean(results), indent=2, allow_nan=False) + "\n"
    )
    rows = trial_ledger(results)
    with (output / "trials.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(clean(rows))


def render_figures(output: Path, results: Json) -> None:
    """Draw complete-path and chronological P&L figures without emitting raw marks."""
    # Matplotlib discovers its configuration and writes its font cache on import.
    from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: PLC0415
    from matplotlib.figure import Figure  # noqa: PLC0415

    colors = {"development": "#17627a", "validation": "#ad4d28"}
    figure = Figure(figsize=(8.4, 4.2), layout="constrained")
    FigureCanvasAgg(figure)
    ax = figure.subplots()
    ax.axvspan(-2, 1, color="#e4eef1", label="H1 hold")
    ax.axvline(0, color="#495057", lw=0.9, ls="--")
    ax.axhline(0, color="#acb6bd", lw=0.6)
    for name, profile in results["h1"]["path_profile"].items():
        ax.plot(
            profile["trading_day_offset"],
            profile["mean_cumulative_return_pbps"],
            marker="o",
            markersize=3.5,
            color=colors[name],
            lw=2,
            label=f"{name.title()} (n={profile['n_events']})",
        )
    ax.set(
        title="Average ZN price return around scheduled FOMC statements",
        xlabel="Trading sessions relative to statement day (T)",
        ylabel="Gross price bps since T-5 at 15:00 ET",
        xticks=range(-5, 6),
    )
    ax.legend(frameon=False, loc="best", fontsize=9)
    figure.savefig(output / "zn_cumulative_event_path.png", dpi=150)

    figure = Figure(figsize=(10, 6.4), layout="constrained")
    FigureCanvasAgg(figure)
    axes = figure.subplots(2, 2, sharey="row", squeeze=False)
    figure.suptitle("FOMC-1 cumulative net P&L", fontsize=15)
    for i, hypothesis in enumerate(("h1", "h2")):
        for j, (window, color) in enumerate(colors.items()):
            ax = axes[i, j]
            records = results[hypothesis]["primary_events"][window]
            dates = [date.fromisoformat(row["event_date"]) for row in records]
            cumulative = np.cumsum([row["net_pbps"] for row in records])
            ax.axhline(0, color="#acb6bd", lw=0.8)
            ax.step(dates, cumulative, where="post", color=color, lw=1.7, label="ZN primary")
            if hypothesis == "h1":
                refine = results["round2_refinement"]
                selected = refine["events"][window]
                ax.step(
                    [date.fromisoformat(r["event_date"]) for r in selected],
                    np.cumsum([r["net_pbps"] for r in selected]),
                    where="post",
                    color="#434b55",
                    lw=1.5,
                    ls="--",
                    label=f"{refine['spec']['root']} refinement",
                )
                ax.legend(frameon=False, fontsize=8, loc="best")
                label = f"{len(records)} meetings"
            else:
                traded = results[hypothesis][window]["n_traded"]
                label = f"{traded} trades / {len(records)} eligible"
            ax.set(title=f"{hypothesis.upper()} · {window} ({label})", xlabel="Meeting year")
            if j == 0:
                ax.set_ylabel("Cumulative net price bps")
            years = range(dates[0].year, dates[-1].year + 1, 2 if j == 0 else 1)
            ax.set_xticks([date(year, 1, 1) for year in years], [str(year) for year in years])
    figure.savefig(output / "cumulative_net_pnl.png", dpi=150)


def main() -> None:
    """Run the full study, writing the Matplotlib cache under the output directory."""
    output = Path(__file__).resolve().parent
    results = build_results(output.parents[3] / "configs")
    write_results(output, results)
    with TemporaryDirectory(prefix=".mpl-", dir=output) as cache:
        os.environ["MPLCONFIGDIR"] = cache
        render_figures(output, results)


if __name__ == "__main__":
    main()
