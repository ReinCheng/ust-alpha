"""Shared statistics for the DESK-1 review.

Costs stay inside ``DeskCost``. Nothing in this module writes a cost coefficient.
P&L is in bp of yield per 1k DV01 deployed (positive means the trade made money)
unless a name says otherwise. A long outright converts price bps to that unit by
dividing by modified duration: profit_bp = price_bps / duration.
"""

from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from ustalpha.config import DATA_DIR
from ustalpha.eval.desk_cost import DeskCost, load, trade_stats

DURATION: dict[str, float] = {
    "ZT": 1.9,
    "ZF": 4.1,
    "ZN": 6.3,
    "TN": 8.4,
    "ZB": 13.5,
    "UB": 18.5,
}
FACE: dict[str, float] = {
    "ZT": 200_000,
    "ZF": 100_000,
    "ZN": 100_000,
    "TN": 100_000,
    "ZB": 100_000,
    "UB": 100_000,
}
ROOTS: tuple[str, ...] = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
MIN_N = 20
DEPTH_SHARE = 0.25  # fraction of displayed top-of-book size a passive order may be


def load_study(alias: str, relative: str) -> ModuleType:
    """Import a study script by repo-relative path without running its ``main``."""
    repo = Path(__file__).resolve().parents[4]
    path = repo / relative
    spec = importlib.util.spec_from_file_location(alias, path)
    if spec is None or spec.loader is None:
        msg = f"cannot import {path}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[alias] = mod
    spec.loader.exec_module(mod)
    return mod


def cost_table() -> dict[str, DeskCost]:
    """Desk cost models keyed by root. The file is the review extract, not the repo."""
    return load(DATA_DIR / "desk_cost.toml")


def fitted_k(model: DeskCost, requested_k: float) -> float | None:
    """Requested DV01 (USD thousands) if it lies inside the fitted range, else None."""
    if requested_k < model.dv01_min_k or requested_k > model.dv01_max_k:
        return None
    return requested_k


def order_k(model: DeskCost, requested_k: float) -> float:
    """Largest fitted size that does not exceed ``requested_k`` (and is at least the minimum)."""
    return float(min(max(requested_k, model.dv01_min_k), model.dv01_max_k))


def dv01_usd_per_contract(root: str, price: float) -> float:
    """USD DV01 of one contract at ``price`` (futures points) using the study duration."""
    return DURATION[root] * (price / 100.0) * FACE[root] * 1e-4


def profit_bp(price_bps: float, root: str) -> float:
    """Yield-bp profit of a long that earned ``price_bps`` (positive price bps = profit)."""
    return price_bps / DURATION[root]


def rt_bp(model: DeskCost, k: float, round_trips: int = 1) -> float:
    """All-in cost in yield bp of ``round_trips`` round trips (two orders each) at size ``k``."""
    return float(round_trips) * model.round_trip_bp(k)


def clean(value: Any) -> Any:  # noqa: PLR0911
    """JSON-safe copy: NumPy scalars become Python, non-finite floats become None."""
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, np.ndarray):
        return clean(value.tolist())
    if isinstance(value, (np.floating, float)):
        v = float(value)
        return v if math.isfinite(v) else None
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if value is None or isinstance(value, str):
        return value
    return str(value)


def finite(x: np.ndarray) -> np.ndarray:
    """Drop non-finite values from a 1-d array."""
    v = np.asarray(x, dtype=float)
    return v[np.isfinite(v)]


def p_one_sided(t: float) -> float:
    """One-sided normal p-value for the hypothesis that the mean is positive."""
    if not math.isfinite(t):
        return 1.0
    return float(stats.norm.sf(t))


def holm(p_values: list[float]) -> list[float]:
    """Holm step-down adjusted p-values, in the input order."""
    if not p_values:
        return []
    order = np.argsort(np.asarray(p_values, dtype=float))
    m = len(p_values)
    adj = np.empty(m)
    running = 0.0
    for rank, i in enumerate(order):
        raw = p_values[int(i)]
        running = max(running, min(1.0, (m - rank) * (1.0 if not math.isfinite(raw) else raw)))
        adj[int(i)] = running
    return [float(a) for a in adj]


def deflated_sharpe(
    sr: float, n: int, n_trials: int, skew: float, kurt: float, *, var_trials: float
) -> float:
    """Bailey and Lopez de Prado (2014) deflated Sharpe, per-trade Sharpe.

    ``var_trials`` is the cross-sectional variance of the family's per-trade Sharpes.
    ``kurt`` is Pearson kurtosis (a normal distribution is 3).
    """
    if n < 10 or n_trials < 2 or not math.isfinite(sr) or not math.isfinite(var_trials):
        return math.nan
    if var_trials < 0:
        return math.nan
    emc = 0.5772156649
    z1 = float(stats.norm.ppf(1 - 1 / n_trials))
    z2 = float(stats.norm.ppf(1 - 1 / (n_trials * math.e)))
    sr0 = math.sqrt(var_trials) * ((1 - emc) * z1 + emc * z2)
    inside = 1 - skew * sr + (kurt - 1) / 4 * sr**2
    den = math.sqrt(max(inside, 1e-12))
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den))


def series_stats(net_bp: np.ndarray, calendar_years: float) -> dict[str, float]:
    """Per-trade stats of a net yield-bp series. ``calendar_years`` annualises the count."""
    v = finite(net_bp)
    per_year = len(v) / calendar_years if calendar_years > 0 else math.nan
    st = trade_stats(v, per_year if math.isfinite(per_year) else 0.0)
    if st.get("n", 0) == 0:
        return {"n": 0, "mean_net_bp": math.nan, "nw_t": math.nan, "hit_rate": math.nan,
                "sharpe_trade": math.nan, "sharpe_annual": math.nan,
                "usd_per_year_per_1k": math.nan}  # fmt: skip
    mean = float(st["mean"])
    return {
        "n": int(st["n"]),
        "mean_net_bp": mean,
        "nw_t": float(st["nw_t"]),
        "hit_rate": float(st["hit_rate"]),
        "sharpe_trade": float(st["sharpe_trade"]),
        "sharpe_annual": float(st["sharpe_annual"]),
        "usd_per_year_per_1k": mean * 1000.0 * float(per_year),
    }


def moments(x: np.ndarray) -> tuple[float, float, float]:
    """Per-trade Sharpe, Pearson skew, Pearson kurtosis. NaN when the series is short."""
    v = finite(x)
    if len(v) < 10 or float(v.std(ddof=1)) <= 0:
        return math.nan, math.nan, math.nan
    sr = float(v.mean() / v.std(ddof=1))
    return sr, float(stats.skew(v, bias=False)), float(stats.kurtosis(v, fisher=False, bias=False))


def select(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Pick the development row with the highest USD per year per 1k DV01, n >= 20.

    Validation is not an input. A row needs ``development`` from ``series_stats``.
    """
    best: dict[str, Any] | None = None
    best_score = -math.inf
    for row in rows:
        dev = row["development"]
        n = int(dev.get("n") or 0)
        score = float(dev.get("usd_per_year_per_1k") or math.nan)
        if n < MIN_N or not math.isfinite(score):
            continue
        if score > best_score:
            best_score = score
            best = row
    if best is None:
        msg = "no variant has 20 development trades"
        raise RuntimeError(msg)
    return best


def apply_holm_and_dsr(rows: list[dict[str, Any]], winner_net: np.ndarray) -> dict[str, float]:
    """Attach one-sided Holm p-values and return the winner's deflated Sharpe."""
    p_values = [p_one_sided(float(r["development"].get("nw_t") or math.nan)) for r in rows]
    for row, adj in zip(rows, holm(p_values), strict=True):
        row["holm_p_development"] = adj
    sharpes = np.array(
        [float(r["development"].get("sharpe_trade") or math.nan) for r in rows], dtype=float
    )
    var = float(np.nanvar(sharpes, ddof=1)) if np.isfinite(sharpes).sum() > 2 else math.nan
    sr, skew, kurt = moments(winner_net)
    dsr = deflated_sharpe(sr, int(finite(winner_net).size), len(rows), skew, kurt, var_trials=var)
    return {"n_variants": float(len(rows)), "deflated_sharpe_best": dsr,
            "holm_p_best": float(select(rows)["holm_p_development"]),
            "sharpe_variance_across_variants": var}  # fmt: skip


def size_trade(
    model: DeskCost,
    mean_gross_bp: float,
    sd_gross_bp: float,
    *,
    orders: int,
    trades_per_year: float,
    depth_cap_k: float | None,
) -> dict[str, float | str | None]:
    """Order size that maximises expected USD P&L, then capped by displayed depth.

    ``mean_gross_bp`` is the mean yield-bp profit before costs. The standard deviation
    of USD P&L treats the cost as fixed at the chosen size.
    """
    k_star, pnl = model.max_pnl_size(mean_gross_bp, orders=orders)
    reason = "cost_curve"
    if k_star <= 0:
        return {"order_dv01_k": 0.0, "expected_usd_per_trade": 0.0, "sd_usd_per_trade": None,
                "expected_usd_per_year": 0.0, "sd_usd_per_year": None,
                "binding": "edge_does_not_cover_the_fixed_cost",
                "trades_per_year": trades_per_year}  # fmt: skip
    k = k_star
    if depth_cap_k is not None and depth_cap_k < k:
        if depth_cap_k < model.dv01_min_k:
            return {"order_dv01_k": 0.0, "expected_usd_per_trade": 0.0, "sd_usd_per_trade": None,
                    "expected_usd_per_year": 0.0, "sd_usd_per_year": None,
                    "binding": "displayed_depth_below_the_fitted_minimum",
                    "trades_per_year": trades_per_year}  # fmt: skip
        k = depth_cap_k
        pnl = model.trade_pnl_usd(mean_gross_bp, k, orders)
        reason = "depth_share_of_top_of_book"
    sd_usd = (
        1000.0 * k * sd_gross_bp if math.isfinite(sd_gross_bp) and sd_gross_bp > 0 else math.nan
    )
    per_year = trades_per_year if math.isfinite(trades_per_year) else math.nan
    sd_year = sd_usd * math.sqrt(per_year) if math.isfinite(sd_usd) and per_year > 0 else math.nan
    return {
        "order_dv01_k": float(k),
        "expected_usd_per_trade": float(pnl),
        "sd_usd_per_trade": float(sd_usd) if math.isfinite(sd_usd) else None,
        "expected_usd_per_year": float(pnl * per_year) if per_year > 0 else None,
        "sd_usd_per_year": float(sd_year) if math.isfinite(sd_year) else None,
        "binding": reason,
        "trades_per_year": float(per_year) if math.isfinite(per_year) else None,
    }


def calendar_years(start: str, end: str) -> float:
    """Year span of a window, inclusive of both dates, using 365.25-day years."""
    a = pd.Timestamp(start)
    b = pd.Timestamp(end)
    return float((b - a).days / 365.25)


def research_cost_pbps(price: float, tick: float, face: float) -> float:
    """Public research cost: one tick plus USD 2.50, in price bps of ``price``."""
    notional = price / 100.0 * face
    return 1e4 * tick / price + 1e4 * 2.50 / notional


def _mask_stats(
    net_bp: np.ndarray, gross_bp: np.ndarray, mask: np.ndarray, n_years: float
) -> dict[str, float]:
    """Stats on one window, with the mean gross yield bp beside the net."""
    m = np.asarray(mask, dtype=bool)
    st = series_stats(np.asarray(net_bp, dtype=float)[m], n_years)
    g = finite(np.asarray(gross_bp, dtype=float)[m])
    st["mean_gross_bp"] = float(g.mean()) if len(g) else math.nan
    st["sd_gross_bp"] = float(g.std(ddof=1)) if len(g) > 1 else math.nan
    return st


def make_row(  # noqa: PLR0917
    name: str,
    family: str,
    params: dict[str, Any],
    net_bp: np.ndarray,
    gross_bp: np.ndarray,
    window: np.ndarray,
    years: dict[str, float],
) -> dict[str, Any]:
    """One searched variant. ``net_bp`` is yield-bp profit per 1k DV01 deployed."""
    return {
        "name": name,
        "family": family,
        "params": params,
        "development": _mask_stats(net_bp, gross_bp, window == "development", years["development"]),
        "validation": _mask_stats(net_bp, gross_bp, window == "validation", years["validation"]),
    }
