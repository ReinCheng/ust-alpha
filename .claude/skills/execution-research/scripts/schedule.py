#!/usr/bin/env python3
"""Optimal child-order scheduling calculator: Almgren-Chriss, TWAP, VWAP, and POV.

Computes discrete child-order execution schedules, expected implementation shortfall,
shortfall variance, Almgren-Chriss efficient frontier, and square-root impact diagnostics.

Subcommands:
  ac        Exact discrete Almgren-Chriss (2001) trajectory (with optional alpha drift).
  frontier  Almgren-Chriss mean-variance efficient frontier over a grid of risk aversions.
  twap      Uniform time-weighted schedule.
  vwap      Volume-weighted schedule from an intraday volume profile table.
  pov       Percentage-of-volume schedule with participation cap and completion audit.
  compare   Compare TWAP, VWAP, POV, and Almgren-Chriss apples-to-apples on one order.

Model conventions (Almgren & Chriss 2001):
  - Total target quantity X > 0 over horizon T split into N intervals of length tau = T / N.
  - Permanent impact: g(v) = gamma * v   (price move per unit traded).
  - Temporary impact: h(v) = eps * sgn(v) + eta * v, with effective eta_tilde = eta - 0.5*gamma*tau.
  - Expected shortfall E[x] = 0.5*gamma*X^2 + eps*sum(|n_j|) + (eta_tilde/tau)*sum(n_j^2)
                              - sum(drift_j * x_j)
  - Variance V[x] = sum_{j=1}^{N-1} sigma_j^2 * tau * x_j^2.
  - Optional square-root diagnostic per slice (Almgren et al. 2005 / Toth et al. 2011):
      sqrt_impact_j = Y * sigma_interval_j * sqrt(n_j / market_vol_j).

Dependencies: Python 3.11+, numpy, pandas, scipy only.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


def read_table(path: str | Path) -> pd.DataFrame:
    """Read CSV or Parquet table."""
    p = Path(path)
    if p.suffix.lower() in (".parquet", ".pq"):
        return pd.read_parquet(p)
    return pd.read_csv(p)


def _jsonable(obj: Any) -> Any:
    """Convert numpy/pandas objects to finite JSON-serializable values."""
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, (np.floating, float)):
        val = float(obj)
        return None if not math.isfinite(val) else round(val, 10)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def _validate_core_params(
    *,
    total_qty: float,
    n_steps: int,
    horizon: float,
    sigma: float,
    gamma: float,
    eta: float,
    eps: float,
) -> float:
    """Validate scheduling parameters and return effective temporary impact eta_tilde."""
    if total_qty <= 0:
        raise ValueError("total_qty must be > 0")
    if n_steps < 1:
        raise ValueError("n_steps must be >= 1")
    if horizon <= 0:
        raise ValueError("horizon must be > 0")
    if sigma < 0 or gamma < 0 or eta <= 0 or eps < 0:
        raise ValueError("Require sigma >= 0, gamma >= 0, eta > 0, eps >= 0")
    tau = horizon / n_steps
    eta_tilde = eta - 0.5 * gamma * tau
    if eta_tilde <= 0:
        raise ValueError(
            f"Effective temporary impact eta_tilde = eta - 0.5*gamma*tau = {eta_tilde:.6g} <= 0; "
            "increase n_steps or eta."
        )
    return eta_tilde


def _alpha_drift_per_step(
    n_steps: int,
    tau: float,
    alpha_drift: float,
    alpha_halflife: float | None,
) -> np.ndarray:
    """Compute per-step expected adverse drift (price units/step) for remaining inventory x_j.

    When trading in the direction of a positive expected return (favorable alpha), delaying
    execution incurs drift cost +alpha_step_j * x_j per interval j = 1..N-1.
    """
    if alpha_drift == 0.0:
        return np.zeros(n_steps, dtype=float)
    times = np.arange(n_steps, dtype=float) * tau
    if alpha_halflife is not None and alpha_halflife > 0:
        decay = np.power(0.5, times / alpha_halflife)
        return alpha_drift * tau * decay
    return np.full(n_steps, alpha_drift * tau, dtype=float)


def evaluate_schedule(
    slices: np.ndarray,
    *,
    total_qty: float,
    horizon: float,
    sigma: float,
    gamma: float,
    eta: float,
    eps: float = 0.0,
    risk_aversion: float = 0.0,
    alpha_drift: float = 0.0,
    alpha_halflife: float | None = None,
    market_volumes: np.ndarray | None = None,
    sigma_profile: np.ndarray | None = None,
    sqrt_impact_y: float = 0.5,
    max_pov_warn: float = 0.15,
) -> dict[str, Any]:
    """Evaluate expected IS, variance, objective, and square-root diagnostics for any schedule."""
    n_arr = np.asarray(slices, dtype=float)
    n_steps = len(n_arr)
    eta_tilde = _validate_core_params(
        total_qty=total_qty,
        n_steps=n_steps,
        horizon=horizon,
        sigma=sigma,
        gamma=gamma,
        eta=eta,
        eps=eps,
    )
    tau = horizon / n_steps

    # Remaining inventory x_0 = X, x_j = X - sum_{k<=j} n_k
    x_rem = np.empty(n_steps + 1, dtype=float)
    x_rem[0] = float(total_qty)
    x_rem[1:] = float(total_qty) - np.cumsum(n_arr)
    executed_qty = float(np.sum(n_arr))
    unfilled_qty = max(0.0, float(total_qty) - executed_qty)

    # Permanent + spread + temporary impact
    perm_cost = 0.5 * gamma * (executed_qty**2)
    spread_cost = eps * float(np.sum(np.abs(n_arr)))
    temp_cost = (eta_tilde / tau) * float(np.sum(n_arr**2))

    # Drift / alpha-decay cost on remaining inventory held during each interval j=1..N-1
    # Note: inventory held during interval k (from t_{k-1} to t_k) is x_{k-1} - 0.5*n_k or x_k
    # Standard Almgren-Chriss discrete convention: x_j held across step j+1 -> drift * x_j
    step_drift = _alpha_drift_per_step(n_steps, tau, alpha_drift, alpha_halflife)
    drift_cost = float(np.dot(step_drift[1:], x_rem[1:n_steps])) if n_steps > 1 else 0.0

    expected_cost = perm_cost + spread_cost + temp_cost + drift_cost

    if sigma_profile is not None:
        sig_arr = np.asarray(sigma_profile, dtype=float)
        if len(sig_arr) != n_steps:
            raise ValueError("sigma_profile length must equal n_steps")
        variance = float(np.sum((sig_arr[1:] ** 2) * tau * (x_rem[1:n_steps] ** 2)))
    else:
        variance = float((sigma**2) * tau * np.sum(x_rem[1:n_steps] ** 2))

    std_cost = math.sqrt(max(variance, 0.0))
    utility_obj = expected_cost + risk_aversion * variance

    # Participation & square-root temporary impact diagnostic
    pov_rates: list[float] | None = None
    max_pov = math.nan
    sqrt_temp_cost = math.nan
    pov_warning = False
    if market_volumes is not None:
        mv = np.asarray(market_volumes, dtype=float)
        if len(mv) != n_steps or np.any(mv <= 0):
            raise ValueError("market_volumes must have length n_steps with all positive values")
        rates = np.abs(n_arr) / mv
        pov_rates = [float(r) for r in rates]
        max_pov = float(np.max(rates))
        pov_warning = max_pov > max_pov_warn
        sig_step = (
            np.asarray(sigma_profile, dtype=float) * math.sqrt(tau)
            if sigma_profile is not None
            else np.full(n_steps, sigma * math.sqrt(tau))
        )
        sqrt_temp_cost = float(np.sum(np.abs(n_arr) * sqrt_impact_y * sig_step * np.sqrt(rates)))

    return {
        "n_steps": n_steps,
        "horizon": horizon,
        "tau": tau,
        "total_qty": float(total_qty),
        "executed_qty": executed_qty,
        "unfilled_qty": unfilled_qty,
        "completion_rate": executed_qty / float(total_qty),
        "expected_cost_total": expected_cost,
        "expected_cost_per_unit": expected_cost / float(total_qty),
        "permanent_impact_total": perm_cost,
        "spread_cost_total": spread_cost,
        "temporary_impact_total": temp_cost,
        "drift_cost_total": drift_cost,
        "variance_total": variance,
        "std_total": std_cost,
        "std_per_unit": std_cost / float(total_qty),
        "objective": utility_obj,
        "max_participation": max_pov,
        "pov_warning": pov_warning,
        "sqrt_impact_total": sqrt_temp_cost,
        "sqrt_impact_per_unit": sqrt_temp_cost / float(total_qty)
        if math.isfinite(sqrt_temp_cost)
        else math.nan,
        "slices": [float(v) for v in n_arr],
        "inventory": [float(v) for v in x_rem],
        "participation_by_step": pov_rates,
    }


def almgren_chriss_schedule(
    total_qty: float,
    n_steps: int,
    horizon: float,
    *,
    sigma: float,
    gamma: float,
    eta: float,
    risk_aversion: float = 1e-6,
    eps: float = 0.0,
    alpha_drift: float = 0.0,
    alpha_halflife: float | None = None,
    market_volumes: np.ndarray | None = None,
    sqrt_impact_y: float = 0.5,
) -> dict[str, Any]:
    """Compute exact discrete Almgren-Chriss (2001) optimal execution trajectory.

    Solves min_{x_1..x_{N-1}} E[IS(x)] + lambda * Var[IS(x)] with x_0 = X and x_N = 0.
    Uses closed-form hyperbolic-sine formula when alpha_drift == 0, and exact tridiagonal
    Euler-Lagrange linear solve when alpha_drift != 0 (clipped non-negatively if needed).
    """
    eta_tilde = _validate_core_params(
        total_qty=total_qty,
        n_steps=n_steps,
        horizon=horizon,
        sigma=sigma,
        gamma=gamma,
        eta=eta,
        eps=eps,
    )
    if risk_aversion < 0:
        raise ValueError("risk_aversion must be >= 0")
    tau = horizon / n_steps

    if n_steps == 1:
        slices = np.array([float(total_qty)], dtype=float)
        kappa = 0.0
    elif alpha_drift == 0.0:
        if risk_aversion == 0.0 or sigma == 0.0:
            kappa = 0.0
            slices = np.full(n_steps, float(total_qty) / n_steps, dtype=float)
        else:
            kappa_tilde_sq = (risk_aversion * (sigma**2)) / eta_tilde
            kappa = math.acosh(0.5 * kappa_tilde_sq * (tau**2) + 1.0) / tau
            t_grid = np.arange(n_steps + 1, dtype=float) * tau
            x_rem = (
                np.sinh(kappa * (horizon - t_grid)) / math.sinh(kappa * horizon) * float(total_qty)
            )
            slices = x_rem[:-1] - x_rem[1:]
    else:
        # Discrete Euler-Lagrange system for interior inventories x_1..x_{N-1}:
        # (2*eta_tilde/tau + 2*lambda*sigma^2*tau)*x_j - (eta_tilde/tau)*(x_{j-1}+x_{j+1}) = -drift
        m = n_steps - 1
        c_temp = 2.0 * eta_tilde / tau
        c_var = 2.0 * risk_aversion * (sigma**2) * tau
        mat = np.zeros((m, m), dtype=float)
        diag_val = 2.0 * c_temp + c_var
        for j in range(m):
            mat[j, j] = diag_val
            if j > 0:
                mat[j, j - 1] = -c_temp
            if j < m - 1:
                mat[j, j + 1] = -c_temp
        step_drift = _alpha_drift_per_step(n_steps, tau, alpha_drift, alpha_halflife)
        rhs = -step_drift[1:].copy()
        rhs[0] += c_temp * float(total_qty)
        x_int = np.linalg.solve(mat, rhs)
        # Keep trajectory monotone within [0, X] (no overshooting / round-tripping)
        x_int = np.clip(x_int, 0.0, float(total_qty))
        x_int = np.minimum.accumulate(x_int)
        x_full = np.concatenate(([float(total_qty)], x_int, [0.0]))
        slices = x_full[:-1] - x_full[1:]
        kappa_tilde_sq = (risk_aversion * (sigma**2)) / eta_tilde
        kappa = (
            math.acosh(0.5 * kappa_tilde_sq * (tau**2) + 1.0) / tau if kappa_tilde_sq > 0 else 0.0
        )

    metrics = evaluate_schedule(
        slices=slices,
        total_qty=total_qty,
        horizon=horizon,
        sigma=sigma,
        gamma=gamma,
        eta=eta,
        eps=eps,
        risk_aversion=risk_aversion,
        alpha_drift=alpha_drift,
        alpha_halflife=alpha_halflife,
        market_volumes=market_volumes,
        sqrt_impact_y=sqrt_impact_y,
    )
    metrics["strategy"] = "almgren_chriss"
    metrics["risk_aversion"] = risk_aversion
    metrics["kappa"] = kappa
    metrics["half_life_time"] = math.log(2.0) / kappa if kappa > 0 else math.inf
    return metrics


def efficient_frontier(
    total_qty: float,
    n_steps: int,
    horizon: float,
    *,
    sigma: float,
    gamma: float,
    eta: float,
    lambdas: Sequence[float] = (0.0, 1e-8, 1e-7, 1e-6, 1e-5, 1e-4, 1e-3),
    eps: float = 0.0,
    alpha_drift: float = 0.0,
    alpha_halflife: float | None = None,
) -> list[dict[str, Any]]:
    """Trace the Almgren-Chriss expected-cost vs variance efficient frontier."""
    points: list[dict[str, Any]] = []
    for lam in lambdas:
        res = almgren_chriss_schedule(
            total_qty=total_qty,
            n_steps=n_steps,
            horizon=horizon,
            sigma=sigma,
            gamma=gamma,
            eta=eta,
            risk_aversion=float(lam),
            eps=eps,
            alpha_drift=alpha_drift,
            alpha_halflife=alpha_halflife,
        )
        points.append(
            {
                "risk_aversion": float(lam),
                "kappa": res["kappa"],
                "expected_cost_total": res["expected_cost_total"],
                "expected_cost_per_unit": res["expected_cost_per_unit"],
                "variance_total": res["variance_total"],
                "std_total": res["std_total"],
                "first_slice_share": res["slices"][0] / float(total_qty),
            }
        )
    return points


def twap_schedule(
    total_qty: float,
    n_steps: int,
    horizon: float,
    *,
    sigma: float,
    gamma: float,
    eta: float,
    eps: float = 0.0,
    risk_aversion: float = 0.0,
    alpha_drift: float = 0.0,
    alpha_halflife: float | None = None,
    market_volumes: np.ndarray | None = None,
    sqrt_impact_y: float = 0.5,
) -> dict[str, Any]:
    """Compute a uniform TWAP child-order schedule."""
    slices = np.full(n_steps, float(total_qty) / n_steps, dtype=float)
    res = evaluate_schedule(
        slices=slices,
        total_qty=total_qty,
        horizon=horizon,
        sigma=sigma,
        gamma=gamma,
        eta=eta,
        eps=eps,
        risk_aversion=risk_aversion,
        alpha_drift=alpha_drift,
        alpha_halflife=alpha_halflife,
        market_volumes=market_volumes,
        sqrt_impact_y=sqrt_impact_y,
    )
    res["strategy"] = "twap"
    return res


def vwap_schedule(
    total_qty: float,
    volume_profile: np.ndarray,
    horizon: float,
    *,
    sigma: float,
    gamma: float,
    eta: float,
    eps: float = 0.0,
    risk_aversion: float = 0.0,
    alpha_drift: float = 0.0,
    alpha_halflife: float | None = None,
    sigma_profile: np.ndarray | None = None,
    sqrt_impact_y: float = 0.5,
) -> dict[str, Any]:
    """Compute a VWAP child-order schedule proportional to causal expected volume profile."""
    vol = np.asarray(volume_profile, dtype=float)
    if vol.ndim != 1 or len(vol) < 1 or np.any(vol <= 0):
        raise ValueError("volume_profile must be a 1-D array of positive volumes")
    weights = vol / float(np.sum(vol))
    slices = float(total_qty) * weights
    res = evaluate_schedule(
        slices=slices,
        total_qty=total_qty,
        horizon=horizon,
        sigma=sigma,
        gamma=gamma,
        eta=eta,
        eps=eps,
        risk_aversion=risk_aversion,
        alpha_drift=alpha_drift,
        alpha_halflife=alpha_halflife,
        market_volumes=vol,
        sigma_profile=sigma_profile,
        sqrt_impact_y=sqrt_impact_y,
    )
    res["strategy"] = "vwap"
    return res


def pov_schedule(
    total_qty: float,
    market_volumes: np.ndarray,
    target_rate: float,
    horizon: float,
    *,
    sigma: float,
    gamma: float,
    eta: float,
    eps: float = 0.0,
    risk_aversion: float = 0.0,
    alpha_drift: float = 0.0,
    alpha_halflife: float | None = None,
    volume_includes_self: bool = True,
    sigma_profile: np.ndarray | None = None,
    sqrt_impact_y: float = 0.5,
) -> dict[str, Any]:
    """Compute a Percentage-of-Volume (POV) child-order schedule.

    Args:
        total_qty: Target parent-order quantity.
        market_volumes: Expected volume per interval.
        target_rate: Target participation rate pi in (0, 1).
        horizon: Total horizon.
        sigma: Volatility per sqrt(time unit).
        gamma: Permanent impact parameter.
        eta: Temporary impact parameter.
        eps: Half-spread / fixed per-unit cost.
        risk_aversion: Variance penalty lambda.
        alpha_drift: Expected adverse drift per unit time.
        alpha_halflife: Optional exponential half-life of drift.
        volume_includes_self: If True, cap per slice is pi * V_j; if False (V_j is external
            market volume only), cap is (pi / (1 - pi)) * V_j.
        sigma_profile: Optional per-interval volatility curve.
        sqrt_impact_y: Square-root impact multiplier Y.
    """
    if not (0.0 < target_rate < 1.0):
        raise ValueError("target_rate must lie strictly in (0, 1)")
    vol = np.asarray(market_volumes, dtype=float)
    if vol.ndim != 1 or len(vol) < 1 or np.any(vol <= 0):
        raise ValueError("market_volumes must be a 1-D array of positive volumes")

    mult = target_rate if volume_includes_self else target_rate / (1.0 - target_rate)
    rem = float(total_qty)
    slices = np.zeros(len(vol), dtype=float)
    for idx, v_bar in enumerate(vol):
        trade = min(rem, mult * float(v_bar))
        slices[idx] = trade
        rem -= trade
        if rem <= 1e-12:
            break

    res = evaluate_schedule(
        slices=slices,
        total_qty=total_qty,
        horizon=horizon,
        sigma=sigma,
        gamma=gamma,
        eta=eta,
        eps=eps,
        risk_aversion=risk_aversion,
        alpha_drift=alpha_drift,
        alpha_halflife=alpha_halflife,
        market_volumes=vol,
        sigma_profile=sigma_profile,
        sqrt_impact_y=sqrt_impact_y,
    )
    res["strategy"] = "pov"
    res["target_rate"] = target_rate
    return res


def compare_schedules(
    *,
    total_qty: float,
    horizon: float,
    sigma: float,
    gamma: float,
    eta: float,
    risk_aversion: float,
    volume_profile: np.ndarray,
    pov_rate: float = 0.10,
    eps: float = 0.0,
    alpha_drift: float = 0.0,
    alpha_halflife: float | None = None,
    sqrt_impact_y: float = 0.5,
) -> dict[str, Any]:
    """Compare TWAP, VWAP, POV, and Almgren-Chriss on the same order and volume curve."""
    vol = np.asarray(volume_profile, dtype=float)
    n_steps = len(vol)
    common = {
        "sigma": sigma,
        "gamma": gamma,
        "eta": eta,
        "eps": eps,
        "risk_aversion": risk_aversion,
        "alpha_drift": alpha_drift,
        "alpha_halflife": alpha_halflife,
        "sqrt_impact_y": sqrt_impact_y,
    }
    schedules = {
        "twap": twap_schedule(total_qty, n_steps, horizon, market_volumes=vol, **common),
        "vwap": vwap_schedule(total_qty, vol, horizon, **common),
        "pov": pov_schedule(total_qty, vol, pov_rate, horizon, **common),
        "almgren_chriss": almgren_chriss_schedule(
            total_qty, n_steps, horizon, market_volumes=vol, **common
        ),
    }
    complete = {k: v for k, v in schedules.items() if v["completion_rate"] >= 0.999999}
    best_by_obj = min(complete, key=lambda k: complete[k]["objective"]) if complete else None
    return {
        "best_complete_by_objective": best_by_obj,
        "schedules": schedules,
    }


def _load_profile_column(path: str, col: str) -> np.ndarray:
    """Load a positive numeric column from a volume profile CSV/Parquet."""
    df = read_table(path)
    if col not in df.columns:
        raise ValueError(f"Profile table {path} missing column {col!r}")
    return pd.to_numeric(df[col]).astype(float).to_numpy(dtype=float)


def _add_common_args(parser: argparse.ArgumentParser) -> None:
    """Attach shared impact and order arguments to a subparser."""
    parser.add_argument("--qty", type=float, required=True, help="Total parent-order quantity X.")
    parser.add_argument("--horizon", type=float, required=True, help="Execution horizon T.")
    parser.add_argument("--sigma", type=float, required=True, help="Volatility per sqrt(time).")
    parser.add_argument("--gamma", type=float, default=0.0, help="Permanent impact coefficient.")
    parser.add_argument("--eta", type=float, required=True, help="Temporary impact coefficient.")
    parser.add_argument("--eps", type=float, default=0.0, help="Fixed half-spread per unit.")
    parser.add_argument(
        "--risk-aversion", type=float, default=1e-6, help="Variance penalty lambda."
    )
    parser.add_argument(
        "--alpha-drift", type=float, default=0.0, help="Adverse drift per unit time."
    )
    parser.add_argument("--alpha-halflife", type=float, help="Optional half-life of alpha drift.")
    parser.add_argument("--out", help="Optional JSON output path.")


def _build_parser() -> argparse.ArgumentParser:
    """Build CLI parser for optimal child-order scheduler."""
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ac = sub.add_parser("ac", help="Compute discrete Almgren-Chriss optimal schedule.")
    _add_common_args(p_ac)
    p_ac.add_argument("--steps", type=int, required=True)
    p_ac.add_argument("--profile", help="Optional CSV with expected market volume column.")
    p_ac.add_argument("--vol-col", default="expected_volume")

    p_fr = sub.add_parser("frontier", help="Compute Almgren-Chriss efficient frontier.")
    _add_common_args(p_fr)
    p_fr.add_argument("--steps", type=int, required=True)
    p_fr.add_argument("--lambdas", default="0,1e-8,1e-7,1e-6,1e-5,1e-4,1e-3")

    p_tw = sub.add_parser("twap", help="Compute uniform TWAP schedule.")
    _add_common_args(p_tw)
    p_tw.add_argument("--steps", type=int, required=True)
    p_tw.add_argument("--profile", help="Optional CSV with expected market volume column.")
    p_tw.add_argument("--vol-col", default="expected_volume")

    p_vw = sub.add_parser("vwap", help="Compute VWAP schedule from an intraday volume profile.")
    _add_common_args(p_vw)
    p_vw.add_argument("--profile", required=True)
    p_vw.add_argument("--vol-col", default="expected_volume")

    p_pv = sub.add_parser("pov", help="Compute POV schedule from an intraday volume profile.")
    _add_common_args(p_pv)
    p_pv.add_argument("--profile", required=True)
    p_pv.add_argument("--vol-col", default="expected_volume")
    p_pv.add_argument("--pov-rate", type=float, default=0.10)

    p_cmp = sub.add_parser("compare", help="Compare TWAP, VWAP, POV, and Almgren-Chriss.")
    _add_common_args(p_cmp)
    p_cmp.add_argument("--profile", required=True)
    p_cmp.add_argument("--vol-col", default="expected_volume")
    p_cmp.add_argument("--pov-rate", type=float, default=0.10)
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for schedule."""
    args = _build_parser().parse_args(argv)
    common = {
        "sigma": args.sigma,
        "gamma": args.gamma,
        "eta": args.eta,
        "eps": args.eps,
        "alpha_drift": args.alpha_drift,
        "alpha_halflife": args.alpha_halflife,
    }
    if args.cmd == "ac":
        mv = _load_profile_column(args.profile, args.vol_col) if args.profile else None
        res: Any = almgren_chriss_schedule(
            args.qty,
            args.steps,
            args.horizon,
            risk_aversion=args.risk_aversion,
            market_volumes=mv,
            **common,
        )
    elif args.cmd == "frontier":
        lams = [float(x.strip()) for x in args.lambdas.split(",") if x.strip()]
        res = efficient_frontier(args.qty, args.steps, args.horizon, lambdas=lams, **common)
    elif args.cmd == "twap":
        mv = _load_profile_column(args.profile, args.vol_col) if args.profile else None
        res = twap_schedule(
            args.qty,
            args.steps,
            args.horizon,
            risk_aversion=args.risk_aversion,
            market_volumes=mv,
            **common,
        )
    elif args.cmd == "vwap":
        mv = _load_profile_column(args.profile, args.vol_col)
        res = vwap_schedule(args.qty, mv, args.horizon, risk_aversion=args.risk_aversion, **common)
    elif args.cmd == "pov":
        mv = _load_profile_column(args.profile, args.vol_col)
        res = pov_schedule(
            args.qty, mv, args.pov_rate, args.horizon, risk_aversion=args.risk_aversion, **common
        )
    else:
        mv = _load_profile_column(args.profile, args.vol_col)
        res = compare_schedules(
            total_qty=args.qty,
            horizon=args.horizon,
            risk_aversion=args.risk_aversion,
            volume_profile=mv,
            pov_rate=args.pov_rate,
            **common,
        )

    if args.out:
        Path(args.out).write_text(json.dumps(_jsonable(res), indent=2) + "\n", encoding="utf-8")
    else:
        print(json.dumps(_jsonable(res), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
