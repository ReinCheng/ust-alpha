"""Family K: candlestick patterns K01-K06 (catalogue section 7), on 5, 15, 30 and 60-minute bars.

Definitions follow Nison (*Japanese Candlestick Charting Techniques*, 2nd ed., 2001) with the
catalogue's numbers. Body = |C - O|, range = H - L, upper shadow = H - max(O, C), lower shadow =
min(O, C) - L. Trend context (catalogue): a *down* context holds when C < SMA(10) on each of the
five bars before the pattern's first candle, an *up* context when C > SMA(10) on all five.
Where Nison says "long" or "small" real body, a body is long when it exceeds the mean body of the
ten bars before it and small when it does not (the TA-Lib convention, used because Nison gives no
number). The gaps Nison requires (star, piercing line, dark cloud cover) are kept strict, so these
patterns are rare on intraday bars of a continuous market. Every pattern is held three bars: the
target is set at the pattern bar's close and is zero from the close of the third bar after it.
"""

from collections.abc import Callable

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.ta.families_b._core import (
    BoolArray,
    Ctx,
    FloatArray,
    check_bars,
    hold_for,
    sma,
    to_series,
    wilder_atr,
)

HOLD_BARS = 3
CONTEXT_BARS = 5
CONTEXT_SMA = 10
BODY_AVG_BARS = 10


class Candles:
    """Per-bar arrays used by the pattern tests."""

    def __init__(self, bars: pd.DataFrame) -> None:
        check_bars(bars)
        self.o: FloatArray = bars["open"].to_numpy(float)
        self.h: FloatArray = bars["high"].to_numpy(float)
        self.lo: FloatArray = bars["low"].to_numpy(float)
        self.c: FloatArray = bars["close"].to_numpy(float)
        self.body: FloatArray = np.abs(self.c - self.o)
        self.rng: FloatArray = self.h - self.lo
        self.upper: FloatArray = self.h - np.maximum(self.o, self.c)
        self.lower: FloatArray = np.minimum(self.o, self.c) - self.lo
        self.bull: BoolArray = self.c > self.o
        self.bear: BoolArray = self.c < self.o
        close = bars["close"].astype(float)
        ma = sma(close, CONTEXT_SMA).to_numpy(float)
        above = pd.Series(np.where(np.isnan(ma), np.nan, (self.c > ma).astype(float)))
        below = pd.Series(np.where(np.isnan(ma), np.nan, (self.c < ma).astype(float)))
        # context for a candle at t: the five bars t-5..t-1
        self.up_ctx: BoolArray = (
            above.rolling(CONTEXT_BARS, min_periods=CONTEXT_BARS).sum().shift(1) == CONTEXT_BARS
        ).to_numpy(bool)
        self.down_ctx: BoolArray = (
            below.rolling(CONTEXT_BARS, min_periods=CONTEXT_BARS).sum().shift(1) == CONTEXT_BARS
        ).to_numpy(bool)
        # mean body of the ten bars before each bar
        self.avg_body: FloatArray = (
            pd.Series(self.body)
            .rolling(BODY_AVG_BARS, min_periods=BODY_AVG_BARS)
            .mean()
            .shift(1)
            .to_numpy(float)
        )
        atr = wilder_atr(bars, 14).to_numpy(float)
        self.atr_prev: FloatArray = np.r_[np.nan, atr[:-1]] if len(atr) else atr

    def f(self, name: str, k: int) -> FloatArray:
        """Float array ``name`` lagged by ``k`` bars (NaN before the start)."""
        x: FloatArray = getattr(self, name)
        out = np.full(len(x), np.nan)
        out[k:] = x[: len(x) - k]
        return out

    def b(self, name: str, k: int) -> BoolArray:
        """Boolean array ``name`` lagged by ``k`` bars (False before the start)."""
        x: BoolArray = getattr(self, name)
        out = np.zeros(len(x), dtype=bool)
        out[k:] = x[: len(x) - k]
        return out


def _signal(bull: BoolArray, bear: BoolArray) -> npt.NDArray[np.int8]:
    return (bull.astype(np.int8) - bear.astype(np.int8)).astype(np.int8)


def engulfing(k: Candles) -> npt.NDArray[np.int8]:
    """K01: bullish engulfing after a down context (long), bearish after an up context (short).

    Bullish: candle 1 black, candle 2 white, and the second real body engulfs the first
    (O2 <= C1, C2 >= O1, body2 > body1). Context is taken before candle 1.
    """
    o1, c1, b1 = k.f("o", 1), k.f("c", 1), k.f("body", 1)
    bull = k.b("down_ctx", 1) & k.b("bear", 1) & k.bull & (k.o <= c1) & (k.c >= o1) & (k.body > b1)
    bear = k.b("up_ctx", 1) & k.b("bull", 1) & k.bear & (k.o >= c1) & (k.c <= o1) & (k.body > b1)
    return _signal(bull, bear)


def hammer_star(k: Candles) -> npt.NDArray[np.int8]:
    """K02: hammer after a down context (long), shooting star after an up context (short).

    Hammer: lower shadow >= 2 x body and upper shadow <= 0.1 x range; shooting star mirrored.
    """
    pos = k.rng > 0
    with np.errstate(invalid="ignore"):
        hammer = pos & k.down_ctx & (k.lower >= 2 * k.body) & (k.upper <= 0.1 * k.rng)
        star = pos & k.up_ctx & (k.upper >= 2 * k.body) & (k.lower <= 0.1 * k.rng)
    return _signal(hammer, star)


def doji_reversal(k: Candles) -> npt.NDArray[np.int8]:
    """K03: doji (body <= 0.1 x range) after a 5-bar move of at least 1.5 x ATR(14): reverse.

    The move is C(t-1) - C(t-6), compared with ATR(14) at t-1.
    """
    move = k.f("c", 1) - k.f("c", 6)
    doji = (k.rng > 0) & (k.body <= 0.1 * k.rng)
    with np.errstate(invalid="ignore"):
        big = np.abs(move) >= 1.5 * k.atr_prev
    return _signal(doji & big & (move < 0), doji & big & (move > 0))


def three_soldiers(k: Candles) -> npt.NDArray[np.int8]:
    """K04: three white soldiers (long) / three black crows (short), continuation.

    Soldiers: three white candles with rising closes, each opening within the previous real body
    and closing near its high (upper shadow <= 0.25 x range). Crows mirrored.
    """
    bull = np.ones(len(k.c), dtype=bool)
    bear = np.ones(len(k.c), dtype=bool)
    for j in range(3):
        o, c = k.f("o", j), k.f("c", j)
        h, lo, r = k.f("h", j), k.f("lo", j), k.f("rng", j)
        with np.errstate(invalid="ignore"):
            bull &= (c > o) & (r > 0) & (h - c <= 0.25 * r)
            bear &= (c < o) & (r > 0) & (c - lo <= 0.25 * r)
        if j < 2:
            o1, c1 = k.f("o", j + 1), k.f("c", j + 1)
            with np.errstate(invalid="ignore"):
                bull &= (c > c1) & (o >= o1) & (o <= c1)
                bear &= (c < c1) & (o <= o1) & (o >= c1)
    return _signal(bull, bear)


def stars(k: Candles) -> npt.NDArray[np.int8]:
    """K05: morning star (long) after a down context, evening star (short) after an up context.

    Morning star: candle 1 long and black; candle 2 a small real body that gaps below candle 1's
    body (max(O2, C2) < C1); candle 3 white, closing above the midpoint of candle 1's body.
    Context is taken before candle 1.
    """
    o1, c1, b1, a1 = k.f("o", 2), k.f("c", 2), k.f("body", 2), k.f("avg_body", 2)
    o2, c2, b2, a2 = k.f("o", 1), k.f("c", 1), k.f("body", 1), k.f("avg_body", 1)
    mid = (o1 + c1) / 2
    with np.errstate(invalid="ignore"):
        morning = (
            k.b("down_ctx", 2)
            & (c1 < o1)
            & (b1 > a1)
            & (b2 <= a2)
            & (np.maximum(o2, c2) < c1)
            & k.bull
            & (k.c > mid)
        )
        evening = (
            k.b("up_ctx", 2)
            & (c1 > o1)
            & (b1 > a1)
            & (b2 <= a2)
            & (np.minimum(o2, c2) > c1)
            & k.bear
            & (k.c < mid)
        )
    return _signal(morning, evening)


def piercing_cloud(k: Candles) -> npt.NDArray[np.int8]:
    """K06: piercing line (long) after a down context, dark cloud cover (short) after an up one.

    Piercing: candle 1 long and black; candle 2 white, opening below candle 1's low and closing
    above the midpoint of candle 1's body but below its open. Dark cloud cover mirrored (opens
    above candle 1's high). Context is taken before candle 1.
    """
    o1, c1, b1, a1 = k.f("o", 1), k.f("c", 1), k.f("body", 1), k.f("avg_body", 1)
    h1, l1 = k.f("h", 1), k.f("lo", 1)
    mid = (o1 + c1) / 2
    with np.errstate(invalid="ignore"):
        pierce = (
            k.b("down_ctx", 1)
            & (c1 < o1)
            & (b1 > a1)
            & k.bull
            & (k.o < l1)
            & (k.c > mid)
            & (k.c < o1)
        )
        cloud = (
            k.b("up_ctx", 1)
            & (c1 > o1)
            & (b1 > a1)
            & k.bear
            & (k.o > h1)
            & (k.c < mid)
            & (k.c > o1)
        )
    return _signal(pierce, cloud)


def _rule(
    detect: Callable[[Candles], npt.NDArray[np.int8]],
) -> Callable[[pd.DataFrame, Ctx], pd.Series]:
    def fn(bars: pd.DataFrame, ctx: Ctx) -> pd.Series:
        del ctx
        return to_series(hold_for(detect(Candles(bars)), HOLD_BARS), bars.index)

    fn.__doc__ = detect.__doc__
    return fn


RULE_FNS: dict[str, Callable[[pd.DataFrame, Ctx], pd.Series]] = {
    "K01": _rule(engulfing),
    "K02": _rule(hammer_star),
    "K03": _rule(doji_reversal),
    "K04": _rule(three_soldiers),
    "K05": _rule(stars),
    "K06": _rule(piercing_cloud),
}
