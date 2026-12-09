"""PAT-2 screener C: front-contract minutes, causal 2 h / 4 h / daily bars, ATR and relative volume.

Conventions (rulings R1-R9 in ``REPORT.md``):

- Minutes are the front contract of each session (``ref/v1/rolls_volume``: the previous session's
  volume leader), years 2010-2024 only; the loader refuses any end on or after 2025-01-01.
- A *segment* is one contract's uninterrupted run as the front. Bars, ATR, pivots and patterns
  never cross a segment boundary (no pattern across a roll).
- 2 h and 4 h bars: all hours, anchored at 18:00 New York (the Globex open), never spanning the
  17:00-18:00 halt; the last bar of a session is a stub (16:00-17:00 or 14:00-17:00). A bar is known
  at its nominal end (for example 10:00 for the 08:00-10:00 bar).
- Daily bars: the Globex session's minutes that start before 15:00 New York, so the bar closes at
  the 15:00 mark (TA-3 convention); minutes 15:00-17:00 are not in any daily bar.
- ATR: Wilder ATR(14) on the bar series of one segment; ``atr_prev[t]`` = ATR of bar t-1 (the value
  a decision at the close of bar t may use).
- RVOL: bar volume over the median volume of the same bar-of-day in the prior 20 sessions (front
  series, current session excluded, at least 10 sessions); on the first session of a segment the
  volume filter is off (catalogue G4).
"""

import itertools
import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.data._duckdb import connect_utc

type FloatArr = npt.NDArray[np.float64]
type IntArr = npt.NDArray[np.int64]
type BoolArr = npt.NDArray[np.bool_]

NY: Final = "America/New_York"
ROOTS: Final = ("ZN", "ZT", "ZF", "ZB", "UB")
SIZES: Final = ("2h", "4h", "1d")
SEAL: Final = date(2025, 1, 1)
FIRST_YEAR: Final = 2010
MIN_NS: Final = 60_000_000_000
OPEN_MOD: Final = 18 * 60  # Globex open, New York minute of day
DAILY_CUT_OFF: Final = 21 * 60  # 15:00 New York as minutes after the 18:00 open
CLOSE_OFF: Final = 23 * 60  # 17:00 New York as minutes after the 18:00 open
SIZE_MINUTES: Final[dict[str, int]] = {"2h": 120, "4h": 240, "1d": DAILY_CUT_OFF}
ATR_N: Final = 14
RVOL_N: Final = 20
RVOL_MIN_OBS: Final = 10
RTH_LO: Final = 8 * 60 + 20
RTH_HI: Final = 15 * 60
ON_END_OFF: Final = (RTH_LO - OPEN_MOD) % 1440  # 08:20 as minutes after the open (860)

_SQL: Final = """
SELECT b.ts_event AS ts, b.open, b.high, b.low, b.close, CAST(b.volume AS DOUBLE) AS volume,
    b.session_date, b.instrument_id
FROM read_parquet($bars, hive_partitioning = true) b
JOIN (SELECT CAST(session_date AS DATE) AS sd, CAST(front_id AS UINTEGER) AS fid
      FROM read_parquet($rolls) WHERE root = $root AND front_id IS NOT NULL) r
  ON r.sd = b.session_date AND r.fid = b.instrument_id
WHERE b.year BETWEEN $y0 AND $y1 AND b.session_date <= $end
ORDER BY b.ts_event
"""


def day_int(d: date) -> int:
    """Days since 1970-01-01 of a date (the integer session key used everywhere here)."""
    return int(np.datetime64(d, "D").astype(np.int64))


def int_day(k: int) -> date:
    """Inverse of ``day_int``."""
    return pd.Timestamp(np.datetime64(int(k), "D")).date()


def check_end(end: date) -> date:
    """Refuse any read that reaches the sealed holdout (2025-01-01 or later)."""
    if end >= SEAL:
        msg = f"end {end} is in the sealed holdout (>= {SEAL})"
        raise ValueError(msg)
    return end


@dataclass(frozen=True, slots=True, kw_only=True)
class Minutes:
    """Front-contract one-minute bars of one root (time order), with segment and clock fields."""

    root: str
    ts: IntArr  # bar start, UTC ns
    o: FloatArr
    h: FloatArr
    lo: FloatArr
    c: FloatArr
    v: FloatArr
    sess: IntArr  # session date (day_int)
    seg: IntArr  # segment id (0, 1, ...)
    mod: IntArr  # New York minute of day of the bar start
    nyday: IntArr  # New York calendar date of the bar start (day_int)
    seg_tick: FloatArr  # minimum price increment observed in each segment, points
    seg_roll: BoolArr  # segment ends at a roll inside the read range (not at the read end)

    @property
    def off(self) -> IntArr:
        """Minutes after the 18:00 open of the session (0..1439)."""
        return np.asarray((self.mod - OPEN_MOD) % 1440, dtype=np.int64)


def observed_tick(prices: FloatArr) -> float:
    """Smallest positive step between distinct prices (on a 1/1024 grid), points."""
    u = np.unique(np.round(np.asarray(prices, dtype=float) * 1024.0))
    if len(u) < 2:
        msg = "cannot infer a tick from fewer than two price levels"
        raise ValueError(msg)
    return float(np.diff(u).min() / 1024.0)


def load_minutes(root: str, end: date, data_dir: Path) -> Minutes:
    """Front-contract minutes of ``root`` from 2010 through ``end`` (fail closed on the seal).

    The front of session d is ``rolls_volume``'s ``front_id`` (the previous session's volume
    leader). A segment ends at a roll when the next session in the read range has another front.
    """
    check_end(end)
    bars = data_dir / "norm" / "v1" / "ohlcv-1m" / f"root={root}" / "**" / "*.parquet"
    rolls = data_dir / "ref" / "v1" / "rolls_volume.parquet"
    params = {
        "bars": str(bars),
        "rolls": str(rolls),
        "root": root,
        "y0": FIRST_YEAR,
        "y1": end.year,
        "end": end,
    }
    with connect_utc() as con:
        df = con.execute(_SQL, params).df()
    if df.empty:
        msg = f"{root}: no front minutes through {end}"
        raise ValueError(msg)
    ts = pd.DatetimeIndex(df["ts"])
    ts = ts.tz_localize("UTC") if ts.tz is None else ts.tz_convert("UTC")
    ny = ts.tz_convert(NY)
    sess = pd.to_datetime(df["session_date"]).to_numpy().astype("datetime64[D]").astype(np.int64)
    if sess.max() >= day_int(SEAL):
        msg = "a session in the sealed holdout was read"
        raise ValueError(msg)
    iid = df["instrument_id"].to_numpy(dtype=np.int64)
    seg = np.r_[0, np.cumsum(iid[1:] != iid[:-1])].astype(np.int64)
    close = df["close"].to_numpy(dtype=float)
    n_seg = int(seg[-1]) + 1
    seg_tick = np.array([observed_tick(close[seg == k]) for k in range(n_seg)])
    seg_roll = np.ones(n_seg, dtype=bool)
    seg_roll[-1] = False  # the read ends inside the last segment: no roll is known there
    return Minutes(
        root=root,
        ts=np.asarray(ts.as_unit("ns").asi8, dtype=np.int64),
        o=df["open"].to_numpy(dtype=float),
        h=df["high"].to_numpy(dtype=float),
        lo=df["low"].to_numpy(dtype=float),
        c=close,
        v=df["volume"].to_numpy(dtype=float),
        sess=sess,
        seg=seg,
        mod=np.asarray(ny.hour * 60 + ny.minute, dtype=np.int64),
        nyday=np.asarray(
            ny.normalize().tz_localize(None).to_numpy().astype("datetime64[D]")
        ).astype(np.int64),
        seg_tick=seg_tick,
        seg_roll=seg_roll,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Marks:
    """15:00 marks of one root: the close of the last minute starting 14:00-14:59 New York."""

    sess: IntArr  # session (day_int), ascending
    minute: IntArr  # index into Minutes
    ns: IntArr  # mark time (minute close, UTC ns)
    px: FloatArr
    seg: IntArr


def marks_of(m: Minutes) -> Marks:
    """Marks per session (sessions without a 14:00-14:59 bar on their own date have none)."""
    ok = (m.mod // 60 == 14) & (m.nyday == m.sess)
    idx = np.flatnonzero(ok)
    sess = m.sess[idx]
    last = np.r_[sess[1:] != sess[:-1], True]
    idx = idx[last]
    return Marks(sess=m.sess[idx], minute=idx, ns=m.ts[idx] + MIN_NS, px=m.c[idx], seg=m.seg[idx])


@dataclass(frozen=True, slots=True, kw_only=True)
class Bars:
    """Bars of one root and size, all segments in time order."""

    size: str
    seg: IntArr
    sess: IntArr
    bin: IntArr
    o: FloatArr
    h: FloatArr
    lo: FloatArr
    c: FloatArr
    v: FloatArr
    i0: IntArr  # first minute index
    i1: IntArr  # last minute index
    end_ns: IntArr  # nominal bar end, UTC ns (the time the bar is known)
    end_mod: IntArr  # nominal end, New York minute of day
    end_off: IntArr  # nominal end, minutes after the 18:00 open
    atr_prev: FloatArr  # Wilder ATR(14) of bar t-1 (NaN in a segment's first 14 bars)
    rvol: FloatArr
    rvol_ok: BoolArr  # RVOL >= 1.5, or the filter is off (first session of a segment)

    def __len__(self) -> int:
        return len(self.c)

    def seg_bounds(self) -> list[tuple[int, int]]:
        """[start, stop) bar ranges of each segment."""
        cut = np.flatnonzero(np.r_[True, self.seg[1:] != self.seg[:-1], True])
        return [(int(a), int(b)) for a, b in itertools.pairwise(cut)]


def wilder_atr_prev(h: FloatArr, lo: FloatArr, c: FloatArr, n: int = ATR_N) -> FloatArr:
    """Wilder ATR(n) of bar t-1 at position t, for one segment (NaN until n+1 bars exist)."""
    m = len(c)
    tr = h - lo
    if m > 1:
        pc = c[:-1]
        tr[1:] = np.maximum.reduce([h[1:] - lo[1:], np.abs(h[1:] - pc), np.abs(lo[1:] - pc)])
    atr = np.full(m, np.nan)
    if m >= n:
        atr[n - 1] = tr[:n].mean()
        for t in range(n, m):
            atr[t] = (atr[t - 1] * (n - 1) + tr[t]) / n
    return np.r_[np.nan, atr[:-1]] if m else atr


def build_bars(m: Minutes, size: str, rvol_min: float = 1.5) -> Bars:
    """Aggregate minutes into causal bars of ``size`` (module conventions)."""
    if size not in SIZE_MINUTES:
        msg = f"unknown bar size {size!r}"
        raise ValueError(msg)
    off = m.off
    keep = np.ones(len(off), dtype=bool) if size != "1d" else off < DAILY_CUT_OFF
    idx = np.flatnonzero(keep)
    span = SIZE_MINUTES[size]
    b = (off[idx] // span) if size != "1d" else np.zeros(len(idx), dtype=np.int64)
    seg, sess = m.seg[idx], m.sess[idx]
    new = np.r_[True, (seg[1:] != seg[:-1]) | (sess[1:] != sess[:-1]) | (b[1:] != b[:-1])]
    starts = np.flatnonzero(new)
    stops = np.r_[starts[1:], len(idx)]
    first, last = idx[starts], idx[stops - 1]
    o = m.o[first]
    hh = np.maximum.reduceat(m.h[idx], starts)
    ll = np.minimum.reduceat(m.lo[idx], starts)
    vv = np.add.reduceat(m.v[idx], starts)
    cc = m.c[last]
    bins = b[starts]
    if size == "1d":
        end_off = np.full(len(bins), span)
    else:  # the session closes at 17:00 (offset 1380) unless a later minute exists
        end_off = np.minimum((bins + 1) * span, np.maximum(CLOSE_OFF, off[last] + 1))
    end_ns = m.ts[first] + (end_off - off[first]) * MIN_NS
    end_mod = (end_off + OPEN_MOD) % 1440
    bseg, bsess = m.seg[first], m.sess[first]
    atr = np.full(len(cc), np.nan)
    cut = np.flatnonzero(np.r_[True, bseg[1:] != bseg[:-1], True])
    for a, z in itertools.pairwise(cut):
        atr[a:z] = wilder_atr_prev(hh[a:z].copy(), ll[a:z].copy(), cc[a:z].copy())
    rvol = relative_volume(vv, bsess, bins)
    seg_first_sess = pd.Series(bsess).groupby(bseg).transform("min").to_numpy()
    rvol_ok = (np.nan_to_num(rvol, nan=0.0) >= rvol_min) | (bsess == seg_first_sess)
    return Bars(
        size=size,
        seg=bseg,
        sess=bsess,
        bin=bins.astype(np.int64),
        o=o,
        h=hh,
        lo=ll,
        c=cc,
        v=vv,
        i0=first,
        i1=last,
        end_ns=end_ns.astype(np.int64),
        end_mod=end_mod.astype(np.int64),
        end_off=end_off.astype(np.int64),
        atr_prev=atr,
        rvol=rvol,
        rvol_ok=rvol_ok,
    )


def relative_volume(v: FloatArr, sess: IntArr, bins: IntArr) -> FloatArr:
    """Volume over the median of the same bin in the prior ``RVOL_N`` sessions (causal)."""
    frame = pd.DataFrame({"v": v, "sess": sess, "bin": bins})
    med = frame.groupby("bin")["v"].transform(
        lambda s: s.rolling(RVOL_N, min_periods=RVOL_MIN_OBS).median().shift(1)
    )
    out = v / med.to_numpy(dtype=float)
    return np.where(np.isfinite(out), out, np.nan)


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionLevels:
    """Per-session level inputs from minutes (catalogue CP21): RTH, Globex and overnight ranges."""

    sess: IntArr
    seg: IntArr
    open_px: FloatArr
    rth_h: FloatArr
    rth_l: FloatArr
    glx_h: FloatArr
    glx_l: FloatArr
    on_h: FloatArr
    on_l: FloatArr


def session_levels(m: Minutes) -> SessionLevels:
    """Session open, RTH (08:20-15:00, session date), Globex and overnight (to 08:19) ranges."""
    off = m.off
    df = pd.DataFrame(
        {
            "sess": m.sess,
            "seg": m.seg,
            "o": m.o,
            "h": m.h,
            "lo": m.lo,
            "rth": (m.nyday == m.sess) & (m.mod >= RTH_LO) & (m.mod < RTH_HI),
            "on": off < ON_END_OFF,
        }
    )
    g = df.groupby("sess", sort=True)
    first = g.first()
    rth = df.loc[df["rth"]].groupby("sess")
    on = df.loc[df["on"]].groupby("sess")
    idx = first.index
    return SessionLevels(
        sess=idx.to_numpy(dtype=np.int64),
        seg=first["seg"].to_numpy(dtype=np.int64),
        open_px=first["o"].to_numpy(dtype=float),
        rth_h=rth["h"].max().reindex(idx).to_numpy(dtype=float),
        rth_l=rth["lo"].min().reindex(idx).to_numpy(dtype=float),
        glx_h=g["h"].max().to_numpy(dtype=float),
        glx_l=g["lo"].min().to_numpy(dtype=float),
        on_h=on["h"].max().reindex(idx).to_numpy(dtype=float),
        on_l=on["lo"].min().reindex(idx).to_numpy(dtype=float),
    )


def iso_week(k: int) -> int:
    """ISO year * 100 + ISO week of a day_int."""
    y, w, _ = int_day(k).isocalendar()
    return y * 100 + w


def finite(x: float) -> bool:
    """True for a finite float."""
    return math.isfinite(x)
