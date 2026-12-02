#!/usr/bin/env python3
"""Bond pricing, YTM, duration, DV01, convexity, and curve/butterfly weighting."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import brentq

BP_TO_DECIMAL = 1e-4


@dataclass(frozen=True)
class BondRiskMetrics:
    """Analytical and effective risk metrics for a single fixed-coupon bond."""

    face_usd: float
    coupon_rate: float
    maturity_years: float
    ytm: float
    freq: int
    clean_price_usd: float
    accrued_interest_usd: float
    dirty_price_usd: float
    macaulay_duration_yrs: float
    modified_duration_yrs: float
    dv01_analytical_usd: float
    dv01_effective_usd: float
    convexity_analytical: float
    convexity_effective: float
    dollar_convexity_usd: float


@dataclass(frozen=True)
class CurveWeights:
    """DV01-neutral 2-leg curve trade sizing."""

    dv01_short_usd: float
    dv01_long_usd: float
    target_leg_dv01_usd: float
    short_leg_units: float
    long_leg_units: float
    short_leg_dv01_usd: float
    long_leg_dv01_usd: float
    net_dv01_usd: float


@dataclass(frozen=True)
class ButterflyWeights:
    """3-leg butterfly sizing (equal-DV01 or PC1+PC2-neutral)."""

    mode: str
    belly_dv01_usd: float
    short_wing_dv01_usd: float
    long_wing_dv01_usd: float
    short_wing_units: float
    belly_units: float
    long_wing_units: float
    net_dv01_usd: float
    residual_pc1_usd: float | None
    residual_pc2_usd: float | None


def _validate_bond_inputs(
    coupon_rate: float,
    maturity_years: float,
    freq: int,
    ytm: float | None = None,
) -> None:
    """Validate bond parameters and fail loudly on invalid inputs."""
    if maturity_years <= 0.0:
        msg = f"maturity_years must be positive, got {maturity_years}"
        raise ValueError(msg)
    if freq not in (1, 2, 4, 12):
        msg = f"freq must be one of (1, 2, 4, 12), got {freq}"
        raise ValueError(msg)
    if coupon_rate < 0.0:
        msg = f"coupon_rate must be non-negative, got {coupon_rate}"
        raise ValueError(msg)
    if ytm is not None and 1.0 + ytm / freq <= 0.0:
        msg = f"1 + ytm / freq must be positive, got ytm={ytm}, freq={freq}"
        raise ValueError(msg)


def _cashflow_schedule(
    coupon_rate: float,
    maturity_years: float,
    face_usd: float,
    freq: int,
) -> tuple[np.ndarray, np.ndarray, float]:
    """Build payment period times, cash flows, and first-period stub fraction w."""
    exact_periods = maturity_years * freq
    n_periods = max(1, math.ceil(exact_periods - 1e-12))
    first_period_frac = exact_periods - (n_periods - 1)
    first_period_frac = min(1.0, max(1e-12, first_period_frac))
    period_times = first_period_frac + np.arange(n_periods, dtype=float)
    cashflows = np.full(n_periods, face_usd * coupon_rate / freq, dtype=float)
    cashflows[-1] += face_usd
    return period_times, cashflows, first_period_frac


def bond_price(
    coupon_rate: float,
    maturity_years: float,
    ytm: float,
    face_usd: float = 100.0,
    freq: int = 2,
) -> tuple[float, float, float]:
    """Compute (clean_price_usd, accrued_interest_usd, dirty_price_usd) for a fixed-coupon bond.

    Args:
        coupon_rate: Annual coupon rate in decimal (e.g. 0.04 for 4%).
        maturity_years: Time to maturity in years (> 0).
        ytm: Yield to maturity in decimal, compounded `freq` times per year.
        face_usd: Signed notional face value in USD (positive = long, negative = short).
        freq: Coupon payments per year (default 2, semiannual).

    Returns:
        Tuple of (clean_price_usd, accrued_interest_usd, dirty_price_usd).
    """
    _validate_bond_inputs(coupon_rate, maturity_years, freq, ytm=ytm)
    period_times, cashflows, first_period_frac = _cashflow_schedule(
        coupon_rate, maturity_years, face_usd, freq
    )
    disc = (1.0 + ytm / freq) ** (-period_times)
    dirty = float(np.dot(cashflows, disc))
    accrued = float(face_usd * (coupon_rate / freq) * (1.0 - first_period_frac))
    clean = dirty - accrued
    return clean, accrued, dirty


def bond_ytm(
    target_price_usd: float,
    coupon_rate: float,
    maturity_years: float,
    *,
    face_usd: float = 100.0,
    freq: int = 2,
    is_clean: bool = True,
) -> float:
    """Solve yield-to-maturity (annual decimal) from a target clean or dirty bond price.

    Args:
        target_price_usd: Observed clean or dirty price in USD (same sign as face_usd).
        coupon_rate: Annual coupon rate in decimal.
        maturity_years: Time to maturity in years (> 0).
        face_usd: Positive notional face value in USD.
        freq: Coupon payments per year (default 2).
        is_clean: If True, target_price_usd is clean (flat) price; else dirty (full) price.

    Returns:
        Solved annual yield-to-maturity in decimal.
    """
    _validate_bond_inputs(coupon_rate, maturity_years, freq)
    if face_usd <= 0.0:
        msg = f"face_usd must be positive for YTM solver, got {face_usd}"
        raise ValueError(msg)
    if target_price_usd <= 0.0:
        msg = f"target_price_usd must be positive, got {target_price_usd}"
        raise ValueError(msg)

    _, _, first_period_frac = _cashflow_schedule(coupon_rate, maturity_years, face_usd, freq)
    accrued = face_usd * (coupon_rate / freq) * (1.0 - first_period_frac)
    target_dirty = target_price_usd + accrued if is_clean else target_price_usd

    def residual(y: float) -> float:
        _, _, dirty = bond_price(coupon_rate, maturity_years, y, face_usd=face_usd, freq=freq)
        return dirty - target_dirty

    low = -0.95 * freq + 1e-4
    high = 5.0
    if residual(low) * residual(high) > 0.0:
        msg = f"Could not bracket YTM for target_dirty={target_dirty:.6f}"
        raise ValueError(msg)
    return float(brentq(residual, low, high, xtol=1e-12, rtol=1e-12))


def bond_risk(
    coupon_rate: float,
    maturity_years: float,
    ytm: float,
    *,
    face_usd: float = 100.0,
    freq: int = 2,
    bump_bp: float = 1.0,
) -> BondRiskMetrics:
    """Compute analytical and effective duration, DV01, and convexity for a bond.

    Sign convention: for a long bond (face_usd > 0), dv01_usd > 0 represents the dollar
    gain for a 1 bp yield decline, so delta_P ~= -dv01_usd * delta_y_bp + 0.5 * C_$ * (delta_y)^2.

    Args:
        coupon_rate: Annual coupon rate in decimal.
        maturity_years: Remaining maturity in years.
        ytm: Yield-to-maturity in annual decimal.
        face_usd: Signed notional face value in USD.
        freq: Coupon frequency per year.
        bump_bp: Parallel bump size in basis points for effective DV01/convexity.

    Returns:
        BondRiskMetrics dataclass with price, duration, DV01, and convexity metrics.
    """
    _validate_bond_inputs(coupon_rate, maturity_years, freq, ytm=ytm)
    if bump_bp <= 0.0:
        msg = f"bump_bp must be positive, got {bump_bp}"
        raise ValueError(msg)

    period_times, cashflows, first_period_frac = _cashflow_schedule(
        coupon_rate, maturity_years, face_usd, freq
    )
    base = 1.0 + ytm / freq
    disc = base ** (-period_times)
    pv_flows = cashflows * disc
    dirty = float(np.sum(pv_flows))
    accrued = float(face_usd * (coupon_rate / freq) * (1.0 - first_period_frac))
    clean = dirty - accrued

    if abs(dirty) < 1e-15:
        return BondRiskMetrics(
            face_usd=face_usd,
            coupon_rate=coupon_rate,
            maturity_years=maturity_years,
            ytm=ytm,
            freq=freq,
            clean_price_usd=0.0,
            accrued_interest_usd=0.0,
            dirty_price_usd=0.0,
            macaulay_duration_yrs=0.0,
            modified_duration_yrs=0.0,
            dv01_analytical_usd=0.0,
            dv01_effective_usd=0.0,
            convexity_analytical=0.0,
            convexity_effective=0.0,
            dollar_convexity_usd=0.0,
        )

    mac_dur = float(np.sum((period_times / freq) * pv_flows) / dirty)
    mod_dur = mac_dur / base
    dv01_analytical = dirty * mod_dur * BP_TO_DECIMAL
    conv_analytical = float(
        np.sum((period_times * (period_times + 1.0) / (freq * freq)) * pv_flows)
        / (dirty * base * base)
    )
    dollar_conv = dirty * conv_analytical

    dy = bump_bp * BP_TO_DECIMAL
    _, _, dirty_down = bond_price(coupon_rate, maturity_years, ytm - dy, face_usd, freq)
    _, _, dirty_up = bond_price(coupon_rate, maturity_years, ytm + dy, face_usd, freq)
    dv01_effective = (dirty_down - dirty_up) / (2.0 * bump_bp)
    conv_effective = (dirty_down + dirty_up - 2.0 * dirty) / (dirty * dy * dy)

    return BondRiskMetrics(
        face_usd=float(face_usd),
        coupon_rate=float(coupon_rate),
        maturity_years=float(maturity_years),
        ytm=float(ytm),
        freq=int(freq),
        clean_price_usd=float(clean),
        accrued_interest_usd=float(accrued),
        dirty_price_usd=float(dirty),
        macaulay_duration_yrs=float(mac_dur),
        modified_duration_yrs=float(mod_dur),
        dv01_analytical_usd=float(dv01_analytical),
        dv01_effective_usd=float(dv01_effective),
        convexity_analytical=float(conv_analytical),
        convexity_effective=float(conv_effective),
        dollar_convexity_usd=float(dollar_conv),
    )


def portfolio_bond_risk(
    bonds_df: pd.DataFrame,
    shock_grid_bp: Sequence[float] = (-100.0, -50.0, -25.0, 25.0, 50.0, 100.0),
) -> dict[str, object]:
    """Aggregate bond-level risk metrics and parallel rate shock P&L across a portfolio.

    Args:
        bonds_df: DataFrame with columns `bond_id`, `coupon_rate`, `maturity_years`, `ytm`,
            `face_usd`, and optional `freq` (default 2).
        shock_grid_bp: Parallel yield shocks in basis points to evaluate.

    Returns:
        Dictionary containing per-bond records, portfolio totals, and shock grid comparison.
    """
    required = {"bond_id", "coupon_rate", "maturity_years", "ytm", "face_usd"}
    missing = required - set(bonds_df.columns)
    if missing:
        msg = f"Missing required portfolio columns: {sorted(missing)}"
        raise ValueError(msg)
    if bonds_df.empty:
        msg = "Portfolio DataFrame is empty"
        raise ValueError(msg)

    rows: list[dict[str, object]] = []
    for rec in bonds_df.to_dict(orient="records"):
        freq_val = int(rec.get("freq", 2))
        metrics = bond_risk(
            coupon_rate=float(rec["coupon_rate"]),
            maturity_years=float(rec["maturity_years"]),
            ytm=float(rec["ytm"]),
            face_usd=float(rec["face_usd"]),
            freq=freq_val,
        )
        row_dict: dict[str, object] = {"bond_id": str(rec["bond_id"]), **asdict(metrics)}
        rows.append(row_dict)

    per_bond = pd.DataFrame(rows)
    total_dirty = float(per_bond["dirty_price_usd"].sum())
    total_clean = float(per_bond["clean_price_usd"].sum())
    gross_dirty = float(per_bond["dirty_price_usd"].abs().sum())
    net_dv01 = float(per_bond["dv01_analytical_usd"].sum())
    net_dv01_eff = float(per_bond["dv01_effective_usd"].sum())
    total_dollar_conv = float(per_bond["dollar_convexity_usd"].sum())

    if abs(total_dirty) > 1e-6 * max(1.0, gross_dirty):
        weights = per_bond["dirty_price_usd"] / total_dirty
        weighted_ytm: float | None = float((weights * per_bond["ytm"]).sum())
        weighted_mod_dur: float | None = float((weights * per_bond["modified_duration_yrs"]).sum())
        weighted_conv: float | None = float((weights * per_bond["convexity_analytical"]).sum())
    else:
        weighted_ytm = None
        weighted_mod_dur = None
        weighted_conv = None

    shocks: list[dict[str, float]] = []
    for shock_bp in shock_grid_bp:
        dy = float(shock_bp) * BP_TO_DECIMAL
        exact_pnl = 0.0
        for rec in rows:
            _, _, shocked_dirty = bond_price(
                coupon_rate=float(rec["coupon_rate"]),
                maturity_years=float(rec["maturity_years"]),
                ytm=float(rec["ytm"]) + dy,
                face_usd=float(rec["face_usd"]),
                freq=int(rec["freq"]),
            )
            exact_pnl += shocked_dirty - float(rec["dirty_price_usd"])
        dur_only = -net_dv01 * float(shock_bp)
        dur_plus_conv = dur_only + 0.5 * total_dollar_conv * dy * dy
        shocks.append(
            {
                "shock_bp": float(shock_bp),
                "exact_pnl_usd": float(exact_pnl),
                "duration_only_pnl_usd": float(dur_only),
                "duration_convexity_pnl_usd": float(dur_plus_conv),
                "taylor_error_usd": float(exact_pnl - dur_plus_conv),
            }
        )

    return {
        "n_bonds": len(rows),
        "total_clean_usd": total_clean,
        "total_dirty_usd": total_dirty,
        "gross_dirty_usd": gross_dirty,
        "net_dv01_analytical_usd": net_dv01,
        "net_dv01_effective_usd": net_dv01_eff,
        "total_dollar_convexity_usd": total_dollar_conv,
        "mv_weighted_ytm": weighted_ytm,
        "mv_weighted_mod_duration_yrs": weighted_mod_dur,
        "mv_weighted_convexity": weighted_conv,
        "bonds": rows,
        "parallel_shocks": shocks,
    }


def curve_weights(
    dv01_short_usd: float,
    dv01_long_usd: float,
    target_leg_dv01_usd: float = 1000.0,
) -> CurveWeights:
    """Compute DV01-neutral 2-leg curve (steepener) weights.

    Sign convention: positive target_leg_dv01_usd goes long the short-maturity leg
    and short the long-maturity leg (steepener).

    Args:
        dv01_short_usd: Positive unit DV01 (USD/bp) of the short-maturity instrument.
        dv01_long_usd: Positive unit DV01 (USD/bp) of the long-maturity instrument.
        target_leg_dv01_usd: Desired signed DV01 (USD/bp) on the short-maturity leg.

    Returns:
        CurveWeights with exact unit counts and zero net parallel DV01.
    """
    if dv01_short_usd <= 0.0 or dv01_long_usd <= 0.0:
        msg = "Unit DV01s must be strictly positive"
        raise ValueError(msg)
    short_units = target_leg_dv01_usd / dv01_short_usd
    long_units = -target_leg_dv01_usd / dv01_long_usd
    short_dv01 = short_units * dv01_short_usd
    long_dv01 = long_units * dv01_long_usd
    return CurveWeights(
        dv01_short_usd=float(dv01_short_usd),
        dv01_long_usd=float(dv01_long_usd),
        target_leg_dv01_usd=float(target_leg_dv01_usd),
        short_leg_units=float(short_units),
        long_leg_units=float(long_units),
        short_leg_dv01_usd=float(short_dv01),
        long_leg_dv01_usd=float(long_dv01),
        net_dv01_usd=float(short_dv01 + long_dv01),
    )


def butterfly_weights(
    dv01_short_usd: float,
    dv01_belly_usd: float,
    dv01_long_usd: float,
    *,
    belly_dv01_usd: float = 1000.0,
    short_wing_share: float = 0.5,
    mode: str = "equal_dv01",
    pc1_loadings: tuple[float, float, float] | None = None,
    pc2_loadings: tuple[float, float, float] | None = None,
) -> ButterflyWeights:
    """Compute 3-leg butterfly weights (long belly vs short wings).

    Supports:
    - `equal_dv01`: DV01-neutral fly splitting wing DV01 as `short_wing_share` / `1 - share`.
    - `pc_neutral`: solves for wing DV01s neutralizing both PC1 (level) and PC2 (slope).

    Args:
        dv01_short_usd: Positive unit DV01 (USD/bp) of the short wing.
        dv01_belly_usd: Positive unit DV01 (USD/bp) of the belly.
        dv01_long_usd: Positive unit DV01 (USD/bp) of the long wing.
        belly_dv01_usd: Target signed DV01 (USD/bp) on the belly leg (positive = long belly).
        short_wing_share: Fraction of offsetting DV01 on short wing when mode='equal_dv01'.
        mode: Either 'equal_dv01' or 'pc_neutral'.
        pc1_loadings: Tuple (L1_short, L1_belly, L1_long) required if mode='pc_neutral'.
        pc2_loadings: Tuple (L2_short, L2_belly, L2_long) required if mode='pc_neutral'.

    Returns:
        ButterflyWeights with leg DV01s, units, net DV01, and optional PC1/PC2 residuals.
    """
    if dv01_short_usd <= 0.0 or dv01_belly_usd <= 0.0 or dv01_long_usd <= 0.0:
        msg = "All leg unit DV01s must be strictly positive"
        raise ValueError(msg)

    if mode == "equal_dv01":
        if not 0.0 <= short_wing_share <= 1.0:
            msg = f"short_wing_share must be in [0, 1], got {short_wing_share}"
            raise ValueError(msg)
        short_dv01 = -short_wing_share * belly_dv01_usd
        long_dv01 = -(1.0 - short_wing_share) * belly_dv01_usd
    elif mode == "pc_neutral":
        if pc1_loadings is None or pc2_loadings is None:
            msg = "pc1_loadings and pc2_loadings are required for mode='pc_neutral'"
            raise ValueError(msg)
        mat = np.array(
            [
                [pc1_loadings[0], pc1_loadings[2]],
                [pc2_loadings[0], pc2_loadings[2]],
            ],
            dtype=float,
        )
        if abs(float(np.linalg.det(mat))) < 1e-12:
            msg = "Singular PC1/PC2 wing loading matrix; cannot solve PC-neutral butterfly"
            raise ValueError(msg)
        rhs = -belly_dv01_usd * np.array([pc1_loadings[1], pc2_loadings[1]], dtype=float)
        sol = np.linalg.solve(mat, rhs)
        short_dv01 = float(sol[0])
        long_dv01 = float(sol[1])
    else:
        msg = f"Unknown butterfly mode '{mode}'; expected 'equal_dv01' or 'pc_neutral'"
        raise ValueError(msg)

    res_pc1: float | None = None
    res_pc2: float | None = None
    if pc1_loadings is not None and pc2_loadings is not None:
        dv01_vec = np.array([short_dv01, belly_dv01_usd, long_dv01], dtype=float)
        res_pc1 = float(np.dot(pc1_loadings, dv01_vec))
        res_pc2 = float(np.dot(pc2_loadings, dv01_vec))

    return ButterflyWeights(
        mode=mode,
        belly_dv01_usd=float(belly_dv01_usd),
        short_wing_dv01_usd=float(short_dv01),
        long_wing_dv01_usd=float(long_dv01),
        short_wing_units=float(short_dv01 / dv01_short_usd),
        belly_units=float(belly_dv01_usd / dv01_belly_usd),
        long_wing_units=float(long_dv01 / dv01_long_usd),
        net_dv01_usd=float(short_dv01 + belly_dv01_usd + long_dv01),
        residual_pc1_usd=res_pc1,
        residual_pc2_usd=res_pc2,
    )


def _build_parser() -> argparse.ArgumentParser:
    """Create CLI argument parser for bond_risk.py."""
    parser = argparse.ArgumentParser(
        description="Bond price, YTM, DV01, convexity, portfolio aggregation, and curve/fly sizing."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_bond = sub.add_parser("bond", help="Compute price, duration, DV01, and convexity of a bond.")
    p_bond.add_argument("--coupon", type=float, required=True, help="Annual coupon in decimal.")
    p_bond.add_argument("--maturity", type=float, required=True, help="Maturity in years.")
    p_bond.add_argument("--ytm", type=float, default=None, help="Annual YTM in decimal.")
    p_bond.add_argument("--clean-price", type=float, default=None, help="Solve YTM from clean px.")
    p_bond.add_argument("--face", type=float, default=100.0, help="Face value in USD.")
    p_bond.add_argument("--freq", type=int, default=2, help="Coupons per year (default 2).")
    p_bond.add_argument("--bump-bp", type=float, default=1.0, help="Bump size in bp (default 1.0).")

    p_port = sub.add_parser("portfolio", help="Aggregate risk & parallel shocks for a bond CSV.")
    p_port.add_argument("csv_path", type=Path, help="Input CSV with bond portfolio rows.")
    p_port.add_argument("--out", type=Path, default=None, help="Optional JSON output path.")

    p_curve = sub.add_parser("curve", help="Compute DV01-neutral 2-leg curve trade weights.")
    p_curve.add_argument("--dv01-short", type=float, required=True, help="Short leg unit DV01.")
    p_curve.add_argument("--dv01-long", type=float, required=True, help="Long leg unit DV01.")
    p_curve.add_argument("--target-dv01", type=float, default=1000.0, help="Target leg DV01 USD.")

    p_fly = sub.add_parser("butterfly", help="Compute 3-leg butterfly weights.")
    p_fly.add_argument("--dv01-short", type=float, required=True, help="Short wing unit DV01.")
    p_fly.add_argument("--dv01-belly", type=float, required=True, help="Belly unit DV01.")
    p_fly.add_argument("--dv01-long", type=float, required=True, help="Long wing unit DV01.")
    p_fly.add_argument("--belly-dv01", type=float, default=1000.0, help="Target belly DV01 USD.")
    p_fly.add_argument("--mode", choices=["equal_dv01", "pc_neutral"], default="equal_dv01")
    p_fly.add_argument("--short-share", type=float, default=0.5, help="Short wing DV01 share.")
    p_fly.add_argument("--pc1", type=float, nargs=3, default=None, help="PC1 loadings (s b l).")
    p_fly.add_argument("--pc2", type=float, nargs=3, default=None, help="PC2 loadings (s b l).")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run bond_risk CLI."""
    args = _build_parser().parse_args(argv)
    if args.cmd == "bond":
        if args.ytm is None and args.clean_price is None:
            msg = "Provide either --ytm or --clean-price"
            raise ValueError(msg)
        ytm_val = (
            float(args.ytm)
            if args.ytm is not None
            else bond_ytm(
                target_price_usd=float(args.clean_price),
                coupon_rate=float(args.coupon),
                maturity_years=float(args.maturity),
                face_usd=abs(float(args.face)),
                freq=int(args.freq),
                is_clean=True,
            )
        )
        res: object = asdict(
            bond_risk(
                coupon_rate=float(args.coupon),
                maturity_years=float(args.maturity),
                ytm=ytm_val,
                face_usd=float(args.face),
                freq=int(args.freq),
                bump_bp=float(args.bump_bp),
            )
        )
    elif args.cmd == "portfolio":
        df = pd.read_csv(args.csv_path)
        res = portfolio_bond_risk(df)
        if args.out is not None:
            args.out.write_text(json.dumps(res, indent=2), encoding="utf-8")
    elif args.cmd == "curve":
        res = asdict(
            curve_weights(
                dv01_short_usd=float(args.dv01_short),
                dv01_long_usd=float(args.dv01_long),
                target_leg_dv01_usd=float(args.target_dv01),
            )
        )
    else:
        pc1_t = tuple(args.pc1) if args.pc1 is not None else None
        pc2_t = tuple(args.pc2) if args.pc2 is not None else None
        res = asdict(
            butterfly_weights(
                dv01_short_usd=float(args.dv01_short),
                dv01_belly_usd=float(args.dv01_belly),
                dv01_long_usd=float(args.dv01_long),
                belly_dv01_usd=float(args.belly_dv01),
                short_wing_share=float(args.short_share),
                mode=str(args.mode),
                pc1_loadings=pc1_t,
                pc2_loadings=pc2_t,
            )
        )
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
