"""Daily statistics, Holm adjustment and the deflated Sharpe ratio for XA-1."""

from __future__ import annotations

import datetime as dt
import math

import numpy as np
from scipy import stats

from ustalpha.eval.desk_cost import nw_t

SIZE_K = 3.0


def summarize(day: np.ndarray, panel: np.ndarray, mask: np.ndarray) -> dict[str, float]:
    """Trades, daily net yield bp, Newey-West t and annualised Sharpe on one window."""
    d = day[mask]
    tr = panel[mask]
    tr = tr[np.isfinite(tr)]
    n = int(mask.sum())
    sd = float(d.std(ddof=1)) if len(d) > 1 else math.nan
    m = float(d.mean()) if len(d) else math.nan
    sharpe = m / sd * math.sqrt(252) if sd and sd > 0 else math.nan
    return {
        "n_days": n,
        "n_trades": len(tr),
        "trades_per_day": len(tr) / n if n else math.nan,
        "mean_net_per_trade_bp": float(tr.mean()) if len(tr) else math.nan,
        "hit_rate": float((tr > 0).mean()) if len(tr) else math.nan,
        "daily_net_bp": m,
        "nw_t": float(nw_t(d)),
        "sharpe_annual": float(sharpe),
        "usd_per_day_3k": m * 1000.0 * SIZE_K if math.isfinite(m) else math.nan,
    }


def daily_sr(day: np.ndarray, mask: np.ndarray) -> float:
    """Per-day Sharpe (not annualised) for the deflated-Sharpe variance."""
    d = day[mask]
    sd = float(d.std(ddof=1)) if len(d) > 1 else math.nan
    if not sd or sd <= 0 or not math.isfinite(sd):
        return 0.0
    return float(d.mean() / sd)


def concentration(day: np.ndarray, days: list[dt.date], mask: np.ndarray) -> dict[str, object]:
    """Median, 5% winsorised mean, the largest day, and the leave-one-out t range."""
    idx = np.flatnonzero(mask)
    v = day[idx]
    labels = [days[i] for i in idx]
    order = np.argsort(np.abs(v))[::-1]
    top = order[0]
    lo = np.quantile(v, 0.05)
    hi = np.quantile(v, 0.95)
    loo = []
    for j in order[:20]:
        keep = np.ones(len(v), dtype=bool)
        keep[j] = False
        loo.append(float(nw_t(v[keep])))
    return {
        "median_bp": float(np.median(v)),
        "winsorised_mean_bp": float(np.clip(v, lo, hi).mean()),
        "largest_abs_day": str(labels[top]),
        "largest_abs_day_bp": float(v[top]),
        "mean_without_it": float(np.mean(np.delete(v, top))),
        "loo_t_range_top20": [min(loo), max(loo)],
    }


def by_year(day: np.ndarray, days: list[dt.date]) -> dict[str, float]:
    """Mean daily net yield bp by calendar year."""
    out: dict[str, list[float]] = {}
    for d, v in zip(days, day, strict=True):
        out.setdefault(str(d.year), []).append(float(v))
    return {y: float(np.mean(vs)) for y, vs in out.items()}


def holm(p: list[float]) -> list[float]:
    """Holm step-down adjusted p-values, in the input order. NaN counts as 1."""
    raw = [1.0 if not math.isfinite(v) else float(v) for v in p]
    order = np.argsort(raw)
    m = len(raw)
    adj = np.empty(m)
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * raw[i]))
        adj[i] = run
    return [float(v) for v in adj]


def deflated_sharpe(  # noqa: PLR0917
    sr: float, n: int, trials: int, skew: float, kurt: float, var: float
) -> float:
    """Bailey and Lopez de Prado (2014) deflated Sharpe, per-observation Sharpe.

    ``var`` is the cross-sectional variance of the trial Sharpes. ``kurt`` is the
    Pearson kurtosis (3 for a normal), ``skew`` the third moment.
    """
    if trials < 2 or n < 3 or not math.isfinite(sr) or var < 0:
        return math.nan
    emc = 0.5772156649
    sr0 = math.sqrt(var) * (
        (1 - emc) * stats.norm.ppf(1 - 1 / trials) + emc * stats.norm.ppf(1 - 1 / (trials * math.e))
    )
    den = math.sqrt(max(1 - skew * sr + (kurt - 1) / 4 * sr**2, 1e-12))
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den))


def one_sided_p(t: float) -> float:
    """One-sided p of a positive mean from a Newey-West t."""
    if not math.isfinite(t):
        return 1.0
    return float(1.0 - stats.norm.cdf(t))


def two_sided_p(t: float) -> float:
    """Two-sided normal p-value."""
    if not math.isfinite(t):
        return 1.0
    return float(2.0 * (1.0 - stats.norm.cdf(abs(t))))


def welch(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    """Two-sided Welch t and p. NaN if either side has fewer than 3 observations."""
    if len(a) < 3 or len(b) < 3:
        return math.nan, math.nan
    t, p = stats.ttest_ind(a, b, equal_var=False)
    return float(t), float(p)


def clean(obj: object) -> object:
    """JSON-safe numbers. Non-finite floats become null."""
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v) for v in obj]
    if isinstance(obj, (np.floating, float)):
        v = float(obj)
        return None if not math.isfinite(v) else v
    if isinstance(obj, (np.integer, int)) and not isinstance(obj, bool):
        return int(obj)
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    return obj
