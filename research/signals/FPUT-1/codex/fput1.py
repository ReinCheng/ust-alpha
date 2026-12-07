"""FPUT-1 round 1 on the bounded development and validation extract."""

import csv
import json
import math
import os
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from functools import partial
from itertools import groupby, pairwise
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal, TypedDict
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from scipy.stats import t as student_t

from ustalpha.data._duckdb import connect_utc
from ustalpha.eval import desk_cost
from ustalpha.ta.stats import nw_t

START = date(2010, 6, 7)
DEV_END = date(2017, 12, 31)
CUTOFF = date(2021, 12, 31)
SR3_START = date(2018, 6, 1)
SR3_FIRST_QUARTER = 2018 * 4 + 1
HOLD = 60
THRESHOLD = -1.5
NW_LAG = 20
NY = ZoneInfo("America/New_York")
OUTPUT = Path(__file__).resolve().parent
FOMC_CALENDAR = OUTPUT.parents[3] / "configs/calendars/fomc_dates.csv"
DURATION = {"ZT": 1.9, "ZF": 4.1}
WINDOWS = {"development": (START, DEV_END), "validation": (date(2018, 1, 1), CUTOFF)}
REGIMES = {"2010-2015": (2010, 2015), "2016-2018": (2016, 2018), "2019-2021": (2019, 2021)}
OFFSETS = range(-20, 81)

type Vector = npt.NDArray[np.float64]
type BoolVector = npt.NDArray[np.bool_]
type Contract = tuple[int, str]
type Tape = dict[date, Mark]
type StripTape = dict[tuple[date, str], Mark]
type Clock = Literal["front", "later", "strip"]
type OrderCost = Callable[[date, float], float]
type TriggerStatus = Literal["scheduled", "position_open", "after_cutoff", "missing_entry_session"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Mark:
    """Contract and trades observable around the 15:00 New York boundary."""

    contract: Contract
    before: float | None
    fill: float | None
    fill_delay_min: int | None
    later: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Plan:
    """Entry and exit indices on the scored Treasury session calendar."""

    entry: int
    exit: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Trigger:
    """Status of an ES threshold breach at that session's 15:00 New York mark."""

    day: date
    z: float
    status: TriggerStatus
    exit_day: date | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Segment:
    """Contiguous holding in one dated contract, with start index and DV01 weight."""

    start: int
    marks: tuple[Mark | None, ...]
    weight: float = 1.0
    close_order_at: int | None = None

    @property
    def end(self) -> int:
        """Index of the segment's closing mark."""
        return self.start + len(self.marks) - 1

    @property
    def close_index(self) -> int:
        """Index of the order, which can use an earlier mark at a front switch."""
        return self.end if self.close_order_at is None else self.close_order_at


@dataclass(frozen=True, slots=True, kw_only=True)
class EventMask:
    """FOMC coverage on each side of the exact 15:00 New York boundary."""

    before: BoolVector
    after: BoolVector


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One executed or marked trade with daily vectors in yield bp."""

    plan: Plan
    gross_bp: Vector
    net_bp: Vector
    fomc_bp: Vector
    roll_days: tuple[date, ...]
    exit_on_switch: bool = False
    proxy_orders: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class Study:
    """A frozen rule and its priced subset, indexed on the shared session calendar."""

    trades: list[Trade]
    triggers: list[Trigger]
    unpriced: dict[date, str]


class UnpricedTradeError(ValueError):
    """An endpoint or roll leg lacks an observable execution mark."""


def trigger_z(es: pd.DataFrame) -> pd.Series[float]:
    """Return causal ES z at each completed 14:59 NY bar, indexed by UTC availability."""
    log_price = pd.Series(np.log(es["price"].to_numpy(dtype=float)), index=es.index)
    same = es["contract"].eq(es["contract"].shift())
    returns = log_price.diff().where(same)
    r20 = returns.rolling(20, min_periods=18).sum()
    history = r20.shift().rolling(252, min_periods=200)
    sd = history.std(ddof=1)
    return ((r20 - history.mean()) / sd.where(sd > 0)).astype(float)


def schedule(
    z: pd.Series[float], sessions: Sequence[date], *, start: date = START, cutoff: date = CUTOFF
) -> tuple[list[Plan], list[Trigger]]:
    """Schedule sub-threshold signals on the session grid, including overflow counts."""
    plans: list[Plan] = []
    triggers: list[Trigger] = []
    last_session = bisect_right(sessions, cutoff)
    occupied_through = -1
    days = pd.DatetimeIndex(z.index).tz_convert(NY).date
    candidates = [
        (day, float(value))
        for day, value in zip(days, z, strict=True)
        if start <= day <= cutoff and value < THRESHOLD
    ]
    for day, value in candidates:
        i = bisect_left(sessions, day)
        if i <= occupied_through:
            triggers.append(Trigger(day=day, z=value, status="position_open"))
        elif i == last_session or sessions[i] != day:
            triggers.append(Trigger(day=day, z=value, status="missing_entry_session"))
        elif i + HOLD >= last_session:
            triggers.append(Trigger(day=day, z=value, status="after_cutoff"))
        else:
            occupied_through = i + HOLD
            plans.append(Plan(entry=i, exit=occupied_through))
            triggers.append(
                Trigger(day=day, z=value, status="scheduled", exit_day=sessions[occupied_through])
            )
    return plans, triggers


def load_marks(data: Path, root: str) -> StripTape:
    """Read only bounded sessions and midday bars from one frozen parquet partition."""
    path = data / "bars_1m" / f"root={root}" / "part.parquet"
    outright = root != "SR3"
    with connect_utc() as con:
        rows = con.execute(
            """
            WITH midday AS (
                SELECT session_date::DATE AS day, instrument_id, symbol, ts, close,
                       timezone('America/New_York', ts) AS ny
                FROM read_parquet(?)
                WHERE session_date BETWEEN ? AND ?
                  AND (? OR regexp_full_match(symbol, 'SR3[HMUZ][0-9]{1,2}'))
            ), marks AS (
                SELECT day, instrument_id, symbol, ts, close, ny::TIME AS clock
                FROM midday
                WHERE ny::DATE = day AND ny::TIME BETWEEN TIME '14:00' AND TIME '15:03'
            )
            SELECT day, instrument_id, symbol,
                   arg_max(close, ts) FILTER (WHERE clock < TIME '15:00') AS before,
                   arg_min(close, ts) FILTER (WHERE clock >= TIME '15:00') AS fill,
                   min(minute(clock)) FILTER (WHERE clock >= TIME '15:00') AS delay,
                   max(close) FILTER (WHERE clock = TIME '15:01') AS later,
                   count(*) = count(DISTINCT ts) AND count(*) = count(close)
                       AND bool_and(isfinite(close) AND close > 0) AS valid
            FROM marks
            GROUP BY day, instrument_id, symbol ORDER BY day, symbol
            """,
            [str(path), START, CUTOFF, outright],
        ).fetchall()
    marks: StripTape = {}
    for day, instrument, symbol, before, fill, delay, later, valid in rows:
        if not valid or (day, symbol) in marks:
            raise ValueError(f"{root}: invalid midday bars on {day} for {symbol}")
        marks[day, symbol] = Mark(
            contract=(int(instrument), str(symbol)),
            before=before,
            fill=fill,
            fill_delay_min=delay,
            later=later,
        )
    if not marks:
        raise ValueError(f"{root}: no marks in the bounded study extract")
    return marks


def load_front(data: Path, root: str, quotes: StripTape) -> tuple[dict[date, Contract], Tape]:
    """Join bar marks to the point-in-time front schedule, checking dated contract identity."""
    with connect_utc() as con:
        rows = con.execute(
            """
            SELECT session_date::DATE, front_id, front_symbol
            FROM read_parquet(?) WHERE root = ? AND session_date BETWEEN ? AND ?
            ORDER BY session_date
            """,
            [str(data / "rolls.parquet"), root, START, CUTOFF],
        ).fetchall()
    fronts: dict[date, Contract] = {day: (int(iid), symbol) for day, iid, symbol in rows}
    if not fronts or len(fronts) != len(rows):
        raise ValueError(f"{root}: missing or duplicate front schedule")
    marks = {day: mark for (day, _), mark in quotes.items()}
    if any(fronts.get(day) != mark.contract for day, mark in marks.items()):
        raise ValueError(f"{root}: bars disagree with the frozen front schedule")
    return fronts, marks


def equity_frame(marks: Tape) -> pd.DataFrame:
    """Build the ES input at the exact UTC availability time of the daily trigger."""
    rows = [
        (day, f"{mark.contract[0]}:{mark.contract[1]}", mark.before)
        for day, mark in marks.items()
        if mark.before is not None
    ]
    index = pd.DatetimeIndex(
        [datetime.combine(day, time(15), NY).astimezone(UTC) for day, _, _ in rows]
    )
    return pd.DataFrame(
        {"contract": [symbol for _, symbol, _ in rows], "price": [p for _, _, p in rows]},
        index=index,
    )


def statement_days(path: Path) -> list[date]:
    """Read scheduled statement dates through the round-1 cutoff from the sorted calendar."""
    days: list[date] = []
    with path.open(newline="", encoding="utf-8") as source:
        for row in csv.DictReader(source):
            day = date.fromisoformat(row["date"])
            if day > CUTOFF:
                break
            if day >= START and row["kind"] == "statement":
                days.append(day)
    if not days:
        raise ValueError("Missing FOMC statement calendar")
    return days


def fomc_mask(sessions: Sequence[date], statements: Sequence[date]) -> EventMask:
    """Mark the union of 15:00 T-2 to 15:00 T+1 FOMC statement intervals."""
    before = np.zeros(len(sessions), dtype=bool)
    after = np.zeros_like(before)
    for day in statements:
        start = max(0, bisect_left(sessions, day) - 2)
        stop = bisect_right(sessions, day)
        before[start + 1 : stop + 1] = True
        after[start:stop] = True
    return EventMask(before=before, after=after)


def front_segments(
    plan: Plan, sessions: Sequence[date], fronts: Mapping[date, Contract], marks: Tape
) -> tuple[list[Segment], bool]:
    """Partition an outright hold, leaving the unobservable front-switch return unmarked."""
    segments: list[Segment] = []
    exit_on_switch = False
    for _, run in groupby(range(plan.entry, plan.exit + 1), key=lambda i: fronts[sessions[i]]):
        indices = tuple(run)
        if indices == (plan.exit,) and plan.entry != plan.exit:
            exit_on_switch = True
        else:
            segments.append(
                Segment(
                    start=indices[0],
                    marks=tuple(marks.get(sessions[i]) for i in indices),
                    close_order_at=indices[-1] + 1 if indices[-1] < plan.exit else None,
                )
            )
    return segments, exit_on_switch


def sr3_strip(day: date) -> tuple[str, ...]:
    """List ranks 3 through 6 by expiry, including an unexpired fixing contract."""
    quarter = (day.month - 1) // 3
    imm_month = 3 * (quarter + 1)
    first = date(day.year, imm_month, 1)
    imm_wed = first.replace(day=15 + (2 - first.weekday()) % 7)
    expiry = day.year * 4 + quarter + (day >= imm_wed)
    nearby = max(SR3_FIRST_QUARTER, expiry - 1)
    return tuple(f"SR3{'HMUZ'[q % 4]}{q // 4 % 10}" for q in range(nearby + 2, nearby + 6))


def strip_segments(plan: Plan, sessions: Sequence[date], marks: StripTape) -> list[Segment]:
    """Keep shared maturities and replace dropped ranks at the quarterly roll mark."""
    days = sessions[plan.entry : plan.exit + 1]
    strips = [sr3_strip(day) for day in days]
    # At the final mark all four incumbent legs close, including on IMM Wednesday.
    if len(strips) > 1:
        strips[-1] = strips[-2]
    symbols = sorted({symbol for strip in strips for symbol in strip})
    segments: list[Segment] = []
    for symbol in symbols:
        first = next(i for i, strip in enumerate(strips) if symbol in strip)
        last = max(i for i, strip in enumerate(strips) if symbol in strip)
        stop = min(last + 1, len(days) - 1)
        segments.append(
            Segment(
                start=plan.entry + first,
                marks=tuple(marks.get((day, symbol)) for day in days[first : stop + 1]),
                weight=0.25,
            )
        )
    return segments


def segment_price(mark: Mark | None, clock: Clock, *, entry: bool = False) -> float | None:
    """Return the permitted fill or mark for a leg, with prior prints for the SR3 proxy."""
    if mark is None:
        return None
    match clock:
        case "later" if entry:
            return mark.later
        case "strip" if mark.fill_delay_min != 0:
            return mark.before
        case _:
            return mark.fill


def zero_cost(_day: date, _price: float) -> float:
    """Zero order cost for the descriptive gross impulse path."""
    return 0.0


def tick_cost(root: str, day: date, ref_price: float) -> float:
    """Return the public tick-v1 cost per order in yield bp for a leg."""
    if root == "SR3":
        return (0.5 + 2.5 / 25.0) / 2.0
    tick = 1 / 256 if root == "ZT" and day >= date(2019, 1, 14) else 1 / 128
    multiplier = 2000.0 if root == "ZT" else 1000.0
    contract_dv01 = ref_price * DURATION[root] * multiplier / 1e4
    return (tick * multiplier + 2.5) / (2 * contract_dv01)


def segment_ledger(
    segment: Segment,
    plan: Plan,
    sessions: Sequence[date],
    fomc: EventMask,
    duration: float | None,
    *,
    order_cost: OrderCost,
    clock: Clock,
) -> tuple[Vector, Vector, Vector, int]:
    """Mark one leg in yield bp, using a fixed denominator until that leg closes."""
    entry_clock = clock if segment.start == plan.entry else "front" if clock == "later" else clock
    entry, exit_mark = segment.marks[0], segment.marks[-1]
    first, last = segment_price(entry, entry_clock, entry=True), segment_price(exit_mark, clock)
    if first is None:
        raise UnpricedTradeError(f"opening or roll leg on {sessions[segment.start]} has no mark")
    if last is None and segment.start != segment.end:
        raise UnpricedTradeError(f"closing or roll leg on {sessions[segment.end]} has no mark")
    n = segment.close_index - segment.start + 1
    gross = np.zeros(n, dtype=float)
    inside = np.zeros_like(gross)
    scale = segment.weight * (100.0 if duration is None else 1e4 / (first * duration))
    prior = first
    for j, mark in enumerate(segment.marks[1:], start=1):
        current = segment_price(mark, clock)
        if current is None:
            continue
        i = segment.start + j
        boundary = mark.before if mark is not None and mark.before is not None else prior
        gross[j] = (current - prior) * scale
        inside[j] = scale * (
            (boundary - prior) * fomc.before[i] + (current - boundary) * fomc.after[i]
        )
        prior = current
    net = gross.copy()
    net[0] -= segment.weight * order_cost(sessions[segment.start], first)
    net[-1] -= segment.weight * order_cost(sessions[segment.close_index], first)
    proxy_orders = sum(mark is not None and mark.fill_delay_min != 0 for mark in (entry, exit_mark))
    return gross, net, inside, proxy_orders


def book_trade(
    plan: Plan,
    segments: Sequence[Segment],
    sessions: Sequence[date],
    fomc: EventMask,
    duration: float | None,
    *,
    order_cost: OrderCost,
    clock: Clock = "front",
    exit_on_switch: bool = False,
) -> Trade:
    """Book all dated legs and their opening and closing orders in yield bp."""
    gross = np.zeros(plan.exit - plan.entry + 1, dtype=float)
    net = np.zeros_like(gross)
    inside = np.zeros_like(gross)
    proxy_orders = 0
    for segment in segments:
        g, n, f, proxy = segment_ledger(
            segment, plan, sessions, fomc, duration, order_cost=order_cost, clock=clock
        )
        region = slice(segment.start - plan.entry, segment.close_index - plan.entry + 1)
        gross[region] += g
        net[region] += n
        inside[region] += f
        proxy_orders += proxy
    rolls = tuple(sorted({sessions[s.start] for s in segments if s.start > plan.entry}))
    return Trade(
        plan=plan,
        gross_bp=gross,
        net_bp=net,
        fomc_bp=inside,
        roll_days=rolls,
        exit_on_switch=exit_on_switch,
        proxy_orders=proxy_orders,
    )


def run_front(
    plans: Sequence[Plan],
    triggers: list[Trigger],
    sessions: Sequence[date],
    fomc: EventMask,
    root: str,
    *,
    fronts: Mapping[date, Contract],
    marks: Tape,
    order_cost: OrderCost,
    clock: Clock = "front",
) -> Study:
    """Run an outright rule without using unavailable future fills to reschedule triggers."""
    trades: list[Trade] = []
    unpriced: dict[date, str] = {}
    for plan in plans:
        legs, exit_on_switch = front_segments(plan, sessions, fronts, marks)
        try:
            trade = book_trade(
                plan,
                legs,
                sessions,
                fomc,
                DURATION[root],
                order_cost=order_cost,
                clock=clock,
                exit_on_switch=exit_on_switch,
            )
        except UnpricedTradeError as exc:
            unpriced[sessions[plan.entry]] = str(exc)
        else:
            trades.append(trade)
    return Study(trades=trades, triggers=triggers, unpriced=unpriced)


def run_strip(
    plans: Sequence[Plan],
    triggers: list[Trigger],
    sessions: Sequence[date],
    fomc: EventMask,
    marks: StripTape,
) -> Study:
    """Run the quarterly strip under causal last-print marks, recording coverage failures."""
    trades: list[Trade] = []
    unpriced: dict[date, str] = {}
    for plan in plans:
        legs = strip_segments(plan, sessions, marks)
        try:
            trade = book_trade(
                plan,
                legs,
                sessions,
                fomc,
                None,
                order_cost=partial(tick_cost, "SR3"),
                clock="strip",
            )
        except UnpricedTradeError as exc:
            unpriced[sessions[plan.entry]] = str(exc)
        else:
            trades.append(trade)
    return Study(trades=trades, triggers=triggers, unpriced=unpriced)


class WindowResult(TypedDict):
    """Trigger-cohort summary in yield bp."""

    trades: int
    gross_mean_bp: float | None
    gross_t: float | None
    net_mean_bp: float | None
    net_t: float | None
    daily_nw_t: float | None
    daily_sessions: int
    daily_through: str | None
    hit_rate: float | None
    net_without_best_bp: float | None
    fomc_gross_mean_bp: float | None
    outside_gross_mean_bp: float | None
    cutoff_drops: int
    unmatched_entry_sessions: int
    unpriced: dict[str, str]
    position_open: int
    rolls: int
    exit_on_switch: int
    proxy_orders: int
    best_day_share_of_positive_net: float | None
    best_trade_share_of_positive_net: float | None
    net_without_best_1pct_bp: float | None
    leave_year_out_net_mean_bp: dict[str, float | None]


class BenchmarkResult(TypedDict):
    """Overlapping benchmark means, with the count of scored entries."""

    trades: int
    gross_mean_bp: float | None
    net_mean_bp: float | None
    unpriced: int


class RegimeResult(TypedDict):
    """Trade-cohort means by trigger regime, in yield bp."""

    trades: int
    mean_net_bp: float | None


class PathPoint(TypedDict):
    """One impulse-response estimate in yield bp."""

    offset: int
    n: int
    mean_gross_bp: float
    lo_bp: float | None
    hi_bp: float | None


class TriggerResult(TypedDict):
    """Round-1 trigger decision, using ISO session dates."""

    session: str
    window: str
    z: float
    status: str
    exit_session: str | None


class Exposure(TypedDict):
    """Descriptive SR3 regression and level-residual trade statistics."""

    matched_days: int
    level_beta: float | None
    slope_beta: float | None
    residual_mean_bp: float | None
    residual_t: float | None
    residual_daily_nw_t: float | None


class Results(TypedDict):
    """Serializable round-1 results and diagnostics."""

    windows: dict[str, tuple[str, str]]
    rules: dict[str, dict[str, WindowResult]]
    benchmark_b: dict[str, BenchmarkResult]
    gates: dict[str, str]
    verdict: str
    triggers: list[TriggerResult]
    sr3_triggers: list[TriggerResult]
    regimes: dict[str, dict[str, RegimeResult]]
    impulse: dict[str, list[PathPoint]]
    coverage: dict[str, int]
    sr3_exposure: dict[str, Exposure]
    delay_matched_base_net_bp: dict[str, dict[str, float | None]]


def _mean(x: Vector) -> float | None:
    return float(x.mean()) if len(x) else None


def _simple_t(x: Vector) -> float | None:
    sd = float(x.std(ddof=1)) if len(x) > 1 else 0.0
    return float(x.mean() * math.sqrt(len(x)) / sd) if sd > 0 else None


def _share_of_positive(x: Vector) -> float | None:
    positive = x[x > 0]
    return float(positive.max() / positive.sum()) if len(positive) else None


def _net_totals(trades: Sequence[Trade]) -> Vector:
    return np.asarray([trade.net_bp.sum() for trade in trades], dtype=float)


def _in_window(trades: Sequence[Trade], sessions: Sequence[date], window: str) -> list[Trade]:
    start, end = WINDOWS[window]
    return [trade for trade in trades if start <= sessions[trade.plan.entry] <= end]


def _daily_net(
    trades: Sequence[Trade], sessions: Sequence[date], start: date, end: date
) -> tuple[Vector, str | None]:
    first = bisect_left(sessions, start)
    stop = max(
        bisect_right(sessions, end),
        max((trade.plan.exit + 1 for trade in trades), default=first),
    )
    daily = np.zeros(max(stop - first, 0), dtype=float)
    for trade in trades:
        daily[trade.plan.entry - first : trade.plan.exit - first + 1] += trade.net_bp
    return daily, sessions[stop - 1].isoformat() if len(daily) else None


def summarize(
    study: Study, sessions: Sequence[date], window: str, *, available_from: date = START
) -> WindowResult:
    """Compute trade-level tests and lag-20 HAC on the marked trigger-cohort tape."""
    start, end = WINDOWS[window]
    trades = _in_window(study.trades, sessions, window)
    daily, through = _daily_net(trades, sessions, max(start, available_from), end)
    net = _net_totals(trades)
    gross = np.asarray([t.gross_bp.sum() for t in trades], dtype=float)
    fomc = np.asarray([t.fomc_bp.sum() for t in trades], dtype=float)
    if not math.isclose(float(daily.sum()), float(net.sum()), abs_tol=1e-10):
        raise ValueError(f"{window}: daily marks do not reconcile to trades")
    nw = nw_t(daily, lag=NW_LAG)
    years = np.asarray([sessions[t.plan.entry].year for t in trades], dtype=int)
    triggers = [t for t in study.triggers if start <= t.day <= end]
    return WindowResult(
        trades=len(trades),
        gross_mean_bp=_mean(gross),
        gross_t=_simple_t(gross),
        net_mean_bp=_mean(net),
        net_t=_simple_t(net),
        daily_nw_t=nw if math.isfinite(nw) else None,
        daily_sessions=len(daily),
        daily_through=through,
        hit_rate=float(np.mean(net > 0)) if len(net) else None,
        net_without_best_bp=_mean(np.sort(net)[:-1]),
        fomc_gross_mean_bp=_mean(fomc),
        outside_gross_mean_bp=_mean(gross - fomc),
        cutoff_drops=sum(t.status == "after_cutoff" for t in triggers),
        unmatched_entry_sessions=sum(t.status == "missing_entry_session" for t in triggers),
        unpriced={
            d.isoformat(): reason for d, reason in study.unpriced.items() if start <= d <= end
        },
        position_open=sum(t.status == "position_open" for t in triggers),
        rolls=sum(len(t.roll_days) for t in trades),
        exit_on_switch=sum(t.exit_on_switch for t in trades),
        proxy_orders=sum(t.proxy_orders for t in trades),
        best_day_share_of_positive_net=_share_of_positive(daily),
        best_trade_share_of_positive_net=_share_of_positive(net),
        net_without_best_1pct_bp=_mean(np.sort(net)[: len(net) - math.ceil(0.01 * len(net))]),
        leave_year_out_net_mean_bp={
            str(yr): _mean(net[years != yr]) for yr in sorted(set(years.tolist()))
        },
    )


def _benchmark(study: Study, sessions: Sequence[date], window: str) -> BenchmarkResult:
    trades = _in_window(study.trades, sessions, window)
    start, end = WINDOWS[window]
    return BenchmarkResult(
        trades=len(trades),
        gross_mean_bp=_mean(np.asarray([t.gross_bp.sum() for t in trades], dtype=float)),
        net_mean_bp=_mean(_net_totals(trades)),
        unpriced=sum(start <= day <= end for day in study.unpriced),
    )


def _gates(summary: dict[str, WindowResult]) -> dict[str, str]:
    dev, val = summary["development"], summary["validation"]
    dev_net, dev_t = dev["net_mean_bp"], dev["net_t"]
    val_net = val["net_mean_bp"]
    return {
        "development": "pass"
        if dev_net is not None and dev_net > 0 and dev_t is not None and dev_t >= 1
        else "reject",
        "validation": "pass" if val_net is not None and val_net > 0 else "reject",
        "holdout": "unrun",
    }


def _regimes(trades: Sequence[Trade], sessions: Sequence[date]) -> dict[str, RegimeResult]:
    output: dict[str, RegimeResult] = {}
    for regime, (start, end) in REGIMES.items():
        group = [t for t in trades if start <= sessions[t.plan.entry].year <= end]
        output[regime] = RegimeResult(trades=len(group), mean_net_bp=_mean(_net_totals(group)))
    return output


def _impulse(
    trades: Sequence[Trade],
    sessions: Sequence[date],
    fomc: EventMask,
    fronts: Mapping[date, Contract],
    marks: Tape,
) -> dict[str, list[PathPoint]]:
    paths = np.full((len(trades), len(OFFSETS)), np.nan)
    for row, trade in enumerate(trades):
        i = trade.plan.entry
        pre = Plan(entry=i + OFFSETS.start, exit=i)
        post = Plan(entry=i, exit=min(i + OFFSETS.stop - 1, len(sessions) - 1))
        for phase in (pre, post):
            legs, exit_on_switch = front_segments(phase, sessions, fronts, marks)
            booked = book_trade(
                phase,
                legs,
                sessions,
                fomc,
                DURATION["ZT"],
                order_cost=zero_cost,
                exit_on_switch=exit_on_switch,
            )
            path = booked.gross_bp.cumsum()
            if phase == pre:
                paths[row, : len(path)] = path - path[-1]
            else:
                start = -OFFSETS.start
                paths[row, start : start + len(path)] = path
    return {
        label: _path_points(paths[[start <= sessions[t.plan.entry].year <= end for t in trades], :])
        for label, (start, end) in REGIMES.items()
    }


def _path_points(panel: npt.NDArray[np.float64]) -> list[PathPoint]:
    points: list[PathPoint] = []
    for offset, column in zip(OFFSETS, panel.T, strict=True):
        observed = column[np.isfinite(column)]
        n = len(observed)
        if n:
            mean = float(observed.mean())
            band = (
                float(student_t.ppf(0.975, n - 1) * observed.std(ddof=1) / math.sqrt(n))
                if n > 1
                else None
            )
            points.append(
                PathPoint(
                    offset=offset,
                    n=n,
                    mean_gross_bp=mean,
                    lo_bp=mean - band if band is not None else None,
                    hi_bp=mean + band if band is not None else None,
                )
            )
    return points


def _daily_yield_change(sessions: Sequence[date], marks: Tape, duration: float) -> Vector:
    prices = [marks.get(day) for day in sessions]
    return np.asarray(
        [
            -1e4 * (now.fill / prev.fill - 1) / duration
            if prev is not None
            and now is not None
            and prev.contract == now.contract
            and prev.fill is not None
            and now.fill is not None
            else np.nan
            for prev, now in pairwise(prices)
        ],
        dtype=float,
    )


def _rates_pcs(sessions: Sequence[date], zt: Tape, zf: Tape) -> npt.NDArray[np.float64]:
    changes = np.vstack(
        (
            np.full((1, 2), np.nan),
            np.column_stack(
                (
                    _daily_yield_change(sessions, zt, DURATION["ZT"]),
                    _daily_yield_change(sessions, zf, DURATION["ZF"]),
                )
            ),
        )
    )
    factors = np.full_like(changes, np.nan)
    for i, y in enumerate(changes):
        if not np.isfinite(y).all():
            continue
        history = changes[max(i - 252, 0) : i]
        complete = history[np.isfinite(history).all(axis=1)]
        if len(complete) >= 200:
            _, vectors = np.linalg.eigh(np.cov(complete, rowvar=False))
            slope, level = vectors.T
            factors[i, 0] = y @ level * (1 if level.sum() >= 0 else -1)
            factors[i, 1] = y @ slope * (1 if slope[1] >= 0 else -1)
    return factors


def _exposure(
    trades: Sequence[Trade],
    sessions: Sequence[date],
    factors: npt.NDArray[np.float64],
    window: str,
) -> Exposure:
    start, end = WINDOWS[window]
    cohort = _in_window(trades, sessions, window)
    active = np.asarray(
        [i for t in cohort for i in range(t.plan.entry, t.plan.exit + 1)], dtype=int
    )
    x = factors[active]
    y = np.concatenate([t.net_bp for t in cohort]) if cohort else np.empty(0, dtype=float)
    matched = np.isfinite(x).all(axis=1)
    n = int(matched.sum())
    empty = Exposure(
        matched_days=n,
        level_beta=None,
        slope_beta=None,
        residual_mean_bp=None,
        residual_t=None,
        residual_daily_nw_t=None,
    )
    if n < 4:
        return empty
    beta, _, rank, _ = np.linalg.lstsq(
        np.column_stack((np.ones(n), x[matched])), y[matched], rcond=None
    )
    if rank < 3:
        return empty
    daily, _ = _daily_net(cohort, sessions, max(start, SR3_START), end)
    adjustment = np.nan_to_num(factors[:, 0], nan=0.0) * beta[1]
    daily[active - bisect_left(sessions, max(start, SR3_START))] -= adjustment[active]
    residual = np.asarray(
        [t.net_bp.sum() - adjustment[t.plan.entry : t.plan.exit + 1].sum() for t in cohort],
        dtype=float,
    )
    hac = nw_t(daily, lag=NW_LAG)
    return Exposure(
        matched_days=n,
        level_beta=float(beta[1]),
        slope_beta=float(beta[2]),
        residual_mean_bp=_mean(residual),
        residual_t=_simple_t(residual),
        residual_daily_nw_t=hac if math.isfinite(hac) else None,
    )


def _trigger_results(triggers: Sequence[Trigger]) -> list[TriggerResult]:
    return [
        TriggerResult(
            session=t.day.isoformat(),
            window="development" if t.day <= DEV_END else "validation",
            z=t.z,
            status=t.status,
            exit_session=t.exit_day.isoformat() if t.exit_day else None,
        )
        for t in triggers
    ]


def _desk_order(cost_bp: float, _day: date, _price: float) -> float:
    return cost_bp


def _matched_base(base: Study, delayed: Study, sessions: Sequence[date]) -> dict[str, float | None]:
    priced = {t.plan.entry for t in delayed.trades}
    return {
        window: _mean(
            _net_totals(
                [t for t in _in_window(base.trades, sessions, window) if t.plan.entry in priced]
            )
        )
        for window in WINDOWS
    }


def calculate(data: Path) -> tuple[Results, dict[str, Study], list[date]]:
    """Read the frozen extract and calculate round-1 artifacts without writing files."""
    manifest = json.loads((data / "MANIFEST.json").read_text(encoding="utf-8"))
    if manifest["span"] != [START.isoformat(), "2022-01-01"] or manifest["all_contracts"] != [
        "SR3"
    ]:
        raise ValueError("Unexpected FPUT-1 extract bounds or contract coverage")
    es = load_front(data, "ES", load_marks(data, "ES"))[1]
    fronts = {root: load_front(data, root, load_marks(data, root)) for root in ("ZT", "ZF")}
    zt_front, zt = fronts["ZT"]
    sessions = [day for day, mark in zt.items() if mark.fill is not None]
    z = trigger_z(equity_frame(es))
    plans, triggers = schedule(z, sessions)
    strip_plans, strip_triggers = schedule(z, sessions, start=SR3_START)
    statements = statement_days(FOMC_CALENDAR)
    fomc = fomc_mask(sessions, statements)
    desk = desk_cost.load(data / "desk_cost.toml")
    models = {
        root: partial(_desk_order, desk[root].order_cost_bp(desk_cost.DECISION_K))
        for root in fronts
    }
    studies = {
        root: run_front(
            plans,
            triggers,
            sessions,
            fomc,
            root,
            fronts=rolls,
            marks=marks,
            order_cost=models[root],
        )
        for root, (rolls, marks) in fronts.items()
    }
    studies["SR3"] = run_strip(strip_plans, strip_triggers, sessions, fomc, load_marks(data, "SR3"))
    stresses = {
        f"{root}_entry_plus_one": run_front(
            plans,
            triggers,
            sessions,
            fomc,
            root,
            fronts=rolls,
            marks=marks,
            order_cost=models[root],
            clock="later",
        )
        for root, (rolls, marks) in fronts.items()
    }
    stresses.update(
        {
            f"{root}_tick_v1": run_front(
                plans,
                triggers,
                sessions,
                fomc,
                root,
                fronts=rolls,
                marks=marks,
                order_cost=partial(tick_cost, root),
            )
            for root, (rolls, marks) in fronts.items()
        }
    )
    benchmark = run_front(
        [Plan(entry=i, exit=i + HOLD) for i in range(len(sessions) - HOLD)],
        [],
        sessions,
        fomc,
        "ZT",
        fronts=zt_front,
        marks=zt,
        order_cost=models["ZT"],
    )
    rules = {
        root: {
            window: summarize(
                study, sessions, window, available_from=SR3_START if root == "SR3" else START
            )
            for window in WINDOWS
        }
        for root, study in (studies | stresses).items()
    }
    gates = _gates(rules["ZT"])
    factors = _rates_pcs(sessions, zt, fronts["ZF"][1])
    results = Results(
        windows={
            label: (first.isoformat(), last.isoformat()) for label, (first, last) in WINDOWS.items()
        },
        rules=rules,
        benchmark_b={window: _benchmark(benchmark, sessions, window) for window in WINDOWS},
        gates=gates,
        verdict="reject" if "reject" in gates.values() else "passes round 1",
        triggers=_trigger_results(triggers),
        sr3_triggers=_trigger_results(strip_triggers),
        regimes={root: _regimes(study.trades, sessions) for root, study in studies.items()},
        impulse=_impulse(studies["ZT"].trades, sessions, fomc, zt_front, zt),
        coverage={
            "es_trigger_marks": int(z.size),
            "zt_timed_sessions": len(sessions),
            "zt_late_marks": sum(zt[d].fill_delay_min != 0 for d in sessions),
            "fomc_scheduled_statements": len(statements),
        },
        sr3_exposure={
            window: _exposure(studies["SR3"].trades, sessions, factors, window)
            for window in WINDOWS
        },
        delay_matched_base_net_bp={
            root: _matched_base(studies[root], stresses[f"{root}_entry_plus_one"], sessions)
            for root in fronts
        },
    )
    return results, studies, sessions


METHOD = """### Pre-mortem

The pre-registration puts the minimum detectable effect near 14 yield bp per trade.
The two-year yield had limited room to fall from 2011 to 2015, which weakens the development test.
The mechanism predicts losses when inflation constrains easing during an equity drawdown.
The registered 2022 and 2023 check belongs to the holdout. Conditional duration returns alone
cannot identify expectation errors, their counterparty, or the contribution of term premia.
[Pre-registration](../README.md)

### Implementation

- ES marks are from the latest same-session bar starting from 14:00 through 14:59 New York.
  The decision is stamped 15:00. The last 20 ES-session returns need 18 observations.
  An ES front change leaves a missing return. The prior 252 ES sessions need 200 observations
  of the 20-session sum, and the normalization uses the sample standard deviation. Both
  rolling windows can start once their minimum valid counts are met.
- The execution clock follows the README's 15:00 **bar start**. Its close becomes available at
  15:01. When the bar is missing, the first print through the 15:03 bar supplies the Treasury
  mark. This preserves entry latency. Sessions without a mark at that clock are skipped on the
  ZT Treasury calendar. This adapts PROCESS's earlier-bar fallback and applies one common
  60-session clock to ZT, ZF, and SR3. A position is still open at the ES decision on its exit day.
  After the cutoff prevents a scheduled exit, the position stays flat and every later eligible
  breach with the same issue is counted.
- The README specifies a long position and writes yield change using a price return. I read
  that price term as a price decline, so a segment earns
  `10^4 * (exit price - entry price) / (entry price * D)` yield bp. Daily marks use the segment
  denominator and reconcile to the segment total. ZT uses the registered 1.9-year proxy. ZF
  uses the repository's fixed 4.1-year proxy.
  [Repository duration convention](../../../../src/ustalpha/studies/roll2.py)
- A front switch leaves only the old contract's prior marked close and the new contract's
  switch-day close in the extract. The roll decision and both orders stay on the switch day.
  The old order uses its prior mark as a stale price proxy, so its unobserved move into the
  switch contributes zero. An entry on a switch day uses the new front. A scheduled exit on
  a switch day uses the old position's stale mark for its single closing order. Same-clock
  roll execution remains unverified. [Extract schema](../../../../scripts/l0_extract.py)
- ZT and ZF use desk-v1 at USD 3,000 DV01 per order. Entry, exit and roll orders are debited
  on their order dates. The daily NW series uses Bartlett weights and lag 20 on net bp.
  Flat sessions are zero. The full life of a trade follows its trigger cohort,
  so the development tape can extend into validation while the
  validation tape treats those days as flat. Simple t uses the sample standard deviation
  across nonoverlapping trades. Hit rate is the share with positive net P&L.
- FOMC attribution uses scheduled statement dates and the union of the registered
  15:00 T-2 through 15:00 T+1 intervals on the Treasury calendar. The attribution splits the
  daily change at the 14:59 bar close when a boundary falls between two marks. A missing
  boundary print uses the prior observed price. The two attribution columns sum to gross P&L.
  [Federal Reserve calendar](https://www.federalreserve.gov/monetarypolicy/fomchistorical2021.htm)
- Benchmark (b) starts at every marked ZT session with room for a 60-session exit, whether
  or not ES can trigger that day. It uses the same roll and cost conventions. Its overlapping
  returns are summarized by means.
- The SR3 strip starts flat in June 2018. It takes ranks 3 through 6 of the unexpired quarterly
  contracts by scheduled expiry, with one-quarter of the DV01 in each leg. IMM Wednesday
  changes the ranks, leaving the shared legs in place. SR3 prices are IMM index points.
  The 15:00 bar close is preferred, with the last print since 14:00 used as a price proxy
  when the exact bar is absent. Missing intermediate marks carry forward within a leg;
  missing order marks leave the scheduled trade unpriced without rescheduling later signals.
  SR3 uses public tick-v1 under PROCESS §3. Sparse prints weaken its execution and attribution
  evidence. [CME SR3 launch specification](https://www.cmegroup.com/market-regulation/rule-filings/2018/04/18-069_1.pdf)
- SR3 exposure uses principal components of ZT and ZF yield changes, estimated on the prior
  252 Treasury sessions with at least 200 paired same-contract returns. Level points toward
  higher yields and slope toward a higher five-year yield. The descriptive regression uses
  both scores and an intercept on priced active days. Residual P&L removes the estimated
  level contribution where the score is available.
- The Treasury execution checks use the 15:01 entry bar and the public tick-v1 cost stress.
  The later-entry sample can lose trades if that exact bar is absent. This extract has
  no bid-offer or depth data for assessing executable size. The tick stress prices each
  leg using its segment's entry DV01 proxy and the historical outright tick.
  [CME ZT tick change](https://www.cmegroup.com/notices/ser/2019/01/SER-8171.pdf)
  [CME ZF tick change](https://www.cmegroup.com/tools-information/lookups/advisories/market-data/Q2008-024.html)
"""


def _display(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.6f}"


def _result_rows(results: Results) -> list[str]:
    lines = [
        "| Rule | Window | Trades | Gross bp | Gross t | Net bp | Simple net t | Daily NW t |"
        " Hit rate | Net bp without best | FOMC gross bp | Outside gross bp |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for root in ("ZT", "ZF", "SR3"):
        for window, row in results["rules"][root].items():
            values = (
                row["gross_mean_bp"],
                row["gross_t"],
                row["net_mean_bp"],
                row["net_t"],
                row["daily_nw_t"],
                row["hit_rate"],
                row["net_without_best_bp"],
                row["fomc_gross_mean_bp"],
                row["outside_gross_mean_bp"],
            )
            lines.append(
                f"| {root} | {window} | {row['trades']} | "
                + " | ".join(_display(v) for v in values)
                + " |"
            )
    return lines


def _coverage_rows(results: Results) -> list[str]:
    lines = [
        "| Rule | Window | Daily sessions | Daily through | Open-position breaches |"
        " After-cutoff drops | No entry session | Unpriced | Rolls | Exit on switch |"
        " Proxy orders |",
        "|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    reasons: list[str] = []
    for root in ("ZT", "ZF", "SR3"):
        for window, row in results["rules"][root].items():
            lines.append(
                f"| {root} | {window} | {row['daily_sessions']} | {row['daily_through'] or 'n/a'}"
                f" | {row['position_open']} | {row['cutoff_drops']} |"
                f" {row['unmatched_entry_sessions']} | {len(row['unpriced'])} | {row['rolls']}"
                f" | {row['exit_on_switch']} | {row['proxy_orders']} |"
            )
            reasons.extend(
                f"- {root}, {day} entry. {reason}." for day, reason in row["unpriced"].items()
            )
    return [*lines, "", *reasons]


def _sensitivity_rows(results: Results) -> list[str]:
    lines = [
        "| Rule | Window | Trades | Net bp | Matched base net bp |",
        "|---|---|---:|---:|---:|",
    ]
    for root in ("ZT", "ZF"):
        for window in WINDOWS:
            later, tick = (
                results["rules"][f"{root}_{stress}"][window]
                for stress in ("entry_plus_one", "tick_v1")
            )
            matched = results["delay_matched_base_net_bp"][root][window]
            lines.extend(
                (
                    f"| {root}, later entry | {window} | {later['trades']} | "
                    f"{_display(later['net_mean_bp'])} | {_display(matched)} |",
                    f"| {root}, tick-v1 | {window} | {tick['trades']} | "
                    f"{_display(tick['net_mean_bp'])} | "
                    f"{_display(results['rules'][root][window]['net_mean_bp'])} |",
                )
            )
    return lines


def _concentration_rows(results: Results) -> list[str]:
    lines = [
        "| Rule | Window | Best day share | Best trade share | Net bp without best 1% |"
        " Net bp leaving out each trigger year |",
        "|---|---|---:|---:|---:|---|",
    ]
    for root in ("ZT", "ZF", "SR3"):
        for window, row in results["rules"][root].items():
            loo = ", ".join(
                f"{yr} ({_display(v)})" for yr, v in row["leave_year_out_net_mean_bp"].items()
            )
            lines.append(
                f"| {root} | {window} | {_display(row['best_day_share_of_positive_net'])} | "
                f"{_display(row['best_trade_share_of_positive_net'])} | "
                f"{_display(row['net_without_best_1pct_bp'])} | {loo or 'n/a'} |"
            )
    return lines


def _trigger_rows(results: Results) -> list[str]:
    return [
        "| Schedule | Window | Trigger session | z | Status | Scheduled exit |",
        "|---|---|---|---:|---|---|",
        *[
            f"| {rule} | {t['window']} | {t['session']} | {_display(t['z'])} | "
            f"{t['status']} | {t['exit_session'] or ''} |"
            for rule, events in (
                ("ZT and ZF", results["triggers"]),
                ("SR3", results["sr3_triggers"]),
            )
            for t in events
            if t["status"] != "position_open"
        ],
    ]


def render_report(results: Results) -> str:
    """Render all reported numerical tables directly from the JSON-ready result."""
    return "\n".join(
        (
            "# FPUT-1 round 1",
            "",
            f"**Round 1 verdict is {results['verdict']}.** "
            f"The development gate returned {results['gates']['development']} and the "
            f"validation gate returned {results['gates']['validation']}.",
            "",
            METHOD,
            "### Impulse response",
            "",
            "![ZT gross path by trigger year regime](impulse.png)",
            "",
            "Paths are rebased at entry. The bands are pointwise 95% trade-level t intervals.",
            "They are descriptive because the pre-entry and post-exit portions can overlap.",
            "The late sample ends at the extract boundary, so the event count can vary by offset.",
            "",
            "### Gate statistics and secondaries",
            "",
            "P&L columns are mean yield bp per trade. The development gate requires positive net"
            " mean and simple t of at least 1. Validation requires positive net mean.",
            "",
            *_result_rows(results),
            "",
            "### Overlapping benchmark (b)",
            "",
            "| Window | Trades | Gross bp per trade | Net bp per trade | Unpriced |",
            "|---|---:|---:|---:|---:|",
            *(
                f"| {window} | {row['trades']} | {_display(row['gross_mean_bp'])} | "
                f"{_display(row['net_mean_bp'])} | {row['unpriced']} |"
                for window, row in results["benchmark_b"].items()
            ),
            "",
            "### Coverage and position accounting",
            "",
            f"The extract supplies {results['coverage']['es_trigger_marks']} ES trigger marks and "
            f"{results['coverage']['zt_timed_sessions']} ZT sessions, including "
            f"{results['coverage']['zt_late_marks']} with later prints. The calendar contributes "
            f"{results['coverage']['fomc_scheduled_statements']} scheduled statements.",
            "",
            "Proxy orders here count delayed Treasury bars and prior-print SR3 fills. "
            "The stale old-leg Treasury marks are accounted for under rolls. "
            "The SR3 development window predates the contract's registered start.",
            "",
            *_coverage_rows(results),
            "",
            "### Execution sensitivity",
            "",
            *_sensitivity_rows(results),
            "",
            "### Regimes and concentration",
            "",
            "| Rule | Trigger years | Trades | Mean net bp |",
            "|---|---|---:|---:|",
            *(
                f"| {rule} | {regime} | {row['trades']} | {_display(row['mean_net_bp'])} |"
                for rule, regimes in results["regimes"].items()
                for regime, row in regimes.items()
            ),
            "",
            "Shares use positive net contributions as the denominator. Removing the best 1% "
            "rounds the count of removed trades up.",
            "",
            *_concentration_rows(results),
            "",
            "### SR3 level and slope exposure",
            "",
            "| Window | Matched days | Level beta | Slope beta | Residual net bp |"
            " Residual simple t | Residual NW t |",
            "|---|---:|---:|---:|---:|---:|---:|",
            *(
                f"| {window} | {row['matched_days']} | {_display(row['level_beta'])} | "
                f"{_display(row['slope_beta'])} | {_display(row['residual_mean_bp'])} | "
                f"{_display(row['residual_t'])} | {_display(row['residual_daily_nw_t'])} |"
                for window, row in results["sr3_exposure"].items()
            ),
            "",
            "SR3 exposure is descriptive for the priced subset. The extract contains two Treasury "
            "tenors, so these principal components describe the front end of the curve.",
            "",
            "### Triggers",
            "",
            "The table shows breaches evaluated while flat. The complete breach tape is in "
            "`results.json`. Scheduled exits are on the common Treasury session calendar.",
            "",
            *_trigger_rows(results),
            "",
            "[Trade ledger](trades.csv) · [Results](results.json) · [Trial log](trials.jsonl)",
            "",
            "To reproduce from the repo root, point `USTALPHA_DATA_DIR` at the frozen extract "
            "and run "
            "`uv run --locked python research/signals/FPUT-1/codex/fput1.py`.",
            "",
        )
    )


def _write_trades(studies: dict[str, Study], sessions: Sequence[date], output: Path) -> None:
    fields = (
        "rule",
        "window",
        "trigger_session",
        "entry_session",
        "exit_session",
        "rolls",
        "roll_sessions",
        "gross_bp",
        "net_bp",
        "fomc_gross_bp",
        "outside_gross_bp",
    )
    with (output / "trades.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(fields)
        for rule, study in studies.items():
            for t in study.trades:
                entry, exit_day = sessions[t.plan.entry], sessions[t.plan.exit]
                window = "development" if entry <= DEV_END else "validation"
                gross, net, inside = (
                    float(t.gross_bp.sum()),
                    float(t.net_bp.sum()),
                    float(t.fomc_bp.sum()),
                )
                writer.writerow(
                    (
                        rule,
                        window,
                        entry,
                        entry,
                        exit_day,
                        len(t.roll_days),
                        " ".join(day.isoformat() for day in t.roll_days),
                        gross,
                        net,
                        inside,
                        gross - inside,
                    )
                )


def _write_figure(impulse: dict[str, list[PathPoint]], output: Path) -> None:
    fig = Figure(figsize=(8.4, 5.8), layout="constrained")
    FigureCanvasAgg(fig)
    mean_ax, band_ax = fig.subplots(2, 1, sharex=True)
    for regime, points in impulse.items():
        if points:
            offsets = [p["offset"] for p in points]
            mean = [p["mean_gross_bp"] for p in points]
            (line,) = mean_ax.plot(offsets, mean, label=regime)
            lower = [p["lo_bp"] if p["lo_bp"] is not None else np.nan for p in points]
            upper = [p["hi_bp"] if p["hi_bp"] is not None else np.nan for p in points]
            band_ax.fill_between(offsets, lower, upper, color=line.get_color(), alpha=0.2)
    for ax in (mean_ax, band_ax):
        ax.axhline(0, color="0.55", linewidth=0.8)
        for event in (0, HOLD):
            ax.axvline(event, color="0.65", linewidth=0.8, linestyle="--")
    mean_ax.set(title="ZT gross path around ES drawdown triggers", ylabel="Mean yield bp")
    band_ax.set(xlabel="Treasury sessions from entry", ylabel="95% interval, yield bp")
    mean_ax.legend(frameon=False)
    fig.savefig(output / "impulse.png", dpi=140)


def write_bundle(
    output: Path, results: Results, studies: dict[str, Study], sessions: Sequence[date]
) -> None:
    """Write the price-free ledger, summary, trial log, report, and impulse figure."""
    orders = [
        {
            "rule": rule,
            "window": window,
            "decision": results["gates"][window] if rule == "ZT" else "descriptive",
            **stats,
        }
        for rule, windows in results["rules"].items()
        for window, stats in windows.items()
    ]
    orders.extend(
        {"rule": "benchmark_b", "window": window, "decision": "descriptive", **stats}
        for window, stats in results["benchmark_b"].items()
    )
    with TemporaryDirectory(prefix=".fput1-", dir=output) as directory:
        staging = Path(directory)
        (staging / "results.json").write_text(
            json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
        (staging / "trials.jsonl").write_text(
            "".join(json.dumps(row, allow_nan=False) + "\n" for row in orders),
            encoding="utf-8",
        )
        _write_trades(studies, sessions, staging)
        _write_figure(results["impulse"], staging)
        (staging / "REPORT.md").write_text(render_report(results), encoding="utf-8")
        for path in sorted(staging.iterdir()):
            path.replace(output / path.name)


def main() -> None:
    """Run this bounded study against the extract named in USTALPHA_DATA_DIR."""
    write_bundle(OUTPUT, *calculate(Path(os.environ["USTALPHA_DATA_DIR"])))


if __name__ == "__main__":
    main()
