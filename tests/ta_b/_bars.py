"""Test helper: bars in the engine's format (INTERFACE.md) built from one-minute rows."""

from collections.abc import Mapping
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

NY = "America/New_York"


def minute_frame(
    ts_start_utc: pd.DatetimeIndex,
    close: np.ndarray,
    *,
    session_date: list | np.ndarray,
    high: np.ndarray | None = None,
    low: np.ndarray | None = None,
    open_: np.ndarray | None = None,
    volume: np.ndarray | None = None,
    instrument_id: int = 1,
) -> pd.DataFrame:
    """One-minute rows (``ts`` = minute start) in the extract's layout."""
    close = np.asarray(close, dtype=float)
    open_ = np.r_[close[0], close[:-1]] if open_ is None else np.asarray(open_, dtype=float)
    high = np.maximum(open_, close) if high is None else np.asarray(high, dtype=float)
    low = np.minimum(open_, close) if low is None else np.asarray(low, dtype=float)
    volume = np.full(len(close), 100.0) if volume is None else np.asarray(volume, dtype=float)
    return pd.DataFrame(
        {
            "ts": ts_start_utc,
            "session_date": list(session_date),
            "instrument_id": instrument_id,
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": volume,
        }
    )


def build_bars(minutes: pd.DataFrame, size: int) -> pd.DataFrame:
    """B-minute bars per session (start aligned to the UTC hour), indexed by close time."""
    m = minutes.copy()
    m["start"] = m["ts"].dt.floor(f"{size}min")
    g = m.groupby(["session_date", "start"], sort=True)
    out = g.agg(
        open=("open", "first"),
        high=("high", "max"),
        low=("low", "min"),
        close=("close", "last"),
        volume=("volume", "sum"),
        instrument_id=("instrument_id", "first"),
        n_minutes=("close", "size"),
    ).reset_index()
    out["close_time"] = out["start"] + pd.Timedelta(minutes=size)
    out = out.drop(columns="start").set_index("close_time").sort_index()
    local = out.index.tz_convert(NY)
    out["tod_ny"] = local.hour * 60 + local.minute
    out["on_day"] = np.asarray(local.date) == np.asarray(out["session_date"])
    out["volume"] = out["volume"].astype(float)
    out["instrument_id"] = out["instrument_id"].astype("int64")
    return out


@dataclass(frozen=True, slots=True)
class FakeCtx:
    """The Context fields the B families read."""

    root: str
    bar_minutes: int
    bars_by_size: Mapping[int, pd.DataFrame]
    aux: Mapping[str, Mapping[int, pd.DataFrame]] = field(default_factory=dict)


def ctx_for(
    minutes: pd.DataFrame, size: int, root: str = "ZN", aux_minutes=None
) -> tuple[pd.DataFrame, FakeCtx]:
    sizes = {s: build_bars(minutes, s) for s in (1, 5, 15, 30, 60)}
    aux = {}
    if aux_minutes is not None:
        aux = {"ES": {s: build_bars(aux_minutes, s) for s in (1, 5, 15, 30, 60)}}
    return sizes[size], FakeCtx(root, size, sizes, aux)


def session_minutes_utc(session: pd.Timestamp) -> pd.DatetimeIndex:
    """Minute starts of one CME session: 18:00 New York the evening before to 16:59 on the day."""
    start = (session - pd.Timedelta(days=1)).replace(hour=18).tz_localize(NY)
    return pd.date_range(start, periods=23 * 60, freq="1min").tz_convert("UTC")


def synthetic_minutes(
    n_sessions: int,
    seed: int,
    *,
    start: str = "2015-03-02",
    price0: float = 125.0,
    tick: float = 1 / 64,
    vol_ticks: float = 1.0,
    instrument_id: int = 1,
) -> pd.DataFrame:
    """A tick-rounded random walk of one-minute bars over ``n_sessions`` weekday sessions."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range(start, periods=n_sessions)
    frames = []
    price = price0
    for d in days:
        ts = session_minutes_utc(d)
        steps = rng.normal(0.0, vol_ticks, len(ts))
        path = price + np.cumsum(steps) * tick
        close = np.round(path / tick) * tick
        open_ = np.r_[np.round(price / tick) * tick, close[:-1]]
        wiggle_hi = rng.integers(0, 2, len(ts)) * tick
        wiggle_lo = rng.integers(0, 2, len(ts)) * tick
        high = np.maximum(open_, close) + wiggle_hi
        low = np.minimum(open_, close) - wiggle_lo
        volume = rng.integers(10, 500, len(ts)).astype(float)
        frames.append(
            minute_frame(
                ts,
                close,
                session_date=[d.date()] * len(ts),
                high=high,
                low=low,
                open_=open_,
                volume=volume,
                instrument_id=instrument_id,
            )
        )
        price = float(close[-1])
    return pd.concat(frames, ignore_index=True)


def _offset(key: str) -> int:
    """Minute offset from the session start (18:00 the evening before); 'e19:00' = evening."""
    evening = key.startswith("e")
    h, m = (int(x) for x in key.lstrip("e").split(":"))
    return (h - 18) * 60 + m if evening else 6 * 60 + h * 60 + m


def scripted(
    days: Mapping[str, list[tuple[str, float]]],
    *,
    volume: Mapping[str, list[tuple[str, float]]] | None = None,
    instrument_id: int = 1,
) -> pd.DataFrame:
    """One-minute bars whose close steps to each keyed price at the keyed New York time.

    ``days`` maps a session date to ``[(time, price), ...]``; the first key should be 'e18:00'.
    A minute's open is the previous close, its high and low span open and close.
    """
    frames = []
    prev_close: float | None = None
    for day, keys in days.items():
        d = pd.Timestamp(day)
        ts = session_minutes_utc(d)
        n = len(ts)
        close = np.full(n, np.nan)
        for key, price in keys:
            close[_offset(key) :] = price
        vol = np.full(n, 100.0)
        for key, v in (volume or {}).get(day, []):
            vol[_offset(key) :] = v
        open_ = np.r_[close[0] if prev_close is None else prev_close, close[:-1]]
        frames.append(
            minute_frame(
                ts,
                close,
                session_date=[d.date()] * n,
                open_=open_,
                volume=vol,
                instrument_id=instrument_id,
            )
        )
        prev_close = float(close[-1])
    return pd.concat(frames, ignore_index=True)


def at(bars: pd.DataFrame, day: str, hhmm: str) -> pd.Timestamp:
    """UTC close time of the bar closing at New York ``hhmm`` on ``day``."""
    t = pd.Timestamp(f"{day} {hhmm}").tz_localize(NY).tz_convert("UTC")
    assert t in bars.index, t
    return t


def ohlc_bars(rows: list[tuple[float, float, float, float]], minutes: int = 5) -> pd.DataFrame:
    """Bars in the engine format from (open, high, low, close) rows, one session, consecutive."""
    arr = np.asarray(rows, dtype=float)
    start = pd.Timestamp("2015-03-04 00:05").tz_localize(NY).tz_convert("UTC")
    idx = pd.date_range(start, periods=len(arr), freq=f"{minutes}min", name="close_time")
    local = idx.tz_convert(NY)
    return pd.DataFrame(
        {
            "open": arr[:, 0],
            "high": arr[:, 1],
            "low": arr[:, 2],
            "close": arr[:, 3],
            "volume": 100.0,
            "session_date": pd.Timestamp("2015-03-04").date(),
            "instrument_id": np.int64(1),
            "n_minutes": minutes,
            "tod_ny": local.hour * 60 + local.minute,
            "on_day": True,
        },
        index=idx,
    )


def mirror(bars: pd.DataFrame, centre: float = 100.0) -> pd.DataFrame:
    """Price mirror image (x -> 2 centre - x; high and low swap)."""
    return bars.assign(
        open=2 * centre - bars["open"],
        close=2 * centre - bars["close"],
        high=2 * centre - bars["low"],
        low=2 * centre - bars["high"],
    )
