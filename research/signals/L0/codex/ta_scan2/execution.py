"""Minute-by-minute order clock and trade accounting for the registered scan."""

from dataclasses import dataclass
from enum import StrEnum

import numpy as np
import numpy.typing as npt
from market import CLOSE, END, ENTRY_END, HIGH, LOW, NAN, OPEN, RTH, Floats, Ints, Session

type Mask = npt.NDArray[np.bool_]


class ExitKind(StrEnum):
    """Price or time event that closes an intraday position."""

    STOP = "stop"
    TARGET = "target"
    CLOSE = "close"
    CLOCK = "clock"


@dataclass(frozen=True, slots=True, kw_only=True)
class Fill:
    """Entry price and direction in the named one-minute interval."""

    minute: int
    price: float
    side: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """An entry and exit confined to the same session and contract."""

    entry: Fill
    end: int
    exit_price: float
    reason: ExitKind
    marked: bool = False

    def gross_bp(self, duration: float) -> float:
        """Return signed yield-equivalent P&L bp before desk costs, after stop slippage."""
        return (
            self.entry.side
            * (self.exit_price - self.entry.price)
            / self.entry.price
            * (10_000 / duration)
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Exit:
    """Price barriers, close invalidations and time cap that manage one entry."""

    stop: float = NAN
    strict_stop: bool = False
    target: float | Floats = NAN
    close_signals: Ints | None = None
    deadline: int = END


def first(mask: Mask, start: int = 0, end: int | None = None) -> int | None:
    """Return the first true index in a half-open interval."""
    found = np.flatnonzero(mask[start:end])
    return start + int(found[0]) if len(found) else None


def touches_stop(bars: Floats, side: int, level: float, *, strict: bool = False) -> Mask:
    """Return which minute ranges reach a buy stop (side +1) or sell stop (side -1)."""
    prices = bars[:, HIGH] if side > 0 else -bars[:, LOW]
    boundary = side * level
    return prices > boundary if strict else prices >= boundary


def live_line(by_close: Floats) -> Floats:
    """Expand a five-minute close series to minute starts using the last known printed level."""
    good = np.isfinite(by_close)
    indices = np.maximum.accumulate(np.where(good, np.arange(len(by_close)) + 1, 0))
    values = np.r_[np.nan, by_close][indices]
    return np.repeat(np.r_[np.nan, values[:-1]], 5)


def close_minutes(mask: Mask, size: int = 5, origin: int = 0) -> Ints:
    """Map completed bar indices to their decision minute, relative to 08:20."""
    return origin + (np.flatnonzero(mask) + 1) * size


class Broker:
    """Simulate registered orders within one RTH clock for one calendar variant."""

    def __init__(self, session: Session, windows: tuple[tuple[int, int], ...] = ()) -> None:
        self.bars = session.rth
        self.tick = session.tick
        self.windows = windows
        self.printed = np.isfinite(self.bars[:, CLOSE])
        self.allowed = self.printed.copy()
        self.allowed[END:] = False
        for start, end in windows:
            self.allowed[max(0, start - 1) : end] = False

    def market(self, side: int, decision: int, *, late: bool = False) -> Fill | None:
        """Fill at the close of the exact minute starting at a bar-close decision."""
        cap = END if late else ENTRY_END
        if not 0 <= decision < cap or not self.allowed[decision]:
            return None
        return Fill(side=side, minute=decision, price=float(self.bars[decision, CLOSE]))

    def stop(
        self, side: int, level: float, ready: int, until: int = ENTRY_END, *, strict: bool = False
    ) -> Fill | None:
        """Fill the first eligible minute a working stop is reached, with one adverse tick."""
        eligible = self.allowed & touches_stop(self.bars, side, level, strict=strict)
        minute = first(eligible, ready, min(until, ENTRY_END))
        if minute is None:
            return None
        return Fill(side=side, minute=minute, price=level + side * self.tick)

    def paired_stops(self, buy: float, sell: float, ready: int, preference: int = 0) -> Fill | None:
        """Resolve the first live breakout, or cancel an ORBP on the earlier opposite hit."""
        if buy <= sell:
            return None
        up = touches_stop(self.bars, 1, buy)
        down = touches_stop(self.bars, -1, sell)
        long_minute = first(up if preference < 0 else up & self.allowed, ready, ENTRY_END)
        short_minute = first(down if preference > 0 else down & self.allowed, ready, ENTRY_END)
        if long_minute is None and short_minute is None:
            return None
        if long_minute is not None and short_minute == long_minute:
            opening = self.bars[long_minute, OPEN]
            if opening >= buy:
                short_minute = None
            elif opening <= sell:
                long_minute = None
            else:
                return None
        if long_minute is not None and (short_minute is None or long_minute < short_minute):
            return (
                Fill(side=1, minute=long_minute, price=buy + self.tick) if preference >= 0 else None
            )
        if short_minute is not None and preference <= 0:
            return Fill(side=-1, minute=short_minute, price=sell - self.tick)
        return None

    def adverse_extreme(self, fill: Fill) -> float:
        """Return the session extreme known by the opening print of an intraminute fill."""
        known_open = self.bars[fill.minute, OPEN]
        if fill.side > 0:
            return float(np.fmin.reduce(self.bars[: fill.minute, LOW], initial=known_open))
        return float(np.fmax.reduce(self.bars[: fill.minute, HIGH], initial=known_open))

    def exit(self, fill: Fill, plan: Exit = Exit()) -> Trade:
        """Exit on the earliest live barrier, delayed invalidation or scheduled clock."""
        begin = fill.minute + 1
        caps = [start for start, _ in self.windows if start > fill.minute]
        deadline = min(plan.deadline, END, *caps) if caps else min(plan.deadline, END)
        # An already-breached protective level is marketable as soon as the position opens.
        # It cannot trade at the old barrier, which may be beyond the current market.
        stop_distance = fill.side * (fill.price - plan.stop)
        marketable = stop_distance < 0 or (stop_distance == 0 and not plan.strict_stop)
        stop_hits = (
            self.printed
            if marketable
            else touches_stop(self.bars, -fill.side, plan.stop, strict=plan.strict_stop)
        )
        stop_minute = first(stop_hits, begin, deadline)
        limit = plan.target
        extremes = self.bars[:, HIGH] if fill.side > 0 else -self.bars[:, LOW]
        target_minute = first(extremes >= fill.side * limit, begin, deadline)
        close_minute = self._close_exit(plan.close_signals, begin, deadline)
        possibilities = (
            (stop_minute, ExitKind.STOP),
            (target_minute, ExitKind.TARGET),
            (close_minute, ExitKind.CLOSE),
        )
        hits = [(minute, reason) for minute, reason in possibilities if minute is not None]
        if hits:
            minute, reason = min(hits, key=lambda event: event[0])
            match reason:
                case ExitKind.STOP:
                    reference = self.bars[minute, OPEN] if marketable else plan.stop
                    price = reference - fill.side * self.tick
                case ExitKind.TARGET:
                    level = float(limit[minute]) if isinstance(limit, np.ndarray) else limit
                    opening = self.bars[minute, OPEN]
                    price = max(level, opening) if fill.side > 0 else min(level, opening)
                case _:
                    price = self.bars[minute, CLOSE]
            return Trade(entry=fill, end=minute + 1, exit_price=float(price), reason=reason)
        marks = np.flatnonzero(self.printed[fill.minute : deadline])
        mark = fill.minute + int(marks[-1])
        return Trade(
            entry=fill,
            end=deadline,
            exit_price=float(self.bars[mark, CLOSE]),
            reason=ExitKind.CLOCK,
            marked=mark != deadline - 1,
        )

    def _close_exit(self, signals: Ints | None, start: int, deadline: int) -> int | None:
        if signals is None:
            return None
        eligible = signals[(signals >= start) & (signals < deadline)]
        available = eligible[self.printed[eligible]]
        return int(available[0]) if len(available) else None


def targets(trades: tuple[Trade, ...]) -> Floats:
    """Return confirmed signed minute-close positions, including the zero at a forced flat."""
    position = np.zeros(RTH + 1)
    for trade in trades:
        position[trade.entry.minute + 1 : trade.end] = trade.entry.side
    return position
