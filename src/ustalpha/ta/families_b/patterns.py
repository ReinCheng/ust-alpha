"""Family P: chart patterns P01-P06 (catalogue section 8), on 5, 15, 30 and 60-minute bars.

P01-P05 use the algorithm of Lo, Mamaysky and Wang (2000), "Foundations of Technical Analysis",
Journal of Finance 55(4), 1705-1765 (NBER w7613, https://www.nber.org/papers/w7613); equation and
definition numbers below are the paper's.

1. Rolling windows of ``l + d = 38`` closes (``l = 35``, ``d = 3``; Section II.B). The window
   ending at bar t is ``[t - 37, t]``, so only closes known at t are used.
2. In each window, the Nadaraya-Watson estimator with a Gaussian kernel on the time index
   (eq. 9 with eq. 10; eq. 14 for the window): ``m_h(x) = sum_s K_h(x - s) P_s / sum_s K_h(x - s)``,
   ``K_h(z) = exp(-z^2 / 2h^2) / (h sqrt(2 pi))``.
3. Bandwidth: ``h*`` minimises the leave-one-out cross-validation function ``CV(h) = (1/T)
   sum_t (P_t - m_{h,t})^2`` (eq. 12 with the leave-one-out estimator of eq. 13), searched on a
   fixed log-spaced grid; the smoother uses ``0.3 x h*`` (Section II.C).
4. Local extrema: times x with ``Sgn(m'(x)) = -Sgn(m'(x + 1))`` (+1 then -1 a maximum, -1 then +1
   a minimum), using the analytic derivative of the estimator; a run of zero derivatives is
   bridged as in the paper (compare the sign before the run with the first non-zero sign after it).
   The extremum of the *price* series is then taken in ``[x - 1, x + 1]``.
5. The pattern's final extremum must fall on window day ``t + l - 1`` (window position 34), so the
   pattern is detected ``d = 3`` bars after it completes, at the window's last bar. The five
   consecutive extrema ending there are classified with Definitions 1-4 (HS/IHS, BTOP/BBOT,
   TTOP/TBOT, RTOP/RBOT) and Definition 5 (DTOP/DBOT, two tops > 22 bars apart).

The paper's percentage bands (1.5% and 0.75% of the average) are kept as written; on intraday
Treasury futures bars they are wide, so the orderings carry the definitions.

Trading (catalogue): enter at the detection bar's close, exit after 6 bars or on invalidation.
Invalidation: HS/IHS a close beyond the head (E3); BTOP/BBOT a close beyond E5; DTOP/DBOT a close
beyond the outer top/bottom. Triangles and rectangles (P03, P04) trade the first close beyond the
pattern within 6 bars of detection (triangle: beyond the last two extrema E4, E5; rectangle:
beyond the highest top or lowest bottom) and are invalidated by a close back inside that level.
"""

import hashlib
import itertools
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from ustalpha.ta.families_b._core import Ctx, FloatArray, check_bars, to_series, wilder_atr

L_WIN: Final = 35
D_LAG: Final = 3
WINDOW: Final = L_WIN + D_LAG
FINAL_POS: Final = L_WIN - 1  # window position of the extremum that completes a pattern
BANDWIDTH_SCALE: Final = 0.3
H_GRID: Final = np.geomspace(0.25, 40.0, 96)
HOLD_BARS: Final = 6
DOUBLE_GAP: Final = 22
BAND_15: Final = 0.015
BAND_075: Final = 0.0075
CHUNK: Final = 5_000

# pattern codes
HS, IHS, BTOP, BBOT, TTOP, TBOT, RTOP, RBOT, DTOP, DBOT = range(10)


@dataclass(frozen=True, slots=True, kw_only=True)
class Detection:
    """A pattern found in the window ending at bar ``t`` (position in the segment)."""

    t: int
    code: int
    upper: float  # level used by the rule (see module docstring)
    lower: float


def cv_bandwidth(windows: FloatArray) -> FloatArray:
    """``h*`` per window: argmin over ``H_GRID`` of the leave-one-out CV (eqs. 12-13)."""
    n, w = windows.shape
    lag = np.arange(w)[:, None] - np.arange(w)[None, :]
    best = np.full(n, np.inf)
    h_best = np.full(n, H_GRID[0])
    for h in H_GRID:
        k = np.exp(-(lag**2) / (2.0 * h * h))
        np.fill_diagonal(k, 0.0)
        k /= k.sum(axis=1, keepdims=True)
        fit = windows @ k.T
        cv = np.mean((windows - fit) ** 2, axis=1)
        better = cv < best
        best = np.where(better, cv, best)
        h_best = np.where(better, h, h_best)
    return h_best


def kernel_slope_sign(windows: FloatArray, h: FloatArray) -> npt.NDArray[np.int8]:
    """Sign of the derivative of the NW estimator (eq. 14) at each window position.

    ``m'(x) = sum_s (s - x) K_h(x - s) (P_s - m(x)) / (h^2 sum_s K_h(x - s))``; only the sign is
    needed, so the positive factors are dropped.
    """
    w = windows.shape[1]
    x = np.arange(w, dtype=float)
    lag = x[None, :] - x[:, None]  # [x, s] -> s - x
    k = np.exp(-(lag[None, :, :] ** 2) / (2.0 * (h[:, None, None] ** 2)))
    ksum = k.sum(axis=2)
    m = np.einsum("nxs,ns->nx", k, windows) / ksum
    num = np.einsum("nxs,ns->nx", k * lag[None, :, :], windows) - m * np.einsum(
        "nxs->nx", k * lag[None, :, :]
    )
    return np.asarray(np.sign(num), dtype=np.int8)


def extrema(prices: FloatArray, sign: npt.NDArray[np.int8]) -> list[tuple[int, int, float]]:
    """Alternating local extrema of one window as (position, +1 max / -1 min, price).

    Implements Section II.B: a sign change of ``m'`` between ``x`` and the next position with a
    non-zero sign marks an extremum at ``x`` (``x`` = first position of a zero run, if any), and the
    price extremum is taken in ``[x - 1, x + 1]``.
    """
    w = len(prices)
    nz = np.flatnonzero(sign != 0)
    out: list[tuple[int, int, float]] = []
    for a_, b_ in itertools.pairwise(nz):
        a, b = int(a_), int(b_)
        sa, sb = int(sign[a]), int(sign[b])
        if sa == sb:
            continue
        x = a if b == a + 1 else a + 1
        lo, hi = max(x - 1, 0), min(x + 1, w - 1)
        seg = prices[lo : hi + 1]
        kind = 1 if sa > 0 else -1
        j = lo + int(np.argmax(seg) if kind == 1 else np.argmin(seg))
        out.append((j, kind, float(prices[j])))
    return out


def _within(vals: list[float], band: float) -> bool:
    """Every value within ``band`` (a fraction) of the values' average."""
    avg = sum(vals) / len(vals)
    return all(abs(v - avg) <= band * abs(avg) for v in vals)


def five_extrema(five: list[tuple[int, int, float]], t: int) -> list[Detection]:
    """Definitions 1-4 on five consecutive extrema E1..E5 (HS, BTOP, TTOP, RTOP and mirrors)."""
    e1, e2, e3, e4, e5 = (v for _, _, v in five)
    found: list[Detection] = []
    shoulders = _within([e1, e5], BAND_15) and _within([e2, e4], BAND_15)
    if five[0][1] == 1:
        tops, bottoms = [e1, e3, e5], [e2, e4]
        if e3 > e1 and e3 > e5 and shoulders:
            found.append(Detection(t=t, code=HS, upper=e3, lower=e3))
        if e1 < e3 < e5 and e2 > e4:
            found.append(Detection(t=t, code=BTOP, upper=e5, lower=e5))
        if e1 > e3 > e5 and e2 < e4:
            found.append(Detection(t=t, code=TTOP, upper=max(e4, e5), lower=min(e4, e5)))
    else:
        tops, bottoms = [e2, e4], [e1, e3, e5]
        if e3 < e1 and e3 < e5 and shoulders:
            found.append(Detection(t=t, code=IHS, upper=e3, lower=e3))
        if e1 > e3 > e5 and e2 < e4:
            found.append(Detection(t=t, code=BBOT, upper=e5, lower=e5))
        if e1 < e3 < e5 and e2 > e4:
            found.append(Detection(t=t, code=TBOT, upper=max(e4, e5), lower=min(e4, e5)))
    if _within(tops, BAND_075) and _within(bottoms, BAND_075) and min(tops) > max(bottoms):
        code = RTOP if five[0][1] == 1 else RBOT
        found.append(Detection(t=t, code=code, upper=max(tops), lower=min(bottoms)))
    return found


def double(ext: list[tuple[int, int, float]], j: int, t: int) -> Detection | None:
    """Definition 5 with the final extremum ``ext[j]`` as the second top (bottom).

    E1 is an earlier extremum of the same kind more than 22 bars before it; Ea (Eb), the highest
    (lowest) extremum after E1, must be the final extremum (the first one on a tie); E1 and Ea
    within 1.5% of their average.
    """
    kind = ext[j][1]
    for i in range(j):
        pos1, kind1, v1 = ext[i]
        if kind1 != kind or FINAL_POS - pos1 <= DOUBLE_GAP:
            continue
        later = ext[i + 1 :]
        if later[int(np.argmax([v * kind for _, _, v in later]))] is not ext[j]:
            continue
        extreme = ext[j][2]
        if _within([v1, extreme], BAND_15):
            outer = max(v1, extreme) if kind == 1 else min(v1, extreme)
            return Detection(t=t, code=DTOP if kind == 1 else DBOT, upper=outer, lower=outer)
    return None


def classify(ext: list[tuple[int, int, float]], t: int) -> list[Detection]:
    """Patterns whose final extremum is at window position ``FINAL_POS`` (Definitions 1-5)."""
    ends = [i for i, e in enumerate(ext) if e[0] == FINAL_POS]
    if not ends:
        return []
    j = ends[-1]
    found = five_extrema(ext[j - 4 : j + 1], t) if j >= 4 else []
    dbl = double(ext, j, t)
    return [*found, dbl] if dbl is not None else found


_CACHE: dict[tuple[int, str], list[Detection]] = {}


def detect_lmw(close: FloatArray) -> list[Detection]:
    """Every LMW pattern detection in a contract's close series (window ends at each bar)."""
    key = (len(close), hashlib.blake2b(np.ascontiguousarray(close).tobytes()).hexdigest())
    hit = _CACHE.get(key)
    if hit is not None:
        return hit
    out: list[Detection] = []
    if len(close) >= WINDOW and not np.isnan(close).any():
        wins = sliding_window_view(close, WINDOW)
        for a in range(0, len(wins), CHUNK):
            chunk = np.ascontiguousarray(wins[a : a + CHUNK])
            h = BANDWIDTH_SCALE * cv_bandwidth(chunk)
            signs = kernel_slope_sign(chunk, h)
            # a final extremum at FINAL_POS needs a sign change near it: skip windows without one
            near = signs[:, FINAL_POS - 3 : FINAL_POS + 3]
            cand = np.flatnonzero(
                (np.diff(near, axis=1) != 0).any(axis=1) | (near == 0).any(axis=1)
            )
            for r in cand:
                ext = extrema(chunk[r], signs[r])
                out.extend(classify(ext, a + int(r) + WINDOW - 1))
    if len(_CACHE) > 64:
        _CACHE.clear()
    _CACHE[key] = out
    return out


def reversal_targets(
    close: FloatArray, dets: list[Detection], bull: int, bear: int
) -> npt.NDArray[np.int8]:
    """P01, P02, P05: enter at the detection close (bear code short, bull code long).

    Exit after ``HOLD_BARS`` bars or on a close beyond the invalidation level.
    """
    n = len(close)
    sig = np.zeros(n, dtype=np.int8)
    lvl = np.full(n, np.nan)
    for d in dets:
        if d.code in (bull, bear):
            sig[d.t] = 1 if d.code == bull else -1
            lvl[d.t] = d.lower if d.code == bull else d.upper
    out = np.zeros(n, dtype=np.int8)
    pos, held, inv = 0, 0, 0.0
    for i in range(n):
        if pos != 0:
            held += 1
            if held >= HOLD_BARS or (pos == 1 and close[i] < inv) or (pos == -1 and close[i] > inv):
                pos = 0
        if sig[i] != 0:
            pos, held, inv = int(sig[i]), 0, float(lvl[i])
        out[i] = pos
    return out


def breakout_targets(
    close: FloatArray, dets: list[Detection], codes: tuple[int, ...]
) -> npt.NDArray[np.int8]:
    """P03, P04: after detection, the first close beyond ``upper`` / ``lower`` within 6 bars.

    Long above ``upper``, short below ``lower``; exit after ``HOLD_BARS`` bars or on a close back
    inside (long: below ``upper``; short: above ``lower``).
    """
    n = len(close)
    arm: dict[int, Detection] = {}
    for d in dets:
        if d.code in codes:
            arm[d.t] = d
    out = np.zeros(n, dtype=np.int8)
    pos, held, inv = 0, 0, 0.0
    armed: Detection | None = None
    expires = -1
    for i in range(n):
        if pos != 0:
            held += 1
            if held >= HOLD_BARS or (pos == 1 and close[i] < inv) or (pos == -1 and close[i] > inv):
                pos = 0
        if armed is not None and i <= expires:
            if close[i] > armed.upper:
                pos, held, inv, armed = 1, 0, armed.upper, None
            elif close[i] < armed.lower:
                pos, held, inv, armed = -1, 0, armed.lower, None
        if i in arm:
            armed, expires = arm[i], i + HOLD_BARS
        out[i] = pos
    return out


def flag_signals(bars: pd.DataFrame) -> tuple[npt.NDArray[np.int8], FloatArray]:
    """P06 entries and invalidation levels.

    Bull flag at bar t: for some channel length k in 5..15, the channel is bars t-k..t-1 and the
    pole the 10 bars before it, with pole move C(t-k-1) - C(t-k-11) >= 2 x ATR(14) at t-k-1; the
    channel retraces at most 50% of the pole (lowest channel low >= C(t-k-1) - 0.5 x move); the
    channel's bar range falls (OLS slope of H - L on time < 0); and bar t closes above the
    channel's highest high. Invalidation: a close below the channel's lowest low. Bear flags
    mirrored. The shortest qualifying channel is used.
    """
    c = bars["close"].to_numpy(float)
    h = bars["high"].to_numpy(float)
    lo = bars["low"].to_numpy(float)
    atr = wilder_atr(bars, 14).to_numpy(float)
    n = len(c)
    sig = np.zeros(n, dtype=np.int8)
    inv = np.full(n, np.nan)
    rng = h - lo
    for k in range(5, 16):
        start = 11 + k  # earliest t with a full pole
        if n <= start:
            break
        t = np.arange(start, n)
        pole_end = t - k - 1
        move = c[pole_end] - c[pole_end - 10]
        big = np.abs(move) >= 2.0 * atr[pole_end]
        wh = sliding_window_view(h, k)[t - k]
        wl = sliding_window_view(lo, k)[t - k]
        wr = sliding_window_view(rng, k)[t - k]
        xs = np.arange(k) - (k - 1) / 2.0
        slope = (wr * xs).sum(axis=1) / (xs * xs).sum()
        ch_hi, ch_lo = wh.max(axis=1), wl.min(axis=1)
        top = c[pole_end]
        bull = big & (move > 0) & (ch_lo >= top - 0.5 * move) & (slope < 0) & (c[t] > ch_hi)
        bear = big & (move < 0) & (ch_hi <= top - 0.5 * move) & (slope < 0) & (c[t] < ch_lo)
        fresh = sig[t] == 0
        sig[t[bull & fresh]] = 1
        inv[t[bull & fresh]] = ch_lo[bull & fresh]
        fresh = sig[t] == 0
        sig[t[bear & fresh]] = -1
        inv[t[bear & fresh]] = ch_hi[bear & fresh]
    return sig, inv


def flag_targets(bars: pd.DataFrame) -> npt.NDArray[np.int8]:
    """P06: enter on the flag breakout; exit after 6 bars or on a close beyond the channel."""
    close = bars["close"].to_numpy(float)
    sig, lvl = flag_signals(bars)
    out = np.zeros(len(close), dtype=np.int8)
    pos, held, inv = 0, 0, 0.0
    for i in range(len(close)):
        if pos != 0:
            held += 1
            if held >= HOLD_BARS or (pos == 1 and close[i] < inv) or (pos == -1 and close[i] > inv):
                pos = 0
        if sig[i] != 0:
            pos, held, inv = int(sig[i]), 0, float(lvl[i])
        out[i] = pos
    return out


def _lmw_rule(
    run: Callable[[FloatArray, list[Detection]], npt.NDArray[np.int8]],
) -> Callable[[pd.DataFrame, Ctx], pd.Series]:
    def fn(bars: pd.DataFrame, ctx: Ctx) -> pd.Series:
        del ctx
        check_bars(bars)
        close = bars["close"].to_numpy(float)
        return to_series(run(close, detect_lmw(close)), bars.index)

    return fn


def _p06(bars: pd.DataFrame, ctx: Ctx) -> pd.Series:
    del ctx
    check_bars(bars)
    return to_series(flag_targets(bars), bars.index)


RULE_FNS: dict[str, Callable[[pd.DataFrame, Ctx], pd.Series]] = {
    "P01": _lmw_rule(lambda c, d: reversal_targets(c, d, bull=IHS, bear=HS)),
    "P02": _lmw_rule(lambda c, d: reversal_targets(c, d, bull=BBOT, bear=BTOP)),
    "P03": _lmw_rule(lambda c, d: breakout_targets(c, d, (TTOP, TBOT))),
    "P04": _lmw_rule(lambda c, d: breakout_targets(c, d, (RTOP, RBOT))),
    "P05": _lmw_rule(lambda c, d: reversal_targets(c, d, bull=DBOT, bear=DTOP)),
    "P06": _p06,
}
