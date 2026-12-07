"""Raschke and Connors W12-W17 (``research/lit/technical_analysis/grok/wave2.md`` section 2).

Daily patterns on RTH session bars of the current contract; intraday patterns (W14, W16) on
five-minute bars of all hours, indicators carried across sessions within the contract (as wave 1),
entries only in the RTH window.
"""

import math

import numpy as np
import pandas as pd

from ustalpha.ta import indicators as ind
from ustalpha.ta.families_c._base import (
    EPS,
    IB_END,
    NONE,
    Day,
    Exit,
    Seg,
    beyond,
    close_exit,
    earliest,
    fill_ns,
    hit,
    ib,
    intent,
    prior_same_contract,
    session_extreme,
    stop_exit,
    target_exit,
    two_stops,
    view,
)
from ustalpha.ta.orders import Fill, Intent, OrderContext
from ustalpha.ta.signals import cross_above, cross_below

SOUP_N = 20
SOUP_AGE = 4
SOUP_TICKS = 5
EIGHTY, TWENTY = 0.80, 0.20
GRAIL_ADX_N, GRAIL_ADX, GRAIL_EMA = 14, 30.0, 20
PINBALL_RSI_N, PINBALL_LO, PINBALL_HI = 3, 30.0, 70.0
PINBALL_MAX = 2
ANTI_K, ANTI_KS, ANTI_D, ANTI_LOOK = 7, 4, 10, 3


# --- W12 Turtle Soup --------------------------------------------------------------------------


def soup_levels(lows: np.ndarray, highs: np.ndarray) -> tuple[float, int, float, int]:
    """20-session low and high of earlier sessions and how many sessions ago each was made.

    ``lows``/``highs`` are the previous sessions, oldest first (the last = yesterday, 1 ago). The
    age counts the most recent session that printed the extreme.
    """
    n = len(lows)
    lo, hi = float(lows.min()), float(highs.max())
    age_lo = n - int(np.flatnonzero(lows <= lo + EPS)[-1])
    age_hi = n - int(np.flatnonzero(highs >= hi - EPS)[-1])
    return lo, age_lo, hi, age_hi


def _soup_day(seg: Seg, day: Day) -> Intent | None:
    rows = prior_same_contract(seg, day, SOUP_N)
    if rows is None:
        return None
    lo, age_lo, hi, age_hi = soup_levels(rows["l"].to_numpy(dtype=float),
                                         rows["h"].to_numpy(dtype=float))  # fmt: skip
    cands: list[tuple[int, int, float]] = []
    tk = seg.tick
    if age_lo >= SOUP_AGE:
        i0 = beyond(seg, day.m, lo, -1)
        if i0 >= 0:
            lvl = lo + SOUP_TICKS * tk
            i = hit(seg, day.m[day.m > i0], lvl, +1)
            if i >= 0:
                cands.append((i, 1, lvl))
    if age_hi >= SOUP_AGE:
        i0 = beyond(seg, day.m, hi, +1)
        if i0 >= 0:
            lvl = hi - SOUP_TICKS * tk
            i = hit(seg, day.m[day.m > i0], lvl, -1)
            if i >= 0:
                cands.append((i, -1, lvl))
    if not cands:
        return None
    cands.sort()
    if len(cands) == 2 and cands[0][0] == cands[1][0]:
        return None
    i, side, lvl = cands[0]
    stop_lvl = session_extreme(seg, day, i, side) - side * tk
    return intent(side, i, Fill.STOP, lvl, stop_exit(seg, day, fill_ns(seg, i, Fill.STOP),
                                                     stop_lvl, side))  # fmt: skip


def w12(ctx: OrderContext) -> list[Intent]:
    """W12 Turtle Soup (adapted: flat 14:55): fade a new 20-session extreme at least 4 sessions old.

    After today's RTH trades below the prior 20-session low (made >= 4 sessions ago), buy stop 5
    ticks above that low; stop one tick below the RTH low at the fill. Mirror at the high.
    """
    seg = view(ctx)
    return [x for d in seg.days if (x := _soup_day(seg, d)) is not None]


# --- W13 80-20 --------------------------------------------------------------------------------


def eighty_twenty(o: float, h: float, low: float, c: float) -> int:
    """The 80-20 setup as written in wave2.md: +1 if (O-L)/R <= 0.2 and (C-L)/R >= 0.8, -1 for
    the swap ((O-L)/R >= 0.8 and (C-L)/R <= 0.2), 0 otherwise or on a zero range.
    """  # noqa: D205
    r = h - low
    if r <= 0:
        return 0
    fo, fc = (o - low) / r, (c - low) / r
    if fo <= TWENTY + EPS and fc >= EIGHTY - EPS:
        return 1
    if fo >= EIGHTY - EPS and fc <= TWENTY + EPS:
        return -1
    return 0


def _eighty_day(seg: Seg, day: Day) -> Intent | None:
    rows = prior_same_contract(seg, day, 1)
    if rows is None:
        return None
    y = rows.iloc[-1]
    side = eighty_twenty(float(y["o"]), float(y["h"]), float(y["l"]), float(y["c"]))
    if side == 0:
        return None
    lvl = float(y["l"]) if side > 0 else float(y["h"])
    i0 = beyond(seg, day.m, lvl, -side)
    if i0 < 0:
        return None
    i = hit(seg, day.m[day.m > i0], lvl, side)
    if i < 0:
        return None
    stop_lvl = session_extreme(seg, day, i, side) - side * seg.tick
    return intent(side, i, Fill.STOP, lvl, stop_exit(seg, day, fill_ns(seg, i, Fill.STOP),
                                                     stop_lvl, side))  # fmt: skip


def w13(ctx: OrderContext) -> list[Intent]:
    """W13 80-20: next session trades beyond the setup extreme, then a stop back through it."""
    seg = view(ctx)
    return [x for d in seg.days if (x := _eighty_day(seg, d)) is not None]


# --- W14 Holy Grail ---------------------------------------------------------------------------


def _bar_minutes(seg: Seg, b: int) -> np.ndarray:
    return np.arange(seg.bfirst[b], seg.blast[b] + 1, dtype=np.int64)


def _day_of_bar(seg: Seg) -> np.ndarray:
    """Day index (into seg.days) of every five-minute bar (-1 if none)."""
    sess = seg.ctx.bars_by_size[5]["session_date"].to_numpy()
    pos = {d.date: n for n, d in enumerate(seg.days)}
    return np.asarray([pos.get(s, NONE) for s in sess], dtype=np.int64)


def _grail_trade(
    seg: Seg, day: Day, s: int, u: int, *, side: int, ema: np.ndarray, dob: np.ndarray
) -> list[Intent]:
    """Entries of one Grail setup: cross bar ``s``, first EMA touch bar ``u``."""
    n = len(seg.bt)
    k = dob[u]
    sgn_h = seg.bh if side > 0 else -seg.bl
    sgn_l = seg.bl if side > 0 else -seg.bh
    swing = float(sgn_h[s:u].max())  # most recent swing extreme before the pullback
    swing_bar = s + int(np.argmax(sgn_h[s:u]))
    v = u
    while v + 1 < n and dob[v + 1] == k:
        lvl = side * (sgn_h[v] + seg.tick)
        mins = _bar_minutes(seg, v + 1)
        i = hit(seg, mins, lvl, side)
        if i >= 0:
            pull = min(
                float(sgn_l[swing_bar : v + 1].min()),
                float((seg.ml if side > 0 else -seg.mh)[seg.bfirst[v + 1] : i + 1].min()),
            )
            stop_lvl = side * pull
            target = side * swing
            return _grail_fill(seg, day, side=side, i=i, lvl=lvl, stop_lvl=stop_lvl, target=target)
        if not (seg.bl[v + 1] <= ema[v + 1] <= seg.bh[v + 1]):
            return []
        v += 1
    return []


def _grail_fill(seg: Seg, day: Day, *, side: int, i: int, lvl: float, stop_lvl: float,
                target: float) -> list[Intent]:  # fmt: skip
    """First fill plus one re-entry at the original entry stop if stopped out."""
    out: list[Intent] = []
    t = fill_ns(seg, i, Fill.STOP)
    ex = earliest(seg, stop_exit(seg, day, t, stop_lvl, side),
                  target_exit(seg, day, t, target, side))  # fmt: skip
    out.append(intent(side, i, Fill.STOP, lvl, ex))
    if ex is None or ex.kind is not Fill.STOP:
        return out
    i2 = hit(seg, day.ms[day.ms > ex.i], lvl, side)
    if i2 < 0:
        return out
    t2 = fill_ns(seg, i2, Fill.STOP)
    ex2 = earliest(seg, stop_exit(seg, day, t2, stop_lvl, side),
                   target_exit(seg, day, t2, target, side))  # fmt: skip
    out.append(intent(side, i2, Fill.STOP, lvl, ex2))
    return out


def w14(ctx: OrderContext) -> list[Intent]:
    """W14 Holy Grail on 5-minute bars: ADX(14) crosses above 30; first pullback touching EMA(20).

    Direction = sign of close - EMA(20) at the cross bar. Buy stop one tick above the touching
    bar's high for the next bar; rolled while bars keep touching the EMA, cancelled otherwise.
    Stop: the pullback low (from the swing high to the fill); target: the swing high (highest high
    from the cross bar to the bar before the first touch); one re-entry at the entry stop after a
    stop-out. Cross, touch and fill in the same session.
    """
    seg = view(ctx)
    n = len(seg.bt)
    if n < 2 * GRAIL_ADX_N + 1:
        return []
    adx, _, _ = ind.adx(seg.bh, seg.bl, seg.bc, GRAIL_ADX_N)
    ema = ind.ema(seg.bc, GRAIL_EMA)
    with np.errstate(invalid="ignore"):
        cross = np.zeros(n, dtype=bool)
        cross[1:] = (adx[:-1] <= GRAIL_ADX) & (adx[1:] > GRAIL_ADX) & (adx[1:] > adx[:-1])
        touch = (seg.bl <= ema) & (ema <= seg.bh)
    dob = _day_of_bar(seg)
    out: list[Intent] = []
    busy_until = -1  # last minute index used by the previous setup's trades
    crosses = np.flatnonzero(cross)
    for s in crosses.tolist():
        k = int(dob[s])
        if k < 0 or not np.isfinite(ema[s]) or seg.bc[s] == ema[s]:
            continue
        side = 1 if seg.bc[s] > ema[s] else -1
        nxt = crosses[crosses > s]
        stop = int(nxt[0]) if len(nxt) else n
        u = s + 1
        while u < stop and dob[u] == k and not touch[u]:
            u += 1
        if u >= stop or dob[u] != k or int(seg.bfirst[u]) <= busy_until:
            continue
        trades = _grail_trade(seg, seg.days[k], s, u, side=side, ema=ema, dob=dob)
        if trades and trades[0].entry_i > busy_until:
            out.extend(trades)
            last = trades[-1]
            busy_until = last.exit_i if last.exit_i >= 0 else int(seg.days[k].ms[-1])
    return out


# --- W15 Momentum Pinball ---------------------------------------------------------------------


def lbr_rsi(closes: np.ndarray) -> np.ndarray:
    """LBR/RSI: Wilder RSI(3) of the one-day change M = close - prior close (first two NaN+)."""
    m = np.diff(closes, prepend=np.nan)
    out = np.full(len(closes), np.nan)
    if len(m) > 1:
        out[1:] = ind.rsi(m[1:], PINBALL_RSI_N)
    return out


def _contract_rows(seg: Seg) -> pd.DataFrame:
    """Root RTH rows of this contract (the segment's sessions with RTH), in order."""
    r = seg.root
    return pd.DataFrame(r.loc[r["contract"].to_numpy() == seg.ctx.contract])


def _pinball_day(seg: Seg, day: Day, side: int) -> list[Intent]:
    rng = ib(seg, day)
    if rng is None:
        return []
    lvl = rng[0] + seg.tick if side > 0 else rng[1] - seg.tick
    stop_lvl = rng[1] if side > 0 else rng[0]
    idx = day.m[seg.mtod[day.m] >= IB_END]
    out: list[Intent] = []
    while len(out) < PINBALL_MAX:
        i = hit(seg, idx, lvl, side)
        if i < 0:
            break
        ex = stop_exit(seg, day, fill_ns(seg, i, Fill.STOP), stop_lvl, side)
        out.append(intent(side, i, Fill.STOP, lvl, ex))
        if ex is None:
            break
        idx = idx[idx > ex.i]
    return out


def w15(ctx: OrderContext) -> list[Intent]:
    """W15 Momentum Pinball (same day): LBR/RSI < 30 yesterday -> buy day; > 70 -> sell day.

    Buy stop one tick above the 08:20-09:20 high, stop at that hour's low, one re-entry; flat
    14:55 (the overnight carry of a profitable position is not tested).
    """
    seg = view(ctx)
    rows = _contract_rows(seg)
    val = pd.Series(lbr_rsi(rows["c"].to_numpy(dtype=float)), index=rows.index)
    out: list[Intent] = []
    for day in seg.days:
        prev = prior_same_contract(seg, day, 1)
        if prev is None:
            continue
        x = float(val.get(prev.index[-1], math.nan))
        if not math.isfinite(x):
            continue
        side = 1 if x < PINBALL_LO else -1 if x > PINBALL_HI else 0
        if side:
            out.extend(_pinball_day(seg, day, side))
    return out


# --- W16 The Anti -----------------------------------------------------------------------------


def anti_signals(k: np.ndarray, d: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The Anti hooks: long where %D rose over 3 bars, %K was below %D and %K turns up.

    Long at t: D[t] > D[t-3], K[t-1] < D[t-1], K[t] > K[t-1], K[t-1] < K[t-2]. Short: mirror.
    """
    n = len(k)
    lo = np.zeros(n, dtype=bool)
    sh = np.zeros(n, dtype=bool)
    if n <= ANTI_LOOK:
        return lo, sh
    t = np.arange(ANTI_LOOK, n)
    with np.errstate(invalid="ignore"):
        lo[t] = ((d[t] > d[t - 3]) & (k[t - 1] < d[t - 1]) & (k[t] > k[t - 1])
                 & (k[t - 1] < k[t - 2]))  # fmt: skip
        sh[t] = ((d[t] < d[t - 3]) & (k[t - 1] > d[t - 1]) & (k[t] < k[t - 1])
                 & (k[t - 1] > k[t - 2]))  # fmt: skip
    return lo, sh


def w16(ctx: OrderContext) -> list[Intent]:
    """W16 The Anti on 5-minute bars, stochastic 7/4/10; enter at the hook bar's close.

    Stop one tick beyond the extreme of the three-bar hook (t-2..t); exit when %K crosses back
    through %D against the position; flat 14:55. Re-entries allowed after an exit.
    """
    seg = view(ctx)
    k, d = ind.stochastic(seg.bh, seg.bl, seg.bc, n=ANTI_K, k_smooth=ANTI_KS, d_smooth=ANTI_D)
    lo, sh = anti_signals(k, d)
    x_long = cross_below(k, d)
    x_short = cross_above(k, d)
    out: list[Intent] = []
    for day in seg.days:
        free = -1  # minute after which a new entry may be decided
        for b in day.b.tolist():
            if b < 2 or int(seg.blast[b]) < free:
                continue
            side = 1 if lo[b] and not sh[b] else -1 if sh[b] and not lo[b] else 0
            if not side:
                continue
            i = int(seg.blast[b])
            t = fill_ns(seg, i, Fill.MARKET)
            lows, highs = seg.bl[b - 2 : b + 1], seg.bh[b - 2 : b + 1]
            ext = float(lows.min()) if side > 0 else float(highs.max())
            ex = earliest(seg, stop_exit(seg, day, t, ext - side * seg.tick, side),
                          close_exit(seg, day, t, x_long if side > 0 else x_short))  # fmt: skip
            out.append(intent(side, i, Fill.MARKET, math.nan, ex))
            if ex is None:
                break
            free = ex.i
    return out


# --- W17 three-bar overlap ----------------------------------------------------------------------


def overlap_zone(h: np.ndarray, low: np.ndarray) -> tuple[float, float] | None:
    """Common overlap [max low, min high] of the bars, or None if they do not all overlap."""
    a, b = float(low.max()), float(h.min())
    return (a, b) if a <= b + EPS else None


def w17(ctx: OrderContext) -> list[Intent]:
    """W17: three overlapping RTH sessions, then the first trade beyond the next 08:20-09:20 range.

    Stops one tick beyond the first hour's high and low from 09:20, first side only; protective
    stop at the midpoint of the three-session overlap (placed only if it is on the losing side of
    the entry level); flat 14:55.
    """
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        rows = prior_same_contract(seg, day, 3)
        rng = ib(seg, day)
        if rows is None or rng is None:
            continue
        zone = overlap_zone(rows["h"].to_numpy(dtype=float), rows["l"].to_numpy(dtype=float))
        if zone is None:
            continue
        mid = (zone[0] + zone[1]) / 2.0
        idx = day.m[seg.mtod[day.m] >= IB_END]
        buy, sell = rng[0] + seg.tick, rng[1] - seg.tick
        first = two_stops(seg, idx, buy, sell)
        if first is None:
            continue
        side, i = first
        lvl = buy if side > 0 else sell
        ex: Exit | None = None
        if side * (lvl - mid) > 0:
            ex = stop_exit(seg, day, fill_ns(seg, i, Fill.STOP), mid, side)
        out.append(intent(side, i, Fill.STOP, lvl, ex))
    return out


RULE_FNS = {"W12": w12, "W13": w13, "W14": w14, "W15": w15, "W16": w16, "W17": w17}
