"""Crabel opening-range family W01-W11 (``research/lit/technical_analysis/grok/wave2.md`` 1).

Opening range (OR) = the 08:20-08:25 five-minute bar. Stretch = mean over the previous ten RTH
sessions of min(high - open, open - low). Setups on the previous RTH sessions (NR4, NR7, inside
day, 2BNR, hooks) are known after their 15:00 close; the trade is the next session's ORB.
"""

import math

import numpy as np
import pandas as pd

from ustalpha.ta.families_c._base import (
    EPS,
    OR5_END,
    Day,
    Seg,
    bar_at,
    earliest,
    fill_ns,
    intent,
    rth_open,
    stop_exit,
    time_exit,
    two_stops,
    view,
)
from ustalpha.ta.orders import MIN_NS, Fill, Intent, OrderContext

W02_K = 0.80
W10_HOURS = 3
W11_LO, W11_STOP = 0.375, 0.625
W11_MAX = 2
TWO_BAR_N = 20


# --- setups (pure functions on arrays of earlier sessions, oldest first) ----------------------


def is_nr(ranges: np.ndarray, n: int) -> bool:
    """NR-n: the last range is strictly narrower than each of the ``n - 1`` before it."""
    if len(ranges) < n or not np.isfinite(ranges[-n:]).all():
        return False
    return bool((ranges[-1] < ranges[-n:-1]).all())


def is_inside(h_prev: float, l_prev: float, h: float, low: float) -> bool:
    """Inside day: high strictly below the prior high and low strictly above the prior low."""
    return h < h_prev and low > l_prev


def is_bear_hook(prev: pd.Series, cur: pd.Series) -> bool:
    """Open below the prior low, close above the prior close, range narrower than the prior."""
    return bool(cur["o"] < prev["l"] and cur["c"] > prev["c"]
                and cur["h"] - cur["l"] < prev["h"] - prev["l"])  # fmt: skip


def is_bull_hook(prev: pd.Series, cur: pd.Series) -> bool:
    """Open above the prior high, close below the prior close, range narrower than the prior."""
    return bool(cur["o"] > prev["h"] and cur["c"] < prev["c"]
                and cur["h"] - cur["l"] < prev["h"] - prev["l"])  # fmt: skip


def is_two_bar_nr(two: np.ndarray) -> bool:
    """2BNR: the last valid two-session range is strictly the narrowest of the last 20 valid ones.

    ``two`` holds two-session ranges ending at each session (NaN where the pair spans a roll); the
    last one must be valid.
    """
    if not len(two) or not np.isfinite(two[-1]):
        return False
    v = two[np.isfinite(two)]
    if len(v) < TWO_BAR_N:
        return False
    return bool((v[-1] < v[-TWO_BAR_N:-1]).all())


def stretch(o: np.ndarray, h: np.ndarray, low: np.ndarray) -> float:
    """Crabel's Stretch: mean of min(high - open, open - low)."""
    return float(np.mean(np.minimum(h - o, o - low)))


# --- the ORB itself ---------------------------------------------------------------------------


def _or(seg: Seg, day: Day) -> tuple[float, float] | None:
    b = bar_at(seg, day, OR5_END)
    if b < 0:
        return None
    return float(seg.bh[b]), float(seg.bl[b])


def orb(seg: Seg, day: Day, *, sides: tuple[int, ...] = (1, -1)) -> Intent | None:
    """W01 on one session: stops one Stretch beyond the OR; first fill wins, the other protects.

    With one side only (hooks, W08/W09) the trade is cancelled if the other Stretch prints first.
    """
    s = float(seg.root["stretch10"].iloc[day.p]) if day.p >= 0 else math.nan
    rng = _or(seg, day)
    if rng is None or not math.isfinite(s):
        return None
    hi, lo = rng
    buy, sell = hi + s, lo - s
    idx = day.m[seg.mtod[day.m] >= OR5_END]
    first = two_stops(seg, idx, buy, sell)
    if first is None or first[0] not in sides:
        return None
    side, i = first
    lvl = buy if side > 0 else sell
    ex = stop_exit(seg, day, fill_ns(seg, i, Fill.STOP), sell if side > 0 else buy, side)
    return intent(side, i, Fill.STOP, lvl, ex)


def _yesterday(seg: Seg, day: Day, n: int) -> pd.DataFrame | None:
    """The previous ``n`` root RTH sessions (any contract), oldest first."""
    if day.p < n:
        return None
    return seg.root.iloc[day.p - n : day.p]


def _same_contract(rows: pd.DataFrame) -> bool:
    c = rows["contract"].to_numpy()
    return bool((c == c[0]).all())


def _run(ctx: OrderContext, setup: str) -> list[Intent]:
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        if day.p < 0 or not _setup(seg, day, setup):
            continue
        sides = (-1,) if setup == "bear_hook" else (1,) if setup == "bull_hook" else (1, -1)
        x = orb(seg, day, sides=sides)
        if x is not None:
            out.append(x)
    return out


def _setup(seg: Seg, day: Day, setup: str) -> bool:  # noqa: PLR0911 (one return per setup)
    match setup:
        case "all":
            return True
        case "nr4" | "nr7":
            n = 4 if setup == "nr4" else 7
            rows = _yesterday(seg, day, n)
            return rows is not None and is_nr(rows["rng"].to_numpy(dtype=float), n)
        case "inside" | "inside_nr4":
            rows = _yesterday(seg, day, 4)
            if rows is None or not _same_contract(rows.iloc[-2:]):
                return False
            p, c = rows.iloc[-2], rows.iloc[-1]
            ok = is_inside(float(p["h"]), float(p["l"]), float(c["h"]), float(c["l"]))
            return ok and (setup == "inside" or is_nr(rows["rng"].to_numpy(dtype=float), 4))
        case "two_bar":
            two = seg.root["two"].to_numpy(dtype=float)[: day.p]
            return is_two_bar_nr(two)
        case "bear_hook" | "bull_hook":
            rows = _yesterday(seg, day, 2)
            if rows is None or not _same_contract(rows):
                return False
            p, c = rows.iloc[0], rows.iloc[1]
            return is_bear_hook(p, c) if setup == "bear_hook" else is_bull_hook(p, c)
    msg = f"unknown setup {setup}"
    raise ValueError(msg)


def w01(ctx: OrderContext) -> list[Intent]:
    """W01: Stretch beyond the 08:20-08:25 range, every session; exit 14:55 or the other stop."""
    return _run(ctx, "all")


def w03(ctx: OrderContext) -> list[Intent]:
    """W03: W01 after an NR4 session."""
    return _run(ctx, "nr4")


def w04(ctx: OrderContext) -> list[Intent]:
    """W04: W01 after an NR7 session."""
    return _run(ctx, "nr7")


def w05(ctx: OrderContext) -> list[Intent]:
    """W05: W01 after an inside day."""
    return _run(ctx, "inside")


def w06(ctx: OrderContext) -> list[Intent]:
    """W06: W01 after an inside day that is also an NR4."""
    return _run(ctx, "inside_nr4")


def w07(ctx: OrderContext) -> list[Intent]:
    """W07: W01 after a two-session narrow range (2BNR of 20)."""
    return _run(ctx, "two_bar")


def w08(ctx: OrderContext) -> list[Intent]:
    """W08: after a bear hook, only W01's sell stop (cancelled if the buy Stretch prints first)."""
    return _run(ctx, "bear_hook")


def w09(ctx: OrderContext) -> list[Intent]:
    """W09: after a bull hook, only W01's buy stop (cancelled if the sell Stretch prints first)."""
    return _run(ctx, "bull_hook")


def w02(ctx: OrderContext) -> list[Intent]:
    """W02 (adapted): stops at the RTH open +/- 0.80 x ten-day average range, no stop, 14:55."""
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        if day.p < 0 or not len(day.m):
            continue
        dar = float(seg.root["dar10"].iloc[day.p])
        o = rth_open(seg, day)
        if not math.isfinite(dar):
            continue
        first = two_stops(seg, day.m, o + W02_K * dar, o - W02_K * dar)
        if first is None:
            continue
        side, i = first
        out.append(intent(side, i, Fill.STOP, o + side * W02_K * dar, None))
    return out


def w10(ctx: OrderContext) -> list[Intent]:
    """W10: the open is one extreme of the 08:20-08:25 bar and its range >= Stretch.

    Buy at the bar's close if its open is within one tick of its low (sell if of its high); exit
    three hours after the fill, at the opposite Stretch stop, or 14:55.
    """
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        b = bar_at(seg, day, OR5_END)
        if b < 0 or day.p < 0:
            continue
        s = float(seg.root["stretch10"].iloc[day.p])
        o, h, lo = float(seg.bo[b]), float(seg.bh[b]), float(seg.bl[b])
        if not math.isfinite(s) or h - lo < s - EPS:
            continue
        at_low = o - lo <= seg.tick + EPS
        at_high = h - o <= seg.tick + EPS
        if at_low == at_high:
            continue
        side = 1 if at_low else -1
        i = int(seg.blast[b])
        t = fill_ns(seg, i, Fill.MARKET)
        stop_lvl = lo - s if side > 0 else h + s
        ex = earliest(seg, stop_exit(seg, day, t, stop_lvl, side),
                      time_exit(seg, day, t + W10_HOURS * 60 * MIN_NS))  # fmt: skip
        out.append(intent(side, i, Fill.MARKET, math.nan, ex))
    return out


def _w11_day(seg: Seg, day: Day) -> list[Intent]:
    """Re-entries on 3/8-1/2 retracements of the range since a W01 breakout (up to two)."""
    if day.p < 0:
        return []
    s = float(seg.root["stretch10"].iloc[day.p])
    rng = _or(seg, day)
    if rng is None or not math.isfinite(s):
        return []
    buy, sell = rng[0] + s, rng[1] - s
    idx = day.m[seg.mtod[day.m] >= OR5_END]
    first = two_stops(seg, idx, buy, sell)
    if first is None:
        return []
    side, i_b = first
    base = buy if side > 0 else sell
    # signed prices: the breakout direction is up (side -1 works on negated prices)
    ext = seg.mh if side > 0 else -seg.ml
    adv = seg.ml if side > 0 else -seg.mh
    b0 = side * base
    out: list[Intent] = []
    best = float(ext[i_b])
    last_entry_ext = -math.inf
    touched = breached = False
    busy_until = -1
    bar_end = set(seg.blast[day.b].tolist())
    for j in day.m[day.m > i_b].tolist():
        r_prev = best - b0
        if r_prev > 0 and j > busy_until:
            touched |= bool(adv[j] <= best - W11_LO * r_prev + EPS)
            breached |= bool(adv[j] <= best - W11_STOP * r_prev + EPS)
        best = max(best, float(ext[j]))
        if j not in bar_end:
            continue
        ready = j > busy_until and len(out) < W11_MAX and best > last_entry_ext
        if ready and touched and not breached:
            r = best - b0
            stop_lvl = side * (best - W11_STOP * r - seg.tick)
            t = fill_ns(seg, j, Fill.MARKET)
            ex = stop_exit(seg, day, t, stop_lvl, side)
            out.append(intent(side, j, Fill.MARKET, math.nan, ex))
            last_entry_ext = best
            if ex is None:
                break
            busy_until = ex.i
        touched = breached = False
    return out


def w11(ctx: OrderContext) -> list[Intent]:
    """W11: after a W01 breakout, buy a 3/8 to 1/2 retracement of the range since the breakout.

    Decided at a five-minute close whose bar reached the 3/8 level but not the 5/8 level; stop one
    tick beyond the 5/8 retracement; at most two entries, the second only after a new extreme.
    """
    seg = view(ctx)
    out: list[Intent] = []
    for day in seg.days:
        out.extend(_w11_day(seg, day))
    return out


RULE_FNS = {
    "W01": w01,
    "W02": w02,
    "W03": w03,
    "W04": w04,
    "W05": w05,
    "W06": w06,
    "W07": w07,
    "W08": w08,
    "W09": w09,
    "W10": w10,
    "W11": w11,
}
