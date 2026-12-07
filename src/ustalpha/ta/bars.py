"""One-minute bars to B-minute bars, per contract and session (TA-SCAN).

A one-minute bar is stamped at its start (``ts``, UTC) and known at its close (``ts`` + 1 minute).
A B-minute bar starting at ``s`` (``s`` a multiple of B minutes from the UTC hour, which is also
the New York hour) aggregates the one-minute bars with ``ts`` in ``[s, s + B)`` of one session and
one contract; it is indexed by its close time ``s + B`` (UTC) and is known then. A bar never spans
a session break or a roll, because the grouping keys include the session and the contract.
"""

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

NY: Final = ZoneInfo("America/New_York")
BAR_SIZES: Final = (5, 15, 30, 60)
RAW_COLS: Final = ("ts", "session_date", "instrument_id", "open", "high", "low", "close", "volume")
BAR_COLS: Final = (
    "open",
    "high",
    "low",
    "close",
    "volume",
    "session_date",
    "instrument_id",
    "n_minutes",
    "tod_ny",
    "on_day",
)
_MIN_NS: Final = 60_000_000_000


def front_only(raw: pd.DataFrame, front: Mapping[date, int]) -> pd.DataFrame:
    """Keep the one-minute bars of each session's front contract, sorted by time.

    Args:
        raw: one root's one-minute bars (``RAW_COLS``; ``session_date`` as ``date``, ``ts`` UTC
            bar start).
        front: session date -> front ``instrument_id`` (``rolls.parquet``). Sessions not in it are
            dropped.

    Returns:
        The rows of the front contract, sorted by ``ts``, columns ``RAW_COLS``.

    Raises:
        ValueError: on a missing column, a non-UTC ``ts`` or no row left.
    """
    missing = [c for c in RAW_COLS if c not in raw.columns]
    if missing:
        msg = f"one-minute bars miss columns {missing}"
        raise ValueError(msg)
    if str(raw["ts"].dt.tz) != "UTC":
        msg = "ts must be tz-aware UTC"
        raise ValueError(msg)
    want = raw["session_date"].map(front)
    keep = want.notna().to_numpy() & (
        raw["instrument_id"].to_numpy(dtype=np.int64) == want.fillna(-1).to_numpy(dtype=np.int64)
    )
    out = raw.loc[keep, list(RAW_COLS)].sort_values("ts", kind="stable")
    if out.empty:
        msg = "no front-contract bars"
        raise ValueError(msg)
    return pd.DataFrame(out.reset_index(drop=True))


def _finish(df: pd.DataFrame, close_time: pd.DatetimeIndex) -> pd.DataFrame:
    ny = close_time.tz_convert(NY)
    tod = np.asarray(ny.hour * 60 + ny.minute, dtype=np.int64)
    ny_day = np.asarray(ny.tz_localize(None).normalize().date, dtype=object)
    on_day = ny_day == df["session_date"].to_numpy(dtype=object)
    out = df.assign(tod_ny=tod, on_day=on_day.astype(bool))
    out.index = pd.DatetimeIndex(close_time, name="close_time")
    return out.loc[:, list(BAR_COLS)]


def minute_bars(front: pd.DataFrame) -> pd.DataFrame:
    """One-minute bars in the bar format (index = close time = ``ts`` + 1 minute).

    Args:
        front: output of ``front_only``.

    Returns:
        Frame with ``BAR_COLS`` (``n_minutes`` = 1), unique sorted UTC index.
    """
    df = pd.DataFrame(
        {
            "open": front["open"].to_numpy(dtype=float),
            "high": front["high"].to_numpy(dtype=float),
            "low": front["low"].to_numpy(dtype=float),
            "close": front["close"].to_numpy(dtype=float),
            "volume": front["volume"].to_numpy(dtype=float),
            "session_date": front["session_date"].to_numpy(dtype=object),
            "instrument_id": front["instrument_id"].to_numpy(dtype=np.int64),
            "n_minutes": np.ones(len(front), dtype=np.int64),
        }
    )
    close_time = pd.DatetimeIndex(front["ts"]).as_unit("ns") + pd.Timedelta(minutes=1)
    out = _finish(df, close_time)
    if not out.index.is_unique:
        msg = "duplicate one-minute bars"
        raise ValueError(msg)
    return out


def resample(minutes: pd.DataFrame, bar_minutes: int) -> pd.DataFrame:
    """B-minute bars from one-minute bars (``minute_bars`` output), per session and contract.

    Args:
        minutes: one-minute bars in the bar format.
        bar_minutes: B, a divisor of 60.

    Returns:
        Bars in the bar format indexed by close time (bucket start + B minutes); open = first
        open, high = max, low = min, close = last close, volume = sum, ``n_minutes`` = count.
        Value at a bar uses only one-minute bars that closed at or before its close time.

    Raises:
        ValueError: if B does not divide 60.
    """
    if bar_minutes <= 0 or 60 % bar_minutes:
        msg = f"bar size {bar_minutes} must divide 60"
        raise ValueError(msg)
    start_ns = (pd.DatetimeIndex(minutes.index).as_unit("ns").asi8 - _MIN_NS).astype(np.int64)
    width = bar_minutes * _MIN_NS
    bucket = start_ns - start_ns % width
    keys = pd.DataFrame(
        {
            "bucket": bucket,
            "session_date": minutes["session_date"].to_numpy(dtype=object),
            "instrument_id": minutes["instrument_id"].to_numpy(dtype=np.int64),
        }
    )
    # A new bar starts whenever the bucket, the session or the contract changes (rows are sorted).
    change = np.ones(len(keys), dtype=bool)
    change[1:] = (
        (bucket[1:] != bucket[:-1])
        | (keys["session_date"].to_numpy()[1:] != keys["session_date"].to_numpy()[:-1])
        | (keys["instrument_id"].to_numpy()[1:] != keys["instrument_id"].to_numpy()[:-1])
    )
    gid = np.cumsum(change) - 1
    first = np.flatnonzero(change)
    last = np.concatenate([first[1:] - 1, [len(keys) - 1]])
    hi = np.maximum.reduceat(minutes["high"].to_numpy(dtype=float), first)
    lo = np.minimum.reduceat(minutes["low"].to_numpy(dtype=float), first)
    vol = np.add.reduceat(minutes["volume"].to_numpy(dtype=float), first)
    df = pd.DataFrame(
        {
            "open": minutes["open"].to_numpy(dtype=float)[first],
            "high": hi,
            "low": lo,
            "close": minutes["close"].to_numpy(dtype=float)[last],
            "volume": vol,
            "session_date": keys["session_date"].to_numpy()[first],
            "instrument_id": keys["instrument_id"].to_numpy()[first],
            "n_minutes": np.bincount(gid).astype(np.int64),
        }
    )
    close_time = pd.DatetimeIndex(bucket[first] + width, tz="UTC")
    out = _finish(df, close_time)
    if not out.index.is_unique:
        msg = "two bars share a close time (a session or contract overlaps in time)"
        raise ValueError(msg)
    return out


def segments(front: Mapping[date, int], sessions: Sequence[date]) -> list[tuple[int, list[date]]]:
    """Maximal runs of consecutive sessions with the same front contract.

    Args:
        front: session date -> front ``instrument_id``.
        sessions: the sessions to split, in order.

    Returns:
        ``[(instrument_id, [sessions...]), ...]`` in time order.
    """
    out: list[tuple[int, list[date]]] = []
    for d in sessions:
        c = int(front[d])
        if out and out[-1][0] == c:
            out[-1][1].append(d)
        else:
            out.append((c, [d]))
    return out
