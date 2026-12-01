"""Daily P&L statistics, Holm adjustment and the deflated Sharpe ratio.

Yield bp is the long-futures P&L unit (price bps divided by duration). USD P&L at a
stated DV01 uses 1000 * dv01_k * yield_bp. Nothing in this module knows the desk cost.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy import stats

from ustalpha.eval.desk_cost import nw_t

DV01_K = 3.0
USD_PER_BP_AT_3K = 1000.0 * DV01_K


def annual_sharpe(values: np.ndarray) -> float:
    """Annualised Sharpe of a daily yield-bp series, sqrt(252) * mean / sd."""
    clean = np.asarray(values, dtype=np.float64)
    clean = clean[np.isfinite(clean)]
    if clean.size < 2:
        return math.nan
    scale = float(clean.std(ddof=1))
    if scale <= 0.0:
        return math.nan
    return float(clean.mean() / scale * math.sqrt(252.0))


def sharpe_moments(values: np.ndarray) -> tuple[float, float, float]:
    """Per-day Sharpe, unbiased skew and Pearson kurtosis. NaN when undefined."""
    clean = np.asarray(values, dtype=np.float64)
    clean = clean[np.isfinite(clean)]
    if clean.size < 10 or float(clean.std(ddof=1)) == 0.0:
        return math.nan, math.nan, math.nan
    sharpe = float(clean.mean() / clean.std(ddof=1))
    skew = float(stats.skew(clean, bias=False))
    kurt = float(stats.kurtosis(clean, fisher=False, bias=False))
    return sharpe, skew, kurt


def one_sided_p(t_stat: float) -> float:
    """One-sided normal p that the mean is positive, from a Newey-West t."""
    if not math.isfinite(t_stat):
        return 1.0
    return float(stats.norm.sf(t_stat))


def two_sided_p(t_stat: float) -> float:
    """Two-sided normal p. A non-finite t is treated as not significant."""
    if not math.isfinite(t_stat):
        return 1.0
    return float(2.0 * stats.norm.sf(abs(t_stat)))


def holm_adjust(p_values: np.ndarray) -> np.ndarray:
    """Holm step-down adjusted p-values, same order as the input."""
    raw = np.asarray(p_values, dtype=np.float64)
    safe = np.clip(np.where(np.isfinite(raw), raw, 1.0), 0.0, 1.0)
    order = np.argsort(safe, kind="mergesort")
    adjusted = np.empty(safe.size, dtype=np.float64)
    running = 0.0
    n_tests = int(safe.size)
    for rank, idx in enumerate(order):
        running = max(running, (n_tests - rank) * float(safe[idx]))
        adjusted[idx] = min(1.0, running)
    return adjusted


def deflated_sharpe(
    sharpe: float,
    n_obs: int,
    n_trials: int,
    skew: float,
    kurtosis: float,
    *,
    sr_variance: float,
) -> dict[str, float | int | None]:
    """Bailey and Lopez de Prado (2014) deflated Sharpe probability.

    ``sharpe`` is the per-day Sharpe of the selected trial. ``sr_variance`` is the
    cross-sectional variance of the trial Sharpes and replaces ``1 / (T - 1)``.
    ``n_trials`` is the full count searched, including failures.
    """
    payload: dict[str, float | int | None] = {
        "sr_per_day": sharpe,
        "sr0": None,
        "dsr": None,
        "dsr_z": None,
        "n_obs": n_obs,
        "n_trials": n_trials,
        "skew": skew,
        "kurtosis_pearson": kurtosis,
        "sr_cross_section_var": sr_variance,
    }
    if (
        n_obs < 10
        or n_trials < 2
        or not math.isfinite(sharpe)
        or not math.isfinite(skew)
        or not math.isfinite(kurtosis)
        or not math.isfinite(sr_variance)
        or sr_variance <= 0.0
    ):
        return payload
    euler = 0.5772156649015329
    z1 = float(stats.norm.ppf(1.0 - 1.0 / n_trials))
    z2 = float(stats.norm.ppf(1.0 - 1.0 / (n_trials * math.e)))
    sr0 = math.sqrt(sr_variance) * ((1.0 - euler) * z1 + euler * z2)
    inside = 1.0 - skew * sharpe + ((kurtosis - 1.0) / 4.0) * sharpe**2
    payload["sr0"] = float(sr0)
    if inside <= 0.0:
        return payload
    z_stat = (sharpe - sr0) * math.sqrt(n_obs - 1) / math.sqrt(inside)
    payload["dsr_z"] = float(z_stat)
    payload["dsr"] = float(stats.norm.cdf(z_stat))
    return payload


def pack_performance(daily: np.ndarray, trade: np.ndarray) -> dict[str, float | int]:
    """Headline P&L at a fixed size. ``daily`` includes flat days. ``trade`` is per fill.

    Both series are yield bp. USD/day is the daily mean at USD 3k DV01.
    """
    day = np.asarray(daily, dtype=np.float64)
    day = day[np.isfinite(day)]
    fills = np.asarray(trade, dtype=np.float64)
    fills = fills[np.isfinite(fills)]
    n_days = int(day.size)
    n_trades = int(fills.size)
    mean_day = float(day.mean()) if n_days else math.nan
    mean_trade = float(fills.mean()) if n_trades else math.nan
    per_day = (n_trades / n_days) if n_days else math.nan
    return {
        "n_days": n_days,
        "n_trades": n_trades,
        "trades_per_day": float(per_day),
        "mean_net_bp_per_trade": mean_trade,
        "daily_net_bp": mean_day,
        "usd_per_day_at_3k_dv01": mean_day * USD_PER_BP_AT_3K if n_days else math.nan,
        "nw_t": float(nw_t(day)) if n_days else math.nan,
        "hit_rate": float((fills > 0.0).mean()) if n_trades else math.nan,
        "annual_sharpe": annual_sharpe(day),
    }


def concentration(daily: np.ndarray, *, leave_one_out: bool) -> dict[str, Any]:
    """Median, 5% winsorised mean, the extreme days, and the leave-one-out t range."""
    clean = np.asarray(daily, dtype=np.float64)
    clean = clean[np.isfinite(clean)]
    if clean.size == 0:
        return {"n": 0}
    low, high = np.quantile(clean, [0.05, 0.95])
    i_max = int(np.argmax(clean))
    i_min = int(np.argmin(clean))
    out: dict[str, Any] = {
        "n": int(clean.size),
        "median_day_bp": float(np.median(clean)),
        "winsor_05_mean_bp": float(np.clip(clean, low, high).mean()),
        "max_day_bp": float(clean[i_max]),
        "mean_without_max_day_bp": float(np.mean(np.delete(clean, i_max))),
        "min_day_bp": float(clean[i_min]),
        "mean_without_min_day_bp": float(np.mean(np.delete(clean, i_min))),
    }
    if leave_one_out and 10 < clean.size <= 2600:
        loo = np.empty(clean.size, dtype=np.float64)
        for i in range(clean.size):
            loo[i] = nw_t(np.delete(clean, i))
        finite = loo[np.isfinite(loo)]
        if finite.size:
            out["loo_t_min"] = float(finite.min())
            out["loo_t_max"] = float(finite.max())
    return out


def by_year(daily: np.ndarray, years: np.ndarray) -> list[dict[str, float | int]]:
    """Per-calendar-year daily net, t and Sharpe. Flat days stay in the mean.

    Per-trade hit rates are not reconstructed from the daily sum.
    """
    rows: list[dict[str, float | int]] = []
    used = np.asarray(years)
    series = np.asarray(daily, dtype=np.float64)
    for year in sorted(set(int(v) for v in used.tolist())):
        part = series[used == year]
        part = part[np.isfinite(part)]
        mean_day = float(part.mean()) if part.size else math.nan
        rows.append(
            {
                "year": int(year),
                "n_days": int(part.size),
                "daily_net_bp": mean_day,
                "usd_per_day_at_3k_dv01": mean_day * USD_PER_BP_AT_3K if part.size else math.nan,
                "nw_t": float(nw_t(part)) if part.size else math.nan,
                "annual_sharpe": annual_sharpe(part),
            }
        )
    return rows
