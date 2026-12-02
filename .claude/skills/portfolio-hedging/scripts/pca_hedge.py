#!/usr/bin/env python3
"""Litterman-Scheinkman (1991) yield-curve PCA and causal PCA-neutral hedging."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd


def load_yield_changes_bp(
    yields_df: pd.DataFrame,
    date_col: str = "date",
    units: str = "bp",
    already_changes: bool = False,
) -> tuple[pd.DatetimeIndex, list[str], np.ndarray]:
    """Validate yield panel and return sorted (dates, tenor_cols, yield_changes_bp).

    Fail-closed on duplicate dates, non-monotonic dates, or missing values.
    Never runs PCA on raw yield levels unless `already_changes=True`.

    Args:
        yields_df: DataFrame containing date column and numeric tenor yield columns.
        date_col: Name of date column.
        units: Input yield units: 'bp' (e.g. 425.0) or 'decimal' (e.g. 0.0425) or 'pct' (4.25).
        already_changes: If True, rows are already yield changes; else compute first differences.

    Returns:
        Tuple of (DatetimeIndex, tenor_names, ndarray of shape (T, m) in bp).
    """
    if date_col not in yields_df.columns:
        msg = f"Date column '{date_col}' not found in yield table"
        raise ValueError(msg)
    if units not in ("bp", "decimal", "pct"):
        msg = f"units must be 'bp', 'decimal', or 'pct', got '{units}'"
        raise ValueError(msg)

    df = yields_df.copy()
    dates = pd.to_datetime(df[date_col], errors="raise")
    if dates.duplicated().any():
        msg = "Duplicate dates detected in yield curve panel; clean data before PCA"
        raise ValueError(msg)
    if not dates.is_monotonic_increasing:
        msg = "Dates are not monotonically increasing; sort and audit before PCA"
        raise ValueError(msg)

    tenor_cols = [c for c in df.columns if c != date_col]
    if len(tenor_cols) < 3:
        msg = f"At least 3 yield curve tenors required for 3-factor PCA, got {len(tenor_cols)}"
        raise ValueError(msg)

    mat = df[tenor_cols].to_numpy(dtype=float)
    if np.isnan(mat).any():
        msg = "NaN values detected in yield curve panel; resolve missing observations first"
        raise ValueError(msg)

    scale = 1.0 if units == "bp" else (1e4 if units == "decimal" else 100.0)
    mat_bp = mat * scale
    if already_changes:
        return pd.DatetimeIndex(dates), tenor_cols, mat_bp
    if len(mat_bp) < 4:
        msg = "Insufficient rows to compute yield changes"
        raise ValueError(msg)
    changes_bp = np.diff(mat_bp, axis=0)
    return pd.DatetimeIndex(dates.iloc[1:]), tenor_cols, changes_bp


def _orient_loadings(loadings: np.ndarray) -> np.ndarray:
    """Apply canonical deterministic sign convention to PC1 (level), PC2 (slope), PC3 (curve)."""
    oriented = loadings.copy()
    n_tenors, n_comp = oriented.shape
    if n_comp >= 1 and float(np.mean(oriented[:, 0])) < 0.0:
        oriented[:, 0] *= -1.0
    if n_comp >= 2 and float(oriented[-1, 1] - oriented[0, 1]) < 0.0:
        oriented[:, 1] *= -1.0
    if n_comp >= 3:
        mid = n_tenors // 2
        butterfly_val = 0.5 * (oriented[0, 2] + oriented[-1, 2]) - oriented[mid, 2]
        if float(butterfly_val) < 0.0:
            oriented[:, 2] *= -1.0
    return oriented


def fit_yield_pca(
    yield_changes_bp: np.ndarray,
    tenor_names: Sequence[str],
    n_components: int = 3,
    standardize: bool = False,
) -> dict[str, object]:
    """Fit Litterman-Scheinkman PCA on yield changes (in bp) with canonical sign orientation.

    Args:
        yield_changes_bp: Array of shape (T, m) containing yield changes in bp.
        tenor_names: Ordered names of the m tenors (shortest to longest).
        n_components: Number of principal components to retain (default 3).
        standardize: If False (default), use covariance matrix (bp^2); else correlation matrix.

    Returns:
        Dictionary with eigenvalues, explained variance ratios, loadings, and covariance matrix.
    """
    arr = np.asarray(yield_changes_bp, dtype=float)
    if arr.ndim != 2 or arr.shape[1] != len(tenor_names):
        msg = "yield_changes_bp shape must match tenor_names length"
        raise ValueError(msg)
    if arr.shape[0] < max(5, n_components + 1):
        msg = f"Need more observations for PCA, got T={arr.shape[0]}"
        raise ValueError(msg)
    if not 1 <= n_components <= arr.shape[1]:
        msg = f"n_components must be in [1, {arr.shape[1]}], got {n_components}"
        raise ValueError(msg)

    centered = arr - np.mean(arr, axis=0, keepdims=True)
    cov_bp2 = np.cov(centered, rowvar=False, ddof=1)
    if standardize:
        stds = np.sqrt(np.diag(cov_bp2))
        if np.any(stds <= 0.0):
            msg = "Zero-variance tenor encountered during standardized PCA"
            raise ValueError(msg)
        matrix = cov_bp2 / np.outer(stds, stds)
    else:
        matrix = cov_bp2

    eigvals, eigvecs = np.linalg.eigh(matrix)
    order = np.argsort(eigvals)[::-1]
    eigvals = np.maximum(eigvals[order], 0.0)
    eigvecs = eigvecs[:, order]

    total_var = float(np.sum(eigvals))
    if total_var <= 0.0:
        msg = "Total yield-change variance is zero"
        raise ValueError(msg)

    loadings = _orient_loadings(eigvecs[:, :n_components])
    expl_ratio = eigvals[:n_components] / total_var
    pc_names = [f"PC{i + 1}" for i in range(n_components)]

    return {
        "n_obs": int(arr.shape[0]),
        "standardize": bool(standardize),
        "tenors": list(tenor_names),
        "pc_names": pc_names,
        "eigenvalues": [float(v) for v in eigvals[:n_components]],
        "explained_variance_ratio": [float(v) for v in expl_ratio],
        "cumulative_explained_variance": float(np.sum(expl_ratio)),
        "loadings": {
            pc: {t: float(loadings[row_i, col_i]) for row_i, t in enumerate(tenor_names)}
            for col_i, pc in enumerate(pc_names)
        },
        "loadings_matrix": loadings.tolist(),
        "cov_bp2": cov_bp2.tolist(),
    }


def solve_pca_hedge(
    target_dv01_usd: Sequence[float],
    hedge_dv01_matrix: np.ndarray,
    loadings_matrix: np.ndarray,
    *,
    cov_bp2: np.ndarray | None = None,
    hedge_names: Sequence[str] | None = None,
    n_factors: int | None = None,
    ridge_lambda: float = 0.0,
) -> dict[str, object]:
    """Compute hedge units neutralizing target portfolio exposure to the top K curve PCs.

    Portfolio P&L is -d' * dy = -(V' d)' * f. Factor exposure e_target = V_K' d.
    Hedge factor exposure matrix B = V_K' H. Solves B w = -e_target.

    Args:
        target_dv01_usd: Portfolio DV01 vector across the m curve tenors (USD/bp).
        hedge_dv01_matrix: Matrix H of shape (m, k) of unit DV01s for k hedge instruments.
        loadings_matrix: PCA loadings matrix V of shape (m, K_avail).
        cov_bp2: Optional (m, m) yield-change covariance matrix (bp^2) for analytical VR.
        hedge_names: Optional names for the k hedge instruments.
        n_factors: Number of PCs to neutralize (defaults to min(K_avail, k)).
        ridge_lambda: Non-negative L2 ridge penalty on hedge units.

    Returns:
        Dictionary with hedge weights, pre/post PC exposures, parallel DV01, and variance reduction.
    """
    target = np.asarray(target_dv01_usd, dtype=float)
    h_mat = np.asarray(hedge_dv01_matrix, dtype=float)
    v_full = np.asarray(loadings_matrix, dtype=float)
    if h_mat.ndim != 2 or h_mat.shape[0] != len(target) or v_full.shape[0] != len(target):
        msg = "Dimension mismatch among target_dv01_usd, hedge_dv01_matrix, and loadings_matrix"
        raise ValueError(msg)

    k_avail = v_full.shape[1]
    n_hedges = h_mat.shape[1]
    k_use = min(k_avail, n_hedges) if n_factors is None else int(n_factors)
    if not 1 <= k_use <= k_avail:
        msg = f"n_factors must be in [1, {k_avail}], got {k_use}"
        raise ValueError(msg)

    v_k = v_full[:, :k_use]
    pre_pc = v_k.T @ target
    b_mat = v_k.T @ h_mat
    cond_num = float(np.linalg.cond(b_mat))

    if ridge_lambda > 0.0:
        weights = np.linalg.solve(
            b_mat.T @ b_mat + ridge_lambda * np.eye(n_hedges, dtype=float),
            -(b_mat.T @ pre_pc),
        )
    elif n_hedges > k_use:
        weights = -(b_mat.T @ np.linalg.solve(b_mat @ b_mat.T, pre_pc))
    else:
        weights = np.linalg.lstsq(b_mat, -pre_pc, rcond=None)[0]

    residual_dv01 = target + h_mat @ weights
    post_pc = v_k.T @ residual_dv01
    names = (
        list(hedge_names) if hedge_names is not None else [f"hedge_{i}" for i in range(n_hedges)]
    )
    pc_names = [f"PC{i + 1}" for i in range(k_use)]

    analytical_vr: float | None = None
    pre_std_usd: float | None = None
    post_std_usd: float | None = None
    if cov_bp2 is not None:
        cov = np.asarray(cov_bp2, dtype=float)
        pre_var = float(target @ cov @ target)
        post_var = float(residual_dv01 @ cov @ residual_dv01)
        pre_std_usd = float(np.sqrt(max(pre_var, 0.0)))
        post_std_usd = float(np.sqrt(max(post_var, 0.0)))
        analytical_vr = 1.0 - (post_var / pre_var) if pre_var > 1e-12 else 0.0

    return {
        "n_factors_neutralized": k_use,
        "ridge_lambda": float(ridge_lambda),
        "condition_number": cond_num,
        "hedge_units": {name: float(w) for name, w in zip(names, weights, strict=True)},
        "pre_pc_exposure_usd": {pc: float(val) for pc, val in zip(pc_names, pre_pc, strict=True)},
        "post_pc_exposure_usd": {pc: float(val) for pc, val in zip(pc_names, post_pc, strict=True)},
        "pre_parallel_dv01_usd": float(np.sum(target)),
        "post_parallel_dv01_usd": float(np.sum(residual_dv01)),
        "residual_tenor_dv01_usd": [float(v) for v in residual_dv01],
        "analytical_pre_std_usd": pre_std_usd,
        "analytical_post_std_usd": post_std_usd,
        "analytical_variance_reduction": analytical_vr,
    }


def walkforward_causal_pca_hedge(
    yield_changes_bp: np.ndarray,
    tenor_names: Sequence[str],
    target_dv01_usd: Sequence[float],
    hedge_dv01_matrix: np.ndarray,
    *,
    hedge_names: Sequence[str] | None = None,
    window: int = 120,
    n_factors: int = 3,
    ridge_lambda: float = 0.0,
) -> dict[str, object]:
    """Evaluate strictly causal walk-forward PCA hedging out of sample.

    At each step t >= window, fits PCA exclusively on yield_changes_bp[t - window : t],
    solves hedge weights w_t, and evaluates P&L on period t (yield_changes_bp[t]).

    Args:
        yield_changes_bp: Array (T, m) of yield changes in bp.
        tenor_names: Names of the m tenors.
        target_dv01_usd: Target portfolio tenor DV01 vector (USD/bp).
        hedge_dv01_matrix: Unit DV01 matrix (m, k) of hedge instruments.
        hedge_names: Optional hedge instrument names.
        window: Rolling estimation window length in periods.
        n_factors: Number of PCs to neutralize.
        ridge_lambda: Ridge penalty on hedge weights.

    Returns:
        Dictionary with OOS variance reduction, tracking error, naive DV01 baseline, and stability.
    """
    arr = np.asarray(yield_changes_bp, dtype=float)
    target = np.asarray(target_dv01_usd, dtype=float)
    h_mat = np.asarray(hedge_dv01_matrix, dtype=float)
    n_obs = arr.shape[0]
    if window < max(15, n_factors + 2) or window >= n_obs:
        msg = f"Invalid rolling window={window} for n_obs={n_obs}"
        raise ValueError(msg)

    unhedged_pnls: list[float] = []
    pca_hedged_pnls: list[float] = []
    naive_hedged_pnls: list[float] = []
    prev_loadings: np.ndarray | None = None
    cosines: list[list[float]] = []

    # Naive parallel-DV01 hedge using the middle/benchmark hedge instrument
    bench_idx = h_mat.shape[1] // 2
    bench_dv01_sum = float(np.sum(h_mat[:, bench_idx]))
    naive_units = -float(np.sum(target)) / bench_dv01_sum if abs(bench_dv01_sum) > 1e-12 else 0.0
    naive_net_dv01 = target + naive_units * h_mat[:, bench_idx]

    last_weights: dict[str, float] = {}
    for t in range(window, n_obs):
        pca = fit_yield_pca(arr[t - window : t], tenor_names=tenor_names, n_components=n_factors)
        v_t = np.asarray(pca["loadings_matrix"], dtype=float)
        if prev_loadings is not None:
            cos_t = [float(np.dot(prev_loadings[:, j], v_t[:, j])) for j in range(n_factors)]
            cosines.append(cos_t)
        prev_loadings = v_t

        sol = solve_pca_hedge(
            target_dv01_usd=target,
            hedge_dv01_matrix=h_mat,
            loadings_matrix=v_t,
            hedge_names=hedge_names,
            n_factors=n_factors,
            ridge_lambda=ridge_lambda,
        )
        res_dv01 = np.asarray(sol["residual_tenor_dv01_usd"], dtype=float)
        dy_t = arr[t]
        unhedged_pnls.append(float(-np.dot(target, dy_t)))
        pca_hedged_pnls.append(float(-np.dot(res_dv01, dy_t)))
        naive_hedged_pnls.append(float(-np.dot(naive_net_dv01, dy_t)))
        raw_units = sol["hedge_units"]
        if isinstance(raw_units, dict):
            last_weights = {str(k): float(v) for k, v in raw_units.items()}

    u_arr = np.asarray(unhedged_pnls, dtype=float)
    p_arr = np.asarray(pca_hedged_pnls, dtype=float)
    n_arr = np.asarray(naive_hedged_pnls, dtype=float)
    var_u = float(np.var(u_arr, ddof=1))
    var_p = float(np.var(p_arr, ddof=1))
    var_n = float(np.var(n_arr, ddof=1))
    vr_pca = 1.0 - var_p / var_u if var_u > 1e-12 else 0.0
    vr_naive = 1.0 - var_n / var_u if var_u > 1e-12 else 0.0
    mean_cos = (
        [float(x) for x in np.mean(np.asarray(cosines, dtype=float), axis=0)] if cosines else []
    )

    return {
        "window": int(window),
        "n_oos_periods": len(u_arr),
        "n_factors": int(n_factors),
        "oos_unhedged_std_usd": float(np.sqrt(var_u)),
        "oos_pca_hedged_std_usd": float(np.sqrt(var_p)),
        "oos_naive_dv01_hedged_std_usd": float(np.sqrt(var_n)),
        "oos_pca_variance_reduction": float(vr_pca),
        "oos_naive_dv01_variance_reduction": float(vr_naive),
        "mean_step_loading_cosine": mean_cos,
        "latest_hedge_units": last_weights,
        "step_pca_hedged_pnl_usd": [float(v) for v in pca_hedged_pnls],
    }


def _load_dv01_table(
    exposure_csv: Path,
    tenor_names: Sequence[str],
) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Load target and hedge tenor DV01 vectors from a CSV table.

    Expected columns: `role` ('target' or 'hedge'), `instrument`, plus all tenor columns.
    """
    df = pd.read_csv(exposure_csv)
    for col in ("role", "instrument", *tenor_names):
        if col not in df.columns:
            msg = f"Missing required column '{col}' in exposure CSV"
            raise ValueError(msg)
    target_rows = df[df["role"] == "target"]
    hedge_rows = df[df["role"] == "hedge"]
    if target_rows.empty or hedge_rows.empty:
        msg = "Exposure CSV must contain at least one 'target' row and one 'hedge' row"
        raise ValueError(msg)
    target_vec = target_rows[list(tenor_names)].to_numpy(dtype=float).sum(axis=0)
    hedge_mat = hedge_rows[list(tenor_names)].to_numpy(dtype=float).T
    hedge_names = [str(x) for x in hedge_rows["instrument"].tolist()]
    return target_vec, hedge_mat, hedge_names


def _build_parser() -> argparse.ArgumentParser:
    """Create CLI argument parser for pca_hedge.py."""
    parser = argparse.ArgumentParser(
        description="Yield-curve PCA (Litterman-Scheinkman) and causal PCA-neutral hedging."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    for name, help_text in (
        ("fit", "Fit PCA on yield curve history CSV (computes changes internally)."),
        ("hedge", "Solve PCA-neutral hedge weights for a target/hedge exposure CSV."),
        ("walkforward", "Run strictly causal rolling walk-forward PCA hedge evaluation."),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("yields_csv", type=Path, help="Yield history CSV (date + tenors).")
        if name in ("hedge", "walkforward"):
            p.add_argument("exposures_csv", type=Path, help="Target/hedge tenor DV01 CSV.")
        p.add_argument("--units", choices=["bp", "decimal", "pct"], default="bp")
        p.add_argument("--already-changes", action="store_true", help="Input already in changes.")
        p.add_argument("--n-factors", type=int, default=3, help="Number of PCs (default 3).")
        p.add_argument("--standardize", action="store_true", help="Use correlation PCA.")
        if name in ("hedge", "walkforward"):
            p.add_argument("--ridge", type=float, default=0.0, help="L2 ridge penalty.")
        if name == "walkforward":
            p.add_argument("--window", type=int, default=120, help="Causal rolling window.")
        p.add_argument("--out", type=Path, default=None, help="Optional JSON output path.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run pca_hedge CLI."""
    args = _build_parser().parse_args(argv)
    yields_df = pd.read_csv(args.yields_csv)
    _, tenors, changes_bp = load_yield_changes_bp(
        yields_df=yields_df,
        units=str(args.units),
        already_changes=bool(args.already_changes),
    )

    if args.cmd == "fit":
        res: dict[str, object] = fit_yield_pca(
            yield_changes_bp=changes_bp,
            tenor_names=tenors,
            n_components=int(args.n_factors),
            standardize=bool(args.standardize),
        )
    elif args.cmd == "hedge":
        target_vec, hedge_mat, hedge_names = _load_dv01_table(args.exposures_csv, tenors)
        pca = fit_yield_pca(
            yield_changes_bp=changes_bp,
            tenor_names=tenors,
            n_components=int(args.n_factors),
            standardize=bool(args.standardize),
        )
        res = solve_pca_hedge(
            target_dv01_usd=target_vec,
            hedge_dv01_matrix=hedge_mat,
            loadings_matrix=np.asarray(pca["loadings_matrix"], dtype=float),
            cov_bp2=np.asarray(pca["cov_bp2"], dtype=float),
            hedge_names=hedge_names,
            n_factors=int(args.n_factors),
            ridge_lambda=float(args.ridge),
        )
    else:
        target_vec, hedge_mat, hedge_names = _load_dv01_table(args.exposures_csv, tenors)
        res = walkforward_causal_pca_hedge(
            yield_changes_bp=changes_bp,
            tenor_names=tenors,
            target_dv01_usd=target_vec,
            hedge_dv01_matrix=hedge_mat,
            hedge_names=hedge_names,
            window=int(args.window),
            n_factors=int(args.n_factors),
            ridge_lambda=float(args.ridge),
        )

    if args.out is not None:
        args.out.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
