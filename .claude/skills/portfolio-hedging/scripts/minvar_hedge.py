#!/usr/bin/env python3
"""Minimum-variance (OLS/Ridge/EWMA), beta, and strictly causal cross-hedging."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd


def _check_not_price_levels(arr: np.ndarray, col_names: Sequence[str]) -> None:
    """Fail closed if an input series resembles non-stationary price/yield levels."""
    if arr.shape[0] < 10:
        return
    for j, name in enumerate(col_names):
        col = arr[:, j]
        std = float(np.std(col, ddof=1))
        if std <= 0.0:
            msg = f"Zero-variance series detected in column '{name}'"
            raise ValueError(msg)
        if np.all(col > 0.0) and abs(float(np.mean(col))) / std > 5.0:
            ac1 = float(np.corrcoef(col[:-1], col[1:])[0, 1])
            if ac1 > 0.95:
                msg = (
                    f"Column '{name}' looks like a price/yield LEVEL series "
                    f"(strictly positive, mean/std > 5, lag-1 autocorr={ac1:.3f} > 0.95). "
                    "Regress returns or yield changes instead of levels."
                )
                raise ValueError(msg)


def _newey_west_se(x_mat: np.ndarray, resid: np.ndarray, max_lags: int) -> np.ndarray:
    """Compute Newey-West HAC standard errors for OLS coefficients (including intercept)."""
    n_obs = x_mat.shape[0]
    xtx_inv = np.linalg.pinv(x_mat.T @ x_mat)
    scores = x_mat * resid[:, None]
    omega = scores.T @ scores
    for lag in range(1, max_lags + 1):
        weight = 1.0 - lag / (max_lags + 1.0)
        gamma = scores[lag:].T @ scores[:-lag]
        omega += weight * (gamma + gamma.T)
    dof_scale = n_obs / max(1, n_obs - x_mat.shape[1])
    cov_beta = dof_scale * (xtx_inv @ omega @ xtx_inv)
    return np.sqrt(np.maximum(np.diag(cov_beta), 0.0))


def _ewma_covariance(data: np.ndarray, halflife: float) -> np.ndarray:
    """Compute causal exponentially weighted covariance matrix at end of sample."""
    if halflife <= 0.0:
        msg = f"ewma_halflife must be strictly positive, got {halflife}"
        raise ValueError(msg)
    n_obs = data.shape[0]
    decay = 0.5 ** (1.0 / halflife)
    exponents = np.arange(n_obs - 1, -1, -1, dtype=float)
    weights = decay**exponents
    weights /= np.sum(weights)
    mean = np.sum(data * weights[:, None], axis=0, keepdims=True)
    centered = data - mean
    eff_denom = max(1e-12, 1.0 - float(np.sum(weights**2)))
    return (centered.T * weights) @ centered / eff_denom


def _validate_minvar_inputs(
    target_ret: np.ndarray,
    hedge_rets: np.ndarray,
    method: str,
    ridge_lambda: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Validate and coerce target and hedge return arrays for minimum-variance estimation."""
    y = np.asarray(target_ret, dtype=float).reshape(-1)
    x = np.asarray(hedge_rets, dtype=float)
    if x.ndim == 1:
        x = x[:, None]
    if x.ndim != 2 or x.shape[0] != len(y):
        msg = f"Shape mismatch: target has length {len(y)}, hedges has shape {x.shape}"
        raise ValueError(msg)
    n_obs, n_hedges = x.shape
    if n_obs < max(10, n_hedges + 3):
        msg = f"Insufficient observations (T={n_obs}) for {n_hedges} hedge instruments"
        raise ValueError(msg)
    if np.isnan(y).any() or np.isnan(x).any():
        msg = "NaN values found in target or hedge return series"
        raise ValueError(msg)
    if method not in ("ols", "ridge", "ewma"):
        msg = f"method must be 'ols', 'ridge', or 'ewma', got '{method}'"
        raise ValueError(msg)
    if ridge_lambda < 0.0:
        msg = f"ridge_lambda must be non-negative, got {ridge_lambda}"
        raise ValueError(msg)
    return y, x


def estimate_minvar_hedge(
    target_ret: np.ndarray,
    hedge_rets: np.ndarray,
    *,
    hedge_names: Sequence[str] | None = None,
    method: str = "ols",
    ridge_lambda: float = 0.0,
    ewma_halflife: float = 30.0,
    nw_lags: int | None = None,
    check_levels: bool = True,
) -> dict[str, object]:
    """Estimate single- or multi-instrument minimum-variance hedge ratios.

    Sign convention: hedged_return = target_ret - hedge_rets @ h_star, so positive h_star
    means SHORT h_star units of the hedge instrument per unit of long target exposure.

    Args:
        target_ret: 1D array (T,) of target returns or P&L changes.
        hedge_rets: 1D (T,) or 2D (T, k) array of hedge instrument returns or P&L changes.
        hedge_names: Optional labels for the k hedge columns.
        method: 'ols', 'ridge', or 'ewma'.
        ridge_lambda: Non-negative scale-invariant shrinkage weight (used when method='ridge'
            or > 0 with 'ewma'/'ols').
        ewma_halflife: Half-life in periods when method='ewma'.
        nw_lags: Newey-West lag truncation for HAC standard errors (auto if None).
        check_levels: If True, reject inputs that look like non-stationary price/yield levels.

    Returns:
        Dictionary with hedge ratios, HAC standard errors, R^2, variance reduction, and basis risk.
    """
    y, x = _validate_minvar_inputs(target_ret, hedge_rets, method, ridge_lambda)
    n_obs, n_hedges = x.shape

    names = (
        list(hedge_names) if hedge_names is not None else [f"hedge_{i}" for i in range(n_hedges)]
    )
    if check_levels:
        _check_not_price_levels(np.column_stack([y, x]), ["target", *names])

    joint = np.column_stack([y, x])
    cov = (
        _ewma_covariance(joint, ewma_halflife)
        if method == "ewma"
        else np.cov(joint, rowvar=False, ddof=1)
    )
    sigma_ff = cov[1:, 1:]
    sigma_fs = cov[1:, 0]
    cond_num = float(np.linalg.cond(sigma_ff))

    eff_ridge = ridge_lambda if (method == "ridge" or ridge_lambda > 0.0) else 0.0
    reg_mat = sigma_ff + eff_ridge * np.diag(np.diag(sigma_ff))
    h_star = np.linalg.solve(reg_mat, sigma_fs)

    intercept = float(np.mean(y) - np.dot(np.mean(x, axis=0), h_star))
    hedged = y - x @ h_star
    resid = hedged - intercept

    var_y = float(np.var(y, ddof=1))
    var_e = float(np.var(hedged, ddof=1))
    vr = 1.0 - var_e / var_y if var_y > 1e-15 else 0.0
    vol_red = 1.0 - math.sqrt(max(var_e, 0.0) / var_y) if var_y > 1e-15 else 0.0

    y_hat = intercept + x @ h_star
    ss_res = float(np.sum((y - y_hat) ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r_squared = 1.0 - ss_res / ss_tot if ss_tot > 1e-15 else 0.0
    basis_risk_share = math.sqrt(max(0.0, 1.0 - max(0.0, r_squared)))

    lags = math.floor(4.0 * (n_obs / 100.0) ** (2.0 / 9.0)) if nw_lags is None else int(nw_lags)
    x_design = np.column_stack([np.ones(n_obs, dtype=float), x])
    se_h = _newey_west_se(x_design, resid, max(0, lags))[1:]

    warnings: list[str] = []
    if cond_num > 100.0 and eff_ridge == 0.0:
        warnings.append(
            f"Collinear hedge covariance (cond={cond_num:.1f} > 100); apply ridge shrinkage "
            "or remove redundant hedge legs."
        )

    return {
        "method": method,
        "ridge_lambda": float(eff_ridge),
        "ewma_halflife": float(ewma_halflife) if method == "ewma" else None,
        "n_obs": int(n_obs),
        "intercept": intercept,
        "hedge_ratios": {n: float(v) for n, v in zip(names, h_star, strict=True)},
        "hac_se": {n: float(v) for n, v in zip(names, se_h, strict=True)},
        "nw_lags": int(max(0, lags)),
        "condition_number": cond_num,
        "r_squared": float(r_squared),
        "variance_reduction": float(vr),
        "volatility_reduction": float(vol_red),
        "unhedged_std": float(math.sqrt(max(var_y, 0.0))),
        "hedged_std": float(math.sqrt(max(var_e, 0.0))),
        "basis_risk_share": float(basis_risk_share),
        "warnings": warnings,
    }


def _validate_walkforward_frame(
    df: pd.DataFrame,
    date_col: str,
    target_col: str,
    hedge_cols: Sequence[str],
    *,
    window: int,
    rebalance_freq: int,
) -> tuple[pd.Series, np.ndarray, np.ndarray]:
    """Validate walk-forward DataFrame columns, dates, NaNs, level trap, and window bounds."""
    for col in (date_col, target_col, *hedge_cols):
        if col not in df.columns:
            msg = f"Missing required column '{col}'"
            raise ValueError(msg)
    dates = pd.to_datetime(df[date_col], errors="raise")
    if dates.duplicated().any() or not dates.is_monotonic_increasing:
        msg = "Dates must be strictly increasing with no duplicates"
        raise ValueError(msg)

    y_all = df[target_col].to_numpy(dtype=float)
    x_all = df[list(hedge_cols)].to_numpy(dtype=float)
    if np.isnan(y_all).any() or np.isnan(x_all).any():
        msg = "NaN values found in return table; clean data before walk-forward hedging"
        raise ValueError(msg)
    _check_not_price_levels(np.column_stack([y_all, x_all]), [target_col, *hedge_cols])

    n_obs, n_hedges = x_all.shape
    if window < max(15, n_hedges + 5) or window >= n_obs:
        msg = f"Invalid window={window} for n_obs={n_obs}"
        raise ValueError(msg)
    if rebalance_freq < 1:
        msg = f"rebalance_freq must be >= 1, got {rebalance_freq}"
        raise ValueError(msg)
    return dates, y_all, x_all


def _slice_walkforward_stats(
    u_arr: np.ndarray,
    eg_arr: np.ndarray,
    en_arr: np.ndarray,
    tr_arr: np.ndarray,
    mask: np.ndarray,
    *,
    cost_bps: float,
) -> dict[str, float]:
    """Compute walk-forward summary stats on a boolean subset mask."""
    u_s = u_arr[mask]
    eg_s = eg_arr[mask]
    en_s = en_arr[mask]
    tr_s = tr_arr[mask]
    var_u = float(np.var(u_s, ddof=1))
    var_eg = float(np.var(eg_s, ddof=1))
    var_en = float(np.var(en_s, ddof=1))
    return {
        "n_periods": float(len(u_s)),
        "unhedged_std": float(math.sqrt(max(var_u, 0.0))),
        "gross_hedged_std": float(math.sqrt(max(var_eg, 0.0))),
        "net_hedged_std": float(math.sqrt(max(var_en, 0.0))),
        "gross_variance_reduction": float(1.0 - var_eg / var_u) if var_u > 1e-15 else 0.0,
        "net_variance_reduction": float(1.0 - var_en / var_u) if var_u > 1e-15 else 0.0,
        "total_turnover": float(np.sum(tr_s)),
        "total_cost_drag": float(np.sum(tr_s) * cost_bps * 1e-4),
    }


def walkforward_minvar_hedge(
    df: pd.DataFrame,
    target_col: str,
    hedge_cols: Sequence[str],
    *,
    date_col: str = "date",
    window: int = 60,
    method: str = "ols",
    ridge_lambda: float = 0.0,
    ewma_halflife: float = 30.0,
    rebalance_freq: int = 1,
    cost_bps: float = 0.0,
    oos_start: str | None = None,
) -> dict[str, object]:
    """Run strictly causal walk-forward minimum-variance hedging.

    Uses data strictly <= t-1 to estimate h_{t-1}, applies it to return t, and charges
    one-way cost `cost_bps * 1e-4 * ||h_{t-1} - h_{t-2}||_1` on every rebalance.

    Args:
        df: DataFrame with date, target return column, and hedge return columns.
        target_col: Name of target return column.
        hedge_cols: Sequence of hedge instrument return columns.
        date_col: Name of date column.
        window: Trailing lookback window length in periods.
        method: 'ols', 'ridge', or 'ewma'.
        ridge_lambda: Shrinkage weight for ridge regularization.
        ewma_halflife: Half-life for EWMA covariance.
        rebalance_freq: Update hedge ratios every `rebalance_freq` periods (>= 1).
        cost_bps: One-way transaction cost in basis points per unit of hedge turnover.
        oos_start: Optional YYYY-MM-DD date splitting evaluation into IS vs OOS summary.

    Returns:
        Dictionary with causal OOS metrics, turnover, cost drag, and regime-breakdown flag.
    """
    dates, y_all, x_all = _validate_walkforward_frame(
        df,
        date_col,
        target_col,
        hedge_cols,
        window=window,
        rebalance_freq=rebalance_freq,
    )
    n_obs, n_hedges = x_all.shape

    eval_dates: list[pd.Timestamp] = []
    u_list: list[float] = []
    e_gross_list: list[float] = []
    e_net_list: list[float] = []
    turn_list: list[float] = []

    current_h = np.zeros(n_hedges, dtype=float)
    for t in range(window, n_obs):
        if (t - window) % rebalance_freq == 0:
            est = estimate_minvar_hedge(
                target_ret=y_all[t - window : t],
                hedge_rets=x_all[t - window : t],
                hedge_names=hedge_cols,
                method=method,
                ridge_lambda=ridge_lambda,
                ewma_halflife=ewma_halflife,
                check_levels=False,
            )
            ratios_dict = est["hedge_ratios"]
            if not isinstance(ratios_dict, dict):
                msg = "Unexpected hedge_ratios type"
                raise TypeError(msg)
            new_h = np.array([float(ratios_dict[c]) for c in hedge_cols], dtype=float)
            turnover = float(np.sum(np.abs(new_h - current_h))) if t > window else 0.0
            current_h = new_h
        else:
            turnover = 0.0

        gross_e = float(y_all[t] - np.dot(current_h, x_all[t]))
        eval_dates.append(pd.Timestamp(dates.iloc[t]))
        u_list.append(float(y_all[t]))
        e_gross_list.append(gross_e)
        e_net_list.append(gross_e - turnover * cost_bps * 1e-4)
        turn_list.append(turnover)

    u_arr = np.asarray(u_list, dtype=float)
    eg_arr = np.asarray(e_gross_list, dtype=float)
    en_arr = np.asarray(e_net_list, dtype=float)
    tr_arr = np.asarray(turn_list, dtype=float)

    full_stats = _slice_walkforward_stats(
        u_arr, eg_arr, en_arr, tr_arr, np.ones(len(eval_dates), dtype=bool), cost_bps=cost_bps
    )
    is_stats: dict[str, float] | None = None
    oos_stats: dict[str, float] | None = None
    regime_breakdown = False
    warnings: list[str] = []

    if oos_start is not None:
        split_ts = pd.Timestamp(oos_start)
        dt_index = pd.DatetimeIndex(eval_dates)
        is_mask = np.asarray(dt_index < split_ts, dtype=bool)
        oos_mask = np.asarray(dt_index >= split_ts, dtype=bool)
        if int(np.sum(is_mask)) < 5 or int(np.sum(oos_mask)) < 5:
            msg = f"Insufficient observations before/after oos_start={oos_start}"
            raise ValueError(msg)
        is_stats = _slice_walkforward_stats(
            u_arr, eg_arr, en_arr, tr_arr, is_mask, cost_bps=cost_bps
        )
        oos_stats = _slice_walkforward_stats(
            u_arr, eg_arr, en_arr, tr_arr, oos_mask, cost_bps=cost_bps
        )
        vr_drop = is_stats["net_variance_reduction"] - oos_stats["net_variance_reduction"]
        if vr_drop > 0.20 or oos_stats["net_variance_reduction"] < 0.0:
            regime_breakdown = True
            warnings.append(
                f"REGIME_BREAKDOWN: OOS net variance reduction "
                f"({oos_stats['net_variance_reduction']:.2%}) fell {vr_drop:.2%} below IS "
                f"({is_stats['net_variance_reduction']:.2%})."
            )

    return {
        "method": method,
        "window": int(window),
        "rebalance_freq": int(rebalance_freq),
        "cost_bps": float(cost_bps),
        "full_walkforward": full_stats,
        "in_sample_walkforward": is_stats,
        "out_of_sample_walkforward": oos_stats,
        "regime_breakdown": regime_breakdown,
        "latest_hedge_ratios": {c: float(v) for c, v in zip(hedge_cols, current_h, strict=True)},
        "warnings": warnings,
    }


def beta_hedge(
    portfolio_value_usd: float,
    portfolio_beta: float,
    hedge_unit_value_usd: float,
    hedge_beta: float = 1.0,
    target_beta: float = 0.0,
) -> dict[str, float]:
    """Size equity or multi-asset beta hedge contracts.

    Sign convention: negative contracts means SHORT the hedge instrument to reduce beta.

    Args:
        portfolio_value_usd: Portfolio market value in USD.
        portfolio_beta: Current portfolio beta to the benchmark factor.
        hedge_unit_value_usd: Notional value of one hedge contract/unit in USD (> 0).
        hedge_beta: Beta of the hedge instrument to the benchmark factor (!= 0).
        target_beta: Desired post-hedge portfolio beta (default 0.0).

    Returns:
        Dictionary with exact/rounded contract count and post-hedge realized beta.
    """
    if hedge_unit_value_usd <= 0.0 or abs(hedge_beta) < 1e-12:
        msg = "hedge_unit_value_usd must be positive and hedge_beta must be non-zero"
        raise ValueError(msg)
    exact_units = ((target_beta - portfolio_beta) * portfolio_value_usd) / (
        hedge_beta * hedge_unit_value_usd
    )
    rounded_units = round(exact_units)
    realized_beta = (
        portfolio_beta + (rounded_units * hedge_unit_value_usd * hedge_beta) / portfolio_value_usd
        if abs(portfolio_value_usd) > 1e-12
        else 0.0
    )
    return {
        "portfolio_value_usd": float(portfolio_value_usd),
        "portfolio_beta": float(portfolio_beta),
        "target_beta": float(target_beta),
        "hedge_unit_value_usd": float(hedge_unit_value_usd),
        "hedge_beta": float(hedge_beta),
        "exact_contracts": float(exact_units),
        "rounded_contracts": float(rounded_units),
        "realized_beta_rounded": float(realized_beta),
    }


def _build_parser() -> argparse.ArgumentParser:
    """Create CLI argument parser for minvar_hedge.py."""
    parser = argparse.ArgumentParser(
        description="Minimum-variance (OLS/Ridge/EWMA), beta, and causal walk-forward cross-hedge."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_fit = sub.add_parser("fit", help="Fit single or multi-instrument minimum-variance hedge.")
    p_fit.add_argument("csv_path", type=Path, help="Input returns CSV.")
    p_fit.add_argument("--target", required=True, help="Target return column.")
    p_fit.add_argument("--hedges", nargs="+", required=True, help="Hedge return columns.")
    p_fit.add_argument("--method", choices=["ols", "ridge", "ewma"], default="ols")
    p_fit.add_argument("--ridge", type=float, default=0.0)
    p_fit.add_argument("--halflife", type=float, default=30.0)
    p_fit.add_argument("--nw-lags", type=int, default=None)

    p_wf = sub.add_parser("walkforward", help="Run causal walk-forward minimum-variance hedge.")
    p_wf.add_argument("csv_path", type=Path, help="Input returns CSV.")
    p_wf.add_argument("--target", required=True, help="Target return column.")
    p_wf.add_argument("--hedges", nargs="+", required=True, help="Hedge return columns.")
    p_wf.add_argument("--window", type=int, default=60)
    p_wf.add_argument("--method", choices=["ols", "ridge", "ewma"], default="ols")
    p_wf.add_argument("--ridge", type=float, default=0.0)
    p_wf.add_argument("--halflife", type=float, default=30.0)
    p_wf.add_argument("--rebalance-freq", type=int, default=1)
    p_wf.add_argument("--cost-bps", type=float, default=0.0)
    p_wf.add_argument("--oos-start", type=str, default=None)
    p_wf.add_argument("--out", type=Path, default=None)

    p_beta = sub.add_parser("beta", help="Size equity/multi-asset beta hedge contracts.")
    p_beta.add_argument("--portfolio-value", type=float, required=True)
    p_beta.add_argument("--portfolio-beta", type=float, required=True)
    p_beta.add_argument("--hedge-unit-value", type=float, required=True)
    p_beta.add_argument("--hedge-beta", type=float, default=1.0)
    p_beta.add_argument("--target-beta", type=float, default=0.0)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run minvar_hedge CLI."""
    args = _build_parser().parse_args(argv)
    if args.cmd == "fit":
        df = pd.read_csv(args.csv_path)
        res: object = estimate_minvar_hedge(
            target_ret=df[args.target].to_numpy(dtype=float),
            hedge_rets=df[args.hedges].to_numpy(dtype=float),
            hedge_names=args.hedges,
            method=str(args.method),
            ridge_lambda=float(args.ridge),
            ewma_halflife=float(args.halflife),
            nw_lags=args.nw_lags,
        )
    elif args.cmd == "walkforward":
        df = pd.read_csv(args.csv_path)
        res = walkforward_minvar_hedge(
            df=df,
            target_col=str(args.target),
            hedge_cols=list(args.hedges),
            window=int(args.window),
            method=str(args.method),
            ridge_lambda=float(args.ridge),
            ewma_halflife=float(args.halflife),
            rebalance_freq=int(args.rebalance_freq),
            cost_bps=float(args.cost_bps),
            oos_start=args.oos_start,
        )
        if args.out is not None:
            args.out.write_text(json.dumps(res, indent=2), encoding="utf-8")
    else:
        res = beta_hedge(
            portfolio_value_usd=float(args.portfolio_value),
            portfolio_beta=float(args.portfolio_beta),
            hedge_unit_value_usd=float(args.hedge_unit_value),
            hedge_beta=float(args.hedge_beta),
            target_beta=float(args.target_beta),
        )
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
