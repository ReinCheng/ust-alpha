"""Statistics for the TA-SCAN screen: Newey-West t, sub-periods, MDE and multiple testing.

Multiple testing works on a matrix of daily net P&L, sessions x settings (one family per
contract). The stationary bootstrap (Politis and Romano 1994) resamples sessions in blocks of
geometric length with mean ``mean_block``; one draw of session indices is shared by every setting,
so the cross-setting dependence is kept. Romano-Wolf (2005) stepdown and Hansen (2005) SPA use
studentised means with the Newey-West standard error of each setting (lag 5) from the original
sample; both test H0: mean <= 0 against a positive mean.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Final

import numpy as np
import numpy.typing as npt
from scipy.stats import norm

type Arr = npt.NDArray[np.float64]

NW_LAG: Final = 5
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}


def nw_se(x: npt.ArrayLike, lag: int = NW_LAG) -> float:
    """Newey-West (Bartlett, fixed lag) standard error of the mean; NaN under 3 values."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 3:
        return math.nan
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(s / n) if s > 0 else math.nan


def nw_t(x: npt.ArrayLike, lag: int = NW_LAG) -> float:
    """Newey-West t of the mean (as ``research/signals/L0/claude/screen.py``); NaN if undefined."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    se = nw_se(v, lag)
    return float(v.mean() / se) if math.isfinite(se) and se > 0 else math.nan


def nw_se_columns(x: Arr, lag: int = NW_LAG) -> Arr:
    """Newey-West standard error of the mean of every column of a (T, S) matrix."""
    n = x.shape[0]
    e = x - x.mean(axis=0)
    s = np.einsum("ij,ij->j", e, e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s = s + 2.0 * (1.0 - k / (lag + 1)) * np.einsum("ij,ij->j", e[k:], e[:-k]) / n
    with np.errstate(invalid="ignore"):
        return np.where(s > 0, np.sqrt(np.maximum(s, 0.0) / n), np.nan)


def subperiods(days: Sequence[date], daily: npt.ArrayLike) -> dict[str, dict[str, float]]:
    """Daily mean and NW t in each sub-period (2010-12, 2013-15, 2016-18)."""
    years = np.array([d.year for d in days])
    v = np.asarray(daily, dtype=float)
    out: dict[str, dict[str, float]] = {}
    for name, (y0, y1) in SUBPERIODS.items():
        sel = (years >= y0) & (years <= y1)
        out[name] = {"days": float(sel.sum()),
                     "mean_bp": float(v[sel].mean()) if sel.any() else math.nan,
                     "t": nw_t(v[sel]) if sel.any() else math.nan}  # fmt: skip
    return out


def validation_mde(days: Sequence[date], daily: npt.ArrayLike, years: float = 4.0) -> float:
    """MDE of the daily mean over ``years`` of validation at the development session rate.

    2.0 x sd(daily) / sqrt(years x sessions per development year).
    """
    v = np.asarray(daily, dtype=float)
    if len(days) < 2:
        return math.nan
    span = ((days[-1] - days[0]).days + 1) / 365.25
    per_year = len(days) / span
    return 2.0 * float(v.std(ddof=1)) / math.sqrt(years * per_year)


def stationary_bootstrap(n: int, draws: int, mean_block: float, seed: int) -> npt.NDArray[np.int64]:
    """Index matrix (draws, n) of the circular stationary bootstrap (geometric block lengths)."""
    rng = np.random.default_rng(seed)
    p = 1.0 / mean_block
    idx = np.empty((draws, n), dtype=np.int64)
    idx[:, 0] = rng.integers(0, n, draws)
    new = rng.random((draws, n)) < p
    jump = rng.integers(0, n, (draws, n))
    for t in range(1, n):
        idx[:, t] = np.where(new[:, t], jump[:, t], (idx[:, t - 1] + 1) % n)
    return idx


def bootstrap_means(x: Arr, idx: npt.NDArray[np.int64]) -> Arr:
    """Column means of x under each resample (draws, S)."""
    n = x.shape[0]
    w = np.zeros((idx.shape[0], n))
    for b in range(idx.shape[0]):
        w[b] = np.bincount(idx[b], minlength=n)
    return np.asarray((w @ x) / n, dtype=float)


@dataclass(frozen=True, slots=True, kw_only=True)
class FamilyTest:
    """Multiple-testing results of one family (columns of the daily matrix)."""

    t: Arr  # NW t per setting (NaN if no variance)
    p_raw: Arr  # one-sided normal p of the NW t
    rw_p: Arr  # Romano-Wolf stepdown adjusted p
    rw_reject: npt.NDArray[np.bool_]
    q_bh: Arr  # Benjamini-Hochberg q of p_raw
    spa_p: float  # Hansen SPA (consistent) p-value for the best setting
    spa_best: int  # column of the best studentised mean
    n_tested: int  # settings with a defined t


def bh_q(p: npt.ArrayLike) -> Arr:
    """Benjamini-Hochberg q-values (NaN p stay NaN and are not counted)."""
    pv = np.asarray(p, dtype=float)
    q = np.full(len(pv), np.nan)
    ok = np.flatnonzero(np.isfinite(pv))
    m = len(ok)
    if not m:
        return q
    order = ok[np.argsort(pv[ok], kind="stable")]
    ranked = pv[order] * m / np.arange(1, m + 1)
    ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    q[order] = np.minimum(ranked, 1.0)
    return q


def family_test(
    x: Arr,
    *,
    draws: int = 2000,
    mean_block: float = 5.0,
    seed: int = 20261207,
    alpha: float = 0.05,
    lag: int = NW_LAG,
) -> FamilyTest:
    """Romano-Wolf stepdown, Hansen SPA and BH q on a (sessions, settings) daily P&L matrix.

    Args:
        x: daily net P&L, rows = sessions in time order, columns = settings (0 on flat days).
        draws: bootstrap draws.
        mean_block: mean block length of the stationary bootstrap, sessions.
        seed: RNG seed (fixed).
        alpha: family-wise error rate.
        lag: Newey-West lag.

    Returns:
        ``FamilyTest``; settings with no variance get NaN t, p = 1 and are left out of the maxima.
    """
    n, s = x.shape
    mean = x.mean(axis=0)
    se = nw_se_columns(x, lag)
    ok = np.isfinite(se) & (se > 0)
    t = np.where(ok, mean / np.where(ok, se, 1.0), np.nan)
    p_raw = np.where(ok, norm.sf(np.nan_to_num(t)), np.nan)
    idx = stationary_bootstrap(n, draws, mean_block, seed)
    cols = np.flatnonzero(ok)
    mb = bootstrap_means(x[:, cols], idx)
    t_star = (mb - mean[cols]) / se[cols]
    # Romano-Wolf stepdown (studentised): suffix maxima over settings ordered by t, descending
    order = np.argsort(-t[cols], kind="stable")
    ts = t[cols][order]
    suffix_max = np.maximum.accumulate(t_star[:, order][:, ::-1], axis=1)[:, ::-1]
    p_step = (suffix_max >= ts[None, :]).mean(axis=0)
    p_adj = np.maximum.accumulate(p_step)
    rw_p = np.full(s, np.nan)
    rw_p[cols[order]] = p_adj
    rw_reject = np.zeros(s, dtype=bool)
    rw_reject[cols] = rw_p[cols] <= alpha
    # Hansen SPA, consistent recentring: drop settings with t < -sqrt(2 log log n)
    thr = -math.sqrt(2.0 * math.log(math.log(n)))
    shift = np.where(t[cols] < thr, mean[cols], 0.0)
    z = (mb - mean[cols] + shift) / se[cols]
    t_spa = max(0.0, float(np.nanmax(t[cols]))) if len(cols) else 0.0
    t_boot = np.maximum(0.0, z.max(axis=1)) if len(cols) else np.zeros(draws)
    spa_p = float((t_boot >= t_spa).mean()) if len(cols) else math.nan
    best = int(cols[np.argmax(t[cols])]) if len(cols) else -1
    return FamilyTest(t=t, p_raw=p_raw, rw_p=rw_p, rw_reject=rw_reject, q_bh=bh_q(p_raw),
                      spa_p=spa_p, spa_best=best, n_tested=len(cols))  # fmt: skip
