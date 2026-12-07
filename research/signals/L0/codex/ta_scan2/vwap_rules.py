"""Anchored and session VWAP, London and opening ranges, Camarilla and late momentum."""

from math import isfinite

import numpy as np
from day import Day, DayTrades
from execution import Broker, Exit, Mask, Trade, close_minutes, first, live_line
from market import (
    CLOSE,
    HIGH,
    IB,
    LOW,
    OR15,
    OVERNIGHT,
    VOLUME,
    Floats,
    aggregate,
    anchored_vwap,
    band,
    london_start,
    touches,
)
from patterns import Camarilla, camarilla
from profile_rules import failed_break, first_break, inside


def _anchored_entry(
    day: Day, broker: Broker, candidates: list[tuple[Floats, int, int]]
) -> tuple[Trade, ...]:
    close, high, low = day.five[:, CLOSE], day.five[:, HIGH], day.five[:, LOW]
    signals: list[tuple[int, int, int]] = []
    for priority, (line, side, start) in enumerate(candidates):
        signed = side * (close - line)
        prior = np.r_[False, signed[:-1] > 0]
        tag = low <= line if side > 0 else high >= line
        index = first(prior & tag & (signed > 0), start)
        if index is not None:
            signals.append((index, priority, side))
    if not signals:
        return ()
    index, priority, side = min(signals)
    fill = broker.market(side, (index + 1) * 5)
    if fill is None:
        return ()
    stop = close_minutes(side * (close - candidates[priority][0]) < 0)
    return (broker.exit(fill, Exit(close_signals=stop)),)


def _release_vwap(day: Day, broker: Broker) -> tuple[Trade, ...]:
    if broker.windows:
        return ()
    calendar, date = day.calendar, day.session.day
    anchors = []
    if date in calendar.release_0830:
        anchors.append(2)
    if date in calendar.statements:
        anchors.append(68)
    lines = [
        (anchored_vwap(day.five, anchor), anchor)
        for anchor in anchors
        if isfinite(day.five[anchor, CLOSE])
    ]
    return _anchored_entry(
        day, broker, [(line, side, anchor + 1) for line, anchor in lines for side in (1, -1)]
    )


def _overnight_vwap(day: Day, broker: Broker) -> tuple[Trade, ...]:
    overnight = aggregate(day.session.overnight, 5)
    if not np.isfinite(overnight[:, CLOSE]).any():
        return ()
    lowest = int(np.nanargmin(overnight[:, LOW]))
    highest = int(np.nanargmax(overnight[:, HIGH]))
    bars = np.vstack((overnight, day.five))
    anchors = (
        (long, index)
        for long, index, boundary in ((1, lowest, LOW), (-1, highest, HIGH))
        if long * day.opening > long * overnight[index, boundary]
    )
    # Keep the final overnight bar so the first RTH pullback sees its prior close and line.
    combined = (bars[len(overnight) - 1 :, CLOSE], len(overnight) - 1)
    close, begin = combined
    high, low = day.five[:, HIGH], day.five[:, LOW]
    picks: list[tuple[int, int, Floats]] = []
    for side, index in anchors:
        line = anchored_vwap(bars, index)[begin:]
        signed = side * (close - line)
        tag = low <= line[1:] if side > 0 else high >= line[1:]
        signal = first((signed[:-1] > 0) & (signed[1:] > 0) & tag)
        if signal is not None:
            picks.append((signal, side, line[1:]))
    if not picks:
        return ()
    index, side, line = min(picks, key=lambda pick: (pick[0], -pick[1]))
    fill = broker.market(side, (index + 1) * 5)
    if fill is None:
        return ()
    stop = close_minutes(side * (day.five[:, CLOSE] - line) < 0)
    return (broker.exit(fill, Exit(close_signals=stop)),)


def _one_side(longs: Mask, shorts: Mask, start: int = 0) -> tuple[int, int] | None:
    index = first(longs ^ shorts, start)
    return (index, 1 if longs[index] else -1) if index is not None else None


def _vwap_trend(day: Day, broker: Broker) -> tuple[Trade, ...]:
    _, high, low, close, _ = day.five.T
    vwap, upper = day.vwap, day.vwap + day.sigma
    slope = vwap - np.r_[np.full(6, np.nan), vwap[:-6]]
    since_nine = np.arange(len(vwap)) >= 7
    no_breach = ~np.logical_or.accumulate(since_nine & (close < vwap))
    tagged = ((low <= vwap) & (vwap <= high)) | ((low <= upper) & (upper <= high))
    higher_low = low > np.r_[np.nan, low[:-1]]
    index = first(
        since_nine
        & (slope >= broker.tick)
        & no_breach
        & tagged
        & higher_low
        & (close > vwap)
        & (close >= (high + low) / 2)
    )
    if index is None:
        return ()
    fill = broker.market(1, (index + 1) * 5)
    if fill is None:
        return ()
    return (
        broker.exit(
            fill, Exit(stop=low[index] - broker.tick, close_signals=close_minutes(close < vwap))
        ),
    )


def _vwap_reclaim(day: Day, broker: Broker) -> tuple[Trade, ...]:
    opening, high, _, close, _ = day.five.T
    vwap = day.vwap
    idea = _one_side(
        (opening < vwap) & (close > vwap), (opening < vwap) & (high >= vwap) & (close < vwap)
    )
    if idea is None:
        return ()
    index, side = idea
    fill = broker.market(side, (index + 1) * 5)
    if fill is None:
        return ()
    stop = close_minutes(side * (close - vwap) < 0)
    return (broker.exit(fill, Exit(close_signals=stop, target=live_line(vwap + side * day.sigma))),)


def _rotating(day: Day, broker: Broker) -> tuple[Trade, ...]:
    high, low, close = day.five[:, HIGH], day.five[:, LOW], day.five[:, CLOSE]
    vwap, sigma = day.vwap, day.sigma
    sign = np.sign(close - vwap)
    nonzero = np.isfinite(sign) & (sign != 0)
    index = np.maximum.accumulate(np.where(nonzero, np.arange(len(sign)) + 1, 0))
    observed = np.r_[0.0, sign][index]
    crossings = np.r_[0, np.cumsum(observed[1:] * observed[:-1] < 0)]
    extended = np.logical_or.accumulate((high > day.ib_high) | (low < day.ib_low))
    rotating = (crossings >= 2) & ~extended & np.isfinite(day.ib_high)
    long = rotating & (low <= vwap - 2 * sigma) & (close > vwap - sigma)
    short = rotating & (high >= vwap + 2 * sigma) & (close < vwap + sigma)
    idea = _one_side(long, short, IB // 5)
    if idea is None:
        return ()
    bar, side = idea
    fill = broker.market(side, (bar + 1) * 5)
    if fill is None:
        return ()
    stop = low[bar] if side > 0 else high[bar]
    return (broker.exit(fill, Exit(stop=stop, target=live_line(vwap))),)


def _divergence(day: Day, broker: Broker) -> tuple[Trade, ...]:
    high, low, close, volume = day.five[:, [HIGH, LOW, CLOSE, VOLUME]].T
    spread = high - low
    clv = np.divide(2 * close - low - high, spread, where=spread > 0, out=np.zeros(len(close)))
    cvd = np.cumsum(clv * volume)
    past_high = np.r_[np.nan, np.fmax.accumulate(high[:-1])]
    past_low = np.r_[np.nan, np.fmin.accumulate(low[:-1])]
    high_update = np.isfinite(high) & ((high > past_high) | ~np.isfinite(past_high))
    low_update = np.isfinite(low) & ((low < past_low) | ~np.isfinite(past_low))
    count = np.arange(len(close)) + 1
    high_at = np.r_[0, np.maximum.accumulate(np.where(high_update, count, 0))[:-1]]
    low_at = np.r_[0, np.maximum.accumulate(np.where(low_update, count, 0))[:-1]]
    lookup = np.r_[np.nan, cvd]
    short = (high > past_high) & (high >= day.vwap + 2 * day.sigma) & (cvd < lookup[high_at])
    long = (low < past_low) & (low <= day.vwap - 2 * day.sigma) & (cvd > lookup[low_at])
    idea = _one_side(long, short)
    if idea is None:
        return ()
    bar, side = idea
    fill = broker.market(side, (bar + 1) * 5)
    if fill is None:
        return ()
    stop = low[bar] if side > 0 else high[bar]
    return (broker.exit(fill, Exit(stop=stop, target=live_line(day.vwap))),)


def _london(day: Day, broker: Broker) -> tuple[Trade, ...]:
    start = OVERNIGHT + london_start(day.session.day)
    low, high = band(day.session.overnight, start, OVERNIGHT)
    deadline = 190
    signal = first_break(day.five, low, high, 0, deadline // 5 - 1)
    if signal is None:
        return ()
    fill = broker.market(signal.side, (signal.index + 1) * 5)
    if fill is None:
        return ()
    stop = close_minutes(inside(day.five[:, CLOSE], low, high))
    return (broker.exit(fill, Exit(close_signals=stop, deadline=deadline)),)


def _opening_range(day: Day, broker: Broker) -> DayTrades:
    low, high = day.or_low, day.or_high
    result: DayTrades = {}
    if not (isfinite(low) and high > low):
        return result
    breakout = first_break(day.five, low, high, OR15 // 5)
    if breakout is None:
        return result
    side = breakout.side
    edge = high if side > 0 else low
    retest = touches(day.five, edge) & (side * (day.five[:, CLOSE] - edge) > 0)
    bar = first(retest, breakout.index + 1)
    if bar is not None:
        fill = broker.market(side, (bar + 1) * 5)
        if fill is not None:
            stop = day.five[bar, LOW if side > 0 else HIGH]
            result[39] = (
                broker.exit(fill, Exit(stop=stop, target=fill.price + side * (high - low))),
            )
    ready = (breakout.index + 1) * 5
    line = live_line(day.vwap)
    adverse = broker.bars[:, LOW if side > 0 else HIGH]
    invalidated = first(side * (adverse - edge) <= 0, ready)
    reaches_limit = (side * (adverse - line) <= 0) & (side * (line - edge) > 0)
    touch = first(reaches_limit, ready, invalidated)
    if touch is not None:
        fill = broker.market(side, touch + 1)
        if fill is not None:
            result[40] = (broker.exit(fill, Exit(stop=low if side > 0 else high)),)
    failed = failed_break(day.five, low, high, OR15 // 5, 3)
    if failed is not None:
        fill = broker.market(-failed.side, (failed.index + 1) * 5)
        if fill is not None:
            result[41] = (broker.exit(fill, Exit(stop=failed.extreme, target=line)),)
    return result


def _camarilla_fade(day: Day, broker: Broker, levels: Camarilla) -> tuple[Trade, ...]:
    if not levels.l3 < day.opening < levels.h3:
        return ()
    longs, shorts = touches(broker.bars, levels.l3), touches(broker.bars, levels.h3)
    minute = first(longs | shorts)
    if minute is None or longs[minute] == shorts[minute]:
        return ()
    side = 1 if longs[minute] else -1
    fill = broker.market(side, minute + 1)
    if fill is None:
        return ()
    target, stop = (levels.h3, levels.l4) if side > 0 else (levels.l3, levels.h4)
    return (broker.exit(fill, Exit(target=target, stop=stop, strict_stop=True)),)


def _camarilla_break(day: Day, broker: Broker, levels: Camarilla) -> tuple[Trade, ...]:
    prices = day.five[:, CLOSE]
    breakout = first_break(day.five, levels.l4, levels.h4, 0)
    if breakout is None:
        return ()
    side = breakout.side
    fill = broker.market(side, (breakout.index + 1) * 5)
    if fill is None:
        return ()
    invalidated = prices < levels.h3 if side > 0 else prices > levels.l3
    plan = Exit(
        target=levels.h5 if side > 0 else levels.l5, close_signals=close_minutes(invalidated)
    )
    return (broker.exit(fill, plan),)


def _fifteen(day: Day, broker: Broker) -> tuple[Trade, ...]:
    opening, _, _, close, _ = aggregate(day.session.rth[:15], 15)[0]
    side = int(close > opening) - int(close < opening)
    if not side:
        return ()
    fill = broker.market(side, 380, late=True)
    return (broker.exit(fill),) if fill is not None else ()


def vwap_rules(day: Day, broker: Broker) -> DayTrades:
    """Evaluate W32-W43 and W45 with each anchor and band available only at its close."""
    history = day.prior.bars
    levels = camarilla(*history[-1, [HIGH, LOW, CLOSE]]) if len(history) else None
    return {
        32: _release_vwap(day, broker),
        33: _overnight_vwap(day, broker),
        34: _vwap_trend(day, broker),
        35: _vwap_reclaim(day, broker),
        36: _rotating(day, broker),
        37: _divergence(day, broker),
        38: _london(day, broker),
        **_opening_range(day, broker),
        42: _camarilla_fade(day, broker, levels) if levels is not None else (),
        43: _camarilla_break(day, broker, levels) if levels is not None else (),
        45: _fifteen(day, broker),
    }
