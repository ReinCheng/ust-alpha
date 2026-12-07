"""Balance, initial balance, late spikes and naked points of control."""

from dataclasses import dataclass
from math import isfinite

import numpy as np
from day import Day, DayTrades
from execution import Broker, Exit, Mask, Trade, close_minutes, first, live_line
from market import CLOSE, HIGH, IB, LOW, NAN, Floats, aggregate, band, point_of_control, touches


@dataclass(frozen=True, slots=True, kw_only=True)
class Break:
    """Side and completed bar index of a balance event."""

    side: int
    index: int
    extreme: float = NAN
    began: int | None = None


def inside(close: Floats, low: float, high: float) -> Mask:
    """Identify strict closes inside a band."""
    return (close > low) & (close < high)


def first_break(
    bars: Floats, low: float, high: float, start: int, end: int | None = None
) -> Break | None:
    """Find the first completed bar whose close is strictly outside a known range."""
    close = bars[:, CLOSE]
    index = first((close < low) | (close > high), start, end)
    if index is None:
        return None
    return Break(side=1 if close[index] > high else -1, index=index)


def failed_break(bars: Floats, low: float, high: float, start: int, allowed: int) -> Break | None:
    """Find a close back inside after a close outside, timed in completed bars."""
    side = 0
    began = 0
    extreme = NAN
    for index in range(start, len(bars)):
        close = bars[index, CLOSE]
        if not isfinite(close):
            continue
        outside = int(close > high) - int(close < low)
        if side:
            price = bars[index, HIGH if side > 0 else LOW]
            extreme = side * max(side * extreme, side * price)
            if low < close < high:
                if index - began <= allowed:
                    return Break(side=side, index=index, extreme=extreme, began=began)
                side = 0
        if outside and outside != side:
            side, began = outside, index
            extreme = float(bars[index, HIGH if side > 0 else LOW])
    return None


def _balance_failure(
    five: Floats, low: float, high: float, high_accept: Mask, low_accept: Mask
) -> Break | None:
    probe_low = probe_high = NAN
    accepted_above = accepted_below = False
    for index, (_, h, lo, close, _) in enumerate(five):
        if h > high:
            probe_high = float(np.fmax(probe_high, h))
        if lo < low:
            probe_low = float(np.fmin(probe_low, lo))
        accepted_above = accepted_above or high_accept[index]
        accepted_below = accepted_below or low_accept[index]
        short = close < high and isfinite(probe_high) and not accepted_above
        long = close > low and isfinite(probe_low) and not accepted_below
        if short != long:
            return Break(
                side=1 if long else -1, index=index, extreme=probe_low if long else probe_high
            )
        if close < high:
            probe_high = NAN
            accepted_above = False
        if close > low:
            probe_low = NAN
            accepted_below = False
    return None


def _balance(day: Day, broker: Broker) -> DayTrades:
    if len(day.prior.bars) < 2:
        return {}
    low, high = day.prior.bars[-2:, LOW].min(), day.prior.bars[-2:, HIGH].max()
    # The first full clock-aligned bracket starts at 08:30.
    brackets = aggregate(day.session.rth[10:], 30)
    outside_high, outside_low = brackets[:, LOW] > high, brackets[:, HIGH] < low
    high_accept = outside_high & np.r_[False, outside_high[:-1]]
    low_accept = outside_low & np.r_[False, outside_low[:-1]]
    aligned_indices = (np.arange(len(brackets)) + 1) * 6 + 1
    above, below = np.zeros(len(day.five), dtype=bool), np.zeros(len(day.five), dtype=bool)
    above[aligned_indices] = high_accept
    below[aligned_indices] = low_accept

    result: DayTrades = {}
    failure = _balance_failure(day.five, low, high, above, below)
    if failure is not None:
        fill = broker.market(failure.side, (failure.index + 1) * 5)
        if fill is not None:
            target = high if fill.side > 0 else low
            result[23] = (
                broker.exit(fill, Exit(stop=failure.extreme, strict_stop=True, target=target)),
            )

    accepted = first(high_accept | low_accept)
    if accepted is not None:
        side = 1 if high_accept[accepted] else -1
        fill = broker.market(side, 10 + (accepted + 1) * 30)
        if fill is not None:
            stop = close_minutes(inside(brackets[:, CLOSE], low, high), 30, origin=10)
            target = (high if side > 0 else low) + side * (high - low)
            result[24] = (broker.exit(fill, Exit(close_signals=stop, target=target)),)
    return result


def _spike(day: Day, broker: Broker) -> tuple[Trade, ...]:
    yesterday = day.prior.last_session
    if yesterday is None:
        return ()
    base_low, base_high = band(yesterday.rth, 340, 370)
    low, high = band(yesterday.rth, 370, 400)
    latest = day.prior.bars[-1]
    top = low > base_high and high == latest[HIGH]
    bottom = high < base_low and low == latest[LOW]
    if not (top or bottom):
        return ()
    prices = day.five[:, CLOSE]
    if day.opening > high:
        side, boundary, strong = 1, low, top
        bar = first(prices > high) if strong else 0
    elif day.opening < low:
        side, boundary, strong = -1, high, bottom
        bar = first(prices < low) if strong else 0
    else:
        return ()
    if bar is None or not isfinite(prices[bar]):
        return ()
    fill = broker.market(side, (bar + 1) * 5)
    if fill is None:
        return ()
    if strong:
        plan = Exit(close_signals=close_minutes(side * prices < side * boundary))
    else:
        plan = Exit(stop=boundary, strict_stop=True)
    return (broker.exit(fill, plan),)


def _wide_ib(day: Day, broker: Broker, breakout: Break | None) -> tuple[Trade, ...]:
    low, high = day.ib_low, day.ib_high
    mid = (low + high) / 2
    tags = day.five
    short = (tags[:, HIGH] >= high) & (tags[:, LOW] > low)
    long = (tags[:, LOW] <= low) & (tags[:, HIGH] < high)
    signals = (short | long) & inside(tags[:, CLOSE], low, high)
    index = first(signals, IB // 5, None if breakout is None else breakout.index)
    if index is None:
        return ()
    side = -1 if short[index] else 1
    decision = (index + 1) * 5
    fill = broker.market(side, decision)
    if fill is None:
        return ()
    poc = point_of_control(day.session.rth[:decision], broker.tick)
    target = poc if side * (poc - mid) <= 0 else mid
    stop = (low if side > 0 else high) - side * broker.tick
    return (broker.exit(fill, Exit(target=target, stop=stop)),)


def _neutral(day: Day, broker: Broker) -> tuple[Trade, ...]:
    five = day.five
    seen_high = np.r_[np.nan, np.fmax.accumulate(five[:-1, HIGH])]
    seen_low = np.r_[np.nan, np.fmin.accumulate(five[:-1, LOW])]
    two_sides = (seen_high > day.ib_high) & (seen_low < day.ib_low)
    new_high, new_low = five[:, CLOSE] > seen_high, five[:, CLOSE] < seen_low
    index = first(two_sides & (new_high | new_low), IB // 5)
    if index is None:
        return ()
    side = -1 if new_high[index] else 1
    fill = broker.market(side, (index + 1) * 5)
    if fill is None:
        return ()
    stop = five[index, HIGH if side < 0 else LOW] - side * broker.tick
    target = (day.ib_high + day.ib_low) / 2
    return (broker.exit(fill, Exit(stop=stop, target=target)),)


def _ib_rules(day: Day, broker: Broker) -> DayTrades:
    low, high = day.ib_low, day.ib_high
    if not (isfinite(low) and high > low):
        return {}
    result: DayTrades = {29: _neutral(day, broker)}
    failed = failed_break(day.five, low, high, IB // 5, 6)
    if failed is not None:
        fill = broker.market(-failed.side, (failed.index + 1) * 5)
        if fill is not None:
            result[26] = (
                broker.exit(fill, Exit(stop=failed.extreme, target=low if fill.side < 0 else high)),
            )
    breakout = first_break(day.five, low, high, IB // 5)
    span = high - low
    if span > day.prior.ib_mean:
        result[27] = _wide_ib(day, broker, breakout)
    if breakout is not None:
        fill = broker.market(breakout.side, (breakout.index + 1) * 5)
        if fill is not None:
            if span < day.prior.ib_mean:
                stop = close_minutes(inside(day.five[:, CLOSE], low, high))
                result[28] = (broker.exit(fill, Exit(close_signals=stop)),)
            target = (high if fill.side > 0 else low) + fill.side * span
            result[30] = (broker.exit(fill, Exit(stop=(high + low) / 2, target=target)),)
    return result


def _naked_poc(day: Day, broker: Broker) -> tuple[Trade, ...]:
    yesterday, poc = day.prior.last_session, day.prior.poc
    if yesterday is None or not isfinite(poc):
        return ()
    overnight = day.session.overnight
    if touches(yesterday.post_rth, poc).any() or touches(overnight, poc).any():
        return ()
    minute = first(touches(broker.bars, poc))
    if minute is None:
        return ()
    previous = np.r_[
        yesterday.rth[:, CLOSE],
        yesterday.post_rth[:, CLOSE],
        overnight[:, CLOSE],
        broker.bars[:minute, CLOSE],
    ]
    printed = previous[np.isfinite(previous)]
    if not len(printed):
        return ()
    approach = printed[-1]
    bar = minute // 5
    finish = day.five[bar, CLOSE]
    side = int(approach < poc and finish < poc) - int(approach > poc and finish > poc)
    fill = broker.market(side, (bar + 1) * 5) if side else None
    if fill is None:
        return ()
    stop = day.five[bar, LOW if side > 0 else HIGH]
    return (broker.exit(fill, Exit(stop=stop, target=live_line(day.vwap))),)


def profile_rules(day: Day, broker: Broker) -> DayTrades:
    """Evaluate the registered W23-W31 Market Profile setups."""
    return {
        **_balance(day, broker),
        25: _spike(day, broker),
        **_ib_rules(day, broker),
        31: _naked_poc(day, broker),
    }
