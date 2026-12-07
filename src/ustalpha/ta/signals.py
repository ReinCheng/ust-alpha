"""Entry/exit helpers that turn rule conditions into target positions (TA-SCAN).

Every function works on aligned arrays of one contract segment (bar order) and is causal: the
output at bar t depends on inputs at bars <= t only. NaN in a condition counts as False.
"""

from typing import Final

import numpy as np
import numpy.typing as npt

type BoolArray = npt.NDArray[np.bool_]
type FloatArray = npt.NDArray[np.float64]

_NO_HOLD: Final = -1


def _b(x: npt.ArrayLike) -> BoolArray:
    a = np.asarray(x)
    if a.dtype == np.bool_:
        return np.asarray(a, dtype=np.bool_)
    f = a.astype(float)
    return np.asarray(np.nan_to_num(f, nan=0.0) != 0.0, dtype=np.bool_)


def _f(x: npt.ArrayLike) -> FloatArray:
    return np.asarray(x, dtype=float)


def prev(x: npt.ArrayLike) -> FloatArray:
    """Shift x by one bar (NaN at the first bar)."""
    a = _f(x)
    out = np.full(len(a), np.nan)
    out[1:] = a[:-1]
    return out


def cross_above(a: npt.ArrayLike, b: npt.ArrayLike) -> BoolArray:
    """True at t if a[t-1] <= b[t-1] and a[t] > b[t] (False where any value is NaN)."""
    x, y = _f(a), np.broadcast_to(_f(b), np.shape(a))
    d = x - y
    pd_ = prev(d)
    with np.errstate(invalid="ignore"):
        return (pd_ <= 0) & (d > 0)


def cross_below(a: npt.ArrayLike, b: npt.ArrayLike) -> BoolArray:
    """True at t if a[t-1] >= b[t-1] and a[t] < b[t] (False where any value is NaN)."""
    x, y = _f(a), np.broadcast_to(_f(b), np.shape(a))
    d = x - y
    pd_ = prev(d)
    with np.errstate(invalid="ignore"):
        return (pd_ >= 0) & (d < 0)


def cross_any(a: npt.ArrayLike, b: npt.ArrayLike) -> BoolArray:
    """True at t if a - b changes side between t-1 and t (a touch counts): a cross either way."""
    x, y = _f(a), np.broadcast_to(_f(b), np.shape(a))
    d = x - y
    pd_ = prev(d)
    with np.errstate(invalid="ignore"):
        return ((pd_ > 0) & (d <= 0)) | ((pd_ < 0) & (d >= 0))


def sign_target(x: npt.ArrayLike) -> FloatArray:
    """+1 where x > 0, -1 where x < 0, 0 where x is 0 or NaN."""
    a = np.nan_to_num(_f(x), nan=0.0)
    return np.sign(a)


def hold_until_reverse(long_cond: npt.ArrayLike, short_cond: npt.ArrayLike) -> FloatArray:
    """The "flip" exit: +1 from a long condition until a short condition, and vice versa.

    At a bar where both hold, the position is unchanged. Before the first condition: 0.
    """
    lo, sh = _b(long_cond), _b(short_cond)
    ev = np.where(lo & ~sh, 1.0, np.where(sh & ~lo, -1.0, np.nan))
    idx = np.where(np.isfinite(ev), np.arange(len(ev)), -1)
    idx = np.maximum.accumulate(idx) if len(idx) else idx
    return np.where(idx >= 0, ev[np.maximum(idx, 0)], 0.0)


def state_machine(
    long_entry: npt.ArrayLike,
    short_entry: npt.ArrayLike,
    long_exit: npt.ArrayLike | None = None,
    short_exit: npt.ArrayLike | None = None,
    *,
    max_hold: int | None = None,
) -> FloatArray:
    """Target positions from entry and exit conditions, one bar at a time.

    At bar t, with position p held since entry bar e:

    1. exit check (only if p != 0 and t > e): p := 0 if the side's exit condition holds at t, if
       ``max_hold`` bars have passed (t - e >= max_hold), or if the opposite entry holds at t;
    2. entry check (only if p == 0 after step 1): +1 on a long entry, -1 on a short entry (both:
       none), e := t. So an opposite entry reverses at the same bar.

    Args:
        long_entry: long entry condition per bar.
        short_entry: short entry condition per bar.
        long_exit: exit condition for a long (None: no signal exit).
        short_exit: exit condition for a short.
        max_hold: bars after which a position is closed (None: no time exit).

    Returns:
        Target position per bar in {-1, 0, +1}.
    """
    le, se = _b(long_entry), _b(short_entry)
    n = len(le)
    lx = _b(long_exit) if long_exit is not None else np.zeros(n, dtype=bool)
    sx = _b(short_exit) if short_exit is not None else np.zeros(n, dtype=bool)
    hold = _NO_HOLD if max_hold is None else int(max_hold)
    out = np.zeros(n)
    # Only bars where something can happen need a visit while flat; while in a position every bar
    # is checked (time exits), so iterate over all bars but with plain Python lists for speed.
    lel, sel, lxl, sxl = le.tolist(), se.tolist(), lx.tolist(), sx.tolist()
    p = 0
    e = 0
    res = [0] * n
    for t in range(n):
        if p != 0:
            ex = (lxl[t] or sel[t]) if p > 0 else (sxl[t] or lel[t])
            if ex or (hold != _NO_HOLD and t - e >= hold):
                p = 0
        if p == 0:
            if lel[t] and not sel[t]:
                p, e = 1, t
            elif sel[t] and not lel[t]:
                p, e = -1, t
        res[t] = p
    out[:] = res
    return out
