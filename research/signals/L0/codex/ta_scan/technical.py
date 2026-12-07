"""Trend, oscillator, volatility, volume and candlestick catalogue rules."""

import numpy as np
import pandas as pd
from engine import Signal, above, below, directions, regime
from market import FloatArray
from numpy.lib.stride_tricks import sliding_window_view


def ema(values: pd.Series, span: int) -> pd.Series:
    """Return the recursive EMA, visible after a full span of observed bars."""
    return values.ewm(span=span, adjust=False, min_periods=span).mean()


def wilder(values: pd.Series, length: int) -> pd.Series:
    """Return Wilder's average with the first full simple average as its seed."""
    source = values.to_numpy(dtype=np.float64)
    valid = np.flatnonzero(np.isfinite(source))
    if len(valid) < length:
        return pd.Series(np.nan, index=values.index)
    start = valid[length - 1]
    seed = np.full(len(source), np.nan)
    seed[start] = np.mean(source[valid[:length]])
    seed[start + 1 :] = source[start + 1 :]
    return pd.Series(seed, index=values.index).ewm(alpha=1 / length, adjust=False).mean()


def rsi(close: pd.Series, length: int) -> pd.Series:
    """Compute Wilder RSI at each close, with flat windows mapped to 50."""
    change = close.diff()
    gains = wilder(change.clip(lower=0), length)
    losses = wilder(-change.clip(upper=0), length)
    total = gains + losses
    return (100 * gains / total).mask(total.eq(0), 50.0)


def true_range(bars: pd.DataFrame) -> pd.Series:
    """Compute true range in price points using the previous same-spell close."""
    high, low = bars["high"], bars["low"]
    previous = bars["close"].shift()
    return pd.Series(
        np.fmax.reduce(
            [
                (high - low).to_numpy(),
                (high - previous).abs().to_numpy(),
                (low - previous).abs().to_numpy(),
            ]
        ),
        index=bars.index,
    )


def _trailing_extreme(values: pd.Series, length: int, *, maximum: bool) -> pd.Series:
    rolling = values.shift().rolling(length)
    return rolling.max() if maximum else rolling.min()


def _dmi(bars: pd.DataFrame, tr: pd.Series) -> tuple[pd.Series, pd.Series]:
    higher = bars["high"].diff()
    lower = -bars["low"].diff()
    up = higher.where((higher > lower) & (higher > 0), 0.0).where(higher.notna())
    down = lower.where((lower > higher) & (lower > 0), 0.0).where(lower.notna())
    atr = wilder(tr.where(higher.notna()), 14)
    plus = (100 * wilder(up, 14) / atr).mask(atr.eq(0), 0.0)
    minus = (100 * wilder(down, 14) / atr).mask(atr.eq(0), 0.0)
    total = plus + minus
    delta = plus - minus
    dx = (100 * delta.abs() / total).mask(total.eq(0), 0.0)
    return delta, wilder(dx, 14)


def sar(bars: pd.DataFrame) -> pd.Series:
    """Compute Parabolic SAR at the close, in price points."""
    high = bars["high"].to_numpy(dtype=np.float64)
    low = bars["low"].to_numpy(dtype=np.float64)
    close = bars["close"].to_numpy(dtype=np.float64)
    out = np.full(len(bars), np.nan)
    if len(bars) < 2:
        return pd.Series(out, index=bars.index)
    bullish = close[1] >= close[0]
    stop = min(low[0], low[1]) if bullish else max(high[0], high[1])
    extreme = max(high[0], high[1]) if bullish else min(low[0], low[1])
    speed = 0.02
    out[1] = stop
    for bar in range(2, len(bars)):
        projected = stop + speed * (extreme - stop)
        if bullish:
            stop = min(projected, low[bar - 1], low[bar - 2])
            if low[bar] < stop:
                bullish, stop, extreme, speed = False, max(extreme, high[bar]), low[bar], 0.02
            elif high[bar] > extreme:
                extreme, speed = high[bar], min(0.20, speed + 0.02)
        else:
            stop = max(projected, high[bar - 1], high[bar - 2])
            if high[bar] > stop:
                bullish, stop, extreme, speed = True, min(extreme, low[bar]), high[bar], 0.02
            elif low[bar] < extreme:
                extreme, speed = low[bar], min(0.20, speed + 0.02)
        out[bar] = stop
    return pd.Series(out, index=bars.index)


def supertrend(bars: pd.DataFrame, atr: pd.Series) -> pd.Series:
    """Return Supertrend (10, 3) direction at the bar close."""
    mid = (bars["high"] + bars["low"]) / 2
    upper = (mid + 3 * atr).to_numpy(dtype=np.float64)
    lower = (mid - 3 * atr).to_numpy(dtype=np.float64)
    close = bars["close"].to_numpy(dtype=np.float64)
    out = np.full(len(close), np.nan)
    valid = np.flatnonzero(np.isfinite(upper))
    if not len(valid):
        return pd.Series(out, index=bars.index)
    first = valid[0]
    out[first] = trend = -1
    cap, floor = upper[first], lower[first]
    for bar in range(first + 1, len(close)):
        if upper[bar] < cap or close[bar - 1] > cap:
            cap = upper[bar]
        if lower[bar] > floor or close[bar - 1] < floor:
            floor = lower[bar]
        if trend < 0 and close[bar] > cap:
            trend = 1
        elif trend > 0 and close[bar] < floor:
            trend = -1
        out[bar] = trend
    return pd.Series(out, index=bars.index)


def slope_t(close: pd.Series, length: int) -> pd.Series:
    """Return the trailing OLS time-slope t statistic with an intercept."""
    out = np.full(len(close), np.nan)
    if len(out) >= length:
        windows = sliding_window_view(close.to_numpy(dtype=np.float64), length)
        y = windows - windows.mean(axis=1, keepdims=True)
        x = np.arange(length) - (length - 1) / 2
        xx = np.sum(x**2)
        slope = y @ x / xx
        residual = y - slope[:, None] * x
        se = np.sqrt(np.sum(residual**2, axis=1) / ((length - 2) * xx))
        with np.errstate(divide="ignore", invalid="ignore"):
            out[length - 1 :] = slope / se
    return pd.Series(out, index=close.index)


def _aroon(values: pd.Series, *, maximum: bool) -> pd.Series:
    def position(window: FloatArray) -> float:
        age = np.argmax(window[::-1]) if maximum else np.argmin(window[::-1])
        return float(100 * (25 - age) / 25)

    return values.rolling(26).apply(position, raw=True)


def _kama(close: pd.Series, efficiency: pd.Series) -> pd.Series:
    prices = close.to_numpy(dtype=np.float64)
    smoothing = (efficiency * (2 / 3 - 2 / 31) + 2 / 31).to_numpy(dtype=np.float64) ** 2
    out = np.full(len(prices), np.nan)
    if len(prices) > 10:
        out[9] = prices[9]
        for bar in range(10, len(prices)):
            out[bar] = out[bar - 1] + smoothing[bar] * (prices[bar] - out[bar - 1])
    return pd.Series(out, index=close.index)


def _heikin_ashi(bars: pd.DataFrame) -> Signal:
    close = bars[["open", "high", "low", "close"]].mean(axis=1)
    open_ = np.empty(len(close))
    open_[0] = (bars["open"].iloc[0] + bars["close"].iloc[0]) / 2
    for bar, value in enumerate(close.to_numpy()[:-1], start=1):
        open_[bar] = (open_[bar - 1] + value) / 2
    green, red = close.gt(open_), close.lt(open_)
    no_lower = green & bars["low"].ge(open_)
    no_upper = red & bars["high"].le(open_)
    long = no_lower.rolling(3).sum().eq(3)
    short = no_upper.rolling(3).sum().eq(3)
    return Signal(entry=directions(long, short), exit_long=red, exit_short=green)


def donchian(
    bars: pd.DataFrame, entry: int, exit_: int, save_side: pd.Series | None = None
) -> Signal:
    """Offer a close breakout and opposite trailing-extreme exit in price points."""
    c, h, lo = bars["close"], bars["high"], bars["low"]
    long = c.gt(_trailing_extreme(h, entry, maximum=True))
    short = c.lt(_trailing_extreme(lo, entry, maximum=False))
    if save_side is not None:
        long &= save_side.gt(0)
        short &= save_side.lt(0)
    return Signal(
        entry=directions(long, short),
        exit_long=c.lt(_trailing_extreme(lo, exit_, maximum=False)),
        exit_short=c.gt(_trailing_extreme(h, exit_, maximum=True)),
    )


def trend(
    bars: pd.DataFrame,
    tr: pd.Series,
    ma20: pd.Series,
    band_z: pd.Series,
    macd: pd.Series,
    *,
    macd_signal: pd.Series,
) -> dict[str, Signal]:
    """Build every trend rule on one roll spell, with all decisions at UTC close."""
    c, h, lo = bars["close"], bars["high"], bars["low"]
    e20 = ema(c, 20)
    atr10 = wilder(tr, 10)
    hist = macd - macd_signal
    up_hist, down_hist = above(hist, 0), below(hist, 0)
    di, adx = _dmi(bars, tr)
    tenkan = (h.rolling(9).max() + lo.rolling(9).min()) / 2
    kijun = (h.rolling(26).max() + lo.rolling(26).min()) / 2
    span_a = ((tenkan + kijun) / 2).shift(26)
    span_b = ((h.rolling(52).max() + lo.rolling(52).min()) / 2).shift(26)
    a_up, a_down = _aroon(h, maximum=True), _aroon(lo, maximum=False)
    regression = slope_t(c, 20)
    change10 = c.diff(10)
    path10 = c.diff().abs().rolling(10).sum()
    er = (change10.abs() / path10).mask(path10.eq(0), 0.0)
    kama = _kama(c, er)
    vortex = (h - lo.shift()).abs().rolling(14).sum() - (lo - h.shift()).abs().rolling(14).sum()
    trix = ema(ema(ema(c, 15), 15), 15).pct_change()
    return {
        "T01": regime(c.rolling(5).mean() - ma20),
        "T02": regime(c.rolling(10).mean() - c.rolling(50).mean()),
        "T03": regime(macd),
        "T04": regime(hist),
        "T05": Signal(
            entry=directions(up_hist & macd.gt(0), down_hist & macd.lt(0)),
            exit_long=down_hist,
            exit_short=up_hist,
        ),
        "T06": regime(c - ma20),
        "T07": donchian(bars, 20, 10),
        "T08": donchian(bars, 55, 20),
        "T09": Signal(
            entry=directions(band_z.gt(2), band_z.lt(-2)),
            exit_long=below(c, ma20),
            exit_short=above(c, ma20),
        ),
        "T10": Signal(
            entry=directions(c.gt(e20 + 2 * atr10), c.lt(e20 - 2 * atr10)),
            exit_long=below(c, e20),
            exit_short=above(c, e20),
        ),
        "T11": Signal(
            entry=directions(adx.gt(25) & di.gt(0), adx.gt(25) & di.lt(0)),
            exit_long=adx.lt(20) | below(di, 0),
            exit_short=adx.lt(20) | above(di, 0),
        ),
        "T12": regime(c - sar(bars)),
        "T13": regime(supertrend(bars, atr10)),
        "T14": Signal(
            entry=directions(
                above(tenkan, kijun) & c.gt(span_a) & c.gt(span_b),
                below(tenkan, kijun) & c.lt(span_a) & c.lt(span_b),
            ),
            exit_long=below(tenkan, kijun),
            exit_short=above(tenkan, kijun),
        ),
        "T15": Signal(
            entry=directions(
                above(a_up, a_down) & a_up.gt(70), below(a_up, a_down) & a_down.gt(70)
            ),
            exit_long=below(a_up, a_down),
            exit_short=above(a_up, a_down),
        ),
        "T16": Signal(
            entry=directions(regression.gt(2), regression.lt(-2)),
            exit_long=regression.abs().lt(1),
            exit_short=regression.abs().lt(1),
        ),
        "T17": Signal(
            entry=directions(c.gt(kama) & kama.diff().gt(0), c.lt(kama) & kama.diff().lt(0)),
            flip=True,
        ),
        "T18": Signal(
            entry=directions(er.gt(0.3) & change10.gt(0), er.gt(0.3) & change10.lt(0)),
            exit_long=er.lt(0.2),
            exit_short=er.lt(0.2),
        ),
        "T19": regime(c.diff(12), flat_at_zero=True),
        "T20": regime(vortex.where(tr.rolling(14).sum().gt(0))),
        "T21": regime(trix - trix.rolling(9).mean()),
        "T22": _heikin_ashi(bars),
    }


def _divergence(bars: pd.DataFrame, indicator: pd.Series) -> pd.Series:
    h, lo = bars["high"], bars["low"]
    new_high = h.gt(_trailing_extreme(h, 20, maximum=True))
    new_low = lo.lt(_trailing_extreme(lo, 20, maximum=False))
    last_high = indicator.where(new_high).ffill().shift()
    last_low = indicator.where(new_low).ffill().shift()
    return directions(new_low & indicator.gt(last_low), new_high & indicator.lt(last_high))


def oscillators(
    bars: pd.DataFrame,
    tr: pd.Series,
    ma20: pd.Series,
    band_z: pd.Series,
    macd: pd.Series,
    *,
    macd_signal: pd.Series,
) -> dict[str, Signal]:
    """Build all oscillator rules on one roll spell, with trailing statistics."""
    c, h, lo, vol = (bars[column] for column in ("close", "high", "low", "volume"))
    rs, fast_rs = rsi(c, 14), rsi(c, 2)
    ma5 = c.rolling(5).mean()
    max14, min14 = h.rolling(14).max(), lo.rolling(14).min()
    fast_stoch = 100 * (c - min14) / (max14 - min14)
    stoch = fast_stoch.rolling(3).mean()
    slow = stoch.rolling(3).mean()
    williams = fast_stoch - 100
    typical = (h + lo + c) / 3
    dtyp = typical.diff()
    flow = typical * vol
    positive = flow.where(dtyp.gt(0), 0).where(dtyp.notna()).rolling(14).sum()
    negative = flow.where(dtyp.lt(0), 0).where(dtyp.notna()).rolling(14).sum()
    mfi = (100 * positive / (positive + negative)).mask((positive + negative).eq(0), 50)
    tp_average = typical.rolling(20).mean()
    mad = typical.rolling(20).apply(
        lambda window: np.mean(np.abs(window - window.mean())), raw=True
    )
    cci = (typical - tp_average) / (0.015 * mad)
    buying = c - np.minimum(lo, c.shift())
    tr = tr.where(buying.notna())
    uo_ratios = [buying.rolling(n).sum() / tr.rolling(n).sum() for n in (7, 14, 28)]
    ultimate = 100 * (4 * uo_ratios[0] + 2 * uo_ratios[1] + uo_ratios[2]) / 7
    ibs = (c - lo) / (h - lo)
    return {
        "R01": Signal(
            entry=directions(above(rs, 30), below(rs, 70)),
            exit_long=above(rs, 50),
            exit_short=below(rs, 50),
        ),
        "R02": Signal(
            entry=directions(fast_rs.lt(10), fast_rs.gt(90)),
            exit_long=above(c, ma5),
            exit_short=below(c, ma5),
        ),
        "R03": Signal(
            entry=directions(above(stoch, slow) & stoch.lt(20), below(stoch, slow) & stoch.gt(80)),
            exit_long=above(stoch, 50),
            exit_short=below(stoch, 50),
        ),
        "R04": Signal(
            entry=directions(above(williams, -80), below(williams, -20)),
            exit_long=above(williams, -50),
            exit_short=below(williams, -50),
        ),
        "R05": Signal(
            entry=directions(above(cci, -100), below(cci, 100)),
            exit_long=above(cci, 0),
            exit_short=below(cci, 0),
        ),
        "R06": Signal(
            entry=directions(band_z.lt(-2), band_z.gt(2)),
            exit_long=above(c, ma20),
            exit_short=below(c, ma20),
        ),
        "R07": Signal(
            entry=directions(band_z.lt(-2), band_z.gt(2)),
            exit_long=band_z.abs().lt(0.5),
            exit_short=band_z.abs().lt(0.5),
        ),
        "R08": Signal(entry=directions(ibs.lt(0.2), ibs.gt(0.8)), hold_bars=1),
        "R09": Signal(
            entry=directions(mfi.lt(20), mfi.gt(80)),
            exit_long=above(mfi, 50),
            exit_short=below(mfi, 50),
        ),
        "R10": Signal(
            entry=directions(ultimate.lt(30), ultimate.gt(70)),
            exit_long=above(ultimate, 50),
            exit_short=below(ultimate, 50),
        ),
        "R11": Signal(
            entry=_divergence(bars, rs),
            exit_long=above(rs, 50),
            exit_short=below(rs, 50),
            hold_bars=10,
        ),
        "R12": Signal(
            entry=_divergence(bars, macd),
            exit_long=above(macd, macd_signal),
            exit_short=below(macd, macd_signal),
            hold_bars=10,
        ),
        "R13": Signal(
            entry=directions(rs.gt(70), rs.lt(30)),
            exit_long=below(rs, 50),
            exit_short=above(rs, 50),
        ),
    }


def _mother_break(bars: pd.DataFrame) -> Signal:
    h, lo, c = (bars[column].to_numpy(dtype=np.float64) for column in ("high", "low", "close"))
    out = np.zeros(len(c), dtype=np.int8)
    low_exit, high_exit = np.full(len(c), -np.inf), np.full(len(c), np.inf)
    armed = False
    mother_high, mother_low = np.inf, -np.inf
    for bar in range(1, len(c)):
        if armed and c[bar] > mother_high:
            out[bar], low_exit[bar], armed = 1, mother_low, False
        elif armed and c[bar] < mother_low:
            out[bar], high_exit[bar], armed = -1, mother_high, False
        if not armed and h[bar] < h[bar - 1] and lo[bar] > lo[bar - 1]:
            mother_high, mother_low, armed = h[bar - 1], lo[bar - 1], True
    return Signal(
        entry=pd.Series(out, index=bars.index),
        lower=pd.Series(low_exit, index=bars.index),
        upper=pd.Series(high_exit, index=bars.index),
    )


def volatility(
    bars: pd.DataFrame,
    atr: pd.Series,
    ma20: pd.Series,
    sd20: pd.Series,
    band_z: pd.Series,
) -> dict[str, Signal]:
    """Build volatility and range rules with causal setups and exits."""
    c, h, lo = bars["close"], bars["high"], bars["low"]
    width = 4 * sd20 / ma20
    squeeze = width.eq(width.rolling(120).min())
    side = directions(band_z.gt(2), band_z.lt(-2))
    times = pd.Series(np.arange(len(bars)), index=bars.index)
    last_squeeze = times.where(squeeze, -1).cummax().shift()
    last_break = times.where(side.ne(0), -2).cummax().shift()
    breadth = h - lo
    nr7 = breadth.eq(breadth.rolling(7).min()).shift(fill_value=False)
    nr_long, nr_short = nr7 & c.gt(h.shift()), nr7 & c.lt(lo.shift())
    expansion = breadth.gt(2 * atr)
    follow = directions(expansion & c.gt(bars["open"]), expansion & c.lt(bars["open"]))
    e10 = ema(c, 10)
    return {
        "V01": Signal(
            entry=side.where(last_squeeze.gt(last_break) & last_squeeze.ge(0), 0),
            exit_long=below(c, ma20),
            exit_short=above(c, ma20),
        ),
        "V02": Signal(
            entry=directions(nr_long, nr_short),
            lower=lo.shift().where(nr_long, -np.inf),
            upper=h.shift().where(nr_short, np.inf),
            hold_bars=6,
        ),
        "V03": _mother_break(bars),
        "V04": Signal(entry=follow, hold_bars=4),
        "V05": Signal(entry=-follow, hold_bars=4),
        "V06": Signal(
            entry=directions(c.gt(c.shift() + 1.5 * atr), c.lt(c.shift() - 1.5 * atr)),
            exit_long=c.lt(e10),
            exit_short=c.gt(e10),
        ),
    }


def volume(bars: pd.DataFrame) -> dict[str, Signal]:
    """Build the volume rules with prior-session medians at matching local bar time."""
    c, vol = bars["close"], bars["volume"]
    obv = (np.sign(c.diff()).fillna(0) * vol).cumsum()
    breadth = bars["high"] - bars["low"]
    multiplier = (2 * c - bars["low"] - bars["high"]) / breadth
    flow = multiplier.where(breadth.gt(0), 0.0) * vol
    cmf = flow.rolling(20).sum() / vol.rolling(20).sum()
    adl = flow.cumsum()

    pivot = bars.pivot_table(index="session", columns="minute", values="volume", aggfunc="first")
    pivot = pivot.reindex(range(int(pivot.index.min()), int(pivot.index.max()) + 1))
    trailing = pivot.rolling(20).median().shift()
    reference = trailing.to_numpy()[
        trailing.index.get_indexer(pd.Index(bars["session"])),
        trailing.columns.get_indexer(pd.Index(bars["minute"])),
    ]
    spike = vol.gt(3 * reference)
    impulse = directions(spike & c.gt(bars["open"]), spike & c.lt(bars["open"]))
    fade = cmf.abs().lt(0.05)
    return {
        "U01": regime(obv - obv.rolling(20).mean()),
        "U02": Signal(entry=impulse, hold_bars=3),
        "U03": Signal(entry=-impulse, hold_bars=3),
        "U04": Signal(entry=directions(cmf.gt(0.1), cmf.lt(-0.1)), exit_long=fade, exit_short=fade),
        "U05": regime(adl - ema(adl, 10)),
    }


def candles(bars: pd.DataFrame, atr: pd.Series) -> dict[str, Signal]:
    """Build Nison candle patterns and three-bar exits at the completed close."""
    o, h, lo, c = (bars[column] for column in ("open", "high", "low", "close"))
    ma10 = c.rolling(10).mean()
    down = c.lt(ma10).rolling(5).sum().eq(5)
    up = c.gt(ma10).rolling(5).sum().eq(5)
    white, black = c.gt(o), c.lt(o)
    bottom, top = o.where(white, c), c.where(white, o)
    body, span = top - bottom, h - lo
    long_body = body.gt(0.5 * span)
    low_wick, high_wick = bottom - lo, h - top
    engulf = (
        bottom.le(bottom.shift())
        & top.ge(top.shift())
        & (bottom.lt(bottom.shift()) | top.gt(top.shift()))
    )
    hammer = body.gt(0) & low_wick.ge(2 * body) & high_wick.le(0.1 * span)
    shooting = body.gt(0) & high_wick.ge(2 * body) & low_wick.le(0.1 * span)
    doji = span.gt(0) & body.le(0.1 * span)
    prior_move = c.shift() - c.shift(6)
    prior_atr = atr.shift()
    soldier = white & long_body & high_wick.le(0.1 * span)
    crow = black & long_body & low_wick.le(0.1 * span)
    white_advance = o.ge(o.shift()) & o.le(c.shift()) & c.gt(c.shift())
    black_advance = o.le(o.shift()) & o.ge(c.shift()) & c.lt(c.shift())
    small_star = body.shift().le(0.5 * body.shift(2))
    first_mid = (o.shift(2) + c.shift(2)) / 2
    pair_mid = (o.shift() + c.shift()) / 2
    return {
        "K01": Signal(
            entry=directions(
                down.shift(2, fill_value=False) & black.shift(fill_value=False) & white & engulf,
                up.shift(2, fill_value=False) & white.shift(fill_value=False) & black & engulf,
            ),
            hold_bars=3,
        ),
        "K02": Signal(
            entry=directions(
                down.shift(fill_value=False) & hammer, up.shift(fill_value=False) & shooting
            ),
            hold_bars=3,
        ),
        "K03": Signal(
            entry=directions(
                doji & prior_move.le(-1.5 * prior_atr), doji & prior_move.ge(1.5 * prior_atr)
            ),
            hold_bars=3,
        ),
        "K04": Signal(
            entry=directions(
                up.shift(3, fill_value=False)
                & soldier.rolling(3).sum().eq(3)
                & white_advance.rolling(2).sum().eq(2),
                down.shift(3, fill_value=False)
                & crow.rolling(3).sum().eq(3)
                & black_advance.rolling(2).sum().eq(2),
            ),
            hold_bars=3,
        ),
        "K05": Signal(
            entry=directions(
                down.shift(3, fill_value=False)
                & black.shift(2, fill_value=False)
                & long_body.shift(2, fill_value=False)
                & small_star
                & top.shift().lt(bottom.shift(2))
                & white
                & long_body
                & c.gt(first_mid),
                up.shift(3, fill_value=False)
                & white.shift(2, fill_value=False)
                & long_body.shift(2, fill_value=False)
                & small_star
                & bottom.shift().gt(top.shift(2))
                & black
                & long_body
                & c.lt(first_mid),
            ),
            hold_bars=3,
        ),
        "K06": Signal(
            entry=directions(
                down.shift(2, fill_value=False)
                & black.shift(fill_value=False)
                & long_body.shift(fill_value=False)
                & o.lt(lo.shift())
                & white
                & c.gt(pair_mid)
                & c.lt(o.shift()),
                up.shift(2, fill_value=False)
                & white.shift(fill_value=False)
                & long_body.shift(fill_value=False)
                & o.gt(h.shift())
                & black
                & c.lt(pair_mid)
                & c.gt(o.shift()),
            ),
            hold_bars=3,
        ),
    }


def bar_rules(bars: pd.DataFrame) -> dict[str, Signal]:
    """Build all non-session indicator, volume and candlestick rules in a single spell."""
    c = bars["close"]
    tr = true_range(bars)
    atr = wilder(tr, 14)
    ma20 = c.rolling(20).mean()
    sd20 = c.rolling(20).std(ddof=0)
    z20 = (c - ma20) / sd20
    macd = ema(c, 12) - ema(c, 26)
    macd_signal = ema(macd, 9)
    return (
        trend(bars, tr, ma20, z20, macd, macd_signal=macd_signal)
        | oscillators(bars, tr, ma20, z20, macd, macd_signal=macd_signal)
        | volatility(bars, atr, ma20, sd20, z20)
        | volume(bars)
        | candles(bars, atr)
    )
