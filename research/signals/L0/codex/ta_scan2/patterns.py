"""Point-in-time daily patterns and fixed Wilder/EMA/stochastic calculations."""

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import groupby

import numpy as np
import pandas as pd
from market import (
    CLOSE,
    HIGH,
    IB,
    LOW,
    NAN,
    OPEN,
    RTH,
    Floats,
    Session,
    aggregate,
    band,
    point_of_control,
)
from scipy.signal import lfilter


@dataclass(frozen=True, slots=True, kw_only=True)
class Prior:
    """Features fixed by previous 15:00 closes in the same roll segment."""

    bars: Floats
    ib_mean: float = NAN
    pinball: float = NAN
    gap_adx: float = NAN
    gap_di: float = NAN
    poc: float = NAN
    last_session: Session | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Camarilla:
    """Third, fourth and fifth Camarilla levels in price points."""

    h3: float
    h4: float
    h5: float
    l3: float
    l4: float
    l5: float


def camarilla(high: float, low: float, close: float) -> Camarilla:
    """Compute levels from a completed RTH high, low and close."""
    span = (high - low) * 1.1
    h5 = high / low * close
    return Camarilla(
        h3=close + span / 4,
        h4=close + span / 2,
        h5=h5,
        l3=close - span / 4,
        l4=close - span / 2,
        l5=2 * close - h5,
    )


def nr(bars: Floats, length: int) -> bool:
    """Identify a strictly smallest latest RTH range among the last length bars."""
    if len(bars) < length:
        return False
    ranges = bars[-length:, HIGH] - bars[-length:, LOW]
    return bool(np.all(ranges[-1] < ranges[:-1]))


def inside_day(bars: Floats) -> bool:
    """Identify a latest completed RTH bar strictly inside the preceding bar."""
    return bool(
        len(bars) >= 2 and bars[-1, HIGH] < bars[-2, HIGH] and bars[-1, LOW] > bars[-2, LOW]
    )


def hook(bars: Floats) -> int:
    """Return the next-session side of a completed bull or bear hook."""
    if len(bars) < 2:
        return 0
    _, prior_high, prior_low, prior_close, _ = bars[-2]
    opening, high, low, close, _ = bars[-1]
    if high - low >= prior_high - prior_low:
        return 0
    if opening < prior_low and close > prior_close:
        return -1
    return int(opening > prior_high and close < prior_close)


def narrow_two_day(bars: Floats) -> bool:
    """Identify a latest two-session span strictly narrower than the preceding 19 spans."""
    if len(bars) < 21:
        return False
    left, right = bars[-21:-1], bars[-20:]
    span = np.maximum(left[:, HIGH], right[:, HIGH]) - np.minimum(left[:, LOW], right[:, LOW])
    return bool(np.all(span[-1] < span[:-1]))


def stretch(bars: Floats) -> float:
    """Return the mean distance from the open to the nearer extreme over ten completed days."""
    if len(bars) < 10:
        return NAN
    recent = bars[-10:]
    return float(
        np.minimum(recent[:, HIGH] - recent[:, OPEN], recent[:, OPEN] - recent[:, LOW]).mean()
    )


def turtle(bars: Floats) -> tuple[float, float]:
    """Return the eligible 20-session low/high, with a most-recent occurrence age of 4 or more."""
    if len(bars) < 20:
        return NAN, NAN
    recent = bars[-20:]
    low, high = recent[:, LOW].min(), recent[:, HIGH].max()
    return (
        float(low) if np.all(recent[-3:, LOW] > low) else NAN,
        float(high) if np.all(recent[-3:, HIGH] < high) else NAN,
    )


def eighty_twenty(bar: Floats) -> int:
    """Return the bullish or bearish 80-20 side from a completed nonzero-range day."""
    opening, high, low, close, _ = bar
    span = high - low
    if span <= 0:
        return 0
    open_location, close_location = (opening - low) / span, (close - low) / span
    if open_location <= 0.2 and close_location >= 0.8:
        return 1
    return -int(open_location >= 0.8 and close_location <= 0.2)


def taylor_buy_day(bars: Floats) -> bool:
    """Test an immediately preceding run of one to three RTH down-body sessions."""
    recent = bars[-4:]
    down = recent[:, CLOSE] < recent[:, OPEN]
    return bool(len(down) and down[-1] and not (len(down) == 4 and down.all()))


def _wilder(values: Floats, length: int) -> Floats:
    smoothed = np.full(len(values), np.nan)
    valid = np.flatnonzero(np.isfinite(values))
    if len(valid) >= length:
        seed = values[valid[:length]].mean()
        smoothed[valid[length - 1]] = seed
        further = valid[length:]
        if len(further):
            alpha = 1 / length
            smoothed[further] = lfilter(
                [alpha], [1, alpha - 1], values[further], zi=[seed * (1 - alpha)]
            )[0]
    return smoothed


def _division(numerator: Floats, denominator: Floats, zero: float) -> Floats:
    result = np.full(len(denominator), np.nan)
    result[denominator == 0] = zero
    np.divide(numerator, denominator, out=result, where=denominator > 0)
    return result


def _directional(bars: Floats, length: int) -> tuple[Floats, Floats]:
    high, low, close = bars[:, HIGH], bars[:, LOW], bars[:, CLOSE]
    up = np.diff(high, prepend=np.nan)
    down = -np.diff(low, prepend=np.nan)
    previous = np.r_[np.nan, close[:-1]]
    tr = np.maximum.reduce([high - low, np.abs(high - previous), np.abs(low - previous)])
    plus = np.where((up > 0) & (up > down), up, 0.0)
    minus = np.where((down > 0) & (down > up), down, 0.0)
    plus[0] = minus[0] = np.nan
    atr = _wilder(tr, length)
    return (
        100 * _division(_wilder(plus, length), atr, 0.0),
        100 * _division(_wilder(minus, length), atr, 0.0),
    )


def adx_and_di(bars: Floats, length: int) -> tuple[Floats, Floats]:
    """Return causal Wilder ADX and plus-minus DI in indicator points at each close."""
    printed = np.isfinite(bars[:, CLOSE])
    adx = np.full(len(bars), np.nan)
    di = np.full(len(bars), np.nan)
    if printed.any():
        plus, minus = _directional(bars[printed], length)
        di[printed] = plus - minus
        adx[printed] = _wilder(100 * _division(np.abs(plus - minus), plus + minus, 0.0), length)
    return adx, di


def ema(close: Floats, length: int) -> Floats:
    """Return the causal EMA with a full span of printed-bar warm-up."""
    series = pd.Series(close)
    result = series.ewm(span=length, min_periods=length, adjust=False, ignore_na=True).mean()
    return np.asarray(result.where(series.notna()), dtype=np.float64)


def _pinball(close: Floats) -> Floats:
    momentum = np.diff(close, prepend=np.nan)
    change = np.diff(momentum, prepend=np.nan)
    gains = _wilder(np.maximum(change, 0), 3)
    losses = _wilder(np.maximum(-change, 0), 3)
    return 100 * _division(gains, gains + losses, 0.5)


def anti(bars: Floats) -> tuple[Floats, Floats]:
    """Return the 7,4,10 smoothed stochastic lines at completed five-minute bars."""
    printed = np.isfinite(bars[:, CLOSE])
    k = np.full(len(bars), np.nan)
    d = np.full(len(bars), np.nan)
    data = bars[printed]
    hi = np.asarray(pd.Series(data[:, HIGH]).rolling(7).max(), dtype=np.float64)
    lo = np.asarray(pd.Series(data[:, LOW]).rolling(7).min(), dtype=np.float64)
    fast = pd.Series(100 * _division(data[:, CLOSE] - lo, hi - lo, 0.5)).rolling(4).mean()
    k[printed] = fast.to_numpy()
    d[printed] = fast.rolling(10).mean().to_numpy()
    return k, d


def with_history(sessions: list[Session]) -> Iterator[tuple[Session, Prior]]:
    """Pair each session with its prior RTH state, resetting every daily feature on rolls."""
    for _, group in groupby(sessions, key=lambda session: session.segment):
        chain = list(group)
        daily = np.vstack([aggregate(session.rth, RTH)[0] for session in chain])
        ranges = np.asarray([band(session.rth, 0, IB) for session in chain])
        widths = ranges[:, 1] - ranges[:, 0]
        pinball = _pinball(daily[:, CLOSE])
        adx, _ = adx_and_di(daily, 12)
        _, di = adx_and_di(daily, 28)
        poc = [point_of_control(session.rth, session.tick) for session in chain]
        yield chain[0], Prior(bars=daily[:0])
        for i, session in enumerate(chain[1:], 1):
            yield (
                session,
                Prior(
                    bars=daily[:i],
                    ib_mean=float(widths[i - 20 : i].mean()) if i >= 20 else NAN,
                    pinball=float(pinball[i - 1]),
                    gap_adx=float(adx[i - 1]),
                    gap_di=float(di[i - 1]),
                    poc=poc[i - 1],
                    last_session=chain[i - 1],
                ),
            )
