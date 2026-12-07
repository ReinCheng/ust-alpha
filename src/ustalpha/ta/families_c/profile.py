"""Market Profile day structure W23-W31 (``wave2.md`` section 5).

Balance box = high and low of the last two completed RTH sessions (same contract). Initial
balance (IB) = 08:20-09:20 high and low. TPO period = 30 minutes (hour-aligned RTH 30-minute bars
closing 09:00..15:00). Decisions on five-minute closes after the levels are known.
"""

import math

import numpy as np

from ustalpha.ta.families_c._base import (
    EPS,
    IB_END,
    NONE,
    OR5_END,
    Day,
    Seg,
    bar_at,
    close_exit,
    earliest,
    fill_ns,
    ib,
    intent,
    poc,
    prior_same_contract,
    rth_minutes,
    rth_open,
    stop_exit,
    target_exit,
    view,
)
from ustalpha.ta.orders import MIN_NS, Fill, Intent, OrderContext

ACCEPT_BARS = 2
FAIL_MIN = 30
SPIKE_START, SPIKE_END = 14 * 60 + 30, 15 * 60


def balance_box(seg: Seg, day: Day) -> tuple[float, float] | None:
    """High and low of the last two completed RTH sessions of this contract."""
    rows = prior_same_contract(seg, day, 2)
    if rows is None:
        return None
    return float(rows["h"].max()), float(rows["l"].min())


def acceptance_time(seg: Seg, day: Day, level: float, side: int) -> tuple[int, int]:
    """Close time and 30-minute bar index of the first two consecutive RTH 30-minute bars wholly
    beyond ``level`` (above for side +1); (huge, -1) if none.
    """  # noqa: D205
    run = 0
    for c in day.b30.tolist():
        out = seg.l30[c] > level + EPS if side > 0 else seg.h30[c] < level - EPS
        run = run + 1 if out else 0
        if run >= ACCEPT_BARS:
            return int(seg.t30[c]), c
    return np.iinfo(np.int64).max, NONE


def w23(ctx: OrderContext) -> list[Intent]:
    """W23: look above (below) the two-day balance and fail: short a five-minute close back below
    the box high before two 30-minute bars have closed wholly above it.

    Stop one tick above the probe high; target the box low (a touch); flat 14:55. First signal.
    """  # noqa: D205
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        box = balance_box(seg, day)
        if box is None or not len(day.b):
            continue
        hi, lo = box
        acc_up, _ = acceptance_time(seg, day, hi, 1)
        acc_dn, _ = acceptance_time(seg, day, lo, -1)
        top, bot = -math.inf, math.inf
        for b in day.b.tolist():
            top, bot = max(top, float(seg.bh[b])), min(bot, float(seg.bl[b]))
            t = int(seg.bt[b])
            short = top > hi + EPS and t < acc_up and seg.bc[b] < hi - EPS
            long_ = bot < lo - EPS and t < acc_dn and seg.bc[b] > lo + EPS
            if short == long_:
                continue
            side = 1 if long_ else -1
            i = int(seg.blast[b])
            tf = fill_ns(seg, i, Fill.MARKET)
            stop_lvl = bot - seg.tick if side > 0 else top + seg.tick
            ex = earliest(seg, stop_exit(seg, day, tf, stop_lvl, side),
                          target_exit(seg, day, tf, hi if side > 0 else lo, side))  # fmt: skip
            out.append(intent(side, i, Fill.MARKET, math.nan, ex))
            break
    return out


def w24(ctx: OrderContext) -> list[Intent]:
    """W24: two 30-minute closes wholly outside the box: follow at the second close.

    Stop: a five-minute close back inside the box; target the box extreme plus the box height.
    """
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        box = balance_box(seg, day)
        if box is None:
            continue
        hi, lo = box
        t_up, c_up = acceptance_time(seg, day, hi, 1)
        t_dn, c_dn = acceptance_time(seg, day, lo, -1)
        if c_up < 0 and c_dn < 0:
            continue
        side, c = (1, c_up) if t_up < t_dn else (-1, c_dn)
        i = int(seg.last30[c])
        tf = fill_ns(seg, i, Fill.MARKET)
        inside = seg.bc <= hi + EPS if side > 0 else seg.bc >= lo - EPS
        tgt = hi + (hi - lo) if side > 0 else lo - (hi - lo)
        ex = earliest(seg, close_exit(seg, day, tf, inside), target_exit(seg, day, tf, tgt, side))
        out.append(intent(side, i, Fill.MARKET, math.nan, ex))
    return out


def spike(seg: Seg, yday: Day, rth_h: float, rth_l: float) -> tuple[int, float, float]:
    """Last-half-hour spike of a session: (+1 top / -1 bottom / 0, spike high, spike low).

    Top: the 14:30-15:00 bar makes the RTH high and its low is above the 14:00-14:30 bar's high.
    Bottom: mirror.
    """
    c = yday.b30
    last = c[seg.tod30[c] == SPIKE_END]
    prev = c[seg.tod30[c] == SPIKE_START]
    if not len(last) or not len(prev):
        return 0, math.nan, math.nan
    sh, sl = float(seg.h30[last[0]]), float(seg.l30[last[0]])
    ph, pl = float(seg.h30[prev[0]]), float(seg.l30[prev[0]])
    if sh >= rth_h - EPS and sl > ph + EPS:
        return 1, sh, sl
    if sl <= rth_l + EPS and sh < pl - EPS:
        return -1, sh, sl
    return 0, sh, sl


def w25(ctx: OrderContext) -> list[Intent]:
    """W25 (adapted): yesterday's last-half-hour spike judged by today's open.

    Top spike: open above it -> long at the first five-minute close (08:25) if that close is still
    above the spike high, stop a close below the spike low; open below it -> short at that close,
    stop a close above the spike high; open inside -> no trade. Bottom spike: mirror. Flat 14:55.
    """
    seg = view(ctx)
    by_date = {d.date: d for d in seg.days}
    out: list[Intent] = []
    for day in seg.days:
        rows = prior_same_contract(seg, day, 1)
        if rows is None or rows.index[-1] not in by_date:
            continue
        kind, sh, sl = spike(seg, by_date[rows.index[-1]], float(rows["h"].iloc[-1]),
                             float(rows["l"].iloc[-1]))  # fmt: skip
        b = bar_at(seg, day, OR5_END)
        if not kind or b < 0:
            continue
        o, c = rth_open(seg, day), float(seg.bc[b])
        side = 0
        if o > sh + EPS:
            side = 1 if kind < 0 or c > sh + EPS else 0
        elif o < sl - EPS:
            side = -1 if kind > 0 or c < sl - EPS else 0
        if not side:
            continue
        i = int(seg.blast[b])
        stop = seg.bc < sl - EPS if side > 0 else seg.bc > sh + EPS
        out.append(intent(side, i, Fill.MARKET, math.nan,
                          close_exit(seg, day, fill_ns(seg, i, Fill.MARKET), stop)))  # fmt: skip
    return out


def _after_ib(seg: Seg, day: Day) -> np.ndarray:
    return day.b[seg.btod[day.b] > IB_END]


def w26(ctx: OrderContext) -> list[Intent]:
    """W26 failed IB auction: a close beyond the IB, then a close back inside within 30 minutes.

    Enter toward the other IB side at the close back inside; stop at the failed extreme (the
    highest high of the break and failure bars); target the other side of the IB (a touch).
    """
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        rng = ib(seg, day)
        if rng is None:
            continue
        hi, lo = rng
        state, brk_t, brk_b = 0, 0, NONE
        for b in _after_ib(seg, day).tolist():
            c = float(seg.bc[b])
            s = 1 if c > hi + EPS else -1 if c < lo - EPS else 0
            if s and s != state:
                brk_t, brk_b = int(seg.bt[b]), b
            elif not s and state and int(seg.bt[b]) - brk_t <= FAIL_MIN * MIN_NS:
                side = -state
                ext = (float(seg.bh[brk_b : b + 1].max()) if side < 0
                       else float(seg.bl[brk_b : b + 1].min()))  # fmt: skip
                i = int(seg.blast[b])
                tf = fill_ns(seg, i, Fill.MARKET)
                ex = earliest(seg, stop_exit(seg, day, tf, ext, side),
                              target_exit(seg, day, tf, hi if side > 0 else lo, side))  # fmt: skip
                out.append(intent(side, i, Fill.MARKET, math.nan, ex))
                break
            state = s
    return out


def ib_width_class(width: float, avg20: float) -> int:
    """+1 wide (width > average of the prior 20 IB widths), -1 narrow (<), 0 equal or unknown."""
    if not (math.isfinite(width) and math.isfinite(avg20)):
        return 0
    return 1 if width > avg20 + EPS else -1 if width < avg20 - EPS else 0


def _ib_class(seg: Seg, day: Day) -> tuple[int, float, float]:
    rng = ib(seg, day)
    if rng is None or day.p < 0:
        return 0, math.nan, math.nan
    avg = float(seg.root["ibw20"].iloc[day.p])
    return ib_width_class(rng[0] - rng[1], avg), rng[0], rng[1]


def w27(ctx: OrderContext) -> list[Intent]:
    """W27 wide IB: fade the first tag of an IB edge that closes back inside, before any close
    beyond. Stop one tick beyond the IB edge; target the developing RTH POC if it is on the entry
    side of the IB midpoint, else the midpoint.
    """  # noqa: D205
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        cls, hi, lo = _ib_class(seg, day)
        if cls != 1:
            continue
        mid = (hi + lo) / 2.0
        for b in _after_ib(seg, day).tolist():
            c = float(seg.bc[b])
            if c > hi + EPS or c < lo - EPS:
                break  # an IB side has been closed beyond
            short = seg.bh[b] >= hi - EPS and c < hi - EPS
            long_ = seg.bl[b] <= lo + EPS and c > lo + EPS
            if short == long_:
                continue
            side = 1 if long_ else -1
            i = int(seg.blast[b])
            mm = rth_minutes(seg, day)
            mm = mm[mm <= i]
            p = poc(seg.ml[mm], seg.mh[mm], seg.mv[mm], seg.tick)
            on_side = math.isfinite(p) and side * (mid - p) > EPS
            tgt = p if on_side else mid
            tf = fill_ns(seg, i, Fill.MARKET)
            stop_lvl = lo - seg.tick if side > 0 else hi + seg.tick
            ex = earliest(seg, stop_exit(seg, day, tf, stop_lvl, side),
                          target_exit(seg, day, tf, tgt, side))  # fmt: skip
            out.append(intent(side, i, Fill.MARKET, math.nan, ex))
            break
    return out


def _first_break(seg: Seg, day: Day, hi: float, lo: float) -> tuple[int, int]:
    """First five-minute close beyond the IB after 09:20: (side, bar) or (0, -1)."""
    for b in _after_ib(seg, day).tolist():
        c = float(seg.bc[b])
        if c > hi + EPS:
            return 1, b
        if c < lo - EPS:
            return -1, b
    return 0, NONE


def w28(ctx: OrderContext) -> list[Intent]:
    """W28 narrow IB: follow the first close beyond the IB; exit on a close back inside."""
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        cls, hi, lo = _ib_class(seg, day)
        if cls != -1:
            continue
        side, b = _first_break(seg, day, hi, lo)
        if not side:
            continue
        i = int(seg.blast[b])
        inside = seg.bc <= hi + EPS if side > 0 else seg.bc >= lo - EPS
        out.append(intent(side, i, Fill.MARKET, math.nan,
                          close_exit(seg, day, fill_ns(seg, i, Fill.MARKET), inside)))  # fmt: skip
    return out


def w29(ctx: OrderContext) -> list[Intent]:
    """W29 neutral day: once both IB sides have traded, fade the next bar making a new RTH extreme
    beyond the IB at its close; stop one tick beyond that extreme; target the IB midpoint.
    """  # noqa: D205
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        rng = ib(seg, day)
        if rng is None:
            continue
        hi, lo = rng
        top = float(seg.bh[day.b[seg.btod[day.b] <= IB_END]].max(initial=-math.inf))
        bot = float(seg.bl[day.b[seg.btod[day.b] <= IB_END]].min(initial=math.inf))
        up = dn = False
        for b in _after_ib(seg, day).tolist():
            h, low = float(seg.bh[b]), float(seg.bl[b])
            if up and dn:
                short = h > top + EPS and h > hi + EPS
                long_ = low < bot - EPS and low < lo - EPS
                if short != long_:
                    side = 1 if long_ else -1
                    i = int(seg.blast[b])
                    tf = fill_ns(seg, i, Fill.MARKET)
                    stop_lvl = low - seg.tick if side > 0 else h + seg.tick
                    ex = earliest(seg, stop_exit(seg, day, tf, stop_lvl, side),
                                  target_exit(seg, day, tf, (hi + lo) / 2.0, side))  # fmt: skip
                    out.append(intent(side, i, Fill.MARKET, math.nan, ex))
                    break
            up |= h > hi + EPS
            dn |= low < lo - EPS
            top, bot = max(top, h), min(bot, low)
    return out


def w30(ctx: OrderContext) -> list[Intent]:
    """W30: first close beyond the IB; stop at the IB midpoint; target one IB width beyond."""
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        rng = ib(seg, day)
        if rng is None:
            continue
        hi, lo = rng
        side, b = _first_break(seg, day, hi, lo)
        if not side:
            continue
        i = int(seg.blast[b])
        tf = fill_ns(seg, i, Fill.MARKET)
        tgt = hi + (hi - lo) if side > 0 else lo - (hi - lo)
        ex = earliest(seg, stop_exit(seg, day, tf, (hi + lo) / 2.0, side),
                      target_exit(seg, day, tf, tgt, side))  # fmt: skip
        out.append(intent(side, i, Fill.MARKET, math.nan, ex))
    return out


def naked_poc(seg: Seg, yday: Day, today: Day) -> float:
    """Yesterday's RTH POC if no minute traded it after yesterday's RTH and before 08:20 today."""
    mm = rth_minutes(seg, yday)
    if not len(mm) or not len(today.m):
        return math.nan
    p = poc(seg.ml[mm], seg.mh[mm], seg.mv[mm], seg.tick)
    if not math.isfinite(p):
        return math.nan
    after_y = yday.ms[yday.ms > mm[-1]]  # minutes after yesterday's last RTH minute
    pre = today.ms[today.ms < today.m[0]]
    chk = np.concatenate([after_y, pre])
    if ((seg.ml[chk] <= p + EPS) & (seg.mh[chk] >= p - EPS)).any():
        return math.nan
    return p


def w31(ctx: OrderContext) -> list[Intent]:
    """W31 naked POC, first RTH touch: trade the reaction if the bar closes back on its side.

    Approach side = the previous five-minute close vs the POC; a close back on that side buys (from
    above) or sells (from below); a close through: no trade. Stop at the entry bar's far side;
    target today's session VWAP (a touch); flat 14:55.
    """
    seg = view(ctx)
    by_date = {d.date: d for d in seg.days}
    out: list[Intent] = []
    for day in seg.days:
        rows = prior_same_contract(seg, day, 1)
        if rows is None or rows.index[-1] not in by_date:
            continue
        p = naked_poc(seg, by_date[rows.index[-1]], day)
        if not math.isfinite(p):
            continue
        for b in day.b.tolist():
            if not (seg.bl[b] <= p + EPS and seg.bh[b] >= p - EPS):
                continue
            prev_c = float(seg.bc[b - 1]) if b > 0 else math.nan
            c = float(seg.bc[b])
            side = 0
            if prev_c > p + EPS and c > p + EPS:
                side = 1
            elif prev_c < p - EPS and c < p - EPS:
                side = -1
            if side:
                i = int(seg.blast[b])
                tf = fill_ns(seg, i, Fill.MARKET)
                stop_lvl = float(seg.bl[b]) if side > 0 else float(seg.bh[b])
                ex = earliest(seg, stop_exit(seg, day, tf, stop_lvl, side),
                              target_exit(seg, day, tf, seg.vw_m, side))  # fmt: skip
                out.append(intent(side, i, Fill.MARKET, math.nan, ex))
            break
    return out


RULE_FNS = {
    "W23": w23,
    "W24": w24,
    "W25": w25,
    "W26": w26,
    "W27": w27,
    "W28": w28,
    "W29": w29,
    "W30": w30,
    "W31": w31,
}
