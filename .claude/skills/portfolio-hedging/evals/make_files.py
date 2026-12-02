#!/usr/bin/env python3
"""Generate deterministic eval input files for portfolio-hedging (not committed)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import key_rate as kr  # noqa: E402
import ph_simulate as sim  # noqa: E402


def _build_case_ctd_and_roll(base_dir: Path) -> None:
    """Create inputs for eval 1: ctd-futures-and-roll-hedge."""
    out = base_dir / "ctd-futures-and-roll-hedge" / "files"
    out.mkdir(parents=True, exist_ok=True)
    bonds_df, _ = sim.sim_bond_portfolio(style="diversified")
    bonds_df.to_csv(out / "portfolio_bonds.csv", index=False)

    basket_df, meta = sim.sim_ctd_basket(near_switch=True)
    basket_df.to_csv(out / "front_zn_basket.csv", index=False)

    # Deferred contract has a longer CTD (higher DV01 per contract by ~6.6%),
    # demonstrating why a naive 1-for-1 roll creates meaningful duration drift.
    roll_meta = {
        "front_futures_price": meta["futures_price"],
        "repo_rate": meta["repo_rate"],
        "days_to_delivery": meta["days_to_delivery"],
        "contract_face_usd": 100_000.0,
        "back_futures_price": round(float(meta["futures_price"]) - 0.3125, 4),
        "back_ctd_bond_id": "ZN_BACK_CTD_7Y6M",
        "back_ctd_dv01_per_100": 0.0628,
        "back_ctd_cf": 0.8580,
        "tick_value_usd": 15.625,
        "roll_spread_ticks": 0.5,
    }
    (out / "futures_and_roll_params.json").write_text(
        json.dumps(roll_meta, indent=2), encoding="utf-8"
    )


def _build_case_nonparallel_curve(base_dir: Path) -> None:
    """Create inputs for eval 2: nonparallel-curve-pca-and-krd."""
    out = base_dir / "nonparallel-curve-pca-and-krd" / "files"
    out.mkdir(parents=True, exist_ok=True)
    bonds_df, curve_df = sim.sim_bond_portfolio(style="barbell_bullet")
    bonds_df.to_csv(out / "barbell_bullet_portfolio.csv", index=False)
    curve_df.to_csv(out / "zero_curve.csv", index=False)

    hedges_df = pd.DataFrame(
        [
            {
                "bond_id": "HEDGE_2Y",
                "coupon_rate": 0.0425,
                "maturity_years": 2.0,
                "face_usd": 1_000_000.0,
                "freq": 2,
            },
            {
                "bond_id": "HEDGE_10Y",
                "coupon_rate": 0.04375,
                "maturity_years": 10.0,
                "face_usd": 1_000_000.0,
                "freq": 2,
            },
            {
                "bond_id": "HEDGE_30Y",
                "coupon_rate": 0.0475,
                "maturity_years": 30.0,
                "face_usd": 1_000_000.0,
                "freq": 2,
            },
        ]
    )
    hedges_df.to_csv(out / "candidate_hedges.csv", index=False)

    yields_df, _ = sim.sim_yield_curve_panel(n_days=750, seed=31)
    yields_df.to_csv(out / "yield_history_bp.csv", index=False)

    # Map portfolio and candidate hedge KR01s onto the 7 PCA yield curve tenors
    pca_tenors = [2.0, 3.0, 5.0, 7.0, 10.0, 20.0, 30.0]
    pca_names = ["2y", "3y", "5y", "7y", "10y", "20y", "30y"]
    pca_curve = curve_df[curve_df["tenor_years"].isin(pca_tenors)].reset_index(drop=True)
    target_prof = kr.portfolio_key_rate_profile(bonds_df, pca_curve)
    hedge_prof = kr.portfolio_key_rate_profile(hedges_df, pca_curve)

    target_kr01_raw = target_prof["portfolio_kr01_usd"]
    target_kr01_vals = target_kr01_raw if isinstance(target_kr01_raw, list) else []
    exp_rows: list[dict[str, object]] = [
        {
            "role": "target",
            "instrument": "BARBELL_VS_BULLET",
            **{
                name: round(float(val), 4)
                for name, val in zip(pca_names, target_kr01_vals, strict=True)
            },
        }
    ]
    hedge_bonds = hedge_prof["bonds"]
    if isinstance(hedge_bonds, list):
        for hb in hedge_bonds:
            exp_rows.append(
                {
                    "role": "hedge",
                    "instrument": str(hb["bond_id"]),
                    **{
                        name: round(float(val), 4)
                        for name, val in zip(pca_names, hb["kr01_usd"], strict=True)
                    },
                }
            )
    pd.DataFrame(exp_rows).to_csv(out / "pca_exposures.csv", index=False)


def _build_case_cross_hedge_audit(base_dir: Path) -> None:
    """Create inputs for eval 3: cross-hedge-breakdown-audit."""
    out = base_dir / "cross-hedge-breakdown-audit" / "files"
    out.mkdir(parents=True, exist_ok=True)
    ch_df, _ = sim.sim_cross_hedge_regime(
        n_days=750,
        break_day=500,
        beta_pre=1.25,
        beta_post=0.35,
        seed=32,
        include_dirty=True,
    )
    ch_df.to_csv(out / "credit_cross_hedge_raw.csv", index=False)

    reb_df = sim.sim_rebalance_drift(n_days=500, seed=33)
    reb_df.to_csv(out / "rebalance_drift.csv", index=False)


def generate_all(base_dir: Path = HERE) -> None:
    """Write every eval case's input files under base_dir."""
    _build_case_ctd_and_roll(base_dir)
    _build_case_nonparallel_curve(base_dir)
    _build_case_cross_hedge_audit(base_dir)


def main() -> int:
    """CLI entry point to generate eval files."""
    generate_all(HERE)
    print("portfolio-hedging eval files written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
