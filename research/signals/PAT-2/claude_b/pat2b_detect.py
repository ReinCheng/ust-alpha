# ruff: noqa: PLR0911, PLR0912, PLR0915, PLR0917
# (pattern rules are long explicit condition lists; splitting them would hide the catalogue text)
"""PAT-2 screener B: causal ATR-zigzag pivots and the CP01-CP24 detectors (default parameters).

Every detector works on a ``View`` of the bars: the original prices (sign +1) or the mirror image
(sign -1: high = -low, low = -high, close = -close). A bearish pattern coded once in the view is
its bullish mirror on the mirrored view, so CP02 = CP01 mirrored, CP04 = CP03 mirrored, and so on.
Confirmations are returned in original prices and directions.

Causality: a pivot is used only at or after its ``t_known`` bar; tolerances use ATR through the bar
before the decision; a confirmation at bar t uses closes up to t; pattern state never crosses a
contract segment (roll). Rulings that the catalogue leaves open are listed in REPORT.md.
"""

import itertools
import math
from dataclasses import dataclass, field
from typing import Final

import numpy as np
import numpy.typing as npt
from pat2b_data import F64, GRID, I64, RTH_HI, RTH_LO, Bars, Minutes, Sessions

K_ZZ: Final = 2.0
TAU_TOUCH: Final = 0.25
WHITE: Final = 0.6
POKES: Final = 1
VOL_MIN: Final = 1.5
RISK_CAP: Final = 3.0
NAN: Final = math.nan
PARENTS: Final = (
    "CP01",
    "CP02",
    "CP03",
    "CP04",
    "CP05",
    "CP06",
    "CP07",
    "CP08",
    "CP09",
    "CP10",
    "CP13",
    "CP14",
    "CP15",
)
PATTERNS: Final = tuple(f"CP{i:02d}" for i in range(1, 25))

type Line = tuple[float, float, float]  # (t0, p0, slope): value p0 + slope * (t - t0)


@dataclass(frozen=True, slots=True, kw_only=True)
class Conf:
    """One confirmed pattern (original prices). ``d`` is the H1 (follow) direction."""

    pattern: str
    t: int  # confirmation bar
    d: int
    stop: float  # structural stop price (NaN: no structural stop, no trade)
    target: float  # target price (NaN: none)
    hold: int  # time stop in bars after t
    ht: float
    first: int  # first bar of the pattern
    vol_ok: bool
    level: float  # breakout level at t
    opp: Line | None = None  # opposite side of the pattern (CP24)
    piv: tuple[tuple[int, float], ...] = ()
    lines: tuple[tuple[float, float, float, int, int], ...] = ()  # (t0, p0, slope, from, to)


@dataclass(frozen=True, slots=True, kw_only=True)
class View:
    """Bars and pivots in one orientation (sign +1 original, -1 mirrored)."""

    sign: int
    hi: F64
    lo: F64
    cl: F64
    atr: F64  # ATR(14) through t-1
    rvol: F64
    seg: I64
    tick: F64  # per bar
    seg_start: I64  # per bar: first bar of its segment
    seg_end: I64  # per bar: last bar of its segment
    pp: F64  # pivot price
    pt: I64  # pivot bar (extreme printed)
    pk: I64  # bar on which the pivot is known
    py: I64  # +1 high, -1 low
    leg: I64  # per bar after processing it: +1 up leg, -1 down leg, 0 none
    ext: F64  # running extreme of the leg
    exti: I64
    lastp: I64  # last pivot known at or before the bar (-1 none)


@dataclass(slots=True, kw_only=True)
class Side:
    """One breakout direction of a pending pattern (view coordinates)."""

    d: int
    b: Line
    stop: float
    tgt_ht: float = NAN  # measured move from the breakout level
    tgt_fixed: float = NAN
    clamp: float = NAN
    kind: int = 0  # +1 level = max(line, clamp); -1 min
    vol: bool = False
    opp: Line | None = None


@dataclass(slots=True, kw_only=True)
class Pending:
    """A detected (not yet confirmed) pattern."""

    first: int
    sides: list[Side]
    ht: float
    inv_hi: float = math.inf
    inv_lo: float = -math.inf
    apex: float = math.inf
    piv: list[int] = field(default_factory=list)
    lines: list[Line] = field(default_factory=list)


# ---------------------------------------------------------------------------------------------
# Pivots
# ---------------------------------------------------------------------------------------------


def zigzag(
    hi: F64, lo: F64, atr: F64, seg: I64, k: float = K_ZZ
) -> tuple[F64, I64, I64, I64, I64, F64, I64, I64]:
    """ATR zigzag (catalogue G1): pivots with print and known bars, and the per-bar leg state.

    A swing high is confirmed on the first bar whose low is ``k`` x ATR(t-1) below the running
    high of the up leg; a bar that makes a new extreme never confirms the previous one. State
    restarts at every segment.

    Returns:
        pivot price, pivot bar, known bar, type (+1/-1), and per bar: leg, running extreme, its
        bar and the index of the last known pivot.
    """
    n = len(hi)
    pp: list[float] = []
    pt: list[int] = []
    pk: list[int] = []
    py: list[int] = []
    leg = np.zeros(n, dtype=np.int64)
    ext = np.full(n, NAN)
    exti = np.full(n, -1, dtype=np.int64)
    lastp = np.full(n, -1, dtype=np.int64)
    state = 0
    hv = lv = NAN
    hi_i = lo_i = 0
    cur = -1
    for t in range(n):
        if seg[t] != cur:
            cur = int(seg[t])
            state, hv, hi_i, lv, lo_i = 0, hi[t], t, lo[t], t
            lastp[t] = len(pp) - 1
            continue
        a = atr[t]
        ok = math.isfinite(a)
        if state == 0:
            if hi[t] > hv:
                hv, hi_i = hi[t], t
            if lo[t] < lv:
                lv, lo_i = lo[t], t
            if ok:
                if hi_i < t and lo[t] <= hv - k * a:
                    pp.append(hv), pt.append(hi_i), pk.append(t), py.append(1)
                    w = lo[hi_i + 1 : t + 1]
                    lo_i = hi_i + 1 + int(np.argmin(w))
                    lv = lo[lo_i]
                    state = -1
                elif lo_i < t and hi[t] >= lv + k * a:
                    pp.append(lv), pt.append(lo_i), pk.append(t), py.append(-1)
                    w = hi[lo_i + 1 : t + 1]
                    hi_i = lo_i + 1 + int(np.argmax(w))
                    hv = hi[hi_i]
                    state = 1
        elif state == 1:
            if hi[t] > hv:
                hv, hi_i = hi[t], t
            elif ok and lo[t] <= hv - k * a:
                pp.append(hv), pt.append(hi_i), pk.append(t), py.append(1)
                w = lo[hi_i + 1 : t + 1]
                lo_i = hi_i + 1 + int(np.argmin(w))
                lv = lo[lo_i]
                state = -1
        elif lo[t] < lv:
            lv, lo_i = lo[t], t
        elif ok and hi[t] >= lv + k * a:
            pp.append(lv), pt.append(lo_i), pk.append(t), py.append(-1)
            w = hi[lo_i + 1 : t + 1]
            hi_i = lo_i + 1 + int(np.argmax(w))
            hv = hi[hi_i]
            state = 1
        leg[t] = state
        if state == 1:
            ext[t], exti[t] = hv, hi_i
        elif state == -1:
            ext[t], exti[t] = lv, lo_i
        lastp[t] = len(pp) - 1
    return (
        np.array(pp, dtype=float),
        np.array(pt, dtype=np.int64),
        np.array(pk, dtype=np.int64),
        np.array(py, dtype=np.int64),
        leg,
        ext,
        exti,
        lastp,
    )


def make_views(bars: Bars, sessions: Sessions) -> tuple[View, View]:
    """The original and the mirrored view (pivots computed once on original prices)."""
    seg = bars.seg
    starts = np.flatnonzero(np.r_[True, seg[1:] != seg[:-1]])
    ends = np.r_[starts[1:], len(seg)] - 1
    cnt = np.diff(np.r_[starts, len(seg)])
    seg_start = np.repeat(starts, cnt)
    seg_end = np.repeat(ends, cnt)
    tick = sessions.tick[bars.sess]
    pp, pt, pk, py, leg, ext, exti, lastp = zigzag(bars.hi, bars.lo, bars.atr_prev, seg)
    common = {
        "atr": bars.atr_prev,
        "rvol": bars.rvol,
        "seg": seg,
        "tick": tick,
        "seg_start": seg_start,
        "seg_end": seg_end,
        "pt": pt,
        "pk": pk,
        "exti": exti,
        "lastp": lastp,
    }
    orig = View(
        sign=1, hi=bars.hi, lo=bars.lo, cl=bars.cl, pp=pp, py=py, leg=leg, ext=ext, **common
    )
    mirr = View(
        sign=-1, hi=-bars.lo, lo=-bars.hi, cl=-bars.cl, pp=-pp, py=-py, leg=-leg, ext=-ext, **common
    )
    return orig, mirr


# ---------------------------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------------------------


def _line(t1: float, p1: float, t2: float, p2: float) -> Line:
    return (t1, p1, (p2 - p1) / (t2 - t1))


def _lv(ln: Line, t: float | npt.NDArray[np.int64]) -> npt.NDArray[np.float64] | float:
    return ln[1] + ln[2] * (np.asarray(t, dtype=float) - ln[0])


def _f(x: object) -> float:
    return float(np.asarray(x))


def _same_seg(v: View, i0: int, k: int) -> bool:
    return i0 >= 0 and v.seg[v.pt[i0]] == v.seg[v.pk[k]]


def _prior_extreme_low(v: View, t0: int, length: int) -> float:
    a = max(int(v.seg_start[t0]), t0 - length)
    if a >= t0:
        return NAN
    return float(v.lo[a:t0].min())


def _white_space(v: View, idx: list[int], up: Line, lw: Line) -> bool:
    for i, j in itertools.pairwise(idx):
        tj = float(v.pt[j])
        width = _f(_lv(up, tj)) - _f(_lv(lw, tj))
        if width <= 0 or abs(v.pp[j] - v.pp[i]) < WHITE * width:
            return False
    return True


def _pokes(v: View, t_a: int, t_b: int, up: Line, lw: Line) -> int:
    if t_b <= t_a:
        return 0
    ts = np.arange(t_a, t_b)
    c = v.cl[ts]
    return int(((c > _lv(up, ts)) | (c < _lv(lw, ts))).sum())


def _hline(p: float) -> Line:
    return (0.0, p, 0.0)


# ---------------------------------------------------------------------------------------------
# Pivot patterns (view orientation)
# ---------------------------------------------------------------------------------------------


def _hs_top(v: View, k: int, vol: bool) -> Pending | None:
    if k < 4 or v.py[k] != 1 or not _same_seg(v, k - 4, k):
        return None
    idx = list(range(k - 4, k + 1))
    ls, t1, hd, t2, rs = (float(v.pp[i]) for i in idx)
    tt = v.pt[idx].astype(float)
    a = v.atr[v.pk[k]]
    if not (hd > ls and hd > rs) or not a > 0:
        return None
    neck = _line(tt[1], t1, tt[3], t2)
    ht = hd - _f(_lv(neck, tt[2]))
    if ht < 3 * a:
        return None
    shm = (ls - _f(_lv(neck, tt[0])) + rs - _f(_lv(neck, tt[4]))) / 2
    if not 0.25 * ht <= shm <= 0.70 * ht:
        return None
    if abs(ls - rs) > 0.3 * ht or abs(t1 - t2) > 0.3 * ht:
        return None
    gaps = np.diff(tt)
    if np.any(gaps > 2.2 * gaps.mean()):
        return None
    length = int(tt[4] - tt[0])
    if not 10 <= length <= 63:
        return None
    pl = _prior_extreme_low(v, int(tt[0]), length)
    if not ls - pl >= ht:
        return None
    tk = float(v.tick[v.pk[k]])
    side = Side(d=-1, b=neck, clamp=t2, kind=1, stop=rs + tk, tgt_ht=ht, vol=vol, opp=_hline(hd))
    return Pending(first=int(tt[0]), sides=[side], ht=ht, inv_hi=hd, piv=idx, lines=[neck])


def _double_top(v: View, k: int) -> Pending | None:
    if k < 2 or v.py[k] != 1 or not _same_seg(v, k - 2, k):
        return None
    p1, val, p2 = (float(v.pp[i]) for i in (k - 2, k - 1, k))
    t0, t2 = int(v.pt[k - 2]), int(v.pt[k])
    a = v.atr[v.pk[k]]
    depth = min(p1, p2) - val
    if not a > 0 or depth < 3 * a or abs(p1 - p2) > 0.3 * depth:
        return None
    sep = t2 - t0
    if not 10 <= sep <= 63:
        return None
    if not p1 - _prior_extreme_low(v, t0, sep) >= depth:
        return None
    top = max(p1, p2)
    ht = top - val
    tk = float(v.tick[v.pk[k]])
    side = Side(d=-1, b=_hline(val), stop=top + tk, tgt_ht=ht, opp=_hline(top))
    return Pending(
        first=t0, sides=[side], ht=ht, inv_hi=top, piv=[k - 2, k - 1, k], lines=[_hline(val)]
    )


def _triple_top(v: View, k: int) -> Pending | None:
    if k < 4 or v.py[k] != 1 or not _same_seg(v, k - 4, k):
        return None
    idx = list(range(k - 4, k + 1))
    peaks = np.array([v.pp[k - 4], v.pp[k - 2], v.pp[k]], dtype=float)
    vmin = float(min(v.pp[k - 3], v.pp[k - 1]))
    a = v.atr[v.pk[k]]
    mean = float(peaks.mean())
    depth = mean - vmin
    if not a > 0 or depth < 3 * a:
        return None
    if np.any(np.abs(peaks - mean) > 0.3 * depth) or peaks[1] - max(peaks[0], peaks[2]) > (
        0.3 * depth
    ):
        return None
    t0 = int(v.pt[k - 4])
    length = int(v.pt[k]) - t0
    if not 10 <= length <= 63:
        return None
    if not peaks[0] - _prior_extreme_low(v, t0, length) >= depth:
        return None
    top = float(peaks.max())
    ht = top - vmin
    tk = float(v.tick[v.pk[k]])
    side = Side(d=-1, b=_hline(vmin), stop=top + tk, tgt_ht=ht, opp=_hline(top))
    return Pending(first=t0, sides=[side], ht=ht, inv_hi=top, piv=idx, lines=[_hline(vmin)])


def _split(v: View, idx: list[int]) -> tuple[list[int], list[int]]:
    hs = [i for i in idx if v.py[i] == 1]
    ls = [i for i in idx if v.py[i] == -1]
    return hs, ls


def _touch_all(v: View, ids: list[int], ln: Line, a: float) -> bool:
    return all(abs(v.pp[i] - _f(_lv(ln, float(v.pt[i])))) <= TAU_TOUCH * a for i in ids)


def _apex(up: Line, lw: Line) -> float:
    ds = up[2] - lw[2]
    if ds == 0:
        return math.inf
    # up(t) = lw(t): up_p0 + su (t - u0) = lw_p0 + sl (t - l0)
    return (lw[1] - lw[2] * lw[0] - up[1] + up[2] * up[0]) / ds


def _lines_common(
    v: View, k: int, idx: list[int], up: Line, lw: Line, lo_len: int, hi_len: int
) -> bool:
    t_first = int(v.pt[idx[0]])
    length = int(v.pt[idx[-1]]) - t_first
    if not lo_len <= length <= hi_len:
        return False
    if not _white_space(v, idx, up, lw):
        return False
    return _pokes(v, t_first, int(v.pk[k]), up, lw) <= POKES


def _asc_triangle(v: View, k: int) -> Pending | None:
    a = v.atr[v.pk[k]]
    if not a > 0:
        return None
    tk = float(v.tick[v.pk[k]])
    for n in range(9, 4, -1):
        if k - n + 1 < 0 or not _same_seg(v, k - n + 1, k):
            continue
        idx = list(range(k - n + 1, k + 1))
        hs, ls = _split(v, idx)
        if len(hs) < 2 or len(ls) < 2:
            continue
        r = float(v.pp[hs].max())
        if np.any(v.pp[hs] < r - TAU_TOUCH * a):
            continue
        lp = v.pp[ls]
        if np.any(np.diff(lp) <= 0):
            continue
        lw = _line(float(v.pt[ls[0]]), float(lp[0]), float(v.pt[ls[-1]]), float(lp[-1]))
        if lw[2] <= 0 or not _touch_all(v, ls, lw, a):
            continue
        up = _hline(r)
        if not _lines_common(v, k, idx, up, lw, 10, 63):
            continue
        ht = r - float(lp.min())
        sides = [
            Side(d=1, b=up, stop=float(lp[-1]) - tk, tgt_ht=ht, opp=lw),
            Side(d=-1, b=lw, stop=r + tk, tgt_ht=ht, opp=up),
        ]
        return Pending(
            first=int(v.pt[idx[0]]), sides=sides, ht=ht, apex=_apex(up, lw), piv=idx, lines=[up, lw]
        )
    return None


def _sym_triangle(v: View, k: int) -> Pending | None:
    a = v.atr[v.pk[k]]
    if not a > 0:
        return None
    tk = float(v.tick[v.pk[k]])
    for n in range(9, 4, -1):
        if k - n + 1 < 0 or not _same_seg(v, k - n + 1, k):
            continue
        idx = list(range(k - n + 1, k + 1))
        hs, ls = _split(v, idx)
        if len(hs) < 2 or len(ls) < 2:
            continue
        hp, lp = v.pp[hs], v.pp[ls]
        if np.any(np.diff(hp) >= 0) or np.any(np.diff(lp) <= 0):
            continue
        up = _line(float(v.pt[hs[0]]), float(hp[0]), float(v.pt[hs[-1]]), float(hp[-1]))
        lw = _line(float(v.pt[ls[0]]), float(lp[0]), float(v.pt[ls[-1]]), float(lp[-1]))
        if not (up[2] < 0 < lw[2]) or not _touch_all(v, hs, up, a) or not _touch_all(v, ls, lw, a):
            continue
        if not _lines_common(v, k, idx, up, lw, 15, 63):
            continue
        ht = float(hp[0] - lp[0])
        sides = [
            Side(d=1, b=up, stop=float(lp[-1]) - tk, tgt_ht=ht, opp=lw),
            Side(d=-1, b=lw, stop=float(hp[-1]) + tk, tgt_ht=ht, opp=up),
        ]
        return Pending(
            first=int(v.pt[idx[0]]), sides=sides, ht=ht, apex=_apex(up, lw), piv=idx, lines=[up, lw]
        )
    return None


def _rectangle(v: View, k: int) -> Pending | None:
    a = v.atr[v.pk[k]]
    if not a > 0:
        return None
    tk = float(v.tick[v.pk[k]])
    for n in range(9, 4, -1):
        if k - n + 1 < 0 or not _same_seg(v, k - n + 1, k):
            continue
        idx = list(range(k - n + 1, k + 1))
        hs, ls = _split(v, idx)
        if len(hs) < 2 or len(ls) < 2:
            continue
        hp, lp = v.pp[hs], v.pp[ls]
        mh, ml = float(hp.mean()), float(lp.mean())
        ht = mh - ml
        if ht < 3 * a or hp.min() <= lp.max():
            continue
        if np.any(np.abs(hp - mh) > 0.15 * ht) or np.any(np.abs(lp - ml) > 0.15 * ht):
            continue
        top, bot = float(hp.max()), float(lp.min())
        t_first = int(v.pt[idx[0]])
        length = int(v.pt[idx[-1]]) - t_first
        if not 15 <= length <= 126:
            continue
        if not _white_space(v, idx, _hline(mh), _hline(ml)):
            continue
        if _pokes(v, t_first, int(v.pk[k]), _hline(top), _hline(bot)) > POKES:
            continue
        mid = (mh + ml) / 2
        sides = [
            Side(d=1, b=_hline(top), stop=mid - tk, tgt_ht=ht, opp=_hline(bot)),
            Side(d=-1, b=_hline(bot), stop=mid + tk, tgt_ht=ht, opp=_hline(top)),
        ]
        return Pending(first=t_first, sides=sides, ht=ht, piv=idx, lines=[_hline(top), _hline(bot)])
    return None


def _rising_wedge(v: View, k: int) -> Pending | None:
    a = v.atr[v.pk[k]]
    if not a > 0:
        return None
    tk = float(v.tick[v.pk[k]])
    for n in range(9, 4, -1):
        if k - n + 1 < 0 or not _same_seg(v, k - n + 1, k):
            continue
        idx = list(range(k - n + 1, k + 1))
        hs, ls = _split(v, idx)
        if len(hs) < 2 or len(ls) < 2:
            continue
        hp, lp = v.pp[hs], v.pp[ls]
        up = _line(float(v.pt[hs[0]]), float(hp[0]), float(v.pt[hs[-1]]), float(hp[-1]))
        lw = _line(float(v.pt[ls[0]]), float(lp[0]), float(v.pt[ls[-1]]), float(lp[-1]))
        if not (lw[2] > up[2] > 0) or not _touch_all(v, hs, up, a) or not _touch_all(v, ls, lw, a):
            continue
        if not _lines_common(v, k, idx, up, lw, 15, 126):
            continue
        ht = float(hp.max() - lp.min())
        sides = [
            Side(d=-1, b=lw, stop=float(hp[-1]) + tk, tgt_fixed=float(lp.min()), opp=up),
            Side(d=1, b=up, stop=float(lp[-1]) - tk, tgt_ht=ht, opp=lw),
        ]
        return Pending(
            first=int(v.pt[idx[0]]), sides=sides, ht=ht, apex=_apex(up, lw), piv=idx, lines=[up, lw]
        )
    return None


def _broadening(v: View, k: int) -> Pending | None:
    a = v.atr[v.pk[k]]
    if not a > 0:
        return None
    tk = float(v.tick[v.pk[k]])
    for n in range(9, 4, -1):
        if k - n + 1 < 0 or not _same_seg(v, k - n + 1, k):
            continue
        idx = list(range(k - n + 1, k + 1))
        hs, ls = _split(v, idx)
        if len(hs) < 2 or len(ls) < 2:
            continue
        hp, lp = v.pp[hs], v.pp[ls]
        if np.any(np.diff(hp) <= 0) or np.any(np.diff(lp) >= 0):
            continue
        up = _line(float(v.pt[hs[0]]), float(hp[0]), float(v.pt[hs[-1]]), float(hp[-1]))
        lw = _line(float(v.pt[ls[0]]), float(lp[0]), float(v.pt[ls[-1]]), float(lp[-1]))
        if not _touch_all(v, hs, up, a) or not _touch_all(v, ls, lw, a):
            continue
        if not _lines_common(v, k, idx, up, lw, 10, 63):
            continue
        top, bot = float(hp.max()), float(lp.min())
        ht = top - bot
        sides = [
            Side(d=1, b=_hline(top), stop=float(lp[-1]) - tk, tgt_ht=ht, opp=_hline(bot)),
            Side(d=-1, b=_hline(bot), stop=float(hp[-1]) + tk, tgt_ht=ht, opp=_hline(top)),
        ]
        return Pending(first=int(v.pt[idx[0]]), sides=sides, ht=ht, piv=idx, lines=[up, lw])
    return None


def _channel_up(v: View, k: int) -> Pending | None:
    a = v.atr[v.pk[k]]
    if not a > 0:
        return None
    seg = v.seg[v.pk[k]]
    lows = [j for j in range(k, max(-1, k - 40), -1) if v.py[j] == -1 and v.seg[v.pk[j]] == seg]
    if len(lows) < 3:
        return None
    lb, la = lows[0], lows[1]
    if v.pp[lb] <= v.pp[la]:
        return None
    ln = _line(float(v.pt[la]), float(v.pp[la]), float(v.pt[lb]), float(v.pp[lb]))
    count, first = 2, la
    for j in lows[2:]:
        if abs(v.pp[j] - _f(_lv(ln, float(v.pt[j])))) <= TAU_TOUCH * a:
            count, first = count + 1, j
        else:
            break
    if count < 3:
        return None
    highs = [j for j in range(first + 1, k + 1) if v.py[j] == 1]
    if len(highs) < 2:
        return None
    hm = max(highs, key=lambda j: float(v.pp[j]))
    w = float(v.pp[hm]) - _f(_lv(ln, float(v.pt[hm])))
    if w <= 0:
        return None
    touches = sum(abs(v.pp[j] - _f(_lv(ln, float(v.pt[j]))) - w) <= TAU_TOUCH * a for j in highs)
    if touches < 2:
        return None
    t_first = int(v.pt[first])
    if not 15 <= int(v.pt[k]) - t_first <= 126:
        return None
    tk = float(v.tick[v.pk[k]])
    side = Side(d=-1, b=ln, stop=float(v.pp[highs[-1]]) + tk, tgt_ht=w)
    chan = (ln[0], ln[1] + w, ln[2])
    return Pending(
        first=t_first, sides=[side], ht=w, piv=list(range(first, k + 1)), lines=[ln, chan]
    )


def _swing_up_reversal(v: View, k: int) -> Pending | None:
    if k < 3 or not _same_seg(v, k - 3, k):
        return None
    idx = [k - 3, k - 2, k - 1, k]
    hs, ls = _split(v, idx)
    if len(hs) != 2 or len(ls) != 2:
        return None
    h0, h1 = float(v.pp[hs[0]]), float(v.pp[hs[1]])
    l0, l1 = float(v.pp[ls[0]]), float(v.pp[ls[1]])
    if not (h1 > h0 and l1 > l0):
        return None
    tk = float(v.tick[v.pk[k]])
    side = Side(d=-1, b=_hline(l1), stop=h1 + tk, tgt_ht=h1 - l1)
    return Pending(first=int(v.pt[k - 3]), sides=[side], ht=h1 - l1, piv=idx, lines=[_hline(l1)])


# ---------------------------------------------------------------------------------------------
# Scanning a pending pattern and building confirmations
# ---------------------------------------------------------------------------------------------


def _level(s: Side, ts: npt.NDArray[np.int64]) -> F64:
    lvl = np.asarray(_lv(s.b, ts), dtype=float)
    if s.kind == 1:
        lvl = np.maximum(lvl, s.clamp)
    elif s.kind == -1:
        lvl = np.minimum(lvl, s.clamp)
    return lvl


def _orig_line(ln: Line | None, sign: int) -> Line | None:
    return None if ln is None else (ln[0], sign * ln[1], sign * ln[2])


def _conf(v: View, pat: str, t: int, s: Side, pend: Pending, level: float, hold: int) -> Conf:
    sg = v.sign
    tgt = s.tgt_fixed if math.isnan(s.tgt_ht) else level + s.d * s.tgt_ht
    if not math.isnan(tgt) and s.d * (tgt - v.cl[t]) <= 0:
        tgt = NAN  # a structural target already passed: no target (ruling R10)
    vol_ok = (not s.vol) or bool(v.rvol[t] >= VOL_MIN)
    piv = tuple((int(v.pt[i]), sg * float(v.pp[i])) for i in pend.piv)
    t_to = t
    lines = tuple(
        (ln[0], sg * ln[1], sg * ln[2], max(pend.first, int(ln[0])), t_to) for ln in pend.lines
    )
    return Conf(
        pattern=pat,
        t=t,
        d=s.d * sg,
        stop=sg * s.stop,
        target=sg * tgt,
        hold=hold,
        ht=pend.ht,
        first=pend.first,
        vol_ok=vol_ok,
        level=sg * level,
        opp=_orig_line(s.opp, sg),
        piv=piv,
        lines=lines,
    )


def _hold(t: int, first: int) -> int:
    return int(min(78, max(6, t - first)))


def _scan(v: View, pat: str, pend: Pending, t_a: int, t_b: int) -> Conf | None:
    if t_b < t_a:
        return None
    ts = np.arange(t_a, t_b + 1)
    c = v.cl[ts]
    tick = v.tick[ts]
    hit_any = (c > pend.inv_hi) | (c < pend.inv_lo) | (ts >= pend.apex)
    levels = []
    for s in pend.sides:
        lvl = _level(s, ts)
        hit = c >= lvl + tick if s.d == 1 else c <= lvl - tick
        levels.append((s, lvl, hit))
        hit_any |= hit
    w = np.flatnonzero(hit_any)
    if not len(w):
        return None
    i = int(w[0])
    for s, lvl, hit in levels:
        if hit[i] and not (c[i] > pend.inv_hi or c[i] < pend.inv_lo or ts[i] >= pend.apex):
            t = int(ts[i])
            return _conf(v, pat, t, s, pend, float(lvl[i]), _hold(t, pend.first))
    return None


@dataclass(slots=True)
class Result:
    """Confirmations and detection counts of one bar series."""

    confs: list[Conf] = field(default_factory=list)
    detected: dict[str, int] = field(default_factory=lambda: dict.fromkeys(PATTERNS, 0))


def _pivot_patterns(v: View, res: Result) -> None:
    n = len(v.cl)
    npv = len(v.pp)
    if v.sign == 1:
        fns = [
            ("CP01", lambda k: _hs_top(v, k, False)),
            ("CP03", lambda k: _double_top(v, k)),
            ("CP05", lambda k: _triple_top(v, k)),
            ("CP07", lambda k: _asc_triangle(v, k)),
            ("CP09", lambda k: _sym_triangle(v, k)),
            ("CP10", lambda k: _rectangle(v, k)),
            ("CP13", lambda k: _rising_wedge(v, k)),
            ("CP15", lambda k: _broadening(v, k)),
            ("CP18", lambda k: _channel_up(v, k)),
            ("CP23", lambda k: _swing_up_reversal(v, k)),
        ]
    else:
        fns = [
            ("CP02", lambda k: _hs_top(v, k, True)),
            ("CP04", lambda k: _double_top(v, k)),
            ("CP06", lambda k: _triple_top(v, k)),
            ("CP08", lambda k: _asc_triangle(v, k)),
            ("CP14", lambda k: _rising_wedge(v, k)),
            ("CP18", lambda k: _channel_up(v, k)),
            ("CP23", lambda k: _swing_up_reversal(v, k)),
        ]
    for k in range(npv):
        tk = int(v.pk[k])
        nxt = int(v.pk[k + 1]) if k + 1 < npv else n
        end = min(nxt - 1, int(v.seg_end[tk]))
        for pat, fn in fns:
            pend = fn(k)
            if pend is None:
                continue
            res.detected[pat] += 1
            if pat == "CP23":
                hold = int(min(78, max(6, 2 * (v.pt[k] - v.pt[k - 1]))))
                c = _scan(v, pat, pend, tk, min(end, tk + int(max(3, (tk - pend.first) / 2))))
                if c is not None:
                    c = Conf(**{**_asdict(c), "hold": hold})
            else:
                e = max(3.0, (tk - pend.first) / 2)
                c = _scan(v, pat, pend, tk, min(end, tk + int(e)))
            if c is not None:
                res.confs.append(c)


def _asdict(c: Conf) -> dict[str, object]:
    return {f: getattr(c, f) for f in Conf.__dataclass_fields__}


# ---------------------------------------------------------------------------------------------
# CP16 cup with handle, CP17 rounding bottom / top
# ---------------------------------------------------------------------------------------------


def _quad(y: F64) -> tuple[float, float, float]:
    """Quadratic fit of y on 0..n-1: curvature, R^2 and vertex position."""
    s = np.arange(len(y), dtype=float)
    c2, c1, c0 = np.polyfit(s, y, 2)
    fit = c0 + c1 * s + c2 * s * s
    ss = float(((y - y.mean()) ** 2).sum())
    r2 = 1.0 - float(((y - fit) ** 2).sum()) / ss if ss > 0 else 0.0
    vert = -c1 / (2 * c2) if c2 != 0 else NAN
    return float(c2), r2, float(vert)


def _cups(v: View, res: Result) -> None:
    pat = "CP16"
    for k in range(2, len(v.pp)):
        if v.py[k] != 1 or not _same_seg(v, k - 2, k):
            continue
        rl, bt, rr = (float(v.pp[i]) for i in (k - 2, k - 1, k))
        t_rl, t_rr = int(v.pt[k - 2]), int(v.pt[k])
        tk = int(v.pk[k])
        a = v.atr[tk]
        depth = min(rl, rr) - bt
        if not a > 0 or depth < 3 * a or abs(rr - rl) > 0.3 * depth:
            continue
        lc = t_rr - t_rl
        if not 30 <= lc <= 126:
            continue
        adv = rl - _prior_extreme_low(v, t_rl, lc)
        if not depth <= 0.5 * adv:
            continue
        c2, r2, vert = _quad(v.cl[t_rl : t_rr + 1])
        if not (c2 > 0 and r2 >= 0.6 and 0.2 * lc <= vert <= 0.8 * lc):
            continue
        res.detected[pat] += 1
        thr = bt + 0.5 * depth
        last = min(int(v.seg_end[tk]), t_rr + 1 + int(lc / 4))
        tick = float(v.tick[tk])
        for t in range(max(tk, t_rr + 1), last + 1):
            h = t - t_rr - 1
            if h >= 1 and float(v.lo[t_rr + 1 : t].min()) < thr:
                break
            if v.cl[t] >= rr + tick:
                if h >= 3:
                    hl = float(v.lo[t_rr + 1 : t].min())
                    pend = Pending(
                        first=t_rl, sides=[], ht=rr - bt, piv=[k - 2, k - 1, k], lines=[_hline(rr)]
                    )
                    s = Side(d=1, b=_hline(rr), stop=hl - tick, tgt_ht=rr - bt, vol=True)
                    res.confs.append(_conf(v, pat, t, s, pend, rr, _hold(t, t_rl)))
                break


def _bowl_ok(v: View, t_l: int, t: int, lip: float) -> tuple[bool, float]:
    y = v.cl[t_l:t]
    n = len(y)
    c2, r2, vert = _quad(y)
    low_b = float(v.lo[t_l:t].min())
    height = lip - low_b
    if not (c2 > 0 and r2 >= 0.7 and (n - 1) / 3 <= vert <= 2 * (n - 1) / 3 and height > 0):
        return False, low_b
    frac = float((y <= low_b + 0.25 * height).mean())
    return frac >= 0.25, low_b


def _right_half_pivot(v: View, t_l: int, t: int, typ: int) -> float:
    mid = t_l + (t - 1 - t_l) / 2
    j = int(v.lastp[t])
    while j >= 0 and v.pt[j] >= mid:
        if v.py[j] == typ and v.pk[j] <= t:
            return float(v.pp[j])
        j -= 1
    return NAN


def _rounding(v: View, res: Result) -> None:
    pat = "CP17"
    two_way = v.sign == -1  # the mirrored view is the rounding top, traded both ways
    found: dict[tuple[int, int], tuple[int, Conf]] = {}
    for j in range(len(v.pp)):
        if v.py[j] != 1:
            continue
        t_l, lip = int(v.pt[j]), float(v.pp[j])
        t0 = int(v.pk[j]) + 1
        last = min(int(v.seg_end[v.pk[j]]), t_l + 127)
        if t0 > last:
            continue
        ts = np.arange(t0, last + 1)
        tick = v.tick[ts]
        up = np.flatnonzero(v.cl[ts] >= lip + tick)
        t_up = int(ts[up[0]]) if len(up) else last + 1
        cands: list[tuple[int, int]] = []
        if t_up <= last and t_up - 1 - t_l >= 30:
            cands.append((t_up, 1))
        if two_way:
            runmin = np.minimum.accumulate(v.lo[t_l:last])[t0 - 1 - t_l :]
            dn = np.flatnonzero((v.cl[ts] <= runmin - tick) & (ts - 1 - t_l >= 30) & (ts < t_up))
            cands.extend((int(ts[i]), -1) for i in dn)
        cands.sort()
        if cands:
            res.detected[pat] += 1
        for t, d in cands:
            ok, low_b = _bowl_ok(v, t_l, t, lip)
            if not ok:
                if d == 1:
                    break
                continue
            tk = float(v.tick[t])
            ht = lip - low_b
            if d == 1:
                stop_p = _right_half_pivot(v, t_l, t, -1)
                s = Side(d=1, b=_hline(lip), stop=stop_p - tk, tgt_ht=ht)
                lvl = lip
            else:
                stop_p = _right_half_pivot(v, t_l, t, 1)
                s = Side(d=-1, b=_hline(low_b), stop=stop_p + tk, tgt_ht=ht)
                lvl = low_b
            pend = Pending(first=t_l, sides=[], ht=ht, piv=[j], lines=[_hline(lvl)])
            c = _conf(v, pat, t, s, pend, lvl, _hold(t, t_l))
            key = (t, d)
            if key not in found or found[key][0] < t_l:
                found[key] = (t_l, c)
            break
    res.confs.extend(c for _, c in found.values())


# ---------------------------------------------------------------------------------------------
# CP11 flags and CP12 pennants
# ---------------------------------------------------------------------------------------------


def _ols(y: F64) -> tuple[float, float]:
    x = np.arange(len(y), dtype=float)
    xm = x.mean()
    sxx = float(((x - xm) ** 2).sum())
    slope = float(((x - xm) * (y - y.mean())).sum()) / sxx
    return slope, float(y.mean() - slope * xm)


def _flags(v: View, res: Result) -> None:
    n = len(v.cl)
    t = np.arange(1, n)
    lp = v.lastp[t - 1]
    legp = v.leg[t - 1]
    okp = lp >= 0
    lpc = np.where(okp, lp, 0)
    up = legp == 1
    t1 = np.where(up, v.exti[t - 1], v.pt[lpc])
    p1 = np.where(up, v.ext[t - 1], v.pp[lpc])
    j0 = np.where(up, lpc, lpc - 1)
    good = okp & (legp != 0) & (j0 >= 0) & np.where(up, v.py[lpc] == -1, v.py[lpc] == 1)
    j0c = np.where(good, j0, 0)
    t0 = v.pt[j0c]
    p0 = v.pp[j0c]
    nf = t - 1 - t1
    cand = (
        good
        & (nf >= 4)
        & (nf <= 15)
        & (t1 - t0 <= 15)
        & (p1 - p0 >= 4 * v.atr[t])
        & (v.seg[np.maximum(t0, 0)] == v.seg[t])
    )
    done: dict[str, set[tuple[int, int]]] = {"CP11": set(), "CP12": set()}
    seen: dict[str, set[tuple[int, int]]] = {"CP11": set(), "CP12": set()}
    for i in np.flatnonzero(cand):
        tt, a_t1, a_t0 = int(t[i]), int(t1[i]), int(t0[i])
        pole = float(p1[i] - p0[i])
        key = (a_t0, a_t1)
        fh = v.hi[a_t1 + 1 : tt]
        fl = v.lo[a_t1 + 1 : tt]
        fc = v.cl[a_t1 + 1 : tt]
        nfl = len(fh)
        flo = float(fl.min())
        if p1[i] - flo > 0.5 * pole or float(fh.max()) - flo > 0.5 * pole:
            continue
        sh, ih = _ols(fh)
        sl, il = _ols(fl)
        x = np.arange(nfl, dtype=float)
        pokes = int(((fc > ih + sh * x) | (fc < il + sl * x)).sum())
        if pokes > POKES:
            continue
        a = float(v.atr[tt])
        tick = float(v.tick[tt])
        upper_t = ih + sh * nfl
        shapes = {
            "CP11": (
                (abs(sh - sl) <= 0.3 * max(abs(sh), abs(sl)))
                or (abs(sh) <= 0.05 * a and abs(sl) <= 0.05 * a)
            )
            and (sh + sl) / 2 <= 0.05 * a,
            "CP12": sh < 0 < sl and _ols(fh - fl)[0] < 0,
        }
        for pat, ok in shapes.items():
            if not ok or key in done[pat]:
                continue
            if key not in seen[pat]:
                seen[pat].add(key)
                res.detected[pat] += 1
            if v.cl[tt] < flo:
                done[pat].add(key)
            elif v.cl[tt] >= upper_t + tick:
                done[pat].add(key)
                s = Side(d=1, b=(float(tt), upper_t, 0.0), stop=flo - tick, tgt_ht=pole, vol=True)
                pend = Pending(
                    first=a_t0,
                    sides=[],
                    ht=pole,
                    piv=[],
                    lines=[(float(a_t1 + 1), ih, sh), (float(a_t1 + 1), il, sl)],
                )
                c = _conf(v, pat, tt, s, pend, upper_t, _hold(tt, a_t0))
                pv = ((a_t0, v.sign * float(p0[i])), (a_t1, v.sign * float(p1[i])))
                res.confs.append(Conf(**{**_asdict(c), "piv": pv}))


# ---------------------------------------------------------------------------------------------
# CP19 gaps and CP20 islands
# ---------------------------------------------------------------------------------------------


def _last_pivot_price(v: View, t: int, typ: int) -> float:
    j = int(v.lastp[t])
    seg = v.seg[t]
    while j >= 0 and v.seg[v.pk[j]] == seg:
        if v.py[j] == typ:
            return float(v.pp[j])
        j -= 1
    return NAN


def _gaps(v: View, res: Result) -> None:
    pat = "CP19"
    n = len(v.cl)
    hi, lo, cl = v.hi, v.lo, v.cl
    # Donchian break and swing break flags per bar (causal)
    dbreak = np.zeros(n, dtype=bool)
    sbreak = np.zeros(n, dtype=bool)
    for t in range(n):
        if t - v.seg_start[t] >= 20:
            dbreak[t] = cl[t] > hi[t - 20 : t].max()
        sh = _last_pivot_price(v, t, 1) if v.lastp[t] >= 0 else NAN
        sbreak[t] = cl[t] > sh
    last_break = -(10**9)
    last_gap = -(10**9)
    for t in range(n):
        if t - v.seg_start[t] < 21 or not lo[t] > hi[t - 1]:
            continue
        a = float(v.atr[t])
        if not a > 0:
            continue
        rh = float(hi[t - 20 : t].max())
        rng = rh - float(lo[t - 20 : t].min())
        tick = float(v.tick[t])
        gap_lo = float(hi[t - 1])
        typ = "common"
        if rng <= 3 * a and cl[t] > rh:
            typ = "breakaway"
        elif dbreak[t - 10 : t].any() and (
            t - last_break <= 20 or sbreak[max(int(v.seg_start[t]), t - 20) : t].any()
        ):
            typ = "runaway"
        elif cl[t - 1] >= float(cl[t - 20 : t].mean()) + 3 * a or t - last_gap <= 20:
            typ = "exhaustion"
        last_gap = t
        if typ == "common":
            continue
        res.detected[pat] += 1
        if typ == "breakaway":
            last_break = t
            s = Side(d=1, b=_hline(rh), stop=gap_lo - tick, tgt_fixed=rh + rng, vol=True)
            pend = Pending(first=t - 20, sides=[], ht=rng, lines=[_hline(rh), _hline(gap_lo)])
            res.confs.append(_conf(v, pat, t, s, pend, rh, 20))
        elif typ == "runaway":
            ctr = (gap_lo + float(lo[t])) / 2
            swl = _last_pivot_price(v, t, -1)
            tgt = ctr + (ctr - swl) if swl < ctr else NAN
            s = Side(d=1, b=_hline(gap_lo), stop=gap_lo - tick, tgt_fixed=tgt)
            pend = Pending(
                first=t - 1,
                sides=[],
                ht=ctr - swl if swl < ctr else NAN,
                lines=[_hline(gap_lo), _hline(float(lo[t]))],
            )
            res.confs.append(_conf(v, pat, t, s, pend, gap_lo, 20))
        else:
            end = min(int(v.seg_end[t]), t + 5)
            for s_ in range(t + 1, end + 1):
                if cl[s_] <= gap_lo - tick:
                    top = float(hi[t : s_ + 1].max())
                    tgt = _last_pivot_price(v, t - 1, -1)
                    s = Side(d=-1, b=_hline(gap_lo), stop=top + tick, tgt_fixed=tgt)
                    pend = Pending(
                        first=t - 1, sides=[], ht=top - gap_lo, lines=[_hline(gap_lo), _hline(top)]
                    )
                    res.confs.append(_conf(v, pat, s_, s, pend, gap_lo, 20))
                    break


def _islands(v: View, res: Result) -> None:
    pat = "CP20"
    hi, lo, cl = v.hi, v.lo, v.cl
    n = len(cl)
    for b in range(1, n):
        if not hi[b] < lo[b - 1] or b - v.seg_start[b] < 22:
            continue
        for a in range(b - 1, max(int(v.seg_start[b]) + 21, b - 10) - 1, -1):
            if not lo[a] > hi[a - 1]:
                continue
            islow = float(lo[a:b].min())
            if not (islow > hi[a - 1] and hi[b] < islow):
                break
            z_lo = max(float(hi[a - 1]), float(hi[b]))
            z_hi = min(float(lo[a]), islow)
            tick = float(v.tick[b])
            if z_hi - z_lo < tick - 1e-12 or not cl[a - 1] > cl[a - 21]:
                break
            res.detected[pat] += 1
            if cl[b] < z_lo:
                ishigh = float(hi[a:b].max())
                ht = ishigh - islow
                s = Side(d=-1, b=_hline(z_lo), stop=ishigh + tick, tgt_fixed=islow - ht)
                pend = Pending(first=a - 1, sides=[], ht=ht, lines=[_hline(z_lo), _hline(z_hi)])
                res.confs.append(_conf(v, pat, b, s, pend, z_lo, _hold(b, a - 1)))
            break


# ---------------------------------------------------------------------------------------------
# CP21 key-level breakouts and CP22 failed breakouts
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Levels:
    """Per-session key levels in original prices (NaN where unknown)."""

    rth_hi: F64  # prior RTH session
    rth_lo: F64
    day_hi: F64  # prior Globex day
    day_lo: F64
    wk_hi: F64  # prior completed week, RTH
    wk_lo: F64
    on_hi: F64  # overnight 18:00-08:19 of the session (known at 08:20)
    on_lo: F64


def session_levels(minutes: Minutes, sessions: Sessions) -> Levels:
    """Prior-session, prior-day, prior-week and overnight highs and lows, same contract only."""
    m = minutes
    ns = len(sessions.dates)
    rth = (m.mod >= RTH_LO) & (m.mod < RTH_HI)
    on = ~rth & ((m.mod >= 18 * 60) | (m.mod < RTH_LO))

    def agg(mask: npt.NDArray[np.bool_]) -> tuple[F64, F64]:
        h = np.full(ns, -np.inf)
        lw = np.full(ns, np.inf)
        np.maximum.at(h, m.sess[mask], m.hi[mask])
        np.minimum.at(lw, m.sess[mask], m.lo[mask])
        h[np.isinf(h)] = NAN
        lw[np.isinf(lw)] = NAN
        return h, lw

    rh, rl = agg(rth)
    dh, dl = agg(np.ones(len(m.ts), dtype=bool))
    oh, ol = agg(on)
    seg = sessions.seg
    same = np.r_[False, seg[1:] == seg[:-1]]
    prev = np.r_[0, np.arange(ns - 1)]

    def shift(x: F64) -> F64:
        return np.where(same, x[prev], NAN)

    iso = [d.isocalendar() for d in sessions.dates]
    wk = np.array([y * 100 + w for y, w, _ in iso], dtype=np.int64)
    wk_hi = np.full(ns, NAN)
    wk_lo = np.full(ns, NAN)
    # completed weeks: aggregate by (week, seg); prior week = latest week < current, same seg
    keys = sorted(set(zip(wk.tolist(), seg.tolist(), strict=True)))
    wh: dict[tuple[int, int], float] = {}
    wl: dict[tuple[int, int], float] = {}
    for kk in keys:
        sel = (wk == kk[0]) & (seg == kk[1])
        wh[kk] = float(np.nanmax(rh[sel])) if np.isfinite(rh[sel]).any() else NAN
        wl[kk] = float(np.nanmin(rl[sel])) if np.isfinite(rl[sel]).any() else NAN
    by_seg: dict[int, list[int]] = {}
    for w_, s_ in keys:
        by_seg.setdefault(s_, []).append(w_)
    for i in range(ns):
        ws = [w_ for w_ in by_seg[int(seg[i])] if w_ < wk[i]]
        if ws:
            kk = (ws[-1], int(seg[i]))
            wk_hi[i], wk_lo[i] = wh[kk], wl[kk]
    return Levels(
        rth_hi=shift(rh),
        rth_lo=shift(rl),
        day_hi=shift(dh),
        day_lo=shift(dl),
        wk_hi=wk_hi,
        wk_lo=wk_lo,
        on_hi=oh,
        on_lo=ol,
    )


def _named_levels(lev: Levels, sign: int) -> F64:
    """(sessions, 4) array of the view's resistance levels (highs; mirrored lows)."""
    if sign == 1:
        cols = [lev.rth_hi, lev.day_hi, lev.wk_hi, lev.on_hi]
    else:
        cols = [-lev.rth_lo, -lev.day_lo, -lev.wk_lo, -lev.on_lo]
    return np.column_stack(cols)


def _rth_bars(bars: Bars) -> npt.NDArray[np.bool_]:
    return (bars.close_mod > RTH_LO) & (bars.close_mod <= RTH_HI)


def _key_levels(
    v: View, bars: Bars, sessions: Sessions, lev: Levels, root: str, res: Result
) -> None:
    pat = "CP21"
    g = GRID[root]
    named = _named_levels(lev, v.sign)
    rth_open = v.sign * sessions.rth_open
    rth = _rth_bars(bars)
    idx = np.flatnonzero(rth)
    sess = bars.sess[idx]
    c = v.cl[idx]
    h = v.hi[idx]
    tick = v.tick[idx]
    newsess = np.r_[True, sess[1:] != sess[:-1]]
    starts = np.flatnonzero(newsess)
    # max close / high of previous RTH bars in the session
    mc_prev = np.full(len(idx), -np.inf)
    mh_prev = np.full(len(idx), -np.inf)
    for a, b in zip(starts, np.r_[starts[1:], len(idx)], strict=True):
        if b - a > 1:
            mc_prev[a + 1 : b] = np.maximum.accumulate(c[a : b - 1])
            mh_prev[a + 1 : b] = np.maximum.accumulate(h[a : b - 1])
    op = rth_open[sess]
    lv = named[sess]  # (bars, 4)
    with np.errstate(invalid="ignore"):
        ok_named = (
            (c[:, None] >= lv + tick[:, None])
            & (mc_prev[:, None] < lv + tick[:, None])
            & (op[:, None] < lv)
        )
        best = np.where(ok_named, lv, -np.inf).max(axis=1)
        xg = np.floor((c - tick) / g + 1e-9) * g
        ok_g = (xg > op) & (xg > mc_prev - tick)
        best = np.maximum(best, np.where(ok_g, xg, -np.inf))
        touch_named = (
            (h[:, None] >= lv + tick[:, None])
            & (mh_prev[:, None] < lv + tick[:, None])
            & (op[:, None] < lv)
        ).sum(axis=1)
        lo_b = np.maximum(op, mh_prev - tick)
        touch_g = np.maximum(0.0, np.floor((h - tick) / g + 1e-9) - np.floor(lo_b / g + 1e-9))
    res.detected[pat] += int(np.nansum(touch_named) + np.nansum(touch_g))
    for i in np.flatnonzero(np.isfinite(best)):
        t = int(idx[i])
        a = float(v.atr[t])
        if not a > 0:
            continue
        x = float(best[i])
        stop = x - a
        tgt = float(c[i]) + 2 * (float(c[i]) - stop)
        s = Side(d=1, b=_hline(x), stop=stop, tgt_fixed=tgt)
        pend = Pending(first=t, sides=[], ht=float(c[i]) - stop, lines=[_hline(x)])
        res.confs.append(_conf(v, pat, t, s, pend, x, 12))


def _failed_breakouts(
    v: View, bars: Bars, sessions: Sessions, lev: Levels, root: str, res: Result
) -> None:
    pat = "CP22"
    g = GRID[root]
    named = _named_levels(lev, v.sign)
    rth = _rth_bars(bars)
    hi, cl = v.hi, v.cl
    n = len(cl)
    used: set[tuple[int, float]] = set()
    used_piv: set[int] = set()
    found: dict[int, tuple[float, Conf]] = {}
    for p in range(1, n):
        if v.seg[p] != v.seg[p - 1]:
            continue
        tick = float(v.tick[p])
        s_id = int(bars.sess[p])
        cands: list[tuple[float, bool, int]] = []  # level, session-level?, pivot id
        if rth[p]:
            cands.extend(
                (float(x), True, -1)
                for x in named[s_id]
                if math.isfinite(x)
                and hi[p] >= x + tick
                and cl[p - 1] < x
                and (s_id, x) not in used
            )
            xg = math.floor((hi[p] - tick) / g + 1e-9) * g
            if cl[p - 1] < xg and (s_id, xg) not in used:
                cands.append((xg, True, -1))
        j = int(v.lastp[p])
        while j >= 0 and v.py[j] != 1:
            j -= 1
        if (
            j >= 0
            and v.seg[v.pk[j]] == v.seg[p]
            and p - v.pt[j] >= 5
            and j not in used_piv
            and hi[p] >= v.pp[j] + tick
            and cl[p - 1] < v.pp[j]
        ):
            cands.append((float(v.pp[j]), False, j))
        for x, sess_lvl, pid in cands:
            if sess_lvl:
                used.add((s_id, x))
            else:
                used_piv.add(pid)
            res.detected[pat] += 1
            end = min(p + 3, int(v.seg_end[p]))
            for t in range(p, end + 1):
                if sess_lvl and (bars.sess[t] != s_id or not rth[t]):
                    break
                top = float(hi[p : t + 1].max())
                if top - x > float(v.atr[t]):
                    break
                if cl[t] <= x - tick:
                    tgt = _last_pivot_price(v, t, -1)
                    s = Side(d=-1, b=_hline(x), stop=top + tick, tgt_fixed=tgt)
                    pend = Pending(first=p, sides=[], ht=top - x, lines=[_hline(x)])
                    c = _conf(v, pat, t, s, pend, x, 12)
                    if t not in found or found[t][0] < x:
                        found[t] = (x, c)
                    break
    res.confs.extend(c for _, c in found.values())


# ---------------------------------------------------------------------------------------------
# CP24 busted patterns
# ---------------------------------------------------------------------------------------------


def _busted(v: View, res: Result) -> None:
    """Busts of CP01-CP10, CP13-CP15 confirmations (original orientation; ``v`` is original)."""
    pat = "CP24"
    out = []
    for c in res.confs:
        if c.pattern not in PARENTS or c.opp is None or not c.ht > 0:
            continue
        length = c.t - c.first
        end = min(int(v.seg_end[c.t]), c.t + length)
        for t in range(c.t + 1, end + 1):
            if c.d == -1:
                mfe = c.level - float(v.lo[c.t + 1 : t + 1].min())
            else:
                mfe = float(v.hi[c.t + 1 : t + 1].max()) - c.level
            if mfe >= 0.5 * c.ht:
                break
            opp = _f(_lv(c.opp, float(t)))
            tick = float(v.tick[t])
            if (c.d == -1 and v.cl[t] >= opp + tick) or (c.d == 1 and v.cl[t] <= opp - tick):
                res.detected[pat] += 1
                nd = -c.d
                if nd == 1:
                    stop = float(v.lo[c.t : t + 1].min()) - tick
                else:
                    stop = float(v.hi[c.t : t + 1].max()) + tick
                out.append(
                    Conf(
                        pattern=pat,
                        t=t,
                        d=nd,
                        stop=stop,
                        target=opp + nd * c.ht,
                        hold=_hold(t, c.first),
                        ht=c.ht,
                        first=c.first,
                        vol_ok=True,
                        level=opp,
                        piv=c.piv,
                        lines=c.lines,
                    )
                )
                break
    res.confs.extend(out)


# ---------------------------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------------------------


def detect_all(bars: Bars, sessions: Sessions, minutes: Minutes, root: str) -> Result:
    """Every CP01-CP24 confirmation on one bar series, with detection counts."""
    orig, mirr = make_views(bars, sessions)
    lev = session_levels(minutes, sessions)
    res = Result()
    for v in (orig, mirr):
        _pivot_patterns(v, res)
        _cups(v, res)
        _rounding(v, res)
        _flags(v, res)
        _gaps(v, res)
        _islands(v, res)
        _key_levels(v, bars, sessions, lev, root, res)
        _failed_breakouts(v, bars, sessions, lev, root, res)
    _busted(orig, res)
    res.confs.sort(key=lambda c: (c.t, c.pattern))
    return res
