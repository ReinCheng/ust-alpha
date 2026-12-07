"""Family S: session levels and auction rules S01-S16 (catalogue section 4), 5-minute bars only.

Session clock (New York): RTH 08:20-15:00, overnight 18:00-08:19. Levels of earlier sessions come
from completed sessions only (the prior session with RTH bars in the same contract); levels of the
current session are used only once complete (opening range after its end, overnight range from
08:20, VWAP up to the bar close). Targets are non-zero only on RTH bars of the session's own date
before 14:55; the engine applies the trading window, quiet variant and forced exits.

Conventions where the catalogue is terse (fixed before any result):

- "close beyond" a level is strict (``C > level``); "back inside" is the close no longer beyond.
- A *target* level (opposite level, pivot P, far side of the value area, gap fill, swing extreme)
  is reached when the bar's range touches it; invalidation exits use the close.
- One entry per session where the catalogue says "first" (S01-S03) or where the setup is the open
  (S13-S15); the other rules may re-enter after an exit.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

import numpy as np
import numpy.typing as npt
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from ustalpha.ta.families_b._core import (
    LAST_EXIT_MIN,
    BoolArray,
    Ctx,
    FloatArray,
    IntArray,
    align_to,
    check_bars,
    rth_mask,
    tick_size,
    to_series,
    wilder_atr,
)
from ustalpha.ta.families_b.levels import session_table, session_vwap

BAR = 5
ROUND_STEP = 0.5  # whole and half points
ROUND_CONFIRM_TICKS = 2
ROUND_TARGET_TICKS = 8
ROUND_MAX_BARS = 6
FIB_LOOKBACK = 60
FIB_MIN_ATR = 2.0


@dataclass(frozen=True, slots=True, kw_only=True)
class View:
    """Arrays of one segment's 5-minute bars plus the per-session level table."""

    o: FloatArray
    h: FloatArray
    lo: FloatArray
    c: FloatArray
    tod: IntArray
    rth: BoolArray
    days: list[tuple[date, IntArray]]
    table: pd.DataFrame
    index: pd.DatetimeIndex


def make_view(bars: pd.DataFrame, minutes: pd.DataFrame, tick: float) -> View:
    """Build the arrays and session levels the S rules read."""
    check_bars(bars)
    rth = rth_mask(bars, BAR)
    tod = bars["tod_ny"].to_numpy(dtype=np.int64)
    pos = np.flatnonzero(rth & (tod < LAST_EXIT_MIN))
    sd = bars["session_date"].to_numpy()[pos]
    days = [(d, pos[sd == d]) for d in dict.fromkeys(sd)]
    return View(
        o=bars["open"].to_numpy(float),
        h=bars["high"].to_numpy(float),
        lo=bars["low"].to_numpy(float),
        c=bars["close"].to_numpy(float),
        tod=tod,
        rth=rth,
        days=days,
        table=session_table(minutes, tick),
        index=pd.DatetimeIndex(bars.index),
    )


def _lv(v: View, d: date, *cols: str) -> list[float] | None:
    """Session-table values for day ``d``, or None if any is missing."""
    if d not in v.table.index:
        return None
    vals = [float(x) for x in v.table.loc[d, list(cols)].to_numpy(float)]
    return None if any(np.isnan(x) for x in vals) else vals


def opening_range(v: View, start: int, end: int) -> npt.NDArray[np.int8]:
    """S01/S02: first close beyond the [start, end) range after ``end``; exit at the opposite side.

    The range is the high and low of the RTH bars lying in [start, end) (New York minutes).
    """
    out = np.zeros(len(v.c), dtype=np.int8)
    for _, idx in v.days:
        inside = idx[(v.tod[idx] - BAR >= start) & (v.tod[idx] <= end)]
        if len(inside) * BAR < end - start:
            continue
        hi, lo = v.h[inside].max(), v.lo[inside].min()
        pos, entered = 0, False
        for i in idx[v.tod[idx] > end]:
            if (pos == 1 and v.c[i] < lo) or (pos == -1 and v.c[i] > hi):
                pos = 0
            if not entered:
                if v.c[i] > hi:
                    pos, entered = 1, True
                elif v.c[i] < lo:
                    pos, entered = -1, True
            out[i] = pos
    return out


def initial_balance(v: View) -> npt.NDArray[np.int8]:
    """S03: first close beyond the 08:20-09:20 initial balance; exit when back inside it."""
    out = np.zeros(len(v.c), dtype=np.int8)
    start, end = 8 * 60 + 20, 9 * 60 + 20
    for _, idx in v.days:
        inside = idx[(v.tod[idx] - BAR >= start) & (v.tod[idx] <= end)]
        if len(inside) * BAR < end - start:
            continue
        hi, lo = v.h[inside].max(), v.lo[inside].min()
        pos, entered = 0, False
        for i in idx[v.tod[idx] > end]:
            if (pos == 1 and v.c[i] <= hi) or (pos == -1 and v.c[i] >= lo):
                pos = 0
            if not entered:
                if v.c[i] > hi:
                    pos, entered = 1, True
                elif v.c[i] < lo:
                    pos, entered = -1, True
            out[i] = pos
    return out


def prior_breakout(v: View) -> npt.NDArray[np.int8]:
    """S04: close beyond the prior RTH high (long) / low (short); exit 25% of the range inside."""
    out = np.zeros(len(v.c), dtype=np.int8)
    for d, idx in v.days:
        lv = _lv(v, d, "p_rth_high", "p_rth_low")
        if lv is None:
            continue
        ph, pl = lv
        rng = ph - pl
        pos = 0
        for i in idx:
            c = v.c[i]
            if (pos == 1 and c < ph - 0.25 * rng) or (pos == -1 and c > pl + 0.25 * rng):
                pos = 0
            if c > ph:
                pos = 1
            elif c < pl:
                pos = -1
            out[i] = pos
    return out


def prior_rejection(v: View) -> npt.NDArray[np.int8]:
    """S05: print beyond the prior high (low), then a close back inside: fade to the other side."""
    out = np.zeros(len(v.c), dtype=np.int8)
    for d, idx in v.days:
        lv = _lv(v, d, "p_rth_high", "p_rth_low")
        if lv is None:
            continue
        ph, pl = lv
        pos, arm_hi, arm_lo = 0, False, False
        for i in idx:
            if (pos == -1 and v.lo[i] <= pl) or (pos == 1 and v.h[i] >= ph):
                pos = 0
            arm_hi |= bool(v.h[i] > ph)
            arm_lo |= bool(v.lo[i] < pl)
            if arm_hi and v.c[i] < ph:
                pos, arm_hi = -1, False
            elif arm_lo and v.c[i] > pl:
                pos, arm_lo = 1, False
            out[i] = pos
    return out


def overnight_breakout(v: View) -> npt.NDArray[np.int8]:
    """S06: RTH close beyond the overnight (18:00-08:19) high/low; exit back inside that range."""
    out = np.zeros(len(v.c), dtype=np.int8)
    for d, idx in v.days:
        lv = _lv(v, d, "on_high", "on_low")
        if lv is None:
            continue
        oh, ol = lv
        pos = 0
        for i in idx:
            c = v.c[i]
            if (pos == 1 and c <= oh) or (pos == -1 and c >= ol):
                pos = 0
            if c > oh:
                pos = 1
            elif c < ol:
                pos = -1
            out[i] = pos
    return out


def pivots(v: View, d: date) -> tuple[float, float, float] | None:
    """Floor pivots (P, R1, S1) from the prior RTH session: P=(H+L+C)/3, R1=2P-L, S1=2P-H."""
    lv = _lv(v, d, "p_rth_high", "p_rth_low", "p_rth_close")
    if lv is None:
        return None
    ph, pl, pc = lv
    p = (ph + pl + pc) / 3.0
    return p, 2 * p - pl, 2 * p - ph


def pivot_fade(v: View) -> npt.NDArray[np.int8]:
    """S07: short when a bar touches R1, long when it touches S1; exit when a bar touches P.

    A bar that touches R1 (S1) and also reaches P is not an entry (its target is already hit).
    """
    out = np.zeros(len(v.c), dtype=np.int8)
    for d, idx in v.days:
        pv = pivots(v, d)
        if pv is None:
            continue
        p, r1, s1 = pv
        pos = 0
        for i in idx:
            if (pos == 1 and v.h[i] >= p) or (pos == -1 and v.lo[i] <= p):
                pos = 0
            if pos == 0:
                # a touch counts only if the bar has not also reached the target P
                at_r1 = v.lo[i] <= r1 <= v.h[i] and v.lo[i] > p
                at_s1 = v.lo[i] <= s1 <= v.h[i] and v.h[i] < p
                if at_r1 and not at_s1:
                    pos = -1
                elif at_s1 and not at_r1:
                    pos = 1
            out[i] = pos
    return out


def pivot_breakout(v: View) -> npt.NDArray[np.int8]:
    """S08: close above R1 (long) / below S1 (short); exit on a close back through P."""
    out = np.zeros(len(v.c), dtype=np.int8)
    for d, idx in v.days:
        pv = pivots(v, d)
        if pv is None:
            continue
        p, r1, s1 = pv
        pos = 0
        for i in idx:
            c = v.c[i]
            if (pos == 1 and c < p) or (pos == -1 and c > p):
                pos = 0
            if c > r1:
                pos = 1
            elif c < s1:
                pos = -1
            out[i] = pos
    return out


def vwap_at_bars(v: View, minutes: pd.DataFrame) -> tuple[FloatArray, FloatArray]:
    """Session VWAP and sd at each bar close (from the one-minute bars closing by then)."""
    vw = session_vwap(minutes)
    vwap = align_to(v.index, vw["vwap"]).to_numpy(float)
    sd = align_to(v.index, vw["sd"]).to_numpy(float)
    return np.where(v.rth, vwap, np.nan), np.where(v.rth, sd, np.nan)


def vwap_trend(v: View, vwap: FloatArray) -> npt.NDArray[np.int8]:
    """S09: long while the close is above the session VWAP, short below (a tie keeps the side)."""
    out = np.zeros(len(v.c), dtype=np.int8)
    for _, idx in v.days:
        pos = 0
        for i in idx:
            if np.isnan(vwap[i]):
                continue
            if v.c[i] > vwap[i]:
                pos = 1
            elif v.c[i] < vwap[i]:
                pos = -1
            out[i] = pos
    return out


def vwap_band_fade(v: View, vwap: FloatArray, sd: FloatArray) -> npt.NDArray[np.int8]:
    """S10: fade a close outside VWAP +/- 2 sd; exit on a close at or through the VWAP."""
    out = np.zeros(len(v.c), dtype=np.int8)
    for _, idx in v.days:
        pos = 0
        for i in idx:
            m, s, c = vwap[i], sd[i], v.c[i]
            if np.isnan(m):
                continue
            if (pos == 1 and c >= m) or (pos == -1 and c <= m):
                pos = 0
            if s > 0 and c > m + 2 * s:
                pos = -1
            elif s > 0 and c < m - 2 * s:
                pos = 1
            out[i] = pos
    return out


def _ticks(x: FloatArray, tick: float) -> IntArray:
    return np.rint(x / tick).astype(np.int64)


def round_touch_fade(v: View, tick: float) -> npt.NDArray[np.int8]:
    """S11: first RTH touch of a whole or half point, fade; exit 8 ticks from the level or 6 bars.

    A level is touched when it lies in the bar's range; the fade is short if the previous close was
    below the level and long if above. Only a level's first touch in the session's RTH counts (a
    first touch while a position is open is used up). If several fresh levels are touched, the one
    nearest the previous close is traded. Exit when the close is 8 or more ticks from the level in
    either direction, or at the sixth bar after entry.
    """
    out = np.zeros(len(v.c), dtype=np.int8)
    step = round(ROUND_STEP / tick)
    hi_t, lo_t, c_t = _ticks(v.h, tick), _ticks(v.lo, tick), _ticks(v.c, tick)
    for _, idx in v.days:
        touched: set[int] = set()
        pos, level, held = 0, 0, 0
        for i in idx:
            if pos != 0:
                held += 1
                if abs(int(c_t[i]) - level) >= ROUND_TARGET_TICKS or held >= ROUND_MAX_BARS:
                    pos = 0
            prev = int(c_t[i - 1]) if i > 0 else int(c_t[i])
            first = -(-int(lo_t[i]) // step) * step
            fresh = [k for k in range(first, int(hi_t[i]) + 1, step) if k not in touched]
            touched.update(fresh)
            fresh = [k for k in fresh if k != prev]
            if pos == 0 and fresh:
                level = min(fresh, key=lambda k: abs(k - prev))
                pos, held = (-1 if prev < level else 1), 0
            out[i] = pos
    return out


def round_break_follow(v: View, tick: float) -> npt.NDArray[np.int8]:
    """S12: close through a whole or half point by 2 ticks, follow; exit on a close back through.

    Each close is placed in a cell between two round levels only when it is at least 2 ticks
    inside both; a move to a higher (lower) cell is a close through the level by 2 ticks. The cell
    is tracked through the whole session so the first RTH bar knows where price came from.
    """
    out = np.zeros(len(v.c), dtype=np.int8)
    step = round(ROUND_STEP / tick)
    m = ROUND_CONFIRM_TICKS
    c_t = _ticks(v.c, tick)
    defined = (c_t % step >= m) & (step - c_t % step >= m)
    cells = pd.Series(np.where(defined, c_t // step, np.nan))
    cell_of = cells.to_numpy()
    held = cells.ffill().shift(1).to_numpy()  # last confirmed cell before each bar
    for _, idx in v.days:
        pos, level = 0, 0
        for i in idx:
            c = int(c_t[i])
            if (pos == 1 and c < level) or (pos == -1 and c > level):
                pos = 0
            k, before = cell_of[i], held[i]
            if not (np.isnan(k) or np.isnan(before)):
                if k > before:
                    pos, level = 1, int(k) * step
                elif k < before:
                    pos, level = -1, (int(k) + 1) * step
            out[i] = pos
    return out


def value_area_80(v: View) -> npt.NDArray[np.int8]:
    """S13: open outside the prior value area, then two closes inside it: trade to the far side.

    Opened above VAH -> short after two consecutive RTH closes inside [VAL, VAH]; exit when a bar
    touches VAL (far side) or a close is back above VAH. Mirror below. One trade per session.
    """
    out = np.zeros(len(v.c), dtype=np.int8)
    for d, idx in v.days:
        lv = _lv(v, d, "p_val", "p_vah", "rth_open")
        if lv is None:
            continue
        val, vah, op = lv
        side = 1 if op > vah else -1 if op < val else 0
        if side == 0:
            continue
        pos, run, entered = 0, 0, False
        for i in idx:
            c = v.c[i]
            if pos == -1 and (v.lo[i] <= val or c > vah):
                break
            if pos == 1 and (v.h[i] >= vah or c < val):
                break
            run = run + 1 if val <= c <= vah else 0
            if not entered and run >= 2:
                pos, entered = -side, True
            out[i] = pos
    return out


def value_area_follow(v: View) -> npt.NDArray[np.int8]:
    """S14: open outside the prior value area and the first RTH close still outside: follow.

    Exit on the first close back inside the value area. One trade per session.
    """
    out = np.zeros(len(v.c), dtype=np.int8)
    for d, idx in v.days:
        lv = _lv(v, d, "p_val", "p_vah", "rth_open")
        if lv is None:
            continue
        val, vah, op = lv
        side = 1 if op > vah else -1 if op < val else 0
        if side == 0:
            continue
        pos = 0
        for n, i in enumerate(idx):
            c = v.c[i]
            outside = (side == 1 and c > vah) or (side == -1 and c < val)
            if n == 0:
                pos = side if outside else 0
            elif pos != 0 and not outside:
                pos = 0
            if pos == 0 and n > 0:
                break
            out[i] = pos
    return out


def gap_fade(v: View) -> npt.NDArray[np.int8]:
    """S15: fade the gap of the 08:20 open vs the prior 15:00 close; exit on the fill or at 11:00.

    Entry at the first RTH bar close if the gap is not filled by then (the bar has not touched the
    prior close). The fill is a bar touching the prior close; at 11:00 the target is zero.
    """
    out = np.zeros(len(v.c), dtype=np.int8)
    for d, idx in v.days:
        lv = _lv(v, d, "p_rth_close", "rth_open")
        if lv is None:
            continue
        pc, op = lv
        side = -1 if op > pc else 1 if op < pc else 0
        if side == 0:
            continue
        pos = 0
        for n, i in enumerate(idx):
            if v.tod[i] >= 11 * 60:
                break
            filled = (
                v.lo[i] <= pc <= v.h[i]
                or (side == -1 and v.c[i] <= pc)
                or (side == 1 and v.c[i] >= pc)
            )
            if filled:
                break
            if n == 0:
                pos = side
            if pos == 0:
                break
            out[i] = pos
    return out


def fib_pullback(v: View, atr: FloatArray) -> npt.NDArray[np.int8]:
    """S16: Fibonacci pullback after a 60-bar swing of at least 2 x ATR(14).

    At bar t the swing is the high H and low L of the 60 bars before t (t-60..t-1), an up swing if
    the low came first; it qualifies when H - L >= 2 x ATR(14) at t-1. Entry (long for an up swing)
    when bar t's low lies in the 38.2-61.8% retracement zone, no low since the swing high went
    deeper than 61.8%, bar t does not reach the swing high (H < swing high: the target),
    and bar t closes up (C > O). Exit when a bar
    touches the swing high, or on a close at or below the 78.6% retracement. Mirror for down
    swings. The swing window runs across sessions within the contract; entries only in RTH.
    """
    n = len(v.c)
    out = np.zeros(n, dtype=np.int8)
    if n <= FIB_LOOKBACK:
        return out
    win_h = sliding_window_view(v.h, FIB_LOOKBACK)[:-1]  # row r covers bars r..r+59 -> t=r+60
    win_l = sliding_window_view(v.lo, FIB_LOOKBACK)[:-1]
    t0 = FIB_LOOKBACK
    arg_h = np.argmax(win_h, axis=1)
    arg_l = np.argmin(win_l, axis=1)
    swing_h = win_h[np.arange(len(arg_h)), arg_h]
    swing_l = win_l[np.arange(len(arg_l)), arg_l]
    for _, idx in v.days:
        pos, tgt, stop = 0, 0.0, 0.0
        for i in idx:
            if (pos == 1 and (v.h[i] >= tgt or v.c[i] <= stop)) or (
                pos == -1 and (v.lo[i] <= tgt or v.c[i] >= stop)
            ):
                pos = 0
            if pos == 0 and i >= t0 and i - 1 < len(atr) and not np.isnan(atr[i - 1]):
                r = i - t0
                hh, ll = float(swing_h[r]), float(swing_l[r])
                rng = hh - ll
                if rng > 0 and rng >= FIB_MIN_ATR * atr[i - 1]:
                    a_h, a_l = int(arg_h[r]) + r, int(arg_l[r]) + r
                    if a_l < a_h:  # up swing
                        deepest = float(v.lo[a_h + 1 : i + 1].min())
                        if (
                            hh - 0.618 * rng <= v.lo[i] <= hh - 0.382 * rng
                            and deepest >= hh - 0.618 * rng
                            and v.h[i] < hh
                            and v.c[i] > v.o[i]
                        ):
                            pos, tgt, stop = 1, hh, hh - 0.786 * rng
                    elif a_h < a_l:  # down swing
                        highest = float(v.h[a_l + 1 : i + 1].max())
                        if (
                            ll + 0.382 * rng <= v.h[i] <= ll + 0.618 * rng
                            and highest <= ll + 0.618 * rng
                            and v.lo[i] > ll
                            and v.c[i] < v.o[i]
                        ):
                            pos, tgt, stop = -1, ll, ll + 0.786 * rng
            out[i] = pos
    return out


# --- rule functions (engine interface) ---------------------------------------------------------


def _view(bars: pd.DataFrame, ctx: Ctx) -> View:
    if ctx.bar_minutes != BAR:
        raise ValueError(f"S rules run on {BAR}-minute bars only")
    return make_view(bars, ctx.bars_by_size[1], tick_size(ctx.root))


def _rule(
    body: Callable[[View, pd.DataFrame, Ctx], npt.NDArray[np.int8]],
) -> Callable[[pd.DataFrame, Ctx], pd.Series]:
    def fn(bars: pd.DataFrame, ctx: Ctx) -> pd.Series:
        v = _view(bars, ctx)
        return to_series(body(v, bars, ctx), bars.index)

    fn.__doc__ = body.__doc__
    return fn


s01 = _rule(lambda v, b, c: opening_range(v, 8 * 60 + 20, 8 * 60 + 50))
s02 = _rule(lambda v, b, c: opening_range(v, 10 * 60 + 30, 11 * 60))
s03 = _rule(lambda v, b, c: initial_balance(v))
s04 = _rule(lambda v, b, c: prior_breakout(v))
s05 = _rule(lambda v, b, c: prior_rejection(v))
s06 = _rule(lambda v, b, c: overnight_breakout(v))
s07 = _rule(lambda v, b, c: pivot_fade(v))
s08 = _rule(lambda v, b, c: pivot_breakout(v))
s09 = _rule(lambda v, b, c: vwap_trend(v, vwap_at_bars(v, c.bars_by_size[1])[0]))
s10 = _rule(lambda v, b, c: vwap_band_fade(v, *vwap_at_bars(v, c.bars_by_size[1])))
s11 = _rule(lambda v, b, c: round_touch_fade(v, tick_size(c.root)))
s12 = _rule(lambda v, b, c: round_break_follow(v, tick_size(c.root)))
s13 = _rule(lambda v, b, c: value_area_80(v))
s14 = _rule(lambda v, b, c: value_area_follow(v))
s15 = _rule(lambda v, b, c: gap_fade(v))
s16 = _rule(lambda v, b, c: fib_pullback(v, wilder_atr(b, 14).to_numpy(float)))

RULE_FNS: dict[str, Callable[[pd.DataFrame, Ctx], pd.Series]] = {
    "S01": s01,
    "S02": s02,
    "S03": s03,
    "S04": s04,
    "S05": s05,
    "S06": s06,
    "S07": s07,
    "S08": s08,
    "S09": s09,
    "S10": s10,
    "S11": s11,
    "S12": s12,
    "S13": s13,
    "S14": s14,
    "S15": s15,
    "S16": s16,
}
