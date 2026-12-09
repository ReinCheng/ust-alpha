"""PAT-2 screener C: ATR zigzag and the CP01-CP24 detector on one root's bars (default parameters).

Rule book: ``research/lit/technical_analysis/pattern_rules_catalogue_2026-12-08.md`` sections 1-3,
default parameters only. Rulings where the catalogue is silent are numbered in ``REPORT.md``.

Order of work at the close of bar t (one contract segment at a time):

1. armed candidates (shapes found on pivots known by bar t-1) are checked against bar t's close;
2. per-bar detectors (flags, pennants, rounding, gaps, islands, levels, failed breakouts, busts)
   use bars <= t and pivots known by t-1;
3. the zigzag takes bar t; a pivot confirmed by bar t voids every pivot-based candidate (G7), the
   shapes are evaluated afresh on the new pivot list and checked against bar t's close (a pivot
   confirmed on the breakout bar may belong to the pattern: catalogue CP07 trap);
4. G7 precedence (H&S > triple > double > swing break, same direction, same bar) is applied.

Every value at bar t uses bars <= t; ATR is ``atr_prev[t]`` (bar t-1); flag, pennant, cup and bowl
fits use bars before t. Signals carry the structural stop, the target and the time stop in bars.
"""

import itertools
import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final, NamedTuple

import numpy as np
from pat2c_bars import Bars, FloatArr, Minutes, SessionLevels, iso_week

CPS: Final = tuple(f"CP{i:02d}" for i in range(1, 25))
PARENTS: Final = frozenset({f"CP{i:02d}" for i in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 13, 14, 15)})
K_ZZ: Final = 2.0
TAU_TOUCH: Final = 0.25
WHITE: Final = 0.6
MAX_POKES: Final = 1
MIN_HT_ATR: Final = 3.0
F_TARGET: Final = 1.0
TS_MIN: Final = 6
TS_MAX: Final = 78
TS_DAILY_CAP: Final = 20
ROUND_GRID: Final[dict[str, float]] = {"ZT": 1 / 8, "ZF": 1 / 4, "ZN": 1 / 2, "ZB": 1.0, "UB": 1.0}
PRECEDENCE: Final = (("CP01", "CP02"), ("CP05", "CP06"), ("CP03", "CP04"), ("CP23", "CP23"))
NAN: Final = math.nan


class Pivot(NamedTuple):
    """A confirmed swing point: kind +1 high / -1 low, price, print bar, known bar."""

    kind: int
    px: float
    ip: int
    ik: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Geom:
    """Drawing aid: points (bar, price), line segments and horizontal levels."""

    pts: tuple[tuple[int, float], ...] = ()
    lines: tuple[tuple[int, float, int, float], ...] = ()
    levels: tuple[float, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Signal:
    """A confirmed pattern at the close of bar ``t`` (H1 direction ``d``)."""

    cp: str
    t: int
    d: int
    close: float
    stop: float
    target: float  # NaN: no target (time stop and stop only)
    lt: int  # time stop, bars after t
    ht: float
    brk: float
    far: float  # pattern extreme on the far side (bust level, CP24)
    ip_first: int
    atr: float
    sub: str = ""
    geom: Geom = field(default_factory=Geom)


@dataclass(slots=True, kw_only=True)
class Cand:
    """An armed (detected, unconfirmed) pivot pattern."""

    cp: str
    key: tuple[object, ...]
    ip_first: int
    expiry: int
    ht: float
    up: Callable[[int], float] | None = None
    dn: Callable[[int], float] | None = None
    inv_above: float = NAN
    inv_below: float = NAN
    apex: float = math.inf
    vol_on: bool = False
    min_len: int = 0
    exits: Callable[[int, int, float], tuple[float, float]] = lambda t, d, b: (NAN, NAN)
    check: Callable[[int], str] | None = None  # extra per-bar rule: "ok", "wait" or "void"
    lt: Callable[[int], int] | None = None
    far_up: float = NAN  # bust level after an up break
    far_dn: float = NAN
    geom: Geom = field(default_factory=Geom)


def line(i0: float, p0: float, i1: float, p1: float) -> Callable[[float], float]:
    """Straight line through (i0, p0) and (i1, p1), evaluated at a bar index."""
    slope = (p1 - p0) / (i1 - i0) if i1 != i0 else 0.0
    return lambda t: p0 + slope * (t - i0)


def slope_of(i0: float, p0: float, i1: float, p1: float) -> float:
    """Slope of the line through two points, price per bar."""
    return (p1 - p0) / (i1 - i0) if i1 != i0 else 0.0


def clip_lt(n: int, daily: bool) -> int:
    """Time stop in bars: clipped to [6, 78], and at most 20 sessions on daily bars."""
    out = min(max(n, TS_MIN), TS_MAX)
    return min(out, TS_DAILY_CAP) if daily else out


def ols_slope(y: FloatArr) -> tuple[float, float]:
    """OLS slope and fitted value at the last point of ``y`` on 0..n-1."""
    n = len(y)
    x = np.arange(n, dtype=float)
    xm, ym = x.mean(), float(y.mean())
    var = float(((x - xm) ** 2).sum())
    b = float(((x - xm) * (y - ym)).sum() / var) if var > 0 else 0.0
    return b, ym + b * (n - 1 - xm)


def quad_fit(y: FloatArr) -> tuple[float, float, float]:
    """Quadratic fit of ``y`` on 0..n-1: curvature c, R squared and the vertex position."""
    n = len(y)
    x = np.arange(n, dtype=float)
    coef = np.polyfit(x, y, 2)
    fit = np.polyval(coef, x)
    ss = float(((y - y.mean()) ** 2).sum())
    r2 = 1.0 - float(((y - fit) ** 2).sum()) / ss if ss > 0 else 0.0
    c, b = float(coef[0]), float(coef[1])
    vertex = -b / (2 * c) if c != 0 else NAN
    return c, r2, vertex


class ZigZag:
    """ATR zigzag on bar highs and lows (catalogue G1): a pivot is known on its confirming bar."""

    def __init__(self, h: FloatArr, lo: FloatArr, k: float = K_ZZ) -> None:
        self.h, self.lo, self.k = h, lo, k
        self.trend = 0
        self.hi, self.hi_i = -math.inf, -1
        self.low, self.low_i = math.inf, -1
        self.ext, self.ext_i = NAN, -1

    def update(self, t: int, a: float) -> Pivot | None:  # noqa: PLR0911  (one exit per leg state)
        """Take bar t (threshold k x ``a``, the ATR of bar t-1); return a pivot confirmed by it."""
        if not math.isfinite(a):
            return None
        h, lo, thr = float(self.h[t]), float(self.lo[t]), self.k * a
        if self.trend == 0:
            if h > self.hi:
                self.hi, self.hi_i = h, t
            if lo < self.low:
                self.low, self.low_i = lo, t
            up_rev, dn_rev = lo <= self.hi - thr, h >= self.low + thr
            if up_rev and (not dn_rev or self.hi_i <= self.low_i):
                return self._turn(+1, self.hi, self.hi_i, t)
            if dn_rev:
                return self._turn(-1, self.low, self.low_i, t)
            return None
        if self.trend == 1:
            if h > self.ext:
                self.ext, self.ext_i = h, t
            if lo <= self.ext - thr:
                return self._turn(+1, self.ext, self.ext_i, t)
            return None
        if lo < self.ext:
            self.ext, self.ext_i = lo, t
        if h >= self.ext + thr:
            return self._turn(-1, self.ext, self.ext_i, t)
        return None

    def _turn(self, kind: int, px: float, ip: int, t: int) -> Pivot:
        piv = Pivot(kind, px, ip, t)
        seg = slice(ip + 1, t + 1) if ip < t else slice(t, t + 1)
        if kind == 1:  # a high is confirmed: the down leg starts at the lowest low since it
            j = int(np.argmin(self.lo[seg])) + seg.start
            self.trend, self.ext, self.ext_i = -1, float(self.lo[j]), j
        else:
            j = int(np.argmax(self.h[seg])) + seg.start
            self.trend, self.ext, self.ext_i = 1, float(self.h[j]), j
        return piv


def zigzag_pivots(h: FloatArr, lo: FloatArr, atr_prev: FloatArr) -> list[Pivot]:
    """All pivots of one segment (used by tests and plots)."""
    zz = ZigZag(h, lo)
    out = []
    for t in range(len(h)):
        p = zz.update(t, float(atr_prev[t]))
        if p is not None:
            out.append(p)
    return out


@dataclass(slots=True)
class Counts:
    """Detected and confirmed counts of one pattern (setups for the bar-event patterns)."""

    detected: int = 0
    confirmed: int = 0


@dataclass(slots=True)
class _Setup:
    """A CP22 poke awaiting its failure, or a CP19 exhaustion gap awaiting its fill."""

    level: float
    side: int  # +1: level above (poke up), -1: level below
    p: int
    ext: float


@dataclass(slots=True)
class _Parent:
    """A confirmed parent pattern watched for a bust (CP24)."""

    sig: Signal
    best: float  # best excursion in the breakout direction from the breakout level


class Detector:
    """Runs every CP on one root's bars of one size; ``signals`` and ``counts`` after ``run``."""

    def __init__(self, root: str, bars: Bars, mins: Minutes, lev: SessionLevels) -> None:
        self.root, self.b, self.m, self.lev = root, bars, mins, lev
        self.daily = bars.size == "1d"
        self.grid = ROUND_GRID[root]
        self.signals: list[Signal] = []
        self.counts: dict[str, Counts] = {cp: Counts() for cp in CPS}
        self._sess_pos = {int(s): i for i, s in enumerate(lev.sess)}
        self._week = {int(s): iso_week(int(s)) for s in lev.sess}

    # ----------------------------------------------------------------- driver

    def run(self) -> None:
        """Detect over every segment."""
        for a, z in self.b.seg_bounds():
            self._segment(a, z)
        self.signals.sort(key=lambda s: (s.t, s.cp))

    def _segment(self, a: int, z: int) -> None:  # noqa: PLR0915  (the per-bar schedule)
        b = self.b
        self.a0, self.tick = a, float(self.m.seg_tick[b.seg[a]])
        zz = ZigZag(b.h, b.lo)
        self.piv: list[Pivot] = []
        self.armed: dict[tuple[object, ...], Cand] = {}
        self.seen: set[tuple[object, ...]] = set()
        self.done: set[tuple[object, ...]] = set()
        self.parents: list[_Parent] = []
        self.exh: list[tuple[_Setup, int]] = []  # (setup, gap bar)
        self.pokes: list[tuple[_Setup, str]] = []
        self.poked_piv: set[int] = set()
        self.gaps: list[tuple[int, int]] = []  # (bar, direction)
        self.breakaways: list[tuple[int, int]] = []
        self.swing_breaks: list[tuple[int, int]] = []
        self.flag_seen: set[tuple[object, ...]] = set()
        self.lip_done: set[tuple[str, int]] = set()
        self.sess_state: dict[str, float] = {}
        cur_sess = -1
        self.zz = zz
        for t in range(a, z):
            atr = float(b.atr_prev[t])
            if b.sess[t] != cur_sess:
                cur_sess = int(b.sess[t])
                self._new_session(t)
            if not math.isfinite(atr):
                self._session_update(t)
                continue
            out: list[Signal] = []
            self._check_armed(t, atr, out)
            self._flags(t, atr, out)
            self._rounding(t, out)
            self._gaps(t, atr, out)
            self._islands(t, out)
            self._levels(t, atr, out)
            self._failed(t, atr, out)
            self._busts(t, out)
            self._track_swing_break(t)
            p = zz.update(t, atr)
            if p is not None:
                self.piv.append(p)
                for k in [k for k, c in self.armed.items() if c.cp not in ("CP11", "CP12")]:
                    del self.armed[k]
                fresh = self._detect_pivot_patterns(t, atr)
                for c in fresh:
                    if c.key in self.done:
                        continue
                    if c.key not in self.seen:
                        self.seen.add(c.key)
                        self.counts[c.cp].detected += 1
                    self.armed[c.key] = c
                self._check_armed(t, atr, out, only=[c.key for c in fresh])
            self._session_update(t)
            for s in self._precedence(out):
                self.counts[s.cp].confirmed += 1
                self.signals.append(s)
                if s.cp in PARENTS:
                    self.counts["CP24"].detected += 1
                    self.parents.append(_Parent(sig=s, best=-math.inf))

    @staticmethod
    def _precedence(out: list[Signal]) -> list[Signal]:
        """G7: one shape per bar and direction among H&S > triple > double > swing break."""
        keep: list[Signal] = []
        for d in (1, -1):
            same = [s for s in out if s.d == d]
            ranked = [s for s in same if any(s.cp in pair for pair in PRECEDENCE)]
            if ranked:
                order = [cp for pair in PRECEDENCE for cp in pair]
                best = min(ranked, key=lambda s: order.index(s.cp))
                same = [s for s in same if s not in ranked or s is best]
            seen_cp: set[str] = set()
            for s in same:
                if s.cp not in seen_cp:
                    seen_cp.add(s.cp)
                    keep.append(s)
        return keep

    # ----------------------------------------------------------------- armed candidates

    def _check_armed(
        self, t: int, atr: float, out: list[Signal], only: list[tuple[object, ...]] | None = None
    ) -> None:
        b = self.b
        c_t = float(b.c[t])
        keys = list(self.armed) if only is None else [k for k in only if k in self.armed]
        for k in keys:
            cand = self.armed[k]
            if t > cand.expiry or t >= cand.apex:
                self._retire(k)
                continue
            if (math.isfinite(cand.inv_above) and c_t > cand.inv_above) or (
                math.isfinite(cand.inv_below) and c_t < cand.inv_below
            ):
                self._retire(k)
                continue
            extra = cand.check(t) if cand.check is not None else "ok"
            if extra == "void":
                self._retire(k)
                continue
            d = 0
            if cand.up is not None and c_t >= cand.up(t) + self.tick:
                d = 1
            elif cand.dn is not None and c_t <= cand.dn(t) - self.tick:
                d = -1
            if d == 0 or extra == "wait" or t - cand.ip_first < cand.min_len:
                continue
            if cand.vol_on and not bool(b.rvol_ok[t]):
                self._retire(k)  # the break happened without volume: the pattern is spent
                continue
            bound = cand.up if d == 1 else cand.dn
            if bound is None:  # unreachable: d is set only when its boundary exists
                continue
            brk = bound(t)
            stop, tgt = cand.exits(t, d, brk)
            lt = cand.lt(t) if cand.lt is not None else t - cand.ip_first
            far = cand.far_up if d == 1 else cand.far_dn
            out.append(
                Signal(
                    cp=cand.cp,
                    t=t,
                    d=d,
                    close=c_t,
                    stop=stop,
                    target=tgt,
                    lt=clip_lt(lt, self.daily),
                    ht=cand.ht,
                    brk=brk,
                    far=far,
                    ip_first=cand.ip_first,
                    atr=atr,
                    geom=cand.geom,
                )
            )
            self._retire(k)

    def _retire(self, k: tuple[object, ...]) -> None:
        self.armed.pop(k, None)
        self.done.add(k)

    # ----------------------------------------------------------------- pivot patterns

    def _detect_pivot_patterns(self, t: int, atr: float) -> list[Cand]:
        out: list[Cand] = []
        for fn in (self._hs, self._double, self._triple, self._cup, self._swing):
            for s in (1, -1):
                c = fn(t, atr, s)
                if c is not None:
                    out.append(c)
        for cp in ("CP07", "CP08", "CP09", "CP10", "CP13", "CP14", "CP15"):
            c = self._line_pattern(t, atr, cp)
            if c is not None:
                out.append(c)
        for s in (1, -1):
            c = self._channel(t, atr, s)
            if c is not None:
                out.append(c)
        return out

    def _prior_move(self, ip: int, span: int, s: int) -> float:
        """Signed move into pivot ``ip`` over the ``span`` bars before it (prior trend)."""
        lo = max(self.a0, ip - span)
        if lo >= ip:
            return -math.inf
        b = self.b
        px = b.h[ip] if s == 1 else b.lo[ip]
        opp = b.lo[lo:ip].min() if s == 1 else b.h[lo:ip].max()
        return float(s * (px - opp))

    def _expiry(self, first: Pivot, last: Pivot) -> int:
        return last.ik + max(3, (last.ik - first.ip) // 2)

    def _hs(self, t: int, atr: float, s: int) -> Cand | None:  # noqa: PLR0911  (rule checks)
        """CP01 (s=+1, top) and CP02 (s=-1, inverse)."""
        if len(self.piv) < 5 or self.piv[-1].kind != s:
            return None
        ls, t1, hd, t2, rs = self.piv[-5:]

        def v(p: Pivot) -> float:
            return s * p.px

        neck = line(t1.ip, v(t1), t2.ip, v(t2))
        ht = v(hd) - neck(hd.ip)
        if not (v(hd) > v(ls) and v(hd) > v(rs)) or ht < MIN_HT_ATR * atr:
            return None
        sh = ((v(ls) - neck(ls.ip)) + (v(rs) - neck(rs.ip))) / 2
        if not (0.25 * ht <= sh <= 0.70 * ht):
            return None
        if abs(v(ls) - v(rs)) > 0.3 * ht or abs(v(t1) - v(t2)) > 0.3 * ht:
            return None
        gaps = np.diff([p.ip for p in (ls, t1, hd, t2, rs)])
        mg = float(gaps.mean())
        span = rs.ip - ls.ip
        if np.any(np.abs(gaps - mg) > 1.2 * mg) or not (10 <= span <= 63):
            return None
        if self._prior_move(ls.ip, span, s) < ht:
            return None
        tick = self.tick
        cp = "CP01" if s == 1 else "CP02"

        def boundary(tt: int) -> float:  # real price: max(neck, T2) for a top, min for a bottom
            return s * max(neck(tt), v(t2))

        def exits(tt: int, d: int, brk: float) -> tuple[float, float]:
            return rs.px + s * tick, brk + d * F_TARGET * ht

        geom = Geom(
            pts=tuple((p.ip, p.px) for p in (ls, t1, hd, t2, rs)),
            lines=((t1.ip, t1.px, t + 5, s * neck(t + 5)),),
        )
        return Cand(
            cp=cp,
            key=(cp, ls.ip, rs.ip),
            ip_first=ls.ip,
            expiry=self._expiry(ls, rs),
            ht=ht,
            up=boundary if s == -1 else None,
            dn=boundary if s == 1 else None,
            inv_above=hd.px if s == 1 else NAN,
            inv_below=hd.px if s == -1 else NAN,
            vol_on=s == -1,
            exits=exits,
            far_up=hd.px,
            far_dn=hd.px,
            geom=geom,
        )

    def _double(self, t: int, atr: float, s: int) -> Cand | None:
        """CP03 (s=+1, double top) and CP04 (s=-1, double bottom)."""
        if len(self.piv) < 3 or self.piv[-1].kind != s:
            return None
        p1, vv, p2 = self.piv[-3:]
        depth = min(s * p1.px, s * p2.px) - s * vv.px
        sep = p2.ip - p1.ip
        if depth < MIN_HT_ATR * atr or abs(p1.px - p2.px) > 0.3 * depth or not (10 <= sep <= 63):
            return None
        if self._prior_move(p1.ip, sep, s) < depth:
            return None
        ht = max(s * p1.px, s * p2.px) - s * vv.px
        top = s * max(s * p1.px, s * p2.px)
        tick = self.tick
        cp = "CP03" if s == 1 else "CP04"

        def exits(tt: int, d: int, brk: float) -> tuple[float, float]:
            return top + s * tick, brk + d * F_TARGET * ht

        level = vv.px
        geom = Geom(pts=tuple((p.ip, p.px) for p in (p1, vv, p2)), levels=(level,))
        return Cand(
            cp=cp,
            key=(cp, p1.ip, p2.ip),
            ip_first=p1.ip,
            expiry=self._expiry(p1, p2),
            ht=ht,
            up=(lambda tt: level) if s == -1 else None,
            dn=(lambda tt: level) if s == 1 else None,
            inv_above=top if s == 1 else NAN,
            inv_below=top if s == -1 else NAN,
            exits=exits,
            far_up=top,
            far_dn=top,
            geom=geom,
        )

    def _triple(self, t: int, atr: float, s: int) -> Cand | None:
        """CP05 (s=+1, triple top) and CP06 (s=-1, triple bottom)."""
        if len(self.piv) < 5 or self.piv[-1].kind != s:
            return None
        w = self.piv[-5:]
        peaks = np.array([s * w[i].px for i in (0, 2, 4)])
        vals = np.array([s * w[i].px for i in (1, 3)])
        depth = float(peaks.mean() - vals.min())
        span = w[4].ip - w[0].ip
        if depth < MIN_HT_ATR * atr or np.any(np.abs(peaks - peaks.mean()) > 0.3 * depth):
            return None
        if peaks[1] - max(peaks[0], peaks[2]) > 0.3 * depth or not (10 <= span <= 63):
            return None
        if self._prior_move(w[0].ip, span, s) < depth:
            return None
        ht = float(peaks.max() - vals.min())
        level, top = s * float(vals.min()), s * float(peaks.max())
        tick = self.tick
        cp = "CP05" if s == 1 else "CP06"

        def exits(tt: int, d: int, brk: float) -> tuple[float, float]:
            return top + s * tick, brk + d * F_TARGET * ht

        geom = Geom(pts=tuple((p.ip, p.px) for p in w), levels=(level,))
        return Cand(
            cp=cp,
            key=(cp, w[0].ip, w[4].ip),
            ip_first=w[0].ip,
            expiry=self._expiry(w[0], w[4]),
            ht=ht,
            up=(lambda tt: level) if s == -1 else None,
            dn=(lambda tt: level) if s == 1 else None,
            inv_above=top if s == 1 else NAN,
            inv_below=top if s == -1 else NAN,
            exits=exits,
            far_up=top,
            far_dn=top,
            geom=geom,
        )

    def _poke_count(
        self, i0: int, t: int, upper: Callable[[float], float], lower: Callable[[float], float]
    ) -> int:
        c = self.b.c[i0 : t + 1]
        j = np.arange(i0, t + 1, dtype=float)
        up = np.array([upper(x) for x in j])
        lo = np.array([lower(x) for x in j])
        return int(((c > up) | (c < lo)).sum())

    def _white_space(
        self, w: list[Pivot], upper: Callable[[float], float], lower: Callable[[float], float]
    ) -> bool:
        for p, q in itertools.pairwise(w):
            tm = (p.ip + q.ip) / 2
            if abs(q.px - p.px) < WHITE * (upper(tm) - lower(tm)):
                return False
        return True

    def _line_pattern(self, t: int, atr: float, cp: str) -> Cand | None:
        """CP07-CP10 and CP13-CP15 on the longest window of the last 5-9 pivots that qualifies."""
        for n in range(min(9, len(self.piv)), 4, -1):
            c = self._line_try(self.piv[-n:], t, atr, cp)
            if c is not None:
                return c
        return None

    def _line_try(self, w: list[Pivot], t: int, atr: float, cp: str) -> Cand | None:  # noqa: PLR0911, PLR0912, PLR0915  (one branch per shape rule)
        highs = [p for p in w if p.kind == 1]
        lows = [p for p in w if p.kind == -1]
        if len(highs) < 2 or len(lows) < 2:
            return None
        tol = TAU_TOUCH * atr
        hp = np.array([p.px for p in highs])
        lp = np.array([p.px for p in lows])
        span = w[-1].ip - w[0].ip
        lo_len, hi_len = {
            "CP07": (10, 63),
            "CP08": (10, 63),
            "CP09": (15, 63),
            "CP10": (15, 126),
            "CP13": (15, 126),
            "CP14": (15, 126),
            "CP15": (10, 63),
        }[cp]
        if not (lo_len <= span <= hi_len):
            return None
        upper = line(highs[0].ip, highs[0].px, highs[-1].ip, highs[-1].px)
        lower = line(lows[0].ip, lows[0].px, lows[-1].ip, lows[-1].px)
        su = slope_of(highs[0].ip, highs[0].px, highs[-1].ip, highs[-1].px)
        sl = slope_of(lows[0].ip, lows[0].px, lows[-1].ip, lows[-1].px)
        touch_u = all(abs(p.px - upper(p.ip)) <= tol for p in highs)
        touch_l = all(abs(p.px - lower(p.ip)) <= tol for p in lows)
        apex = math.inf
        if cp == "CP07":
            r = float(hp.max())
            if np.any(hp < r - tol) or not np.all(np.diff(lp) > 0) or sl <= 0 or not touch_l:
                return None
            upper = line(0, r, 1, r)
            ht = r - float(lp.min())
            apex = lows[0].ip + (r - lows[0].px) / sl
        elif cp == "CP08":
            sv = float(lp.min())
            if np.any(lp > sv + tol) or not np.all(np.diff(hp) < 0) or su >= 0 or not touch_u:
                return None
            lower = line(0, sv, 1, sv)
            ht = float(hp.max()) - sv
            apex = highs[0].ip + (sv - highs[0].px) / su
        elif cp == "CP09":
            if not (np.all(np.diff(hp) < 0) and np.all(np.diff(lp) > 0) and su < 0 < sl):
                return None
            if not (touch_u and touch_l):
                return None
            ht = highs[0].px - lows[0].px
            apex = _cross(highs[0], su, lows[0], sl)
        elif cp == "CP10":
            ht = float(hp.mean() - lp.mean())
            if ht < MIN_HT_ATR * atr or hp.min() <= lp.max():
                return None
            if np.any(np.abs(hp - hp.mean()) > 0.15 * ht) or np.any(
                np.abs(lp - lp.mean()) > 0.15 * ht
            ):
                return None
            mh, ml = float(hp.mean()), float(lp.mean())
            if not self._white_space(w, line(0, mh, 1, mh), line(0, ml, 1, ml)):
                return None
            upper, lower = (
                line(0, float(hp.max()), 1, float(hp.max())),
                line(0, float(lp.min()), 1, float(lp.min())),
            )
        elif cp in ("CP13", "CP14"):
            ok = (sl > su > 0) if cp == "CP13" else (su < sl < 0)
            if not (ok and touch_u and touch_l):
                return None
            ht = float(hp.max() - lp.min())
            apex = _cross(highs[0], su, lows[0], sl)
        else:  # CP15 broadening
            if not (np.all(np.diff(hp) > 0) and np.all(np.diff(lp) < 0) and touch_u and touch_l):
                return None
            ht = float(hp.max() - lp.min())
            top_px, bot_px = float(hp.max()), float(lp.min())
        if cp != "CP10" and not self._white_space(w, upper, lower):
            return None
        if self._poke_count(w[0].ip, t, upper, lower) > MAX_POKES:
            return None
        if cp == "CP15":
            upper, lower = line(0, top_px, 1, top_px), line(0, bot_px, 1, bot_px)
        return self._line_cand(cp, w, ht, upper, lower, apex)

    def _line_cand(  # noqa: PLR0917  (the pattern's geometry, all required)
        self,
        cp: str,
        w: list[Pivot],
        ht: float,
        upper: Callable[[float], float],
        lower: Callable[[float], float],
        apex: float,
    ) -> Cand:
        tick = self.tick
        highs = [p for p in w if p.kind == 1]
        lows = [p for p in w if p.kind == -1]
        hmax, lmin = max(p.px for p in highs), min(p.px for p in lows)
        last_h, last_l = highs[-1].px, lows[-1].px
        mid = (np.mean([p.px for p in highs]) + np.mean([p.px for p in lows])) / 2

        def exits(tt: int, d: int, brk: float) -> tuple[float, float]:
            tgt = brk + d * F_TARGET * ht
            if d == 1:
                stop = {"CP08": lmin, "CP10": float(mid)}.get(cp, last_l) - tick
                if cp == "CP14":
                    tgt = hmax
            else:
                stop = {"CP07": hmax, "CP10": float(mid)}.get(cp, last_h) + tick
                if cp == "CP13":
                    tgt = lmin
            return stop, tgt

        t_end = w[-1].ik + 5
        geom = Geom(
            pts=tuple((p.ip, p.px) for p in w),
            lines=(
                (w[0].ip, upper(w[0].ip), t_end, upper(t_end)),
                (w[0].ip, lower(w[0].ip), t_end, lower(t_end)),
            ),
        )
        return Cand(
            cp=cp,
            key=(cp, w[0].ip, w[-1].ip),
            ip_first=w[0].ip,
            expiry=self._expiry(w[0], w[-1]),
            ht=ht,
            up=upper,
            dn=lower,
            apex=apex,
            exits=exits,
            far_up=lmin,
            far_dn=hmax,
            geom=geom,
        )

    def _cup(self, t: int, atr: float, s: int) -> Cand | None:
        """CP16 cup with handle (s=+1) and inverted cup (s=-1)."""
        if len(self.piv) < 3 or self.piv[-1].kind != s:
            return None
        rl, bt, rr = self.piv[-3:]
        depth = min(s * rl.px, s * rr.px) - s * bt.px
        cup_len = rr.ip - rl.ip
        if depth < MIN_HT_ATR * atr or abs(rr.px - rl.px) > 0.3 * depth:
            return None
        if not (30 <= cup_len <= 126):
            return None
        adv = self._prior_move(rl.ip, cup_len, s)
        if not math.isfinite(adv) or depth > 0.5 * adv:
            return None
        c2, r2, vx = quad_fit(s * self.b.c[rl.ip : rr.ip + 1])
        n = cup_len + 1
        if not (c2 > 0 and r2 >= 0.6 and 0.2 * n <= vx <= 0.8 * n):
            return None
        b, tick = self.b, self.tick
        floor = s * bt.px + 0.5 * depth  # signed: the handle must stay above it
        max_handle = cup_len // 4
        cp = "CP16"

        def handle_ext(tt: int) -> float:
            seg = slice(rr.ip + 1, tt)
            return float(b.lo[seg].min()) if s == 1 else float(b.h[seg].max())

        def check(tt: int) -> str:
            hl = tt - 1 - rr.ip
            if hl < 1:
                return "wait"
            if s * handle_ext(tt) < floor:
                return "void"
            return "ok" if 3 <= hl <= max_handle else "wait"

        def exits(tt: int, d: int, brk: float) -> tuple[float, float]:
            return handle_ext(tt) - s * tick, rr.px + s * F_TARGET * abs(rr.px - bt.px)

        geom = Geom(pts=((rl.ip, rl.px), (bt.ip, bt.px), (rr.ip, rr.px)), levels=(rr.px,))
        lvl = rr.px
        return Cand(
            cp=cp,
            key=(cp, s, rl.ip, rr.ip),
            ip_first=rl.ip,
            expiry=rr.ip + max_handle + 1,
            ht=depth,
            up=(lambda tt: lvl) if s == 1 else None,
            dn=(lambda tt: lvl) if s == -1 else None,
            vol_on=True,
            check=check,
            exits=exits,
            geom=geom,
        )

    def _channel(self, t: int, atr: float, s: int) -> Cand | None:
        """CP18 mode A: up channel (s=+1, short on a trendline break) and down channel (s=-1)."""
        base = [p for p in self.piv if p.kind == -s][-3:]
        if len(base) < 3:
            return None
        pa, pb, pc = base
        if not (s * pa.px < s * pb.px < s * pc.px):
            return None
        tl = line(pb.ip, pb.px, pc.ip, pc.px)
        tol = TAU_TOUCH * atr
        if abs(pa.px - tl(pa.ip)) > tol or t - pa.ip > 126:
            return None
        opp = [p for p in self.piv if p.kind == s and p.ip >= pa.ip]
        if len(opp) < 2:
            return None
        ext = max(opp, key=lambda p: s * p.px)
        width = ext.px - tl(ext.ip)
        chan = lambda tt: tl(tt) + width  # noqa: E731  (a line parallel to the trendline)
        if sum(abs(p.px - chan(p.ip)) <= tol for p in opp) < 2:
            return None
        tick = self.tick
        last_opp = opp[-1].px
        cp = "CP18"

        def exits(tt: int, d: int, brk: float) -> tuple[float, float]:
            return last_opp + s * tick, brk - s * abs(width)

        last = max(pc, opp[-1], key=lambda p: p.ik)
        geom = Geom(
            pts=tuple((p.ip, p.px) for p in [*base, *opp]),
            lines=((pa.ip, tl(pa.ip), t + 5, tl(t + 5)), (pa.ip, chan(pa.ip), t + 5, chan(t + 5))),
        )
        return Cand(
            cp=cp,
            key=(cp, s, pa.ip, pb.ip, pc.ip),
            ip_first=pa.ip,
            expiry=last.ik + max(3, (last.ik - pa.ip) // 2),
            ht=abs(width),
            up=tl if s == -1 else None,
            dn=tl if s == 1 else None,
            min_len=15,
            exits=exits,
            geom=geom,
        )

    def _swing(self, t: int, atr: float, s: int) -> Cand | None:
        """CP23 reversal: an uptrend state (s=+1) broken by a close below the last swing low."""
        if len(self.piv) < 4:
            return None
        w = self.piv[-4:]
        hs = [p for p in w if p.kind == 1]
        ls = [p for p in w if p.kind == -1]
        if len(hs) != 2 or len(ls) != 2:
            return None
        trend_up = hs[1].px > hs[0].px and ls[1].px > ls[0].px
        trend_dn = hs[1].px < hs[0].px and ls[1].px < ls[0].px
        if (s == 1 and not trend_up) or (s == -1 and not trend_dn):
            return None
        tick = self.tick
        last_h, last_l = hs[1].px, ls[1].px
        level = last_l if s == 1 else last_h
        rng = last_h - last_l
        gap = w[-1].ip - w[-2].ip
        cp = "CP23"

        def exits(tt: int, d: int, brk: float) -> tuple[float, float]:
            stop = last_h + tick if d == -1 else last_l - tick
            return stop, brk + d * F_TARGET * rng

        geom = Geom(pts=tuple((p.ip, p.px) for p in w), levels=(level,))
        return Cand(
            cp=cp,
            key=(cp, s, (ls if s == 1 else hs)[1].ip),
            ip_first=w[0].ip,
            expiry=self._expiry(w[0], w[-1]),
            ht=rng,
            up=(lambda tt: level) if s == -1 else None,
            dn=(lambda tt: level) if s == 1 else None,
            exits=exits,
            lt=lambda tt: 2 * gap,
            geom=geom,
        )

    # ----------------------------------------------------------------- flags and pennants

    def _flags(self, t: int, atr: float, out: list[Signal]) -> None:
        """CP11 flags and CP12 pennants: pole = last zigzag leg, flag fitted on bars before t."""
        zz = self.zz
        poles: list[tuple[Pivot, int, float]] = []  # (P0, P1 bar, P1 price)
        if self.piv and zz.trend != 0 and zz.ext_i >= 0:
            poles.append((self.piv[-1], zz.ext_i, zz.ext))
        if len(self.piv) >= 2:
            poles.append((self.piv[-2], self.piv[-1].ip, self.piv[-1].px))
        for p0, i1, p1 in poles:
            d = 1 if p1 > p0.px else -1
            if p0.kind != -d:
                continue
            for cp in ("CP11", "CP12"):
                s = self._flag_one(cp, t, atr, p0, i1, p1, d)
                if s is not None:
                    out.append(s)

    def _flag_one(  # noqa: PLR0911, PLR0917  (rule checks on one pole)
        self,
        cp: str,
        t: int,
        atr: float,
        p0: Pivot,
        i1: int,
        p1: float,
        d: int,
    ) -> Signal | None:
        b = self.b
        key = (cp, p0.ip, i1, d)
        if key in self.done:
            return None
        nf = t - 1 - i1
        pole = d * (p1 - p0.px)
        if not (4 <= nf <= 15) or i1 - p0.ip > 15 or pole < 4.0 * atr:
            return None
        fs = slice(i1 + 1, t)
        hi = b.h[fs] if d == 1 else -b.lo[fs]
        lo = b.lo[fs] if d == 1 else -b.h[fs]
        cl = d * b.c[fs]
        su, up_last = ols_slope(hi)
        sl, lo_last = ols_slope(lo)
        top = d * p1
        if top - lo.min() > 0.5 * pole or hi.max() - lo.min() > 0.5 * pole:
            return None
        if cp == "CP11":
            par = abs(su - sl) <= 0.3 * max(abs(su), abs(sl)) or (
                abs(su) <= 0.05 * atr and abs(sl) <= 0.05 * atr
            )
            if not par or (su + sl) / 2 > 0.05 * atr:
                return None
        elif not (su < 0 < sl) or ols_slope(hi - lo)[0] >= 0:
            return None
        x = np.arange(nf, dtype=float)
        upl = up_last + su * (x - (nf - 1))
        lol = lo_last + sl * (x - (nf - 1))
        if int(((cl > upl) | (cl < lol)).sum()) > MAX_POKES:
            return None
        if key not in self.flag_seen:
            self.flag_seen.add(key)
            self.counts[cp].detected += 1
        c_t = d * float(b.c[t])
        if c_t < lo.min():
            self.done.add(key)
            return None
        brk_s = up_last + su
        if c_t < brk_s + self.tick or not bool(b.rvol_ok[t]):
            return None
        self.done.add(key)
        brk = d * brk_s
        stop = d * float(lo.min()) - d * self.tick
        geom = Geom(
            pts=((p0.ip, p0.px), (i1, p1)),
            lines=(
                (i1 + 1, d * (up_last - su * (nf - 1)), t, brk),
                (i1 + 1, d * (lo_last - sl * (nf - 1)), t, d * (lo_last + sl)),
            ),
        )
        return Signal(
            cp=cp,
            t=t,
            d=d,
            close=float(b.c[t]),
            stop=stop,
            target=brk + d * pole,
            lt=clip_lt(t - p0.ip, self.daily),
            ht=pole,
            brk=brk,
            far=NAN,
            ip_first=p0.ip,
            atr=atr,
            geom=geom,
        )

    # ----------------------------------------------------------------- rounding (CP17)

    def _rounding(self, t: int, out: list[Signal]) -> None:
        """CP17: first close beyond a confirmed lip after a 30-126 bar bowl (s=+1 bottom)."""
        b, tick = self.b, self.tick
        for s in (1, -1):
            c_t = s * float(b.c[t])
            for lip in reversed(self.piv):
                if lip.kind != s or lip.ik > t - 1:
                    continue
                n = t - lip.ip  # bowl bars lip.ip .. t-1
                if n > 126:
                    break
                if n < 30 or ("CP17", lip.ip) in self.lip_done:
                    continue
                if c_t < s * lip.px + tick:
                    continue
                closes = s * b.c[lip.ip : t]
                if np.any(closes[1:] >= s * lip.px + tick):
                    continue
                sig = self._bowl(t, lip, s, closes)
                self.lip_done.add(("CP17", lip.ip))
                if sig is not None:
                    self.counts["CP17"].detected += 1
                    out.append(sig)
                    break

    def _bowl(self, t: int, lip: Pivot, s: int, closes: FloatArr) -> Signal | None:
        b, tick = self.b, self.tick
        c2, r2, vx = quad_fit(closes)
        n = len(closes)
        if not (c2 > 0 and r2 >= 0.7 and n / 3 <= vx <= 2 * n / 3):
            return None
        opp = b.lo[lip.ip : t] if s == 1 else -b.h[lip.ip : t]
        bottom = float(opp.min())
        height = s * lip.px - bottom
        if height <= 0 or (closes <= bottom + 0.25 * height).mean() < 0.25:
            return None
        half = (lip.ip + t - 1) / 2
        right = [p for p in self.piv if p.kind == -s and p.ip >= half and p.ik <= t]
        stop_s = s * right[-1].px if right else bottom
        stop = s * stop_s - s * tick
        geom = Geom(pts=((lip.ip, lip.px),), levels=(lip.px,))
        return Signal(
            cp="CP17",
            t=t,
            d=s,
            close=float(b.c[t]),
            stop=stop,
            target=lip.px + s * F_TARGET * height,
            lt=clip_lt(t - lip.ip, self.daily),
            ht=height,
            brk=lip.px,
            far=NAN,
            ip_first=lip.ip,
            atr=float(b.atr_prev[t]),
            geom=geom,
        )

    # ----------------------------------------------------------------- gaps and islands

    def _gaps(self, t: int, atr: float, out: list[Signal]) -> None:  # noqa: PLR0912  (three gap types)
        """CP19: breakaway and runaway gaps (follow), exhaustion gaps (fade after a fill)."""
        b, tick, a0 = self.b, self.tick, self.a0
        self._exhaustion_fills(t, out)
        if t - 1 < a0:
            return
        if b.lo[t] > b.h[t - 1]:
            d = 1
        elif b.h[t] < b.lo[t - 1]:
            d = -1
        else:
            return
        start = float(b.h[t - 1]) if d == 1 else float(b.lo[t - 1])
        recent = [g for g in self.gaps if g[1] == d and t - 20 <= g[0] < t]
        self.gaps.append((t, d))
        kind = ""
        if t - 20 >= a0:
            hh, ll = float(b.h[t - 20 : t].max()), float(b.lo[t - 20 : t].min())
            beyond = b.lo[t] > hh if d == 1 else b.h[t] < ll
            if hh - ll <= MIN_HT_ATR * atr and beyond:
                kind = "breakaway"
            else:
                sma = float(b.c[t - 20 : t].mean())
                if d * (float(b.c[t - 1]) - sma) >= MIN_HT_ATR * atr or recent:
                    kind = "exhaustion"
                elif self._donchian_recent(t, d) and self._trend_started(t, d):
                    kind = "runaway"
        if not kind:
            return
        self.counts["CP19"].detected += 1
        if kind == "exhaustion":
            self.exh.append((_Setup(level=start, side=d, p=t, ext=NAN), t))
            return
        if kind == "breakaway":
            self.breakaways.append((t, d))
            if not bool(b.rvol_ok[t]):
                return
            rng = hh - ll
            edge = hh if d == 1 else ll
            tgt = edge + d * F_TARGET * rng
        else:
            edge_px = float(b.lo[t]) if d == 1 else float(b.h[t])
            centre = (start + edge_px) / 2
            swing = [p for p in self.piv if p.kind == -d and p.ik <= t]
            tgt = centre + (centre - swing[-1].px) if swing else NAN
        geom = Geom(levels=(start, float(b.lo[t]) if d == 1 else float(b.h[t])))
        out.append(
            Signal(
                cp="CP19",
                t=t,
                d=d,
                close=float(b.c[t]),
                stop=start - d * tick,
                target=tgt,
                lt=clip_lt(20, self.daily),
                ht=abs(float(b.c[t]) - start),
                brk=start,
                far=NAN,
                ip_first=t - 1,
                atr=atr,
                sub=kind,
                geom=geom,
            )
        )

    def _exhaustion_fills(self, t: int, out: list[Signal]) -> None:
        b, tick = self.b, self.tick
        keep = []
        for st, g in self.exh:
            if t <= g:
                keep.append((st, g))
                continue
            if t - g > 5:
                continue
            d = st.side
            if d * float(b.c[t]) <= d * st.level - tick:
                ext = float(b.h[g : t + 1].max()) if d == 1 else float(b.lo[g : t + 1].min())
                swing = [p for p in self.piv if p.kind == -d and p.ip < g and p.ik <= t]
                tgt = swing[-1].px if swing else NAN
                out.append(
                    Signal(
                        cp="CP19",
                        t=t,
                        d=-d,
                        close=float(b.c[t]),
                        stop=ext + d * tick,
                        target=tgt,
                        lt=clip_lt(20, self.daily),
                        ht=abs(ext - st.level),
                        brk=st.level,
                        far=NAN,
                        ip_first=g - 1,
                        atr=float(b.atr_prev[t]),
                        sub="exhaustion",
                        geom=Geom(levels=(st.level,)),
                    )
                )
                continue
            keep.append((st, g))
        self.exh = keep

    def _donchian_recent(self, t: int, d: int) -> bool:
        b, a0 = self.b, self.a0
        for j in range(max(a0 + 20, t - 10), t):
            hh, ll = b.h[j - 20 : j].max(), b.lo[j - 20 : j].min()
            if (d == 1 and b.c[j] > hh) or (d == -1 and b.c[j] < ll):
                return True
        return False

    def _trend_started(self, t: int, d: int) -> bool:
        ev = [*self.breakaways, *self.swing_breaks]
        return any(dd == d and t - 20 <= j < t for j, dd in ev)

    def _track_swing_break(self, t: int) -> None:
        c_t = float(self.b.c[t])
        hs = [p for p in self.piv if p.kind == 1]
        ls = [p for p in self.piv if p.kind == -1]
        if hs and c_t > hs[-1].px:
            self.swing_breaks.append((t, 1))
        if ls and c_t < ls[-1].px:
            self.swing_breaks.append((t, -1))

    def _islands(self, t: int, out: list[Signal]) -> None:
        """CP20: gap 2 at bar t closes an island of 1-10 bars that shares the gap zone."""
        b, tick, a0 = self.b, self.tick, self.a0
        if t - 2 < a0:
            return
        for d in (1, -1):  # d = direction of gap 1 (+1: island top, traded short)
            if not (b.h[t] < b.lo[t - 1] if d == 1 else b.lo[t] > b.h[t - 1]):
                continue
            for a in range(t - 1, max(a0 + 1, t - 10) - 1, -1):
                g1 = b.lo[a] > b.h[a - 1] if d == 1 else b.h[a] < b.lo[a - 1]
                if not g1:
                    continue
                isl = slice(a, t)
                if d == 1:
                    if b.lo[isl].min() <= b.h[a - 1]:
                        continue
                    lo_z, hi_z = max(b.h[a - 1], b.h[t]), min(b.lo[a], b.lo[t - 1])
                else:
                    if b.h[isl].max() >= b.lo[a - 1]:
                        continue
                    lo_z, hi_z = max(b.h[a], b.h[t - 1]), min(b.lo[a - 1], b.lo[t])
                if hi_z < lo_z or a - 20 < a0:
                    continue
                if d * (b.c[a - 1] - b.c[a - 20 : a].mean()) <= 0:
                    continue
                self.counts["CP20"].detected += 1
                beyond = b.c[t] < lo_z if d == 1 else b.c[t] > hi_z
                if beyond:
                    ih, il = float(b.h[isl].max()), float(b.lo[isl].min())
                    ht = ih - il
                    stop = ih + tick if d == 1 else il - tick
                    tgt = il - ht if d == 1 else ih + ht
                    out.append(
                        Signal(
                            cp="CP20",
                            t=t,
                            d=-d,
                            close=float(b.c[t]),
                            stop=stop,
                            target=tgt,
                            lt=clip_lt(t - a + 1, self.daily),
                            ht=ht,
                            brk=float(lo_z if d == 1 else hi_z),
                            far=NAN,
                            ip_first=a,
                            atr=float(b.atr_prev[t]),
                            geom=Geom(levels=(lo_z, hi_z)),
                        )
                    )
                break

    # ----------------------------------------------------------------- levels (CP21, CP22)

    def _new_session(self, t: int) -> None:
        self.sess_state = {
            "max_c": -math.inf,
            "min_c": math.inf,
            "max_c_on": -math.inf,
            "min_c_on": math.inf,
            "max_h": -math.inf,
            "min_l": math.inf,
            "max_h_on": -math.inf,
            "min_l_on": math.inf,
        }
        self.pokes = [(st, kind) for st, kind in self.pokes if kind == "swing"]
        self.sess_open = float(self.b.o[t])
        self.levels = self._session_level_set(t)

    def _session_level_set(self, t: int) -> dict[str, list[float]]:
        """Levels of the session of bar t from the same contract: highs, lows (prior), overnight."""
        b, lev = self.b, self.lev
        k = int(b.sess[t])
        pos = self._sess_pos.get(k)
        out: dict[str, list[float]] = {"hi": [], "lo": [], "on_hi": [], "on_lo": []}
        if pos is None:
            return out
        seg = int(lev.seg[pos])
        self.sess_open = float(lev.open_px[pos])
        if pos > 0 and int(lev.seg[pos - 1]) == seg:
            if self.daily:
                prev = t - 1  # previous daily bar of the segment
                if prev >= self.a0:
                    out["hi"].append(float(b.h[prev]))
                    out["lo"].append(float(b.lo[prev]))
            else:
                out["hi"] += [float(lev.rth_h[pos - 1]), float(lev.glx_h[pos - 1])]
                out["lo"] += [float(lev.rth_l[pos - 1]), float(lev.glx_l[pos - 1])]
        wk = self._week[k]
        prior = [
            i
            for i in range(pos - 1, max(-1, pos - 12), -1)
            if int(lev.seg[i]) == seg and self._week[int(lev.sess[i])] < wk
        ]
        if prior:
            last_wk = self._week[int(lev.sess[prior[0]])]
            same = [i for i in prior if self._week[int(lev.sess[i])] == last_wk]
            if self.daily:
                days = {int(lev.sess[i]) for i in same}
                sel = np.flatnonzero(np.isin(b.sess[self.a0 : t], list(days))) + self.a0
                if len(sel):
                    out["hi"].append(float(b.h[sel].max()))
                    out["lo"].append(float(b.lo[sel].min()))
            else:
                out["hi"].append(float(np.nanmax(lev.rth_h[same])))
                out["lo"].append(float(np.nanmin(lev.rth_l[same])))
        if not self.daily:
            out["on_hi"].append(float(lev.on_h[pos]))
            out["on_lo"].append(float(lev.on_l[pos]))
        return {k: [x for x in v if math.isfinite(x)] for k, v in out.items()}

    def _after_0820(self, t: int) -> bool:
        b = self.b
        return (not self.daily) and int(b.end_off[t]) > 860

    def _session_update(self, t: int) -> None:
        b, st = self.b, self.sess_state
        c, h, lo = float(b.c[t]), float(b.h[t]), float(b.lo[t])
        st["max_c"], st["min_c"] = max(st["max_c"], c), min(st["min_c"], c)
        st["max_h"], st["min_l"] = max(st["max_h"], h), min(st["min_l"], lo)
        if self._after_0820(t):
            st["max_c_on"], st["min_c_on"] = max(st["max_c_on"], c), min(st["min_c_on"], c)
            st["max_h_on"], st["min_l_on"] = max(st["max_h_on"], h), min(st["min_l_on"], lo)

    def _grid_between(self, lo: float, hi: float) -> list[float]:
        g = self.grid
        if not (math.isfinite(lo) and math.isfinite(hi)):
            return []
        k0, k1 = math.floor(lo / g) + 1, math.ceil(hi / g) - 1
        return [k * g for k in range(k0, k1 + 1)] if k1 - k0 < 50 else []

    def _levels(self, t: int, atr: float, out: list[Signal]) -> None:
        """CP21: first close of the session beyond a fresh level, follow, stop 1 ATR, target 2R."""
        b, tick, st = self.b, self.tick, self.sess_state
        c_t, o = float(b.c[t]), self.sess_open
        on_ok = self._after_0820(t)
        for d in (1, -1):
            prior = st["max_c"] if d == 1 else st["min_c"]
            prior_on = st["max_c_on"] if d == 1 else st["min_c_on"]
            cands = [
                lv
                for lv in self.levels["hi" if d == 1 else "lo"]
                if d * o <= d * lv and d * prior < d * lv + tick <= d * c_t
            ]
            if on_ok:
                cands.extend(
                    lv
                    for lv in self.levels["on_hi" if d == 1 else "on_lo"]
                    if d * prior_on < d * lv + tick <= d * c_t
                )
            lo_g, hi_g = (o, c_t) if d == 1 else (c_t, o)
            cands.extend(
                g for g in self._grid_between(lo_g, hi_g) if d * prior < d * g + tick <= d * c_t
            )
            if not cands:
                continue
            self.counts["CP21"].detected += 1
            lv = max(cands) if d == 1 else min(cands)
            stop = lv - d * atr
            risk = abs(c_t - stop)
            out.append(
                Signal(
                    cp="CP21",
                    t=t,
                    d=d,
                    close=c_t,
                    stop=stop,
                    target=c_t + d * 2 * risk,
                    lt=clip_lt(12, self.daily),
                    ht=risk,
                    brk=lv,
                    far=NAN,
                    ip_first=t,
                    atr=atr,
                    geom=Geom(levels=(lv,)),
                )
            )

    def _failed(self, t: int, atr: float, out: list[Signal]) -> None:
        """CP22: a poke beyond a level (<= 1 ATR) that closes back inside within 3 bars: fade."""
        b, tick, st = self.b, self.tick, self.sess_state
        h_t, l_t, c_t, o = float(b.h[t]), float(b.lo[t]), float(b.c[t]), self.sess_open
        on_ok = self._after_0820(t)
        new: list[tuple[_Setup, str]] = []
        for side in (1, -1):
            ext_t = h_t if side == 1 else l_t
            prior = st["max_h"] if side == 1 else st["min_l"]
            prior_on = st["max_h_on"] if side == 1 else st["min_l_on"]
            levels = [
                lv
                for lv in self.levels["hi" if side == 1 else "lo"]
                if side * o <= side * lv and side * prior < side * lv + tick <= side * ext_t
            ]
            if on_ok:
                levels.extend(
                    lv
                    for lv in self.levels["on_hi" if side == 1 else "on_lo"]
                    if side * prior_on < side * lv + tick <= side * ext_t
                )
            lo_g, hi_g = (o, h_t) if side == 1 else (l_t, o)
            levels.extend(
                g
                for g in self._grid_between(lo_g, hi_g)
                if side * prior < side * g + tick <= side * ext_t
            )
            new.extend((_Setup(level=lv, side=side, p=t, ext=ext_t), "session") for lv in levels)
            sw = [p for p in self.piv if p.kind == side and p.ik <= t - 1]
            if sw and sw[-1].ip not in self.poked_piv and side * ext_t >= side * sw[-1].px + tick:
                pv = sw[-1]
                self.poked_piv.add(
                    pv.ip
                )  # the first poke; a setup only if the pivot is 5+ bars old
                if t - pv.ip >= 5:
                    new.append((_Setup(level=pv.px, side=side, p=t, ext=ext_t), "swing"))
        self.counts["CP22"].detected += len(new)
        best: dict[int, _Setup] = {}
        keep = []
        for setup, kind in [*self.pokes, *new]:
            side = setup.side
            setup.ext = max(setup.ext, h_t) if side == 1 else min(setup.ext, l_t)
            if side * (setup.ext - setup.level) > atr or t - setup.p > 3:
                continue
            if side * c_t <= side * setup.level - tick:
                cur = best.get(-side)
                if cur is None or side * setup.level > side * cur.level:
                    best[-side] = setup
                continue
            keep.append((setup, kind))
        self.pokes = keep
        for d, setup in best.items():
            opp = [p for p in self.piv if p.kind == d and p.ik <= t]
            tgt = opp[-1].px if opp and d * opp[-1].px > d * c_t else NAN
            out.append(
                Signal(
                    cp="CP22",
                    t=t,
                    d=d,
                    close=c_t,
                    stop=setup.ext - d * tick,
                    target=tgt,
                    lt=clip_lt(12, self.daily),
                    ht=abs(setup.ext - setup.level),
                    brk=setup.level,
                    far=NAN,
                    ip_first=setup.p,
                    atr=atr,
                    geom=Geom(levels=(setup.level,)),
                )
            )

    # ----------------------------------------------------------------- busted patterns (CP24)

    def _busts(self, t: int, out: list[Signal]) -> None:
        """CP24: a parent that moved < 0.5 Ht its way and then closes beyond its far side."""
        b, tick = self.b, self.tick
        keep = []
        for par in self.parents:
            s = par.sig
            if t <= s.t:
                keep.append(par)
                continue
            if t - s.t > s.t - s.ip_first or not math.isfinite(s.far):
                continue
            fav = float(b.h[t]) - s.brk if s.d == 1 else s.brk - float(b.lo[t])
            par.best = max(par.best, fav)
            if par.best >= 0.5 * s.ht:
                continue
            if s.d * float(b.c[t]) <= s.d * s.far - tick:
                seg = slice(s.t, t + 1)
                ext = float(b.h[seg].max()) if s.d == 1 else float(b.lo[seg].min())
                d = -s.d
                out.append(
                    Signal(
                        cp="CP24",
                        t=t,
                        d=d,
                        close=float(b.c[t]),
                        stop=ext - d * tick,
                        target=s.far + d * F_TARGET * s.ht,
                        lt=clip_lt(s.t - s.ip_first, self.daily),
                        ht=s.ht,
                        brk=s.far,
                        far=NAN,
                        ip_first=s.ip_first,
                        atr=float(b.atr_prev[t]),
                        sub=s.cp,
                        geom=s.geom,
                    )
                )
                continue
            keep.append(par)
        self.parents = keep


def _cross(hp: Pivot, su: float, lp: Pivot, sl: float) -> float:
    """Bar index where two lines meet (inf if parallel or diverging)."""
    if su == sl:
        return math.inf
    x = (lp.px - hp.px + su * hp.ip - sl * lp.ip) / (su - sl)
    return x if x > max(hp.ip, lp.ip) else math.inf
