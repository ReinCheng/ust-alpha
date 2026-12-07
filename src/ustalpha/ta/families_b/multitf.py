"""Family X: multi-timeframe rules X01-X03 (catalogue section 9), fixed bar sizes.

A higher-timeframe value at a bar close t is the value of the last higher-timeframe bar that has
closed by t (same contract segment), so it is known at t. The 60-minute trend is
``sign(C - SMA(20))`` on 60-minute bars (+1 up, -1 down). At a bar the exit is checked first,
then the entry; an opposite entry reverses.

- X01 (5-minute bars): long when the 60-minute trend is up and the 5-minute RSI(2) < 10; short
  when it is down and RSI(2) > 90. Exit a long when the 5-minute close is above its SMA(5), a short
  when below.
- X02 (15-minute bars): long when the 60-minute trend is up and the 15-minute close breaks above the
  high of the prior 20 bars (Donchian 20); short mirrored. Exit at the opposite 10-bar extreme
  (a close below the low of the prior 10 bars for a long).
- X03 (5-minute bars): +1 while C > SMA(20) on the 5, 15 and 60-minute bars, -1 while below on all
  three, 0 as soon as any one disagrees.
"""

from collections.abc import Callable

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.ta.families_b._core import (
    Ctx,
    FloatArray,
    align_to,
    check_bars,
    rsi,
    sma,
    to_series,
)


def sma_side(bars: pd.DataFrame, n: int = 20) -> pd.Series:
    """``sign(C - SMA(n))`` on a bar frame (0 during warm-up)."""
    close = bars["close"].astype(float)
    diff = (close - sma(close, n)).to_numpy(float)
    return pd.Series(np.nan_to_num(np.sign(diff)), index=bars.index)


def higher_tf(index: pd.DatetimeIndex, higher: pd.DataFrame, n: int = 20) -> FloatArray:
    """The higher-timeframe SMA side known at each close time of ``index``."""
    return align_to(index, sma_side(higher, n)).fillna(0.0).to_numpy(float)


def entry_exit(
    long_in: npt.NDArray[np.bool_],
    short_in: npt.NDArray[np.bool_],
    long_out: npt.NDArray[np.bool_],
    short_out: npt.NDArray[np.bool_],
) -> npt.NDArray[np.int8]:
    """State from entry and exit conditions: exit checked first, then entry (reverses)."""
    out = np.zeros(len(long_in), dtype=np.int8)
    pos = 0
    for i in range(len(long_in)):
        if (pos == 1 and long_out[i]) or (pos == -1 and short_out[i]):
            pos = 0
        if long_in[i]:
            pos = 1
        elif short_in[i]:
            pos = -1
        out[i] = pos
    return out


def x01(bars: pd.DataFrame, ctx: Ctx) -> pd.Series:
    """X01: 60-minute trend + 5-minute RSI(2) pullback; exit on the 5-minute close vs SMA(5)."""
    check_bars(bars)
    if ctx.bar_minutes != 5:
        raise ValueError("X01 runs on 5-minute bars")
    close = bars["close"].astype(float)
    trend = higher_tf(pd.DatetimeIndex(bars.index), ctx.bars_by_size[60])
    r2 = rsi(close, 2).to_numpy(float)
    m5 = sma(close, 5).to_numpy(float)
    c = close.to_numpy(float)
    with np.errstate(invalid="ignore"):
        target = entry_exit((trend > 0) & (r2 < 10), (trend < 0) & (r2 > 90), c > m5, c < m5)
    return to_series(target, bars.index)


def x02(bars: pd.DataFrame, ctx: Ctx) -> pd.Series:
    """X02: 60-minute trend + 15-min Donchian(20) breakout; exit at the opposite 10-bar extreme."""
    check_bars(bars)
    if ctx.bar_minutes != 15:
        raise ValueError("X02 runs on 15-minute bars")
    trend = higher_tf(pd.DatetimeIndex(bars.index), ctx.bars_by_size[60])
    c = bars["close"].to_numpy(float)
    hi20 = bars["high"].rolling(20, min_periods=20).max().shift(1).to_numpy(float)
    lo20 = bars["low"].rolling(20, min_periods=20).min().shift(1).to_numpy(float)
    lo10 = bars["low"].rolling(10, min_periods=10).min().shift(1).to_numpy(float)
    hi10 = bars["high"].rolling(10, min_periods=10).max().shift(1).to_numpy(float)
    with np.errstate(invalid="ignore"):
        target = entry_exit((trend > 0) & (c > hi20), (trend < 0) & (c < lo20), c < lo10, c > hi10)
    return to_series(target, bars.index)


def x03(bars: pd.DataFrame, ctx: Ctx) -> pd.Series:
    """X03: SMA(20) sides on 5, 15 and 60-minute bars all agree -> follow; else flat."""
    check_bars(bars)
    if ctx.bar_minutes != 5:
        raise ValueError("X03 runs on 5-minute bars")
    idx = pd.DatetimeIndex(bars.index)
    s5 = sma_side(bars).to_numpy(float)
    s15 = higher_tf(idx, ctx.bars_by_size[15])
    s60 = higher_tf(idx, ctx.bars_by_size[60])
    agree = (s5 == s15) & (s5 == s60) & (s5 != 0)
    return to_series(np.where(agree, s5, 0.0).astype(np.int8), bars.index)


RULES: dict[str, tuple[Callable[[pd.DataFrame, Ctx], pd.Series], int]] = {
    "X01": (x01, 5),
    "X02": (x02, 15),
    "X03": (x03, 5),
}
