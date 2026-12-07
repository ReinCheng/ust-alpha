"""Session levels, fixed-clock momentum, and multi-market catalogue rules."""

from dataclasses import replace

import numpy as np
import pandas as pd
from engine import Signal, above, below, directions
from market import OPEN_MINUTE, RTH_END, FloatArray, Market, MinuteTape
from numpy.lib.stride_tricks import sliding_window_view
from technical import donchian, rsi, true_range, wilder


def _first(condition: pd.Series, session: pd.Series) -> pd.Series:
    return condition & condition.groupby(session).cumsum().eq(1)


def value_area(close: FloatArray, volume: FloatArray, tick: float) -> tuple[float, float]:
    """Compute the contiguous 70% volume area from one completed RTH session."""
    if len(close) == 0:
        return np.nan, np.nan
    bins = np.rint(close / tick).astype(np.int64)
    base = int(bins.min())
    distribution = np.bincount(bins - base, weights=volume)
    left = right = int(distribution.argmax())
    accumulated = distribution[left]
    target = 0.7 * distribution.sum()
    while accumulated < target:
        left_volume = distribution[left - 1] if left > 0 else -1.0
        right_volume = distribution[right + 1] if right + 1 < len(distribution) else -1.0
        if left_volume >= right_volume:
            left -= 1
            accumulated += distribution[left]
        else:
            right += 1
            accumulated += distribution[right]
    return (base + left) * tick, (base + right) * tick


def _rth(frame: pd.DataFrame, start: int, end: int) -> pd.Series:
    return frame["minute"].between(start, end, inclusive="left")


def _rolling_vwap(minute: pd.DataFrame, bars: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    typical = (minute["high"] + minute["low"] + minute["close"]) / 3
    day, volume = minute["session"], minute["volume"]
    origin = typical.groupby(day).transform("first")
    relative = typical - origin
    weight = volume.groupby(day).cumsum()
    mean = (relative * volume).groupby(day).cumsum() / weight
    second = (relative**2 * volume).groupby(day).cumsum() / weight
    values = pd.DataFrame(
        {"session": day, "mid": origin + mean, "sd": np.sqrt((second - mean**2).clip(lower=0))}
    )
    values.index = pd.DatetimeIndex(values.index) + pd.Timedelta(minutes=1)
    at_close = values.reindex(bars.index, method="ffill")
    current = at_close["session"].eq(bars["session"])
    return at_close["mid"].where(current), at_close["sd"].where(current)


def _round_numbers(bars: pd.DataFrame, valid: pd.Series, tick: float) -> dict[str, Signal]:
    c, h, lo = bars["close"], bars["high"], bars["low"]
    prev = c.shift()
    next_up = (np.floor(2 * prev) + 1) / 2
    next_down = (np.ceil(2 * prev) - 1) / 2
    touch_up, touch_down = h.ge(next_up), lo.le(next_down)
    touched = directions(touch_down, touch_up).where(valid, 0)
    key = pd.DataFrame({"day": bars["session"], "level": next_up.where(touched.lt(0), next_down)})
    occurrences = touched[touched.ne(0)]
    first = ~key.loc[occurrences.index].duplicated()
    fade = touched.where(first.reindex(bars.index, fill_value=False), 0)

    breakout_up = np.floor(2 * (c - 2 * tick)) / 2
    breakout_down = np.ceil(2 * (c + 2 * tick)) / 2
    breakout_long = breakout_up.gt(breakout_up.shift()) & valid
    breakout_short = breakout_down.lt(breakout_down.shift()) & valid
    return {
        "S11": Signal(entry=fade, hold_bars=6, take_points=8 * tick),
        "S12": Signal(
            entry=directions(breakout_long, breakout_short),
            lower=np.nextafter(breakout_up, -np.inf).where(breakout_long, -np.inf),
            upper=np.nextafter(breakout_down, np.inf).where(breakout_short, np.inf),
        ),
    }


def fibonacci(bars: pd.DataFrame, valid: pd.Series) -> Signal:
    """Find current-session swing pullbacks, with frozen price stops and targets."""
    h, lo, c = (bars[column] for column in ("high", "low", "close"))
    day = bars["session"]
    tr = true_range(bars).where(day.eq(day.shift()), h - lo)
    atr = tr.groupby(day).transform(lambda series: wilder(series, 14))
    n = len(bars)
    max_age, min_age = np.zeros(n, dtype=int), np.zeros(n, dtype=int)
    largest, smallest = np.full(n, np.nan), np.full(n, np.nan)
    if n > 60:
        highs, lows = (sliding_window_view(series.to_numpy()[:-1], 60) for series in (h, lo))
        max_age[60:] = np.argmax(highs[:, ::-1], axis=1)
        min_age[60:] = np.argmin(lows[:, ::-1], axis=1)
        largest[60:] = highs.max(axis=1)
        smallest[60:] = lows.min(axis=1)
    width = largest - smallest
    usable = day.eq(day.shift(60)) & valid & (width >= 2 * atr) & (width > 0)
    with np.errstate(divide="ignore", invalid="ignore"):
        up_fraction = (largest - c.shift()) / width
        down_fraction = (c.shift() - smallest) / width
    long = usable & (max_age < min_age) & up_fraction.between(0.382, 0.618) & c.gt(c.shift())
    short = usable & (min_age < max_age) & down_fraction.between(0.382, 0.618) & c.lt(c.shift())
    lower = np.where(long, largest - 0.786 * width, np.where(short, smallest, -np.inf))
    upper = np.where(short, smallest + 0.786 * width, np.where(long, largest, np.inf))
    return Signal(
        entry=directions(long, short),
        lower=pd.Series(lower, index=bars.index),
        upper=pd.Series(upper, index=bars.index),
    )


def _opening_ranges(
    bars: pd.DataFrame,
    minute: pd.DataFrame,
    valid: pd.Series,
) -> dict[str, Signal]:
    c, day, clock = bars["close"], bars["session"], bars["minute"]
    rules: dict[str, Signal] = {}
    for rule, start, end in (("S01", 500, 530), ("S02", 630, 660), ("S03", 500, 560)):
        level = (
            minute.loc[_rth(minute, start, end)]
            .groupby("session")
            .agg(high=("high", "max"), low=("low", "min"))
        )
        ready = valid & clock.ge(end)
        top, bottom = day.map(level["high"]).where(ready), day.map(level["low"]).where(ready)
        long, short = valid & clock.gt(end) & c.gt(top), valid & clock.gt(end) & c.lt(bottom)
        first = _first(long | short, day)
        rules[rule] = Signal(
            entry=directions(long & first, short & first),
            exit_long=c.le(top if rule == "S03" else bottom),
            exit_short=c.ge(bottom if rule == "S03" else top),
        )
    return rules


def session_rules(
    bars: pd.DataFrame,
    market: Market,
    tape: MinuteTape,
    tick: float,
) -> dict[str, Signal]:
    """Build S01-S16 and M01-M03 on the registered 5-minute decision grid."""
    minute = market.minutes
    rth = minute.loc[_rth(minute, OPEN_MINUTE, RTH_END)]
    rth_by_day = rth.groupby("session")
    level = rth_by_day.agg(high=("high", "max"), low=("low", "min"), close=("close", "last"))
    days = pd.RangeIndex(len(market.dates))
    prior_spell = pd.Series(market.spells, index=days).diff().eq(0)
    prior = level.reindex(days).shift().loc[prior_spell]
    overnight = minute.loc[minute["minute"].ge(18 * 60) | minute["minute"].lt(OPEN_MINUTE)]
    on = overnight.groupby("session").agg(high=("high", "max"), low=("low", "min"))
    c, h, lo, day, clock = (
        bars[column] for column in ("close", "high", "low", "session", "minute")
    )
    valid = clock.between(OPEN_MINUTE + 5, RTH_END)
    top, bottom = day.map(prior["high"]), day.map(prior["low"])
    full_range = top - bottom
    on_top, on_floor = day.map(on["high"]).where(valid), day.map(on["low"]).where(valid)
    pivot = (top + bottom + day.map(prior["close"])) / 3
    r1, s1 = 2 * pivot - bottom, 2 * pivot - top
    vw, vw_sd = _rolling_vwap(rth, bars)

    profile = (
        pd.DataFrame.from_dict(
            {
                key: value_area(
                    group["close"].to_numpy(dtype=np.float64),
                    group["volume"].to_numpy(dtype=np.float64),
                    tick,
                )
                for key, group in rth_by_day
            },
            orient="index",
            columns=["low", "high"],
        )
        .reindex(days)
        .shift()
        .loc[prior_spell]
    )
    va_low, va_high = day.map(profile["low"]), day.map(profile["high"])
    open_ = day.map(pd.Series(tape.open_at(OPEN_MINUTE), index=days)).where(valid)
    first_rth = clock.eq(OPEN_MINUTE + 5)
    inside = valid & c.ge(va_low) & c.le(va_high)
    two_inside = inside & inside.shift(fill_value=False) & day.eq(day.shift()) & clock.diff().eq(5)
    first_inside = _first(two_inside & (open_.lt(va_low) | open_.gt(va_high)), day)
    prior_mark = pd.Series(tape.close_at(RTH_END), index=days).shift().where(prior_spell)
    settle = day.map(prior_mark)
    gap_long, gap_short = open_.lt(settle), open_.gt(settle)
    early_close = day.map(pd.Series(tape.close_at(8 * 60 + 50), index=days))
    late_close = day.map(pd.Series(tape.close_at(14 * 60 + 25), index=days))
    at_1425 = clock.eq(14 * 60 + 25)
    rejected_high = (h.gt(top) | c.shift().gt(top)) & c.lt(top) & c.gt(bottom)
    rejected_low = (lo.lt(bottom) | c.shift().lt(bottom)) & c.gt(bottom) & c.lt(top)
    rules = (
        _opening_ranges(bars, minute, valid)
        | _round_numbers(bars, valid, tick)
        | {
            "S04": Signal(
                entry=directions(valid & c.gt(top), valid & c.lt(bottom)),
                exit_long=c.le(top - full_range / 4),
                exit_short=c.ge(bottom + full_range / 4),
            ),
            "S05": Signal(
                entry=directions(valid & rejected_low, valid & rejected_high),
                exit_long=h.ge(top),
                exit_short=lo.le(bottom),
            ),
            "S06": Signal(
                entry=directions(valid & c.gt(on_top), valid & c.lt(on_floor)),
                exit_long=c.le(on_top),
                exit_short=c.ge(on_floor),
            ),
            "S07": Signal(
                entry=directions(
                    valid & lo.le(s1) & c.shift().gt(s1), valid & h.ge(r1) & c.shift().lt(r1)
                ),
                exit_long=h.ge(pivot),
                exit_short=lo.le(pivot),
            ),
            "S08": Signal(
                entry=directions(valid & above(c, r1), valid & below(c, s1)),
                exit_long=below(c, pivot),
                exit_short=above(c, pivot),
            ),
            "S09": Signal(
                entry=directions(valid & above(c, vw), valid & below(c, vw)),
                exit_long=below(c, vw),
                exit_short=above(c, vw),
            ),
            "S10": Signal(
                entry=directions(valid & c.lt(vw - 2 * vw_sd), valid & c.gt(vw + 2 * vw_sd)),
                exit_long=c.ge(vw),
                exit_short=c.le(vw),
            ),
            "S13": Signal(
                entry=directions(first_inside & open_.lt(va_low), first_inside & open_.gt(va_high)),
                exit_long=c.ge(va_high) | c.lt(va_low),
                exit_short=c.le(va_low) | c.gt(va_high),
            ),
            "S14": Signal(
                entry=directions(
                    first_rth & open_.gt(va_high) & c.gt(va_high),
                    first_rth & open_.lt(va_low) & c.lt(va_low),
                ),
                exit_long=c.le(va_high),
                exit_short=c.ge(va_low),
            ),
            "S15": Signal(
                entry=directions(
                    first_rth & gap_long & h.lt(settle), first_rth & gap_short & lo.gt(settle)
                ),
                exit_long=h.ge(settle),
                exit_short=lo.le(settle),
                close_minute=11 * 60,
            ),
            "S16": fibonacci(bars, valid),
            "M01": Signal(
                entry=directions(at_1425 & early_close.gt(open_), at_1425 & early_close.lt(open_))
            ),
            "M02": Signal(
                entry=directions(at_1425 & late_close.gt(settle), at_1425 & late_close.lt(settle))
            ),
            "M03": Signal(
                entry=directions(at_1425 & late_close.gt(open_), at_1425 & late_close.lt(open_))
            ),
        }
    )
    return {key: replace(rule, once_per_session=True) for key, rule in rules.items()}


def _trend(bars: pd.DataFrame) -> pd.Series:
    c = bars["close"]
    ma = c.groupby(bars["spell"]).transform(lambda close: close.rolling(20).mean())
    return directions(c.gt(ma), c.lt(ma))


def _asof_trend(source: pd.DataFrame, target: pd.DataFrame) -> pd.Series:
    known = source.assign(direction=_trend(source)).loc[:, ["direction", "spell"]]
    known = known.reindex(target.index, method="ffill")
    return known["direction"].where(known["spell"].eq(target["spell"]), 0).fillna(0)


def multi_timeframe(
    five: pd.DataFrame, fifteen: pd.DataFrame, sixty: pd.DataFrame
) -> dict[str, Signal]:
    """Build X01/X03 at 5-minute closes and X02 at 15-minute closes."""
    trend60_on_5 = _asof_trend(sixty, five)
    trend60_on_15 = _asof_trend(sixty, fifteen)
    trend15_on_5 = _asof_trend(fifteen, five)
    trend5 = _trend(five)
    c = five["close"]
    rs = c.groupby(five["spell"]).transform(lambda series: rsi(series, 2))
    sma = c.groupby(five["spell"]).transform(lambda series: series.rolling(5).mean())
    breakouts = [
        donchian(part, 20, 10, trend60_on_15.loc[part.index])
        for _, part in fifteen.groupby("spell", sort=False)
    ]
    x02 = Signal(
        entry=pd.concat([signal.entry for signal in breakouts]),
        exit_long=pd.concat([signal.exit_long for signal in breakouts]),
        exit_short=pd.concat([signal.exit_short for signal in breakouts]),
    )
    agree_up = trend5.gt(0) & trend15_on_5.gt(0) & trend60_on_5.gt(0)
    agree_down = trend5.lt(0) & trend15_on_5.lt(0) & trend60_on_5.lt(0)
    return {
        "X01": Signal(
            entry=directions(trend60_on_5.gt(0) & rs.lt(10), trend60_on_5.lt(0) & rs.gt(90)),
            exit_long=c.gt(sma),
            exit_short=c.lt(sma),
        ),
        "X02": x02,
        "X03": Signal(
            entry=directions(agree_up, agree_down), exit_long=~agree_up, exit_short=~agree_down
        ),
    }


def _return(bars: pd.DataFrame, size: int) -> pd.Series:
    clock = pd.Series(bars.index, index=bars.index)
    contiguous = (
        bars["session"].eq(bars["session"].shift())
        & bars["spell"].eq(bars["spell"].shift())
        & clock.diff().eq(pd.Timedelta(minutes=size))
    )
    return bars["close"].pct_change().where(contiguous)


def intermarket(
    bars: pd.DataFrame,
    dates: pd.DatetimeIndex,
    es: pd.DataFrame,
    es_dates: pd.DatetimeIndex,
    size: int,
) -> Signal:
    """Build I01 or I02 using prior-session paired Treasury and equity returns."""
    day = bars["session"]
    dates_at_bar = pd.Series(dates.take(day.to_numpy(dtype=np.int64)), index=bars.index)
    es_days = pd.Series(es_dates.take(es["session"].to_numpy(dtype=np.int64)), index=es.index)
    es_day_spells = es.groupby("session")["spell"].first()
    es_spells = pd.Series(
        es_day_spells.to_numpy(), index=es_dates.take(es_day_spells.index.to_numpy(dtype=np.int64))
    )
    x = _return(es, size).reindex(bars.index).where(dates_at_bar.eq(es_days.reindex(bars.index)))
    y = _return(bars, size).where(x.notna())
    x = x.where(y.notna())
    observations = pd.DataFrame(
        {"n": x.notna().astype(int), "x": x, "y": y, "xx": x * x, "yy": y * y, "xy": x * y}
    )
    days = pd.RangeIndex(len(dates))
    daily = observations.groupby(day).sum().reindex(days, fill_value=0)
    target_spells = bars.groupby("session")["spell"].first().reindex(days)
    feature_spells = es_spells.reindex(dates).set_axis(days)
    same_spell = (
        target_spells.eq(target_spells.shift(20))
        & feature_spells.eq(feature_spells.shift(20))
        & daily["n"].gt(0).rolling(20).sum().shift().eq(20)
    )
    trailing = daily.rolling(20).sum().shift().loc[same_spell]
    count = trailing["n"]
    mean_x, mean_y = trailing["x"] / count, trailing["y"] / count
    var_x = ((trailing["xx"] - count * mean_x**2) / (count - 1)).clip(lower=0)
    var_y = ((trailing["yy"] - count * mean_y**2) / (count - 1)).clip(lower=0)
    covariance = (trailing["xy"] - count * mean_x * mean_y) / (count - 1)
    sx, sy = day.map(var_x.pow(0.5)), day.map(var_y.pow(0.5))
    explained = day.map(covariance / var_x) * x
    if size == 15:
        z = (x - day.map(mean_x)) / sx
        corr = day.map(covariance / (var_x * var_y).pow(0.5))
        valid = z.abs().gt(2) & corr.abs().gt(0.3)
        signed = corr * x
        return Signal(entry=directions(valid & signed.gt(0), valid & signed.lt(0)), hold_minutes=15)
    residual_sd = day.map((var_y - covariance**2 / var_x).clip(lower=0).pow(0.5))
    valid = x.abs().gt(sx) & y.abs().gt(sy) & (x * y).lt(0) & (explained * y).gt(0)
    return Signal(
        entry=directions(
            valid & y.gt(0) & (explained - y).gt(residual_sd),
            valid & y.lt(0) & (y - explained).gt(residual_sd),
        ),
        hold_minutes=30,
    )
