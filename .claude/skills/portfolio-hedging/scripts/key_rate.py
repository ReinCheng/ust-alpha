#!/usr/bin/env python3
"""Ho (1992) key-rate DV01 (KR01/KRD) and multi-instrument key-rate hedge solver."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

BP_TO_DECIMAL = 1e-4
DEFAULT_KEY_TENORS = (0.5, 1.0, 2.0, 3.0, 5.0, 7.0, 10.0, 20.0, 30.0)


def _validate_curve(
    key_tenors: Sequence[float],
    zero_rates: Sequence[float],
    compounding: str,
) -> tuple[np.ndarray, np.ndarray]:
    """Validate sorted key-rate curve vertices and zero rates."""
    tenors = np.asarray(key_tenors, dtype=float)
    rates = np.asarray(zero_rates, dtype=float)
    if tenors.ndim != 1 or rates.ndim != 1 or len(tenors) != len(rates):
        msg = "key_tenors and zero_rates must be 1D sequences of identical length"
        raise ValueError(msg)
    if len(tenors) < 2:
        msg = "At least 2 key-rate tenors are required"
        raise ValueError(msg)
    if np.any(tenors <= 0.0) or np.any(np.diff(tenors) <= 0.0):
        msg = "key_tenors must be strictly positive and strictly increasing"
        raise ValueError(msg)
    if compounding not in ("semiannual", "continuous"):
        msg = f"compounding must be 'semiannual' or 'continuous', got '{compounding}'"
        raise ValueError(msg)
    return tenors, rates


def tent_shift(key_tenors: np.ndarray, idx: int, eval_times: np.ndarray) -> np.ndarray:
    """Evaluate Ho (1992) triangular tent shift phi_idx(t) at cash-flow times.

    The family {phi_0, ..., phi_{m-1}} satisfies exact partition of unity:
    sum_j phi_j(t) == 1 for all t > 0.

    Args:
        key_tenors: Strictly increasing 1D array of vertex maturities in years.
        idx: Index of the key-rate vertex to shift.
        eval_times: 1D array of cash-flow times in years.

    Returns:
        1D array of shift weights in [0, 1] at each time in eval_times.
    """
    n_k = len(key_tenors)
    if not 0 <= idx < n_k:
        msg = f"Vertex index {idx} out of bounds for {n_k} tenors"
        raise ValueError(msg)
    unit_vec = np.zeros(n_k, dtype=float)
    unit_vec[idx] = 1.0
    return np.interp(eval_times, key_tenors, unit_vec)


def _bond_cashflows_years(
    coupon_rate: float,
    maturity_years: float,
    face_usd: float,
    freq: int = 2,
) -> tuple[np.ndarray, np.ndarray]:
    """Build cash-flow times (in years) and signed dollar cash flows for a fixed-coupon bond."""
    if maturity_years <= 0.0:
        msg = f"maturity_years must be positive, got {maturity_years}"
        raise ValueError(msg)
    if freq not in (1, 2, 4, 12):
        msg = f"freq must be one of (1, 2, 4, 12), got {freq}"
        raise ValueError(msg)
    exact_periods = maturity_years * freq
    n_periods = max(1, math.ceil(exact_periods - 1e-12))
    first_frac = min(1.0, max(1e-12, exact_periods - (n_periods - 1)))
    times_yrs = (first_frac + np.arange(n_periods, dtype=float)) / freq
    cfs = np.full(n_periods, face_usd * coupon_rate / freq, dtype=float)
    cfs[-1] += face_usd
    return times_yrs, cfs


def price_from_zero_curve(
    coupon_rate: float,
    maturity_years: float,
    face_usd: float,
    key_tenors: Sequence[float],
    zero_rates: Sequence[float],
    *,
    freq: int = 2,
    compounding: str = "semiannual",
) -> float:
    """Price a fixed-coupon bond from a piecewise-linear zero-rate curve (dirty USD).

    Args:
        coupon_rate: Annual coupon rate in decimal.
        maturity_years: Remaining maturity in years.
        face_usd: Signed face notional in USD.
        key_tenors: Sorted vertex maturities in years.
        zero_rates: Zero rates (decimal) at each key tenor.
        freq: Coupon frequency per year (default 2).
        compounding: 'semiannual' or 'continuous' zero-rate compounding.

    Returns:
        Dirty (present-value) price in USD.
    """
    tenors, rates = _validate_curve(key_tenors, zero_rates, compounding)
    times_yrs, cfs = _bond_cashflows_years(coupon_rate, maturity_years, face_usd, freq)
    interp_z = np.interp(times_yrs, tenors, rates)
    if compounding == "continuous":
        disc = np.exp(-interp_z * times_yrs)
    else:
        disc = (1.0 + interp_z / 2.0) ** (-2.0 * times_yrs)
    return float(np.dot(cfs, disc))


def bond_key_rate_dv01(
    coupon_rate: float,
    maturity_years: float,
    face_usd: float,
    key_tenors: Sequence[float],
    zero_rates: Sequence[float],
    *,
    freq: int = 2,
    compounding: str = "semiannual",
    bump_bp: float = 1.0,
) -> dict[str, object]:
    """Compute Ho (1992) key-rate DV01 (KR01) and key-rate duration (KRD) for a bond.

    Verifies the partition-of-unity identity: sum(KR01) == parallel zero-curve DV01.

    Args:
        coupon_rate: Annual coupon rate in decimal.
        maturity_years: Remaining maturity in years.
        face_usd: Signed face notional in USD.
        key_tenors: Sorted vertex maturities in years.
        zero_rates: Zero rates (decimal) at each vertex.
        freq: Coupon frequency per year.
        compounding: 'semiannual' or 'continuous'.
        bump_bp: Symmetric bump size in bp (default 1.0).

    Returns:
        Dictionary with dirty price, parallel DV01, per-tenor KR01/KRD, and sum check.
    """
    tenors, rates = _validate_curve(key_tenors, zero_rates, compounding)
    if bump_bp <= 0.0:
        msg = f"bump_bp must be positive, got {bump_bp}"
        raise ValueError(msg)

    dy = bump_bp * BP_TO_DECIMAL
    base_px = price_from_zero_curve(
        coupon_rate,
        maturity_years,
        face_usd,
        tenors,
        rates,
        freq=freq,
        compounding=compounding,
    )
    px_dn = price_from_zero_curve(
        coupon_rate,
        maturity_years,
        face_usd,
        tenors,
        rates - dy,
        freq=freq,
        compounding=compounding,
    )
    px_up = price_from_zero_curve(
        coupon_rate,
        maturity_years,
        face_usd,
        tenors,
        rates + dy,
        freq=freq,
        compounding=compounding,
    )
    parallel_dv01 = (px_dn - px_up) / (2.0 * bump_bp)

    kr01_list: list[float] = []
    krd_list: list[float] = []
    for j in range(len(tenors)):
        shift = np.zeros_like(rates)
        shift[j] = dy
        p_d = price_from_zero_curve(
            coupon_rate,
            maturity_years,
            face_usd,
            tenors,
            rates - shift,
            freq=freq,
            compounding=compounding,
        )
        p_u = price_from_zero_curve(
            coupon_rate,
            maturity_years,
            face_usd,
            tenors,
            rates + shift,
            freq=freq,
            compounding=compounding,
        )
        kr01_j = (p_d - p_u) / (2.0 * bump_bp)
        krd_j = kr01_j / (base_px * BP_TO_DECIMAL) if abs(base_px) > 1e-12 else 0.0
        kr01_list.append(float(kr01_j))
        krd_list.append(float(krd_j))

    kr01_sum = float(sum(kr01_list))
    reconcile_err = kr01_sum - float(parallel_dv01)
    return {
        "dirty_price_usd": float(base_px),
        "parallel_dv01_usd": float(parallel_dv01),
        "kr01_sum_usd": kr01_sum,
        "reconcile_error_usd": float(reconcile_err),
        "key_tenors": [float(t) for t in tenors],
        "kr01_usd": kr01_list,
        "krd_yrs": krd_list,
    }


def portfolio_key_rate_profile(
    bonds_df: pd.DataFrame,
    curve_df: pd.DataFrame,
    compounding: str = "semiannual",
    bump_bp: float = 1.0,
) -> dict[str, object]:
    """Compute aggregated key-rate DV01 profile across a portfolio of cash bonds.

    Args:
        bonds_df: DataFrame with `bond_id`, `coupon_rate`, `maturity_years`, `face_usd`,
            optional `freq`.
        curve_df: DataFrame with `tenor_years` and `zero_rate` (decimal).
        compounding: 'semiannual' or 'continuous'.
        bump_bp: Bump size in bp.

    Returns:
        Dictionary with portfolio KR01 vector, sum-to-parallel check, and per-bond breakdown.
    """
    for col in ("bond_id", "coupon_rate", "maturity_years", "face_usd"):
        if col not in bonds_df.columns:
            msg = f"Missing column '{col}' in bonds_df"
            raise ValueError(msg)
    for col in ("tenor_years", "zero_rate"):
        if col not in curve_df.columns:
            msg = f"Missing column '{col}' in curve_df"
            raise ValueError(msg)

    curve_sorted = curve_df.sort_values("tenor_years")
    tenors = curve_sorted["tenor_years"].to_numpy(dtype=float)
    rates = curve_sorted["zero_rate"].to_numpy(dtype=float)

    total_kr01 = np.zeros(len(tenors), dtype=float)
    total_dirty = 0.0
    total_parallel = 0.0
    per_bond: list[dict[str, object]] = []

    for rec in bonds_df.to_dict(orient="records"):
        res = bond_key_rate_dv01(
            coupon_rate=float(rec["coupon_rate"]),
            maturity_years=float(rec["maturity_years"]),
            face_usd=float(rec["face_usd"]),
            key_tenors=tenors,
            zero_rates=rates,
            freq=int(rec.get("freq", 2)),
            compounding=compounding,
            bump_bp=bump_bp,
        )
        kr01_vec = np.asarray(res["kr01_usd"], dtype=float)
        total_kr01 += kr01_vec
        total_dirty += float(res["dirty_price_usd"])
        total_parallel += float(res["parallel_dv01_usd"])
        per_bond.append(
            {
                "bond_id": str(rec["bond_id"]),
                "dirty_price_usd": float(res["dirty_price_usd"]),
                "parallel_dv01_usd": float(res["parallel_dv01_usd"]),
                "kr01_usd": [float(v) for v in kr01_vec],
            }
        )

    kr01_sum = float(np.sum(total_kr01))
    return {
        "n_bonds": len(per_bond),
        "total_dirty_usd": float(total_dirty),
        "parallel_dv01_usd": float(total_parallel),
        "kr01_sum_usd": kr01_sum,
        "reconcile_error_usd": float(kr01_sum - total_parallel),
        "key_tenors": [float(t) for t in tenors],
        "portfolio_kr01_usd": [float(v) for v in total_kr01],
        "bonds": per_bond,
    }


def solve_key_rate_hedge(
    target_kr01_usd: Sequence[float],
    hedge_kr01_matrix: np.ndarray,
    hedge_names: Sequence[str] | None = None,
    key_tenors: Sequence[float] | None = None,
    ridge_lambda: float = 0.0,
) -> dict[str, object]:
    """Solve key-rate hedge weights minimizing ||target + H w||_2^2 + lam ||w||_2^2.

    Sign convention: returned hedge_units w are signed positions so net exposure is target + H @ w.

    Args:
        target_kr01_usd: Target portfolio KR01 vector (length m, USD/bp).
        hedge_kr01_matrix: Matrix H of shape (m, k) where column i is unit KR01 of hedge i.
        hedge_names: Optional labels for the k hedge instruments.
        key_tenors: Optional labels for the m key-rate tenors.
        ridge_lambda: Non-negative L2 ridge regularization penalty on hedge units.

    Returns:
        Dictionary with hedge weights, residual KR01, condition number, and L2 risk reduction.
    """
    target = np.asarray(target_kr01_usd, dtype=float)
    h_mat = np.asarray(hedge_kr01_matrix, dtype=float)
    if h_mat.ndim != 2 or h_mat.shape[0] != len(target):
        msg = f"Shape mismatch: target has length {len(target)}, H has shape {h_mat.shape}"
        raise ValueError(msg)
    if ridge_lambda < 0.0:
        msg = f"ridge_lambda must be non-negative, got {ridge_lambda}"
        raise ValueError(msg)

    n_hedges = h_mat.shape[1]
    names = (
        list(hedge_names) if hedge_names is not None else [f"hedge_{i}" for i in range(n_hedges)]
    )
    tenors = (
        [float(t) for t in key_tenors]
        if key_tenors is not None
        else [float(i) for i in range(len(target))]
    )

    gram = h_mat.T @ h_mat
    cond_num = float(np.linalg.cond(h_mat))
    reg_gram = gram + ridge_lambda * np.eye(n_hedges, dtype=float)
    rhs = -(h_mat.T @ target)
    weights = (
        np.linalg.solve(reg_gram, rhs)
        if ridge_lambda > 0.0
        else np.linalg.lstsq(h_mat, -target, rcond=None)[0]
    )

    residual = target + h_mat @ weights
    pre_norm = float(np.linalg.norm(target))
    post_norm = float(np.linalg.norm(residual))
    l2_reduction = 1.0 - (post_norm / pre_norm) if pre_norm > 1e-12 else 0.0

    warnings: list[str] = []
    if cond_num > 100.0 and ridge_lambda == 0.0:
        warnings.append(
            f"Ill-conditioned hedge matrix (cond={cond_num:.1f} > 100); consider wider tenor "
            "spacing or positive --ridge regularization to avoid offsetting levered legs."
        )

    return {
        "ridge_lambda": float(ridge_lambda),
        "condition_number": cond_num,
        "hedge_units": {name: float(w) for name, w in zip(names, weights, strict=True)},
        "key_tenors": tenors,
        "pre_hedge_kr01_usd": [float(v) for v in target],
        "post_hedge_kr01_usd": [float(v) for v in residual],
        "pre_parallel_dv01_usd": float(np.sum(target)),
        "post_parallel_dv01_usd": float(np.sum(residual)),
        "pre_l2_norm_usd": pre_norm,
        "post_l2_norm_usd": post_norm,
        "l2_kr01_reduction": float(l2_reduction),
        "warnings": warnings,
    }


def _build_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser for key_rate.py."""
    parser = argparse.ArgumentParser(
        description="Ho (1992) key-rate DV01 profile and multi-instrument key-rate hedge solver."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_prof = sub.add_parser("profile", help="Compute portfolio key-rate DV01 profile.")
    p_prof.add_argument("bonds_csv", type=Path, help="Bond portfolio CSV.")
    p_prof.add_argument("curve_csv", type=Path, help="Zero curve CSV (tenor_years, zero_rate).")
    p_prof.add_argument("--compounding", choices=["semiannual", "continuous"], default="semiannual")
    p_prof.add_argument("--bump-bp", type=float, default=1.0)
    p_prof.add_argument("--out", type=Path, default=None, help="Optional JSON output path.")

    p_hedge = sub.add_parser("hedge", help="Solve key-rate hedge using candidate hedge bonds CSV.")
    p_hedge.add_argument("bonds_csv", type=Path, help="Target portfolio bonds CSV.")
    p_hedge.add_argument("hedges_csv", type=Path, help="Candidate hedge instruments CSV.")
    p_hedge.add_argument("curve_csv", type=Path, help="Zero curve CSV (tenor_years, zero_rate).")
    p_hedge.add_argument(
        "--compounding", choices=["semiannual", "continuous"], default="semiannual"
    )
    p_hedge.add_argument("--ridge", type=float, default=0.0, help="L2 ridge penalty.")
    p_hedge.add_argument("--out", type=Path, default=None, help="Optional JSON output path.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run key_rate CLI."""
    args = _build_parser().parse_args(argv)
    bonds_df = pd.read_csv(args.bonds_csv)
    curve_df = pd.read_csv(args.curve_csv)

    if args.cmd == "profile":
        res: dict[str, object] = portfolio_key_rate_profile(
            bonds_df=bonds_df,
            curve_df=curve_df,
            compounding=str(args.compounding),
            bump_bp=float(args.bump_bp),
        )
    else:
        hedges_df = pd.read_csv(args.hedges_csv)
        target_prof = portfolio_key_rate_profile(
            bonds_df=bonds_df, curve_df=curve_df, compounding=str(args.compounding)
        )
        hedge_prof = portfolio_key_rate_profile(
            bonds_df=hedges_df, curve_df=curve_df, compounding=str(args.compounding)
        )
        hedge_bonds = hedge_prof["bonds"]
        if not isinstance(hedge_bonds, list):
            msg = "Unexpected hedge profile format"
            raise TypeError(msg)
        h_cols = [np.asarray(b["kr01_usd"], dtype=float) for b in hedge_bonds]
        h_names = [str(b["bond_id"]) for b in hedge_bonds]
        h_mat = np.column_stack(h_cols)
        target_vec = np.asarray(target_prof["portfolio_kr01_usd"], dtype=float)
        raw_tenors = target_prof["key_tenors"]
        tenors = [float(t) for t in raw_tenors] if isinstance(raw_tenors, list) else []
        res = solve_key_rate_hedge(
            target_kr01_usd=target_vec,
            hedge_kr01_matrix=h_mat,
            hedge_names=h_names,
            key_tenors=tenors,
            ridge_lambda=float(args.ridge),
        )

    if args.out is not None:
        args.out.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
