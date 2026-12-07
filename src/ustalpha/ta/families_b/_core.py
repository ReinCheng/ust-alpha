"""Shared helpers for the TA-SCAN families S, M, K, P, X, I (agent B).

Bars handed to a rule are one roll segment (one contract) at one bar size, in the format of
``research/signals/L0/claude/ta_scan/INTERFACE.md``: indexed by the bar close time (UTC), columns
``open, high, low, close, volume, session_date, instrument_id, n_minutes, tod_ny, on_day``. A bar
of ``B`` minutes closing at ``c`` covers the one-minute bars that start in ``[c - B, c)``.

Indicators therefore never cross a roll and carry across sessions within the contract (catalogue,
common conventions). Session rules use the session's New York
clock: regular hours (RTH) 08:20-15:00, overnight 18:00-08:19.
"""

from collections.abc import Callable, Mapping
from typing import Final, Protocol

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.units import TREASURY_FUTURES

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

RTH_START_MIN: Final = 8 * 60 + 20
RTH_END_MIN: Final = 15 * 60
LAST_EXIT_MIN: Final = 14 * 60 + 55
COLUMNS: Final = (
    "open",
    "high",
    "low",
    "close",
    "volume",
    "session_date",
    "instrument_id",
    "tod_ny",
    "on_day",
)


def tick_size(root: str) -> float:
    """Minimum price tick in points for a Treasury futures root (ZN 1/64, ZF 1/128, ZB 1/32)."""
    try:
        return TREASURY_FUTURES[root].tick
    except KeyError as e:
        raise KeyError(f"no tick size for root {root!r}") from e


def check_bars(bars: pd.DataFrame) -> None:
    """Fail closed on a frame that is not one contract's bars indexed by UTC close time."""
    missing = [c for c in COLUMNS if c not in bars.columns]
    if missing:
        raise ValueError(f"bars lack columns {missing}")
    idx = bars.index
    if not isinstance(idx, pd.DatetimeIndex) or idx.tz is None or str(idx.tz) != "UTC":
        raise ValueError("bars must be indexed by tz-aware UTC bar close times")
    if not idx.is_monotonic_increasing or idx.has_duplicates:
        raise ValueError("bar index must be strictly increasing")
    ids = bars["instrument_id"].to_numpy()
    if len(ids) and (ids != ids[0]).any():
        raise ValueError("bars must hold one contract (one roll segment)")


def tod(bars: pd.DataFrame) -> IntArray:
    """New York minute of day of each bar's close time."""
    return bars["tod_ny"].to_numpy(dtype=np.int64)


def on_day(bars: pd.DataFrame) -> BoolArray:
    """True where the close time's New York date is the bar's session date."""
    return bars["on_day"].to_numpy(dtype=bool)


def rth_mask(bars: pd.DataFrame, bar_minutes: int) -> BoolArray:
    """True for bars lying wholly inside the session date's RTH window 08:20-15:00 New York."""
    m = tod(bars)
    return on_day(bars) & (m - bar_minutes >= RTH_START_MIN) & (m <= RTH_END_MIN)


def overnight_mask(bars: pd.DataFrame) -> BoolArray:
    """True for the session's bars that close by 08:20 New York (overnight 18:00-08:19)."""
    return ~on_day(bars) | (tod(bars) <= RTH_START_MIN)


def codes(values: pd.Series | npt.NDArray[np.object_]) -> IntArray:
    """Integer code per distinct value, in order of first appearance."""
    out, _ = pd.factorize(np.asarray(values))
    return np.asarray(out, dtype=np.int64)


def sma(x: pd.Series, n: int) -> pd.Series:
    """Simple moving average over ``n`` bars (NaN until ``n`` values)."""
    return x.rolling(n, min_periods=n).mean()


def wilder_atr(bars: pd.DataFrame, n: int = 14) -> pd.Series:
    """Wilder's average true range (seeded with the mean of the first ``n`` true ranges)."""
    prev = bars["close"].shift(1)
    tr = pd.concat(
        [bars["high"] - bars["low"], (bars["high"] - prev).abs(), (bars["low"] - prev).abs()],
        axis=1,
    ).max(axis=1)
    return wilder_smooth(tr, n)


def wilder_smooth(x: pd.Series, n: int) -> pd.Series:
    """Wilder smoothing: mean of the first ``n`` values, then ``a += (x - a) / n``."""
    vals = x.to_numpy(dtype=float)
    out = np.full(len(vals), np.nan)
    if len(vals) >= n:
        acc = float(np.mean(vals[:n]))
        out[n - 1] = acc
        for i in range(n, len(vals)):
            acc += (vals[i] - acc) / n
            out[i] = acc
    return pd.Series(out, index=x.index)


def rsi(close: pd.Series, n: int) -> pd.Series:
    """Wilder's RSI over ``n`` bars on one contract's closes."""
    d = close.diff()
    gain = wilder_smooth(d.clip(lower=0).iloc[1:], n)
    loss = wilder_smooth((-d).clip(lower=0).iloc[1:], n)
    with np.errstate(divide="ignore", invalid="ignore"):
        rs = gain / loss
        out = 100.0 - 100.0 / (1.0 + rs)
    out = out.where(loss > 0, 100.0).where(gain.notna())
    out = out.where(~((gain == 0) & (loss == 0)), 50.0)
    return out.reindex(close.index)


def hold_for(signal: npt.NDArray[np.int8] | IntArray, n: int) -> npt.NDArray[np.int8]:
    """Target that holds each nonzero signal for ``n`` bars (the signal bar and ``n - 1`` more).

    The target is set at the signal bar's close and is zero again at the close of bar
    ``t + n``, so the position (filled after bar ``t``) is held for ``n`` bars. A new signal
    restarts the count, in its own direction.
    """
    out = np.zeros(len(signal), dtype=np.int8)
    left = 0
    cur = 0
    for i, s in enumerate(signal):
        if s != 0:
            cur, left = int(s), n
        if left > 0:
            out[i] = cur
            left -= 1
        else:
            cur = 0
    return out


def align_to(target_index: pd.DatetimeIndex, source: pd.Series) -> pd.Series:
    """Last value of ``source`` known at each target time (source index = close time <= t)."""
    left = pd.DataFrame({"t": target_index})
    right = pd.DataFrame({"t": source.index, "v": source.to_numpy()})
    merged = pd.merge_asof(left, right, on="t", direction="backward")
    return pd.Series(merged["v"].to_numpy(), index=target_index)


def to_series(target: npt.NDArray[np.int8] | IntArray, index: pd.Index) -> pd.Series:
    """Target positions as an int8 series in {-1, 0, +1} on the bar index."""
    arr = np.asarray(target, dtype=np.int8)
    if arr.size and (arr.min() < -1 or arr.max() > 1):
        raise ValueError("targets must lie in {-1, 0, +1}")
    return pd.Series(arr, index=index, dtype="int8")


class Ctx(Protocol):
    """The fields of the engine's ``Context`` that families S, M, K, P, X, I read."""

    @property
    def root(self) -> str:
        """Traded root (ZF, ZN, TN, ZB, UB)."""
        ...

    @property
    def bar_minutes(self) -> int:
        """Bar size of the bars handed to the rule."""
        ...

    @property
    def bars_by_size(self) -> Mapping[int, pd.DataFrame]:
        """This segment's bars at 1, 5, 15, 30 and 60 minutes."""
        ...

    @property
    def aux(self) -> Mapping[str, Mapping[int, pd.DataFrame]]:
        """Other roots' bars (``"ES"``) by size, whole sample."""
        ...


type RuleFn = Callable[[pd.DataFrame, Ctx], pd.Series]
