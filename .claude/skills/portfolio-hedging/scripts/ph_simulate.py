#!/usr/bin/env python3
"""Deterministic synthetic datasets with known ground-truth answers for portfolio-hedging."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

CME_SEMIANNUAL_BASE = 1.03
STANDARD_TENORS = (2.0, 3.0, 5.0, 7.0, 10.0, 20.0, 30.0)
STANDARD_TENOR_NAMES = ("2y", "3y", "5y", "7y", "10y", "20y", "30y")


def _exact_cme_cf_quarter(coupon_rate: float, years: int, months: int) -> float:
    """Compute exact CME quarter-month conversion factor (for ZN/ZB/UB simulation)."""
    z = (months // 3) * 3
    v = z if z < 7 else 3
    a = 1.0 / (CME_SEMIANNUAL_BASE ** (v / 6.0))
    b = (coupon_rate / 2.0) * ((6 - v) / 6.0)
    c = 1.0 / (CME_SEMIANNUAL_BASE ** (2 * years if z < 7 else 2 * years + 1))
    d = (coupon_rate / 0.06) * (1.0 - c)
    return round(float(a * (coupon_rate / 2.0 + c + d) - b), 4)


def _bond_dirty_accrued_per_100(
    coupon_rate: float,
    maturity_years: float,
    ytm: float,
    freq: int = 2,
) -> tuple[float, float, float]:
    """Return (clean_price, accrued, dv01_per_100) for a fixed-coupon bond."""
    exact_p = maturity_years * freq
    n = max(1, math.ceil(exact_p - 1e-12))
    w = min(1.0, max(1e-12, exact_p - (n - 1)))
    t = w + np.arange(n, dtype=float)
    cfs = np.full(n, 100.0 * coupon_rate / freq, dtype=float)
    cfs[-1] += 100.0
    base = 1.0 + ytm / freq
    pv = cfs * (base ** (-t))
    dirty = float(np.sum(pv))
    accrued = 100.0 * (coupon_rate / freq) * (1.0 - w)
    clean = dirty - accrued
    mod_dur = float(np.sum((t / freq) * pv) / dirty) / base
    dv01_100 = dirty * mod_dur * 1e-4
    return clean, accrued, float(dv01_100)


def sim_bond_portfolio(style: str = "diversified") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate a synthetic Treasury bond portfolio and matching zero-rate curve.

    Args:
        style: 'diversified' (long-only multi-tenor book) or 'barbell_bullet' (zero net
            parallel DV01 barbell vs 10y bullet with large non-parallel curve exposure).

    Returns:
        Tuple of (bonds_df, curve_df).
    """
    curve_df = pd.DataFrame(
        {
            "tenor_years": [0.5, 1.0, 2.0, 3.0, 5.0, 7.0, 10.0, 20.0, 30.0],
            "zero_rate": [0.0430, 0.0425, 0.0415, 0.0412, 0.0418, 0.0428, 0.0440, 0.0468, 0.0475],
        }
    )

    if style == "diversified":
        bonds_df = pd.DataFrame(
            [
                {
                    "bond_id": "UST_2Y",
                    "coupon_rate": 0.0425,
                    "maturity_years": 2.0,
                    "ytm": 0.0415,
                    "face_usd": 15_000_000.0,
                    "freq": 2,
                },
                {
                    "bond_id": "UST_5Y",
                    "coupon_rate": 0.0400,
                    "maturity_years": 5.0,
                    "ytm": 0.0418,
                    "face_usd": 20_000_000.0,
                    "freq": 2,
                },
                {
                    "bond_id": "UST_7Y",
                    "coupon_rate": 0.04125,
                    "maturity_years": 7.0,
                    "ytm": 0.0428,
                    "face_usd": 12_000_000.0,
                    "freq": 2,
                },
                {
                    "bond_id": "UST_10Y",
                    "coupon_rate": 0.04375,
                    "maturity_years": 10.0,
                    "ytm": 0.0440,
                    "face_usd": 25_000_000.0,
                    "freq": 2,
                },
                {
                    "bond_id": "UST_20Y",
                    "coupon_rate": 0.04625,
                    "maturity_years": 20.0,
                    "ytm": 0.0468,
                    "face_usd": 8_000_000.0,
                    "freq": 2,
                },
            ]
        )
    elif style == "barbell_bullet":
        # Construct exact parallel-DV01-neutral 2y + 30y long barbell vs 10y short bullet
        _, _, dv01_2y = _bond_dirty_accrued_per_100(0.0425, 2.0, 0.0415)
        _, _, dv01_10y = _bond_dirty_accrued_per_100(0.04375, 10.0, 0.0440)
        _, _, dv01_30y = _bond_dirty_accrued_per_100(0.0475, 30.0, 0.0475)
        target_leg_dv01 = 25_000.0  # $25k/bp each wing, -$50k/bp belly
        face_2y = (target_leg_dv01 / dv01_2y) * 100.0
        face_30y = (target_leg_dv01 / dv01_30y) * 100.0
        face_10y = -(2.0 * target_leg_dv01 / dv01_10y) * 100.0
        bonds_df = pd.DataFrame(
            [
                {
                    "bond_id": "UST_2Y_WING",
                    "coupon_rate": 0.0425,
                    "maturity_years": 2.0,
                    "ytm": 0.0415,
                    "face_usd": round(face_2y, 2),
                    "freq": 2,
                },
                {
                    "bond_id": "UST_10Y_BELLY",
                    "coupon_rate": 0.04375,
                    "maturity_years": 10.0,
                    "ytm": 0.0440,
                    "face_usd": round(face_10y, 2),
                    "freq": 2,
                },
                {
                    "bond_id": "UST_30Y_WING",
                    "coupon_rate": 0.0475,
                    "maturity_years": 30.0,
                    "ytm": 0.0475,
                    "face_usd": round(face_30y, 2),
                    "freq": 2,
                },
            ]
        )
    else:
        msg = f"Unknown portfolio style '{style}'; expected 'diversified' or 'barbell_bullet'"
        raise ValueError(msg)

    return bonds_df, curve_df


def sim_ctd_basket(near_switch: bool = False) -> tuple[pd.DataFrame, dict[str, object]]:
    """Generate a CME 10Y Treasury futures (ZN) deliverable basket with known CTD.

    Args:
        near_switch: If True, price yields near 5.75% so the runner-up bond sits within
            ~15 bp IRR of the CTD, triggering a CTD-switch proximity warning.

    Returns:
        Tuple of (basket_df, metadata_dict) containing futures_price, repo_rate, days, and truth.
    """
    repo_rate = 0.0480
    days_to_delivery = 60
    base_ytm = 0.0565 if near_switch else 0.0435

    specs = [
        ("ZN_DELIV_6Y9M", 0.03875, 6.90, 6, 9, 0.0000),
        ("ZN_DELIV_7Y3M", 0.04125, 7.40, 7, 3, 0.0003),
        ("ZN_DELIV_7Y9M", 0.04375, 7.90, 7, 9, 0.0005),
        ("ZN_DELIV_8Y6M", 0.04500, 8.65, 8, 6, 0.0007),
        ("ZN_DELIV_9Y3M", 0.04625, 9.40, 9, 3, 0.0008),
        ("ZN_DELIV_9Y9M", 0.04750, 9.90, 9, 9, 0.0009),
    ]

    # Price bonds consistently and back out an arbitrage-free futures price from the CTD
    # with a small positive delivery-option net basis (e.g. 2/32nds for the CTD).
    temp_rows: list[dict[str, float | int | str]] = []
    for bond_id, cpn, mat_yrs, del_yrs, del_mos, spread in specs:
        ytm = base_ytm + spread
        clean_px, acc_now, dv01_100 = _bond_dirty_accrued_per_100(cpn, mat_yrs, ytm)
        acc_del = acc_now + 100.0 * cpn * (days_to_delivery / 365.0)
        cf = _exact_cme_cf_quarter(cpn, del_yrs, del_mos)
        dirty_px = clean_px + acc_now
        # Forward clean price at repo_rate
        fwd_dirty = dirty_px * (1.0 + repo_rate * days_to_delivery / 360.0)
        fwd_clean = fwd_dirty - acc_del
        implied_fut = fwd_clean / cf
        temp_rows.append(
            {
                "bond_id": bond_id,
                "coupon_rate": cpn,
                "maturity_years": mat_yrs,
                "delivery_years": del_yrs,
                "delivery_months": del_mos,
                "clean_price": round(clean_px, 6),
                "accrued_now": round(acc_now, 6),
                "accrued_delivery": round(acc_del, 6),
                "interim_coupon": 0.0,
                "days_coupon_to_delivery": 0.0,
                "cf": cf,
                "ytm": round(ytm, 6),
                "dv01_per_100": round(dv01_100, 6),
                "_implied_fut": implied_fut,
            }
        )

    # In arbitrage-free pricing, futures price sits slightly below min(fwd_clean / CF)
    # by the delivery option value. Make the minimum implied_fut bond the exact CTD.
    min_implied = min(float(r["_implied_fut"]) for r in temp_rows)
    option_discount = 0.04 if near_switch else 0.06
    futures_price = round(min_implied - option_discount, 4)

    # If near_switch is requested, adjust runner-up clean price slightly so IRR gap is ~12 bp
    sorted_by_fut = sorted(temp_rows, key=lambda r: float(r["_implied_fut"]))
    ctd_id = str(sorted_by_fut[0]["bond_id"])
    if near_switch and len(sorted_by_fut) >= 2:
        runner = sorted_by_fut[1]
        # Target runner implied_fut only 0.015 pts above CTD implied_fut -> ~10-15 bp IRR gap
        target_fwd_clean = (min_implied + 0.016) * float(runner["cf"])
        target_dirty = (target_fwd_clean + float(runner["accrued_delivery"])) / (
            1.0 + repo_rate * days_to_delivery / 360.0
        )
        runner["clean_price"] = round(target_dirty - float(runner["accrued_now"]), 6)

    clean_rows = [{k: v for k, v in r.items() if not k.startswith("_")} for r in temp_rows]
    basket_df = pd.DataFrame(clean_rows)
    meta: dict[str, object] = {
        "futures_price": futures_price,
        "repo_rate": repo_rate,
        "days_to_delivery": days_to_delivery,
        "contract_face_usd": 100_000.0,
        "expected_ctd_bond_id": ctd_id,
        "near_switch": near_switch,
    }
    return basket_df, meta


def sim_yield_curve_panel(
    n_days: int = 750,
    seed: int = 3,
    start_date: str = "2022-01-03",
) -> tuple[pd.DataFrame, dict[str, object]]:
    """Simulate a 3-factor yield curve panel (levels in bp) with exact orthogonal PCs.

    Args:
        n_days: Number of trading days to simulate.
        seed: Random seed for numpy default_rng.
        start_date: First business date.

    Returns:
        Tuple of (yields_df, truth_dict) where yields_df has `date` and 7 tenor columns in bp.
    """
    rng = np.random.default_rng(seed)
    tenors = np.asarray(STANDARD_TENORS, dtype=float)
    log_t = np.log(tenors)
    x_norm = (log_t - np.mean(log_t)) / np.std(log_t)

    # Build exact orthonormal Level, Slope, Curvature vectors via Gram-Schmidt
    v1 = np.ones_like(x_norm)
    v1 /= np.linalg.norm(v1)
    v2 = x_norm - np.dot(x_norm, v1) * v1
    v2 /= np.linalg.norm(v2)
    raw_v3 = x_norm**2
    v3 = raw_v3 - np.dot(raw_v3, v1) * v1 - np.dot(raw_v3, v2) * v2
    v3 /= np.linalg.norm(v3)
    # Orient PC3 so wings minus belly > 0
    if 0.5 * (v3[0] + v3[-1]) - v3[len(v3) // 2] < 0.0:
        v3 *= -1.0

    true_loadings = np.column_stack([v1, v2, v3])
    factor_stds = np.array([15.0, 5.5, 2.2], dtype=float)  # bp per factor shock
    idio_std = 0.35  # small idiosyncratic noise in bp

    factors = rng.normal(0.0, factor_stds, size=(n_days - 1, 3))
    noise = rng.normal(0.0, idio_std, size=(n_days - 1, len(tenors)))
    dy_bp = factors @ true_loadings.T + noise

    init_levels = np.array([415.0, 412.0, 418.0, 428.0, 440.0, 468.0, 475.0], dtype=float)
    levels = np.vstack([init_levels, init_levels + np.cumsum(dy_bp, axis=0)])
    dates = pd.bdate_range(start_date, periods=n_days).date

    df = pd.DataFrame(levels.round(4), columns=list(STANDARD_TENOR_NAMES))
    df.insert(0, "date", dates)
    truth: dict[str, object] = {
        "tenors": list(STANDARD_TENOR_NAMES),
        "true_loadings": true_loadings.tolist(),
        "factor_stds_bp": factor_stds.tolist(),
        "idio_std_bp": idio_std,
    }
    return df, truth


def sim_cross_hedge_regime(
    n_days: int = 750,
    break_day: int = 500,
    *,
    beta_pre: float = 1.25,
    beta_post: float = 0.35,
    seed: int = 4,
    start_date: str = "2021-01-04",
    include_dirty: bool = False,
) -> tuple[pd.DataFrame, dict[str, object]]:
    """Simulate a credit-vs-Treasury cross-hedge that works IS and breaks down OOS.

    Args:
        n_days: Total number of daily periods.
        break_day: Index where correlation and beta shift into stress regime.
        beta_pre: True hedge ratio in the calm pre-break regime.
        beta_post: True hedge ratio in the stress post-break regime.
        seed: Random seed.
        start_date: First business date.
        include_dirty: If True, inject 2 duplicate dates and 2 NaN rows for data-audit testing.

    Returns:
        Tuple of (returns_df, metadata_dict).
    """
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(start_date, periods=n_days).date
    hedge_ret = rng.normal(0.0, 0.0055, size=n_days)

    target_ret = np.empty(n_days, dtype=float)
    # Pre-break: tight hedge (R^2 ~ 0.88)
    target_ret[:break_day] = beta_pre * hedge_ret[:break_day] + rng.normal(
        0.0, 0.0024, size=break_day
    )
    # Post-break: credit decoupling (beta drops, idiosyncratic spread vol jumps -> R^2 ~ 0.06)
    n_post = n_days - break_day
    target_ret[break_day:] = beta_post * hedge_ret[break_day:] + rng.normal(
        -0.0004, 0.0085, size=n_post
    )

    target_px = 100.0 * np.exp(np.cumsum(target_ret))
    hedge_px = 100.0 * np.exp(np.cumsum(hedge_ret))

    df = pd.DataFrame(
        {
            "date": dates,
            "target_ret": np.round(target_ret, 6),
            "hedge_ret": np.round(hedge_ret, 6),
            "target_price": np.round(target_px, 4),
            "hedge_price": np.round(hedge_px, 4),
        }
    )

    if include_dirty:
        df.loc[15, "target_ret"] = np.nan
        df.loc[40, "hedge_ret"] = np.nan
        dup_rows = df.iloc[[25, 60]].copy()
        df = pd.concat([df, dup_rows], ignore_index=True)

    meta: dict[str, object] = {
        "n_days": n_days,
        "break_day": break_day,
        "oos_start": str(dates[break_day]),
        "beta_pre": beta_pre,
        "beta_post": beta_post,
        "include_dirty": include_dirty,
    }
    return df, meta


def sim_rebalance_drift(
    n_days: int = 500,
    seed: int = 5,
    start_date: str = "2022-01-03",
) -> pd.DataFrame:
    """Simulate a drifting true hedge ratio to compare static, periodic, and band rebalancing.

    Args:
        n_days: Number of trading days.
        seed: Random seed.
        start_date: First business date.

    Returns:
        DataFrame with columns `date`, `unhedged_ret`, `hedge_ret`, `target_h`.
    """
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(start_date, periods=n_days).date
    t_grid = np.linspace(0.0, 1.0, n_days)
    true_h = 0.85 + 0.60 * t_grid + 0.12 * np.sin(2.0 * math.pi * t_grid)
    noisy_est_h = true_h + rng.normal(0.0, 0.015, size=n_days)
    hedge_ret = rng.normal(0.0, 0.008, size=n_days)
    unhedged_ret = true_h * hedge_ret + rng.normal(0.0, 0.0012, size=n_days)
    return pd.DataFrame(
        {
            "date": dates,
            "unhedged_ret": np.round(unhedged_ret, 6),
            "hedge_ret": np.round(hedge_ret, 6),
            "target_h": np.round(noisy_est_h, 5),
        }
    )


def _build_parser() -> argparse.ArgumentParser:
    """Create CLI argument parser for simulate.py."""
    parser = argparse.ArgumentParser(
        description="Generate deterministic synthetic hedging datasets with known answers."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_port = sub.add_parser("portfolio", help="Generate bond portfolio CSV and zero curve CSV.")
    p_port.add_argument("--style", choices=["diversified", "barbell_bullet"], default="diversified")
    p_port.add_argument("--out-dir", type=Path, required=True)

    p_ctd = sub.add_parser("ctd-basket", help="Generate ZN deliverable basket CSV and metadata.")
    p_ctd.add_argument("--near-switch", action="store_true")
    p_ctd.add_argument("--out-dir", type=Path, required=True)

    p_yc = sub.add_parser("yield-curve", help="Generate 3-factor yield curve panel CSV.")
    p_yc.add_argument("--n-days", type=int, default=750)
    p_yc.add_argument("--seed", type=int, default=3)
    p_yc.add_argument("--out", type=Path, required=True)

    p_ch = sub.add_parser("cross-hedge", help="Generate regime-breaking cross-hedge returns CSV.")
    p_ch.add_argument("--n-days", type=int, default=750)
    p_ch.add_argument("--break-day", type=int, default=500)
    p_ch.add_argument("--seed", type=int, default=4)
    p_ch.add_argument("--dirty", action="store_true")
    p_ch.add_argument("--out", type=Path, required=True)

    p_reb = sub.add_parser("rebalance-drift", help="Generate drifting hedge-ratio CSV.")
    p_reb.add_argument("--n-days", type=int, default=500)
    p_reb.add_argument("--seed", type=int, default=5)
    p_reb.add_argument("--out", type=Path, required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run simulate CLI."""
    args = _build_parser().parse_args(argv)
    if args.cmd == "portfolio":
        args.out_dir.mkdir(parents=True, exist_ok=True)
        bonds_df, curve_df = sim_bond_portfolio(style=str(args.style))
        bonds_df.to_csv(args.out_dir / "bonds.csv", index=False)
        curve_df.to_csv(args.out_dir / "zero_curve.csv", index=False)
        print(json.dumps({"style": args.style, "n_bonds": len(bonds_df)}, indent=2))
    elif args.cmd == "ctd-basket":
        args.out_dir.mkdir(parents=True, exist_ok=True)
        basket_df, meta = sim_ctd_basket(near_switch=bool(args.near_switch))
        basket_df.to_csv(args.out_dir / "deliverable_basket.csv", index=False)
        (args.out_dir / "basket_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        print(json.dumps(meta, indent=2))
    elif args.cmd == "yield-curve":
        args.out.parent.mkdir(parents=True, exist_ok=True)
        df, truth = sim_yield_curve_panel(n_days=int(args.n_days), seed=int(args.seed))
        df.to_csv(args.out, index=False)
        print(json.dumps({"rows": len(df), "tenors": truth["tenors"]}, indent=2))
    elif args.cmd == "cross-hedge":
        args.out.parent.mkdir(parents=True, exist_ok=True)
        df, meta = sim_cross_hedge_regime(
            n_days=int(args.n_days),
            break_day=int(args.break_day),
            seed=int(args.seed),
            include_dirty=bool(args.dirty),
        )
        df.to_csv(args.out, index=False)
        print(json.dumps(meta, indent=2))
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        df = sim_rebalance_drift(n_days=int(args.n_days), seed=int(args.seed))
        df.to_csv(args.out, index=False)
        print(json.dumps({"rows": len(df)}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
