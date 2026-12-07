"""Replay causal signal instructions with the registered fill clock and unit inventory."""

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
import pandas as pd
from market import (
    CLOSE_MINUTE,
    LAST_ENTRY,
    OPEN_MINUTE,
    TAPE_START,
    BoolArray,
    Calendar,
    FloatArray,
    IntArray,
    MinuteTape,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Signal:
    """Directional offers and exit instructions known at each UTC decision close."""

    entry: pd.Series
    exit_long: pd.Series | None = None
    exit_short: pd.Series | None = None
    lower: pd.Series | None = None
    upper: pd.Series | None = None
    flip: bool = False
    hold_bars: int = 0
    hold_minutes: int = 0
    close_minute: int = CLOSE_MINUTE
    take_points: float = 0.0
    once_per_session: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """Intraday trading interval and candidate-bar slice for one session."""

    session: int
    start: int
    stop: int
    begin: int
    end: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ReplayClock:
    """Inputs shared across every replay on one contract, grid and filter."""

    windows: tuple[Window, ...]
    bar_rows: IntArray
    fill_minute: IntArray
    decision_close: FloatArray
    tape: MinuteTape


@dataclass(frozen=True, slots=True, kw_only=True)
class Trades:
    """Completed 3k-DV01 trades, carrying only statistics inputs."""

    session: IntArray
    gross_bp: FloatArray
    minutes: FloatArray
    cutoff_proxies: int


def clock_for(
    bars: pd.DataFrame,
    tape: MinuteTape,
    dates: pd.DatetimeIndex,
    calendar: Calendar,
    *,
    quiet: bool,
) -> ReplayClock:
    """Prepare same-session bar decisions that can execute within the trading window."""
    eligible = bars["minute"].between(OPEN_MINUTE - 1, CLOSE_MINUTE - 1)
    rows = np.flatnonzero(eligible.to_numpy())
    minute = bars["minute"].to_numpy(dtype=np.int64)[rows] + 1
    keys = bars["session"].to_numpy(dtype=np.int64)[rows] * 1440 + minute
    fomc = dates.isin(calendar.fomc_dates)
    auction = dates.isin(calendar.auction_dates)
    windows: list[Window] = []
    intervals: tuple[tuple[int, int], ...]
    for session in range(len(dates)):
        if not quiet:
            intervals = ((OPEN_MINUTE, CLOSE_MINUTE),)
        else:
            morning = ((9 * 60, 9 * 60 + 29),)
            afternoon_stop = 13 * 60 + 29 if fomc[session] else CLOSE_MINUTE
            midday = ((10 * 60 + 30, 12 * 60 + 29 if auction[session] else afternoon_stop),)
            afternoon = (
                ((13 * 60 + 30, CLOSE_MINUTE),) if auction[session] and not fomc[session] else ()
            )
            intervals = morning + midday + afternoon
        for start, stop in intervals:
            begin, end = np.searchsorted(keys, session * 1440 + np.array([start, stop + 1]))
            windows.append(Window(session=session, start=start, stop=stop, begin=begin, end=end))
    return ReplayClock(
        windows=tuple(windows),
        bar_rows=rows,
        fill_minute=minute,
        decision_close=bars["close"].to_numpy(dtype=np.float64)[rows],
        tape=tape,
    )


type Fill = tuple[int, int, int, int, float, float, bool]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Orders:
    entry: npt.NDArray[np.int8]
    sell: BoolArray
    cover: BoolArray
    floor: FloatArray
    ceiling: FloatArray


@dataclass(frozen=True, slots=True, kw_only=True)
class _Position:
    side: int
    row: int
    minute: int
    price: float
    floor: float
    ceiling: float
    deadline: int


def _optional_values[T: (np.bool_, np.float64)](
    values: pd.Series | None,
    rows: IntArray,
    default: bool | float,
    dtype: type[T],
) -> npt.NDArray[T]:
    if values is None:
        return np.full(len(rows), default, dtype=dtype)
    return values.to_numpy(dtype=dtype)[rows]


def _open(
    side: int,
    signal: Signal,
    orders: _Orders,
    clock: ReplayClock,
    loc: int,
    *,
    fills: FloatArray,
    cutoff: int,
) -> _Position:
    minute = int(clock.fill_minute[loc])
    price = float(fills[minute - TAPE_START])
    floor = price - signal.take_points if signal.take_points and side == -1 else orders.floor[loc]
    cap = price + signal.take_points if signal.take_points and side == 1 else orders.ceiling[loc]
    deadline = cutoff
    if signal.hold_minutes and (due := minute + signal.hold_minutes) < cutoff:
        available = np.flatnonzero(np.isfinite(fills[due - TAPE_START : cutoff - TAPE_START]))
        if available.size:
            deadline = due + int(available[0])
    return _Position(
        side=side,
        row=int(clock.bar_rows[loc]),
        minute=minute,
        price=price,
        floor=float(floor),
        ceiling=float(cap),
        deadline=deadline,
    )


def _rule_exit(
    signal: Signal,
    orders: _Orders,
    clock: ReplayClock,
    trade: _Position,
    loc: int,
) -> bool:
    expiry = signal.hold_bars and clock.bar_rows[loc] - trade.row >= signal.hold_bars
    exit_flag = orders.sell[loc] if trade.side == 1 else orders.cover[loc]
    mark = clock.decision_close[loc]
    return bool(exit_flag or expiry or mark <= trade.floor or mark >= trade.ceiling)


def _close(trade: _Position, day: int, time: int, fills: FloatArray, seen: int) -> Fill:
    return (
        day,
        trade.side,
        trade.minute,
        time,
        trade.price,
        float(fills[seen - TAPE_START]),
        seen != time,
    )


def _window_trades(
    signal: Signal,
    orders: _Orders,
    clock: ReplayClock,
    window: Window,
    stop: int,
) -> list[Fill]:
    day = window.session
    tape = clock.tape
    fills = tape.closes[day]
    trade: _Position | None = None
    pending = False
    records: list[Fill] = []
    for loc in range(window.begin, window.end):
        fill = int(clock.fill_minute[loc])
        if fill >= stop:
            break
        if trade is not None and fill >= trade.deadline:
            deadline = trade.deadline
            records.append(_close(trade, day, deadline, fills, deadline))
            trade, pending = None, False
            if fill == deadline:
                continue
        if records and signal.once_per_session:
            break
        side = int(orders.entry[loc])
        available = np.isfinite(fills[fill - TAPE_START])
        if trade is not None:
            flip = signal.flip and side == -trade.side
            pending = pending or flip or _rule_exit(signal, orders, clock, trade, loc)
            if not pending or not available:
                continue
            records.append(_close(trade, day, fill, fills, fill))
            trade, pending = None, False
            if not flip or signal.once_per_session:
                continue
        if side and fill <= LAST_ENTRY and available:
            trade = _open(side, signal, orders, clock, loc, fills=fills, cutoff=stop)
    if trade is not None:
        seen = int(tape.last_close_minute[day, trade.deadline - TAPE_START])
        if seen < trade.minute:
            raise AssertionError("an open trade has no preceding in-window fill price")
        records.append(_close(trade, day, trade.deadline, fills, seen))
    return records


def replay(signal: Signal, clock: ReplayClock, duration: float) -> Trades:
    """Execute at next-minute closes and return gross yield-bp P&L per completed trade."""
    rows = clock.bar_rows
    orders = _Orders(
        entry=signal.entry.to_numpy(dtype=np.int8)[rows],
        sell=_optional_values(signal.exit_long, rows, False, np.bool_),
        cover=_optional_values(signal.exit_short, rows, False, np.bool_),
        floor=_optional_values(signal.lower, rows, -np.inf, np.float64),
        ceiling=_optional_values(signal.upper, rows, np.inf, np.float64),
    )
    offers = np.r_[0, np.cumsum((orders.entry != 0) & (clock.fill_minute <= LAST_ENTRY))]
    records: list[Fill] = []
    last_entered = -1
    for window in clock.windows:
        stop = min(window.stop, signal.close_minute)
        if (
            (signal.once_per_session and last_entered == window.session)
            or stop <= window.start
            or offers[window.begin] == offers[window.end]
        ):
            continue
        completed = _window_trades(signal, orders, clock, window, stop)
        if completed:
            records.extend(completed)
            last_entered = window.session
    if not records:
        return Trades(
            session=np.empty(0, dtype=np.int64),
            gross_bp=np.empty(0),
            minutes=np.empty(0),
            cutoff_proxies=0,
        )
    days, sides, opened_at, closed_at, paid_px, sold_px, proxies = np.asarray(
        records, dtype=np.float64
    ).T
    return Trades(
        session=days.astype(np.int64),
        gross_bp=10_000 / duration * sides * (sold_px - paid_px) / paid_px,
        minutes=closed_at - opened_at,
        cutoff_proxies=int(proxies.sum()),
    )


def directions(long: pd.Series, short: pd.Series) -> pd.Series:
    """Encode opposing conditions as signed directions, with conflicts flat."""
    return long.astype(np.int8) - short.astype(np.int8)


def above(value: pd.Series, level: pd.Series | float) -> pd.Series:
    """Flag a crossing strictly above a level using the preceding observed bar."""
    delta = value - level
    return (delta > 0) & (delta.shift() <= 0)


def below(value: pd.Series, level: pd.Series | float) -> pd.Series:
    """Flag a crossing strictly below a level using the preceding observed bar."""
    delta = value - level
    return (delta < 0) & (delta.shift() >= 0)


def regime(delta: pd.Series, *, flat_at_zero: bool = False) -> Signal:
    """Hold directional exposure until the reverse regime, or an explicit zero target."""
    flat = delta.eq(0) if flat_at_zero else None
    return Signal(
        entry=directions(delta > 0, delta < 0), flip=True, exit_long=flat, exit_short=flat
    )
