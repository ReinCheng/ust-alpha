"""London range, 15-minute opening range and Camarilla W38-W43; ADX gapper W44; W45.

(``wave2.md`` sections 7 and 8.)
"""

import math
from datetime import date, datetime, time
from typing import Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ustalpha.ta import indicators as ind
from ustalpha.ta.families_c._base import (
    EPS,
    NONE,
    OR15_END,
    RTH_OPEN,
    Day,
    Seg,
    close_exit,
    earliest,
    fill_ns,
    hit,
    intent,
    prior_same_contract,
    rth_open,
    session_extreme,
    stop_exit,
    target_exit,
    time_exit,
    view,
)
from ustalpha.ta.orders import MIN_NS, Fill, Intent, OrderContext, ny_ns

LONDON: Final = ZoneInfo("Europe/London")
LONDON_OPEN = time(8, 0)
LONDON_EXIT = 11 * 60 + 30
FAIL_BARS = 3
CAM_K = 1.1
GAP_ADX_N, GAP_DI_N, GAP_ADX = 12, 28, 30.0
W45_DECIDE = 14 * 60 + 40


def london_start_ns(day: date) -> int:
    """08:00 Europe/London on the session's date, UTC ns."""
    return int(pd.Timestamp(datetime.combine(day, LONDON_OPEN), tz=LONDON).tz_convert("UTC").value)


def london_range(seg: Seg, day: Day) -> tuple[float, float] | None:
    """High and low of the minutes starting from 08:00 London to 08:20 New York (session date)."""
    lo_ns = london_start_ns(day.date)
    hi_ns = ny_ns(day.date, RTH_OPEN)
    start = seg.mt[day.ms] - MIN_NS
    mm = day.ms[(start >= lo_ns) & (start < hi_ns)]
    if not len(mm):
        return None
    return float(seg.mh[mm].max()), float(seg.ml[mm].min())


def w38(ctx: OrderContext) -> list[Intent]:
    """W38: first five-minute close beyond the pre-08:20 London range, from 08:25 to 11:25.

    Stop: a close back inside the range; exit at 11:30 (decided at the 11:30 close).
    """
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        rng = london_range(seg, day)
        if rng is None:
            continue
        hi, lo = rng
        for b in day.b[seg.btod[day.b] < LONDON_EXIT].tolist():
            c = float(seg.bc[b])
            side = 1 if c > hi + EPS else -1 if c < lo - EPS else 0
            if not side:
                continue
            i = int(seg.blast[b])
            tf = fill_ns(seg, i, Fill.MARKET)
            inside = seg.bc <= hi + EPS if side > 0 else seg.bc >= lo - EPS
            ex = earliest(seg, close_exit(seg, day, tf, inside),
                          time_exit(seg, day, ny_ns(day.date, LONDON_EXIT)))  # fmt: skip
            out.append(intent(side, i, Fill.MARKET, math.nan, ex))
            break
    return out


def or15(seg: Seg, day: Day) -> tuple[float, float] | None:
    """08:20-08:35 high and low (minutes starting 08:20..08:34)."""
    mm = day.m[seg.mtod[day.m] < OR15_END]
    if not len(mm):
        return None
    return float(seg.mh[mm].max()), float(seg.ml[mm].min())


def _or15_break(seg: Seg, day: Day, hi: float, lo: float) -> tuple[int, int]:
    for b in day.b[seg.btod[day.b] > OR15_END].tolist():
        c = float(seg.bc[b])
        if c > hi + EPS:
            return 1, b
        if c < lo - EPS:
            return -1, b
    return 0, NONE


def w39(ctx: OrderContext) -> list[Intent]:
    """W39: after the first close beyond the 15-minute range, enter on the first later bar that
    tags the broken level and closes back beyond it. Stop at that bar's far side; target one range
    width beyond the entry bar's close.
    """  # noqa: D205
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        rng = or15(seg, day)
        if rng is None:
            continue
        hi, lo = rng
        side, b0 = _or15_break(seg, day, hi, lo)
        if not side:
            continue
        lvl = hi if side > 0 else lo
        for b in day.b[day.b > b0].tolist():
            tag = seg.bl[b] <= lvl + EPS if side > 0 else seg.bh[b] >= lvl - EPS
            back = seg.bc[b] > lvl + EPS if side > 0 else seg.bc[b] < lvl - EPS
            if not (tag and back):
                continue
            i = int(seg.blast[b])
            tf = fill_ns(seg, i, Fill.MARKET)
            far = float(seg.bl[b]) if side > 0 else float(seg.bh[b])
            tgt = float(seg.bc[b]) + side * (hi - lo)
            ex = earliest(seg, stop_exit(seg, day, tf, far, side),
                          target_exit(seg, day, tf, tgt, side))  # fmt: skip
            out.append(intent(side, i, Fill.MARKET, math.nan, ex))
            break
    return out


def w40(ctx: OrderContext) -> list[Intent]:
    """W40: after the first close beyond the 15-minute range, buy (sell) when a later bar trades
    at the session VWAP while its close is still beyond the range. Stop at the other side of the
    range; flat 14:55.
    """  # noqa: D205
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        rng = or15(seg, day)
        if rng is None:
            continue
        hi, lo = rng
        side, b0 = _or15_break(seg, day, hi, lo)
        if not side:
            continue
        for b in day.b[day.b > b0].tolist():
            v = float(seg.vw_b[b])
            if not math.isfinite(v):
                continue
            at_vwap = seg.bl[b] <= v + EPS and seg.bh[b] >= v - EPS
            still = seg.bc[b] > hi + EPS if side > 0 else seg.bc[b] < lo - EPS
            if not (at_vwap and still):
                continue
            i = int(seg.blast[b])
            stop_lvl = lo if side > 0 else hi
            out.append(
                intent(
                    side,
                    i,
                    Fill.MARKET,
                    math.nan,
                    stop_exit(seg, day, fill_ns(seg, i, Fill.MARKET), stop_lvl, side),
                )
            )
            break
    return out


def w41(ctx: OrderContext) -> list[Intent]:
    """W41: a close beyond the 15-minute range, then a close back inside within three bars: fade
    toward the session VWAP (a touch); stop at the failed extreme; flat 14:55.
    """  # noqa: D205
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        rng = or15(seg, day)
        if rng is None:
            continue
        hi, lo = rng
        bars = day.b[seg.btod[day.b] > OR15_END].tolist()
        state, brk = 0, NONE
        for n, b in enumerate(bars):
            c = float(seg.bc[b])
            s = 1 if c > hi + EPS else -1 if c < lo - EPS else 0
            if s and s != state:
                brk = n
            elif not s and state and n - brk <= FAIL_BARS:
                side = -state
                seg_bars = np.asarray(bars[brk : n + 1], dtype=np.int64)
                ext = float(seg.bh[seg_bars].max()) if side < 0 else float(seg.bl[seg_bars].min())
                i = int(seg.blast[b])
                tf = fill_ns(seg, i, Fill.MARKET)
                ex = earliest(seg, stop_exit(seg, day, tf, ext, side),
                              target_exit(seg, day, tf, seg.vw_m, side))  # fmt: skip
                out.append(intent(side, i, Fill.MARKET, math.nan, ex))
                break
            state = s
    return out


def camarilla(h: float, low: float, c: float) -> dict[str, float]:
    """Camarilla levels from the prior RTH high, low and close (H3/H4/L3/L4, H5/L5)."""
    r = h - low
    h5 = h / low * c
    return {"H3": c + r * CAM_K / 4, "H4": c + r * CAM_K / 2, "L3": c - r * CAM_K / 4,
            "L4": c - r * CAM_K / 2, "H5": h5, "L5": c - (h5 - c)}  # fmt: skip


def _cam(seg: Seg, day: Day) -> dict[str, float] | None:
    rows = prior_same_contract(seg, day, 1)
    if rows is None:
        return None
    y = rows.iloc[-1]
    return camarilla(float(y["h"]), float(y["l"]), float(y["c"]))


def w42(ctx: OrderContext) -> list[Intent]:
    """W42: open strictly between L3 and H3; fade the first bar that trades H3 (L3) at its close.

    Stop one tick beyond H4 (L4); target the opposite third level (a touch); flat 14:55.
    """
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        lv = _cam(seg, day)
        if lv is None or not len(day.m):
            continue
        o = rth_open(seg, day)
        if not lv["L3"] + EPS < o < lv["H3"] - EPS:
            continue
        for b in day.b.tolist():
            short = seg.bh[b] >= lv["H3"] - EPS
            long_ = seg.bl[b] <= lv["L3"] + EPS
            if not (short or long_):
                continue
            if short and long_:
                break
            side = 1 if long_ else -1
            i = int(seg.blast[b])
            tf = fill_ns(seg, i, Fill.MARKET)
            stop_lvl = lv["L4"] - seg.tick if side > 0 else lv["H4"] + seg.tick
            tgt = lv["H3"] if side > 0 else lv["L3"]
            ex = earliest(seg, stop_exit(seg, day, tf, stop_lvl, side),
                          target_exit(seg, day, tf, tgt, side))  # fmt: skip
            out.append(intent(side, i, Fill.MARKET, math.nan, ex))
            break
    return out


def w43(ctx: OrderContext) -> list[Intent]:
    """W43: first close above H4 (below L4): follow; stop a close back through H3 (L3); target
    H5 = (H / L) x C (L5 = C - (H5 - C)), a touch; flat 14:55.
    """  # noqa: D205
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        lv = _cam(seg, day)
        if lv is None:
            continue
        for b in day.b.tolist():
            c = float(seg.bc[b])
            side = 1 if c > lv["H4"] + EPS else -1 if c < lv["L4"] - EPS else 0
            if not side:
                continue
            i = int(seg.blast[b])
            tf = fill_ns(seg, i, Fill.MARKET)
            back = seg.bc < lv["H3"] - EPS if side > 0 else seg.bc > lv["L3"] + EPS
            tgt = lv["H5"] if side > 0 else lv["L5"]
            ex = earliest(seg, close_exit(seg, day, tf, back),
                          target_exit(seg, day, tf, tgt, side))  # fmt: skip
            out.append(intent(side, i, Fill.MARKET, math.nan, ex))
            break
    return out


def gapper_setup(adx12: float, pdi28: float, mdi28: float, *, o: float, prev_h: float,
                 prev_l: float) -> int:  # fmt: skip
    """ADX gapper: +1 if ADX(12) > 30, +DI(28) > -DI(28) and the open is below the prior low;
    -1 for the mirror (-DI > +DI, open above the prior high); else 0.
    """  # noqa: D205
    if not (math.isfinite(adx12) and math.isfinite(pdi28) and math.isfinite(mdi28)):
        return 0
    if adx12 <= GAP_ADX:
        return 0
    if pdi28 > mdi28 and o < prev_l:
        return 1
    if mdi28 > pdi28 and o > prev_h:
        return -1
    return 0


def w44(ctx: OrderContext) -> list[Intent]:
    """W44 ADX gapper on RTH daily bars of the contract: stop at yesterday's extreme against a gap
    opposite to the DI trend; stop at today's RTH extreme at the fill; flat 14:55.
    """  # noqa: D205
    seg = view(ctx)
    r = seg.root
    rows = r.loc[r["contract"].to_numpy() == ctx.contract]
    h, low, c = (rows[x].to_numpy(dtype=float) for x in ("h", "l", "c"))
    adx12 = ind.adx(h, low, c, GAP_ADX_N)[0] if len(rows) else np.zeros(0)
    _, pdi, mdi = ind.adx(h, low, c, GAP_DI_N) if len(rows) else (None, np.zeros(0), np.zeros(0))
    pos = {d: n for n, d in enumerate(rows.index)}
    out: list[Intent] = []
    for day in seg.days:
        prev = prior_same_contract(seg, day, 1)
        if prev is None or not len(day.m):
            continue
        y = pos[prev.index[-1]]
        side = gapper_setup(float(adx12[y]), float(pdi[y]), float(mdi[y]), o=rth_open(seg, day),
                            prev_h=float(h[y]), prev_l=float(low[y]))  # fmt: skip
        if not side:
            continue
        lvl = float(low[y]) if side > 0 else float(h[y])
        i = hit(seg, day.m, lvl, side)
        if i < 0:
            continue
        stop_lvl = session_extreme(seg, day, i, side)
        out.append(
            intent(
                side,
                i,
                Fill.STOP,
                lvl,
                stop_exit(seg, day, fill_ns(seg, i, Fill.STOP), stop_lvl, side),
            )
        )
    return out


def w45_side(open_0820: float, close_0835: float) -> int:
    """Sign of the 08:20-08:35 return (0 if unchanged)."""
    d = close_0835 - open_0820
    return 1 if d > EPS else -1 if d < -EPS else 0


def w45(ctx: OrderContext) -> list[Intent]:
    """W45: at 14:40 take the sign of the 08:20-08:35 return; flat 14:55."""
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        first = day.m[seg.mtod[day.m] < OR15_END]
        dec = day.m[seg.mtod[day.m] == W45_DECIDE - 1]
        if not len(first) or not len(dec):
            continue
        side = w45_side(rth_open(seg, day), float(seg.mc[first[-1]]))
        if side:
            out.append(intent(side, int(dec[0]), Fill.MARKET, math.nan, None))
    return out


RULE_FNS = {
    "W38": w38,
    "W39": w39,
    "W40": w40,
    "W41": w41,
    "W42": w42,
    "W43": w43,
    "W44": w44,
    "W45": w45,
}
