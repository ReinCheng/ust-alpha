#!/usr/bin/env python3
"""CME Treasury futures conversion factor, CTD analysis, futures DV01, and calendar roll."""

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
CME_NOTIONAL_COUPON = 0.06
CME_SEMIANNUAL_BASE = 1.0 + CME_NOTIONAL_COUPON / 2.0


@dataclass(frozen=True)
class FuturesHedgeResult:
    """Futures hedge sizing derived from CTD DV01 and conversion factor."""

    ctd_bond_id: str
    ctd_conversion_factor: float
    ctd_dv01_per_100: float
    contract_face_usd: float
    futures_dv01_usd: float
    target_portfolio_dv01_usd: float
    exact_contracts: float
    rounded_contracts: int
    residual_dv01_usd: float
    ctd_switch_risk: bool
    warnings: list[str]


@dataclass(frozen=True)
class FuturesRollResult:
    """DV01-matched Treasury futures calendar roll sizing and cost analysis."""

    front_contracts: float
    front_dv01_usd: float
    back_dv01_usd: float
    dv01_roll_ratio: float
    back_contracts_exact: float
    back_contracts_rounded: int
    naive_1to1_dv01_drift_usd: float
    matched_rounded_dv01_drift_usd: float
    calendar_spread_price: float
    roll_cost_usd: float
    roll_cost_bp_equiv: float
    warnings: list[str]


def _bond_price_dirty_per_100(
    coupon_rate: float,
    maturity_years: float,
    ytm: float,
    freq: int = 2,
) -> tuple[float, float]:
    """Compute (dirty_price_per_100, accrued_per_100) for a fixed-coupon bond."""
    exact_periods = maturity_years * freq
    n_periods = max(1, math.ceil(exact_periods - 1e-12))
    first_frac = min(1.0, max(1e-12, exact_periods - (n_periods - 1)))
    times = first_frac + np.arange(n_periods, dtype=float)
    cfs = np.full(n_periods, 100.0 * coupon_rate / freq, dtype=float)
    cfs[-1] += 100.0
    dirty = float(np.dot(cfs, (1.0 + ytm / freq) ** (-times)))
    accrued = 100.0 * (coupon_rate / freq) * (1.0 - first_frac)
    return dirty, accrued


def _bond_ytm_and_dv01_per_100(
    clean_price: float,
    coupon_rate: float,
    maturity_years: float,
    accrued_now: float | None = None,
    freq: int = 2,
) -> tuple[float, float]:
    """Infer YTM and analytical DV01 per 100 face from clean price."""
    _, est_accrued = _bond_price_dirty_per_100(coupon_rate, maturity_years, 0.04, freq=freq)
    accrued = est_accrued if accrued_now is None else accrued_now
    target_dirty = clean_price + accrued

    def resid(y: float) -> float:
        dirty, _ = _bond_price_dirty_per_100(coupon_rate, maturity_years, y, freq=freq)
        return dirty - target_dirty

    ytm = float(brentq(resid, -0.5, 2.0, xtol=1e-12, rtol=1e-12))
    dy = BP_TO_DECIMAL
    dirty_dn, _ = _bond_price_dirty_per_100(coupon_rate, maturity_years, ytm - dy, freq=freq)
    dirty_up, _ = _bond_price_dirty_per_100(coupon_rate, maturity_years, ytm + dy, freq=freq)
    dv01_per_100 = (dirty_dn - dirty_up) / 2.0
    return ytm, float(dv01_per_100)


def cme_conversion_factor(
    coupon_rate: float,
    years_to_maturity: int,
    months_to_maturity: int,
    contract_type: str = "quarter",
) -> float:
    """Compute exact CME 6% notional Treasury futures conversion factor (4 decimal places).

    Formula matches CME Group specification:
      Factor = a * (coupon/2 + c + d) - b
    where remaining months z are rounded down to quarters (0, 3, 6, 9) for 10Y/20Y/30Y
    contracts (`contract_type='quarter'`: ZN, TN, TWE, ZB, UB) or kept in 1-month
    increments (`contract_type='month'`: ZT, Z3N, ZF).

    Args:
        coupon_rate: Annual coupon rate in decimal (e.g. 0.045 for 4.5%).
        years_to_maturity: Whole years from first day of delivery month to maturity.
        months_to_maturity: Additional whole months (0..11) from first day of delivery month.
        contract_type: 'quarter' (ZN/TN/TWE/ZB/UB) or 'month' (ZT/Z3N/ZF).

    Returns:
        Conversion factor rounded to 4 decimal places.
    """
    if coupon_rate < 0.0:
        msg = f"coupon_rate must be non-negative, got {coupon_rate}"
        raise ValueError(msg)
    if years_to_maturity < 0 or not 0 <= months_to_maturity <= 11:
        msg = (
            f"years_to_maturity must be >= 0 and months_to_maturity in 0..11, "
            f"got years={years_to_maturity}, months={months_to_maturity}"
        )
        raise ValueError(msg)
    if contract_type not in ("quarter", "month"):
        msg = f"contract_type must be 'quarter' or 'month', got '{contract_type}'"
        raise ValueError(msg)

    if contract_type == "quarter":
        z_months = (months_to_maturity // 3) * 3
        v_months = z_months if z_months < 7 else 3
    else:
        z_months = months_to_maturity
        v_months = z_months if z_months < 7 else z_months - 6

    a_term = 1.0 / (CME_SEMIANNUAL_BASE ** (v_months / 6.0))
    b_term = (coupon_rate / 2.0) * ((6 - v_months) / 6.0)
    c_exp = 2 * years_to_maturity if z_months < 7 else 2 * years_to_maturity + 1
    c_term = 1.0 / (CME_SEMIANNUAL_BASE**c_exp)
    d_term = (coupon_rate / CME_NOTIONAL_COUPON) * (1.0 - c_term)
    raw_cf = a_term * (coupon_rate / 2.0 + c_term + d_term) - b_term
    return round(float(raw_cf), 4)


def _analyze_deliverable_row(
    rec: dict[str, object],
    futures_price: float,
    repo_rate: float,
    days_to_delivery: int,
    *,
    contract_face_usd: float,
    contract_type: str,
) -> dict[str, object]:
    """Compute basis, carry, IRR, and implied futures DV01 for one deliverable bond."""
    coupon = float(rec["coupon_rate"])
    mat_yrs = float(rec["maturity_years"])
    clean_px = float(rec["clean_price"])
    acc_now = float(rec["accrued_now"])
    acc_del = float(rec["accrued_delivery"])
    interim_cpn = float(rec.get("interim_coupon", 0.0) or 0.0)
    days_cpn = float(rec.get("days_coupon_to_delivery", 0.0) or 0.0)

    cf_val = (
        float(rec["cf"])
        if "cf" in rec and pd.notna(rec["cf"])
        else cme_conversion_factor(
            coupon_rate=coupon,
            years_to_maturity=int(rec["delivery_years"]),
            months_to_maturity=int(rec["delivery_months"]),
            contract_type=contract_type,
        )
    )

    dirty_px = clean_px + acc_now
    invoice_px = futures_price * cf_val + acc_del
    gross_basis = clean_px - futures_price * cf_val
    reinv_cpn = interim_cpn * (1.0 + repo_rate * days_cpn / 360.0)
    carry = (acc_del - acc_now + reinv_cpn) - dirty_px * repo_rate * (days_to_delivery / 360.0)
    net_basis = gross_basis - carry
    denom = dirty_px * (days_to_delivery / 360.0) - interim_cpn * (days_cpn / 360.0)
    if denom <= 0.0:
        msg = f"Non-positive IRR financing denominator for bond {rec['bond_id']}"
        raise ValueError(msg)
    irr = (invoice_px + interim_cpn - dirty_px) / denom

    has_risk = (
        "ytm" in rec
        and pd.notna(rec["ytm"])
        and "dv01_per_100" in rec
        and pd.notna(rec["dv01_per_100"])
    )
    if has_risk:
        ytm_val = float(rec["ytm"])
        dv01_100 = float(rec["dv01_per_100"])
    else:
        ytm_val, dv01_100 = _bond_ytm_and_dv01_per_100(
            clean_price=clean_px,
            coupon_rate=coupon,
            maturity_years=mat_yrs,
            accrued_now=acc_now,
        )

    return {
        "bond_id": str(rec["bond_id"]),
        "coupon_rate": coupon,
        "maturity_years": mat_yrs,
        "cf": cf_val,
        "clean_price": clean_px,
        "dirty_price": dirty_px,
        "invoice_price": invoice_px,
        "gross_basis_pts": gross_basis,
        "gross_basis_32nds": gross_basis * 32.0,
        "carry_pts": carry,
        "net_basis_pts": net_basis,
        "net_basis_32nds": net_basis * 32.0,
        "implied_repo_rate": irr,
        "ytm": ytm_val,
        "dv01_per_100": dv01_100,
        "implied_futures_dv01_usd": (dv01_100 / cf_val) * (contract_face_usd / 100.0),
    }


def deliverable_basket_analysis(
    basket_df: pd.DataFrame,
    futures_price: float,
    repo_rate: float,
    days_to_delivery: int,
    *,
    contract_face_usd: float = 100_000.0,
    contract_type: str = "quarter",
) -> dict[str, object]:
    """Rank a CME Treasury futures deliverable basket by IRR and net basis to identify CTD.

    Args:
        basket_df: DataFrame with columns `bond_id`, `coupon_rate`, `maturity_years`,
            `delivery_years`, `delivery_months`, `clean_price`, `accrued_now`,
            `accrued_delivery`, and optional `interim_coupon`, `days_coupon_to_delivery`,
            `cf`, `ytm`, `dv01_per_100`.
        futures_price: Futures price per 100 face (decimal, e.g. 110.50).
        repo_rate: Term repo financing rate to delivery in decimal (ACT/360).
        days_to_delivery: Calendar days from settlement to delivery (> 0).
        contract_face_usd: Contract notional face in USD ($100k for ZN/ZF/ZB/UB; $200k for ZT).
        contract_type: 'quarter' or 'month' for CME CF rounding.

    Returns:
        Dictionary with ranked basket rows, identified CTD, futures DV01, and switch warnings.
    """
    required = {
        "bond_id",
        "coupon_rate",
        "maturity_years",
        "delivery_years",
        "delivery_months",
        "clean_price",
        "accrued_now",
        "accrued_delivery",
    }
    missing = required - set(basket_df.columns)
    if missing:
        msg = f"Missing required basket columns: {sorted(missing)}"
        raise ValueError(msg)
    if basket_df.empty:
        msg = "Deliverable basket DataFrame is empty"
        raise ValueError(msg)
    if futures_price <= 0.0 or days_to_delivery <= 0:
        msg = "futures_price and days_to_delivery must be strictly positive"
        raise ValueError(msg)

    rows = [
        _analyze_deliverable_row(
            rec,
            futures_price,
            repo_rate,
            days_to_delivery,
            contract_face_usd=contract_face_usd,
            contract_type=contract_type,
        )
        for rec in basket_df.to_dict(orient="records")
    ]

    ranked_irr = sorted(rows, key=lambda r: float(r["implied_repo_rate"]), reverse=True)
    ranked_nb = sorted(rows, key=lambda r: float(r["net_basis_pts"]))
    ctd = ranked_irr[0]
    warnings: list[str] = []

    if str(ranked_irr[0]["bond_id"]) != str(ranked_nb[0]["bond_id"]):
        warnings.append(
            f"IRR winner ({ranked_irr[0]['bond_id']}) differs from lowest net-basis bond "
            f"({ranked_nb[0]['bond_id']}); inspect repo rate, accrued interest, or interim coupons."
        )

    irr_gap_bp: float | None = None
    nb_gap_32nds: float | None = None
    ctd_switch_risk = False
    if len(ranked_irr) >= 2:
        runner_up = ranked_irr[1]
        irr_gap_bp = (float(ctd["implied_repo_rate"]) - float(runner_up["implied_repo_rate"])) * 1e4
        nb_gap_32nds = float(runner_up["net_basis_32nds"]) - float(ctd["net_basis_32nds"])
        if irr_gap_bp < 25.0:
            ctd_switch_risk = True
            warnings.append(
                f"CTD switch proximity: runner-up {runner_up['bond_id']} is only "
                f"{irr_gap_bp:.1f} bp below CTD IRR; futures DV01 is sensitive to CTD switching."
            )

    if abs(float(ctd["ytm"]) - CME_NOTIONAL_COUPON) < 0.0075:
        ctd_switch_risk = True
        warnings.append(
            f"CTD yield ({float(ctd['ytm']) * 100:.2f}%) is within 75 bp of the 6% notional "
            "coupon; delivery-option negative convexity and CTD switch risk are elevated."
        )

    if float(ctd["net_basis_pts"]) < -1e-4:
        warnings.append(
            f"Negative net basis ({float(ctd['net_basis_32nds']):.2f} 32nds) for CTD; "
            "check for stale cash/futures quotes or cash-and-carry arbitrage."
        )

    return {
        "ctd_bond_id": str(ctd["bond_id"]),
        "ctd_cf": float(ctd["cf"]),
        "ctd_irr": float(ctd["implied_repo_rate"]),
        "ctd_net_basis_32nds": float(ctd["net_basis_32nds"]),
        "ctd_dv01_per_100": float(ctd["dv01_per_100"]),
        "futures_dv01_usd": float(ctd["implied_futures_dv01_usd"]),
        "irr_gap_to_runner_up_bp": irr_gap_bp,
        "net_basis_gap_to_runner_up_32nds": nb_gap_32nds,
        "ctd_switch_risk": ctd_switch_risk,
        "warnings": warnings,
        "basket": ranked_irr,
    }


def futures_hedge_contracts(
    target_portfolio_dv01_usd: float,
    ctd_dv01_per_100: float,
    ctd_cf: float,
    *,
    contract_face_usd: float = 100_000.0,
    ctd_bond_id: str = "CTD",
    ctd_switch_risk: bool = False,
    warnings: Sequence[str] = (),
) -> FuturesHedgeResult:
    """Size Treasury futures hedge contracts from CTD DV01 and conversion factor.

    Sign convention: positive target_portfolio_dv01_usd (long bonds) yields negative
    contract count (short futures) so net DV01 is neutralized.

    Args:
        target_portfolio_dv01_usd: Signed DV01 (USD/bp) of the portfolio to hedge.
        ctd_dv01_per_100: CTD bond DV01 per 100 par (> 0).
        ctd_cf: CME conversion factor of the CTD bond (> 0).
        contract_face_usd: Futures contract face value in USD.
        ctd_bond_id: Identifier of the CTD bond.
        ctd_switch_risk: Flag indicating elevated CTD switch risk.
        warnings: Upstream warnings from basket analysis.

    Returns:
        FuturesHedgeResult with exact/rounded contracts and residual DV01.
    """
    if ctd_dv01_per_100 <= 0.0 or ctd_cf <= 0.0 or contract_face_usd <= 0.0:
        msg = "ctd_dv01_per_100, ctd_cf, and contract_face_usd must be strictly positive"
        raise ValueError(msg)

    fut_dv01 = (ctd_dv01_per_100 / ctd_cf) * (contract_face_usd / 100.0)
    exact_n = -target_portfolio_dv01_usd / fut_dv01
    rounded_n = round(exact_n)
    residual = target_portfolio_dv01_usd + rounded_n * fut_dv01
    return FuturesHedgeResult(
        ctd_bond_id=ctd_bond_id,
        ctd_conversion_factor=float(ctd_cf),
        ctd_dv01_per_100=float(ctd_dv01_per_100),
        contract_face_usd=float(contract_face_usd),
        futures_dv01_usd=float(fut_dv01),
        target_portfolio_dv01_usd=float(target_portfolio_dv01_usd),
        exact_contracts=float(exact_n),
        rounded_contracts=int(rounded_n),
        residual_dv01_usd=float(residual),
        ctd_switch_risk=bool(ctd_switch_risk),
        warnings=list(warnings),
    )


def futures_roll_analysis(
    front_dv01_usd: float,
    back_dv01_usd: float,
    front_contracts: float,
    front_price: float,
    back_price: float,
    *,
    tick_value_usd: float = 15.625,
    spread_cost_ticks: float = 0.5,
) -> FuturesRollResult:
    """Compute DV01-matched Treasury futures roll ratio, drift, and roll execution cost.

    Args:
        front_dv01_usd: Positive DV01 per contract of the expiring front contract.
        back_dv01_usd: Positive DV01 per contract of the deferred back contract.
        front_contracts: Signed number of front contracts currently held.
        front_price: Front contract price (decimal points per 100 face).
        back_price: Back contract price (decimal points per 100 face).
        tick_value_usd: Dollar value of one minimum tick per contract.
        spread_cost_ticks: Estimated one-way half-spread plus fee cost of the roll in ticks.

    Returns:
        FuturesRollResult with DV01-matched back contract count, drift, and cost.
    """
    if front_dv01_usd <= 0.0 or back_dv01_usd <= 0.0:
        msg = "front_dv01_usd and back_dv01_usd must be strictly positive"
        raise ValueError(msg)
    if tick_value_usd <= 0.0 or spread_cost_ticks < 0.0:
        msg = "tick_value_usd must be positive and spread_cost_ticks non-negative"
        raise ValueError(msg)

    roll_ratio = front_dv01_usd / back_dv01_usd
    back_exact = front_contracts * roll_ratio
    back_rounded = round(back_exact)
    front_total_dv01 = front_contracts * front_dv01_usd
    naive_drift = front_contracts * back_dv01_usd - front_total_dv01
    matched_drift = back_rounded * back_dv01_usd - front_total_dv01
    cal_spread = front_price - back_price
    roll_cost_usd = abs(front_contracts) * spread_cost_ticks * tick_value_usd
    roll_cost_bp = roll_cost_usd / abs(front_total_dv01) if abs(front_total_dv01) > 1e-12 else 0.0

    warnings: list[str] = []
    if abs(roll_ratio - 1.0) > 0.03:
        warnings.append(
            f"DV01 roll ratio is {roll_ratio:.4f} (>{3}% away from 1.0); a naive 1-for-1 roll "
            f"would create {naive_drift:+.1f} USD/bp of unintended duration drift."
        )

    return FuturesRollResult(
        front_contracts=float(front_contracts),
        front_dv01_usd=float(front_dv01_usd),
        back_dv01_usd=float(back_dv01_usd),
        dv01_roll_ratio=float(roll_ratio),
        back_contracts_exact=float(back_exact),
        back_contracts_rounded=int(back_rounded),
        naive_1to1_dv01_drift_usd=float(naive_drift),
        matched_rounded_dv01_drift_usd=float(matched_drift),
        calendar_spread_price=float(cal_spread),
        roll_cost_usd=float(roll_cost_usd),
        roll_cost_bp_equiv=float(roll_cost_bp),
        warnings=warnings,
    )


def _build_parser() -> argparse.ArgumentParser:
    """Create CLI parser for futures_ctd.py."""
    parser = argparse.ArgumentParser(
        description="CME Treasury futures conversion factor, CTD, futures DV01, and roll sizing."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_cf = sub.add_parser("cf", help="Compute exact CME 6%% conversion factor.")
    p_cf.add_argument("--coupon", type=float, required=True, help="Annual coupon in decimal.")
    p_cf.add_argument("--years", type=int, required=True, help="Whole years from delivery month.")
    p_cf.add_argument("--months", type=int, required=True, help="Remaining whole months (0..11).")
    p_cf.add_argument("--contract-type", choices=["quarter", "month"], default="quarter")

    p_ctd = sub.add_parser("ctd", help="Rank deliverable basket CSV and identify CTD.")
    p_ctd.add_argument("basket_csv", type=Path, help="CSV of deliverable bonds.")
    p_ctd.add_argument("--futures-price", type=float, required=True, help="Futures price per 100.")
    p_ctd.add_argument("--repo-rate", type=float, required=True, help="Term repo rate (decimal).")
    p_ctd.add_argument("--days", type=int, required=True, help="Days to delivery.")
    p_ctd.add_argument("--face", type=float, default=100_000.0, help="Contract face USD.")
    p_ctd.add_argument("--contract-type", choices=["quarter", "month"], default="quarter")

    p_hedge = sub.add_parser("hedge", help="Size futures hedge from basket CSV or CTD inputs.")
    p_hedge.add_argument("--target-dv01", type=float, required=True, help="Portfolio DV01 USD/bp.")
    p_hedge.add_argument("--basket-csv", type=Path, default=None, help="Optional basket CSV.")
    p_hedge.add_argument("--futures-price", type=float, default=None, help="Futures price per 100.")
    p_hedge.add_argument("--repo-rate", type=float, default=None, help="Repo rate (decimal).")
    p_hedge.add_argument("--days", type=int, default=None, help="Days to delivery.")
    p_hedge.add_argument("--ctd-dv01-per-100", type=float, default=None, help="Manual CTD DV01.")
    p_hedge.add_argument("--ctd-cf", type=float, default=None, help="Manual CTD CF.")
    p_hedge.add_argument("--face", type=float, default=100_000.0, help="Contract face USD.")
    p_hedge.add_argument("--contract-type", choices=["quarter", "month"], default="quarter")

    p_roll = sub.add_parser("roll", help="Compute DV01-matched calendar roll ratio and cost.")
    p_roll.add_argument("--front-dv01", type=float, required=True, help="Front contract DV01 USD.")
    p_roll.add_argument("--back-dv01", type=float, required=True, help="Back contract DV01 USD.")
    p_roll.add_argument("--front-contracts", type=float, required=True, help="Signed front qty.")
    p_roll.add_argument("--front-price", type=float, required=True, help="Front futures price.")
    p_roll.add_argument("--back-price", type=float, required=True, help="Back futures price.")
    p_roll.add_argument("--tick-value", type=float, default=15.625, help="Tick value USD.")
    p_roll.add_argument("--spread-ticks", type=float, default=0.5, help="Roll cost in ticks.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run futures_ctd CLI."""
    args = _build_parser().parse_args(argv)
    if args.cmd == "cf":
        cf = cme_conversion_factor(
            coupon_rate=float(args.coupon),
            years_to_maturity=int(args.years),
            months_to_maturity=int(args.months),
            contract_type=str(args.contract_type),
        )
        res: object = {"conversion_factor": cf}
    elif args.cmd == "ctd":
        df = pd.read_csv(args.basket_csv)
        res = deliverable_basket_analysis(
            basket_df=df,
            futures_price=float(args.futures_price),
            repo_rate=float(args.repo_rate),
            days_to_delivery=int(args.days),
            contract_face_usd=float(args.face),
            contract_type=str(args.contract_type),
        )
    elif args.cmd == "hedge":
        if args.basket_csv is not None:
            if args.futures_price is None or args.repo_rate is None or args.days is None:
                msg = "--futures-price, --repo-rate, and --days are required with --basket-csv"
                raise ValueError(msg)
            df = pd.read_csv(args.basket_csv)
            analysis = deliverable_basket_analysis(
                basket_df=df,
                futures_price=float(args.futures_price),
                repo_rate=float(args.repo_rate),
                days_to_delivery=int(args.days),
                contract_face_usd=float(args.face),
                contract_type=str(args.contract_type),
            )
            warn_obj = analysis["warnings"]
            warn_list = [str(w) for w in warn_obj] if isinstance(warn_obj, list) else []
            res = asdict(
                futures_hedge_contracts(
                    target_portfolio_dv01_usd=float(args.target_dv01),
                    ctd_dv01_per_100=float(analysis["ctd_dv01_per_100"]),
                    ctd_cf=float(analysis["ctd_cf"]),
                    contract_face_usd=float(args.face),
                    ctd_bond_id=str(analysis["ctd_bond_id"]),
                    ctd_switch_risk=bool(analysis["ctd_switch_risk"]),
                    warnings=warn_list,
                )
            )
        else:
            if args.ctd_dv01_per_100 is None or args.ctd_cf is None:
                msg = "Provide either --basket-csv or both --ctd-dv01-per-100 and --ctd-cf"
                raise ValueError(msg)
            res = asdict(
                futures_hedge_contracts(
                    target_portfolio_dv01_usd=float(args.target_dv01),
                    ctd_dv01_per_100=float(args.ctd_dv01_per_100),
                    ctd_cf=float(args.ctd_cf),
                    contract_face_usd=float(args.face),
                )
            )
    else:
        res = asdict(
            futures_roll_analysis(
                front_dv01_usd=float(args.front_dv01),
                back_dv01_usd=float(args.back_dv01),
                front_contracts=float(args.front_contracts),
                front_price=float(args.front_price),
                back_price=float(args.back_price),
                tick_value_usd=float(args.tick_value),
                spread_cost_ticks=float(args.spread_ticks),
            )
        )
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
