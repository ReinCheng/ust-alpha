"""Larry Williams W18-W20 and Taylor W21-W22 (``wave2.md`` sections 3 and 4).

All on RTH session bars of the current contract; entries by stop orders on one-minute bars from
08:20; flat 14:55 (W21 and W22 are the same-day "adapted" forms).
"""

import numpy as np

from ustalpha.ta.families_c._base import (
    Day,
    Seg,
    beyond,
    fill_ns,
    hit,
    intent,
    prior_same_contract,
    rth_open,
    session_extreme,
    stop_exit,
    two_stops,
    view,
)
from ustalpha.ta.orders import Fill, Intent, OrderContext

VOL_K = 0.5
TAYLOR_MAX_RUN = 3


def _stop_trade(seg: Seg, day: Day, *, side: int, lvl: float, i: int, stop_lvl: float) -> Intent:
    return intent(side, i, Fill.STOP, lvl,
                  stop_exit(seg, day, fill_ns(seg, i, Fill.STOP), stop_lvl, side))  # fmt: skip


def oops_side(o: float, prev_h: float, prev_l: float) -> int:
    """Oops: +1 if the open is below the prior low, -1 if above the prior high, else 0."""
    return 1 if o < prev_l else -1 if o > prev_h else 0


def w18(ctx: OrderContext) -> list[Intent]:
    """W18 Oops: open beyond yesterday's range, stop back at yesterday's extreme.

    Stop one tick beyond the RTH extreme against the position at the fill; flat 14:55.
    """
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        rows = prior_same_contract(seg, day, 1)
        if rows is None or not len(day.m):
            continue
        y = rows.iloc[-1]
        side = oops_side(rth_open(seg, day), float(y["h"]), float(y["l"]))
        if not side:
            continue
        lvl = float(y["l"]) if side > 0 else float(y["h"])
        i = hit(seg, day.m, lvl, side)
        if i >= 0:
            stop_lvl = session_extreme(seg, day, i, side) - side * seg.tick
            out.append(_stop_trade(seg, day, side=side, lvl=lvl, i=i, stop_lvl=stop_lvl))
    return out


def w19(ctx: OrderContext) -> list[Intent]:
    """W19 volatility breakout: stops at the open +/- 0.5 x yesterday's RTH range.

    First fill wins, the other stop is protective; flat 14:55.
    """
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        if day.p < 1 or not len(day.m):
            continue
        r = float(seg.root["rng"].iloc[day.p - 1])
        o = rth_open(seg, day)
        buy, sell = o + VOL_K * r, o - VOL_K * r
        first = two_stops(seg, day.m, buy, sell)
        if first is None:
            continue
        side, i = first
        out.append(_stop_trade(seg, day, side=side, lvl=buy if side > 0 else sell, i=i, stop_lvl=
                               sell if side > 0 else buy))  # fmt: skip
    return out


def smash_side(prev_h: float, prev_l: float, c: float) -> int:
    """Smash day: +1 (long setup) if the close is below the prior low, -1 if above the high."""
    return 1 if c < prev_l else -1 if c > prev_h else 0


def w20(ctx: OrderContext) -> list[Intent]:
    """W20 smash day: next session, stop at the smash bar's far extreme; stop one tick beyond."""
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        rows = prior_same_contract(seg, day, 2)
        if rows is None:
            continue
        p, y = rows.iloc[0], rows.iloc[1]
        side = smash_side(float(p["h"]), float(p["l"]), float(y["c"]))
        if not side:
            continue
        lvl = float(y["h"]) if side > 0 else float(y["l"])
        stop_lvl = (float(y["l"]) if side > 0 else float(y["h"])) - side * seg.tick
        i = hit(seg, day.m, lvl, side)
        if i >= 0:
            out.append(_stop_trade(seg, day, side=side, lvl=lvl, i=i, stop_lvl=stop_lvl))
    return out


def down_run(o: np.ndarray, c: np.ndarray) -> int:
    """Length of the run of sessions with close < open ending at the last element."""
    n = 0
    for oo, cc in zip(o[::-1], c[::-1], strict=True):
        if not cc < oo:
            break
        n += 1
    return n


def is_buy_day(seg: Seg, p: int) -> bool:
    """Taylor buy day: the root session at ``p`` follows a run of 1-3 down sessions (C < O)."""
    if p < TAYLOR_MAX_RUN + 1:
        return False
    rows = seg.root.iloc[p - TAYLOR_MAX_RUN - 1 : p]
    n = down_run(rows["o"].to_numpy(dtype=float), rows["c"].to_numpy(dtype=float))
    return 1 <= n <= TAYLOR_MAX_RUN


def _reclaim(seg: Seg, day: Day, lvl: float, side: int) -> Intent | None:
    """Trades beyond ``lvl`` against ``side``, then a stop back through ``lvl``."""
    i0 = beyond(seg, day.m, lvl, -side)
    if i0 < 0:
        return None
    i = hit(seg, day.m[day.m > i0], lvl, side)
    if i < 0:
        return None
    stop_lvl = session_extreme(seg, day, i, side) - side * seg.tick
    return _stop_trade(seg, day, side=side, lvl=lvl, i=i, stop_lvl=stop_lvl)


def w21(ctx: OrderContext) -> list[Intent]:
    """W21 Taylor buy day (adapted): below yesterday's low and back above it; flat 14:55."""
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        rows = prior_same_contract(seg, day, 1)
        if rows is None or not is_buy_day(seg, day.p):
            continue
        x = _reclaim(seg, day, float(rows["l"].iloc[-1]), 1)
        if x is not None:
            out.append(x)
    return out


def w22(ctx: OrderContext) -> list[Intent]:
    """W22 Taylor sell-short day, two sessions after a buy day: above the prior high, back under."""
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        rows = prior_same_contract(seg, day, 1)
        if rows is None or day.p < 2 or not is_buy_day(seg, day.p - 2):
            continue
        x = _reclaim(seg, day, float(rows["h"].iloc[-1]), -1)
        if x is not None:
            out.append(x)
    return out


RULE_FNS = {"W18": w18, "W19": w19, "W20": w20, "W21": w21, "W22": w22}
