"""Crabel, Raschke, Williams, Taylor and ADX gapper setups."""

from math import isfinite

import numpy as np
from day import Day, DayTrades
from execution import Broker, Exit, ExitKind, Fill, Trade, close_minutes, first, touches_stop
from market import CLOSE, ENTRY_END, HIGH, IB, LOW, band
from patterns import (
    adx_and_di,
    anti,
    eighty_twenty,
    ema,
    hook,
    inside_day,
    narrow_two_day,
    nr,
    stretch,
    taylor_buy_day,
    turtle,
)


def _crabel(day: Day, broker: Broker) -> DayTrades:
    result: DayTrades = {}
    history = day.prior.bars
    if len(history) < 10 or day.opening_minute is None:
        return result
    typical_range = float((history[-10:, HIGH] - history[-10:, LOW]).mean())
    distance = 0.8 * typical_range
    dar = broker.paired_stops(day.opening + distance, day.opening - distance, day.opening_minute)
    if dar is not None:
        result[2] = (broker.exit(dar),)
    first_open, high, low, _, _ = day.five[0]
    if not isfinite(first_open):
        return result
    padding = stretch(history)
    buy, sell = high + padding, low - padding
    orb = broker.paired_stops(buy, sell, 5)
    if orb is not None:
        stop = sell if orb.side > 0 else buy
        common = (broker.exit(orb, Exit(stop=stop)),)
        narrow4, inside = nr(history, 4), inside_day(history)
        filters = (
            True,
            narrow4,
            nr(history, 7),
            inside,
            narrow4 and inside,
            narrow_two_day(history),
        )
        result.update(
            {rule: common for rule, keep in zip((1, 3, 4, 5, 6, 7), filters, strict=True) if keep}
        )
    preference = hook(history)
    if preference:
        preferred = broker.paired_stops(buy, sell, 5, preference)
        if preferred is not None:
            result[9 if preference > 0 else 8] = (
                broker.exit(preferred, Exit(stop=sell if preference > 0 else buy)),
            )
    early = int(first_open - low <= broker.tick) - int(high - first_open <= broker.tick)
    if early and high - low >= padding:
        fill = broker.market(early, 5)
        if fill is not None:
            result[10] = (
                broker.exit(
                    fill, Exit(stop=sell if early > 0 else buy, deadline=fill.minute + 181)
                ),
            )
    hypothetical = Broker(day.session).paired_stops(buy, sell, 5) if broker.windows else orb
    if hypothetical is not None:
        result[11] = _retracements(
            day, broker, hypothetical, buy if hypothetical.side > 0 else sell
        )
    return result


def _retracements(day: Day, broker: Broker, breakout: Fill, level: float) -> tuple[Trade, ...]:
    side = breakout.side
    start = breakout.minute // 5
    favorable = day.five[:, HIGH] if side > 0 else -day.five[:, LOW]
    extreme = np.fmax.accumulate(favorable[start:])
    span = extreme - side * level
    pullback = extreme - side * day.five[start:, CLOSE]
    in_band = (span > 0) & (pullback >= 0.375 * span) & (pullback <= 0.5 * span)
    in_band[0] = False
    visits = np.flatnonzero(in_band & ~np.r_[False, in_band[:-1]])[:2]
    trades: list[Trade] = []
    for offset in visits:
        decision = (start + int(offset) + 1) * 5
        if trades and decision < trades[-1].end:
            continue
        fill = broker.market(side, decision)
        if fill is not None:
            stop = side * float(extreme[offset] - 0.625 * span[offset])
            trades.append(broker.exit(fill, Exit(stop=stop, strict_stop=True)))
    return tuple(trades)


def _probe(broker: Broker, side: int, level: float) -> int | None:
    return first(touches_stop(broker.bars, -side, level, strict=True), end=ENTRY_END)


def _after_probe(broker: Broker, side: int, level: float, entry: float) -> Fill | None:
    probe = _probe(broker, side, level)
    return broker.stop(side, entry, probe + 1) if probe is not None else None


def _turtle_and_eighty(day: Day, broker: Broker) -> DayTrades:
    result: DayTrades = {}
    history = day.prior.bars
    low, high = turtle(history)
    longs = _after_probe(broker, 1, low, low + 5 * broker.tick) if isfinite(low) else None
    shorts = _after_probe(broker, -1, high, high - 5 * broker.tick) if isfinite(high) else None
    if longs is not None and shorts is not None:
        if longs.minute == shorts.minute:
            turtle_fill = None
        else:
            turtle_fill = min(longs, shorts, key=lambda fill: fill.minute)
    else:
        turtle_fill = longs or shorts
    if turtle_fill is not None:
        stop = broker.adverse_extreme(turtle_fill) - turtle_fill.side * broker.tick
        result[12] = (broker.exit(turtle_fill, Exit(stop=stop)),)
    if len(history):
        side = eighty_twenty(history[-1])
        if side:
            level = history[-1, LOW if side > 0 else HIGH]
            fill = _after_probe(broker, side, level, level)
            if fill is not None:
                stop = broker.adverse_extreme(fill) - side * broker.tick
                result[13] = (broker.exit(fill, Exit(stop=stop)),)
    return result


def _grail_touch(
    day: Day, broker: Broker, side: int, setup: int, next_setup: int, *, average: np.ndarray
) -> tuple[Trade, ...]:
    bars = day.five
    tags = (bars[:, LOW] <= average) & (bars[:, HIGH] >= average)
    touch = first(tags, setup + 1, next_setup)
    if touch is None:
        return ()
    favorable = HIGH if side > 0 else LOW
    adverse = LOW if side > 0 else HIGH
    target = side * float(np.fmax.reduce(side * bars[setup:touch, favorable]))
    original = float(bars[touch, favorable] + side * broker.tick)
    stop = float(bars[touch, adverse])
    for index in range(touch, next_setup):
        if not tags[index]:
            break
        stop = side * min(side * stop, side * bars[index, adverse])
        level = float(bars[index, favorable] + side * broker.tick)
        ready = (index + 1) * 5
        fill = broker.stop(side, level, ready, ready + 5)
        if fill is not None:
            plan = Exit(stop=stop, target=target)
            trade = broker.exit(fill, plan)
            if trade.reason == ExitKind.STOP:
                reentry = broker.stop(side, original, trade.end, (next_setup + 1) * 5)
                if reentry is not None:
                    return trade, broker.exit(reentry, plan)
            return (trade,)
    return ()


def _grail(day: Day, broker: Broker) -> tuple[Trade, ...]:
    bars = day.five
    adx, _ = adx_and_di(bars, 14)
    average = ema(bars[:, CLOSE], 20)
    setup = np.flatnonzero((adx[1:] > 30) & (adx[:-1] <= 30)) + 1
    trades: list[Trade] = []
    for signal, following in zip(setup, np.r_[setup, len(bars) - 1][1:], strict=True):
        index, end = int(signal), int(following)
        if trades and (index + 1) * 5 < trades[-1].end:
            continue
        long = bars[index, HIGH] > bars[index - 1, HIGH] and bars[index, CLOSE] > average[index]
        short = bars[index, LOW] < bars[index - 1, LOW] and bars[index, CLOSE] < average[index]
        side = int(long) - int(short)
        if side:
            trades.extend(_grail_touch(day, broker, side, index, end, average=average))
    return tuple(trades)


def _pinball(day: Day, broker: Broker) -> tuple[Trade, ...]:
    value = day.prior.pinball
    side = int(value < 30) - int(value > 70)
    if not side:
        return ()
    level = (day.ib_high if side > 0 else day.ib_low) + side * broker.tick
    fill = broker.stop(side, level, IB)
    if fill is None:
        return ()
    plan = Exit(stop=day.ib_low if side > 0 else day.ib_high)
    trade = broker.exit(fill, plan)
    if trade.reason == ExitKind.STOP:
        reentry = broker.stop(side, level, trade.end)
        if reentry is not None:
            return trade, broker.exit(reentry, plan)
    return (trade,)


def _anti(day: Day, broker: Broker) -> tuple[Trade, ...]:
    fast, slow = anti(day.five)
    below = fast < slow
    above = fast > slow
    previous_below = below[:-3] & below[1:-2] & below[2:-1]
    previous_above = above[:-3] & above[1:-2] & above[2:-1]
    falling = (fast[:-3] > fast[1:-2]) & (fast[1:-2] > fast[2:-1])
    rising = (fast[:-3] < fast[1:-2]) & (fast[1:-2] < fast[2:-1])
    longs = previous_below & falling & (fast[3:] > fast[2:-1]) & (slow[3:] > slow[:-3])
    shorts = previous_above & rising & (fast[3:] < fast[2:-1]) & (slow[3:] < slow[:-3])
    trades: list[Trade] = []
    for offset in np.flatnonzero(longs | shorts):
        index = int(offset) + 3
        decision = (index + 1) * 5
        if trades and decision < trades[-1].end:
            continue
        side = 1 if longs[offset] else -1
        fill = broker.market(side, decision)
        if fill is None:
            continue
        hook_bars = day.five[index - 2 : index + 1]
        if side > 0:
            stop = np.fmin.reduce(hook_bars[:, LOW]) - broker.tick
            turn = below[1:] & (fast[:-1] >= slow[:-1])
        else:
            stop = np.fmax.reduce(hook_bars[:, HIGH]) + broker.tick
            turn = above[1:] & (fast[:-1] <= slow[:-1])
        trades.append(
            broker.exit(fill, Exit(stop=stop, close_signals=close_minutes(turn, origin=5)))
        )
    return tuple(trades)


def _overlap(day: Day, broker: Broker) -> tuple[Trade, ...]:
    recent = day.prior.bars[-3:]
    if len(recent) < 3:
        return ()
    low, high = recent[:, LOW].max(), recent[:, HIGH].min()
    if low > high:
        return ()
    fill = broker.paired_stops(day.ib_high + broker.tick, day.ib_low - broker.tick, IB)
    return (broker.exit(fill, Exit(stop=(high + low) / 2)),) if fill is not None else ()


def _taylor(broker: Broker, side: int, level: float) -> tuple[Trade, ...]:
    probe = _probe(broker, side, level)
    if probe is None:
        return ()
    reclaim = first(touches_stop(broker.bars, side, level, strict=True), probe + 1, ENTRY_END)
    if reclaim is None:
        return ()
    fill = broker.market(side, reclaim + 1)
    if fill is None:
        return ()
    low, high = band(broker.bars, probe, reclaim + 1)
    stop = (low if side > 0 else high) - side * broker.tick
    return (broker.exit(fill, Exit(stop=stop)),)


def _gaps_and_taylor(day: Day, broker: Broker) -> DayTrades:
    result: DayTrades = {}
    history = day.prior.bars
    if not len(history) or day.opening_minute is None:
        return result
    prior_high, prior_low, prior_close = history[-1, [HIGH, LOW, CLOSE]]
    side = int(day.opening < prior_low) - int(day.opening > prior_high)
    if side:
        fill = broker.stop(side, prior_low if side > 0 else prior_high, day.opening_minute)
        if fill is not None:
            extreme = broker.adverse_extreme(fill)
            result[18] = (broker.exit(fill, Exit(stop=extreme, strict_stop=True)),)
            if day.prior.gap_adx > 30 and side * day.prior.gap_di > 0:
                result[44] = (broker.exit(fill, Exit(stop=extreme)),)
    half_range = (prior_high - prior_low) / 2
    buy, sell = day.opening + half_range, day.opening - half_range
    fill = broker.paired_stops(buy, sell, day.opening_minute)
    if fill is not None:
        result[19] = (broker.exit(fill, Exit(stop=sell if fill.side > 0 else buy)),)
    if len(history) >= 2:
        side = int(prior_close < history[-2, LOW]) - int(prior_close > history[-2, HIGH])
        if side:
            fill = broker.stop(side, prior_high if side > 0 else prior_low, day.opening_minute)
            if fill is not None:
                stop = (prior_low if side > 0 else prior_high) - side * broker.tick
                result[20] = (broker.exit(fill, Exit(stop=stop)),)
    if taylor_buy_day(history):
        result[21] = _taylor(broker, 1, prior_low)
    if taylor_buy_day(history[:-2]):
        result[22] = _taylor(broker, -1, prior_high)
    return result


def price_rules(day: Day, broker: Broker) -> DayTrades:
    """Evaluate W01-W22 and W44 using only completed features and live orders."""
    return {
        **_crabel(day, broker),
        **_turtle_and_eighty(day, broker),
        14: _grail(day, broker),
        15: _pinball(day, broker),
        16: _anti(day, broker),
        17: _overlap(day, broker),
        **_gaps_and_taylor(day, broker),
    }
