"""Shared view and helpers for the TA-SCAN wave-2 rules W01-W45 (L0 batch 8).

Every rule reads one contract segment through ``Seg``: one-minute arrays, five- and thirty-minute
bar arrays, the session list with its RTH minutes and RTH decision bars, the root's RTH daily
table (``orders.rth_daily``) and derived daily statistics. Conventions (fixed before any return
was computed; ``research/signals/L0/claude/ta_scan2/REPORT_b8.md``, "Readings"):

- RTH minutes of a session: one-minute bars starting 08:20..14:54 New York on the session's date
  (the last minute before the 14:55 flat). Decision bars: five-minute bars closing 08:25..14:55.
- A decision at a five-minute bar close is a market order at the bar's last one-minute bar.
- Stop orders rest from the minute after the minute in which their level became known; protective
  stops and targets are checked on minutes that start at or after the entry fill; close-based
  exits on five-minute bars that close after the entry fill.
- A target (limit) exit is a touch on a one-minute bar, decided at that minute's close and filled
  one minute later; a stop exit fills inside the minute (``Fill.STOP``).
- Ranges only (Stretch, ten-day range, NR4/NR7, initial-balance width averages) use the previous
  RTH sessions of the root's front series, rolls included (a range never mixes two contracts);
  anything that compares or trades a price level of an earlier session requires every session
  involved to be the current contract.
"""

import math
from dataclasses import dataclass
from datetime import date
from typing import Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.ta.families_b.levels import session_vwap
from ustalpha.ta.orders import MIN_NS, Fill, Intent, OrderContext

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

RTH_OPEN: Final = 8 * 60 + 20
OR5_END: Final = 8 * 60 + 25
OR15_END: Final = 8 * 60 + 35
IB_END: Final = 9 * 60 + 20
LAST_START: Final = 14 * 60 + 54
FLAT: Final = 14 * 60 + 55
RTH_END: Final = 15 * 60
EPS: Final = 1e-9
NONE: Final = -1


@dataclass(frozen=True, slots=True, kw_only=True)
class Day:
    """One session of the segment."""

    k: int  # index in ctx.sessions
    date: date
    m: IntArray  # RTH trading minutes (start 08:20..14:54 on the date)
    ms: IntArray  # every minute of the session
    b: IntArray  # five-minute decision bars (close 08:25..14:55 on the date)
    b30: IntArray  # thirty-minute RTH bars (close 09:00..15:00 on the date)
    p: int  # position of the session in the root RTH table (-1: no RTH)


@dataclass(frozen=True, slots=True, kw_only=True)
class Seg:
    """Arrays of one contract segment (see the module docstring)."""

    ctx: OrderContext
    tick: float
    mt: IntArray  # minute close time ns
    mo: FloatArray
    mh: FloatArray
    ml: FloatArray
    mc: FloatArray
    mv: FloatArray
    mtod: IntArray  # New York minute of day of the minute's START
    mon: BoolArray  # the minute's close is on the session's own date
    bt: IntArray  # five-minute bar close ns
    bo: FloatArray
    bh: FloatArray
    bl: FloatArray
    bc: FloatArray
    bv: FloatArray
    btod: IntArray  # close minute of day
    blast: IntArray  # last minute index of each five-minute bar
    bfirst: IntArray  # first minute index of each five-minute bar
    t30: IntArray
    h30: FloatArray
    l30: FloatArray
    c30: FloatArray
    tod30: IntArray
    last30: IntArray
    days: tuple[Day, ...]
    vw_m: FloatArray  # session VWAP from 08:20 at each minute close (NaN outside RTH)
    sd_m: FloatArray
    vw_b: FloatArray  # at five-minute bar closes
    sd_b: FloatArray
    root: pd.DataFrame  # root RTH table with derived columns (rows = sessions with RTH)


def _f(df: pd.DataFrame, c: str) -> FloatArray:
    return df[c].to_numpy(dtype=float)


def _root_table(daily: pd.DataFrame) -> pd.DataFrame:
    """Root RTH table with range statistics over *previous* sessions (value at row = prior rows)."""
    r = daily.sort_index()
    rng = r["h"] - r["l"]
    leg = pd.concat([r["h"] - r["o"], r["o"] - r["l"]], axis=1).min(axis=1, skipna=False)
    ibw = r["ib_h"] - r["ib_l"]
    same = r["contract"].eq(r["contract"].shift(1))
    hh = pd.concat([r["h"], r["h"].shift(1)], axis=1).max(axis=1, skipna=False)
    ll = pd.concat([r["l"], r["l"].shift(1)], axis=1).min(axis=1, skipna=False)
    two = (hh - ll).where(same)
    return r.assign(
        rng=rng,
        stretch10=leg.rolling(10, min_periods=10).mean().shift(1),
        dar10=rng.rolling(10, min_periods=10).mean().shift(1),
        ibw20=ibw.rolling(20, min_periods=20).mean().shift(1),
        ibw=ibw,
        two=two,
    )


def view(ctx: OrderContext) -> Seg:
    """The ``Seg`` of a context (cached in ``ctx.memo``)."""
    got = ctx.memo.get("seg")
    if isinstance(got, Seg):
        return got
    seg = _build(ctx)
    ctx.memo["seg"] = seg
    return seg


def _build(ctx: OrderContext) -> Seg:  # noqa: PLR0915 (one flat constructor)
    m = ctx.minutes
    b5 = ctx.bars_by_size[5]
    b30 = ctx.bars_by_size[30]
    mt = pd.DatetimeIndex(m.index).as_unit("ns").asi8.astype(np.int64)
    mtod = (m["tod_ny"].to_numpy(dtype=np.int64) - 1) % (24 * 60)
    mon = m["on_day"].to_numpy(dtype=bool)
    bt = pd.DatetimeIndex(b5.index).as_unit("ns").asi8.astype(np.int64)
    btod = b5["tod_ny"].to_numpy(dtype=np.int64)
    bon = b5["on_day"].to_numpy(dtype=bool)
    blast = np.searchsorted(mt, bt, side="right") - 1
    bfirst = np.searchsorted(mt, bt - 5 * MIN_NS, side="right")
    t30 = pd.DatetimeIndex(b30.index).as_unit("ns").asi8.astype(np.int64)
    tod30 = b30["tod_ny"].to_numpy(dtype=np.int64)
    on30 = b30["on_day"].to_numpy(dtype=bool)
    root = _root_table(ctx.daily)
    rpos = {d: i for i, d in enumerate(root.index)}
    msess = m["session_date"].to_numpy()
    bsess = b5["session_date"].to_numpy()
    sess30 = b30["session_date"].to_numpy()
    m_cut = np.flatnonzero(msess[1:] != msess[:-1]) + 1
    m_start = np.concatenate([[0], m_cut])
    m_end = np.concatenate([m_cut, [len(m)]])
    m_by = {msess[a]: (int(a), int(z)) for a, z in zip(m_start, m_end, strict=True)}
    b_cut = np.flatnonzero(bsess[1:] != bsess[:-1]) + 1
    b_start = np.concatenate([[0], b_cut])
    b_end = np.concatenate([b_cut, [len(b5)]])
    b_by = {bsess[a]: (int(a), int(z)) for a, z in zip(b_start, b_end, strict=True)}
    c_cut = np.flatnonzero(sess30[1:] != sess30[:-1]) + 1
    c_start = np.concatenate([[0], c_cut])
    c_end = np.concatenate([c_cut, [len(b30)]])
    c_by = {sess30[a]: (int(a), int(z)) for a, z in zip(c_start, c_end, strict=True)}
    days = []
    empty = np.zeros(0, dtype=np.int64)
    for k, d in enumerate(ctx.sessions):
        if d not in m_by:
            continue
        a, z = m_by[d]
        ms = np.arange(a, z, dtype=np.int64)
        m_rth = ms[mon[a:z] & (mtod[a:z] >= RTH_OPEN) & (mtod[a:z] <= LAST_START)]
        if d in b_by:
            ba, bz = b_by[d]
            bb = np.arange(ba, bz, dtype=np.int64)
            b_rth = bb[bon[ba:bz] & (btod[ba:bz] >= OR5_END) & (btod[ba:bz] <= FLAT)]
        else:
            b_rth = empty
        if d in c_by:
            ca, cz = c_by[d]
            cc = np.arange(ca, cz, dtype=np.int64)
            c_rth = cc[on30[ca:cz] & (tod30[ca:cz] >= 9 * 60) & (tod30[ca:cz] <= RTH_END)]
        else:
            c_rth = empty
        days.append(Day(k=k, date=d, m=m_rth, ms=ms, b=b_rth, b30=c_rth, p=rpos.get(d, NONE)))
    vw = session_vwap(m)
    vw_m = np.full(len(m), np.nan)
    sd_m = np.full(len(m), np.nan)
    pos = np.searchsorted(mt, pd.DatetimeIndex(vw.index).as_unit("ns").asi8)
    vw_m[pos] = vw["vwap"].to_numpy(dtype=float)
    sd_m[pos] = vw["sd"].to_numpy(dtype=float)
    vw_b = np.where(blast >= 0, vw_m[np.maximum(blast, 0)], np.nan)
    sd_b = np.where(blast >= 0, sd_m[np.maximum(blast, 0)], np.nan)
    rth_bar = bon & (btod >= OR5_END) & (btod <= RTH_END)
    return Seg(ctx=ctx, tick=ctx.tick, mt=mt, mo=_f(m, "open"), mh=_f(m, "high"),
               ml=_f(m, "low"), mc=_f(m, "close"), mv=_f(m, "volume"), mtod=mtod, mon=mon, bt=bt,
               bo=_f(b5, "open"), bh=_f(b5, "high"), bl=_f(b5, "low"), bc=_f(b5, "close"),
               bv=_f(b5, "volume"), btod=btod, blast=blast, bfirst=bfirst, t30=t30,
               h30=_f(b30, "high"), l30=_f(b30, "low"), c30=_f(b30, "close"), tod30=tod30,
               last30=np.searchsorted(mt, t30, side="right") - 1, days=tuple(days),
               vw_m=vw_m, sd_m=sd_m, vw_b=np.where(rth_bar, vw_b, np.nan),
               sd_b=np.where(rth_bar, sd_b, np.nan), root=root)  # fmt: skip


# ---------------------------------------------------------------------------------------------
# Daily lookups
# ---------------------------------------------------------------------------------------------


def row(seg: Seg, p: int) -> pd.Series | None:
    """Root RTH row at position ``p`` (None if out of range)."""
    if p < 0 or p >= len(seg.root):
        return None
    return seg.root.iloc[p]


def prior_same_contract(seg: Seg, day: Day, n: int) -> pd.DataFrame | None:
    """The ``n`` RTH sessions before ``day`` (oldest first) if they and ``day`` are this contract.

    They must be the root's previous ``n`` RTH sessions (no gap other than sessions without RTH).
    """
    if day.p < n:
        return None
    rows = seg.root.iloc[day.p - n : day.p]
    if (rows["contract"].to_numpy() != seg.ctx.contract).any():
        return None
    if int(seg.root["contract"].iloc[day.p]) != seg.ctx.contract:
        return None
    return rows


def rth_open(seg: Seg, day: Day) -> float:
    """RTH open: the open of the session's first RTH minute (NaN if none)."""
    return float(seg.mo[day.m[0]]) if len(day.m) else math.nan


# ---------------------------------------------------------------------------------------------
# Minute and bar searches
# ---------------------------------------------------------------------------------------------


def hit(seg: Seg, idx: IntArray, level: float, side: int) -> int:
    """First minute in ``idx`` whose range reaches ``level``: high >= level (side +1) or low <=
    level (side -1). -1 if none or the level is NaN.
    """  # noqa: D205
    if not len(idx) or not math.isfinite(level):
        return NONE
    a = seg.mh[idx] >= level - EPS if side > 0 else seg.ml[idx] <= level + EPS
    j = int(np.argmax(a))
    return int(idx[j]) if a[j] else NONE


def beyond(seg: Seg, idx: IntArray, level: float, side: int) -> int:
    """First minute in ``idx`` that trades strictly beyond ``level`` (above: +1, below: -1)."""
    if not len(idx) or not math.isfinite(level):
        return NONE
    a = seg.mh[idx] > level + EPS if side > 0 else seg.ml[idx] < level - EPS
    j = int(np.argmax(a))
    return int(idx[j]) if a[j] else NONE


def fill_ns(seg: Seg, i: int, kind: Fill) -> int:
    """Fill time of an order at minute ``i`` (market: next minute's close; stop: this close)."""
    return int(seg.mt[i]) + (MIN_NS if kind is Fill.MARKET else 0)


def mins_after(seg: Seg, day: Day, t_ns: int) -> IntArray:
    """RTH trading minutes that start at or after ``t_ns``."""
    return day.m[seg.mt[day.m] - MIN_NS >= t_ns]


def bars_after(seg: Seg, day: Day, t_ns: int) -> IntArray:
    """Decision bars that close after ``t_ns``."""
    return day.b[seg.bt[day.b] > t_ns]


def first_true(idx: IntArray, cond: BoolArray) -> int:
    """First element of ``idx`` where ``cond`` holds (-1 if none)."""
    if not len(idx):
        return NONE
    j = int(np.argmax(cond))
    return int(idx[j]) if cond[j] else NONE


@dataclass(frozen=True, slots=True)
class Exit:
    """A candidate exit: minute, kind and stop level."""

    i: int
    kind: Fill
    level: float = math.nan


def earliest(seg: Seg, *cands: Exit | None) -> Exit | None:
    """The candidate that fills first (a market order wins a tie with a stop)."""
    best: Exit | None = None
    key: tuple[int, int] = (0, 0)
    for c in cands:
        if c is None or c.i < 0:
            continue
        k = (fill_ns(seg, c.i, c.kind), int(c.kind))
        if best is None or k < key:
            best, key = c, k
    return best


def stop_exit(seg: Seg, day: Day, t_fill: int, level: float, side: int) -> Exit | None:
    """Protective stop of a position ``side`` at ``level`` (checked from the fill on)."""
    i = hit(seg, mins_after(seg, day, t_fill), level, -side)
    return Exit(i, Fill.STOP, level) if i >= 0 else None


def target_exit(
    seg: Seg, day: Day, t_fill: int, level: float | FloatArray, side: int
) -> Exit | None:
    """Target touched by a minute's range after the fill (market order at that minute's close).

    ``level`` may be one price or an array over all minutes of the segment (a moving target).
    """
    idx = mins_after(seg, day, t_fill)
    if not len(idx):
        return None
    lv = level[idx] if isinstance(level, np.ndarray) else np.full(len(idx), level)
    with np.errstate(invalid="ignore"):
        cond = seg.mh[idx] >= lv - EPS if side > 0 else seg.ml[idx] <= lv + EPS
    i = first_true(idx, cond & np.isfinite(lv))
    return Exit(i, Fill.MARKET) if i >= 0 else None


def close_exit(seg: Seg, day: Day, t_fill: int, cond: BoolArray) -> Exit | None:
    """First decision bar closing after the fill where ``cond`` (an array over all bars) holds."""
    bb = bars_after(seg, day, t_fill)
    j = first_true(bb, cond[bb])
    return Exit(int(seg.blast[j]), Fill.MARKET) if j >= 0 else None


def time_exit(seg: Seg, day: Day, t_ns: int) -> Exit | None:
    """Market exit decided at the first RTH minute closing at or after ``t_ns``."""
    idx = day.m[seg.mt[day.m] >= t_ns]
    return Exit(int(idx[0]), Fill.MARKET) if len(idx) else None


def intent(side: int, entry_i: int, kind: Fill, level: float, ex: Exit | None) -> Intent:
    """An ``Intent`` from an entry and an optional exit."""
    if ex is None:
        return Intent(side=side, entry_i=entry_i, entry_kind=kind, entry_level=level)
    return Intent(side=side, entry_i=entry_i, entry_kind=kind, entry_level=level, exit_i=ex.i,
                  exit_kind=ex.kind, exit_level=ex.level)  # fmt: skip


def two_stops(seg: Seg, idx: IntArray, buy: float, sell: float) -> tuple[int, int] | None:
    """The first of a buy stop and a sell stop to fill in ``idx``: (side, minute).

    None if neither fills or both are reached in the same minute (order unknown: no trade).
    """
    ib = hit(seg, idx, buy, +1)
    i_s = hit(seg, idx, sell, -1)
    if ib < 0 and i_s < 0:
        return None
    if ib >= 0 and i_s >= 0:
        if ib == i_s:
            return None
        return (1, ib) if ib < i_s else (-1, i_s)
    return (1, ib) if ib >= 0 else (-1, i_s)


def session_extreme(seg: Seg, day: Day, upto: int, side: int) -> float:
    """RTH low (side +1) or high (side -1) of the session through minute ``upto`` (inclusive)."""
    idx = day.m[day.m <= upto]
    return float(seg.ml[idx].min()) if side > 0 else float(seg.mh[idx].max())


def volume_profile(
    low: FloatArray, high: FloatArray, volume: FloatArray, tick: float
) -> tuple[int, FloatArray]:
    """One-tick volume profile: each minute's volume spread evenly over its ticks.

    Returns the base tick (integer price / tick of the first bin) and the volume per bin, as the
    batch-7 value area (``families_b.levels.value_area``) builds it.
    """
    lo = np.rint(low / tick).astype(np.int64)
    hi = np.rint(high / tick).astype(np.int64)
    base = int(lo.min())
    n = int(hi.max()) - base + 1
    per = volume / (hi - lo + 1)
    diff = np.zeros(n + 1)
    np.add.at(diff, lo - base, per)
    np.add.at(diff, hi - base + 1, -per)
    return base, np.cumsum(diff)[:n]


def poc(low: FloatArray, high: FloatArray, volume: FloatArray, tick: float) -> float:
    """Point of control: the one-tick price with the most volume (lowest on a tie); NaN if none."""
    if not len(low) or float(np.nansum(volume)) <= 0:
        return math.nan
    base, prof = volume_profile(low, high, volume, tick)
    return (base + int(np.argmax(prof))) * tick


def anchored_vwap(seg: Seg, start: int, stop: int) -> FloatArray:
    """VWAP of typical price (H + L + C) / 3 from minute ``start`` at each minute ``start..stop-1``.

    Returns an array over all minutes of the segment (NaN outside the range or before volume).
    """
    out = np.full(len(seg.mt), np.nan)
    sl = slice(start, stop)
    p = (seg.mh[sl] + seg.ml[sl] + seg.mc[sl]) / 3.0
    v = seg.mv[sl]
    cv = np.cumsum(v)
    with np.errstate(divide="ignore", invalid="ignore"):
        out[sl] = np.where(cv > 0, np.cumsum(p * v) / cv, np.nan)
    return out


def ib(seg: Seg, day: Day) -> tuple[float, float] | None:
    """Initial balance (08:20-09:20) high and low from the session's minutes (None if missing)."""
    idx = day.m[seg.mtod[day.m] < IB_END]
    if not len(idx):
        return None
    return float(seg.mh[idx].max()), float(seg.ml[idx].min())


def bar_at(seg: Seg, day: Day, close_tod: int) -> int:
    """The decision bar closing at ``close_tod`` (-1 if missing)."""
    j = day.b[seg.btod[day.b] == close_tod]
    return int(j[0]) if len(j) else NONE


def rth_minutes(seg: Seg, day: Day) -> IntArray:
    """Every RTH minute of the session (start 08:20..14:59 on its date), for daily values."""
    ms = day.ms
    return ms[seg.mon[ms] & (seg.mtod[ms] >= RTH_OPEN) & (seg.mtod[ms] < RTH_END)]
