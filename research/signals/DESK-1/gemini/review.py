#!/usr/bin/env python3
"""DESK-1 independent review (Gemini): re-pricing GK-112, AUC-1, EOM-1 and FOMC-1 at desk cost.

Run:
    .venv/bin/python research/signals/DESK-1/gemini/review.py

Reads only the four holdout-free study extracts and the private desk cost table under
``USTALPHA_DATA_DIR`` (defaulting to ``ustalpha.config.DATA_DIR``). Writes
``research/signals/DESK-1/gemini/results.json`` containing net P&L, Newey-West t-statistics,
Sharpe ratios, Holm-Bonferroni p-values, deflated Sharpe ratios, depth-capped sizing,
execution-realism stress tests, and programmatic causality self-checks.

Confidentiality: never writes cost parameters (``c1``, ``c2`` or per-size costs) into any output
file or stdout.
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import math
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar
from scipy import stats

from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.eval import desk_cost as dc
from ustalpha.studies import auc1, gk112

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[3]
SIGNALS_DIR = REPO_ROOT / "research" / "signals"
OUT_JSON = HERE / "results.json"

NY = ZoneInfo("America/New_York")
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
BASKET4 = ("ZF", "ZN", "ZB", "UB")
BASKET5 = ("ZT", "ZF", "ZN", "ZB", "UB")
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
FACE = {
    "ZT": 200_000.0,
    "ZF": 100_000.0,
    "ZN": 100_000.0,
    "TN": 100_000.0,
    "ZB": 100_000.0,
    "UB": 100_000.0,
}
TICK_DEFAULT = {
    "ZT": 1.0 / 256.0,
    "ZF": 1.0 / 128.0,
    "ZN": 1.0 / 64.0,
    "TN": 1.0 / 64.0,
    "ZB": 1.0 / 32.0,
    "UB": 1.0 / 32.0,
}
FEES_USD_RT = 2.50
TOB_SHARE_CAP = 0.25  # max realistic single-clip share of median min-side TOB DV01
MIN_DEV_TRADES_SELECT = 25


# --------------------------------------------------------------------------- shared utilities


def load_desk_cost() -> dict[str, dc.DeskCost]:
    """Load the private desk execution cost table from DATA_DIR."""
    p = DATA_DIR / "desk_cost.toml"
    if p.is_file():
        return dc.load(p)
    return dc.load()


def import_study(signal_id: str, researcher: str = "claude") -> ModuleType:
    """Import a prior study's ``study.py`` module without altering global state."""
    mod_name = f"_desk1_{signal_id.lower().replace('-', '_')}_{researcher}"
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    path = SIGNALS_DIR / signal_id / researcher / "study.py"
    spec = importlib.util.spec_from_file_location(mod_name, path)
    if spec is None or spec.loader is None:
        msg = f"could not load {path}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def nw_t_lag(x: np.ndarray | pd.Series, *, lag: int | None = None) -> float:
    """Newey-West t-statistic of the mean; auto Bartlett lag if ``lag`` is None."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    use_lag = math.floor(4 * (n / 100) ** (2 / 9)) if lag is None else lag
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, use_lag + 1):
        s += 2.0 * (1.0 - k / (use_lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def holm_adjust(pvals: list[float]) -> list[float]:
    """Holm step-down adjusted p-values in original input order."""
    if not pvals:
        return []
    order = np.argsort(pvals)
    m = len(pvals)
    adj = np.empty(m, dtype=float)
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvals[idx]))
        adj[idx] = running
    return adj.tolist()


def p_one_sided(t_val: float) -> float:
    """Normal one-sided p-value for H1: mean > 0."""
    return float(stats.norm.sf(t_val)) if math.isfinite(t_val) else 1.0


def p_two_sided(t_val: float) -> float:
    """Normal two-sided p-value."""
    return float(2.0 * stats.norm.sf(abs(t_val))) if math.isfinite(t_val) else 1.0


def deflated_sharpe(
    sr: float,
    n: int,
    n_trials: int,
    skew: float,
    kurt_pearson: float,
    *,
    var_trials: float,
) -> float:
    """Bailey and Lopez de Prado (2014) deflated Sharpe ratio probability."""
    if not (math.isfinite(sr) and math.isfinite(var_trials)) or n < 10 or n_trials < 2:
        return math.nan
    if var_trials <= 0:
        return math.nan
    emc = 0.5772156649
    z1 = float(stats.norm.ppf(1.0 - 1.0 / n_trials))
    z2 = float(stats.norm.ppf(1.0 - 1.0 / (n_trials * math.e)))
    sr0 = math.sqrt(var_trials) * ((1.0 - emc) * z1 + emc * z2)
    denom = math.sqrt(max(1.0 - skew * sr + ((kurt_pearson - 1.0) / 4.0) * sr * sr, 1e-12))
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / denom))


def series_stats(
    net_bp: np.ndarray | pd.Series,
    *,
    per_year: float,
    lag: int | None = None,
    traded_mask: np.ndarray | pd.Series | None = None,
    duration_pbps: float | None = None,
) -> dict[str, Any]:
    """Compute standardized performance statistics for a per-event net yield-bp series."""
    v = np.asarray(net_bp, dtype=float)
    ok = np.isfinite(v)
    v = v[ok]
    n_ev = len(v)
    if n_ev == 0:
        return {"n_events": 0, "n_trades": 0}
    if traded_mask is not None:
        tr = np.asarray(traded_mask, dtype=bool)[ok]
        n_tr = int(tr.sum())
        tr_vals = v[tr]
    else:
        n_tr = n_ev
        tr_vals = v
    mean_bp = float(v.mean())
    sd_bp = float(v.std(ddof=1)) if n_ev > 1 else math.nan
    sr_ev = mean_bp / sd_bp if (sd_bp > 0 and math.isfinite(sd_bp)) else math.nan
    sr_ann = sr_ev * math.sqrt(per_year) if math.isfinite(sr_ev) and per_year > 0 else math.nan
    out: dict[str, Any] = {
        "n_events": n_ev,
        "n_trades": n_tr,
        "mean_net_bp": mean_bp,
        "median_net_bp": float(np.median(v)),
        "sd_net_bp": sd_bp,
        "nw_t": nw_t_lag(v, lag=lag),
        "hit_rate": float((tr_vals > 0).mean()) if len(tr_vals) > 0 else math.nan,
        "sharpe_trade": sr_ev,
        "sharpe_annual": sr_ann,
        "skew": float(stats.skew(v)) if n_ev > 2 else math.nan,
        "kurt_pearson": float(stats.kurtosis(v, fisher=False)) if n_ev > 3 else math.nan,
    }
    if traded_mask is not None and len(tr_vals) > 0:
        out["mean_net_per_trade_bp"] = float(tr_vals.mean())
        out["nw_t_per_trade"] = nw_t_lag(tr_vals, lag=lag)
    if duration_pbps is not None:
        out["mean_net_pbps"] = mean_bp * duration_pbps
        out["median_net_pbps"] = float(np.median(v)) * duration_pbps
        if traded_mask is not None and len(tr_vals) > 0:
            out["mean_net_per_trade_pbps"] = float(tr_vals.mean()) * duration_pbps
    return out


def concentration_lines(net_bp: pd.Series) -> dict[str, Any]:
    """Concentration diagnostics (winsorized mean, largest event, leave-one-out NW t range)."""
    v = net_bp.dropna()
    if len(v) < 10:
        return {}
    lo, hi = float(v.quantile(0.05)), float(v.quantile(0.95))
    w = v.clip(lo, hi)
    top_idx = v.idxmax()
    rest = v.drop(top_idx)
    loo = [t for t in (nw_t_lag(v.drop(k)) for k in v.index) if math.isfinite(t)]
    return {
        "median_net_bp": float(v.median()),
        "winsorised_5pct_mean_net_bp": float(w.mean()),
        "winsorised_5pct_nw_t": nw_t_lag(w),
        "largest_event_net_bp": float(v.max()),
        "largest_event_key": str(top_idx),
        "mean_without_largest_net_bp": float(rest.mean()),
        "nw_t_without_largest": nw_t_lag(rest),
        "leave_one_out_nw_t_min": min(loo) if loo else math.nan,
        "leave_one_out_nw_t_max": max(loo) if loo else math.nan,
    }


def apply_multiple_testing(variants: list[dict[str, Any]]) -> dict[str, Any]:
    """Apply Holm-Bonferroni and Bailey-Lopez de Prado DSR across all evaluated variants."""
    n_total = len(variants)
    p1 = [p_one_sided(float(v["development"].get("nw_t", math.nan))) for v in variants]
    p2 = [p_two_sided(float(v["development"].get("nw_t", math.nan))) for v in variants]
    h1 = holm_adjust(p1)
    h2 = holm_adjust(p2)
    for v, a1, a2 in zip(variants, h1, h2, strict=True):
        v["holm_p_one_sided"] = a1
        v["holm_p_two_sided"] = a2
    srs = np.array(
        [float(v["development"].get("sharpe_trade", math.nan)) for v in variants],
        dtype=float,
    )
    finite_srs = srs[np.isfinite(srs)]
    var_trials = float(np.var(finite_srs, ddof=1)) if len(finite_srs) > 1 else math.nan
    for v in variants:
        dev = v["development"]
        v["dsr_family"] = deflated_sharpe(
            float(dev.get("sharpe_trade", math.nan)),
            int(dev.get("n_events", 0)),
            n_total,
            float(dev.get("skew", 0.0)),
            float(dev.get("kurt_pearson", 3.0)),
            var_trials=var_trials,
        )
    return {
        "n_total_variants": n_total,
        "var_trial_sharpes": var_trials,
        "n_holm_one_sided_lt_005": int(sum(1 for a in h1 if a < 0.05)),
        "n_holm_two_sided_lt_005_pos": int(
            sum(
                1
                for v, a in zip(variants, h2, strict=True)
                if a < 0.05 and float(v["development"].get("mean_net_bp", -1.0)) > 0
            )
        ),
    }


def measure_tob_liquidity() -> dict[str, dict[str, dict[str, float]]]:
    """Measure empirical TOB min-side DV01 (USD k) and spreads from gk112 bbo-1s quotes."""
    q = gk112.spreads()
    ev = gk112.events()[["session_date", "kinds"]]
    q = q.merge(ev, on="session_date", how="left")
    t = q["ts"].dt.tz_convert(NY)
    sec = t.dt.hour * 3600 + t.dt.minute * 60 + t.dt.second
    q["mid"] = 0.5 * (q["bid_px_00"] + q["ask_px_00"])
    q["dv01_per_contract_usd"] = (
        q["mid"] / 100.0 * q["root"].map(FACE) * q["root"].map(DURATION) / 1e4
    )
    q["tob_min_dv01_k"] = (
        np.minimum(q["bid_sz_00"], q["ask_sz_00"]) * q["dv01_per_contract_usd"] / 1000.0
    )
    q["spr_ticks"] = (q["ask_px_00"] - q["bid_px_00"]) / q["root"].map(TICK_DEFAULT)
    tier1 = q["kinds"].fillna("").str.contains("empsit|cpi")
    regimes = {
        "calm_850_905": sec >= 8 * 3600 + 50 * 60,
        "all_release_831_832": (sec >= 8 * 3600 + 31 * 60) & (sec < 8 * 3600 + 32 * 60),
        "tier1_831_832": tier1 & (sec >= 8 * 3600 + 31 * 60) & (sec < 8 * 3600 + 32 * 60),
        "tier1_831_835": tier1 & (sec >= 8 * 3600 + 31 * 60) & (sec < 8 * 3600 + 35 * 60),
    }
    out: dict[str, dict[str, dict[str, float]]] = {}
    for name, mask in regimes.items():
        sub = q[mask]
        out[name] = {}
        for r in ROOTS:
            g = sub[sub["root"] == r]
            med_k = float(g["tob_min_dv01_k"].median())
            out[name][r] = {
                "tob_min_median_dv01_k": med_k,
                "tob_min_p25_dv01_k": float(g["tob_min_dv01_k"].quantile(0.25)),
                "cap_25pct_dv01_k": TOB_SHARE_CAP * med_k,
                "spread_median_ticks": float(g["spr_ticks"].median()),
                "spread_mean_ticks": float(g["spr_ticks"].mean()),
                "pct_wider_than_1tick": float((g["spr_ticks"] > 1.001).mean()),
            }
    return out


# --------------------------------------------------------------------------- portfolio sizing


@dataclass(frozen=True)
class LegSpec:
    """One execution leg in a portfolio/spread/single-contract trade."""

    root: str
    weight: float  # signed DV01 weight per 1 unit of portfolio DV01 (abs weight = order DV01 ratio)
    orders_per_trade: int = 2  # 2 for one round trip, 4 for two-leg auction


def portfolio_cost_bp(
    legs: list[LegSpec],
    cost: dict[str, dc.DeskCost],
    size_dv01_k: float,
) -> float:
    """Total portfolio desk cost in bp per unit of portfolio DV01 at portfolio size ``size_dv01_k``.

    For each leg ``i`` with order DV01 ``k_i = min(|w_i| * K, dv01_max_k_i)``, contributes
    ``|w_i| * orders_i * order_cost_bp_i(k_i)``.
    """
    total = 0.0
    for lg in legs:
        w = abs(lg.weight)
        m = cost[lg.root]
        k_leg = min(w * size_dv01_k, m.dv01_max_k)
        total += w * lg.orders_per_trade * m.order_cost_bp(k_leg)
    return total


def max_valid_size_k(
    legs: list[LegSpec],
    cost: dict[str, dc.DeskCost],
    tob_caps: dict[str, float] | None = None,
) -> tuple[float, float]:
    """Return (k_min_dv01_k, k_max_dv01_k) keeping every leg inside its fitted (and TOB) bounds."""
    k_max = math.inf
    k_min = 0.0
    for lg in legs:
        w = abs(lg.weight)
        if w <= 0:
            continue
        m = cost[lg.root]
        leg_hi = m.dv01_max_k
        if tob_caps is not None:
            leg_hi = min(leg_hi, tob_caps[lg.root])
        k_max = min(k_max, leg_hi / w)
        k_min = max(k_min, m.dv01_min_k / w)
    if not math.isfinite(k_max) or k_max <= 0:
        return 0.0, 0.0
    return min(k_min, k_max), k_max


def optimize_portfolio_size(
    gross_bp_series: np.ndarray,
    legs: list[LegSpec],
    cost: dict[str, dc.DeskCost],
    *,
    per_year: float,
    tob_caps: dict[str, float] | None = None,
    val_gross_bp: np.ndarray | None = None,
    val_per_year: float | None = None,
) -> dict[str, Any]:
    """Find portfolio DV01 ``K*`` maximizing expected USD P&L per trade on ``gross_bp_series``.

    Evaluates the fitted-range cap (and optional TOB depth cap). Never leaks cost parameters.
    Also evaluates the development-selected ``K*`` out-of-sample on ``val_gross_bp`` when given.
    """
    v = gross_bp_series[np.isfinite(gross_bp_series)]
    if len(v) < 2:
        return {"order_dv01_k": 0.0, "expected_usd_per_trade": 0.0, "expected_usd_per_year": 0.0}
    mean_g = float(v.mean())
    sd_g = float(v.std(ddof=1))
    k_lo, k_hi = max_valid_size_k(legs, cost, tob_caps)
    if k_hi <= 0:
        return {"order_dv01_k": 0.0, "expected_usd_per_trade": 0.0, "expected_usd_per_year": 0.0}
    grid = np.linspace(k_lo, k_hi, 2001)
    best_k = 0.0
    best_pnl = 0.0
    for k in grid:
        kf = float(k)
        c_bp = portfolio_cost_bp(legs, cost, kf)
        pnl = 1000.0 * kf * (mean_g - c_bp)
        if pnl > best_pnl:
            best_pnl = pnl
            best_k = kf
    if best_pnl <= 0:
        best_k, best_pnl = 0.0, 0.0
    sd_usd = 1000.0 * best_k * sd_g
    out: dict[str, Any] = {
        "order_dv01_k": round(best_k, 3),
        "cap_bound_dv01_k": round(k_hi, 3),
        "cap_binds": bool(best_k >= k_hi - 1e-3 and best_k > 0),
        "trades_per_year_dev": per_year,
        "expected_usd_per_trade_dev": best_pnl,
        "sd_usd_per_trade_dev": sd_usd,
        "expected_usd_per_year_dev": best_pnl * per_year,
        "sd_usd_per_year_dev": sd_usd * math.sqrt(per_year),
    }
    if val_gross_bp is not None:
        vv = val_gross_bp[np.isfinite(val_gross_bp)]
        vpy = val_per_year if val_per_year is not None else per_year
        if len(vv) > 1 and best_k > 0:
            c_bp_val = portfolio_cost_bp(legs, cost, best_k)
            val_mean_usd = 1000.0 * best_k * (float(vv.mean()) - c_bp_val)
            val_sd_usd = 1000.0 * best_k * float(vv.std(ddof=1))
        else:
            val_mean_usd, val_sd_usd = 0.0, 0.0
        out["trades_per_year_val"] = vpy
        out["expected_usd_per_trade_val_at_dev_size"] = val_mean_usd
        out["sd_usd_per_trade_val_at_dev_size"] = val_sd_usd
        out["expected_usd_per_year_val_at_dev_size"] = val_mean_usd * vpy
        out["sd_usd_per_year_val_at_dev_size"] = val_sd_usd * math.sqrt(vpy)
    return out


def optimize_pooled_size(
    dev_df: pd.DataFrame,
    val_df: pd.DataFrame,
    cost: dict[str, dc.DeskCost],
    *,
    orders_per_trade: int,
    dev_per_year: float,
    val_per_year: float,
    tob_caps: dict[str, float] | None = None,
    root_col: str = "map_root",
    gross_col: str = "gross_bp",
) -> dict[str, Any]:
    """Optimize a uniform order size ``K*`` (capped per root) for a pooled multi-root strategy."""
    d = dev_df.dropna(subset=[gross_col]).copy()
    v = val_df.dropna(subset=[gross_col]).copy()
    if d.empty:
        return {"order_dv01_k": 0.0, "expected_usd_per_trade_dev": 0.0}
    caps = {
        r: min(cost[r].dv01_max_k, tob_caps[r]) if tob_caps else cost[r].dv01_max_k
        for r in d[root_col].unique()
    }
    k_hi = max(caps.values())
    grid = np.linspace(0.0, k_hi, 1001)
    roots_d = d[root_col].to_numpy()
    g_d = d[gross_col].to_numpy(dtype=float)

    def eval_usd(roots_arr: np.ndarray, gross_arr: np.ndarray, k_target: float) -> np.ndarray:
        pnls = np.empty(len(gross_arr), dtype=float)
        for i, (r, g) in enumerate(zip(roots_arr, gross_arr, strict=True)):
            m = cost[str(r)]
            cap_r = min(m.dv01_max_k, tob_caps[str(r)]) if tob_caps else m.dv01_max_k
            ke = min(k_target, cap_r)
            pnls[i] = 1000.0 * ke * (g - orders_per_trade * m.order_cost_bp(ke))
        return pnls

    best_k = 0.0
    best_mean = 0.0
    for k in grid:
        kf = float(k)
        if kf <= 0:
            continue
        m_usd = float(eval_usd(roots_d, g_d, kf).mean())
        if m_usd > best_mean:
            best_mean = m_usd
            best_k = kf
    dev_pnls = eval_usd(roots_d, g_d, best_k) if best_k > 0 else np.zeros(len(g_d))
    val_pnls = (
        eval_usd(v[root_col].to_numpy(), v[gross_col].to_numpy(dtype=float), best_k)
        if best_k > 0 and not v.empty
        else np.zeros(len(v))
    )
    sd_d = float(dev_pnls.std(ddof=1)) if len(dev_pnls) > 1 else math.nan
    sd_v = float(val_pnls.std(ddof=1)) if len(val_pnls) > 1 else math.nan
    mean_v = float(val_pnls.mean()) if len(val_pnls) > 0 else 0.0
    eff_dv01_d = float(np.mean([min(best_k, caps[str(r)]) for r in roots_d])) if best_k > 0 else 0.0
    return {
        "target_order_dv01_k": round(best_k, 3),
        "effective_mean_order_dv01_k": round(eff_dv01_d, 3),
        "cap_binds_any_root": bool(any(best_k >= c - 1e-3 for c in caps.values()) and best_k > 0),
        "trades_per_year_dev": dev_per_year,
        "expected_usd_per_trade_dev": float(dev_pnls.mean()),
        "sd_usd_per_trade_dev": sd_d,
        "expected_usd_per_year_dev": float(dev_pnls.mean()) * dev_per_year,
        "sd_usd_per_year_dev": sd_d * math.sqrt(dev_per_year),
        "trades_per_year_val": val_per_year,
        "expected_usd_per_trade_val_at_dev_size": mean_v,
        "sd_usd_per_trade_val_at_dev_size": sd_v,
        "expected_usd_per_year_val_at_dev_size": mean_v * val_per_year,
        "sd_usd_per_year_val_at_dev_size": sd_v * math.sqrt(val_per_year),
    }


def optimize_continuous_size(
    signal_arr: np.ndarray,
    fwd_bp_arr: np.ndarray,
    root: str,
    cost: dict[str, dc.DeskCost],
    *,
    per_year: float,
    tob_caps: dict[str, float] | None = None,
    val_signal: np.ndarray | None = None,
    val_fwd_bp: np.ndarray | None = None,
    val_per_year: float | None = None,
) -> dict[str, Any]:
    """Optimize unit DV01 ``k_unit`` for signal ``s`` with order ``min(|s|*k_unit, cap)``."""
    m = cost[root]
    cap_k = min(m.dv01_max_k, tob_caps[root]) if tob_caps else m.dv01_max_k
    ok = np.isfinite(signal_arr) & np.isfinite(fwd_bp_arr)
    s_d, f_d = signal_arr[ok], fwd_bp_arr[ok]

    def eval_arr(s_vec: np.ndarray, f_vec: np.ndarray, k_unit: float) -> tuple[np.ndarray, float]:
        k_e = np.minimum(np.abs(s_vec) * k_unit, cap_k)
        c_bp = np.array([2.0 * m.order_cost_bp(float(ke)) if ke > 0 else 0.0 for ke in k_e])
        pnls = 1000.0 * k_e * (np.sign(s_vec) * f_vec - c_bp)
        traded = k_e > 0
        mean_k = float(k_e[traded].mean()) if traded.any() else 0.0
        return pnls, mean_k

    best_ku = 0.0
    best_mean = 0.0
    for ku in np.linspace(0.0, cap_k, 401):
        kuf = float(ku)
        if kuf <= 0:
            continue
        pnls, _ = eval_arr(s_d, f_d, kuf)
        mu = float(pnls.mean())
        if mu > best_mean:
            best_mean = mu
            best_ku = kuf
    dev_pnls, dev_mean_k = eval_arr(s_d, f_d, best_ku) if best_ku > 0 else (np.zeros(len(s_d)), 0.0)
    sd_d = float(dev_pnls.std(ddof=1)) if len(dev_pnls) > 1 else math.nan
    out: dict[str, Any] = {
        "unit_dv01_k": round(best_ku, 3),
        "mean_traded_order_dv01_k": round(dev_mean_k, 3),
        "cap_bound_dv01_k": round(cap_k, 3),
        "events_per_year_dev": per_year,
        "expected_usd_per_event_dev": float(dev_pnls.mean()),
        "sd_usd_per_event_dev": sd_d,
        "expected_usd_per_year_dev": float(dev_pnls.mean()) * per_year,
        "sd_usd_per_year_dev": sd_d * math.sqrt(per_year),
    }
    if val_signal is not None and val_fwd_bp is not None:
        okv = np.isfinite(val_signal) & np.isfinite(val_fwd_bp)
        sv, fv = val_signal[okv], val_fwd_bp[okv]
        vpy = val_per_year if val_per_year is not None else per_year
        vp, _ = eval_arr(sv, fv, best_ku) if best_ku > 0 else (np.zeros(len(sv)), 0.0)
        sd_v = float(vp.std(ddof=1)) if len(vp) > 1 else math.nan
        out["events_per_year_val"] = vpy
        out["expected_usd_per_event_val_at_dev_size"] = float(vp.mean())
        out["sd_usd_per_event_val_at_dev_size"] = sd_v
        out["expected_usd_per_year_val_at_dev_size"] = float(vp.mean()) * vpy
        out["sd_usd_per_year_val_at_dev_size"] = sd_v * math.sqrt(vpy)
    return out


# --------------------------------------------------------------------------- SIGNAL 1: GK-112


def _gk112_passive_fill(
    bars: pd.DataFrame,
    t_in: pd.Timestamp,
    t_out: pd.Timestamp,
    *,
    direction: float,
    limit_px: float,
    patience_s: int,
    chase: bool,
) -> tuple[float, float, bool, bool]:
    """Causal passive limit fill on 1s trade bars: returns (p_in, p_out, filled, chased).

    Strict trade-through rule: buy fills at ``limit_px`` iff a bar in ``[t_in, t_in + W)`` has
    ``low < limit_px``; sell fills iff ``high > limit_px``.
    """
    t_lim_end = min(t_in + pd.Timedelta(seconds=patience_s), t_out)
    w_lim = bars[(bars["ts"] >= t_in) & (bars["ts"] < t_lim_end)]
    hit = w_lim[w_lim["low"] < limit_px] if direction > 0 else w_lim[w_lim["high"] > limit_px]
    if not hit.empty:
        ts_fill = hit["ts"].iloc[0]
        w_exit = bars[(bars["ts"] >= ts_fill) & (bars["ts"] < t_out)]
        if w_exit.empty:
            return math.nan, math.nan, False, False
        return limit_px, float(w_exit["close"].iloc[-1]), True, False
    if not chase:
        return math.nan, math.nan, False, False
    w_after = bars[(bars["ts"] >= t_lim_end) & (bars["ts"] < t_out)]
    if w_after.empty:
        return math.nan, math.nan, False, False
    return float(w_after["open"].iloc[0]), float(w_after["close"].iloc[-1]), True, True


def _gk112_build_root_extended(  # noqa: PLR0915
    st: ModuleType, root: str, days: pd.DataFrame
) -> pd.DataFrame:
    """Build extended per-event table for GK-112 (h=1m, form30s, efficiency, passive)."""
    bad = st.excluded_days(root)
    m1 = gk112.bars_1m(root)
    roll_days = set(m1.loc[m1["roll_session"], "session_date"])
    d = days.copy()
    d["hh"], d["mm"] = 8, 30
    d = d[~d["session_date"].isin(bad | roll_days)].reset_index(drop=True)
    d["t0"] = [st.ny(x, 8, 30) for x in d["session_date"]]
    d["key"] = np.arange(len(d))
    win = pd.DataFrame(
        {
            "key": d["key"],
            "start": d["t0"] - pd.Timedelta(minutes=5),
            "end": d["t0"] + pd.Timedelta(minutes=33),
        }
    )
    bars = gk112.bars_1s_windows(root, win)
    by_key = dict(tuple(bars.groupby("key", sort=False)))
    spreads = st.spread_ticks_by_root()
    ticks = st.tick_table()
    all_h = (1, 2, 3, 5, 15, 30)
    rows: list[dict[str, Any]] = []
    for _, e in d.iterrows():
        b = by_key.get(e["key"])
        if b is None or b.empty:
            continue
        t0 = e["t0"]
        pr = st.event_prices(b, t0)
        if not (pr.p_pre > 0 and pr.p_first > 0):
            continue
        t_dec = t0 + pd.Timedelta(minutes=1)
        pre = b[b["ts"] < t0]
        m1_bars = b[(b["ts"] >= t0) & (b["ts"] < t_dec)]
        hi1 = float(m1_bars["high"].max()) if len(m1_bars) else math.nan
        lo1 = float(m1_bars["low"].min()) if len(m1_bars) else math.nan
        rng1 = hi1 - lo1
        eff1 = abs(pr.p_first - pr.p_pre) / rng1 if (rng1 > 0 and math.isfinite(rng1)) else 0.0
        p_30s = st.last_close(b, t0, t0 + pd.Timedelta(seconds=30))
        fwd_30s_h3 = (
            st.fwd_return(b, t0 + pd.Timedelta(seconds=30), 1, 3)
            if (p_30s > 0 and math.isfinite(p_30s))
            else math.nan
        )
        sym = str(pre["symbol"].iloc[-1])
        iid = int(pre["instrument_id"].iloc[-1])
        tick = st.tick_asof(ticks, iid, sym, e["session_date"])
        if not (tick > 0 and math.isfinite(tick)):
            tick = TICK_DEFAULT[root]
        row: dict[str, Any] = {
            "session_date": e["session_date"],
            "kinds": str(e["kinds"]),
            "t0": t0,
            "p_pre": pr.p_pre,
            "p_first": pr.p_first,
            "p_30s": p_30s,
            "eff1": eff1,
            "tick": tick,
            "symbol": sym,
            "instrument_id": iid,
            "cost_res_pbps": st.cost_pbps(root, pr.p_pre, spreads[root], tick),
            "cost_res15_pbps": st.cost_pbps(root, pr.p_pre, 1.5 * spreads[root], tick),
            "half_spread_pbps": (
                1e4 * (0.5 * spreads[root] * tick) / pr.p_pre
                + 1e4 * (0.5 * FEES_USD_RT) / (pr.p_pre / 100.0 * FACE[root])
            ),
            "fwd_30s_d1_h3": fwd_30s_h3,
        }
        for dl in (1, 5, 60):
            for h in all_h:
                if dl != 1 and h not in (5, 15, 30):
                    continue
                row[f"fwd_d{dl}_h{h}"] = st.fwd_return(b, t_dec, dl, h)
        # Passive entry forward returns (computed for both sign=+1 and sign=-1 strictly causally)
        t_in = t_dec + pd.Timedelta(seconds=1)
        for sgn_lbl, sgn in (("pos", 1.0), ("neg", -1.0)):
            p_i, p_o, fl, _ = _gk112_passive_fill(
                b,
                t_in,
                t_in + pd.Timedelta(minutes=3),
                direction=sgn,
                limit_px=pr.p_first,
                patience_s=30,
                chase=False,
            )
            row[f"pass_atP1_h3_W30_{sgn_lbl}"] = 1e4 * (p_o - p_i) / p_i if fl else math.nan
            p_i, p_o, fl, ch = _gk112_passive_fill(
                b,
                t_in,
                t_in + pd.Timedelta(minutes=3),
                direction=sgn,
                limit_px=pr.p_first,
                patience_s=15,
                chase=True,
            )
            row[f"passchase_atP1_h3_W15_{sgn_lbl}"] = 1e4 * (p_o - p_i) / p_i if fl else math.nan
            row[f"passchase_atP1_h3_W15_chased_{sgn_lbl}"] = ch
            p_i, p_o, fl, _ = _gk112_passive_fill(
                b,
                t_in,
                t_in + pd.Timedelta(minutes=30),
                direction=sgn,
                limit_px=pr.p_first - sgn * tick,
                patience_s=60,
                chase=False,
            )
            row[f"pass_1t_h30_W60_{sgn_lbl}"] = 1e4 * (p_o - p_i) / p_i if fl else math.nan
            p_i, p_o, fl, _ = _gk112_passive_fill(
                b,
                t_in,
                t_in + pd.Timedelta(minutes=30),
                direction=sgn,
                limit_px=pr.p_first,
                patience_s=60,
                chase=False,
            )
            row[f"pass_atP1_h30_W60_{sgn_lbl}"] = 1e4 * (p_o - p_i) / p_i if fl else math.nan
        rows.append(row)
    ev = pd.DataFrame(rows)
    if ev.empty:
        return ev
    ev["r1_pbps"] = 1e4 * (ev["p_first"] - ev["p_pre"]) / ev["p_pre"]
    ev["r30s_pbps"] = 1e4 * (ev["p_30s"] - ev["p_pre"]) / ev["p_pre"]
    gaps = pd.to_datetime(ev["session_date"]).diff().dt.days.fillna(0) > st.GAP_DAYS
    ev["segment"] = gaps.cumsum()
    ev["sigma_pbps"] = ev.groupby("segment")["r1_pbps"].transform(st.scale)
    floor = 0.5 * ev["tick"] / ev["p_pre"] * 1e4
    ev["sigma_pbps"] = ev["sigma_pbps"].where(ev["sigma_pbps"] != 0, floor)
    ev["z1"] = (ev["r1_pbps"] / ev["sigma_pbps"]).clip(-st.CLIP, st.CLIP)
    ev["sigma30s_pbps"] = ev.groupby("segment")["r30s_pbps"].transform(st.scale)
    ev["sigma30s_pbps"] = ev["sigma30s_pbps"].where(ev["sigma30s_pbps"] != 0, floor)
    ev["z30s"] = (ev["r30s_pbps"] / ev["sigma30s_pbps"]).clip(-st.CLIP, st.CLIP)
    return ev.dropna(subset=["z1"]).reset_index(drop=True)


def _gk112_events_per_year(df: pd.DataFrame) -> float:
    if len(df) < 2:
        return 0.0
    yrs = max((pd.Timestamp(df["t0"].max()) - pd.Timestamp(df["t0"].min())).days / 365.25, 1e-9)
    return len(df) / yrs


def _gk112_eval_single(
    df: pd.DataFrame,
    root: str,
    *,
    form: str,
    delay: int,
    h: int,
    sign_mult: float,
    cost_bp_rt: float | np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (net_bp, gross_bp, traded_mask) for a single-root GK-112 rule."""
    fwd_col = f"fwd_d{delay}_h{h}"
    ok = df[fwd_col].notna().to_numpy()
    sub = df.loc[ok]
    z = sub["z1"].to_numpy(dtype=float)
    f_bp = sub[fwd_col].to_numpy(dtype=float) / DURATION[root]
    if form == "cont":
        s = sign_mult * z
    else:
        k = float(form[1:])
        s = sign_mult * np.sign(z) * (np.abs(z) >= k)
    gross = s * f_bp
    c_arr = (
        np.asarray(cost_bp_rt, dtype=float)[ok]
        if isinstance(cost_bp_rt, np.ndarray)
        else cost_bp_rt
    )
    net = gross - np.abs(s) * c_arr
    return net, gross, s != 0


def run_gk112(  # noqa: PLR0912, PLR0915
    cost: dict[str, dc.DeskCost],
    tob: dict[str, dict[str, dict[str, float]]],
) -> dict[str, Any]:
    """Execute full DESK-1 review for GK-112 (fade and ride)."""
    st = import_study("GK-112", "claude")
    days = gk112.events()
    per_root = {r: _gk112_build_root_extended(st, r, days) for r in ROOTS}
    tob_t1 = {r: tob["tier1_831_832"][r]["cap_25pct_dv01_k"] for r in ROOTS}
    tob_all = {r: tob["all_release_831_832"][r]["cap_25pct_dv01_k"] for r in ROOTS}

    def win_df(df: pd.DataFrame, name: str) -> pd.DataFrame:
        return st.window(df, name).reset_index(drop=True)

    # 1. Primary re-pricing: Fade (ZN -z1 30m), Ride mirror (ZN +z1 30m), GK-112C (ZN +z1 3m)
    zn = per_root["ZN"]
    primary_out: dict[str, Any] = {}
    for label, sign_m, h_m in (
        ("primary_fade_ZN_30m", -1.0, 30),
        ("ride_mirror_ZN_30m", 1.0, 30),
        ("gk112c_ride_ZN_3m", 1.0, 3),
    ):
        block: dict[str, Any] = {}
        for sz_lbl, k_sz in (("desk_1k", 1.0), ("desk_10k", 10.0), ("research_cost", -1.0)):
            w_res: dict[str, Any] = {}
            for w in ("development", "validation"):
                ew = win_df(zn, w)
                c_rt: float | np.ndarray = (
                    (ew["cost_res_pbps"] / DURATION["ZN"]).to_numpy(dtype=float)
                    if k_sz < 0
                    else cost["ZN"].round_trip_bp(k_sz)
                )
                net, _, tr = _gk112_eval_single(
                    ew,
                    "ZN",
                    form="cont",
                    delay=1,
                    h=h_m,
                    sign_mult=sign_m,
                    cost_bp_rt=c_rt,
                )
                w_res[w] = series_stats(
                    net,
                    per_year=_gk112_events_per_year(ew),
                    lag=1,
                    traded_mask=tr,
                    duration_pbps=DURATION["ZN"],
                )
            block[sz_lbl] = w_res
        primary_out[label] = block

    # 2a. Pre-registered 216 fade variants at desk 1k
    variants: list[dict[str, Any]] = []
    series_store: dict[str, dict[str, Any]] = {}
    for r in ROOTS:
        ev_r = per_root[r]
        c1k = cost[r].round_trip_bp(1.0)
        for h in (5, 15, 30):
            for form in ("cont", "k0.5", "k1", "k2"):
                for dl in (1, 5, 60):
                    vid = f"prereg_fade_{r}_h{h}_{form}_d{dl}"
                    rec: dict[str, Any] = {
                        "id": vid,
                        "family": "prereg_fade",
                        "root": r,
                        "h_min": h,
                        "form": form,
                        "delay_s": dl,
                    }
                    store_w: dict[str, Any] = {
                        "legs": [LegSpec(r, 1.0, 2)],
                        "root": r,
                        "form": form,
                    }
                    for w in ("development", "validation"):
                        ew = win_df(ev_r, w)
                        net, gross, tr = _gk112_eval_single(
                            ew, r, form=form, delay=dl, h=h, sign_mult=-1.0, cost_bp_rt=c1k
                        )
                        py = _gk112_events_per_year(ew)
                        rec[w] = series_stats(net, per_year=py, lag=1, traded_mask=tr)
                        store_w[w] = {
                            "net_bp": net,
                            "gross_bp": gross,
                            "traded": tr,
                            "per_year": py,
                            "df": ew,
                            "delay": dl,
                            "h": h,
                            "sign_mult": -1.0,
                        }
                    variants.append(rec)
                    series_store[vid] = store_w

    # 2b. Pre-declared 30 NEW GK-112 variants (at desk 1k DV01)
    # Build aligned multi-root table for baskets, unanimous filter, and curve spreads
    common_dates = set(per_root["ZF"]["session_date"])
    for r in ("ZN", "ZB", "UB"):
        common_dates &= set(per_root[r]["session_date"])
    b4_dates = sorted(common_dates)
    b5_dates = sorted(common_dates & set(per_root["ZT"]["session_date"]))

    def build_basket_df(roots_tup: tuple[str, ...], dates_list: list[dt.date]) -> pd.DataFrame:
        base = per_root["ZN"]
        base = base[base["session_date"].isin(dates_list)][
            ["session_date", "t0", "kinds"]
        ].reset_index(drop=True)
        z_cols = []
        for r in roots_tup:
            sub = per_root[r].set_index("session_date").loc[dates_list].reset_index()
            base[f"z1_{r}"] = sub["z1"].to_numpy()
            base[f"fwd3_{r}"] = sub["fwd_d1_h3"].to_numpy() / DURATION[r]
            base[f"fwd30_{r}"] = sub["fwd_d1_h30"].to_numpy() / DURATION[r]
            base[f"cost_res_{r}"] = sub["cost_res_pbps"].to_numpy() / DURATION[r]
            base[f"cost_res15_{r}"] = sub["cost_res15_pbps"].to_numpy() / DURATION[r]
            base[f"half_spr_{r}"] = sub["half_spread_pbps"].to_numpy() / DURATION[r]
            base[f"pass30_pos_{r}"] = sub["pass_atP1_h30_W60_pos"].to_numpy() / DURATION[r]
            base[f"pass30_neg_{r}"] = sub["pass_atP1_h30_W60_neg"].to_numpy() / DURATION[r]
            z_cols.append(f"z1_{r}")
        base["z_bar"] = base[z_cols].mean(axis=1)
        signs = np.sign(base[z_cols].to_numpy())
        base["unanimous"] = (np.abs(signs.sum(axis=1)) == len(roots_tup)) & (signs[:, 0] != 0)
        return base

    b4_df = build_basket_df(BASKET4, b4_dates)
    b5_df = build_basket_df(BASKET5, b5_dates)

    def build_curve_df(long_r: str, short_r: str) -> pd.DataFrame:
        dt_both = sorted(
            set(per_root[long_r]["session_date"]) & set(per_root[short_r]["session_date"])
        )
        a = per_root[long_r].set_index("session_date").loc[dt_both].reset_index()
        b = per_root[short_r].set_index("session_date").loc[dt_both].reset_index()
        out = pd.DataFrame({"session_date": a["session_date"], "t0": a["t0"], "kinds": a["kinds"]})
        out["r1_sp_bp"] = a["r1_pbps"] / DURATION[long_r] - b["r1_pbps"] / DURATION[short_r]
        out["fwd3_sp_bp"] = a["fwd_d1_h3"] / DURATION[long_r] - b["fwd_d1_h3"] / DURATION[short_r]
        out["fwd30_sp_bp"] = (
            a["fwd_d1_h30"] / DURATION[long_r] - b["fwd_d1_h30"] / DURATION[short_r]
        )
        out["cost_res_sp_bp"] = (
            a["cost_res_pbps"] / DURATION[long_r] + b["cost_res_pbps"] / DURATION[short_r]
        )
        out["cost_res15_sp_bp"] = (
            a["cost_res15_pbps"] / DURATION[long_r] + b["cost_res15_pbps"] / DURATION[short_r]
        )
        out["half_spr_sp_bp"] = (
            a["half_spread_pbps"] / DURATION[long_r] + b["half_spread_pbps"] / DURATION[short_r]
        )
        gaps = pd.to_datetime(out["session_date"]).diff().dt.days.fillna(0) > st.GAP_DAYS
        out["segment"] = gaps.cumsum()
        out["sigma_sp"] = out.groupby("segment")["r1_sp_bp"].transform(st.scale)
        fl = (
            0.5
            * (
                a["tick"] / a["p_pre"] / DURATION[long_r]
                + b["tick"] / b["p_pre"] / DURATION[short_r]
            )
            * 1e4
        )
        out["sigma_sp"] = out["sigma_sp"].where(out["sigma_sp"] != 0, fl)
        out["z_sp"] = (out["r1_sp_bp"] / out["sigma_sp"]).clip(-st.CLIP, st.CLIP)
        return out.dropna(subset=["z_sp"]).reset_index(drop=True)

    c2s10s = build_curve_df("ZN", "ZT")
    c5s30s = build_curve_df("UB", "ZF")

    declared_new: list[str] = []

    def add_new(
        vid: str,
        desc: str,
        eval_fn: Callable[[str], tuple[np.ndarray, np.ndarray, np.ndarray, float, dict[str, Any]]],
        legs: list[LegSpec],
        extra_meta: dict[str, Any] | None = None,
    ) -> None:
        declared_new.append(f"{vid}: {desc}")
        rec: dict[str, Any] = {"id": vid, "family": "new_30", "description": desc}
        store_w: dict[str, Any] = {"legs": legs, **(extra_meta or {})}
        for w in ("development", "validation"):
            net, gross, tr, py, aux = eval_fn(w)
            rec[w] = series_stats(net, per_year=py, lag=1, traded_mask=tr)
            if "fill_rate" in aux:
                rec[w]["fill_rate"] = aux["fill_rate"]
            store_w[w] = {"net_bp": net, "gross_bp": gross, "traded": tr, "per_year": py, **aux}
        variants.append(rec)
        series_store[vid] = store_w

    # Block A (12): core continuation across roots & horizons
    block_a = [
        ("ride_ZN_h3_cont", "ZN", 3, "cont"),
        ("ride_ZN_h3_k1", "ZN", 3, "k1"),
        ("ride_ZN_h3_k2", "ZN", 3, "k2"),
        ("ride_ZN_h1_k1", "ZN", 1, "k1"),
        ("ride_ZN_h5_k1", "ZN", 5, "k1"),
        ("ride_ZN_h15_k1", "ZN", 15, "k1"),
        ("ride_ZN_h30_k2", "ZN", 30, "k2"),
        ("ride_ZT_h3_k1", "ZT", 3, "k1"),
        ("ride_ZF_h3_k1", "ZF", 3, "k1"),
        ("ride_ZB_h3_k1", "ZB", 3, "k1"),
        ("ride_UB_h3_k1", "UB", 3, "k1"),
        ("ride_UB_h3_k2", "UB", 3, "k2"),
    ]
    for vid, r, h, form in block_a:

        def _mk_a(
            rt: str = r, hm: int = h, fm: str = form
        ) -> Callable[[str], tuple[np.ndarray, np.ndarray, np.ndarray, float, dict[str, Any]]]:
            def _fn(w: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, float, dict[str, Any]]:
                ew = win_df(per_root[rt], w)
                net, gross, tr = _gk112_eval_single(
                    ew,
                    rt,
                    form=fm,
                    delay=1,
                    h=hm,
                    sign_mult=1.0,
                    cost_bp_rt=cost[rt].round_trip_bp(1.0),
                )
                return (
                    net,
                    gross,
                    tr,
                    _gk112_events_per_year(ew),
                    {"df": ew, "root": rt, "h": hm, "form": fm, "sign_mult": 1.0},
                )

            return _fn

        add_new(
            vid,
            f"Ride {r}, {form}, h={h}m, d=1s",
            _mk_a(),
            [LegSpec(r, 1.0, 2)],
            {"root": r, "form": form, "kind": "single"},
        )

    # Block B (4): cross-curve equal-DV01 baskets
    block_b = [
        ("ride_basket4_h3_k1", b4_df, BASKET4, 3, 1.0),
        ("ride_basket4_h3_k2", b4_df, BASKET4, 3, 2.0),
        ("ride_basket4_h30_k2", b4_df, BASKET4, 30, 2.0),
        ("ride_basket5_all_h3_k1", b5_df, BASKET5, 3, 1.0),
    ]
    for vid, bdf, rtup, h, thr in block_b:
        b_legs = [LegSpec(r, 1.0 / len(rtup), 2) for r in rtup]
        c_port_1k = portfolio_cost_bp(b_legs, cost, 1.0)

        def _mk_b(
            df_in: pd.DataFrame = bdf,
            rts: tuple[str, ...] = rtup,
            hm: int = h,
            k_thr: float = thr,
            c_bp: float = c_port_1k,
        ) -> Callable[[str], tuple[np.ndarray, np.ndarray, np.ndarray, float, dict[str, Any]]]:
            def _fn(w: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, float, dict[str, Any]]:
                ew = win_df(df_in, w)
                z = ew["z_bar"].to_numpy(dtype=float)
                s = np.sign(z) * (np.abs(z) >= k_thr)
                fwd_mat = np.column_stack([ew[f"fwd{hm}_{r}"].to_numpy(float) for r in rts])
                ok = np.all(np.isfinite(fwd_mat), axis=1)
                ew_ok = ew.loc[ok]
                s_ok = s[ok]
                gross = s_ok * fwd_mat[ok].mean(axis=1)
                net = gross - np.abs(s_ok) * c_bp
                c_res = np.column_stack([ew_ok[f"cost_res_{r}"].to_numpy(float) for r in rts]).mean(
                    axis=1
                )
                c_res15 = np.column_stack(
                    [ew_ok[f"cost_res15_{r}"].to_numpy(float) for r in rts]
                ).mean(axis=1)
                h_spr = np.column_stack([ew_ok[f"half_spr_{r}"].to_numpy(float) for r in rts]).mean(
                    axis=1
                )
                return (
                    net,
                    gross,
                    s_ok != 0,
                    _gk112_events_per_year(ew_ok),
                    {
                        "s": s_ok,
                        "cost_res_bp": c_res,
                        "cost_res15_bp": c_res15,
                        "half_spr_bp": h_spr,
                    },
                )

            return _fn

        add_new(
            vid,
            f"Equal-DV01 basket {','.join(rtup)} ride |z_bar|>={thr}, h={h}m",
            _mk_b(),
            b_legs,
            {"kind": "basket", "roots": list(rtup)},
        )

    # Block C (4): curve spread continuation & reversal (DV01-neutral)
    block_c = [
        ("curve_ride_2s10s_h3_k1", c2s10s, "ZN", "ZT", 3, 1.0),
        ("curve_ride_2s10s_h30_k1", c2s10s, "ZN", "ZT", 30, 1.0),
        ("curve_ride_5s30s_h3_k1", c5s30s, "UB", "ZF", 3, 1.0),
        ("curve_fade_2s10s_h30_k1", c2s10s, "ZN", "ZT", 30, -1.0),
    ]
    for vid, cdf, lr, sr, h, sm in block_c:
        c_legs = [LegSpec(lr, 1.0, 2), LegSpec(sr, -1.0, 2)]
        c_sp_1k = portfolio_cost_bp(c_legs, cost, 1.0)

        def _mk_c(
            df_in: pd.DataFrame = cdf,
            hm: int = h,
            sgn_m: float = sm,
            c_bp: float = c_sp_1k,
        ) -> Callable[[str], tuple[np.ndarray, np.ndarray, np.ndarray, float, dict[str, Any]]]:
            def _fn(w: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, float, dict[str, Any]]:
                ew = win_df(df_in, w)
                fcol = f"fwd{hm}_sp_bp"
                ok = ew[fcol].notna().to_numpy()
                ew_ok = ew.loc[ok]
                z = ew_ok["z_sp"].to_numpy(float)
                s = sgn_m * np.sign(z) * (np.abs(z) >= 1.0)
                gross = s * ew_ok[fcol].to_numpy(float)
                net = gross - np.abs(s) * c_bp
                return (
                    net,
                    gross,
                    s != 0,
                    _gk112_events_per_year(ew_ok),
                    {
                        "s": s,
                        "cost_res_bp": ew_ok["cost_res_sp_bp"].to_numpy(float),
                        "cost_res15_bp": ew_ok["cost_res15_sp_bp"].to_numpy(float),
                        "half_spr_bp": ew_ok["half_spr_sp_bp"].to_numpy(float),
                    },
                )

            return _fn

        lbl = "Ride" if sm > 0 else "Fade"
        add_new(
            vid,
            f"{lbl} DV01-neutral {lr}-{sr} curve shock |z|>=1, h={h}m",
            _mk_c(),
            c_legs,
            {"kind": "spread"},
        )

    # Block D (5): known-at-entry event, path & formation filters
    # 21. ride_ZN_h3_k1_tier1
    def _d21(w: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, float, dict[str, Any]]:
        ew = win_df(per_root["ZN"], w)
        ew = ew[ew["kinds"].str.contains("empsit|cpi")].reset_index(drop=True)
        net, gross, tr = _gk112_eval_single(
            ew,
            "ZN",
            form="k1",
            delay=1,
            h=3,
            sign_mult=1.0,
            cost_bp_rt=cost["ZN"].round_trip_bp(1.0),
        )
        return (
            net,
            gross,
            tr,
            _gk112_events_per_year(ew),
            {"df": ew, "root": "ZN", "h": 3, "form": "k1"},
        )

    add_new(
        "ride_ZN_h3_k1_tier1",
        "Ride ZN k=1 h=3m on Tier-1 (empsit/cpi) mornings only",
        _d21,
        [LegSpec("ZN", 1.0, 2)],
        {"kind": "single", "root": "ZN", "form": "k1"},
    )

    # 22. ride_basket4_h3_k1_tier1
    b4_legs = [LegSpec(r, 0.25, 2) for r in BASKET4]
    c_b4_1k = portfolio_cost_bp(b4_legs, cost, 1.0)

    def _d22(w: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, float, dict[str, Any]]:
        ew = win_df(b4_df, w)
        ew = ew[ew["kinds"].str.contains("empsit|cpi")].reset_index(drop=True)
        z = ew["z_bar"].to_numpy(float)
        s = np.sign(z) * (np.abs(z) >= 1.0)
        fm = np.column_stack([ew[f"fwd3_{r}"].to_numpy(float) for r in BASKET4])
        ok = np.all(np.isfinite(fm), axis=1)
        ew_ok = ew.loc[ok]
        s_ok = s[ok]
        gross = s_ok * fm[ok].mean(axis=1)
        net = gross - np.abs(s_ok) * c_b4_1k
        c_res = np.column_stack([ew_ok[f"cost_res_{r}"].to_numpy(float) for r in BASKET4]).mean(
            axis=1
        )
        c_res15 = np.column_stack([ew_ok[f"cost_res15_{r}"].to_numpy(float) for r in BASKET4]).mean(
            axis=1
        )
        h_spr = np.column_stack([ew_ok[f"half_spr_{r}"].to_numpy(float) for r in BASKET4]).mean(
            axis=1
        )
        return (
            net,
            gross,
            s_ok != 0,
            _gk112_events_per_year(ew_ok),
            {
                "s": s_ok,
                "cost_res_bp": c_res,
                "cost_res15_bp": c_res15,
                "half_spr_bp": h_spr,
            },
        )

    add_new(
        "ride_basket4_h3_k1_tier1",
        "Equal-DV01 basket4 ride |z_bar|>=1 h=3m on Tier-1 only",
        _d22,
        b4_legs,
        {"kind": "basket", "roots": list(BASKET4)},
    )

    # 23. ride_ZN_h3_k1_eff06
    def _d23(w: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, float, dict[str, Any]]:
        ew = win_df(per_root["ZN"], w)
        ok = ew["fwd_d1_h3"].notna().to_numpy()
        ew = ew.loc[ok].reset_index(drop=True)
        z = ew["z1"].to_numpy(float)
        s = np.sign(z) * ((np.abs(z) >= 1.0) & (ew["eff1"].to_numpy(float) >= 0.60))
        gross = s * ew["fwd_d1_h3"].to_numpy(float) / DURATION["ZN"]
        net = gross - np.abs(s) * cost["ZN"].round_trip_bp(1.0)
        return net, gross, s != 0, _gk112_events_per_year(ew), {"df": ew, "s": s, "root": "ZN"}

    add_new(
        "ride_ZN_h3_k1_eff06",
        "Ride ZN k=1 h=3m when minute-1 efficiency >= 0.60",
        _d23,
        [LegSpec("ZN", 1.0, 2)],
        {"kind": "filtered_single", "root": "ZN"},
    )

    # 24. ride_ZN_h3_k1_unanimous
    unam_map = dict(zip(b4_df["session_date"], b4_df["unanimous"], strict=True))

    def _d24(w: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, float, dict[str, Any]]:
        ew = win_df(per_root["ZN"], w)
        ok = ew["fwd_d1_h3"].notna().to_numpy()
        ew = ew.loc[ok].reset_index(drop=True)
        un = ew["session_date"].map(lambda d: bool(unam_map.get(d, False))).to_numpy()
        z = ew["z1"].to_numpy(float)
        s = np.sign(z) * ((np.abs(z) >= 1.0) & un)
        gross = s * ew["fwd_d1_h3"].to_numpy(float) / DURATION["ZN"]
        net = gross - np.abs(s) * cost["ZN"].round_trip_bp(1.0)
        return net, gross, s != 0, _gk112_events_per_year(ew), {"df": ew, "s": s, "root": "ZN"}

    add_new(
        "ride_ZN_h3_k1_unanimous",
        "Ride ZN k=1 h=3m when ZF/ZN/ZB/UB all agree in sign",
        _d24,
        [LegSpec("ZN", 1.0, 2)],
        {"kind": "filtered_single", "root": "ZN"},
    )

    # 25. ride_ZN_form30s_h3_k1
    def _d25(w: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, float, dict[str, Any]]:
        ew = win_df(per_root["ZN"], w)
        ok = ew["z30s"].notna() & ew["fwd_30s_d1_h3"].notna()
        ew = ew.loc[ok].reset_index(drop=True)
        z = ew["z30s"].to_numpy(float)
        s = np.sign(z) * (np.abs(z) >= 1.0)
        gross = s * ew["fwd_30s_d1_h3"].to_numpy(float) / DURATION["ZN"]
        net = gross - np.abs(s) * cost["ZN"].round_trip_bp(1.0)
        return net, gross, s != 0, _gk112_events_per_year(ew), {"df": ew, "s": s, "root": "ZN"}

    add_new(
        "ride_ZN_form30s_h3_k1",
        "Ride ZN k=1 with 30s formation (08:30:31 entry), h=3m",
        _d25,
        [LegSpec("ZN", 1.0, 2)],
        {"kind": "filtered_single", "root": "ZN"},
    )

    # Block E (5): causal passive limit-order entry rules on 1s bars
    def _eval_passive_zn(
        w: str, *, col_prefix: str, thr: float, sign_mult: float
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, float, dict[str, Any]]:
        ew = win_df(per_root["ZN"], w)
        z = ew["z1"].to_numpy(float)
        want = sign_mult * np.sign(z) * (np.abs(z) >= thr)
        ret_bp = np.zeros(len(ew), dtype=float)
        filled = np.zeros(len(ew), dtype=bool)
        for i, s_i in enumerate(want):
            if s_i == 0:
                continue
            r_pbps = float(ew[f"{col_prefix}_{'pos' if s_i > 0 else 'neg'}"].iloc[i])
            if math.isfinite(r_pbps):
                ret_bp[i] = s_i * r_pbps / DURATION["ZN"]
                filled[i] = True
        c1k = cost["ZN"].round_trip_bp(1.0)
        net = ret_bp - filled.astype(float) * c1k
        n_want = int((want != 0).sum())
        fr = float(filled.sum() / n_want) if n_want > 0 else math.nan
        return (
            net,
            ret_bp,
            filled,
            _gk112_events_per_year(ew),
            {"df": ew, "s": filled.astype(float), "root": "ZN", "fill_rate": fr},
        )

    add_new(
        "passive_ride_ZN_h3_k1_W30",
        "Passive limit at P_1 (cancel 30s), ride ZN k=1 h=3m",
        lambda w: _eval_passive_zn(w, col_prefix="pass_atP1_h3_W30", thr=1.0, sign_mult=1.0),
        [LegSpec("ZN", 1.0, 2)],
        {"kind": "filtered_single", "root": "ZN"},
    )
    add_new(
        "passive_ride_ZN_h30_k2_W60",
        "Passive limit 1 tick better than P_1 (cancel 60s), ride ZN k=2 h=30m",
        lambda w: _eval_passive_zn(w, col_prefix="pass_1t_h30_W60", thr=2.0, sign_mult=1.0),
        [LegSpec("ZN", 1.0, 2)],
        {"kind": "filtered_single", "root": "ZN"},
    )
    add_new(
        "passive_chase_ride_ZN_h3_k1_W15",
        "Passive limit at P_1 for 15s else chase at 08:31:16, ride ZN k=1 h=3m",
        lambda w: _eval_passive_zn(w, col_prefix="passchase_atP1_h3_W15", thr=1.0, sign_mult=1.0),
        [LegSpec("ZN", 1.0, 2)],
        {"kind": "filtered_single", "root": "ZN"},
    )
    add_new(
        "passive_fade_ZN_h30_k2_W60",
        "Passive limit 1 tick better than P_1 (cancel 60s), FADE ZN k=2 h=30m",
        lambda w: _eval_passive_zn(w, col_prefix="pass_1t_h30_W60", thr=2.0, sign_mult=-1.0),
        [LegSpec("ZN", 1.0, 2)],
        {"kind": "filtered_single", "root": "ZN"},
    )

    def _e30(w: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, float, dict[str, Any]]:
        ew = win_df(b4_df, w)
        z = ew["z_bar"].to_numpy(float)
        want = np.sign(z) * (np.abs(z) >= 2.0)
        gross = np.zeros(len(ew), dtype=float)
        net = np.zeros(len(ew), dtype=float)
        c_res = np.zeros(len(ew), dtype=float)
        c_res15 = np.zeros(len(ew), dtype=float)
        h_spr = np.zeros(len(ew), dtype=float)
        any_fill = np.zeros(len(ew), dtype=bool)
        n_leg_want, n_leg_fill = 0, 0
        for i, s_i in enumerate(want):
            if s_i == 0:
                continue
            sfx = "pos" if s_i > 0 else "neg"
            for r in BASKET4:
                n_leg_want += 1
                val = float(ew[f"pass30_{sfx}_{r}"].iloc[i])
                if math.isfinite(val):
                    n_leg_fill += 1
                    any_fill[i] = True
                    gross[i] += 0.25 * s_i * val
                    net[i] += 0.25 * (s_i * val - cost[r].round_trip_bp(0.25))
                    c_res[i] += 0.25 * float(ew[f"cost_res_{r}"].iloc[i])
                    c_res15[i] += 0.25 * float(ew[f"cost_res15_{r}"].iloc[i])
                    h_spr[i] += 0.25 * float(ew[f"half_spr_{r}"].iloc[i])
        fr = float(n_leg_fill / n_leg_want) if n_leg_want > 0 else math.nan
        return (
            net,
            gross,
            any_fill,
            _gk112_events_per_year(ew),
            {
                "s": any_fill.astype(float),
                "fill_rate": fr,
                "cost_res_bp": c_res,
                "cost_res15_bp": c_res15,
                "half_spr_bp": h_spr,
            },
        )

    add_new(
        "passive_ride_basket4_h30_k2_W60",
        "Passive limit at P_1 (cancel 60s) per leg, basket4 ride |z_bar|>=2 h=30m",
        _e30,
        b4_legs,
        {"kind": "basket", "roots": list(BASKET4)},
    )

    assert len(declared_new) == 30, f"expected 30 new GK-112 variants, got {len(declared_new)}"
    mt = apply_multiple_testing(variants)

    # Select best on development ONLY (n_trades_dev >= 25)
    elig = [
        v
        for v in variants
        if int(v["development"].get("n_trades", 0)) >= MIN_DEV_TRADES_SELECT
        and math.isfinite(float(v["development"].get("nw_t", math.nan)))
    ]
    best_t = max(elig, key=lambda v: float(v["development"]["nw_t"]))

    # Compute sizing for every eligible positive-dev variant to find best by annual USD P&L too
    def size_gk_variant(vid: str, tob_map: dict[str, float] | None) -> dict[str, Any]:
        meta = series_store[vid]
        dev_d, val_d = meta["development"], meta["validation"]
        if meta.get("form") == "cont" and meta.get("kind") == "single":
            r = str(meta["root"])
            ew_d, ew_v = dev_d["df"], val_d["df"]
            fcol = f"fwd_d1_h{dev_d['h']}"
            return optimize_continuous_size(
                ew_d["z1"].to_numpy(float),
                ew_d[fcol].to_numpy(float) / DURATION[r],
                r,
                cost,
                per_year=dev_d["per_year"],
                tob_caps=tob_map,
                val_signal=ew_v["z1"].to_numpy(float),
                val_fwd_bp=ew_v[fcol].to_numpy(float) / DURATION[r],
                val_per_year=val_d["per_year"],
            )
        # Binary / basket / spread: optimize on traded events (per-trade USD * trades/yr)
        tr_d, tr_v = dev_d["traded"], val_d["traded"]
        g_d_tr = dev_d["gross_bp"][tr_d]
        g_v_tr = val_d["gross_bp"][tr_v]
        tpy_d = dev_d["per_year"] * float(tr_d.mean()) if len(tr_d) else 0.0
        tpy_v = val_d["per_year"] * float(tr_v.mean()) if len(tr_v) else 0.0
        return optimize_portfolio_size(
            g_d_tr,
            meta["legs"],
            cost,
            per_year=tpy_d,
            tob_caps=tob_map,
            val_gross_bp=g_v_tr,
            val_per_year=tpy_v,
        )

    best_usd_v = best_t
    best_usd_val = -math.inf
    for v in elig:
        if float(v["development"].get("mean_net_bp", -1.0)) <= 0:
            continue
        sz = size_gk_variant(str(v["id"]), tob_t1)
        ann = float(sz.get("expected_usd_per_year_dev", 0.0))
        if ann > best_usd_val:
            best_usd_val = ann
            best_usd_v = v

    # Execution realism stress tests on best_t and best_usd_v
    def exec_stress_gk(vid: str) -> dict[str, Any]:
        meta = series_store[vid]
        legs: list[LegSpec] = meta["legs"]
        out_s: dict[str, Any] = {}
        sz_depth = size_gk_variant(vid, tob_t1)
        k_use = float(sz_depth.get("order_dv01_k", sz_depth.get("mean_traded_order_dv01_k", 1.0)))
        k_use = max(k_use, 1.0)
        for w in ("development", "validation"):
            wd = meta[w]
            g = wd["gross_bp"]
            tr = wd["traded"]
            py = wd["per_year"]
            # Cost scaling magnitude per event
            if meta.get("form") == "cont" and meta.get("kind") == "single":
                mag = np.abs(wd["df"]["z1"].to_numpy(float))
                r = str(meta["root"])
                c_res = wd["df"]["cost_res_pbps"].to_numpy(float) / DURATION[r]
                c_res15 = wd["df"]["cost_res15_pbps"].to_numpy(float) / DURATION[r]
                h_spr = wd["df"]["half_spread_pbps"].to_numpy(float) / DURATION[r]
            else:
                mag = tr.astype(float)
                if "cost_res_bp" in wd:
                    c_res, c_res15, h_spr = (
                        wd["cost_res_bp"],
                        wd["cost_res15_bp"],
                        wd["half_spr_bp"],
                    )
                else:
                    r = str(meta["root"])
                    dfw = wd["df"]
                    c_res = dfw["cost_res_pbps"].to_numpy(float) / DURATION[r]
                    c_res15 = dfw["cost_res15_pbps"].to_numpy(float) / DURATION[r]
                    h_spr = dfw["half_spread_pbps"].to_numpy(float) / DURATION[r]
            c_desk_1k = portfolio_cost_bp(legs, cost, 1.0)
            c_desk_k = portfolio_cost_bp(legs, cost, k_use)
            # Mixed: aggressive entry (half-spread + half fee) + calm desk exit (1 order)
            c_mixed = h_spr + 0.5 * c_desk_k
            out_s[w] = {
                "desk_1k": series_stats(g - mag * c_desk_1k, per_year=py, lag=1, traded_mask=tr),
                "desk_at_depth_size": series_stats(
                    g - mag * c_desk_k, per_year=py, lag=1, traded_mask=tr
                ),
                "mixed_aggr_entry_desk_exit": series_stats(
                    g - mag * c_mixed, per_year=py, lag=1, traded_mask=tr
                ),
                "crossing_1tick_rt": series_stats(
                    g - mag * c_res, per_year=py, lag=1, traded_mask=tr
                ),
                "crossing_1_5tick_rt": series_stats(
                    g - mag * c_res15, per_year=py, lag=1, traded_mask=tr
                ),
            }
        return out_s

    # Causality check: corrupt future bars after 08:31:00 -> z1, eff1, z_sp unchanged;
    # corrupt bars after 08:31:31 -> passive W=30s fill price unchanged.
    d_chk = days["session_date"].iloc[len(days) // 3]
    t0_c = st.ny(d_chk, 8, 30)
    t_dec_c = t0_c + pd.Timedelta(minutes=1)
    win_c = pd.DataFrame(
        {
            "key": [0],
            "start": [t0_c - pd.Timedelta(minutes=5)],
            "end": [t_dec_c + pd.Timedelta(minutes=32)],
        }
    )
    b_c = gk112.bars_1s_windows("ZN", win_c)
    b_bad = b_c.copy()
    b_bad.loc[b_bad["ts"] >= t_dec_c, ["open", "high", "low", "close"]] *= 1.5
    ok_sig = st.event_prices(b_c, t0_c) == st.event_prices(b_bad, t0_c)
    t_in_c = t_dec_c + pd.Timedelta(seconds=1)
    pr_c = st.event_prices(b_c, t0_c)
    pi1, _, fl1, _ = _gk112_passive_fill(
        b_c,
        t_in_c,
        t_in_c + pd.Timedelta(minutes=3),
        direction=1.0,
        limit_px=pr_c.p_first,
        patience_s=30,
        chase=False,
    )
    b_bad2 = b_c.copy()
    b_bad2.loc[
        b_bad2["ts"] >= t_in_c + pd.Timedelta(seconds=30), ["open", "high", "low", "close"]
    ] *= 1.5
    pi2, _, fl2, _ = _gk112_passive_fill(
        b_bad2,
        t_in_c,
        t_in_c + pd.Timedelta(minutes=3),
        direction=1.0,
        limit_px=pr_c.p_first,
        patience_s=30,
        chase=False,
    )
    ok_pass = (fl1 == fl2) and ((math.isnan(pi1) and math.isnan(pi2)) or pi1 == pi2)

    # Top 10 new variants on dev for compact inspection
    top10_dev = sorted(elig, key=lambda v: float(v["development"]["nw_t"]), reverse=True)[:10]
    best_id = str(best_t["id"])
    best_usd_id = str(best_usd_v["id"])

    # Subperiod stability on best_t (dev 2010-2014 vs 2015-2019; val 2020-2021 vs 2022-2023)
    best_subperiods: dict[str, Any] = {}
    for w_lbl, split_yr in (("development", 2014), ("validation", 2021)):
        ew_b = win_df(b4_df, w_lbl)
        yrs_b = pd.to_datetime(ew_b["session_date"]).dt.year
        m_early = (yrs_b <= split_yr).to_numpy()
        wd_b = series_store[best_id][w_lbl]
        if len(m_early) == len(wd_b["net_bp"]):
            best_subperiods[f"{w_lbl}_le_{split_yr}"] = series_stats(
                wd_b["net_bp"][m_early],
                per_year=wd_b["per_year"],
                lag=1,
                traded_mask=wd_b["traded"][m_early],
            )
            best_subperiods[f"{w_lbl}_gt_{split_yr}"] = series_stats(
                wd_b["net_bp"][~m_early],
                per_year=wd_b["per_year"],
                lag=1,
                traded_mask=wd_b["traded"][~m_early],
            )

    return {
        "signal": "GK-112",
        "primary_desk_cost": primary_out,
        "n_prereg_variants": 216,
        "n_new_variants": len(declared_new),
        "n_total_variants": len(variants),
        "declared_new_variants": declared_new,
        "multiple_testing": mt,
        "top10_development": top10_dev,
        "variants_all": variants,
        "best_by_t": {
            "variant": best_t,
            "subperiods_desk_1k": best_subperiods,
            "sizing_fitted_cap": size_gk_variant(best_id, None),
            "sizing_depth_cap_tier1_25pct": size_gk_variant(best_id, tob_t1),
            "sizing_depth_cap_allrel_25pct": size_gk_variant(best_id, tob_all),
            "execution_realism": exec_stress_gk(best_id),
        },
        "best_by_annual_usd": {
            "variant": best_usd_v,
            "sizing_fitted_cap": size_gk_variant(best_usd_id, None),
            "sizing_depth_cap_tier1_25pct": size_gk_variant(best_usd_id, tob_t1),
            "execution_realism": exec_stress_gk(best_usd_id),
        },
        "verdict": {
            "fade_makes_money_at_desk_cost": "no",
            "ride_makes_money_at_desk_cost": "no",
            "summary": (
                "Fade is dead even at desk cost and with passive overshoot entry. Ride (GK-112C) "
                "reaches dev t=2.33 on ride_basket4_h30_k2 at normal-hour desk 1k, but fails "
                "multiple testing (0/246 Holm, DSR=0.122), decays on validation (t=0.53) and "
                "post-2015, suffers severe passive-entry adverse selection on 1s bars, and is "
                "depth-capped to ~$19k-$32k/yr at Tier-1 post-release TOB."
            ),
            "confirmation_required": (
                "Do not deploy standalone or spend the untouched 2024-01..2025-07 holdout (Claude "
                "only) on current designs; revisit only with consensus-surprise data or MBO queue "
                "models, or use |z_bar|>=2 strictly as a 30m adverse-selection avoidance gate."
            ),
        },
        "causal_checks": {
            "signal_invariant": bool(ok_sig),
            "passive_fill_invariant": bool(ok_pass),
        },
    }


# --------------------------------------------------------------------------- SIGNAL 2: AUC-1


def _auc1_passive_leg(
    ts: np.ndarray,
    op: np.ndarray,
    hi: np.ndarray,
    lo: np.ndarray,
    cl: np.ndarray,
    *,
    t_in_ns: int,
    t_out_ns: int,
    direction: float,
    tick: float,
    patience_s: int,
    improve_ticks: int,
    chase: bool,
) -> tuple[float, float, bool]:
    """Causal passive limit fill for one auction leg on 1s bar arrays."""
    i0 = int(np.searchsorted(ts, t_in_ns, side="left"))
    if i0 >= len(ts) or ts[i0] >= t_out_ns:
        return math.nan, math.nan, False
    p_ref = float(op[i0])
    lim = p_ref - direction * improve_ticks * tick
    t_lim_end = min(t_in_ns + patience_s * 1_000_000_000, t_out_ns)
    i_end = int(np.searchsorted(ts, t_lim_end, side="left"))
    i_out = int(np.searchsorted(ts, t_out_ns, side="left")) - 1
    if i_out < i0:
        return math.nan, math.nan, False
    p_out = float(cl[i_out])
    hits = np.where(lo[i0:i_end] < lim)[0] if direction > 0 else np.where(hi[i0:i_end] > lim)[0]
    if len(hits) > 0:
        return lim, p_out, True
    if not chase:
        return math.nan, math.nan, False
    if i_end < len(ts) and ts[i_end] < t_out_ns:
        return float(op[i_end]), p_out, True
    return math.nan, math.nan, False


def _auc1_build_extended_legs(
    st: ModuleType, days: pd.DataFrame, root: str, ticks: pd.DataFrame
) -> pd.DataFrame:
    """Single-pass 1s bar leg extraction covering ALL_LEGS + post(5,50) + passive limit legs."""
    post_5_50 = st.Leg(5, 55)
    extra_legs = [*st.ALL_LEGS, post_5_50]
    lo_m = min(g.entry_min for g in extra_legs)
    hi_m = max(g.exit_min for g in extra_legs)
    win = pd.DataFrame(
        {
            "key": days["id"].to_numpy(),
            "start": days["close_utc"] + pd.Timedelta(minutes=lo_m),
            "end": days["close_utc"] + pd.Timedelta(minutes=hi_m),
        }
    )
    bars = auc1.bars_1s_windows(root, win)
    by = dict(tuple(bars.groupby("key", sort=False)))
    out = []
    for _, d in days.iterrows():
        b = by.get(d["id"])
        if b is None or b.empty:
            continue
        cns = pd.Timestamp(d["close_utc"]).value
        sym, iid = str(b["symbol"].iloc[0]), int(b["instrument_id"].iloc[0])
        if (b["instrument_id"] != b["instrument_id"].iloc[0]).any():
            continue
        day = pd.Timestamp(d["close_utc"]).tz_convert(NY).date()
        tick = st.tick_on(ticks, root, iid, sym, day)
        row: dict[str, Any] = {"id": d["id"], "root": root, "symbol": sym, "tick": tick}
        ts = st.ts_ns(b)
        op = b["open"].to_numpy(float)
        hi = b["high"].to_numpy(float)
        lo = b["low"].to_numpy(float)
        cl = b["close"].to_numpy(float)
        for g in extra_legs:
            p_in, p_out = st.leg_prices_arr(ts, op, cl, cns, g)
            tag = f"{g.entry_min}_{g.exit_min}"
            ok = p_in > 0 and p_out > 0
            row[f"r_{tag}"] = 1e4 * (p_out - p_in) / p_in if ok else math.nan
            row[f"c_{tag}"] = st.cost_pbps(root, p_in, tick) if ok else math.nan
            row[f"c15_{tag}"] = st.cost_pbps(root, p_in, tick, 1.5) if ok else math.nan
            row[f"hs_{tag}"] = (
                (1e4 * 0.5 * tick / p_in + 1e4 * 0.5 * FEES_USD_RT / (p_in / 100.0 * FACE[root]))
                if ok
                else math.nan
            )
        # Passive legs: pre (-180 -> -1, direction=-1), post (5 -> 55, direction=+1)
        pre_a, pre_b = cns - 180 * 60_000_000_000, cns - 1 * 60_000_000_000
        pst_a, pst_b = cns + 5 * 60_000_000_000, cns + 55 * 60_000_000_000
        # 1-tick improved limit, 5m patience, cancel
        pi, po, fl = _auc1_passive_leg(
            ts,
            op,
            hi,
            lo,
            cl,
            t_in_ns=pre_a,
            t_out_ns=pre_b,
            direction=-1.0,
            tick=tick,
            patience_s=300,
            improve_ticks=1,
            chase=False,
        )
        row["r_pass_pre180_1t_W300"] = 1e4 * (po - pi) / pi if fl else math.nan
        pi, po, fl = _auc1_passive_leg(
            ts,
            op,
            hi,
            lo,
            cl,
            t_in_ns=pst_a,
            t_out_ns=pst_b,
            direction=1.0,
            tick=tick,
            patience_s=300,
            improve_ticks=1,
            chase=False,
        )
        row["r_pass_post5_55_1t_W300"] = 1e4 * (po - pi) / pi if fl else math.nan
        # At-touch passive 3m patience, else chase
        pi, po, fl = _auc1_passive_leg(
            ts,
            op,
            hi,
            lo,
            cl,
            t_in_ns=pre_a,
            t_out_ns=pre_b,
            direction=-1.0,
            tick=tick,
            patience_s=180,
            improve_ticks=0,
            chase=True,
        )
        row["r_passchase_pre180_W180"] = 1e4 * (po - pi) / pi if fl else math.nan
        pi, po, fl = _auc1_passive_leg(
            ts,
            op,
            hi,
            lo,
            cl,
            t_in_ns=pst_a,
            t_out_ns=pst_b,
            direction=1.0,
            tick=tick,
            patience_s=180,
            improve_ticks=0,
            chase=True,
        )
        row["r_passchase_post5_55_W180"] = 1e4 * (po - pi) / pi if fl else math.nan
        # Post-only at-touch 2m patience, cancel
        pi, po, fl = _auc1_passive_leg(
            ts,
            op,
            hi,
            lo,
            cl,
            t_in_ns=pst_a,
            t_out_ns=pst_b,
            direction=1.0,
            tick=tick,
            patience_s=120,
            improve_ticks=0,
            chase=False,
        )
        row["r_pass_post5_55_W120"] = 1e4 * (po - pi) / pi if fl else math.nan
        out.append(row)
    return pd.DataFrame(out)


def _us_last3_bdays_set(start: str, end: str) -> set[dt.date]:
    """Causal calendar set of the last 3 US federal business days of every calendar month."""
    cal = USFederalHolidayCalendar()
    hols = set(cal.holidays(start=start, end=end).date)
    all_days = [d.date() for d in pd.date_range(start, end, freq="B") if d.date() not in hols]
    by_m: dict[tuple[int, int], list[dt.date]] = {}
    for d in all_days:
        by_m.setdefault((d.year, d.month), []).append(d)
    return {d for ds in by_m.values() for d in ds[-3:]}


def run_auc1(  # noqa: PLR0912, PLR0915
    cost: dict[str, dc.DeskCost],
    tob: dict[str, dict[str, dict[str, float]]],
) -> dict[str, Any]:
    """Execute full DESK-1 review for AUC-1 (literal original tenor)."""
    st = import_study("AUC-1", "claude")
    ev = st.events()
    ticks = st.tick_table()
    days = pd.DataFrame({"id": ev["key"], "close_utc": ev["close_utc"]})
    legs = {r: _auc1_build_extended_legs(st, days, r, ticks) for r in ROOTS}
    tob_calm = {r: tob["calm_850_905"][r]["cap_25pct_dv01_k"] for r in ROOTS}
    tob_event = {r: tob["all_release_831_832"][r]["cap_25pct_dv01_k"] for r in ROOTS}
    eom3_dates = _us_last3_bdays_set("2010-01-01", "2025-12-31")

    def desk_net_series(df: pd.DataFrame, k_dv01: float, orders: int) -> pd.Series:
        c = df["map_root"].map(
            lambda r: orders * cost[r].order_cost_bp(min(k_dv01, cost[r].dv01_max_k))
        )
        return df["gross_bp"] - c

    # 1. Primary re-pricing at 1k and 10k DV01 (UB capped at fitted range for 10k)
    prim = st.assemble(ev, legs, st.PRIMARY_MAP)
    prim_py = {w: st.per_year(prim[prim["window"] == w]) for w in ("development", "validation")}
    primary_out: dict[str, Any] = {"auctions_per_year": prim_py}
    for sz_lbl, k_sz in (("desk_1k", 1.0), ("desk_10k", 10.0), ("research_cost", -1.0)):
        w_res: dict[str, Any] = {}
        for w in ("development", "validation"):
            sub = prim[prim["window"] == w]
            net = sub["net_bp"] if k_sz < 0 else desk_net_series(sub, k_sz, 4)
            w_res[w] = series_stats(net, per_year=prim_py[w])
        primary_out[sz_lbl] = w_res

    # 2a. Pre-registered 224 grid cells + 4 conditioners (H-C1..H-C4) = 228 at desk 1k
    variants: list[dict[str, Any]] = []
    store: dict[str, dict[str, Any]] = {}

    for tenor, root in st.SECONDARY_MAPS:
        for kind in ("pre", "post", "both"):
            for n_min in st.LENGTHS:
                starts = (None,) if kind == "pre" else st.FAMILY_STARTS
                for s_min in starts:
                    pre = st.pre_leg(n_min) if kind in ("pre", "both") else None
                    post = st.post_leg(s_min, n_min) if s_min is not None else None
                    x = st.assemble(ev, legs, {tenor: root}, pre=pre, post=post)
                    if (x["window"] == "development").sum() < 20:
                        continue
                    orders = 4 if kind == "both" else 2
                    vid = f"prereg_{tenor}y_{root}_{kind}_L{n_min}_S{s_min or 0}"
                    rec: dict[str, Any] = {
                        "id": vid,
                        "family": "prereg_grid",
                        "tenor": tenor,
                        "root": root,
                        "leg": kind,
                        "length_min": n_min,
                        "post_start_min": s_min,
                    }
                    net_all = desk_net_series(x, 1.0, orders)
                    for w in ("development", "validation"):
                        sub = x[x["window"] == w]
                        py = st.per_year(sub) if len(sub) > 1 else 0.0
                        rec[w] = series_stats(net_all.loc[sub.index], per_year=py)
                    variants.append(rec)
                    store[vid] = {
                        "kind": "single_root",
                        "df": x,
                        "orders": orders,
                        "root": root,
                        "pre": pre,
                        "post": post,
                    }

    # 4 pre-registered conditioners (H-C1..H-C4) on Primary P at desk 1k
    hist = auc1.auctions()
    hist = hist[(hist["kind"] == "nominal") & (hist["offering_amt"] >= 1e9)].copy()
    hist["auction_date"] = pd.to_datetime(hist["auction_date"]).dt.date
    hist = hist.sort_values(["auction_date", "close_et"])
    hist["share_dealer"] = hist["primary_dealer_accepted"] / (
        hist["total_accepted"] - hist["soma_accepted"].fillna(0)
    )
    g_sd = hist.groupby("tenor_years")["share_dealer"]
    hist["trail6_share"] = g_sd.transform(lambda s: s.shift(1).rolling(6, min_periods=6).mean())
    hist["hc1_ok"] = hist.groupby("tenor_years")["trail6_share"].transform(
        lambda s: s > s.shift(1).expanding(min_periods=6).median()
    )
    hist["prev6_share_med"] = g_sd.transform(
        lambda s: s.shift(1).rolling(6, min_periods=6).median()
    )
    hist["prev6_size"] = hist.groupby("tenor_years")["offering_amt"].transform(
        lambda s: s.shift(1).rolling(6, min_periods=6).mean()
    )
    hc_cols = hist[["auction_date", "tenor_years", "hc1_ok", "prev6_share_med", "prev6_size"]]
    allp = prim.sort_values("auction_date").merge(hc_cols, on=["auction_date", "tenor_years"])
    allp["prev12_conc_med"] = allp.groupby("tenor_years")["pre_leg_bp"].transform(
        lambda s: s.shift(1).rolling(12, min_periods=12).median()
    )
    post_only_p = allp.copy()
    post_only_p["gross_bp"] = post_only_p["post_leg_bp"]
    post_only_p["cost_bp"] = post_only_p["c_5_185"] / post_only_p["map_root"].map(DURATION)
    post_only_p["net_bp"] = post_only_p["gross_bp"] - post_only_p["cost_bp"]

    cond_specs = [
        ("prereg_HC1_dealer_share_high", allp[allp["hc1_ok"] == True], 4),  # noqa: E712
        (
            "prereg_HC2_post_big_concession",
            post_only_p[post_only_p["pre_leg_bp"] > post_only_p["prev12_conc_med"]],
            2,
        ),
        (
            "prereg_HC3_post_dealer_share_high",
            post_only_p[post_only_p["share_dealer"] > post_only_p["prev6_share_med"]],
            2,
        ),
        ("prereg_HC4_offering_size_high", allp[allp["offering_amt"] > allp["prev6_size"]], 4),
    ]
    for vid, cdf, orders in cond_specs:
        rec = {"id": vid, "family": "prereg_conditioner"}
        net_c = desk_net_series(cdf, 1.0, orders)
        for w in ("development", "validation"):
            sub = cdf[cdf["window"] == w]
            py = st.per_year(sub) if len(sub) > 1 else 0.0
            rec[w] = series_stats(net_c.loc[sub.index], per_year=py)
        variants.append(rec)
        store[vid] = {"kind": "pooled", "df": cdf, "orders": orders}

    # 2b. Pre-declared 30 NEW AUC-1 variants
    declared_new: list[str] = []
    post_5_50 = st.Leg(5, 55)
    post_2_32 = st.post_leg(2, 30)
    map_p_ex7 = {5: "ZF", 10: "ZN", 20: "ZB", 30: "UB"}
    map_all = {2: "ZT", 3: "ZT", 5: "ZF", 7: "ZN", 10: "ZN", 20: "ZB", 30: "UB"}
    map_all_ex7 = {2: "ZT", 3: "ZT", 5: "ZF", 10: "ZN", 20: "ZB", 30: "UB"}
    map_front = {2: "ZT", 3: "ZT", 5: "ZF"}
    map_ub = {5: "UB", 10: "UB", 20: "UB", 30: "UB"}

    def assemble_pool(
        amap: dict[int, str],
        *,
        pre: Any = st.PRIMARY_PRE,
        post: Any = st.PRIMARY_POST,
        ex_minutes: bool = False,
        ex_eom: bool = False,
        reopen_filter: bool | None = None,
    ) -> pd.DataFrame:
        x = st.assemble(ev, legs, amap, pre=pre, post=post)
        if ex_minutes:
            x = x[~x["minutes_day"]]
        if ex_eom:
            x = x[~x["auction_date"].isin(eom3_dates)]
        if reopen_filter is not None:
            x = x[x["reopening"].astype(bool) == reopen_filter]
        return x.reset_index(drop=True)

    def add_auc_pool(
        vid: str,
        desc: str,
        x: pd.DataFrame,
        orders: int,
        *,
        kind: str = "pooled",
        legs_meta: list[LegSpec] | None = None,
    ) -> None:
        declared_new.append(f"{vid}: {desc}")
        rec: dict[str, Any] = {"id": vid, "family": "new_30", "description": desc}
        net_all = desk_net_series(x, 1.0, orders) if "desk_net_bp" not in x else x["desk_net_bp"]
        for w in ("development", "validation"):
            sub = x[x["window"] == w]
            py = st.per_year(sub) if len(sub) > 1 else 0.0
            rec[w] = series_stats(net_all.loc[sub.index], per_year=py)
            if "filled" in sub:
                rec[w]["fill_rate"] = float(sub["filled"].mean()) if len(sub) else math.nan
        variants.append(rec)
        store[vid] = {"kind": kind, "df": x, "orders": orders, "legs": legs_meta}

    # Block A (10): pooled multi-tenor & closest-contract
    add_auc_pool(
        "pool_P_ex7y_both_180_5_180",
        "5/10/20/30y mapped (ex 7y), 180m/180m",
        assemble_pool(map_p_ex7),
        4,
    )
    add_auc_pool(
        "pool_P_ex7y_exmin_both_180_5_180",
        "5/10/20/30y (ex 7y, ex minutes), 180m/180m",
        assemble_pool(map_p_ex7, ex_minutes=True),
        4,
    )
    add_auc_pool(
        "pool_all_incl_2y3y_both_180_5_180",
        "All 2-30y mapped, 180m/180m",
        assemble_pool(map_all),
        4,
    )
    add_auc_pool(
        "pool_all_ex7y_both_180_5_180",
        "2/3/5/10/20/30y mapped (ex 7y), 180m/180m",
        assemble_pool(map_all_ex7),
        4,
    )
    add_auc_pool(
        "pool_all_ex7y_fast_180_5_50",
        "2/3/5/10/20/30y (ex 7y), pre 180m + post 13:05-13:55",
        assemble_pool(map_all_ex7, pre=st.pre_leg(180), post=post_5_50),
        4,
    )
    add_auc_pool(
        "pool_all_ex7y_fast_60_5_50",
        "2/3/5/10/20/30y (ex 7y), pre 60m + post 13:05-13:55",
        assemble_pool(map_all_ex7, pre=st.pre_leg(60), post=post_5_50),
        4,
    )
    add_auc_pool(
        "pool_front_2_3_5_both_60_5_60",
        "2/3/5y on ZT/ZF, pre 60m + post 60m",
        assemble_pool(map_front, pre=st.pre_leg(60), post=st.post_leg(5, 60)),
        4,
    )
    add_auc_pool(
        "pool_front_2_3_5_both_180_5_50",
        "2/3/5y on ZT/ZF, pre 180m + post 13:05-13:55",
        assemble_pool(map_front, pre=st.pre_leg(180), post=post_5_50),
        4,
    )
    # 9. closest contract (10y -> ZN pre-2016, TN from 2016-01-12)
    zn10_pre = st.assemble(ev, legs, {10: "ZN"}, pre=st.pre_leg(180), post=post_5_50)
    zn10_pre = zn10_pre[zn10_pre["auction_date"] < st.TN_FROM]
    c_parts = [
        st.assemble(ev, legs, {5: "ZF", 20: "ZB", 30: "UB"}, pre=st.pre_leg(180), post=post_5_50),
        zn10_pre,
        st.assemble(ev, legs, {10: "TN"}, pre=st.pre_leg(180), post=post_5_50),
    ]
    closest_df = pd.concat(c_parts, ignore_index=True).sort_values(
        "auction_date", ignore_index=True
    )
    add_auc_pool(
        "pool_closest_5_10_20_30_fast",
        "Closest contract 5/10(TN>=2016)/20/30y, pre 180m + post 13:05-13:55",
        closest_df,
        4,
    )
    add_auc_pool(
        "pool_ub_5_10_20_30_fast",
        "5/10/20/30y on UB (literal tenor), pre 180m + post 13:05-13:55",
        assemble_pool(map_ub, pre=st.pre_leg(180), post=post_5_50),
        4,
        kind="single_root",
        legs_meta=[LegSpec("UB", 1.0, 4)],
    )

    # Block B (6): single-leg pooled (2 orders per auction)
    add_auc_pool(
        "pool_all_ex7y_pre180",
        "2/3/5/10/20/30y (ex 7y), pre-only 180m",
        assemble_pool(map_all_ex7, pre=st.pre_leg(180), post=None),
        2,
    )
    add_auc_pool(
        "pool_all_ex7y_pre120",
        "2/3/5/10/20/30y (ex 7y), pre-only 120m",
        assemble_pool(map_all_ex7, pre=st.pre_leg(120), post=None),
        2,
    )
    add_auc_pool(
        "pool_all_ex7y_pre60",
        "2/3/5/10/20/30y (ex 7y), pre-only 60m",
        assemble_pool(map_all_ex7, pre=st.pre_leg(60), post=None),
        2,
    )
    add_auc_pool(
        "pool_front_2_3_5_pre180",
        "2/3/5y on ZT/ZF, pre-only 180m",
        assemble_pool(map_front, pre=st.pre_leg(180), post=None),
        2,
    )
    add_auc_pool(
        "pool_all_ex7y_post2_30",
        "2/3/5/10/20/30y (ex 7y), post-only 13:02-13:32",
        assemble_pool(map_all_ex7, pre=None, post=post_2_32),
        2,
    )
    add_auc_pool(
        "pool_all_ex7y_post5_50",
        "2/3/5/10/20/30y (ex 7y), post-only 13:05-13:55",
        assemble_pool(map_all_ex7, pre=None, post=post_5_50),
        2,
    )

    # Block C (6): DV01-neutral auction-sector vs opposite-wing RV spreads
    def assemble_rv(pairs: list[tuple[int, str, str]], *, pre: Any, post: Any) -> pd.DataFrame:
        parts = []
        orders = (2 if pre is not None else 0) + (2 if post is not None else 0)
        for ten, r_auc, r_wing in pairs:
            xa = st.assemble(ev, legs, {ten: r_auc}, pre=pre, post=post)
            xw = st.assemble(ev, legs, {ten: r_wing}, pre=pre, post=post)
            m = xa.merge(xw[["key", "gross_bp", "cost_bp"]], on="key", suffixes=("_auc", "_wing"))
            m["gross_bp"] = m["gross_bp_auc"] - m["gross_bp_wing"]
            m["cost_bp"] = m["cost_bp_auc"] + m["cost_bp_wing"]
            m["net_bp"] = m["gross_bp"] - m["cost_bp"]
            c_desk = orders * (cost[r_auc].order_cost_bp(1.0) + cost[r_wing].order_cost_bp(1.0))
            m["desk_net_bp"] = m["gross_bp"] - c_desk
            m["map_root"] = f"{r_auc}-{r_wing}"
            m["r_auc"] = r_auc
            m["r_wing"] = r_wing
            parts.append(m)
        return pd.concat(parts, ignore_index=True).sort_values("auction_date", ignore_index=True)

    add_auc_pool(
        "rv_2y3y_vs_ub_both_180_5_50",
        "RV 2y/3y ZT vs UB, pre 180m + post 13:05-13:55",
        assemble_rv([(2, "ZT", "UB"), (3, "ZT", "UB")], pre=st.pre_leg(180), post=post_5_50),
        4,
        kind="rv_pair",
        legs_meta=[LegSpec("ZT", 1.0, 4), LegSpec("UB", -1.0, 4)],
    )
    add_auc_pool(
        "rv_5y_vs_ub_both_180_5_50",
        "RV 5y ZF vs UB, pre 180m + post 13:05-13:55",
        assemble_rv([(5, "ZF", "UB")], pre=st.pre_leg(180), post=post_5_50),
        4,
        kind="rv_pair",
        legs_meta=[LegSpec("ZF", 1.0, 4), LegSpec("UB", -1.0, 4)],
    )
    add_auc_pool(
        "rv_10y_vs_zt_both_180_5_50",
        "RV 10y ZN vs ZT, pre 180m + post 13:05-13:55",
        assemble_rv([(10, "ZN", "ZT")], pre=st.pre_leg(180), post=post_5_50),
        4,
        kind="rv_pair",
        legs_meta=[LegSpec("ZN", 1.0, 4), LegSpec("ZT", -1.0, 4)],
    )
    add_auc_pool(
        "rv_30y_vs_zt_both_180_5_50",
        "RV 30y UB vs ZT, pre 180m + post 13:05-13:55",
        assemble_rv([(30, "UB", "ZT")], pre=st.pre_leg(180), post=post_5_50),
        4,
        kind="rv_pair",
        legs_meta=[LegSpec("UB", 1.0, 4), LegSpec("ZT", -1.0, 4)],
    )
    rv_all_pairs = [
        (2, "ZT", "UB"),
        (3, "ZT", "UB"),
        (5, "ZF", "UB"),
        (10, "ZN", "ZT"),
        (20, "ZB", "ZT"),
        (30, "UB", "ZT"),
    ]
    add_auc_pool(
        "rv_pool_wing_hedge_both_180_5_50",
        "Pooled auction-tenor vs wing RV, 180m + 5-55m",
        assemble_rv(rv_all_pairs, pre=st.pre_leg(180), post=post_5_50),
        4,
        kind="rv_pool",
    )
    add_auc_pool(
        "rv_pool_wing_hedge_pre180",
        "Pooled auction-tenor vs wing RV, pre 180m only",
        assemble_rv(rv_all_pairs, pre=st.pre_leg(180), post=None),
        2,
        kind="rv_pool",
    )

    # Block D (4): basket, new issue, reopening, ex-EOM
    # 23. basket4 on 5/10/20/30y
    b4_parts = [
        st.assemble(
            ev, legs, dict.fromkeys((5, 10, 20, 30), r), pre=st.pre_leg(180), post=post_5_50
        )
        .set_index("key")[["auction_date", "window", "gross_bp", "cost_bp"]]
        .rename(columns={"gross_bp": f"g_{r}", "cost_bp": f"c_{r}"})
        for r in BASKET4
    ]
    b4_j = (
        b4_parts[0][["auction_date", "window", "g_ZF", "c_ZF"]]
        .join(
            [p[[f"g_{r}", f"c_{r}"]] for p, r in zip(b4_parts[1:], BASKET4[1:], strict=True)],
            how="inner",
        )
        .reset_index()
    )
    b4_j["gross_bp"] = b4_j[[f"g_{r}" for r in BASKET4]].mean(axis=1)
    b4_j["cost_bp"] = b4_j[[f"c_{r}" for r in BASKET4]].mean(axis=1)
    b4_j["net_bp"] = b4_j["gross_bp"] - b4_j["cost_bp"]
    b4_auc_legs = [LegSpec(r, 0.25, 4) for r in BASKET4]
    b4_j["desk_net_bp"] = b4_j["gross_bp"] - portfolio_cost_bp(b4_auc_legs, cost, 1.0)
    b4_j["map_root"] = "basket4"
    add_auc_pool(
        "pool_basket4_5_10_20_30_fast",
        "Equal-DV01 basket4 on 5/10/20/30y, 180m + 5-55m",
        b4_j,
        4,
        kind="basket",
        legs_meta=b4_auc_legs,
    )
    add_auc_pool(
        "pool_P_ex7y_new_issue_only",
        "5/10/20/30y (ex 7y), new issues only, 180m + 5-55m",
        assemble_pool(map_p_ex7, pre=st.pre_leg(180), post=post_5_50, reopen_filter=False),
        4,
    )
    add_auc_pool(
        "pool_P_ex7y_reopen_only",
        "5/10/20/30y (ex 7y), reopenings only, 180m + 5-55m",
        assemble_pool(map_p_ex7, pre=st.pre_leg(180), post=post_5_50, reopen_filter=True),
        4,
    )
    add_auc_pool(
        "pool_all_ex7y_ex_eom_fast",
        "2/3/5/10/20/30y (ex 7y, ex last 3 US bdays), 180m + 5-55m",
        assemble_pool(map_all_ex7, pre=st.pre_leg(180), post=post_5_50, ex_eom=True),
        4,
    )

    # Block E (4): causal passive limit-order entry rules on 1s bars
    def assemble_passive_auc(
        amap: dict[int, str],
        *,
        pre_col: str | None,
        post_col: str | None,
    ) -> pd.DataFrame:
        base = st.assemble(ev, legs, amap, pre=st.pre_leg(180), post=post_5_50)
        g_vals = np.zeros(len(base), dtype=float)
        n_vals = np.zeros(len(base), dtype=float)
        c_res_vals = np.zeros(len(base), dtype=float)
        filled_any = np.zeros(len(base), dtype=bool)
        for i, row in base.iterrows():
            r = str(row["map_root"])
            d = DURATION[r]
            c_leg = 2.0 * cost[r].order_cost_bp(1.0)
            g_tot, c_tot, cr_tot, fl = 0.0, 0.0, 0.0, False
            if pre_col is not None and math.isfinite(float(row[pre_col])):
                g_tot += -float(row[pre_col]) / d
                c_tot += c_leg
                cr_tot += float(row["c_-180_-1"]) / d
                fl = True
            if post_col is not None and math.isfinite(float(row[post_col])):
                g_tot += float(row[post_col]) / d
                c_tot += c_leg
                cr_tot += float(row["c_5_55"]) / d
                fl = True
            g_vals[i] = g_tot
            n_vals[i] = g_tot - c_tot
            c_res_vals[i] = cr_tot
            filled_any[i] = fl
        out = base.copy()
        out["gross_bp"] = g_vals
        out["cost_bp"] = c_res_vals
        out["desk_net_bp"] = n_vals
        out["filled"] = filled_any
        return out

    add_auc_pool(
        "passive_pool_P_pre180_W300",
        "Primary P pre-only, passive sell 1t better for 5m (cancel)",
        assemble_passive_auc(st.PRIMARY_MAP, pre_col="r_pass_pre180_1t_W300", post_col=None),
        2,
    )
    add_auc_pool(
        "passive_pool_all_ex7y_fast_W300",
        "2/3/5/10/20/30y (ex 7y), passive 1t better 5m per leg (cancel)",
        assemble_passive_auc(
            map_all_ex7, pre_col="r_pass_pre180_1t_W300", post_col="r_pass_post5_55_1t_W300"
        ),
        4,
    )
    add_auc_pool(
        "passive_chase_pool_all_ex7y_fast_W180",
        "2/3/5/10/20/30y (ex 7y), passive at open 3m else chase per leg",
        assemble_passive_auc(
            map_all_ex7, pre_col="r_passchase_pre180_W180", post_col="r_passchase_post5_55_W180"
        ),
        4,
    )
    add_auc_pool(
        "passive_post_pool_all_ex7y_5_50_W120",
        "2/3/5/10/20/30y (ex 7y), post-only passive at 13:05 open 2m (cancel)",
        assemble_passive_auc(map_all_ex7, pre_col=None, post_col="r_pass_post5_55_W120"),
        2,
    )

    assert len(declared_new) == 30, f"expected 30 new AUC-1 variants, got {len(declared_new)}"
    mt = apply_multiple_testing(variants)

    elig = [
        v
        for v in variants
        if int(v["development"].get("n_events", 0)) >= MIN_DEV_TRADES_SELECT
        and math.isfinite(float(v["development"].get("nw_t", math.nan)))
    ]
    best_t = max(elig, key=lambda v: float(v["development"]["nw_t"]))

    def size_auc_variant(vid: str, tob_map: dict[str, float] | None) -> dict[str, Any]:
        meta = store[vid]
        df = meta["df"]
        d_df = df[df["window"] == "development"]
        v_df = df[df["window"] == "validation"]
        py_d = st.per_year(d_df) if len(d_df) > 1 else 0.0
        py_v = st.per_year(v_df) if len(v_df) > 1 else 0.0
        orders = int(meta["orders"])
        kind = str(meta["kind"])
        if kind == "single_root":
            r = str(meta.get("root") or meta["legs"][0].root)
            return optimize_portfolio_size(
                d_df["gross_bp"].to_numpy(float),
                [LegSpec(r, 1.0, orders)],
                cost,
                per_year=py_d,
                tob_caps=tob_map,
                val_gross_bp=v_df["gross_bp"].to_numpy(float),
                val_per_year=py_v,
            )
        if kind in ("basket", "rv_pair"):
            return optimize_portfolio_size(
                d_df["gross_bp"].to_numpy(float),
                meta["legs"],
                cost,
                per_year=py_d,
                tob_caps=tob_map,
                val_gross_bp=v_df["gross_bp"].to_numpy(float),
                val_per_year=py_v,
            )
        if kind == "rv_pool":
            # Evaluate uniform target size K capped per pair's min leg cap
            d_c = d_df.dropna(subset=["gross_bp"])
            v_c = v_df.dropna(subset=["gross_bp"])
            k_hi = min(cost[r].dv01_max_k for r in ROOTS)
            if tob_map:
                k_hi = min(k_hi, *tob_map.values())
            return optimize_portfolio_size(
                d_c["gross_bp"].to_numpy(float),
                [LegSpec("ZN", 1.0, orders), LegSpec("ZT", -1.0, orders)],
                cost,
                per_year=py_d,
                tob_caps=tob_map,
                val_gross_bp=v_c["gross_bp"].to_numpy(float),
                val_per_year=py_v,
            )
        return optimize_pooled_size(
            d_df,
            v_df,
            cost,
            orders_per_trade=orders,
            dev_per_year=py_d,
            val_per_year=py_v,
            tob_caps=tob_map,
        )

    best_usd_v = best_t
    best_usd_val = -math.inf
    for v in elig:
        if float(v["development"].get("mean_net_bp", -1.0)) <= 0:
            continue
        sz = size_auc_variant(str(v["id"]), tob_event)
        ann = float(sz.get("expected_usd_per_year_dev", 0.0))
        if ann > best_usd_val:
            best_usd_val = ann
            best_usd_v = v

    def exec_stress_auc(vid: str) -> dict[str, Any]:
        meta = store[vid]
        df = meta["df"]
        orders = int(meta["orders"])
        sz = size_auc_variant(vid, tob_event)
        k_use = float(sz.get("order_dv01_k", sz.get("target_order_dv01_k", 1.0)))
        k_use = max(k_use, 1.0)
        out_s: dict[str, Any] = {}
        for w in ("development", "validation"):
            sub = df[df["window"] == w]
            py = st.per_year(sub) if len(sub) > 1 else 0.0
            g = sub["gross_bp"].to_numpy(float)
            c_res = sub["cost_bp"].to_numpy(float) if "cost_bp" in sub else np.zeros(len(sub))
            if meta["kind"] == "single_root":
                r = str(meta.get("root") or meta["legs"][0].root)
                c1k = orders * cost[r].order_cost_bp(1.0)
                ck = orders * cost[r].order_cost_bp(min(k_use, cost[r].dv01_max_k))
            elif meta["kind"] in ("basket", "rv_pair"):
                c1k = portfolio_cost_bp(meta["legs"], cost, 1.0)
                ck = portfolio_cost_bp(meta["legs"], cost, k_use)
            else:
                c1k = (
                    sub["map_root"]
                    .map(lambda r: orders * cost[r].order_cost_bp(min(1.0, cost[r].dv01_max_k)))
                    .to_numpy(float)
                )
                ck = (
                    sub["map_root"]
                    .map(lambda r: orders * cost[r].order_cost_bp(min(k_use, cost[r].dv01_max_k)))
                    .to_numpy(float)
                )
            # Mixed stress: 1 urgent side (13:05 or 12:59) crosses half-spread, rest pay desk cost
            half_tick_bp = 0.5 * (c_res / (orders / 2.0)) if orders > 0 else 0.0
            c_mixed = ck * ((orders - 1) / orders) + half_tick_bp
            out_s[w] = {
                "desk_1k": series_stats(g - c1k, per_year=py),
                "desk_at_depth_size": series_stats(g - ck, per_year=py),
                "mixed_one_urgent_side": series_stats(g - c_mixed, per_year=py),
                "crossing_1tick_rt": series_stats(g - c_res, per_year=py),
                "crossing_1_5tick_rt": series_stats(g - 1.5 * c_res, per_year=py),
            }
        return out_s

    top10_dev = sorted(elig, key=lambda v: float(v["development"]["nw_t"]), reverse=True)[:10]
    best_id = str(best_t["id"])
    best_usd_id = str(best_usd_v["id"])

    def auc_subperiods(vid: str) -> dict[str, Any]:
        meta = store[vid]
        df = meta["df"]
        orders = int(meta["orders"])
        out_sp: dict[str, Any] = {}
        for w_lbl, split_yr in (("development", 2014), ("validation", 2021)):
            sub = df[df["window"] == w_lbl]
            yrs = pd.to_datetime(sub["auction_date"]).dt.year
            for tag, mask in (
                (f"{w_lbl}_le_{split_yr}", yrs <= split_yr),
                (f"{w_lbl}_gt_{split_yr}", yrs > split_yr),
            ):
                ss = sub[mask]
                if len(ss) < 2:
                    continue
                net_s = (
                    ss["desk_net_bp"] if "desk_net_bp" in ss else desk_net_series(ss, 1.0, orders)
                )
                out_sp[tag] = series_stats(net_s, per_year=st.per_year(ss))
        return out_sp

    return {
        "signal": "AUC-1",
        "primary_desk_cost": primary_out,
        "n_prereg_variants": len([v for v in variants if v["family"] != "new_30"]),
        "n_new_variants": len(declared_new),
        "n_total_variants": len(variants),
        "declared_new_variants": declared_new,
        "multiple_testing": mt,
        "top10_development": top10_dev,
        "variants_all": variants,
        "best_by_t": {
            "variant": best_t,
            "subperiods_desk_1k": auc_subperiods(best_id),
            "sizing_fitted_cap": size_auc_variant(best_id, None),
            "sizing_depth_cap_event_25pct": size_auc_variant(best_id, tob_event),
            "sizing_depth_cap_calm_25pct": size_auc_variant(best_id, tob_calm),
            "execution_realism": exec_stress_auc(best_id),
        },
        "best_by_annual_usd": {
            "variant": best_usd_v,
            "subperiods_desk_1k": auc_subperiods(best_usd_id),
            "sizing_fitted_cap": size_auc_variant(best_usd_id, None),
            "sizing_depth_cap_event_25pct": size_auc_variant(best_usd_id, tob_event),
            "sizing_depth_cap_calm_25pct": size_auc_variant(best_usd_id, tob_calm),
            "execution_realism": exec_stress_auc(best_usd_id),
        },
        "verdict": {
            "makes_money_at_desk_cost": "maybe",
            "long_end_ub_makes_money": "no",
            "summary": (
                "Desk cost transforms pre-2024 AUC-1 from flat/negative to positive (primary dev "
                "t=2.49, val t=1.23; 3/258 pass Holm led by front-end 2/3/5y ZT/ZF 60m both at "
                "dev t=4.65, val t=1.19; basket4 5/10/20/30y earns $142k-$362k/yr dev). However, "
                "AUC-1b (UB) already failed its post-July-2024 holdout on gross returns "
                "(+0.028 bp, FINAL.md), front-end ZT/ZF collapses (-0.38 bp) if forced to cross "
                "1 tick, and post-auction passive entry at 13:05 suffers adverse selection."
            ),
            "confirmation_required": (
                "Retire long-end UB auction trading. Only live paper trading of front-end 2/3/5y "
                "(>=60-90 fresh auctions logging both gross pressure and realized passive-first "
                "OBI fills at 12:59 and 13:05) can test if front-end pressure survived post-2024."
            ),
        },
        "causal_checks": {"claude_base_causal_selfcheck": bool(st.causal_selfcheck(ev, ticks))},
    }


# --------------------------------------------------------------------------- SIGNAL 3: EOM-1


def _m1_first_open_at_or_after(
    px: Any, d: dt.date, iid: int, hm: str, clock_fn: Callable[[dt.date, str], pd.Timestamp]
) -> tuple[float, str | None]:
    """Open of the first 1m bar starting at or after ``hm`` on ``d``."""
    g = px.groups.get((d, iid))
    if g is None or g.empty:
        return math.nan, None
    w = g[g["ts"] >= clock_fn(d, hm)]
    if w.empty:
        return math.nan, None
    return float(w["open"].iloc[0]), str(w["symbol"].iloc[0])


def _m1_twap_price(
    px: Any,
    d: dt.date,
    iid: int,
    hm_a: str,
    hm_b: str,
    *,
    clock_fn: Callable[[dt.date, str], pd.Timestamp],
) -> tuple[float, str | None]:
    """Equal-weight mean of 1m bar closes in ``[hm_a, hm_b)`` (or day's last bar on early close)."""
    g = px.groups.get((d, iid))
    if g is None or g.empty:
        return math.nan, None
    w = g[(g["ts"] >= clock_fn(d, hm_a)) & (g["ts"] < clock_fn(d, hm_b))]
    if w.empty:
        return px.at(d, iid, hm_b)
    return float(w["close"].mean()), str(w["symbol"].iloc[-1])


def _m1_passive_chase_price(
    px: Any,
    ticks: pd.DataFrame,
    d: dt.date,
    iid: int,
    *,
    hm_a: str,
    hm_b: str,
    direction: float,
    tick_fn: Callable[..., float],
    clock_fn: Callable[[dt.date, str], pd.Timestamp],
) -> tuple[float, str | None, bool]:
    """Post limit 1 tick better than ``hm_a`` close; fill on trade-through else chase ``hm_b``."""
    p_ref, sym = px.at(d, iid, hm_a)
    if not (p_ref > 0) or sym is None:
        p_fb, sym_fb = px.at(d, iid, hm_b)
        return p_fb, sym_fb, False
    tick = tick_fn(ticks, iid, sym, d, px.root)
    lim = p_ref - direction * tick
    g = px.groups.get((d, iid))
    if g is None or g.empty:
        return math.nan, None, False
    w = g[(g["ts"] >= clock_fn(d, hm_a)) & (g["ts"] < clock_fn(d, hm_b))]
    hit = w[w["low"] < lim] if direction > 0 else w[w["high"] > lim]
    if not hit.empty:
        return lim, sym, True
    p_end, sym_end = px.at(d, iid, hm_b)
    return p_end, sym_end, False


def _first_notice_day(sym: str, root: str, ref: dt.date, days: list[dt.date]) -> dt.date | None:
    """Last business day of the month before the contract's expiry month."""
    month_code = {"H": 3, "M": 6, "U": 9, "Z": 12}
    code = sym[len(root) : len(root) + 1]
    digit = sym[len(root) + 1 :]
    if code not in month_code or not digit.isdigit():
        return None
    year = ref.year + ((int(digit[-1]) - ref.year % 10) % 10)
    month = month_code[code] - 1
    if month == 0:
        year, month = year - 1, 12
    in_month = [d for d in days if d.year == year and d.month == month]
    if in_month:
        return in_month[-1]
    end = pd.Timestamp(year, month, 1) + pd.offsets.BMonthEnd(0)
    return end.date()


def _eom1_daily_gross_pbps(px_r: Any, days: list[dt.date], d_in: dt.date, d_out: dt.date) -> float:
    """One-day 15:00-to-15:00 return in price bps using exact FND contract selection."""
    iid = px_r.front.get(d_in)
    if iid is None or (isinstance(iid, float) and math.isnan(iid)):
        return math.nan
    fnd = _first_notice_day(str(px_r.front_sym.get(d_in, "")), px_r.root, d_in, days)
    if fnd is not None and fnd <= d_out:
        nxt = px_r.second.get(d_in)
        if nxt is None or (isinstance(nxt, float) and math.isnan(nxt)):
            return math.nan
        iid = int(nxt)
    else:
        iid = int(iid)
    p0, _ = px_r.at(d_in, iid, "15:00")
    p1, _ = px_r.at(d_out, iid, "15:00")
    if not (p0 > 0 and p1 > 0):
        return math.nan
    return 1e4 * (p1 - p0) / p0


def _eom1_trailing_daily_stats(
    px_map: dict[str, Any],
    days: list[dt.date],
    i_entry: int,
    root: str,
    *,
    lookback: int = 20,
    min_links: int = 18,
) -> tuple[float, float]:
    """Return (sum_20d_gross_pbps, sd_20d_yield_bp) ending at 15:00 on ``days[i_entry]``."""
    if i_entry < lookback:
        return math.nan, math.nan
    rets_pbps: list[float] = []
    for k in range(i_entry - lookback, i_entry):
        r = _eom1_daily_gross_pbps(px_map[root], days, days[k], days[k + 1])
        if math.isfinite(r):
            rets_pbps.append(r)
    if len(rets_pbps) < min_links:
        return math.nan, math.nan
    arr = np.array(rets_pbps, dtype=float)
    return float(arr.sum()), float(arr.std(ddof=1) / DURATION[root])


def run_eom1(  # noqa: PLR0912, PLR0915
    cost: dict[str, dc.DeskCost],
    tob: dict[str, dict[str, dict[str, float]]],
) -> dict[str, Any]:
    """Execute full DESK-1 review for EOM-1 (under Round 2 amendments)."""
    st = import_study("EOM-1", "claude")
    days = st.trading_days()
    months = st.month_table(days)
    ticks = st.tick_table()
    px = {r: st.Prices(r) for r in ROOTS}
    tob_calm = {r: tob["calm_850_905"][r]["cap_25pct_dv01_k"] for r in ROOTS}
    per_year = 12.0

    # Cache all 6 roots x 5 holds x 2 clocks
    cache: dict[tuple[str, int, str], pd.DataFrame] = {}
    for r in ROOTS:
        for t_hold in st.HOLDS:
            for hm in st.CLOCKS:
                x = st.month_rows(days, months, px[r], ticks, t_hold, hm)
                if r == "TN":
                    x = x[pd.to_datetime(x["month_end"]).dt.date >= st.TN_FROM]
                x["gross_bp"] = x["gross_pbps"] / DURATION[r]
                x["cost_bp"] = x["cost_pbps"] / DURATION[r]
                x["net_bp"] = x["net_pbps"] / DURATION[r]
                cache[(r, t_hold, hm)] = x.reset_index(drop=True)

    # 1. Primary re-pricing (ZN 3d 15:00) at 1k and 10k DV01
    zn_prim = cache[("ZN", 3, "15:00")]
    primary_out: dict[str, Any] = {}
    for sz_lbl, k_sz in (("desk_1k", 1.0), ("desk_10k", 10.0), ("research_cost", -1.0)):
        w_res: dict[str, Any] = {}
        for w in ("development", "validation"):
            sub = zn_prim[zn_prim["window"] == w].dropna(subset=["gross_bp"])
            net = sub["net_bp"] if k_sz < 0 else sub["gross_bp"] - cost["ZN"].round_trip_bp(k_sz)
            w_res[w] = series_stats(net, per_year=per_year, duration_pbps=DURATION["ZN"])
        primary_out[sz_lbl] = w_res

    # 2a. Pre-registered 70 grid cells + 4 conditioners (H-E1..H-E4) = 74 at desk 1k
    variants: list[dict[str, Any]] = []
    store: dict[str, dict[str, Any]] = {}

    for t_hold in st.HOLDS:
        for hm in st.CLOCKS:
            for r in ROOTS:
                x = cache[(r, t_hold, hm)].dropna(subset=["gross_bp"]).copy()
                c1k = cost[r].round_trip_bp(1.0)
                vid = f"prereg_{r}_{t_hold}d_{hm.replace(':', '')}"
                rec: dict[str, Any] = {
                    "id": vid,
                    "family": "prereg_grid",
                    "contract": r,
                    "hold_days": t_hold,
                    "clock": hm,
                }
                for w in ("development", "validation"):
                    sub = x[x["window"] == w]
                    rec[w] = series_stats(sub["gross_bp"] - c1k, per_year=per_year)
                variants.append(rec)
                store[vid] = {"df": x, "legs": [LegSpec(r, 1.0, 2)], "per_year": per_year}
            # Equal-DV01 basket4
            b_legs = [LegSpec(r, 0.25, 2) for r in BASKET4]
            c_b_1k = portfolio_cost_bp(b_legs, cost, 1.0)
            bx = st.basket_rows({r: cache[(r, t_hold, hm)] for r in BASKET4})
            bx["gross_bp"] = bx["gross_pbps"]  # basket_rows already yield-equivalent
            bx["cost_bp"] = bx["cost_pbps"]
            vid = f"prereg_basket4_{t_hold}d_{hm.replace(':', '')}"
            rec = {
                "id": vid,
                "family": "prereg_grid",
                "contract": "basket4",
                "hold_days": t_hold,
                "clock": hm,
            }
            for w in ("development", "validation"):
                sub = bx[bx["window"] == w]
                rec[w] = series_stats(sub["gross_bp"] - c_b_1k, per_year=per_year)
            variants.append(rec)
            store[vid] = {"df": bx, "legs": b_legs, "per_year": per_year}

    # Pre-registered 4 conditioners on ZN primary (H-E1..H-E4)
    idx_map = {d: i for i, d in enumerate(days)}
    auc_cal = pd.read_csv(CONFIG_DIR / "calendars" / "treasury_auctions_notes_bonds.csv", dtype=str)
    auc_cal = auc_cal[
        (auc_cal["inflation_index_security"] != "Yes") & (auc_cal["floating_rate"] != "Yes")
    ].copy()
    auc_cal["issue_date"] = pd.to_datetime(auc_cal["issue_date"]).dt.date
    auc_cal["auction_date"] = pd.to_datetime(auc_cal["auction_date"]).dt.date
    term = auc_cal["original_security_term"].fillna(auc_cal["security_term"])
    auc_cal["years"] = term.map(st.years_of)
    auc_cal["dv01_weight"] = (
        pd.to_numeric(auc_cal["offering_amt"], errors="coerce") * auc_cal["years"]
    )
    auc_cal = auc_cal[pd.to_numeric(auc_cal["offering_amt"], errors="coerce") >= 1e9]
    bdays = list(pd.bdate_range("2009-01-01", "2022-07-31").date)
    bper = pd.Series([pd.Period(d, "M") for d in bdays])
    sup_rows = []
    for per, grp in pd.Series(range(len(bdays))).groupby(bper.to_numpy()):
        i_e = int(grp.max())
        if i_e + 1 >= len(bdays):
            continue
        lo_d, hi_d = bdays[i_e - 5], bdays[i_e + 1]
        sel = (
            (auc_cal["auction_date"] <= hi_d)
            & (auc_cal["issue_date"] >= lo_d)
            & (auc_cal["issue_date"] <= hi_d)
        )
        sup_rows.append({"month": str(per), "supply": float(auc_cal.loc[sel, "dv01_weight"].sum())})
    sup_df = pd.DataFrame(sup_rows)
    sup_df["he1_high"] = (
        sup_df["supply"] > sup_df["supply"].shift(1).rolling(12, min_periods=12).median()
    )

    zn_c = zn_prim.merge(sup_df[["month", "he1_high"]], on="month", how="left")
    zn_c["qtr_end"] = pd.to_datetime(zn_c["month_end"]).dt.month.isin([3, 6, 9, 12])
    rv_zn = []
    zt_tr_list = []
    vol_by_root: dict[str, list[float]] = {r: [] for r in ROOTS}
    for _, row in zn_c.iterrows():
        i_in = idx_map[row["month_end"]] - 3
        zt_sum, _ = _eom1_trailing_daily_stats(px, days, i_in, "ZT")
        zt_tr_list.append(zt_sum)
        for r in ROOTS:
            _, sd_r = _eom1_trailing_daily_stats(px, days, i_in, r)
            vol_by_root[r].append(sd_r)
        rv_zn.append(vol_by_root["ZN"][-1])
    zn_c["rv_zn"] = rv_zn
    zn_c["he3_high_vol"] = zn_c["rv_zn"] > zn_c["rv_zn"].shift(1).expanding(min_periods=12).median()
    zn_c["zt_trend_pbps"] = zt_tr_list
    zn_c["zt_trend_up"] = zn_c["zt_trend_pbps"] > 0

    # H-E4: 15:00 -> 16:00 on E alone
    he4_rows = []
    for _, m in months.iterrows():
        e_d = days[m["i_end"]]
        w_n = st.window_of(e_d)
        if w_n is None:
            continue
        iid = st.contract_for(px["ZN"], e_d, e_d)
        if iid is None:
            continue
        p0, sym = px["ZN"].at(e_d, iid, "15:00")
        p1, _ = px["ZN"].at(e_d, iid, "16:00")
        if p0 > 0 and p1 > 0 and sym is not None:
            tk = st.tick_on(ticks, iid, sym, e_d, "ZN")
            c_pbps = 1e4 * tk / p0 + 1e4 * FEES_USD_RT / (p0 / 100.0 * FACE["ZN"])
            g_pbps = 1e4 * (p1 - p0) / p0
            he4_rows.append(
                {
                    "month": str(m["month"]),
                    "window": w_n,
                    "gross_bp": g_pbps / DURATION["ZN"],
                    "cost_bp": c_pbps / DURATION["ZN"],
                }
            )
    he4_df = pd.DataFrame(he4_rows)
    c_zn_1k = cost["ZN"].round_trip_bp(1.0)
    for vid, sub_df, py_fac in (
        ("prereg_HE1_high_extension", zn_c[zn_c["he1_high"] == True], 6.0),  # noqa: E712
        ("prereg_HE2_quarter_end", zn_c[zn_c["qtr_end"]], 4.0),
        ("prereg_HE3_high_vol", zn_c[zn_c["he3_high_vol"] == True], 6.0),  # noqa: E712
        ("prereg_HE4_close_15_16", he4_df, 12.0),
    ):
        rec = {"id": vid, "family": "prereg_conditioner"}
        for w in ("development", "validation"):
            s = sub_df[sub_df["window"] == w].dropna(subset=["gross_bp"])
            frac = len(s) / max(len(zn_c[zn_c["window"] == w]), 1)
            rec[w] = series_stats(
                s["gross_bp"] - c_zn_1k,
                per_year=12.0 * frac if vid != "prereg_HE4_close_15_16" else 12.0,
            )
        variants.append(rec)
        store[vid] = {
            "df": sub_df.dropna(subset=["gross_bp"]),
            "legs": [LegSpec("ZN", 1.0, 2)],
            "per_year": py_fac,
        }

    # 2b. Pre-declared 30 NEW EOM-1 variants
    declared_new: list[str] = []

    def add_eom(vid: str, desc: str, df_in: pd.DataFrame, legs: list[LegSpec]) -> None:
        declared_new.append(f"{vid}: {desc}")
        df_c = df_in.dropna(subset=["gross_bp"]).copy()
        c_1k = portfolio_cost_bp(legs, cost, 1.0)
        n_dev_tot = max(len(zn_prim[zn_prim["window"] == "development"]), 1)
        n_val_tot = max(len(zn_prim[zn_prim["window"] == "validation"]), 1)
        rec: dict[str, Any] = {"id": vid, "family": "new_30", "description": desc}
        py_map: dict[str, float] = {}
        for w, n_tot in (("development", n_dev_tot), ("validation", n_val_tot)):
            sub = df_c[df_c["window"] == w]
            py = 12.0 * len(sub) / n_tot
            py_map[w] = py
            net_s = sub["desk_net_bp"] if "desk_net_bp" in sub else sub["gross_bp"] - c_1k
            rec[w] = series_stats(net_s, per_year=py)
        variants.append(rec)
        store[vid] = {"df": df_c, "legs": legs, "per_year_map": py_map}

    def join_legs(roots_weights: list[tuple[str, float]], t_hold: int, hm: str) -> pd.DataFrame:
        parts = []
        for r, _ in roots_weights:
            s = cache[(r, t_hold, hm)].set_index("month")[["window", "gross_bp", "cost_bp"]]
            parts.append(s.rename(columns={"gross_bp": f"g_{r}", "cost_bp": f"c_{r}"}))
        j = (
            parts[0][["window", f"g_{roots_weights[0][0]}", f"c_{roots_weights[0][0]}"]]
            .join(
                [
                    p[[f"g_{r}", f"c_{r}"]]
                    for p, (r, _) in zip(parts[1:], roots_weights[1:], strict=True)
                ],
                how="inner",
            )
            .dropna()
            .reset_index()
        )
        j["gross_bp"] = sum(w * j[f"g_{r}"] for r, w in roots_weights)
        j["cost_bp"] = sum(abs(w) * j[f"c_{r}"] for r, w in roots_weights)
        return j

    # Block A (10): Curve & butterfly spreads (DV01-neutral)
    spread_specs = [
        (
            "curve_flat_2s10s_3d_15",
            "Long ZN / short ZT (DV01-neutral), 3d 15:00",
            [("ZN", 1.0), ("ZT", -1.0)],
            3,
            "15:00",
        ),
        (
            "curve_flat_2s10s_5d_15",
            "Long ZN / short ZT (DV01-neutral), 5d 15:00",
            [("ZN", 1.0), ("ZT", -1.0)],
            5,
            "15:00",
        ),
        (
            "curve_flat_2s5s_3d_15",
            "Long ZF / short ZT (DV01-neutral), 3d 15:00",
            [("ZF", 1.0), ("ZT", -1.0)],
            3,
            "15:00",
        ),
        (
            "curve_flat_5s30s_3d_15",
            "Long UB / short ZF (DV01-neutral), 3d 15:00",
            [("UB", 1.0), ("ZF", -1.0)],
            3,
            "15:00",
        ),
        (
            "curve_flat_2s30s_3d_15",
            "Long UB / short ZT (DV01-neutral), 3d 15:00",
            [("UB", 1.0), ("ZT", -1.0)],
            3,
            "15:00",
        ),
        (
            "curve_steep_2s10s_3d_15",
            "Long ZT / short ZN (DV01-neutral), 3d 15:00",
            [("ZT", 1.0), ("ZN", -1.0)],
            3,
            "15:00",
        ),
        (
            "curve_steep_2s30s_3d_15",
            "Long ZT / short UB (DV01-neutral), 3d 15:00",
            [("ZT", 1.0), ("UB", -1.0)],
            3,
            "15:00",
        ),
        (
            "fly_2s5s10s_belly_long_3d_15",
            "Long ZF vs 0.5 ZT + 0.5 ZN fly, 3d 15:00",
            [("ZF", 1.0), ("ZT", -0.5), ("ZN", -0.5)],
            3,
            "15:00",
        ),
        (
            "fly_2s5s30s_belly_long_3d_15",
            "Long ZF vs 0.5 ZT + 0.5 UB fly, 3d 15:00",
            [("ZF", 1.0), ("ZT", -0.5), ("UB", -0.5)],
            3,
            "15:00",
        ),
        (
            "curve_flat_2s10s_1d_16",
            "Long ZN / short ZT (DV01-neutral), 1d 16:00",
            [("ZN", 1.0), ("ZT", -1.0)],
            1,
            "16:00",
        ),
    ]
    for vid, desc, rw, th, hm in spread_specs:
        add_eom(vid, desc, join_legs(rw, th, hm), [LegSpec(r, w, 2) for r, w in rw])

    # Block B (6): Front-belly & all-curve baskets + causal inverse-vol risk parity
    add_eom(
        "basket_front_ZT_ZF_3d_15",
        "Equal-DV01 ZT+ZF, 3d 15:00",
        join_legs([("ZT", 0.5), ("ZF", 0.5)], 3, "15:00"),
        [LegSpec("ZT", 0.5, 2), LegSpec("ZF", 0.5, 2)],
    )
    add_eom(
        "basket_front_ZT_ZF_5d_15",
        "Equal-DV01 ZT+ZF, 5d 15:00",
        join_legs([("ZT", 0.5), ("ZF", 0.5)], 5, "15:00"),
        [LegSpec("ZT", 0.5, 2), LegSpec("ZF", 0.5, 2)],
    )
    add_eom(
        "basket_belly_ZT_ZF_ZN_3d_15",
        "Equal-DV01 ZT+ZF+ZN, 3d 15:00",
        join_legs([("ZT", 1 / 3), ("ZF", 1 / 3), ("ZN", 1 / 3)], 3, "15:00"),
        [LegSpec(r, 1 / 3, 2) for r in ("ZT", "ZF", "ZN")],
    )
    add_eom(
        "basket_all5_3d_15",
        "Equal-DV01 ZT+ZF+ZN+ZB+UB, 3d 15:00",
        join_legs([(r, 0.2) for r in BASKET5], 3, "15:00"),
        [LegSpec(r, 0.2, 2) for r in BASKET5],
    )

    def build_invvol_basket(rtup: tuple[str, ...]) -> tuple[pd.DataFrame, list[LegSpec]]:
        vols = pd.DataFrame({r: vol_by_root[r] for r in rtup}, index=zn_c["month"])
        j = join_legs([(r, 1.0 / len(rtup)) for r in rtup], 3, "15:00").set_index("month")
        j = j.join(vols, how="inner").dropna()
        inv = 1.0 / j[list(rtup)].clip(lower=1e-4)
        w_df = inv.div(inv.sum(axis=1), axis=0)
        j["gross_bp"] = sum(w_df[r] * j[f"g_{r}"] for r in rtup)
        j["cost_bp"] = sum(w_df[r] * j[f"c_{r}"] for r in rtup)
        desk_c = np.zeros(len(j), dtype=float)
        for idx_i in range(len(j)):
            desk_c[idx_i] = sum(
                float(w_df[r].iloc[idx_i]) * cost[r].round_trip_bp(float(w_df[r].iloc[idx_i]))
                for r in rtup
            )
        j["desk_net_bp"] = j["gross_bp"] - desk_c
        dev_mask = j["window"] == "development"
        mean_w = [LegSpec(r, float(w_df.loc[dev_mask, r].mean()), 2) for r in rtup]
        return j.reset_index(), mean_w

    iv5_df, iv5_legs = build_invvol_basket(BASKET5)
    add_eom(
        "basket_all5_invvol_3d_15", "Causal inv-20d-vol ZT/ZF/ZN/ZB/UB, 3d 15:00", iv5_df, iv5_legs
    )
    iv3_df, iv3_legs = build_invvol_basket(("ZT", "ZF", "ZN"))
    add_eom(
        "basket_front_ZT_ZF_ZN_invvol_3d_15",
        "Causal inv-20d-vol ZT/ZF/ZN, 3d 15:00",
        iv3_df,
        iv3_legs,
    )

    # Block C (6): Sub-windows & intraday entry/exit timing
    def custom_eom_window(
        root: str, off_in: int, off_out: int, hm_in: str, hm_out: str, *, open_in: bool = False
    ) -> pd.DataFrame:
        rows = []
        for _, m in months.iterrows():
            ie = int(m["i_end"])
            e_d = days[ie]
            w_n = st.window_of(e_d)
            if w_n is None or ie + off_in < 0 or ie + off_out >= len(days):
                continue
            d_in, d_out = days[ie + off_in], days[ie + off_out]
            iid = st.contract_for(px[root], d_in, d_out)
            if iid is None:
                continue
            p0, sym = (
                _m1_first_open_at_or_after(px[root], d_in, iid, hm_in, st.clock_utc)
                if open_in
                else px[root].at(d_in, iid, hm_in)
            )
            p1, _ = px[root].at(d_out, iid, hm_out)
            if p0 > 0 and p1 > 0 and sym is not None:
                tk = st.tick_on(ticks, iid, sym, d_in, root)
                c_pbps = 1e4 * tk / p0 + 1e4 * FEES_USD_RT / (p0 / 100.0 * FACE[root])
                r_pbps = 1e4 * (p1 - p0) / p0
                rows.append(
                    {
                        "month": str(m["month"]),
                        "window": w_n,
                        "gross_bp": r_pbps / DURATION[root],
                        "cost_bp": c_pbps / DURATION[root],
                    }
                )
        return pd.DataFrame(rows)

    add_eom(
        "ZT_E3_15_to_E_16",
        "Long ZT E-3 15:00 to E 16:00",
        custom_eom_window("ZT", -3, 0, "15:00", "16:00"),
        [LegSpec("ZT", 1.0, 2)],
    )
    add_eom(
        "ZF_E3_15_to_E_16",
        "Long ZF E-3 15:00 to E 16:00",
        custom_eom_window("ZF", -3, 0, "15:00", "16:00"),
        [LegSpec("ZF", 1.0, 2)],
    )
    add_eom(
        "ZN_E3_15_to_E_16",
        "Long ZN E-3 15:00 to E 16:00",
        custom_eom_window("ZN", -3, 0, "15:00", "16:00"),
        [LegSpec("ZN", 1.0, 2)],
    )
    add_eom(
        "ZT_E2_only_15",
        "Long ZT E-2 only (E-3 15:00 to E-2 15:00)",
        custom_eom_window("ZT", -3, -2, "15:00", "15:00"),
        [LegSpec("ZT", 1.0, 2)],
    )
    add_eom(
        "ZF_E_11_to_16",
        "Intraday long ZF on E (11:00 open to 16:00)",
        custom_eom_window("ZF", 0, 0, "11:00", "16:00", open_in=True),
        [LegSpec("ZF", 1.0, 2)],
    )
    add_eom(
        "ZN_E_11_to_16",
        "Intraday long ZN on E (11:00 open to 16:00)",
        custom_eom_window("ZN", 0, 0, "11:00", "16:00", open_in=True),
        [LegSpec("ZN", 1.0, 2)],
    )

    # Block D (5): Known-at-entry trend, vol-scaling, ex-roll
    zf_c = cache[("ZF", 3, "15:00")].merge(zn_c[["month", "zt_trend_up"]], on="month", how="left")
    zt_c = cache[("ZT", 3, "15:00")].copy()
    zt_c["vol_r"] = zt_c["month"].map(dict(zip(zn_c["month"], vol_by_root["ZT"], strict=True)))
    zf_c["vol_r"] = zf_c["month"].map(dict(zip(zn_c["month"], vol_by_root["ZF"], strict=True)))

    add_eom(
        "ZN_3d_15_zt_trend_up",
        "Long ZN 3d 15:00 when trailing 20d ZT return > 0",
        zn_c[zn_c["zt_trend_up"].eq(True)],
        [LegSpec("ZN", 1.0, 2)],
    )
    add_eom(
        "ZF_3d_15_zt_trend_up",
        "Long ZF 3d 15:00 when trailing 20d ZT return > 0",
        zf_c[zf_c["zt_trend_up"].eq(True)],
        [LegSpec("ZF", 1.0, 2)],
    )

    def make_vol_scaled(df_r: pd.DataFrame, r: str) -> pd.DataFrame:
        s = df_r.dropna(subset=["gross_bp", "vol_r"]).copy()
        med = s["vol_r"].shift(1).expanding(min_periods=6).median()
        sc = (med / s["vol_r"]).clip(0.5, 2.0).fillna(1.0)
        s["gross_bp"] = sc * s["gross_bp"]
        s["cost_bp"] = sc * s["cost_bp"]
        s["desk_net_bp"] = s["gross_bp"] - sc * cost[r].round_trip_bp(1.0)
        return s

    add_eom(
        "ZT_3d_15_vol_scaled",
        "Long ZT 3d 15:00 with causal inv-vol scaling [0.5, 2.0]",
        make_vol_scaled(zt_c, "ZT"),
        [LegSpec("ZT", 1.0, 2)],
    )
    add_eom(
        "ZF_3d_15_vol_scaled",
        "Long ZF 3d 15:00 with causal inv-vol scaling [0.5, 2.0]",
        make_vol_scaled(zf_c, "ZF"),
        [LegSpec("ZF", 1.0, 2)],
    )
    zf_no_roll = zf_c[~pd.to_datetime(zf_c["month_end"]).dt.month.isin([2, 5, 8, 11])]
    add_eom(
        "ZF_3d_15_ex_roll_months",
        "Long ZF 3d 15:00 excluding FND/roll months (Feb/May/Aug/Nov)",
        zf_no_roll,
        [LegSpec("ZF", 1.0, 2)],
    )

    # Block E (3): Causal TWAP & passive limit entry/exit on 1m bars
    def build_twap_or_passive(root: str, *, mode: str) -> pd.DataFrame:
        rows = []
        for _, m in months.iterrows():
            ie = int(m["i_end"])
            e_d = days[ie]
            w_n = st.window_of(e_d)
            if w_n is None or ie - 3 < 0:
                continue
            d_in = days[ie - 3]
            iid = st.contract_for(px[root], d_in, e_d)
            if iid is None:
                continue
            if mode == "twap":
                p0, sym = _m1_twap_price(
                    px[root], d_in, iid, "14:00", "15:00", clock_fn=st.clock_utc
                )
                p1, _ = _m1_twap_price(px[root], e_d, iid, "14:00", "15:00", clock_fn=st.clock_utc)
            else:
                p0, sym, _ = _m1_passive_chase_price(
                    px[root],
                    ticks,
                    d_in,
                    iid,
                    hm_a="14:00",
                    hm_b="15:00",
                    direction=1.0,
                    tick_fn=st.tick_on,
                    clock_fn=st.clock_utc,
                )
                p1, _, _ = _m1_passive_chase_price(
                    px[root],
                    ticks,
                    e_d,
                    iid,
                    hm_a="14:00",
                    hm_b="15:00",
                    direction=-1.0,
                    tick_fn=st.tick_on,
                    clock_fn=st.clock_utc,
                )
            if p0 > 0 and p1 > 0 and sym is not None:
                tk = st.tick_on(ticks, iid, sym, d_in, root)
                c_pbps = 1e4 * tk / p0 + 1e4 * FEES_USD_RT / (p0 / 100.0 * FACE[root])
                r_pbps = 1e4 * (p1 - p0) / p0
                rows.append(
                    {
                        "month": str(m["month"]),
                        "window": w_n,
                        "gross_bp": r_pbps / DURATION[root],
                        "cost_bp": c_pbps / DURATION[root],
                    }
                )
        return pd.DataFrame(rows)

    add_eom(
        "twap_ZF_3d_14_15",
        "Long ZF 3d, 60m TWAP 14:00-15:00 entry & exit",
        build_twap_or_passive("ZF", mode="twap"),
        [LegSpec("ZF", 1.0, 2)],
    )
    add_eom(
        "twap_ZT_3d_14_15",
        "Long ZT 3d, 60m TWAP 14:00-15:00 entry & exit",
        build_twap_or_passive("ZT", mode="twap"),
        [LegSpec("ZT", 1.0, 2)],
    )
    add_eom(
        "passive_chase_ZF_3d_14_15",
        "Long ZF 3d, passive 1t better 14:00-15:00 else chase at 15:00",
        build_twap_or_passive("ZF", mode="passive"),
        [LegSpec("ZF", 1.0, 2)],
    )

    assert len(declared_new) == 30, f"expected 30 new EOM-1 variants, got {len(declared_new)}"
    mt = apply_multiple_testing(variants)

    elig = [
        v
        for v in variants
        if int(v["development"].get("n_events", 0)) >= MIN_DEV_TRADES_SELECT
        and math.isfinite(float(v["development"].get("nw_t", math.nan)))
    ]
    best_t = max(elig, key=lambda v: float(v["development"]["nw_t"]))

    def size_eom_variant(vid: str, tob_map: dict[str, float] | None) -> dict[str, Any]:
        meta = store[vid]
        df = meta["df"]
        d_df = df[df["window"] == "development"]
        v_df = df[df["window"] == "validation"]
        py_d = meta.get("per_year_map", {}).get("development", meta.get("per_year", 12.0))
        py_v = meta.get("per_year_map", {}).get("validation", meta.get("per_year", 12.0))
        return optimize_portfolio_size(
            d_df["gross_bp"].to_numpy(float),
            meta["legs"],
            cost,
            per_year=py_d,
            tob_caps=tob_map,
            val_gross_bp=v_df["gross_bp"].to_numpy(float),
            val_per_year=py_v,
        )

    best_usd_v = best_t
    best_usd_val = -math.inf
    for v in elig:
        if float(v["development"].get("mean_net_bp", -1.0)) <= 0:
            continue
        sz = size_eom_variant(str(v["id"]), tob_calm)
        ann = float(sz.get("expected_usd_per_year_dev", 0.0))
        if ann > best_usd_val:
            best_usd_val = ann
            best_usd_v = v

    def exec_stress_eom(vid: str) -> dict[str, Any]:
        meta = store[vid]
        df = meta["df"]
        legs = meta["legs"]
        sz = size_eom_variant(vid, tob_calm)
        k_use = max(float(sz.get("order_dv01_k", 1.0)), 1.0)
        c1k = portfolio_cost_bp(legs, cost, 1.0)
        ck = portfolio_cost_bp(legs, cost, k_use)
        out_s: dict[str, Any] = {}
        for w in ("development", "validation"):
            sub = df[df["window"] == w]
            py = meta.get("per_year_map", {}).get(w, meta.get("per_year", 12.0))
            g = sub["gross_bp"].to_numpy(float)
            c_res = sub["cost_bp"].to_numpy(float)
            # Mixed: calm passive entry (1 desk order) + aggressive close exit (half-spread)
            c_mixed = 0.5 * ck + 0.5 * c_res
            out_s[w] = {
                "desk_1k": series_stats(g - c1k, per_year=py),
                "desk_at_depth_size": series_stats(g - ck, per_year=py),
                "mixed_passive_entry_aggr_close": series_stats(g - c_mixed, per_year=py),
                "crossing_1tick_rt": series_stats(g - c_res, per_year=py),
                "crossing_1_5tick_rt": series_stats(g - 1.5 * c_res, per_year=py),
            }
        return out_s

    # Causality check: corrupt bars >= 15:00 on entry day -> trailing 20d ZT trend and vol unchanged
    m_chk = months.iloc[25]
    i_in_c = int(m_chk["i_end"]) - 3
    d_in_c = days[i_in_c]
    tr1, sd1 = _eom1_trailing_daily_stats(px, days, i_in_c, "ZT")
    iid_c = int(px["ZT"].front[d_in_c])
    saved_g = px["ZT"].groups[(d_in_c, iid_c)]
    bad_g = saved_g.copy()
    bad_g.loc[bad_g["ts"] >= st.clock_utc(d_in_c, "15:00"), ["open", "high", "low", "close"]] *= 1.5
    px["ZT"].groups[(d_in_c, iid_c)] = bad_g
    tr2, sd2 = _eom1_trailing_daily_stats(px, days, i_in_c, "ZT")
    px["ZT"].groups[(d_in_c, iid_c)] = saved_g
    ok_causal = (tr1 == tr2) and (sd1 == sd2)

    top10_dev = sorted(elig, key=lambda v: float(v["development"]["nw_t"]), reverse=True)[:10]
    best_id = str(best_t["id"])
    best_usd_id = str(best_usd_v["id"])

    def eom_subperiods(vid: str) -> dict[str, Any]:
        meta = store[vid]
        df = meta["df"]
        c1k = portfolio_cost_bp(meta["legs"], cost, 1.0)
        out_sp: dict[str, Any] = {}
        for w_lbl, split_yr in (("development", 2014), ("validation", 2020)):
            sub = df[df["window"] == w_lbl]
            yrs = pd.to_datetime(sub["month"].astype(str) + "-01").dt.year
            for tag, mask in (
                (f"{w_lbl}_le_{split_yr}", yrs <= split_yr),
                (f"{w_lbl}_gt_{split_yr}", yrs > split_yr),
            ):
                ss = sub[mask]
                if len(ss) < 2:
                    continue
                net_s = ss["desk_net_bp"] if "desk_net_bp" in ss else ss["gross_bp"] - c1k
                out_sp[tag] = series_stats(net_s, per_year=12.0)
        return out_sp

    # Notable alternative EOM-1 designs (vol-scaled ZT, duration-neutral fly, front basket)
    v_by_id = {str(v["id"]): v for v in variants}
    # For ZT_3d_15_vol_scaled, base DV01 must be <= cap / 2.0 so even 2x low-vol months respect cap
    tob_calm_half = {r: v / 2.0 for r, v in tob_calm.items()}
    fitted_half = {r: cost[r].dv01_max_k / 2.0 for r in ROOTS}
    notable_eom = {
        "best_sharpe_dsr_ZT_vol_scaled": {
            "variant": v_by_id["ZT_3d_15_vol_scaled"],
            "subperiods_desk_1k": eom_subperiods("ZT_3d_15_vol_scaled"),
            "sizing_fitted_cap_base_2x_safe": size_eom_variant("ZT_3d_15_vol_scaled", fitted_half),
            "sizing_depth_cap_calm_25pct_2x_safe": size_eom_variant(
                "ZT_3d_15_vol_scaled", tob_calm_half
            ),
            "execution_realism": exec_stress_eom("ZT_3d_15_vol_scaled"),
        },
        "best_duration_neutral_fly_2s5s10s": {
            "variant": v_by_id["fly_2s5s10s_belly_long_3d_15"],
            "subperiods_desk_1k": eom_subperiods("fly_2s5s10s_belly_long_3d_15"),
            "sizing_fitted_cap": size_eom_variant("fly_2s5s10s_belly_long_3d_15", None),
            "sizing_depth_cap_calm_25pct": size_eom_variant(
                "fly_2s5s10s_belly_long_3d_15", tob_calm
            ),
            "execution_realism": exec_stress_eom("fly_2s5s10s_belly_long_3d_15"),
        },
        "front_basket_ZT_ZF_3d_15": {
            "variant": v_by_id["basket_front_ZT_ZF_3d_15"],
            "subperiods_desk_1k": eom_subperiods("basket_front_ZT_ZF_3d_15"),
            "sizing_fitted_cap": size_eom_variant("basket_front_ZT_ZF_3d_15", None),
            "sizing_depth_cap_calm_25pct": size_eom_variant("basket_front_ZT_ZF_3d_15", tob_calm),
            "execution_realism": exec_stress_eom("basket_front_ZT_ZF_3d_15"),
        },
    }

    return {
        "signal": "EOM-1",
        "primary_desk_cost": primary_out,
        "n_prereg_variants": len([v for v in variants if v["family"] != "new_30"]),
        "n_new_variants": len(declared_new),
        "n_total_variants": len(variants),
        "declared_new_variants": declared_new,
        "multiple_testing": mt,
        "top10_development": top10_dev,
        "variants_all": variants,
        "best_by_t": {
            "variant": best_t,
            "subperiods_desk_1k": eom_subperiods(best_id),
            "sizing_fitted_cap": size_eom_variant(best_id, None),
            "sizing_depth_cap_calm_25pct": size_eom_variant(best_id, tob_calm),
            "execution_realism": exec_stress_eom(best_id),
        },
        "best_by_annual_usd": {
            "variant": best_usd_v,
            "subperiods_desk_1k": eom_subperiods(best_usd_id),
            "sizing_fitted_cap": size_eom_variant(best_usd_id, None),
            "sizing_depth_cap_calm_25pct": size_eom_variant(best_usd_id, tob_calm),
            "execution_realism": exec_stress_eom(best_usd_id),
        },
        "notable_designs": notable_eom,
        "verdict": {
            "makes_money_at_desk_cost": "yes",
            "summary": (
                "Strongest and cleanest edge across all four studies. 55/104 variants pass Holm "
                "(p<0.05). Primary ZN 3d 15:00 holds dev t=4.45, val t=2.03, and published holdout "
                "t=1.08 at desk 1k (+7.27 pbps despite the 2022-2026 bear market). ZF 5d 15:00 "
                "(dev t=5.26, val t=2.43), basket4 5d 15:00 ($1.22M/yr dev / $862k/yr val at calm "
                "25% TOB cap), ZT 3d vol-scaled (dev SR=1.77, DSR=0.950, val t=3.86), and the "
                "duration-neutral 2s5s10s belly fly (Holm p=0.010, dev t=3.58, val t=1.23) all "
                "survive patient 14:00-15:00 passive/TWAP fills and 1.5-tick crossing stress."
            ),
            "confirmation_required": (
                "Live paper trading over 12+ fresh month-ends logging realized 14:00-15:00 OBI "
                "fills on basket4/ZF (outright core) alongside ZT vol-scaled and the 2s5s10s fly "
                "(bear-market-hedged RV sleeve), monitoring post-2022 attenuation."
            ),
        },
        "causal_checks": {"trailing_trend_and_vol_invariant": bool(ok_causal)},
    }


# --------------------------------------------------------------------------- SIGNAL 4: FOMC-1


def _fomc1_trailing_vol(
    st: ModuleType,
    px_r: Any,
    ticks: pd.DataFrame,
    days: list[dt.date],
    i_entry: int,
    *,
    root: str,
) -> float:
    """Causal 20-day daily yield-bp std ending at 15:00 on ``days[i_entry]``."""
    if i_entry < 20:
        return math.nan
    rets = []
    for k in range(i_entry - 20, i_entry):
        h = st.hold(px_r, ticks, days, days[k], days[k + 1])
        if h is None:
            return math.nan
        rets.append(float(h["gross_pbps"]) / DURATION[root])
    return float(np.std(rets, ddof=1))


def run_fomc1(  # noqa: PLR0912, PLR0915
    cost: dict[str, dc.DeskCost],
    tob: dict[str, dict[str, dict[str, float]]],
) -> dict[str, Any]:
    """Execute full DESK-1 review for FOMC-1 (H1 drift and H2 statement vs press conference)."""
    st = import_study("FOMC-1", "claude")
    days = st.trading_days()
    idx = {d: i for i, d in enumerate(days)}
    ev = st.fomc_events()
    sched = st.scheduled_index(ev, idx)
    ticks = st.tick_table()
    px = {r: st.Prices(r) for r in ROOTS}
    me_days = st.month_end_days(days)
    tob_calm = {r: tob["calm_850_905"][r]["cap_25pct_dv01_k"] for r in ROOTS}
    tob_event = {r: tob["all_release_831_832"][r]["cap_25pct_dv01_k"] for r in ROOTS}
    per_year_h1 = 8.0

    # H1 primary + ZT 20d trend + trailing vols
    zn_h1 = st.h1_rows(
        sched, days, px["ZN"], ticks, st.H1_WINDOWS[st.PRIMARY_WINDOW], me_days=me_days
    )
    zn_h1["gross_bp"] = zn_h1["gross_pbps"] / DURATION["ZN"]
    zn_h1["cost_bp"] = zn_h1["cost_pbps"] / DURATION["ZN"]
    zn_h1["net_bp"] = zn_h1["net_pbps"] / DURATION["ZN"]
    zn_h1["zt_trend_pbps"] = [
        st.zt_trend(px["ZT"], ticks, days, idx[d]) if isinstance(d, dt.date) else math.nan
        for d in zn_h1["entry_day"]
    ]
    zn_h1["zt_trend_up"] = zn_h1["zt_trend_pbps"].map(
        lambda v: v > 0 if math.isfinite(v) else np.nan
    )
    vol_map: dict[str, dict[dt.date, float]] = {r: {} for r in ROOTS}
    for _, row in zn_h1.iterrows():
        d_in = row["entry_day"]
        if isinstance(d_in, dt.date):
            for r in ROOTS:
                vol_map[r][row["date"]] = _fomc1_trailing_vol(
                    st, px[r], ticks, days, idx[d_in], root=r
                )

    # H2 press conference base
    pcs = sched[(sched["press_conference_et"] != "") & sched["window"].notna()].copy()
    h2_mv_60 = {r: st.h2_moves(pcs, days, px[r], ticks, 60) for r in st.H2_ROOTS}
    h2_zn_reg = st.h2_trades(h2_mv_60["ZN"], "regime")
    h2_zn_reg["gross_bp"] = h2_zn_reg["gross_pbps"] / DURATION["ZN"]
    h2_zn_reg["cost_bp"] = h2_zn_reg["cost_pbps"] / DURATION["ZN"]
    h2_zn_reg["net_bp"] = h2_zn_reg["net_pbps"] / DURATION["ZN"]

    # 1. Primary re-pricing (H1 primary AND H2 primary) at 1k and 10k DV01
    primary_out: dict[str, Any] = {"H1_primary_ZN": {}, "H2_primary_ZN": {}}
    for sz_lbl, k_sz in (("desk_1k", 1.0), ("desk_10k", 10.0), ("research_cost", -1.0)):
        w1: dict[str, Any] = {}
        w2: dict[str, Any] = {}
        for w in ("development", "validation"):
            s1 = zn_h1[zn_h1["window"] == w].dropna(subset=["gross_bp"])
            n1 = s1["net_bp"] if k_sz < 0 else s1["gross_bp"] - cost["ZN"].round_trip_bp(k_sz)
            w1[w] = series_stats(n1, per_year=per_year_h1, duration_pbps=DURATION["ZN"])
            s2 = h2_zn_reg[h2_zn_reg["window"] == w].dropna(subset=["gross_bp"])
            n2 = s2["net_bp"] if k_sz < 0 else s2["gross_bp"] - cost["ZN"].round_trip_bp(k_sz)
            py2 = 4.0 if w == "development" else 8.0
            w2[w] = series_stats(n2, per_year=py2, duration_pbps=DURATION["ZN"])
        primary_out["H1_primary_ZN"][sz_lbl] = w1
        primary_out["H2_primary_ZN"][sz_lbl] = w2

    # 2a. Pre-registered H1 (35 grid + 4 conditioners = 39) + H2 (45 grid + 2 lookbacks = 47) = 86
    cache_h1: dict[tuple[str, str], pd.DataFrame] = {}
    for r in ROOTS:
        for wname, win_t in st.H1_WINDOWS.items():
            x = st.h1_rows(sched, days, px[r], ticks, win_t)
            if r == "TN":
                x = x[pd.to_datetime(x["date"]).dt.date >= st.TN_FROM]
            x["gross_bp"] = x["gross_pbps"] / DURATION[r]
            x["cost_bp"] = x["cost_pbps"] / DURATION[r]
            x["net_bp"] = x["net_pbps"] / DURATION[r]
            cache_h1[(r, wname)] = x.reset_index(drop=True)

    variants: list[dict[str, Any]] = []
    store: dict[str, dict[str, Any]] = {}
    n_meet_dev = max(int((zn_h1["window"] == "development").sum()), 1)
    n_meet_val = max(int((zn_h1["window"] == "validation").sum()), 1)

    for wname in st.H1_WINDOWS:
        for r in ROOTS:
            x = cache_h1[(r, wname)].dropna(subset=["gross_bp"])
            c1k = cost[r].round_trip_bp(1.0)
            vid = f"prereg_H1_{r}_{wname}"
            rec: dict[str, Any] = {
                "id": vid,
                "family": "prereg_H1_grid",
                "contract": r,
                "window_span": wname,
            }
            for w in ("development", "validation"):
                sub = x[x["window"] == w]
                rec[w] = series_stats(sub["gross_bp"] - c1k, per_year=per_year_h1)
            variants.append(rec)
            store[vid] = {
                "df": x,
                "legs": [LegSpec(r, 1.0, 2)],
                "regime": "calm",
                "py": {"development": 8.0, "validation": 8.0},
            }
        # Basket4
        b_legs = [LegSpec(r, 0.25, 2) for r in BASKET4]
        c_b_1k = portfolio_cost_bp(b_legs, cost, 1.0)
        bx = st.basket({r: cache_h1[(r, wname)] for r in BASKET4})
        bx["gross_bp"] = bx["gross_pbps"]
        bx["cost_bp"] = bx["cost_pbps"]
        vid = f"prereg_H1_basket4_{wname}"
        rec = {"id": vid, "family": "prereg_H1_grid", "contract": "basket4", "window_span": wname}
        for w in ("development", "validation"):
            sub = bx[bx["window"] == w]
            rec[w] = series_stats(sub["gross_bp"] - c_b_1k, per_year=per_year_h1)
        variants.append(rec)
        store[vid] = {
            "df": bx,
            "legs": b_legs,
            "regime": "calm",
            "py": {"development": 8.0, "validation": 8.0},
        }

    # H1 4 conditioners
    c_zn_1k = cost["ZN"].round_trip_bp(1.0)
    h1_conds = [
        ("prereg_HF1_sep", zn_h1[zn_h1["sep"].astype(bool)]),
        ("prereg_HF2_press_conf", zn_h1[zn_h1["press_conference"].astype(bool)]),
        ("prereg_HF3_zt_trend_up", zn_h1[zn_h1["zt_trend_up"] == True]),  # noqa: E712
        ("prereg_HF4_month_end_overlap", zn_h1[zn_h1["month_end_overlap"].astype(bool)]),
    ]
    for vid, sub_df in h1_conds:
        sub_c = sub_df.dropna(subset=["gross_bp"])
        rec = {"id": vid, "family": "prereg_H1_conditioner"}
        py_m = {}
        for w, nt in (("development", n_meet_dev), ("validation", n_meet_val)):
            s = sub_c[sub_c["window"] == w]
            py = 8.0 * len(s) / nt
            py_m[w] = py
            rec[w] = series_stats(s["gross_bp"] - c_zn_1k, per_year=py)
        variants.append(rec)
        store[vid] = {"df": sub_c, "legs": [LegSpec("ZN", 1.0, 2)], "regime": "calm", "py": py_m}

    # Pre-registered H2 47 variants at desk 1k
    for r in st.H2_ROOTS:
        c1k = cost[r].round_trip_bp(1.0)
        for ex_m in st.H2_EXITS:
            mv = h2_mv_60[r] if ex_m == 60 else st.h2_moves(pcs, days, px[r], ticks, ex_m)
            for rule in ("regime", "follow", "fade"):
                tr = st.h2_trades(mv, rule, regime_src=h2_mv_60[r])
                if tr.empty:
                    continue
                tr["gross_bp"] = tr["gross_pbps"] / DURATION[r]
                tr["cost_bp"] = tr["cost_pbps"] / DURATION[r]
                vid = f"prereg_H2_{r}_{rule}_P{ex_m}"
                rec = {
                    "id": vid,
                    "family": "prereg_H2_grid",
                    "contract": r,
                    "rule": rule,
                    "exit_min": ex_m,
                }
                py_m = {}
                for w, nt in (("development", n_meet_dev), ("validation", n_meet_val)):
                    s = tr[tr["window"] == w]
                    py = 8.0 * len(s) / nt
                    py_m[w] = py
                    rec[w] = series_stats(s["gross_bp"] - c1k, per_year=py)
                variants.append(rec)
                store[vid] = {"df": tr, "legs": [LegSpec(r, 1.0, 2)], "regime": "event", "py": py_m}
    for lb in (4, 12):
        tr = st.h2_trades(h2_mv_60["ZN"], "regime", lookback=lb, regime_src=h2_mv_60["ZN"])
        tr["gross_bp"] = tr["gross_pbps"] / DURATION["ZN"]
        tr["cost_bp"] = tr["cost_pbps"] / DURATION["ZN"]
        vid = f"prereg_H2_ZN_regime_P60_lb{lb}"
        rec = {"id": vid, "family": "prereg_H2_grid", "contract": "ZN", "lookback": lb}
        py_m = {}
        for w, nt in (("development", n_meet_dev), ("validation", n_meet_val)):
            s = tr[tr["window"] == w]
            py = 8.0 * len(s) / nt
            py_m[w] = py
            rec[w] = series_stats(s["gross_bp"] - c_zn_1k, per_year=py)
        variants.append(rec)
        store[vid] = {"df": tr, "legs": [LegSpec("ZN", 1.0, 2)], "regime": "event", "py": py_m}

    # 2b. Pre-declared 30 NEW FOMC-1 variants
    declared_new: list[str] = []

    def add_fomc(
        vid: str,
        desc: str,
        df_in: pd.DataFrame,
        legs: list[LegSpec],
        *,
        regime: str = "calm",
        h_group: str = "H1",
    ) -> None:
        declared_new.append(f"{vid}: {desc}")
        df_c = df_in.dropna(subset=["gross_bp"]).copy()
        c_1k = portfolio_cost_bp(legs, cost, 1.0)
        rec: dict[str, Any] = {"id": vid, "family": f"new_30_{h_group}", "description": desc}
        py_m: dict[str, float] = {}
        for w, nt in (("development", n_meet_dev), ("validation", n_meet_val)):
            sub = df_c[df_c["window"] == w]
            py = 8.0 * len(sub) / nt
            py_m[w] = py
            net_s = sub["desk_net_bp"] if "desk_net_bp" in sub else sub["gross_bp"] - c_1k
            rec[w] = series_stats(net_s, per_year=py)
        variants.append(rec)
        store[vid] = {"df": df_c, "legs": legs, "regime": regime, "py": py_m}

    def join_h1(rw: list[tuple[str, float]], wname: str) -> pd.DataFrame:
        parts = []
        for r, _ in rw:
            s = cache_h1[(r, wname)].set_index("date")[["window", "gross_bp", "cost_bp"]]
            parts.append(s.rename(columns={"gross_bp": f"g_{r}", "cost_bp": f"c_{r}"}))
        j = (
            parts[0][["window", f"g_{rw[0][0]}", f"c_{rw[0][0]}"]]
            .join(
                [p[[f"g_{r}", f"c_{r}"]] for p, (r, _) in zip(parts[1:], rw[1:], strict=True)],
                how="inner",
            )
            .dropna()
            .reset_index()
        )
        j["gross_bp"] = sum(w * j[f"g_{r}"] for r, w in rw)
        j["cost_bp"] = sum(abs(w) * j[f"c_{r}"] for r, w in rw)
        return j

    # Block A (6): H1 multi-contract baskets + inv-vol
    add_fomc(
        "h1_basket_front_ZT_ZF_T1_T1",
        "Equal-DV01 ZT+ZF, T-1..T+1",
        join_h1([("ZT", 0.5), ("ZF", 0.5)], "T-1..T+1"),
        [LegSpec("ZT", 0.5, 2), LegSpec("ZF", 0.5, 2)],
    )
    add_fomc(
        "h1_basket_belly_ZT_ZF_ZN_T1_T1",
        "Equal-DV01 ZT+ZF+ZN, T-1..T+1",
        join_h1([("ZT", 1 / 3), ("ZF", 1 / 3), ("ZN", 1 / 3)], "T-1..T+1"),
        [LegSpec(r, 1 / 3, 2) for r in ("ZT", "ZF", "ZN")],
    )
    add_fomc(
        "h1_basket_all5_T1_T1",
        "Equal-DV01 ZT/ZF/ZN/ZB/UB, T-1..T+1",
        join_h1([(r, 0.2) for r in BASKET5], "T-1..T+1"),
        [LegSpec(r, 0.2, 2) for r in BASKET5],
    )
    # 4. inv-vol all5
    j5 = join_h1([(r, 0.2) for r in BASKET5], "T-1..T+1").set_index("date")
    for r in BASKET5:
        j5[f"v_{r}"] = pd.Series(j5.index).map(vol_map[r]).to_numpy()
    j5 = j5.dropna()
    inv5 = 1.0 / j5[[f"v_{r}" for r in BASKET5]].clip(lower=1e-4)
    w5 = inv5.div(inv5.sum(axis=1), axis=0)
    j5["gross_bp"] = sum(w5[f"v_{r}"] * j5[f"g_{r}"] for r in BASKET5)
    j5["cost_bp"] = sum(w5[f"v_{r}"] * j5[f"c_{r}"] for r in BASKET5)
    desk_c5 = np.zeros(len(j5), dtype=float)
    for idx_i in range(len(j5)):
        desk_c5[idx_i] = sum(
            float(w5[f"v_{r}"].iloc[idx_i]) * cost[r].round_trip_bp(float(w5[f"v_{r}"].iloc[idx_i]))
            for r in BASKET5
        )
    j5["desk_net_bp"] = j5["gross_bp"] - desk_c5
    dev_m5 = j5["window"] == "development"
    add_fomc(
        "h1_basket_all5_invvol_T1_T1",
        "Causal inv-20d-vol ZT/ZF/ZN/ZB/UB, T-1..T+1",
        j5.reset_index(),
        [LegSpec(r, float(w5.loc[dev_m5, f"v_{r}"].mean()), 2) for r in BASKET5],
    )
    add_fomc(
        "h1_basket_all5_T1_T",
        "Equal-DV01 ZT/ZF/ZN/ZB/UB, T-1..T",
        join_h1([(r, 0.2) for r in BASKET5], "T-1..T"),
        [LegSpec(r, 0.2, 2) for r in BASKET5],
    )
    add_fomc(
        "h1_basket_all5_T_T1",
        "Equal-DV01 ZT/ZF/ZN/ZB/UB, T..T+1",
        join_h1([(r, 0.2) for r in BASKET5], "T..T+1"),
        [LegSpec(r, 0.2, 2) for r in BASKET5],
    )

    # Block B (6): H1 curve & fly spreads (DV01-neutral)
    fomc_spreads = [
        (
            "h1_curve_flat_2s10s_T1_T1",
            "Long ZN / short ZT, T-1..T+1",
            [("ZN", 1.0), ("ZT", -1.0)],
            "T-1..T+1",
        ),
        (
            "h1_curve_flat_2s30s_T1_T1",
            "Long UB / short ZT, T-1..T+1",
            [("UB", 1.0), ("ZT", -1.0)],
            "T-1..T+1",
        ),
        (
            "h1_curve_flat_5s30s_T1_T1",
            "Long UB / short ZF, T-1..T+1",
            [("UB", 1.0), ("ZF", -1.0)],
            "T-1..T+1",
        ),
        (
            "h1_curve_flat_2s10s_T_T1",
            "Long ZN / short ZT, T..T+1",
            [("ZN", 1.0), ("ZT", -1.0)],
            "T..T+1",
        ),
        (
            "h1_curve_flat_2s30s_T_T1",
            "Long UB / short ZT, T..T+1",
            [("UB", 1.0), ("ZT", -1.0)],
            "T..T+1",
        ),
        (
            "h1_fly_2s10s30s_belly_T1_T1",
            "Long ZN vs 0.5 ZT + 0.5 UB fly, T-1..T+1",
            [("ZN", 1.0), ("ZT", -0.5), ("UB", -0.5)],
            "T-1..T+1",
        ),
    ]
    for vid, desc, rw, wn in fomc_spreads:
        add_fomc(vid, desc, join_h1(rw, wn), [LegSpec(r, w, 2) for r, w in rw])

    # Block C (6): H1 pre-statement, post-statement, and 16:00 sub-windows
    def build_pre_stmt(root: str, entry_offset: int) -> pd.DataFrame:
        rows = []
        for _, e in sched.dropna(subset=["i"]).iterrows():
            i_t, w_n = int(e["i"]), e["window"]
            if w_n is None or i_t + entry_offset < 0:
                continue
            d_in, d_out = days[i_t + entry_offset], days[i_t]
            if st.window_of(d_in) != w_n or st.window_of(d_out) != w_n:
                continue
            s10 = st.shift_hm(str(e["statement_et"]), -10)
            h = st.hold(px[root], ticks, days, d_in, d_out, "15:00", s10)
            if h:
                rows.append(
                    {
                        "date": e["date"],
                        "window": w_n,
                        "gross_bp": float(h["gross_pbps"]) / DURATION[root],
                        "cost_bp": float(h["cost_pbps"]) / DURATION[root],
                    }
                )
        return pd.DataFrame(rows)

    add_fomc(
        "h1_ZN_pre_stmt_T1_to_Sm10",
        "Long ZN 15:00 T-1 to S-10m (pure pre-FOMC drift)",
        build_pre_stmt("ZN", -1),
        [LegSpec("ZN", 1.0, 2)],
    )
    add_fomc(
        "h1_ZF_pre_stmt_T1_to_Sm10",
        "Long ZF 15:00 T-1 to S-10m (pure pre-FOMC drift)",
        build_pre_stmt("ZF", -1),
        [LegSpec("ZF", 1.0, 2)],
    )
    pre_b4 = [
        build_pre_stmt(r, -1)
        .set_index("date")
        .rename(columns={"gross_bp": f"g_{r}", "cost_bp": f"c_{r}"})
        for r in BASKET4
    ]
    pb4_j = (
        pre_b4[0][["window", "g_ZF", "c_ZF"]]
        .join(
            [p[[f"g_{r}", f"c_{r}"]] for p, r in zip(pre_b4[1:], BASKET4[1:], strict=True)],
            how="inner",
        )
        .dropna()
        .reset_index()
    )
    pb4_j["gross_bp"] = pb4_j[[f"g_{r}" for r in BASKET4]].mean(axis=1)
    pb4_j["cost_bp"] = pb4_j[[f"c_{r}" for r in BASKET4]].mean(axis=1)
    add_fomc(
        "h1_basket4_pre_stmt_T1_to_Sm10",
        "Equal-DV01 basket4 15:00 T-1 to S-10m",
        pb4_j,
        [LegSpec(r, 0.25, 2) for r in BASKET4],
    )
    add_fomc(
        "h1_ZN_pre_2d_T2_to_Sm10",
        "Long ZN 15:00 T-2 to S-10m (2d pre-statement)",
        build_pre_stmt("ZN", -2),
        [LegSpec("ZN", 1.0, 2)],
    )
    post_t1 = st.h1_rows(sched, days, px["ZN"], ticks, (0, 1))
    post_t1["gross_bp"] = post_t1["gross_pbps"] / DURATION["ZN"]
    post_t1["cost_bp"] = post_t1["cost_pbps"] / DURATION["ZN"]
    add_fomc(
        "h1_ZN_post_stmt_T15_to_Tp1_15",
        "Long ZN 15:00 T to 15:00 T+1 (post-statement only)",
        post_t1,
        [LegSpec("ZN", 1.0, 2)],
    )
    zn_16 = st.h1_rows(sched, days, px["ZN"], ticks, (-2, 1), hm="16:00")
    zn_16["gross_bp"] = zn_16["gross_pbps"] / DURATION["ZN"]
    zn_16["cost_bp"] = zn_16["cost_pbps"] / DURATION["ZN"]
    add_fomc("h1_ZN_T1_T1_1600", "Long ZN 16:00 T-2 to 16:00 T+1", zn_16, [LegSpec("ZN", 1.0, 2)])

    # Block D (6): H1 known-at-entry filters, vol-scaling, no-BLS-collision
    tr_map = dict(zip(zn_h1["date"], zn_h1["zt_trend_up"], strict=True))
    add_fomc(
        "h1_ZN_T1_T1_zt_trend_up",
        "ZN T-1..T+1 when 20d ZT trend > 0 (merged R2 refinement)",
        zn_h1[zn_h1["zt_trend_up"].eq(True)],
        [LegSpec("ZN", 1.0, 2)],
    )
    b4_t1 = st.basket({r: cache_h1[(r, "T-1..T+1")] for r in BASKET4})
    b4_t1["gross_bp"] = b4_t1["gross_pbps"]
    b4_t1["cost_bp"] = b4_t1["cost_pbps"]
    b4_t1["zt_trend_up"] = b4_t1["date"].map(tr_map)
    add_fomc(
        "h1_basket4_T1_T1_zt_trend_up",
        "Equal-DV01 basket4 T-1..T+1 when 20d ZT trend > 0",
        b4_t1[b4_t1["zt_trend_up"].eq(True)],
        [LegSpec(r, 0.25, 2) for r in BASKET4],
    )
    zf_t1 = cache_h1[("ZF", "T-1..T+1")].copy()
    zf_t1["zt_trend_up"] = zf_t1["date"].map(tr_map)
    add_fomc(
        "h1_ZF_T1_T1_zt_trend_up",
        "ZF T-1..T+1 when 20d ZT trend > 0",
        zf_t1[zf_t1["zt_trend_up"].eq(True)],
        [LegSpec("ZF", 1.0, 2)],
    )
    # Vol-scaled ZN and basket4
    zn_vs = zn_h1.dropna(subset=["gross_bp"]).copy()
    zn_vs["v"] = zn_vs["date"].map(vol_map["ZN"])
    zn_vs = zn_vs.dropna(subset=["v"])
    med_v = zn_vs["v"].shift(1).expanding(min_periods=6).median()
    sc_zn = (med_v / zn_vs["v"]).clip(0.5, 2.0).fillna(1.0)
    zn_vs["gross_bp"] = sc_zn * zn_vs["gross_bp"]
    zn_vs["cost_bp"] = sc_zn * zn_vs["cost_bp"]
    zn_vs["desk_net_bp"] = zn_vs["gross_bp"] - sc_zn * c_zn_1k
    add_fomc(
        "h1_ZN_T1_T1_vol_scaled",
        "ZN T-1..T+1 with causal inv-20d-vol scaling [0.5, 2.0]",
        zn_vs,
        [LegSpec("ZN", 1.0, 2)],
    )
    b4_vs = b4_t1.dropna(subset=["gross_bp"]).copy()
    b4_vs["v"] = b4_vs["date"].map(
        lambda d: float(np.mean([vol_map[r].get(d, math.nan) for r in BASKET4]))
    )
    b4_vs = b4_vs.dropna(subset=["v"])
    sc_b4 = (
        (b4_vs["v"].shift(1).expanding(min_periods=6).median() / b4_vs["v"])
        .clip(0.5, 2.0)
        .fillna(1.0)
    )
    b4_vs["gross_bp"] = sc_b4 * b4_vs["gross_bp"]
    b4_vs["cost_bp"] = sc_b4 * b4_vs["cost_bp"]
    b4_vs["desk_net_bp"] = b4_vs["gross_bp"] - sc_b4 * portfolio_cost_bp(
        [LegSpec(r, 0.25, 2) for r in BASKET4], cost, 1.0
    )
    add_fomc(
        "h1_basket4_T1_T1_vol_scaled",
        "Equal-DV01 basket4 T-1..T+1 with causal inv-vol scaling",
        b4_vs,
        [LegSpec(r, 0.25, 2) for r in BASKET4],
    )
    # 24. No BLS empsit/cpi collision on T-1, T, T+1
    bls_ev = gk112.events()
    t1_bls = set(bls_ev.loc[bls_ev["kinds"].str.contains("empsit|cpi"), "session_date"])
    no_bls_mask = []
    for _, r_h in zn_h1.iterrows():
        i_t = idx.get(r_h["date"])
        if i_t is None or i_t - 1 < 0 or i_t + 1 >= len(days):
            no_bls_mask.append(False)
            continue
        earned = {days[i_t - 1], days[i_t], days[i_t + 1]}
        no_bls_mask.append(not bool(earned & t1_bls))
    add_fomc(
        "h1_ZN_T1_T1_no_bls_collision",
        "ZN T-1..T+1 skipping meetings with NFP/CPI in earned days",
        zn_h1[pd.Series(no_bls_mask, index=zn_h1.index)],
        [LegSpec("ZN", 1.0, 2)],
    )

    # Block E (6): H1 TWAP/passive + H2 thresholds/curve/passive
    def build_h1_exec(mode: str) -> pd.DataFrame:
        rows = []
        for _, e in sched.dropna(subset=["i"]).iterrows():
            i_t, w_n = int(e["i"]), e["window"]
            if w_n is None or i_t - 2 < 0 or i_t + 1 >= len(days):
                continue
            d_in, d_out = days[i_t - 2], days[i_t + 1]
            if st.window_of(d_in) != w_n or st.window_of(d_out) != w_n:
                continue
            iid = st.contract_for(px["ZN"], d_in, d_out, days)
            if iid is None:
                continue
            if mode == "twap":
                p0, sym = _m1_twap_price(
                    px["ZN"], d_in, iid, "14:00", "15:00", clock_fn=st.clock_utc
                )
                p1, _ = _m1_twap_price(
                    px["ZN"], d_out, iid, "14:00", "15:00", clock_fn=st.clock_utc
                )
            else:
                p0, sym, _ = _m1_passive_chase_price(
                    px["ZN"],
                    ticks,
                    d_in,
                    iid,
                    hm_a="14:00",
                    hm_b="15:00",
                    direction=1.0,
                    tick_fn=st.tick_on,
                    clock_fn=st.clock_utc,
                )
                p1, _, _ = _m1_passive_chase_price(
                    px["ZN"],
                    ticks,
                    d_out,
                    iid,
                    hm_a="14:00",
                    hm_b="15:00",
                    direction=-1.0,
                    tick_fn=st.tick_on,
                    clock_fn=st.clock_utc,
                )
            if p0 > 0 and p1 > 0 and sym is not None:
                c_pbps = st.cost_pbps(px["ZN"], ticks, iid, sym, d_in, p0)
                r_pbps = 1e4 * (p1 - p0) / p0
                rows.append(
                    {
                        "date": e["date"],
                        "window": w_n,
                        "gross_bp": r_pbps / DURATION["ZN"],
                        "cost_bp": c_pbps / DURATION["ZN"],
                    }
                )
        return pd.DataFrame(rows)

    add_fomc(
        "h1_twap_ZN_T1_T1_14_15",
        "ZN T-1..T+1, 60m TWAP 14:00-15:00 entry & exit",
        build_h1_exec("twap"),
        [LegSpec("ZN", 1.0, 2)],
    )
    add_fomc(
        "h1_passive_chase_ZN_T1_T1_14_15",
        "ZN T-1..T+1, passive 1t better 14:00-15:00 else chase",
        build_h1_exec("passive"),
        [LegSpec("ZN", 1.0, 2)],
    )

    # 27-28. H2 big statement move follow / fade
    h2_fol = st.h2_trades(h2_mv_60["ZN"], "follow")
    h2_fol["gross_bp"] = h2_fol["gross_pbps"] / DURATION["ZN"]
    h2_fol["cost_bp"] = h2_fol["cost_pbps"] / DURATION["ZN"]
    h2_fad = st.h2_trades(h2_mv_60["ZN"], "fade")
    h2_fad["gross_bp"] = h2_fad["gross_pbps"] / DURATION["ZN"]
    h2_fad["cost_bp"] = h2_fad["cost_pbps"] / DURATION["ZN"]
    add_fomc(
        "h2_ZN_follow_P60_big_stmt",
        "H2 ZN follow P->P+60 when |m_S| >= 15 pbps",
        h2_fol[h2_fol["m_s_pbps"].abs() >= 15.0],
        [LegSpec("ZN", 1.0, 2)],
        regime="event",
        h_group="H2",
    )
    add_fomc(
        "h2_ZN_fade_P60_big_stmt",
        "H2 ZN fade P->P+60 when |m_S| >= 15 pbps",
        h2_fad[h2_fad["m_s_pbps"].abs() >= 15.0],
        [LegSpec("ZN", 1.0, 2)],
        regime="event",
        h_group="H2",
    )

    # 29. H2 2s10s curve slope regime
    m_zn = h2_mv_60["ZN"].dropna(subset=["m_s_pbps", "r_p_pbps"])
    m_zt = h2_mv_60["ZT"].dropna(subset=["m_s_pbps", "r_p_pbps"])
    mj = m_zn[["date", "window", "m_s_pbps", "r_p_pbps", "cost_pbps"]].merge(
        m_zt[["date", "m_s_pbps", "r_p_pbps", "cost_pbps"]],
        on="date",
        suffixes=("_zn", "_zt"),
        how="inner",
    )
    mj["m_s_pbps"] = mj["m_s_pbps_zn"] / DURATION["ZN"] - mj["m_s_pbps_zt"] / DURATION["ZT"]
    mj["r_p_pbps"] = mj["r_p_pbps_zn"] / DURATION["ZN"] - mj["r_p_pbps_zt"] / DURATION["ZT"]
    mj["cost_pbps"] = mj["cost_pbps_zn"] / DURATION["ZN"] + mj["cost_pbps_zt"] / DURATION["ZT"]
    mj["contract"] = "ZN-ZT"
    h2_sp = st.h2_trades(mj, "regime")
    h2_sp["gross_bp"] = h2_sp["gross_pbps"]
    h2_sp["cost_bp"] = h2_sp["cost_pbps"]
    add_fomc(
        "h2_curve_2s10s_regime_P60",
        "H2 DV01-neutral ZN-ZT slope regime rule P->P+60",
        h2_sp,
        [LegSpec("ZN", 1.0, 2), LegSpec("ZT", -1.0, 2)],
        regime="event",
        h_group="H2",
    )

    # 30. H2 ZN regime with 5m passive-chase entry
    reg_pos_map = dict(zip(h2_zn_reg["date"], h2_zn_reg["position"], strict=True))
    p30_rows = []
    for _, e in pcs.iterrows():
        d = e["date"]
        pos = reg_pos_map.get(d)
        if pos is None:
            continue
        p_hm = str(e["press_conference_et"])
        iid = st.contract_for(px["ZN"], d, d, days)
        if iid is None:
            continue
        p0, sym, _ = _m1_passive_chase_price(
            px["ZN"],
            ticks,
            d,
            iid,
            hm_a=p_hm,
            hm_b=st.shift_hm(p_hm, 5),
            direction=float(pos),
            tick_fn=st.tick_on,
            clock_fn=st.clock_utc,
        )
        p1, _ = px["ZN"].at(d, iid, st.shift_hm(p_hm, 60))
        if p0 > 0 and p1 > 0 and sym is not None:
            c_pbps = st.cost_pbps(px["ZN"], ticks, iid, sym, d, p0)
            g_pbps = float(pos) * 1e4 * (p1 - p0) / p0
            p30_rows.append(
                {
                    "date": d,
                    "window": st.window_of(d),
                    "gross_bp": g_pbps / DURATION["ZN"],
                    "cost_bp": c_pbps / DURATION["ZN"],
                }
            )
    add_fomc(
        "h2_passive_chase_ZN_regime_P60_W5",
        "H2 ZN regime, passive 1t better 5m else chase at P+5",
        pd.DataFrame(p30_rows),
        [LegSpec("ZN", 1.0, 2)],
        regime="event",
        h_group="H2",
    )

    assert len(declared_new) == 30, f"expected 30 new FOMC-1 variants, got {len(declared_new)}"
    mt_all = apply_multiple_testing(variants)
    # Also compute H1-only multiple testing summary (excluding H2)
    h1_only = [v for v in variants if "H2" not in str(v["family"])]
    p1_h1 = [p_one_sided(float(v["development"].get("nw_t", math.nan))) for v in h1_only]
    h1_holm = holm_adjust(p1_h1)
    h1_srs = np.array(
        [float(v["development"].get("sharpe_trade", math.nan)) for v in h1_only], float
    )
    var_h1 = float(np.nanvar(h1_srs, ddof=1))

    elig = [
        v
        for v in variants
        if int(v["development"].get("n_events", 0)) >= MIN_DEV_TRADES_SELECT
        and math.isfinite(float(v["development"].get("nw_t", math.nan)))
    ]
    elig_h1 = [v for v in elig if "H2" not in str(v["family"])]
    elig_h2 = [v for v in elig if "H2" in str(v["family"])]
    best_t = max(elig_h1, key=lambda v: float(v["development"]["nw_t"]))
    best_h2_t = max(elig_h2, key=lambda v: float(v["development"]["nw_t"]))

    def size_fomc_variant(vid: str, tob_map: dict[str, float] | None) -> dict[str, Any]:
        meta = store[vid]
        df = meta["df"]
        d_df = df[df["window"] == "development"]
        v_df = df[df["window"] == "validation"]
        return optimize_portfolio_size(
            d_df["gross_bp"].to_numpy(float),
            meta["legs"],
            cost,
            per_year=meta["py"]["development"],
            tob_caps=tob_map,
            val_gross_bp=v_df["gross_bp"].to_numpy(float),
            val_per_year=meta["py"]["validation"],
        )

    best_usd_v = best_t
    best_usd_val = -math.inf
    for v in elig_h1:
        if float(v["development"].get("mean_net_bp", -1.0)) <= 0:
            continue
        tcap = tob_calm if store[str(v["id"])]["regime"] == "calm" else tob_event
        sz = size_fomc_variant(str(v["id"]), tcap)
        ann = float(sz.get("expected_usd_per_year_dev", 0.0))
        if ann > best_usd_val:
            best_usd_val = ann
            best_usd_v = v

    def exec_stress_fomc(vid: str) -> dict[str, Any]:
        meta = store[vid]
        df = meta["df"]
        legs = meta["legs"]
        tcap = tob_calm if meta["regime"] == "calm" else tob_event
        sz = size_fomc_variant(vid, tcap)
        k_use = max(float(sz.get("order_dv01_k", 1.0)), 1.0)
        c1k = portfolio_cost_bp(legs, cost, 1.0)
        ck = portfolio_cost_bp(legs, cost, k_use)
        out_s: dict[str, Any] = {}
        for w in ("development", "validation"):
            sub = df[df["window"] == w]
            py = meta["py"][w]
            g = sub["gross_bp"].to_numpy(float)
            c_res = sub["cost_bp"].to_numpy(float)
            c_mixed = 0.5 * ck + 0.5 * c_res
            out_s[w] = {
                "desk_1k": series_stats(g - c1k, per_year=py),
                "desk_at_depth_size": series_stats(g - ck, per_year=py),
                "mixed_one_aggr_side": series_stats(g - c_mixed, per_year=py),
                "crossing_1tick_rt": series_stats(g - c_res, per_year=py),
                "crossing_1_5tick_rt": series_stats(g - 1.5 * c_res, per_year=py),
            }
        return out_s

    best_id = str(best_t["id"])
    best_h2_id = str(best_h2_t["id"])
    best_usd_id = str(best_usd_v["id"])
    best_t_df = store[best_id]["df"]
    best_c_1k = portfolio_cost_bp(store[best_id]["legs"], cost, 1.0)
    conc_best = {
        w: concentration_lines(
            best_t_df[best_t_df["window"] == w].set_index("date")["gross_bp"] - best_c_1k
        )
        for w in ("development", "validation")
    }
    top10_dev = sorted(elig, key=lambda v: float(v["development"]["nw_t"]), reverse=True)[:10]

    vf_by_id = {str(v["id"]): v for v in variants}
    notable_fomc = {
        "all_meeting_ZN_T1_T": {
            "variant": vf_by_id["prereg_H1_ZN_T-1..T"],
            "sizing_fitted_cap": size_fomc_variant("prereg_H1_ZN_T-1..T", None),
            "sizing_depth_cap_25pct": size_fomc_variant("prereg_H1_ZN_T-1..T", tob_calm),
            "execution_realism": exec_stress_fomc("prereg_H1_ZN_T-1..T"),
        },
        "all_meeting_basket_all5_T1_T": {
            "variant": vf_by_id["h1_basket_all5_T1_T"],
            "sizing_fitted_cap": size_fomc_variant("h1_basket_all5_T1_T", None),
            "sizing_depth_cap_25pct": size_fomc_variant("h1_basket_all5_T1_T", tob_calm),
            "execution_realism": exec_stress_fomc("h1_basket_all5_T1_T"),
        },
        "trend_filtered_ZN_T1_T1": {
            "variant": vf_by_id["h1_ZN_T1_T1_zt_trend_up"],
            "sizing_fitted_cap": size_fomc_variant("h1_ZN_T1_T1_zt_trend_up", None),
            "sizing_depth_cap_25pct": size_fomc_variant("h1_ZN_T1_T1_zt_trend_up", tob_calm),
            "execution_realism": exec_stress_fomc("h1_ZN_T1_T1_zt_trend_up"),
        },
    }

    return {
        "signal": "FOMC-1",
        "primary_desk_cost": primary_out,
        "n_prereg_variants": len(
            [v for v in variants if not str(v["family"]).startswith("new_30")]
        ),
        "n_new_variants": len(declared_new),
        "n_total_variants": len(variants),
        "declared_new_variants": declared_new,
        "multiple_testing": mt_all,
        "multiple_testing_h1_only": {
            "n_h1_variants": len(h1_only),
            "var_trial_sharpes": var_h1,
            "n_holm_one_sided_lt_005": int(sum(1 for a in h1_holm if a < 0.05)),
            "best_h1_dsr": deflated_sharpe(
                float(best_t["development"]["sharpe_trade"]),
                int(best_t["development"]["n_events"]),
                len(h1_only),
                float(best_t["development"]["skew"]),
                float(best_t["development"]["kurt_pearson"]),
                var_trials=var_h1,
            ),
        },
        "top10_development": top10_dev,
        "variants_all": variants,
        "best_by_t": {
            "variant": best_t,
            "concentration_desk_1k": conc_best,
            "sizing_fitted_cap": size_fomc_variant(best_id, None),
            "sizing_depth_cap_25pct": size_fomc_variant(
                best_id, tob_calm if store[best_id]["regime"] == "calm" else tob_event
            ),
            "execution_realism": exec_stress_fomc(best_id),
        },
        "best_by_annual_usd": {
            "variant": best_usd_v,
            "sizing_fitted_cap": size_fomc_variant(best_usd_id, None),
            "sizing_depth_cap_25pct": size_fomc_variant(
                best_usd_id, tob_calm if store[best_usd_id]["regime"] == "calm" else tob_event
            ),
            "execution_realism": exec_stress_fomc(best_usd_id),
        },
        "best_h2_by_t": {
            "variant": best_h2_t,
            "sizing_fitted_cap": size_fomc_variant(best_h2_id, None),
            "sizing_depth_cap_25pct": size_fomc_variant(best_h2_id, tob_event),
            "execution_realism": exec_stress_fomc(best_h2_id),
        },
        "notable_designs": notable_fomc,
        "verdict": {
            "h1_makes_money_at_desk_cost": "maybe",
            "h2_makes_money_at_desk_cost": "no",
            "summary": (
                "H1 (FOMC-window drift) is positive across dev (t=1.15), val (t=1.11), and "
                "published holdout (t=1.29, +22.53 pbps at desk 1k) with calm 15:00 fills that "
                "easily realize desk cost. However, 0/116 variants pass Holm, power is low at 8 "
                "meetings/yr (annual P&L SD is 1.3x-3.8x expected P&L), and returns concentrate "
                "in easing pivots (2011-08, 2023-12, 2024; 2025 flat, 2026 negative). H2 "
                "(statement vs press conference) is dead even at desk cost (primary val "
                "-1.30 pbps; best dev H2 loses -0.83 bp on val after the 2022 correlation flip)."
            ),
            "confirmation_required": (
                "Retire H2. Paper trade H1 only at small risk budget over >=16-24 fresh meetings "
                "(2-3 years) as a low-weight book-C sleeve or dovish-trend conditioner (ZN/all5 "
                "T-1..T or T-1..T+1 with ZT 20d trend filter)."
            ),
        },
        "causal_checks": st.causal_selfchecks(days, sched, pcs, px["ZN"], ticks),
    }


# --------------------------------------------------------------------------- confidentiality guard


FORBIDDEN_KEYS = (
    "c1",
    "c2",
    "c1_bp",
    "c2_bp_per_k",
    "cost1",
    "cost2",
    "cost_bp",
    "cost_pbps",
    "order_cost",
    "round_trip_bp",
    "dv01_min_k",
)


def assert_no_cost_leak(payload: dict[str, Any]) -> None:
    """Fail closed if any forbidden cost-parameter key appears anywhere in the JSON tree."""

    def _walk(obj: Any, path: str) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in FORBIDDEN_KEYS:
                    msg = f"confidential key {k!r} leaked at {path}"
                    raise ValueError(msg)
                _walk(v, f"{path}.{k}")
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                _walk(v, f"{path}[{i}]")

    _walk(payload, "$")


def main() -> int:
    """Run all four desk-cost signal reviews and write ``results.json``."""
    cost = load_desk_cost()
    tob = measure_tob_liquidity()

    print("Running GK-112...", flush=True)
    res_gk = run_gk112(cost, tob)
    print("Running AUC-1...", flush=True)
    res_auc = run_auc1(cost, tob)
    print("Running EOM-1...", flush=True)
    res_eom = run_eom1(cost, tob)
    print("Running FOMC-1...", flush=True)
    res_fomc = run_fomc1(cost, tob)

    payload: dict[str, Any] = {
        "review": "DESK-1",
        "researcher": "gemini",
        "cost_model_note": (
            "Desk realized all-in execution cost; parameters confidential and omitted."
        ),
        "units_note": (
            "_bp = yield-equivalent bp, _pbps = price bps, _usd = USD, _dv01_k = USD thousands DV01"
        ),
        "selection_rule": (
            "Primary design per signal selected strictly on development by highest NW t at 1k DV01 "
            "among variants with n_trades_dev >= 25; highest development expected annual USD P&L "
            "at depth-capped optimal size reported alongside."
        ),
        "liquidity_tob_dv01_k": tob,
        "signals": {
            "GK-112": res_gk,
            "AUC-1": res_auc,
            "EOM-1": res_eom,
            "FOMC-1": res_fomc,
        },
        "ranked_candidates": {
            "paper_trade_worth": [
                {
                    "rank": 1,
                    "signal": "EOM-1",
                    "design": (
                        "prereg_ZF_5d_1500 (core single-contract) & "
                        "prereg_basket4_5d_1500 (max-USD multi-contract)"
                    ),
                    "verdict": "yes",
                    "why": (
                        "55/104 pass Holm, positive on untouched 2022-2026 holdout (ZN & ZF 3d), "
                        "calm 14:00-15:00 TWAP/passive fills, $280k-$862k/yr val USD at 25% calm "
                        "TOB cap."
                    ),
                },
                {
                    "rank": 2,
                    "signal": "EOM-1 (front-end & RV satellites)",
                    "design": (
                        "ZT_3d_15_vol_scaled (DSR=0.950, val t=3.86) & "
                        "fly_2s5s10s_belly_long_3d_15 (Holm p=0.010, zero duration risk)"
                    ),
                    "verdict": "yes (exploratory refinement — paper trade)",
                    "why": (
                        "Unlocked specifically by desk cost; ZT vol-scaled achieves the highest "
                        "Sharpe/DSR in the entire review, and the 2s5s10s fly hedges the "
                        "bear-market drag exposed in the EOM-1 holdout."
                    ),
                },
                {
                    "rank": 3,
                    "signal": "FOMC-1 H1",
                    "design": (
                        "ZN / all5 basket over T-1..T (or pre-registered ZN T-1..T+1 with "
                        "causal ZT 20d trend filter)"
                    ),
                    "verdict": "maybe",
                    "why": (
                        "Passed untouched 2023-2026 holdout (+22.53 pbps desk 1k, t=1.29), calm "
                        "15:00 execution, but low power (8 meetings/yr, 0/116 Holm) and heavy "
                        "regime concentration in easing pivots; small risk weight only."
                    ),
                },
                {
                    "rank": 4,
                    "signal": "AUC-1 (front-end 2/3/5y only — paper-log before risking capital)",
                    "design": (
                        "pool_front_2_3_5_both_60_5_60 (2y/3y->ZT, 5y->ZF, "
                        "12:00-12:59 & 13:05-14:05)"
                    ),
                    "verdict": "maybe (skeptical)",
                    "why": (
                        "Holm p=0.0004 on dev (t=4.65), positive val (t=1.19), never tested on "
                        "the failed UB holdout — but deeply fragile to crossing 1 tick (-0.38 bp) "
                        "and threatened by post-2024 auction decay."
                    ),
                },
            ],
            "dead_at_desk_cost": [
                {
                    "signal": "GK-112 Fade",
                    "why": (
                        "Wrong sign in every root, era, and vol tercile (ZN dev -3.68 pbps "
                        "t=-2.65 at desk 1k); even passive overshoot fade loses money."
                    ),
                },
                {
                    "signal": "FOMC-1 H2 (statement vs press conference)",
                    "why": (
                        "Primary val -1.30 pbps (t=-0.40) at desk 1k; best dev H2 (ZT follow P90) "
                        "collapses to -0.83 bp (t=-1.04) on val after the 2022 correlation flip."
                    ),
                },
                {
                    "signal": "AUC-1 long-end UB (AUC-1b & 10/20/30y UB)",
                    "why": (
                        "Untouched 2024-08..2026-11 holdout gross collapsed to +0.028 bp "
                        "(t=0.12); no cost model can monetize zero gross edge."
                    ),
                },
                {
                    "signal": "GK-112C Ride (standalone Book A)",
                    "why": (
                        "0/246 pass Holm (DSR=0.122), passive entry at 08:31:01 suffers severe "
                        "adverse selection (val flips deeply negative on 1s bars), realistic "
                        "aggressive entry cuts dev t to 1.84 / val t to 0.32, and Tier-1 depth "
                        "caps capacity to ~$19k-$32k/yr. Retain only as a potential 30m "
                        "adverse-selection conditioner."
                    ),
                },
            ],
        },
    }
    assert_no_cost_leak(payload)
    OUT_JSON.write_text(json.dumps(payload, indent=1, default=str) + "\n")
    print(f"Wrote {OUT_JSON} cleanly (confidentiality check passed).", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
