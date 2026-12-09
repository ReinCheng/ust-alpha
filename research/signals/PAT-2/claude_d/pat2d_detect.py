# ruff: noqa: PLR0911, PLR0912, PLR0915, PLR0917
"""PAT-2 screener D: causal ATR zigzag and CP01-CP24 detectors (catalogue sections 1-3, defaults).

Every detector runs bar by bar inside one front-contract segment. At bar ``t`` it may use bar
``t``'s OHLCV (known at its close), pivots with ``known <= t`` and ``A[t]``, Wilder's ATR(14) of
bar ``t - 1`` (catalogue G1). Order inside a bar: (1) zigzag update (a pivot confirmed by bar ``t``
is usable at ``t``), (2) new pivot: pending pivot patterns are voided (G7) and rebuilt from the new
pivot set, (3) invalidation, expiry and confirmation of pending candidates on ``C[t]``,
(4) flags/pennants, rounding, gaps, islands, levels, failed breakouts. Busted patterns (CP24) are a
second pass over the confirmed parents, again bar by bar. Rulings R10-R40 in ``REPORT.md``.

A ``Signal`` is a confirmed pattern: direction, the confirmation close, the structural stop price
(already one tick beyond the structure), the target price and the time stop in bars. Whether it is
traded (window, volume filter, risk cap, open position) is decided later.
"""

import itertools
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Final

import numpy as np
import numpy.typing as npt
from pat2d_data import RTH_START_OFFSET, Bars, SessionInfo, tick_size

type FloatArray = npt.NDArray[np.float64]

PATTERNS: Final = tuple(f"CP{i:02d}" for i in range(1, 25))
K_ZZ: Final = 2.0
ATR_N: Final = 14
TAU_TOUCH: Final = 0.25
WHITE: Final = 0.6
MIN_HT_ATR: Final = 3.0
RISK_CAP_ATR: Final = 3.0
HOLD_MIN: Final = 6
HOLD_MAX: Final = 78
HOLD_MAX_DAILY: Final = 20
ROUND_STEP: Final[dict[str, float]] = {"ZT": 1 / 8, "ZF": 1 / 4, "ZN": 1 / 2, "ZB": 1.0, "UB": 1.0}
PRECEDENCE: Final[dict[str, int]] = {
    "CP01": 3,
    "CP02": 3,
    "CP05": 2,
    "CP06": 2,
    "CP03": 1,
    "CP04": 1,
    "CP23": 0,
}
BUST_PARENTS: Final = frozenset({f"CP{i:02d}" for i in range(1, 11)} | {"CP13", "CP14", "CP15"})
VOLUME_ON: Final = frozenset(("CP02", "CP11", "CP12", "CP16"))  # CP19 breakaway only
EPS: Final = 1e-9


# ------------------------------------------------------------------------------- primitives


def wilder_atr_prev(h: FloatArray, lo: FloatArray, c: FloatArray, n: int = ATR_N) -> FloatArray:
    """``A[t]`` = Wilder ATR(n) of bar ``t - 1`` within one segment (NaN for ``t <= n - 1``).

    True range of the first bar is its high-low range; ATR(n) first exists at bar ``n - 1`` (mean of
    the first ``n`` true ranges) and is then smoothed with weight ``1 / n``.
    """
    m = len(c)
    out = np.full(m, np.nan)
    if m < n + 1:
        return out
    tr = np.empty(m)
    tr[0] = h[0] - lo[0]
    prev = c[:-1]
    tr[1:] = np.maximum(h[1:] - lo[1:], np.maximum(np.abs(h[1:] - prev), np.abs(lo[1:] - prev)))
    atr = np.full(m, np.nan)
    atr[n - 1] = tr[:n].mean()
    for i in range(n, m):
        atr[i] = (atr[i - 1] * (n - 1) + tr[i]) / n
    out[1:] = atr[:-1]
    return out


@dataclass(frozen=True, slots=True)
class Pivot:
    """A confirmed swing point: +1 high / -1 low, its price, extreme bar and confirmation bar."""

    kind: int
    price: float
    t: int
    known: int


class ZigZag:
    """ATR zigzag on highs and lows with the two-time rule (catalogue G1; ruling R10).

    The reversal test at bar ``t`` compares bar ``t``'s low (high) with the running extreme through
    ``t - 1``; only if it does not reverse does bar ``t`` extend the extreme. A confirmed pivot is
    never changed.
    """

    def __init__(self, h: FloatArray, lo: FloatArray, a: FloatArray, k: float = K_ZZ) -> None:
        self.h, self.lo, self.a, self.k = h, lo, a, k
        self.state = 0  # 0 undetermined, +1 up leg (tracking a high), -1 down leg
        self.hi = -math.inf
        self.hi_t = -1
        self.lo_ = math.inf
        self.lo_t = -1
        self.pivots: list[Pivot] = []

    @property
    def extreme(self) -> tuple[float, int]:
        """Running extreme of the current leg and its bar (``state`` != 0)."""
        return (self.hi, self.hi_t) if self.state == 1 else (self.lo_, self.lo_t)

    def _confirm_high(self, t: int) -> Pivot:
        p = Pivot(1, self.hi, self.hi_t, t)
        self.pivots.append(p)
        seg = self.lo[self.hi_t + 1 : t + 1]
        j = int(np.argmin(seg))
        self.lo_, self.lo_t = float(seg[j]), self.hi_t + 1 + j
        self.state = -1
        return p

    def _confirm_low(self, t: int) -> Pivot:
        p = Pivot(-1, self.lo_, self.lo_t, t)
        self.pivots.append(p)
        seg = self.h[self.lo_t + 1 : t + 1]
        j = int(np.argmax(seg))
        self.hi, self.hi_t = float(seg[j]), self.lo_t + 1 + j
        self.state = 1
        return p

    def update(self, t: int) -> Pivot | None:
        """Process bar ``t``; return the pivot it confirms, if any."""
        a = self.a[t]
        h, lo = float(self.h[t]), float(self.lo[t])
        if not math.isfinite(a):
            return None
        if self.hi_t < 0:  # first bar with an ATR
            self.hi, self.hi_t, self.lo_, self.lo_t = h, t, lo, t
            return None
        d = self.k * a
        if self.state == 0:
            up = h >= self.lo_ + d  # confirms the running low
            dn = lo <= self.hi - d  # confirms the running high
            if up and dn:
                up, dn = (self.lo_t < self.hi_t), (self.hi_t <= self.lo_t)
            if up:
                return self._confirm_low(t)
            if dn:
                return self._confirm_high(t)
            if h > self.hi:
                self.hi, self.hi_t = h, t
            if lo < self.lo_:
                self.lo_, self.lo_t = lo, t
            return None
        if self.state == 1:
            if lo <= self.hi - d:
                return self._confirm_high(t)
            if h > self.hi:
                self.hi, self.hi_t = h, t
            return None
        if h >= self.lo_ + d:
            return self._confirm_low(t)
        if lo < self.lo_:
            self.lo_, self.lo_t = lo, t
        return None


@dataclass(frozen=True, slots=True)
class Line:
    """Straight line ``p0 + slope (t - t0)`` with an optional floor (max) or cap (min)."""

    t0: float
    p0: float
    slope: float = 0.0
    floor: float = math.nan
    cap: float = math.nan

    def at(self, t: float) -> float:
        """Value at bar ``t``."""
        v = self.p0 + self.slope * (t - self.t0)
        if not math.isnan(self.floor):
            v = max(v, self.floor)
        if not math.isnan(self.cap):
            v = min(v, self.cap)
        return v

    @staticmethod
    def through(p: Pivot, q: Pivot) -> Line:
        """Line through two pivots (extreme bars and prices)."""
        return Line(p.t, p.price, (q.price - p.price) / (q.t - p.t))

    @staticmethod
    def flat(p: float) -> Line:
        """Horizontal line."""
        return Line(0.0, p, 0.0)


@dataclass(frozen=True, slots=True)
class Side:
    """One breakout side of a candidate: direction, boundary, stop, target rule, bust line."""

    direction: int
    line: Line
    stop: float
    ht: float  # measured move from the boundary at confirmation (if ``target`` is NaN)
    target: float = math.nan  # explicit target price
    bust: Line | None = None  # opposite side of the pattern (CP24)


@dataclass(slots=True)
class Cand:
    """A detected, not yet confirmed pivot pattern."""

    pattern: str
    sub: str
    sides: list[Side]
    created: int
    expire: int
    first_t: int
    pivots: list[Pivot]
    apex: float = math.inf
    inv_hi: float = math.inf  # close above voids
    inv_lo: float = -math.inf  # close below voids
    hold_fixed: int = 0
    void_kinds: tuple[int, ...] = (1, -1)
    lines: list[Line] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class Signal:
    """A confirmed pattern (H1 direction) with its stop, target and time stop."""

    pattern: str
    sub: str
    t: int
    direction: int
    close: float
    atr: float
    stop: float
    target: float
    hold: int
    ht: float
    vol_ok: bool
    first_t: int
    breakout: float
    pivots: tuple[tuple[int, float], ...] = ()
    lines: tuple[Line, ...] = ()
    bust: Line | None = None


@dataclass(slots=True)
class Counts:
    """Detected and confirmed counts per pattern (and per sub-type)."""

    detected: dict[str, int] = field(default_factory=dict)
    sub_detected: dict[str, int] = field(default_factory=dict)

    def add(self, pattern: str, sub: str = "", n: int = 1) -> None:
        """Count ``n`` detections of ``pattern`` (and of ``pattern:sub``)."""
        self.detected[pattern] = self.detected.get(pattern, 0) + n
        if sub:
            key = f"{pattern}:{sub}"
            self.sub_detected[key] = self.sub_detected.get(key, 0) + n


# ------------------------------------------------------------------------------- context


@dataclass(frozen=True, slots=True)
class Seg:
    """Arrays of one segment (local bar index 0..n-1) and what the detectors need."""

    root: str
    daily: bool
    o: FloatArray
    h: FloatArray
    lo: FloatArray
    c: FloatArray
    rvol: FloatArray
    a: FloatArray
    tick: FloatArray
    sess: npt.NDArray[np.int64]
    close_off: npt.NDArray[np.int64]  # minutes from the session's 18:00 to the bar close
    info_open: FloatArray  # first open of each session (session index)


def clamp_hold(bars: int, daily: bool) -> int:
    """Time stop in bars: at least 6, at most 78 (daily: 20, catalogue 3.4)."""
    return int(min(max(bars, HOLD_MIN), HOLD_MAX_DAILY if daily else HOLD_MAX))


def touches(pivs: Sequence[Pivot], line: Line, tol: float) -> bool:
    """All pivots lie within ``tol`` of the line."""
    return all(abs(p.price - line.at(p.t)) <= tol + EPS for p in pivs)


def white_space(pivs: Sequence[Pivot], upper: Line, lower: Line) -> bool:
    """G2: every leg between consecutive pivots covers >= 60% of the lines' distance at its end."""
    for p, q in itertools.pairwise(pivs):
        width = upper.at(q.t) - lower.at(q.t)
        if width > 0 and abs(q.price - p.price) < WHITE * width - EPS:
            return False
    return True


def pokes(s: Seg, a: int, b: int, upper: Line, lower: Line) -> int:
    """Closes strictly outside the lines on bars ``a..b`` (G2 allows one)."""
    n = 0
    for j in range(a, b + 1):
        cj = float(s.c[j])
        if cj > upper.at(j) + EPS or cj < lower.at(j) - EPS:
            n += 1
    return n


def apex_of(upper: Line, lower: Line) -> float:
    """Bar where two converging lines meet (inf if they do not converge ahead)."""
    ds = lower.slope - upper.slope
    if ds <= 0:
        return math.inf
    return upper.t0 + (upper.p0 - lower.at(upper.t0)) / ds


def prior_extreme(s: Seg, t_first: int, span: int, kind: int) -> float:
    """Lowest low (kind +1, tops) or highest high before ``t_first`` over ``span`` bars."""
    a = max(0, t_first - span)
    if a >= t_first:
        return math.nan
    return float(s.lo[a:t_first].min()) if kind == 1 else float(s.h[a:t_first].max())


def expiry(created: int, first_t: int) -> int:
    """G7: confirm within max(3, L/2) bars of the last pivot's confirmation."""
    return created + max(3, (created - first_t) // 2)


def quad_fit(y: FloatArray) -> tuple[float, float, float]:
    """Quadratic fit on 0..n-1: curvature c2, R^2 and the vertex position as a share of the span."""
    n = len(y)
    x = np.arange(n, dtype=float)
    coef = np.polyfit(x, y, 2)
    fit = np.polyval(coef, x)
    ss = float(((y - y.mean()) ** 2).sum())
    r2 = 1.0 - float(((y - fit) ** 2).sum()) / ss if ss > 0 else 0.0
    c2, c1 = float(coef[0]), float(coef[1])
    vert = (-c1 / (2 * c2)) / (n - 1) if c2 != 0 and n > 1 else math.nan
    return c2, r2, vert


def ols(y: FloatArray) -> tuple[float, float]:
    """Slope and intercept of y on 0..n-1."""
    x = np.arange(len(y), dtype=float)
    xm = x.mean()
    sxx = float(((x - xm) ** 2).sum())
    slope = float(((x - xm) * (y - y.mean())).sum()) / sxx if sxx > 0 else 0.0
    return slope, float(y.mean()) - slope * xm


# ------------------------------------------------------------------------------- pivot patterns


def build_hs(piv: Sequence[Pivot], t: int, s: Seg, top: bool) -> list[Cand]:
    """CP01 (top) / CP02 (inverse) head-and-shoulders."""
    if len(piv) < 5:
        return []
    ls, t1, hd, t2, rs = piv[-5:]
    k = 1 if top else -1
    if rs.kind != k:
        return []
    a = float(s.a[t])
    neck = Line.through(t1, t2)
    ht = k * (hd.price - neck.at(hd.t))
    if not (k * hd.price > k * ls.price and k * hd.price > k * rs.price) or ht < MIN_HT_ATR * a:
        return []
    sh = (k * (ls.price - neck.at(ls.t)) + k * (rs.price - neck.at(rs.t))) / 2
    if not 0.25 * ht <= sh <= 0.70 * ht:
        return []
    if abs(ls.price - rs.price) > 0.3 * ht or abs(t1.price - t2.price) > 0.3 * ht:
        return []
    gaps = np.diff([p.t for p in piv[-5:]]).astype(float)
    if (gaps > 2.2 * gaps.mean()).any():
        return []
    span = rs.t - ls.t
    if not 10 <= span <= 63:
        return []
    ext = prior_extreme(s, ls.t, span, k)
    if not math.isfinite(ext) or k * (ls.price - ext) < ht:
        return []
    tick = float(s.tick[t])
    line = (
        Line(neck.t0, neck.p0, neck.slope, floor=t2.price)
        if top
        else Line(neck.t0, neck.p0, neck.slope, cap=t2.price)
    )
    side = Side(-k, line, rs.price + k * tick, ht, bust=Line.flat(hd.price))
    pat = "CP01" if top else "CP02"
    return [
        Cand(
            pat,
            "top" if top else "bottom",
            [side],
            t,
            expiry(t, ls.t),
            ls.t,
            list(piv[-5:]),
            inv_hi=hd.price if top else math.inf,
            inv_lo=-math.inf if top else hd.price,
            lines=[neck],
        )
    ]


def build_double(piv: Sequence[Pivot], t: int, s: Seg, top: bool) -> list[Cand]:
    """CP03 (double top) / CP04 (double bottom)."""
    if len(piv) < 3:
        return []
    p1, v, p2 = piv[-3:]
    k = 1 if top else -1
    if p2.kind != k:
        return []
    a = float(s.a[t])
    d = min(k * p1.price, k * p2.price) - k * v.price
    if d < MIN_HT_ATR * a or abs(p1.price - p2.price) > 0.3 * d:
        return []
    sep = p2.t - p1.t
    if not 10 <= sep <= 63:
        return []
    ext = prior_extreme(s, p1.t, sep, k)
    if not math.isfinite(ext) or k * (p1.price - ext) < d:
        return []
    far = k * max(k * p1.price, k * p2.price)
    ht = k * (far - v.price)
    tick = float(s.tick[t])
    side = Side(-k, Line.flat(v.price), far + k * tick, ht, bust=Line.flat(far))
    return [
        Cand(
            "CP03" if top else "CP04",
            "top" if top else "bottom",
            [side],
            t,
            expiry(t, p1.t),
            p1.t,
            list(piv[-3:]),
            inv_hi=far if top else math.inf,
            inv_lo=-math.inf if top else far,
        )
    ]


def build_triple(piv: Sequence[Pivot], t: int, s: Seg, top: bool) -> list[Cand]:
    """CP05 (triple top) / CP06 (triple bottom)."""
    if len(piv) < 5:
        return []
    w = list(piv[-5:])
    k = 1 if top else -1
    if w[-1].kind != k:
        return []
    pk = np.array([k * w[i].price for i in (0, 2, 4)])
    vk = np.array([k * w[i].price for i in (1, 3)])
    a = float(s.a[t])
    d = float(pk.mean() - vk.min())
    if d < MIN_HT_ATR * a or (np.abs(pk - pk.mean()) > 0.3 * d + EPS).any():
        return []
    if pk[1] - max(pk[0], pk[2]) > 0.3 * d:
        return []
    span = w[4].t - w[0].t
    if not 10 <= span <= 63:
        return []
    ext = prior_extreme(s, w[0].t, span, k)
    if not math.isfinite(ext) or k * (w[0].price - ext) < d:
        return []
    bound = k * float(vk.min())
    far = k * float(pk.max())
    ht = float(pk.max() - vk.min())
    tick = float(s.tick[t])
    side = Side(-k, Line.flat(bound), far + k * tick, ht, bust=Line.flat(far))
    return [
        Cand(
            "CP05" if top else "CP06",
            "top" if top else "bottom",
            [side],
            t,
            expiry(t, w[0].t),
            w[0].t,
            w,
            inv_hi=far if top else math.inf,
            inv_lo=-math.inf if top else far,
        )
    ]


def _split(w: Sequence[Pivot]) -> tuple[list[Pivot], list[Pivot]]:
    return [p for p in w if p.kind == 1], [p for p in w if p.kind == -1]


def _strict(ps: Sequence[Pivot], up: bool) -> bool:
    pr = [p.price for p in ps]
    return all((b > a) if up else (b < a) for a, b in itertools.pairwise(pr))


def _boundary_cand(
    pattern: str,
    sub: str,
    w: list[Pivot],
    t: int,
    sides: list[Side],
    upper: Line,
    lower: Line,
    apex: float = math.inf,
) -> Cand:
    return Cand(
        pattern, sub, sides, t, expiry(t, w[0].t), w[0].t, w, apex=apex, lines=[upper, lower]
    )


def build_boundary(piv: Sequence[Pivot], t: int, s: Seg, pattern: str) -> list[Cand]:
    """CP07-CP10, CP13-CP15: the largest window of the last 9..5 pivots that fits (ruling R16)."""
    a = float(s.a[t])
    tick = float(s.tick[t])
    tol = TAU_TOUCH * a
    for n in range(min(9, len(piv)), 4, -1):
        w = list(piv[-n:])
        hs, ls = _split(w)
        if len(hs) < 2 or len(ls) < 2:
            continue
        span = w[-1].t - w[0].t
        c = _fit_boundary(pattern, w, hs, ls, span, a, tol, tick, t, s)
        if c is not None:
            return [c]
    return []


def _fit_boundary(
    pattern: str,
    w: list[Pivot],
    hs: list[Pivot],
    ls: list[Pivot],
    span: int,
    a: float,
    tol: float,
    tick: float,
    t: int,
    s: Seg,
) -> Cand | None:
    hmax, lmin = max(p.price for p in hs), min(p.price for p in ls)
    match pattern:
        case "CP07":  # ascending triangle: flat top, rising lows
            if not 10 <= span <= 63 or any(hmax - p.price > tol for p in hs):
                return None
            lower = Line.through(ls[0], ls[-1])
            if lower.slope <= 0 or not _strict(ls, True) or not touches(ls, lower, tol):
                return None
            upper = Line.flat(hmax)
            ht = hmax - lmin
            sides = [
                Side(1, upper, ls[-1].price - tick, ht, bust=lower),
                Side(-1, lower, hmax + tick, ht, bust=upper),
            ]
            sub = "asc"
        case "CP08":  # descending triangle: flat bottom, falling highs
            if not 10 <= span <= 63 or any(p.price - lmin > tol for p in ls):
                return None
            upper = Line.through(hs[0], hs[-1])
            if upper.slope >= 0 or not _strict(hs, False) or not touches(hs, upper, tol):
                return None
            lower = Line.flat(lmin)
            ht = hmax - lmin
            sides = [
                Side(1, upper, lmin - tick, ht, bust=lower),
                Side(-1, lower, hs[-1].price + tick, ht, bust=upper),
            ]
            sub = "desc"
        case "CP09":  # symmetrical triangle
            if not 15 <= span <= 63 or not (_strict(hs, False) and _strict(ls, True)):
                return None
            upper, lower = Line.through(hs[0], hs[-1]), Line.through(ls[0], ls[-1])
            if not (upper.slope < 0 < lower.slope):
                return None
            if not (touches(hs, upper, tol) and touches(ls, lower, tol)):
                return None
            ht = hs[0].price - ls[0].price
            sides = [
                Side(1, upper, ls[-1].price - tick, ht, bust=lower),
                Side(-1, lower, hs[-1].price + tick, ht, bust=upper),
            ]
            sub = "sym"
        case "CP10":  # rectangle
            if not 15 <= span <= 126:
                return None
            mh = float(np.mean([p.price for p in hs]))
            ml = float(np.mean([p.price for p in ls]))
            ht = mh - ml
            if ht < MIN_HT_ATR * a or min(p.price for p in hs) <= max(p.price for p in ls):
                return None
            band = 0.15 * ht + EPS
            if any(abs(p.price - mh) > band for p in hs) or any(
                abs(p.price - ml) > band for p in ls
            ):
                return None
            upper, lower = Line.flat(hmax), Line.flat(lmin)
            mid = (mh + ml) / 2
            sides = [
                Side(1, upper, mid - tick, ht, bust=lower),
                Side(-1, lower, mid + tick, ht, bust=upper),
            ]
            sub = "rect"
        case "CP13" | "CP14":  # rising / falling wedge
            if not 15 <= span <= 126:
                return None
            upper, lower = Line.through(hs[0], hs[-1]), Line.through(ls[0], ls[-1])
            rising = pattern == "CP13"
            ok = (lower.slope > upper.slope > 0) if rising else (upper.slope < lower.slope < 0)
            if not ok or not (touches(hs, upper, tol) and touches(ls, lower, tol)):
                return None
            ht = hmax - lmin
            if rising:
                sides = [
                    Side(-1, lower, hs[-1].price + tick, ht, target=lmin, bust=upper),
                    Side(1, upper, ls[-1].price - tick, ht, bust=lower),
                ]
            else:
                sides = [
                    Side(1, upper, ls[-1].price - tick, ht, target=hmax, bust=lower),
                    Side(-1, lower, hs[-1].price + tick, ht, bust=upper),
                ]
            sub = "rising" if rising else "falling"
        case "CP15":  # broadening
            if not 10 <= span <= 63 or not (_strict(hs, True) and _strict(ls, False)):
                return None
            upper, lower = Line.through(hs[0], hs[-1]), Line.through(ls[0], ls[-1])
            if not (touches(hs, upper, tol) and touches(ls, lower, tol)):
                return None
            ht = hmax - lmin
            sides = [
                Side(1, Line.flat(hmax), ls[-1].price - tick, ht, bust=Line.flat(lmin)),
                Side(-1, Line.flat(lmin), hs[-1].price + tick, ht, bust=Line.flat(hmax)),
            ]
            sub = "broad"
        case _:
            return None
    if not white_space(w, upper, lower) or pokes(s, w[0].t, t, upper, lower) > 1:
        return None
    apex = (
        apex_of(upper, lower) if pattern in {"CP07", "CP08", "CP09", "CP13", "CP14"} else math.inf
    )
    if apex <= t:
        return None
    return _boundary_cand(pattern, sub, w, t, sides, upper, lower, apex)


def build_channel(piv: Sequence[Pivot], t: int, s: Seg) -> list[Cand]:
    """CP18 mode A: break of the main trendline of an up (down) channel (ruling R19)."""
    out: list[Cand] = []
    a = float(s.a[t])
    tol = TAU_TOUCH * a
    tick = float(s.tick[t])
    for kind in (-1, 1):  # trend pivots: lows (up channel) or highs (down channel)
        idx = [i for i, p in enumerate(piv) if p.kind == kind]
        if len(idx) < 3:
            continue
        w = list(piv[idx[-3] :])
        tr = [piv[i] for i in idx[-3:]]
        if not _strict(tr, kind == -1):
            continue
        line = Line.through(tr[1], tr[2])
        if (kind == -1 and line.slope <= 0) or (kind == 1 and line.slope >= 0):
            continue
        if abs(tr[0].price - line.at(tr[0].t)) > tol:
            continue
        opp = [p for p in w if p.kind == -kind]
        if len(opp) < 2:
            continue
        offs = [p.price - line.at(p.t) for p in opp]
        off = max(offs) if kind == -1 else min(offs)
        chan = Line(line.t0, line.p0 + off, line.slope)
        if sum(abs(p.price - chan.at(p.t)) <= tol for p in opp) < 2:
            continue
        span = w[-1].t - w[0].t
        if not 15 <= span <= 126:
            continue
        width = abs(off)
        last_opp = opp[-1].price
        if kind == -1:  # up channel: short the break of the rising trendline
            side = Side(-1, line, last_opp + tick, width)
        else:
            side = Side(1, line, last_opp - tick, width)
        out.append(
            Cand(
                "CP18",
                "up" if kind == -1 else "down",
                [side],
                t,
                expiry(t, w[0].t),
                w[0].t,
                w,
                lines=[line, chan],
            )
        )
    return out


def build_swing(piv: Sequence[Pivot], t: int, s: Seg) -> list[Cand]:
    """CP23 reversal: break of the last swing low in an uptrend state (mirror for downtrends)."""
    if len(piv) < 4:
        return []
    w = list(piv[-4:])
    hs, ls = _split(w)
    tick = float(s.tick[t])
    hold = 2 * (w[-1].t - w[-2].t)
    h1, h2 = hs[0].price, hs[1].price
    l1, l2 = ls[0].price, ls[1].price
    rng = h2 - l2
    if h2 > h1 and l2 > l1:
        side = Side(-1, Line.flat(l2), h2 + tick, rng)
        sub = "up"
    elif h2 < h1 and l2 < l1:
        side = Side(1, Line.flat(h2), l2 - tick, rng)
        sub = "down"
    else:
        return []
    return [Cand("CP23", sub, [side], t, expiry(t, w[0].t), w[0].t, w, hold_fixed=hold)]


def build_cup(piv: Sequence[Pivot], t: int, s: Seg) -> list[Cand]:
    """CP16 cup (rims highs) or inverted cup; the handle is checked while pending (ruling R20)."""
    if len(piv) < 3:
        return []
    rl, bt, rr = piv[-3:]
    k = rr.kind
    a = float(s.a[t])
    d = min(k * rl.price, k * rr.price) - k * bt.price
    if d < MIN_HT_ATR * a or abs(rr.price - rl.price) > 0.3 * d:
        return []
    cup = rr.t - rl.t
    if not 30 <= cup <= 126:
        return []
    ext = prior_extreme(s, rl.t, cup, k)
    adv = k * (rl.price - ext) if math.isfinite(ext) else math.nan
    if not (adv > 0 and d <= 0.5 * adv):
        return []
    c2, r2, vert = quad_fit(s.c[rl.t : rr.t + 1].astype(float))
    if not (k * c2 > 0 and r2 >= 0.6 and 0.2 <= vert <= 0.8):
        return []
    side = Side(
        k,
        Line.flat(rr.price),
        math.nan,
        k * (rr.price - bt.price),
        target=rr.price + (rr.price - bt.price),
    )
    cand = Cand(
        "CP16",
        "cup" if k == 1 else "inverted",
        [side],
        t,
        rr.t + cup // 4 + 1,
        rl.t,
        [rl, bt, rr],
        void_kinds=(k,),
    )
    cand.inv_lo = bt.price + 0.5 * d if k == 1 else -math.inf  # handle must stay in the upper half
    cand.inv_hi = bt.price - 0.5 * d if k == -1 else math.inf
    return [cand]


# ------------------------------------------------------------------------------- segment scan


@dataclass(slots=True)
class _Pole:
    direction: int
    p0: float
    t0: int
    p1: float
    t1: int
    mag: float
    done: set[str] = field(default_factory=set)
    seen: set[str] = field(default_factory=set)


@dataclass(slots=True)
class _Setup:
    level: float
    direction: int  # -1: resistance poked from below (fade short); +1 support
    t0: int
    ext: float
    key: tuple[object, ...]


class SegmentScanner:
    """Runs every detector over one segment; collects ``Signal`` objects and counts."""

    def __init__(
        self,
        s: Seg,
        info: SessionInfo,
        sessions: Sequence[date],
        sess_inst: npt.NDArray[np.int64],
    ) -> None:
        self.s = s
        self.info = info
        self.sessions = sessions
        self.inst_of = sess_inst
        self.inst = int(sess_inst[int(s.sess[0])])
        self.zz = ZigZag(s.h, s.lo, s.a)
        self.pending: list[Cand] = []
        self.poles: list[_Pole] = []
        self.pole_keys: set[int] = set()
        self.used_lips: set[int] = set()
        self.signals: list[Signal] = []
        self.counts = Counts()
        self.consumed: dict[int, set[object]] = {}
        self.setups: list[_Setup] = []
        self.setup_keys: set[tuple[object, ...]] = set()
        self.exh: list[tuple[int, int, float, float]] = []  # gap bar, dir, gap start, post extreme
        self.gaps: list[tuple[int, int, str]] = []  # bar, direction, type
        self.swing_breaks: list[tuple[int, int]] = []

    # ---- helpers
    def _emit(self, cand: Cand, side: Side, t: int) -> None:
        s = self.s
        b = side.line.at(t)
        target = side.target if math.isfinite(side.target) else b + side.direction * side.ht
        stop = side.stop
        if cand.pattern == "CP16":  # handle extreme
            hb = slice(cand.pivots[-1].t + 1, t)
            if side.direction == 1:
                stop = float(s.lo[hb].min()) - float(s.tick[t])
            else:
                stop = float(s.h[hb].max()) + float(s.tick[t])
        hold = cand.hold_fixed or t - cand.first_t
        vol_ok = cand.pattern not in VOLUME_ON or bool(s.rvol[t] >= 1.5)
        self.signals.append(
            Signal(
                cand.pattern,
                cand.sub,
                t,
                side.direction,
                float(s.c[t]),
                float(s.a[t]),
                stop,
                target,
                clamp_hold(hold, s.daily),
                side.ht,
                vol_ok,
                cand.first_t,
                b,
                tuple((p.t, p.price) for p in cand.pivots),
                tuple(cand.lines),
                side.bust,
            )
        )

    def _new_pivot_cands(self, t: int) -> list[Cand]:
        piv = self.zz.pivots
        s = self.s
        out: list[Cand] = []
        for top in (True, False):
            out += build_hs(piv, t, s, top)
            out += build_double(piv, t, s, top)
            out += build_triple(piv, t, s, top)
        for pat in ("CP07", "CP08", "CP09", "CP10", "CP13", "CP14", "CP15"):
            out += build_boundary(piv, t, s, pat)
        out += build_channel(piv, t, s)
        out += build_swing(piv, t, s)
        out += build_cup(piv, t, s)
        return out

    def _pending(self, t: int) -> None:
        s = self.s
        c = float(s.c[t])
        tick = float(s.tick[t])
        keep: list[Cand] = []
        for cand in self.pending:
            if cand.pattern == "CP16":
                if self._cup_step(cand, t):
                    keep.append(cand)
                continue
            if c > cand.inv_hi or c < cand.inv_lo or t > cand.expire or t > cand.apex:
                continue
            hit = None
            for side in cand.sides:
                b = side.line.at(t)
                if (side.direction == 1 and c >= b + tick - EPS) or (
                    side.direction == -1 and c <= b - tick + EPS
                ):
                    hit = side
                    break
            if hit is None:
                keep.append(cand)
            else:
                self._emit(cand, hit, t)
        self.pending = keep

    def _cup_step(self, cand: Cand, t: int) -> bool:
        """Handle rules; returns True while the cup stays pending."""
        s = self.s
        rr = cand.pivots[-1]
        nh = t - 1 - rr.t
        if t > cand.expire or nh > (rr.t - cand.first_t) // 4:
            return False
        side = cand.sides[0]
        k = side.direction
        if nh >= 1:
            hb = slice(rr.t + 1, t)
            if k == 1 and float(s.lo[hb].min()) < cand.inv_lo:
                return False
            if k == -1 and float(s.h[hb].max()) > cand.inv_hi:
                return False
        c = float(s.c[t])
        tick = float(s.tick[t])
        if nh >= 3 and k * c >= k * rr.price + tick - EPS:
            self._emit(cand, side, t)
            return False
        return True

    # ---- flags and pennants (CP11, CP12)
    def _poles(self, t: int) -> None:
        s = self.s
        zz = self.zz
        a = float(s.a[t])
        if zz.state != 0 and zz.pivots and math.isfinite(a):
            ext, ext_t = zz.extreme
            p0 = zz.pivots[-1]
            if t - 1 - ext_t >= 4 and ext_t not in self.pole_keys and p0.known <= t:
                self.pole_keys.add(ext_t)
                d = zz.state
                mag = d * (ext - p0.price)
                if mag >= 4.0 * a and 0 < ext_t - p0.t <= 15:
                    self.poles.append(_Pole(d, p0.price, p0.t, ext, ext_t, mag))
        self.poles = [pole for pole in self.poles if self._flag_step(pole, t)]

    def _flag_step(self, pole: _Pole, t: int) -> bool:
        s = self.s
        nf = t - 1 - pole.t1
        if nf > 15 or len(pole.done) == 2:
            return False
        fb = slice(pole.t1 + 1, t)
        fh, fl, fc = s.h[fb], s.lo[fb], s.c[fb]
        d = pole.direction
        c = float(s.c[t])
        tick = float(s.tick[t])
        a = float(s.a[t])
        if d == 1:
            if float(fh.max()) > pole.p1 or pole.p1 - float(fl.min()) > 0.5 * pole.mag:
                return False
            if c < float(fl.min()):
                return False
        else:
            if float(fl.min()) < pole.p1 or float(fh.max()) - pole.p1 > 0.5 * pole.mag:
                return False
            if c > float(fh.max()):
                return False
        if nf < 4 or not math.isfinite(a):
            return True
        sh, ih = ols(fh.astype(float))
        sl, il = ols(fl.astype(float))
        x = np.arange(nf, dtype=float)
        up_fit, lo_fit = ih + sh * x, il + sl * x
        tight = bool(((fc <= up_fit + EPS) & (fc >= lo_fit - EPS)).all())
        height_ok = float(fh.max() - fl.min()) <= 0.5 * pole.mag
        flat = 0.05 * a
        shapes: dict[str, bool] = {}
        parallel = abs(sh - sl) <= 0.3 * max(abs(sh), abs(sl)) or (
            abs(sh) <= flat and abs(sl) <= flat
        )
        tilt = (sh <= flat and sl <= flat) if d == 1 else (sh >= -flat and sl >= -flat)
        shapes["CP11"] = parallel and tilt and tight and height_ok
        rs, _ = ols((fh - fl).astype(float))
        shapes["CP12"] = sh < 0 < sl and rs < 0 and tight and height_ok
        for pat, ok in shapes.items():
            if not ok or pat in pole.done:
                continue
            if pat not in pole.seen:
                pole.seen.add(pat)
                self.counts.add(pat, "bull" if d == 1 else "bear")
            b = (ih + sh * nf) if d == 1 else (il + sl * nf)  # line extended to bar t
            if (d == 1 and c >= b + tick - EPS) or (d == -1 and c <= b - tick + EPS):
                pole.done.add(pat)
                stop = float(fl.min()) - tick if d == 1 else float(fh.max()) + tick
                self.signals.append(
                    Signal(
                        pat,
                        "bull" if d == 1 else "bear",
                        t,
                        d,
                        c,
                        a,
                        stop,
                        b + d * pole.mag,
                        clamp_hold(t - pole.t0, s.daily),
                        pole.mag,
                        bool(s.rvol[t] >= 1.5),
                        pole.t0,
                        b,
                        ((pole.t0, pole.p0), (pole.t1, pole.p1)),
                        (Line(pole.t1 + 1, ih, sh), Line(pole.t1 + 1, il, sl)),
                    )
                )
        return True

    # ---- rounding (CP17)
    def _rounding(self, t: int) -> None:
        s = self.s
        c = float(s.c[t])
        tick = float(s.tick[t])
        piv = self.zz.pivots
        for lip in reversed(piv):
            if lip.known > t:
                continue
            span = t - 1 - lip.t
            if span > 126:
                break
            if span < 30 or lip.t in self.used_lips:
                continue
            body = slice(lip.t, t)
            closes = s.c[lip.t + 1 : t]
            if lip.kind == 1:  # rounding bottom: break above the left lip
                if not (
                    c >= lip.price + tick - EPS and float(closes.max()) < lip.price + tick - EPS
                ):
                    continue
                sig = self._round_shape(lip, t, body, bottom=True, direction=1)
            else:  # rounding top: two-way
                hmax = float(s.h[body].max())
                if c <= lip.price - tick + EPS and float(closes.min()) > lip.price - tick + EPS:
                    sig = self._round_shape(lip, t, body, bottom=False, direction=-1)
                elif c >= hmax + tick - EPS:
                    sig = self._round_shape(lip, t, body, bottom=False, direction=1)
                else:
                    continue
            if sig:
                self.used_lips.add(lip.t)
                return

    def _round_shape(
        self, lip: Pivot, t: int, body: slice, *, bottom: bool, direction: int
    ) -> bool:
        s = self.s
        y = s.c[body].astype(float)
        c2, r2, vert = quad_fit(y)
        if not ((c2 > 0) if bottom else (c2 < 0)) or r2 < 0.7 or not 1 / 3 <= vert <= 2 / 3:
            return False
        tick = float(s.tick[t])
        if bottom:
            lmin = float(s.lo[body].min())
            ht = lip.price - lmin
            share = float((y <= lmin + 0.25 * ht).mean())
        else:
            hmax = float(s.h[body].max())
            ht = hmax - lip.price
            share = float((y >= hmax - 0.25 * ht).mean())
        if share < 0.25 or ht <= 0:
            return False
        mid = (lip.t + t - 1) / 2
        want = -1 if direction == 1 else 1
        right = [p for p in self.zz.pivots if p.kind == want and p.t >= mid and p.known <= t]
        stop = right[-1].price - direction * tick if right else math.nan
        if bottom:
            b, target = lip.price, lip.price + ht
        elif direction == -1:
            b, target = lip.price, lip.price - ht
        else:
            b = float(s.h[body].max())
            target = b + ht
        self.counts.add("CP17", "bottom" if bottom else "top")
        self.signals.append(
            Signal(
                "CP17",
                "bottom" if bottom else "top",
                t,
                direction,
                float(s.c[t]),
                float(s.a[t]),
                stop,
                target,
                clamp_hold(t - lip.t, s.daily),
                ht,
                True,
                lip.t,
                b,
                ((lip.t, lip.price),),
                (),
            )
        )
        return True

    # ---- gaps (CP19) and islands (CP20)
    def _gaps(self, t: int) -> None:
        s = self.s
        if t < 21:
            return
        a = float(s.a[t])
        if not math.isfinite(a):
            return
        h, lo, c = s.h, s.lo, s.c
        tick = float(s.tick[t])
        ct = float(c[t])
        # exhaustion gaps watched for a fill: close back across the gap start within 5 bars
        keep = []
        for g, d, start, _ in self.exh:
            if t - g > 5:
                continue
            if (d == 1 and ct <= start - tick + EPS) or (d == -1 and ct >= start + tick - EPS):
                post = float(h[g : t + 1].max()) if d == 1 else float(lo[g : t + 1].min())
                swings = [p for p in self.zz.pivots if p.kind == -d and p.known <= g - 1]
                target = swings[-1].price if swings else math.nan
                stop = post + d * tick
                self.signals.append(
                    Signal(
                        "CP19",
                        "exhaustion",
                        t,
                        -d,
                        ct,
                        a,
                        stop,
                        target,
                        clamp_hold(20, s.daily),
                        abs(post - start),
                        True,
                        g - 1,
                        start,
                        ((g - 1, start),),
                        (),
                    )
                )
                self.counts.add("CP19", "exhaustion_filled")
                continue
            keep.append((g, d, start, 0.0))
        self.exh = keep
        up = lo[t] > h[t - 1]
        dn = h[t] < lo[t - 1]
        if not (up or dn):
            return
        d = 1 if up else -1
        rh, rl = float(h[t - 20 : t].max()), float(lo[t - 20 : t].min())
        height = rh - rl
        start = float(h[t - 1]) if d == 1 else float(lo[t - 1])
        sma = float(c[t - 19 : t + 1].mean())
        extended = d * (ct - sma) >= 3.0 * a
        second = any(g >= t - 20 and gd == d for g, gd, _ in self.gaps)
        if height <= 3.0 * a and ((d == 1 and ct > rh) or (d == -1 and ct < rl)):
            typ = "breakaway"
        elif extended or second:
            typ = "exhaustion"
        else:
            don = any(
                (d == 1 and c[j] > h[j - 20 : j].max()) or (d == -1 and c[j] < lo[j - 20 : j].min())
                for j in range(max(20, t - 10), t)
            )
            prior = any(
                g >= t - 20 and gd == d and ty == "breakaway" for g, gd, ty in self.gaps
            ) or any(bt >= t - 20 and bd == d for bt, bd in self.swing_breaks)
            typ = "runaway" if (don and prior and height > 3.0 * a) else "common"
        self.gaps.append((t, d, typ))
        self.counts.add("CP19", typ)
        if typ == "exhaustion":
            self.exh.append((t, d, start, 0.0))
        elif typ == "breakaway":
            edge = rh if d == 1 else rl
            self.signals.append(
                Signal(
                    "CP19",
                    typ,
                    t,
                    d,
                    ct,
                    a,
                    start - d * tick,
                    edge + d * height,
                    clamp_hold(20, s.daily),
                    height,
                    bool(s.rvol[t] >= 1.5),
                    t - 20,
                    edge,
                    ((t - 20, rh), (t - 1, rl)),
                    (),
                )
            )
        elif typ == "runaway":
            centre = (start + (float(lo[t]) if d == 1 else float(h[t]))) / 2
            swings = [p for p in self.zz.pivots if p.kind == -d and p.known <= t]
            target = centre + (centre - swings[-1].price) if swings else math.nan
            self.signals.append(
                Signal(
                    "CP19",
                    typ,
                    t,
                    d,
                    ct,
                    a,
                    start - d * tick,
                    target,
                    clamp_hold(20, s.daily),
                    abs(centre - swings[-1].price) if swings else math.nan,
                    True,
                    t - 1,
                    start,
                    ((t - 1, start),),
                    (),
                )
            )
        self._island(t, d)

    def _island(self, t: int, d2: int) -> None:
        """CP20: gap 2 (direction ``d2``) closes an island that gap 1 opened 1..10 bars earlier."""
        s = self.s
        h, lo, c = s.h, s.lo, s.c
        tick = float(s.tick[t])
        d1 = -d2
        for g1 in range(t - 1, max(t - 10, 1) - 1, -1):
            gap1 = (lo[g1] > h[g1 - 1]) if d1 == 1 else (h[g1] < lo[g1 - 1])
            if not gap1:
                continue
            isl = slice(g1, t)
            ih, il = float(h[isl].max()), float(lo[isl].min())
            if d1 == 1:  # island top
                if il <= h[g1 - 1]:
                    return
                lo_edge = max(float(h[g1 - 1]), float(h[t]))
                hi_edge = min(float(lo[g1]), float(lo[t - 1]))
            else:
                if ih >= lo[g1 - 1]:
                    return
                lo_edge = max(float(h[g1]), float(h[t - 1]))
                hi_edge = min(float(lo[g1 - 1]), float(lo[t]))
            if hi_edge - lo_edge < tick - EPS:
                return
            ht = ih - il
            p0 = max(0, g1 - 11)
            if d1 == 1:
                trend_ok = float(c[g1 - 1]) - float(lo[p0:g1].min()) >= ht
            else:
                trend_ok = float(h[p0:g1].max()) - float(c[g1 - 1]) >= ht
            if not trend_ok:
                return
            self.counts.add("CP20", "top" if d1 == 1 else "bottom")
            ct = float(c[t])
            beyond = ct <= lo_edge + EPS if d1 == 1 else ct >= hi_edge - EPS
            if beyond:
                stop = ih + tick if d1 == 1 else il - tick
                target = il - ht if d1 == 1 else ih + ht
                self.signals.append(
                    Signal(
                        "CP20",
                        "top" if d1 == 1 else "bottom",
                        t,
                        d2,
                        ct,
                        float(s.a[t]),
                        stop,
                        target,
                        clamp_hold(t - g1 + 1, s.daily),
                        ht,
                        True,
                        g1 - 1,
                        lo_edge if d1 == 1 else hi_edge,
                        ((g1, ih), (t - 1, il)),
                        (),
                    )
                )
            return

    # ---- levels (CP21) and failed breakouts (CP22)
    def _levels(self, t: int) -> list[tuple[object, float]]:
        """Named CP21 levels available at bar ``t`` (same contract only; ruling R24)."""
        s, info = self.s, self.info
        sess = int(s.sess[t])
        out: list[tuple[object, float]] = []
        prev = sess - 1
        if prev >= 0 and self._same(prev):
            out += [
                ("pd_h", info.rth_high[prev]),
                ("pd_l", info.rth_low[prev]),
                ("gd_h", info.day_high[prev]),
                ("gd_l", info.day_low[prev]),
            ]
        wk = self._prev_week(sess)
        if wk is not None:
            out += [("pw_h", wk[0]), ("pw_l", wk[1])]
        if int(s.close_off[t]) >= RTH_START_OFFSET:
            out += [("on_h", info.on_high[sess]), ("on_l", info.on_low[sess])]
        return [(k, float(v)) for k, v in out if math.isfinite(float(v))]

    def _same(self, sess: int) -> bool:
        return self.inst_of[sess] == self.inst

    def _prev_week(self, sess: int) -> tuple[float, float] | None:
        cur = self.sessions[sess].isocalendar()[:2]
        days = []
        j = sess - 1
        while j >= 0 and self.sessions[j].isocalendar()[:2] == cur:
            j -= 1
        if j < 0:
            return None
        wk = self.sessions[j].isocalendar()[:2]
        while j >= 0 and self.sessions[j].isocalendar()[:2] == wk:
            days.append(j)
            j -= 1
        if not all(self._same(x) for x in days):
            return None
        hi = np.nanmax([self.info.rth_high[x] for x in days])
        lo = np.nanmin([self.info.rth_low[x] for x in days])
        return float(hi), float(lo)

    def _rounds(self, lo_p: float, hi_p: float) -> list[float]:
        step = ROUND_STEP[self.s.root]
        k0 = math.floor(lo_p / step) + 1
        k1 = math.floor(hi_p / step)
        return [k * step for k in range(k0, k1 + 1)]

    def _cp21_cp22(self, t: int) -> None:
        s = self.s
        a = float(s.a[t])
        if not math.isfinite(a):
            return
        sess = int(s.sess[t])
        consumed = self.consumed.setdefault(sess, set())
        tick = float(s.tick[t])
        ht, lt, ct = float(s.h[t]), float(s.lo[t]), float(s.c[t])
        first_bar = t == 0 or int(s.sess[t - 1]) != sess
        prev_c = float(s.info_open[sess]) if first_bar else float(s.c[t - 1])
        sopen = float(self.info.first_open[sess])
        named = self._levels(t)
        # CP22: update open setups
        fades: list[tuple[float, _Setup]] = []
        keep: list[_Setup] = []
        for st in self.setups:
            if st.direction == -1:
                st.ext = max(st.ext, ht)
                dead = st.ext - st.level > a + EPS or ct >= st.level + tick - EPS
                hit = ct <= st.level - tick + EPS
            else:
                st.ext = min(st.ext, lt)
                dead = st.level - st.ext > a + EPS or ct <= st.level - tick + EPS
                hit = ct >= st.level + tick - EPS
            if dead:
                continue
            if hit:
                fades.append((abs(ct - st.level), st))
                continue
            if t - st.t0 < 3:
                keep.append(st)
        self.setups = keep
        # CP22: new pokes (session levels, round numbers, aged swing pivots)
        res: list[tuple[tuple[object, ...], float]] = []
        sup: list[tuple[tuple[object, ...], float]] = []
        for name, lv in named:
            if name in consumed:
                continue
            if lv > sopen and prev_c < lv:
                res.append(((sess, name), lv))
            elif lv < sopen and prev_c > lv:
                sup.append(((sess, name), lv))
        res += [
            ((sess, "r", r), r)
            for r in self._rounds(max(prev_c, sopen), ht - tick)
            if ("r", r) not in consumed
        ]
        sup += [
            ((sess, "r", r), r)
            for r in self._rounds(lt + tick - 1e-12, min(prev_c, sopen) - 1e-12)
            if ("r", r) not in consumed
        ]
        for p in reversed(self.zz.pivots):
            if p.known > t or t - p.t < 5:
                continue
            key: tuple[object, ...] = ("piv", p.t)
            if p.kind == 1 and prev_c < p.price:
                res.append((key, p.price))
            elif p.kind == -1 and prev_c > p.price:
                sup.append((key, p.price))
            break
        for lst, d in ((res, -1), (sup, 1)):
            for key, lv in lst:
                if key in self.setup_keys:
                    continue
                poked = ht >= lv + tick - EPS if d == -1 else lt <= lv - tick + EPS
                if not poked:
                    continue
                self.setup_keys.add(key)
                self.counts.add("CP22", "setup")
                st = _Setup(lv, d, t, ht if d == -1 else lt, key)
                if (d == -1 and st.ext - lv > a + EPS) or (d == 1 and lv - st.ext > a + EPS):
                    continue
                if (d == -1 and ct >= lv + tick - EPS) or (d == 1 and ct <= lv - tick + EPS):
                    continue
                if (d == -1 and ct <= lv - tick + EPS) or (d == 1 and ct >= lv + tick - EPS):
                    fades.append((abs(ct - lv), st))
                else:
                    self.setups.append(st)
        if fades:
            _, st = min(fades, key=lambda x: x[0])
            fd = st.direction  # a poked resistance (-1) is faded short
            opp = [p for p in self.zz.pivots if p.kind == (-1 if fd == -1 else 1) and p.known <= t]
            target = opp[-1].price if opp else math.nan
            stop = st.ext - fd * tick
            self.signals.append(
                Signal(
                    "CP22",
                    "fade",
                    t,
                    fd,
                    ct,
                    a,
                    stop,
                    target,
                    clamp_hold(12, s.daily),
                    abs(st.ext - st.level),
                    True,
                    st.t0,
                    st.level,
                    ((st.t0, st.ext),),
                    (),
                    Line.flat(st.level),
                )
            )
        # CP21: first close beyond a fresh level in the session
        ups: list[float] = []
        dns: list[float] = []
        for name, lv in named:
            if name in consumed:
                continue
            if lv > sopen and ct >= lv + tick - EPS:
                consumed.add(name)
                ups.append(lv)
            elif lv < sopen and ct <= lv - tick + EPS:
                consumed.add(name)
                dns.append(lv)
        for r in self._rounds(sopen, ct - tick + EPS):
            if ("r", r) not in consumed:
                consumed.add(("r", r))
                ups.append(r)
        for r in self._rounds(ct + tick - EPS, sopen - EPS):
            if ("r", r) not in consumed:
                consumed.add(("r", r))
                dns.append(r)
        for lv_list, d in ((ups, 1), (dns, -1)):
            if not lv_list:
                continue
            lv = max(lv_list) if d == 1 else min(lv_list)
            stop = lv - d * a
            risk = d * (ct - stop)
            self.counts.add("CP21", "break")
            self.signals.append(
                Signal(
                    "CP21",
                    "break",
                    t,
                    d,
                    ct,
                    a,
                    stop,
                    ct + d * 2 * risk,
                    clamp_hold(12, s.daily),
                    risk,
                    True,
                    t,
                    lv,
                    (),
                    (),
                    Line.flat(lv),
                )
            )

    # ---- main loop
    def run(self) -> None:
        """Scan the segment bar by bar."""
        s = self.s
        for t in range(len(s.c)):
            new = self.zz.update(t)
            if new is not None:
                self.pending = [c for c in self.pending if new.kind not in c.void_kinds]
                if t >= 1 and len(self.zz.pivots) >= 2:
                    self._record_swing_break(t)
                if math.isfinite(float(s.a[t])):
                    for cand in self._new_pivot_cands(t):
                        self.counts.add(cand.pattern, cand.sub)
                        if cand.pattern == "CP16":
                            self.pending = [c for c in self.pending if c.pattern != "CP16"]
                        self.pending.append(cand)
            self._pending(t)
            self._poles(t)
            self._rounding(t)
            self._gaps(t)
            self._cp21_cp22(t)

    def _record_swing_break(self, t: int) -> None:
        """Runaway-gap context: a close beyond the previous same-kind pivot (R22)."""
        piv = self.zz.pivots
        for kind in (1, -1):
            same = [p for p in piv if p.kind == kind and p.known <= t]
            if not same:
                continue
            if (kind == 1 and self.s.c[t] > same[-1].price) or (
                kind == -1 and self.s.c[t] < same[-1].price
            ):
                self.swing_breaks.append((t, kind))


def busts(sigs: Sequence[Signal], s: Seg) -> tuple[list[Signal], int]:
    """CP24 second pass: a parent that moves < 0.5 Ht its way, then closes beyond its opposite side.

    Returns the bust signals and the number of parents watched (``detected``).
    """
    out: list[Signal] = []
    parents = [g for g in sigs if g.pattern in BUST_PARENTS and g.bust is not None]
    n = len(s.c)
    for g in parents:
        bust = g.bust
        if bust is None:
            continue
        horizon = max(g.t - g.first_t, 1)
        d = g.direction
        best = g.breakout
        for t in range(g.t + 1, min(n, g.t + horizon + 1)):
            best = max(best, float(s.h[t])) if d == 1 else min(best, float(s.lo[t]))
            if d * (best - g.breakout) >= 0.5 * g.ht:
                break
            tick = float(s.tick[t])
            b = bust.at(t)
            ct = float(s.c[t])
            if (d == 1 and ct <= b - tick + EPS) or (d == -1 and ct >= b + tick - EPS):
                post = (
                    float(s.lo[g.t + 1 : t + 1].min())
                    if d == -1
                    else float(s.h[g.t + 1 : t + 1].max())
                )
                nd = -d
                stop = post - nd * tick
                out.append(
                    Signal(
                        "CP24",
                        g.pattern,
                        t,
                        nd,
                        ct,
                        float(s.a[t]),
                        stop,
                        b + nd * g.ht,
                        clamp_hold(t - g.first_t, s.daily),
                        g.ht,
                        True,
                        g.first_t,
                        b,
                        g.pivots,
                        g.lines,
                    )
                )
                break
    return out, len(parents)


def apply_precedence(sigs: Sequence[Signal]) -> tuple[list[Signal], list[Signal]]:
    """G7: one confirmation bar and direction keep only the shape with more pivots (R14).

    Returns the kept and the superseded signals.
    """
    best: dict[tuple[int, int], int] = {}
    for g in sigs:
        if g.pattern in PRECEDENCE:
            key = (g.t, g.direction)
            best[key] = max(best.get(key, -1), PRECEDENCE[g.pattern])
    keep: list[Signal] = []
    drop: list[Signal] = []
    for g in sigs:
        if g.pattern in PRECEDENCE and PRECEDENCE[g.pattern] < best[(g.t, g.direction)]:
            drop.append(g)
        else:
            keep.append(g)
    return keep, drop


@dataclass(frozen=True, slots=True)
class Detection:
    """All signals of one root and bar size (bar index = position in ``Bars``)."""

    signals: list[Signal]
    detected: dict[str, int]
    sub_detected: dict[str, int]
    superseded: dict[str, int]
    atr: FloatArray


def detect(
    bars: Bars, info: SessionInfo, sessions: Sequence[date], sess_inst: npt.NDArray[np.int64]
) -> Detection:
    """Run every detector on every front-contract segment of ``bars``."""
    n = len(bars)
    atr = np.full(n, np.nan)
    tick = np.array([tick_size(bars.root, sessions[int(x)]) for x in bars.sess])
    close_off = np.asarray((bars.close_tod - 18 * 60) % (24 * 60), dtype=np.int64)
    if bars.size == "1d":
        close_off = np.full(n, 21 * 60, dtype=np.int64)
    starts = np.flatnonzero(np.r_[True, bars.seg[1:] != bars.seg[:-1]])
    ends = np.r_[starts[1:], n]
    signals: list[Signal] = []
    counts = Counts()
    superseded: dict[str, int] = {}
    for a0, b0 in zip(starts, ends, strict=True):
        sl = slice(int(a0), int(b0))
        a = wilder_atr_prev(bars.high[sl], bars.low[sl], bars.close[sl])
        atr[sl] = a
        seg = Seg(
            root=bars.root,
            daily=bars.size == "1d",
            o=bars.open[sl],
            h=bars.high[sl],
            lo=bars.low[sl],
            c=bars.close[sl],
            rvol=bars.rvol[sl],
            a=a,
            tick=tick[sl],
            sess=bars.sess[sl],
            close_off=close_off[sl],
            info_open=info.first_open,
        )
        sc = SegmentScanner(seg, info, sessions, sess_inst)
        sc.run()
        sigs, drop = apply_precedence(sc.signals)
        for g in drop:
            superseded[g.pattern] = superseded.get(g.pattern, 0) + 1
        bust_sigs, n_par = busts(sigs, seg)
        sc.counts.add("CP24", "parents", n_par)
        for k, v in sc.counts.detected.items():
            counts.detected[k] = counts.detected.get(k, 0) + v
        for k, v in sc.counts.sub_detected.items():
            counts.sub_detected[k] = counts.sub_detected.get(k, 0) + v
        signals += [_shift(g, int(a0)) for g in [*sigs, *bust_sigs]]
    signals.sort(key=lambda g: (g.t, g.pattern))
    return Detection(signals, counts.detected, counts.sub_detected, superseded, atr)


def _shift(g: Signal, a0: int) -> Signal:
    """Move a segment-local signal to global bar indices (lines and pivots too)."""

    def mv(ln: Line) -> Line:
        return Line(ln.t0 + a0, ln.p0, ln.slope, ln.floor, ln.cap)

    return Signal(
        g.pattern,
        g.sub,
        g.t + a0,
        g.direction,
        g.close,
        g.atr,
        g.stop,
        g.target,
        g.hold,
        g.ht,
        g.vol_ok,
        g.first_t + a0,
        g.breakout,
        tuple((t + a0, p) for t, p in g.pivots),
        tuple(mv(ln) for ln in g.lines),
        None if g.bust is None else mv(g.bust),
    )
