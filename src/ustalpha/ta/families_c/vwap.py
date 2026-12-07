"""Anchored and session VWAP rules W32-W37 (``wave2.md`` section 6).

Session VWAP and its volume-weighted sd from 08:20 (``families_b.levels.session_vwap``, typical
price (H + L + C) / 3 of one-minute bars), read at five-minute closes. Anchored VWAPs use the
same price from the anchor bar's first minute.
"""

import math

import numpy as np

from ustalpha.ta.families_c._base import (
    EPS,
    IB_END,
    NONE,
    Day,
    Seg,
    anchored_vwap,
    bar_at,
    close_exit,
    earliest,
    fill_ns,
    ib,
    intent,
    rth_open,
    stop_exit,
    target_exit,
    view,
)
from ustalpha.ta.orders import MIN_NS, Fill, Intent, OrderContext

ANCHOR_0830 = 8 * 60 + 35  # close of the 08:30-08:35 bar
ANCHOR_FOMC = 14 * 60 + 5  # close of the 14:00-14:05 bar
SLOPE_MIN = 30
REGIME_FROM = 9 * 60


def pullback_signal(lo: float, hi: float, c: float, *, prev_c: float, line: float, prev_line: float,
                    side: int) -> bool:  # fmt: skip
    """W32/W33 tag-and-close: the bar tags the line and closes back on the side the prior close
    was on (long: low <= line, close > line, prior close > prior line).
    """  # noqa: D205
    if not all(math.isfinite(x) for x in (line, prev_line, prev_c)):
        return False
    if side > 0:
        return lo <= line + EPS and c > line + EPS and prev_c > prev_line + EPS
    return hi >= line - EPS and c < line - EPS and prev_c < prev_line - EPS


def _line_at_bars(seg: Seg, line_m: np.ndarray) -> np.ndarray:
    return np.where(seg.blast >= 0, line_m[np.maximum(seg.blast, 0)], np.nan)


def _anchor_trade(seg: Seg, day: Day, line_b: np.ndarray, bars: np.ndarray, *,
                  sides: tuple[int, ...] = (1, -1),
                  line_b2: np.ndarray | None = None) -> Intent | None:  # fmt: skip
    """First tag-and-close signal on ``bars``; ``line_b2`` (optional) is the short side's line."""
    for b in bars.tolist():
        if b < 1:
            continue
        sig = 0
        for side in sides:
            ln = line_b if side > 0 or line_b2 is None else line_b2
            if pullback_signal(
                float(seg.bl[b]),
                float(seg.bh[b]),
                float(seg.bc[b]),
                prev_c=float(seg.bc[b - 1]),
                line=float(ln[b]),
                prev_line=float(ln[b - 1]),
                side=side,
            ):
                sig = side if sig == 0 else 2
        if sig in {0, 2}:
            continue
        ln = line_b if sig > 0 or line_b2 is None else line_b2
        i = int(seg.blast[b])
        with np.errstate(invalid="ignore"):
            through = seg.bc < ln - EPS if sig > 0 else seg.bc > ln + EPS
        return intent(sig, i, Fill.MARKET, math.nan,
                      close_exit(seg, day, fill_ns(seg, i, Fill.MARKET), through))  # fmt: skip
    return None


def w32(ctx: OrderContext) -> list[Intent]:
    """W32 anchored VWAP from the 08:30 bar (BLS 08:30 days) or the 14:00 bar (FOMC days).

    First bar after the anchor bar that tags the line and closes back on the prior close's side;
    exit on a close back through the line; flat 14:55. One trade per anchor (the 08:30 anchor's
    signals end when the FOMC anchor bar closes on a day with both).
    """
    seg = view(ctx)
    cal = ctx.calendars
    out: list[Intent] = []
    for day in seg.days:
        anchors = []
        if day.date in cal.bls_days:
            anchors.append(ANCHOR_0830)
        if day.date in cal.fomc_block_from:
            anchors.append(ANCHOR_FOMC)
        busy = -1
        for n, a_tod in enumerate(anchors):
            a = bar_at(seg, day, a_tod)
            if a < 0:
                continue
            end_tod = anchors[n + 1] if n + 1 < len(anchors) else 10**6
            line = _line_at_bars(seg, anchored_vwap(seg, int(seg.bfirst[a]), int(day.ms[-1]) + 1))
            bars = day.b[(day.b > a) & (seg.btod[day.b] <= end_tod)]
            bars = bars[seg.blast[bars] >= busy]
            x = _anchor_trade(seg, day, line, bars)
            if x is not None:
                out.append(x)
                busy = x.exit_i if x.exit_i >= 0 else int(day.ms[-1]) + 1
    return out


def overnight_anchors(seg: Seg, day: Day) -> tuple[int, int, float, float]:
    """Five-minute bars that made the overnight (18:00-08:19) low and high, and the levels."""
    pre = day.ms[day.ms < day.m[0]] if len(day.m) else day.ms[:0]
    if not len(pre):
        return NONE, NONE, math.nan, math.nan
    lo, hi = float(seg.ml[pre].min()), float(seg.mh[pre].max())
    i_lo = int(pre[np.argmax(seg.ml[pre] <= lo + EPS)])
    i_hi = int(pre[np.argmax(seg.mh[pre] >= hi - EPS)])
    b_lo = int(np.searchsorted(seg.blast, i_lo, side="left"))
    b_hi = int(np.searchsorted(seg.blast, i_hi, side="left"))
    return b_lo, b_hi, lo, hi


def w33(ctx: OrderContext) -> list[Intent]:
    """W33 anchored VWAP from the overnight extreme: long pullbacks to the line anchored at the
    overnight low (if the RTH open is above it), shorts to the line from the overnight high (if
    the open is below it). Same tag-and-close as W32; first signal of the session.
    """  # noqa: D205
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        if not len(day.m) or not len(day.b):
            continue
        b_lo, b_hi, lo, hi = overnight_anchors(seg, day)
        if b_lo < 0:
            continue
        o = rth_open(seg, day)
        end = int(day.ms[-1]) + 1
        nan_line = np.full(len(seg.bt), np.nan)
        long_line = (_line_at_bars(seg, anchored_vwap(seg, int(seg.bfirst[b_lo]), end))
                     if o > lo + EPS else nan_line)  # fmt: skip
        short_line = (_line_at_bars(seg, anchored_vwap(seg, int(seg.bfirst[b_hi]), end))
                      if o < hi - EPS else nan_line)  # fmt: skip
        x = _anchor_trade(seg, day, long_line, day.b, line_b2=short_line)
        if x is not None:
            out.append(x)
    return out


def _bar_30_ago(seg: Seg, day: Day) -> np.ndarray:
    """Per decision bar of the day: index of the day's bar closing 30 minutes earlier (-1)."""
    pos = {int(t): b for b, t in zip(day.b.tolist(), seg.bt[day.b].tolist(), strict=True)}
    return np.asarray([pos.get(int(seg.bt[b]) - SLOPE_MIN * MIN_NS, NONE) for b in day.b.tolist()],
                      dtype=np.int64)  # fmt: skip


def w34(ctx: OrderContext) -> list[Intent]:
    """W34 trend-day pullback: VWAP up >= 1 tick over 30 minutes and no five-minute close below
    VWAP since 09:00; a bar tags VWAP + 1 sd (or lower), closes above VWAP in the upper half of its
    range with a higher low than the prior bar: long. Stop one tick below the pullback low (the
    prior bar's low); exit on a close below VWAP. Mirror for shorts; re-entries allowed.
    """  # noqa: D205
    seg = view(ctx)
    vw, sd = seg.vw_b, seg.sd_b
    with np.errstate(invalid="ignore"):
        below, above = seg.bc < vw - EPS, seg.bc > vw + EPS
    out: list[Intent] = []
    for day in seg.days:
        ago = _bar_30_ago(seg, day)
        free = -1
        bad_long = bad_short = False
        for n, b in enumerate(day.b.tolist()):
            if seg.btod[b] > REGIME_FROM:
                bad_long |= bool(below[b])
                bad_short |= bool(above[b])
            a = int(ago[n])
            if seg.btod[b] <= REGIME_FROM or a < 0 or b < 1 or int(seg.blast[b]) < free:
                continue
            if not (math.isfinite(vw[b]) and math.isfinite(vw[a]) and math.isfinite(sd[b])):
                continue
            h, low, c = float(seg.bh[b]), float(seg.bl[b]), float(seg.bc[b])
            half = (h - low) / 2.0
            side = 0
            if (
                not bad_long
                and vw[b] >= vw[a] + seg.tick - EPS
                and low <= vw[b] + sd[b] + EPS
                and c > vw[b] + EPS
                and low > seg.bl[b - 1] + EPS
                and c - low >= half - EPS
            ):
                side = 1
            elif (
                not bad_short
                and vw[b] <= vw[a] - seg.tick + EPS
                and h >= vw[b] - sd[b] - EPS
                and c < vw[b] - EPS
                and h < seg.bh[b - 1] - EPS
                and h - c >= half - EPS
            ):
                side = -1
            if not side:
                continue
            i = int(seg.blast[b])
            tf = fill_ns(seg, i, Fill.MARKET)
            stop_lvl = (float(seg.bl[b - 1]) - seg.tick if side > 0
                        else float(seg.bh[b - 1]) + seg.tick)  # fmt: skip
            ex = earliest(seg, stop_exit(seg, day, tf, stop_lvl, side),
                          close_exit(seg, day, tf, below if side > 0 else above))  # fmt: skip
            out.append(intent(side, i, Fill.MARKET, math.nan, ex))
            if ex is None:
                break
            free = ex.i
    return out


def w35(ctx: OrderContext) -> list[Intent]:
    """W35: reclaim (bar opens below VWAP, closes above: long, target +1 sd) or rejection (prior
    close below VWAP, bar trades up to it and closes below: short, target -1 sd). Stop: a close
    back through VWAP; first signal of the session.
    """  # noqa: D205
    seg = view(ctx)
    vw = seg.vw_b
    with np.errstate(invalid="ignore"):
        below, above = seg.bc < vw - EPS, seg.bc > vw + EPS
    for_long = seg.vw_m + seg.sd_m
    for_short = seg.vw_m - seg.sd_m
    out: list[Intent] = []
    for day in seg.days:
        for b in day.b.tolist():
            if b < 1 or not (math.isfinite(vw[b]) and math.isfinite(vw[b - 1])):
                continue
            reclaim = seg.bo[b] < vw[b - 1] - EPS and seg.bc[b] > vw[b] + EPS
            reject = (seg.bc[b - 1] < vw[b - 1] - EPS and seg.bh[b] >= vw[b] - EPS
                      and seg.bc[b] < vw[b] - EPS)  # fmt: skip
            if not (reclaim or reject):
                continue
            side = 1 if reclaim else -1
            i = int(seg.blast[b])
            tf = fill_ns(seg, i, Fill.MARKET)
            ex = earliest(
                seg,
                close_exit(seg, day, tf, below if side > 0 else above),
                target_exit(seg, day, tf, for_long if side > 0 else for_short, side),
            )
            out.append(intent(side, i, Fill.MARKET, math.nan, ex))
            break
    return out


def vwap_crosses(close: np.ndarray, line: np.ndarray) -> np.ndarray:
    """Running count of VWAP crosses: sign changes of close - line (zeros keep the last sign)."""
    s = np.sign(close - line)
    out = np.zeros(len(s), dtype=np.int64)
    last, n = 0.0, 0
    for k, v in enumerate(s.tolist()):
        if v != 0 and math.isfinite(v):
            if last not in {0, v}:
                n += 1
            last = v
        out[k] = n
    return out


def w36(ctx: OrderContext) -> list[Intent]:
    """W36 balance day: VWAP crossed at least twice since 08:20 and the IB not extended; a bar tags
    +2 sd and closes back below +1 sd: short (mirror at -2 sd). Stop at the tag extreme; target the
    session VWAP (a touch). First signal of the session.
    """  # noqa: D205
    seg = view(ctx)
    vw, sd = seg.vw_b, seg.sd_b
    out: list[Intent] = []
    for day in seg.days:
        rng = ib(seg, day)
        if rng is None or not len(day.b):
            continue
        hi, lo = rng
        crosses = vwap_crosses(seg.bc[day.b], vw[day.b])
        top, bot = -math.inf, math.inf
        for n, b in enumerate(day.b.tolist()):
            top, bot = max(top, float(seg.bh[b])), min(bot, float(seg.bl[b]))
            if seg.btod[b] <= IB_END or not (math.isfinite(vw[b]) and math.isfinite(sd[b])):
                continue
            if top > hi + EPS or bot < lo - EPS:
                break  # the IB has been extended
            if crosses[n] < 2:
                continue
            short = seg.bh[b] >= vw[b] + 2 * sd[b] - EPS and seg.bc[b] < vw[b] + sd[b] - EPS
            long_ = seg.bl[b] <= vw[b] - 2 * sd[b] + EPS and seg.bc[b] > vw[b] - sd[b] + EPS
            if short == long_:
                continue
            side = 1 if long_ else -1
            i = int(seg.blast[b])
            tf = fill_ns(seg, i, Fill.MARKET)
            stop_lvl = float(seg.bl[b]) if side > 0 else float(seg.bh[b])
            ex = earliest(seg, stop_exit(seg, day, tf, stop_lvl, side),
                          target_exit(seg, day, tf, seg.vw_m, side))  # fmt: skip
            out.append(intent(side, i, Fill.MARKET, math.nan, ex))
            break
    return out


def clv(h: np.ndarray, low: np.ndarray, c: np.ndarray) -> np.ndarray:
    """Close-location value ((C - L) - (H - C)) / (H - L); 0 on a zero-range bar."""
    r = h - low
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(r > 0, ((c - low) - (h - c)) / r, 0.0)


def w37(ctx: OrderContext) -> list[Intent]:
    """W37: a new RTH session high at or above VWAP + 2 sd while cumulative CLV-signed volume is
    below its value at the prior session high: short at the close (mirror at lows). Stop at the
    new extreme; target the session VWAP (a touch); re-entries allowed.
    """  # noqa: D205
    seg = view(ctx)
    vw, sd = seg.vw_b, seg.sd_b
    out: list[Intent] = []
    for day in seg.days:
        bb = day.b
        if len(bb) < 2:
            continue
        csv = np.cumsum(clv(seg.bh[bb], seg.bl[bb], seg.bc[bb]) * seg.bv[bb])
        top, bot = float(seg.bh[bb[0]]), float(seg.bl[bb[0]])
        csv_top, csv_bot = float(csv[0]), float(csv[0])
        free = -1
        for n in range(1, len(bb)):
            b = int(bb[n])
            h, low = float(seg.bh[b]), float(seg.bl[b])
            new_hi, new_lo = h > top + EPS, low < bot - EPS
            side = 0
            if int(seg.blast[b]) >= free and math.isfinite(vw[b]) and math.isfinite(sd[b]):
                short = new_hi and h >= vw[b] + 2 * sd[b] - EPS and csv[n] < csv_top - EPS
                long_ = new_lo and low <= vw[b] - 2 * sd[b] + EPS and csv[n] > csv_bot + EPS
                side = 0 if short == long_ else (1 if long_ else -1)
            if new_hi:
                top, csv_top = h, float(csv[n])
            if new_lo:
                bot, csv_bot = low, float(csv[n])
            if not side:
                continue
            i = int(seg.blast[b])
            tf = fill_ns(seg, i, Fill.MARKET)
            ex = earliest(seg, stop_exit(seg, day, tf, low if side > 0 else h, side),
                          target_exit(seg, day, tf, seg.vw_m, side))  # fmt: skip
            out.append(intent(side, i, Fill.MARKET, math.nan, ex))
            if ex is None:
                break
            free = ex.i
    return out


RULE_FNS = {"W32": w32, "W33": w33, "W34": w34, "W35": w35, "W36": w36, "W37": w37}
