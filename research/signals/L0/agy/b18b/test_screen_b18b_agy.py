"""Known-answer unit tests of timing, causality, and accounting for screen_b18b_agy."""

import importlib.util
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pandas as pd
import pytest

from ustalpha.data import cash
from ustalpha.eval.desk_cost import DeskCost


def _load_screen_module() -> ModuleType:
    """Import sibling ``screen_b18b_agy.py`` without altering global ``sys.path``."""
    mod_path = Path(__file__).resolve().with_name("screen_b18b_agy.py")
    spec = importlib.util.spec_from_file_location("screen_b18b_agy", mod_path)
    if spec is None or spec.loader is None:
        msg = f"cannot load module spec from {mod_path}"
        raise RuntimeError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


scr: Any = _load_screen_module()


def _synthetic_desk_models(
    *,
    dv01_min_k: float = 0.25,
    dv01_max_k: float = 10.0,
    c1: float = 0.02,
    c2: float = 0.001,
) -> dict[str, DeskCost]:
    """Synthetic DeskCost map for deterministic unit tests (no private file read)."""
    names = (*scr.HEDGE_BUCKETS, *(n for _, n in scr.CASH_COST_BUCKETS))
    return {
        name: DeskCost(
            name=name,
            c1_bp=c1,
            c2_bp_per_k=c2,
            dv01_min_k=dv01_min_k,
            dv01_max_k=dv01_max_k,
            root=name if name in scr.HEDGE_BUCKETS else None,
        )
        for name in names
    }


def _flat_fut_marks(marked_dates: list[date], px: float = 100.0) -> dict[str, pd.DataFrame]:
    """Zero-move synthetic futures marks across all six roots."""
    n = len(marked_dates)
    durs = {"ZT": 1.7, "ZF": 4.0, "ZN": 6.2, "TN": 8.8, "ZB": 13.0, "UB": 20.0}
    return {
        root: pd.DataFrame(
            {
                "date": list(marked_dates),
                "instrument_id": np.full(n, 1000, dtype=np.int64),
                "symbol": [f"{root}M0"] * n,
                "mark_px": np.full(n, px, dtype=np.float64),
                "roll_out": np.zeros(n, dtype=bool),
                "next_px": np.full(n, np.nan, dtype=np.float64),
                "prev_px": np.full(n, px, dtype=np.float64),
                "dv01_bp": np.full(n, durs[root], dtype=np.float64),
                "ctd_mod_dur": np.full(n, durs[root], dtype=np.float64),
            }
        )
        for root in scr.HEDGE_BUCKETS
    }


# ---------------------------------------------------------------------------------------------
# C0 Item 2: Known-answer constant-yield bond across coupon date & 3-day holiday weekend
# ---------------------------------------------------------------------------------------------


def test_c0_item2_constant_yield_across_coupon_and_holiday_weekend() -> None:
    """Constant-yield bond across coupon date + Memorial Day weekend: zero jump, exact carry."""
    # May 2020: coupon date 2020-05-15 (Fri); Memorial Day 2020-05-25 (Mon).
    # Trade dates spanning both: 2020-05-12 .. 2020-05-27 (skipping weekends and 2020-05-25).
    next_bday = scr.build_bond_next_business_day_map(date(2020, 5, 1), date(2020, 5, 31))
    # Verify Memorial Day 2020-05-25 is skipped: Fri 2020-05-22 settles Tue 2020-05-26 (4 nights).
    assert next_bday[date(2020, 5, 22)] == date(2020, 5, 26)
    # Verify Good Friday 2020-04-10 is skipped by bond calendar too.
    apr_map = scr.build_bond_next_business_day_map(date(2020, 4, 1), date(2020, 4, 20))
    assert apr_map[date(2020, 4, 9)] == date(2020, 4, 13)

    marked = [
        date(2020, 5, 12),
        date(2020, 5, 13),
        date(2020, 5, 14),  # settles 2020-05-15 (coupon date -> coupon earned on 13->14 step!)
        date(2020, 5, 15),
        date(2020, 5, 18),
        date(2020, 5, 19),
        date(2020, 5, 20),
        date(2020, 5, 21),
        date(2020, 5, 22),  # settles 2020-05-26 (4 calendar nights across Memorial Day!)
        date(2020, 5, 26),
        date(2020, 5, 27),
    ]
    mat = date(2025, 5, 15)
    cpn = 5.0
    const_y = 4.0
    const_sofr = 2.0

    # Build constant-yield prices at exact bond-business-day settlement.
    bond_lookup: dict[tuple[int, str], scr.BondDayQuote] = {}
    for i, d in enumerate(marked):
        stl = next_bday[d]
        stl_np = np.array([stl], dtype="datetime64[D]")
        mat_np = np.array([mat], dtype="datetime64[D]")
        y_np = np.array([const_y], dtype=np.float64)
        c_np = np.array([cpn], dtype=np.float64)
        clean = float(cash.price_from_yield(y_np, c_np, mat_np, stl_np)[0])
        accr, n_rem = scr.accrued_and_coupons_remaining(stl_np, mat_np, c_np)
        dirty = clean + float(accr[0])
        dv01, dur = scr.cash_dv01_and_mod_dur(
            y_np, c_np, mat_np, stl_np, np.array([dirty], dtype=np.float64)
        )
        bond_lookup[(i, "TEST5Y")] = scr.BondDayQuote(
            settle_date=stl,
            coupon_pct=cpn,
            clean_eod_px=clean,
            accrued_100=float(accr[0]),
            dirty_eod_px=dirty,
            n_coupons_rem=int(n_rem[0]),
            eod_dv01_100=float(dv01[0]),
            eod_mod_dur=float(dur[0]),
            rem_years_dec=(mat - d).days / scr.DAYS_PER_YEAR,
            eod_buy_diff_bp=0.0,
            is_spike=False,
            survey_half_spread_bp=0.0,
        )

    rate_lookup = {date(2020, 5, 1) + timedelta(days=k): const_sofr for k in range(40)}
    intent = scr.TradeIntent(
        decision_idx=0,
        entry_idx=0,
        sched_exit_idx=len(marked) - 1,
        cusip="TEST5Y",
        hedge_bucket="ZF",
        cash_bucket="UST5YR",
        entry_s=2.5,
        entry_r_bp=2.0,
        entry_rem_years=5.0,
        entry_mod_dur_buy=bond_lookup[(0, "TEST5Y")].eod_mod_dur,
        hedge_kind="futures",
        hedge_legs=(scr.HedgeLegSpec(instrument="ZF", cost_bucket="ZF", weight=1.0),),
        used_fallback=False,
        fallback_reason="",
    )
    sim = scr.simulate_intents(
        [intent],
        marked,
        bond_lookup=bond_lookup,
        fut_marks=_flat_fut_marks(marked),
        rate_lookup=rate_lookup,
        specials_lookup={},
        night_to_op={},
        desk_models=_synthetic_desk_models(c1=0.02, c2=0.0),
    )

    # 1. Exact conservation between daily MTM and trade P&L (< 1e-12).
    assert sim.reconcile_gross_err_bp < 1e-12
    assert sim.reconcile_cost_err_bp < 1e-12
    assert sim.reconcile_net_err_bp < 1e-12
    assert sim.reconcile_stress_net_err_bp < 1e-12

    # 2. Check exact financed calendar nights: 2020-05-13 .. 2020-05-28 = 15 calendar nights.
    tr = sim.trades.iloc[0]
    assert int(tr["financed_days"]) == (date(2020, 5, 28) - date(2020, 5, 13)).days

    # 3. Zero P&L jump on coupon date (day index 2: 2020-05-13 -> 2020-05-14, settle 14 -> 15).
    # At constant 4% yield, daily dirty-price + coupon appreciation is ~4%/yr, financed at 2%/yr,
    # so net daily carry is ~2%/yr / (100 * mod_dur) ~ +0.012 bp per calendar day!
    daily_g = sim.daily["cash_gross_bp"].to_numpy(dtype=np.float64)
    q0 = bond_lookup[(0, "TEST5Y")]
    # Step 2 crosses coupon date 2020-05-15 (1 calendar night): must match non-coupon 1-night step.
    cpn_step_bp = daily_g[2]
    normal_1night_bp = daily_g[1]
    assert abs(cpn_step_bp - normal_1night_bp) < 0.005

    # Step 8 (Thu 21 -> Fri 22, settle Fri 22 -> Tue 26) spans 4 calendar nights over Memorial Day.
    # Compare against adjacent post-coupon 1-night step 7 (Wed 20 -> Thu 21, settle Thu 21 -> 22).
    memorial_4night_bp = daily_g[8]
    post_cpn_1night_bp = daily_g[7]
    assert abs(memorial_4night_bp / post_cpn_1night_bp - 4.0) < 0.01

    # Exact total trade cash gross equals (dirty_end - dirty_start + 2.5 coupon - fin) / dv01_0.
    q_end = bond_lookup[(len(marked) - 1, "TEST5Y")]
    expected_fin = q0.dirty_eod_px * (const_sofr / 100.0) * (15.0 / 360.0)
    expected_gross = (q_end.dirty_eod_px - q0.dirty_eod_px + cpn / 2.0 - expected_fin) / (
        q0.eod_dv01_100
    )
    assert abs(float(tr["cash_gross_bp"]) - expected_gross) < 1e-12


# ---------------------------------------------------------------------------------------------
# C0 Item 3: Strict causality test (perturbing day t eod_px and all t+1.. inputs)
# ---------------------------------------------------------------------------------------------


def _build_synthetic_panel_for_causality(
    dates: list[date],
    *,
    perturb_after_idx: int | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[tuple[date, str], float]]:
    """Build synthetic multi-bucket cash + auction + 11:30 futures dataset."""
    rng = np.random.default_rng(42)
    # 12 bonds spanning all 6 hedge buckets (2 per bucket -> fair + signal bonds).
    specs = [
        ("C_ZT1", date(2022, 6, 15), 2.0),
        ("C_ZT2", date(2023, 3, 15), 2.5),
        ("C_ZF1", date(2024, 6, 15), 2.25),
        ("C_ZF2", date(2025, 9, 15), 2.75),
        ("C_ZN1", date(2027, 2, 15), 2.5),
        ("C_ZN2", date(2027, 11, 15), 3.0),
        ("C_TN1", date(2029, 5, 15), 2.75),
        ("C_TN2", date(2030, 8, 15), 3.25),
        ("C_ZB1", date(2034, 5, 15), 3.5),
        ("C_ZB2", date(2038, 11, 15), 3.75),
        ("C_UB1", date(2044, 5, 15), 3.5),
        ("C_UB2", date(2048, 8, 15), 4.0),
    ]
    next_bday = scr.build_bond_next_business_day_map(dates[0], dates[-1])
    rows = []
    fut_moves: dict[tuple[date, str], float] = {}
    for d_i, d in enumerate(dates):
        stl = next_bday[d]
        for root in scr.HEDGE_BUCKETS:
            mv = 0.5
            if perturb_after_idx is not None and d_i > perturb_after_idx:
                mv = 15.0  # massive future move after day t
            fut_moves[(d, root)] = mv
        for cusip, mat, cpn in specs:
            rem_y = (mat - d).days / scr.DAYS_PER_YEAR
            # Smooth upward yield curve + small bond noise + cheapness spike on day t for C_ZN1.
            y = 2.0 + 0.05 * rem_y + float(rng.normal(0.0, 0.004))
            if cusip == "C_ZN1" and d_i == 45:
                y += 0.06  # +6 bp cheap -> triggers s >= 2.0
            if perturb_after_idx is not None and d_i > perturb_after_idx:
                y += 1.25  # huge perturbation to future buy_px
            buy_px = float(
                cash.price_from_yield(
                    np.array([y]),
                    np.array([cpn]),
                    np.array([mat], dtype="datetime64[D]"),
                    np.array([stl], dtype="datetime64[D]"),
                )[0]
            )
            eod_y = y
            if perturb_after_idx is not None and d_i >= perturb_after_idx:
                eod_y += 0.85  # perturb day t's OWN eod_px and all future eod_px!
            eod_px = float(
                cash.price_from_yield(
                    np.array([eod_y]),
                    np.array([cpn]),
                    np.array([mat], dtype="datetime64[D]"),
                    np.array([stl], dtype="datetime64[D]"),
                )[0]
            )
            rows.append(
                {
                    "date": pd.Timestamp(d),
                    "cusip": cusip,
                    "security_type": "note" if rem_y < 12 else "bond",
                    "coupon_pct": cpn,
                    "maturity": pd.Timestamp(mat),
                    "call_date": pd.NaT,
                    "buy_px": buy_px,
                    "sell_px": buy_px - 0.01,
                    "eod_px": eod_px,
                }
            )
    empty_auc = pd.DataFrame(
        columns=[
            "cusip",
            "auction_date",
            "security_type",
            "reopening",
            "cash_management_bill",
            "term_years",
            "original_issue_date",
            "issue_date",
        ]
    )
    return pd.DataFrame(rows), empty_auc, fut_moves


def test_c0_item3_strict_causality_perturbing_day_t_eod_and_future() -> None:
    """Perturbing day t eod_px and all t+1.. inputs leaves day t curve, r, s, intents identical."""
    bdays = pd.date_range("2020-01-02", periods=62, freq="B")
    dates = [ts.date() for ts in bdays if not scr.is_early_close(ts.date())]
    target_idx = 45
    target_day = dates[target_idx]
    next_bday = scr.build_bond_next_business_day_map(dates[0], dates[-1])
    desk_models = _synthetic_desk_models()
    fut_marks = _flat_fut_marks(dates)
    fut_durs = {
        r: fut_marks[r]["ctd_mod_dur"].to_numpy(dtype=np.float64) for r in scr.HEDGE_BUCKETS
    }

    def _run(
        perturb: int | None,
    ) -> tuple[pd.DataFrame, pd.DataFrame, list[scr.TradeIntent], list[scr.TradeIntent]]:
        px_df, auc_df, f_moves = _build_synthetic_panel_for_causality(
            dates, perturb_after_idx=perturb
        )
        _, elig, survey_d, _ = scr.build_base_cash_universe(px_df, auc_df, next_bday, f_moves)
        scored, fits = scr.fit_curve_and_score_panel(elig, survey_d)
        bl = scr.build_bond_eod_lookup(px_df, dates, next_bday)
        h1b = scr.select_cres1_intents(
            scored,
            dates,
            hedge_kind="futures",
            fut_ctd_durs=fut_durs,
            desk_models=desk_models,
            bond_lookup=bl,
        )
        h1c = scr.select_cres1_intents(
            scored,
            dates,
            hedge_kind="cash",
            fut_ctd_durs=fut_durs,
            desk_models=desk_models,
            bond_lookup=bl,
        )
        return scored, fits, h1b, h1c

    s0, f0, b0, c0 = _run(None)
    s1, f1, b1, c1 = _run(target_idx)

    # Day t universe, curve fit, residuals, and surprise s must be bit-for-bit identical.
    f0_t = f0.loc[f0["date"].eq(target_day)].reset_index(drop=True)
    f1_t = f1.loc[f1["date"].eq(target_day)].reset_index(drop=True)
    pd.testing.assert_frame_equal(f0_t, f1_t, check_exact=True)

    cols = ["cusip", "resid_bp", "resid_mean_bp", "resid_sd_bp", "surprise_s"]
    s0_t = s0.loc[s0["d"].eq(target_day), cols].sort_values("cusip").reset_index(drop=True)
    s1_t = s1.loc[s1["d"].eq(target_day), cols].sort_values("cusip").reset_index(drop=True)
    pd.testing.assert_frame_equal(s0_t, s1_t, check_exact=True)

    # Day t trade intents (both 18b and 18c) must be bit-for-bit identical and non-empty.
    b0_t = [x for x in b0 if x.decision_idx == target_idx]
    b1_t = [x for x in b1 if x.decision_idx == target_idx]
    c0_t = [x for x in c0 if x.decision_idx == target_idx]
    c1_t = [x for x in c1 if x.decision_idx == target_idx]
    assert len(b0_t) >= 1
    assert b0_t == b1_t
    assert c0_t == c1_t


# ---------------------------------------------------------------------------------------------
# GSW NSS dirty-price fit, OTR/WI/1st-OFR exclusion, hedges, specials, spike rule, floored SE
# ---------------------------------------------------------------------------------------------


def test_gsw_nss_dirty_price_exact_recovery_and_cheap_sign() -> None:
    """GSW dirty-price NSS solver recovers synthetic zero curve to <1e-8 bp & cheap -> r > 0."""
    settle_d = date(2020, 6, 15)
    beta_true = np.array([0.025, -0.015, 0.010, -0.008], dtype=np.float64)
    tau1, tau2 = 1.0, 8.0
    bonds = [
        (date(2022, 6, 15), 2.0, "ZT"),
        (date(2023, 6, 15), 2.5, "ZT"),
        (date(2025, 6, 15), 2.25, "ZF"),
        (date(2026, 6, 15), 3.0, "ZF"),
        (date(2027, 6, 15), 2.5, "ZN"),
        (date(2028, 6, 15), 3.25, "ZN"),
        (date(2030, 6, 15), 2.75, "TN"),
        (date(2031, 6, 15), 3.5, "TN"),
        (date(2035, 6, 15), 3.0, "ZB"),
        (date(2040, 6, 15), 4.0, "ZB"),
        (date(2045, 6, 15), 3.5, "UB"),
        (date(2050, 6, 15), 3.0, "UB"),
    ]
    mats = [b[0] for b in bonds]
    cpns = [b[1] for b in bonds]
    bkts = [b[2] for b in bonds]
    b_idx, t_cf, cf_amt = scr.build_cashflow_schedule(settle_d, mats, cpns)
    x_cf = scr.nss_design_matrix(t_cf, tau1, tau2)
    z = x_cf @ beta_true
    dirty_exact = np.bincount(b_idx, weights=cf_amt * np.exp(-t_cf * z), minlength=len(bonds))

    stl_np = np.array([settle_d] * len(bonds), dtype="datetime64[D]")
    mat_np = np.array(mats, dtype="datetime64[D]")
    cpn_np = np.array(cpns, dtype=np.float64)
    accr, _ = scr.accrued_and_coupons_remaining(stl_np, mat_np, cpn_np)
    clean_px = dirty_exact - accr
    y_pct = cash.yield_from_price(clean_px, cpn_np, mat_np, stl_np)
    dv01, dur = scr.cash_dv01_and_mod_dur(y_pct, cpn_np, mat_np, stl_np, dirty_exact)
    rem_s = (mat_np - stl_np).astype(np.float64) / scr.DAYS_PER_YEAR

    # Verify equal bucket weights.
    w = scr.compute_equal_bucket_weights(dur, bkts)
    assert abs(float(w.sum()) - 1.0) < 1e-12
    for b in set(bkts):
        b_mass = float(w[np.array(bkts) == b].sum())
        assert abs(b_mass - 1.0 / len(set(bkts))) < 1e-12

    fit, p_hat, resid = scr.fit_gsw_nss_day(
        settle_d=settle_d,
        maturities=mats,
        coupons_pct=cpns,
        dirty_buy_px=dirty_exact,
        buy_yield_pct=y_pct,
        buy_dv01_100=dv01,
        buy_mod_dur=dur,
        buckets=bkts,
        rem_years_settle=rem_s,
    )
    assert float(np.max(np.abs(p_hat - dirty_exact))) < 1e-8
    assert float(np.max(np.abs(resid))) < 1e-6
    assert fit.tau2 >= 2.0 * fit.tau1

    # Make bond 4 cheaper (lower price by 5 * dv01) -> positive residual (cheap).
    dirty_cheap = dirty_exact.copy()
    dirty_cheap[4] -= 5.0 * dv01[4]
    _, _, resid_cheap = scr.fit_gsw_nss_day(
        settle_d=settle_d,
        maturities=mats,
        coupons_pct=cpns,
        dirty_buy_px=dirty_cheap,
        buy_yield_pct=y_pct,
        buy_dv01_100=dv01,
        buy_mod_dur=dur,
        buckets=bkts,
        rem_years_settle=rem_s,
    )
    assert resid_cheap[4] > 2.0


def test_otr_wi_and_first_ofr_exclusion() -> None:
    """During a WI window, WI issue, live OTR, and live 1st OFR are all excluded."""
    auc = pd.DataFrame(
        [
            {
                "cusip": "OLD_2ND",
                "auction_date": pd.Timestamp("2019-08-07"),
                "original_issue_date": pd.Timestamp("2019-08-15"),
                "issue_date": pd.Timestamp("2019-08-15"),
                "security_type": "note",
                "reopening": False,
                "cash_management_bill": False,
                "term_years": 10.0,
            },
            {
                "cusip": "PREV_1ST_OFR",
                "auction_date": pd.Timestamp("2019-11-06"),
                "original_issue_date": pd.Timestamp("2019-11-15"),
                "issue_date": pd.Timestamp("2019-11-15"),
                "security_type": "note",
                "reopening": False,
                "cash_management_bill": False,
                "term_years": 10.0,
            },
            {
                "cusip": "LIVE_OTR",
                "auction_date": pd.Timestamp("2020-02-12"),
                "original_issue_date": pd.Timestamp("2020-02-18"),
                "issue_date": pd.Timestamp("2020-02-18"),
                "security_type": "note",
                "reopening": False,
                "cash_management_bill": False,
                "term_years": 10.0,
            },
            {
                "cusip": "NEW_WI",
                "auction_date": pd.Timestamp("2020-05-12"),
                "original_issue_date": pd.Timestamp("2020-05-15"),
                "issue_date": pd.Timestamp("2020-05-15"),
                "security_type": "note",
                "reopening": False,
                "cash_management_bill": False,
                "term_years": 10.0,
            },
        ]
    )
    wi_day = date(2020, 5, 13)  # between auction 05-12 and issue 05-15
    post_issue = date(2020, 5, 18)
    excl = scr.build_excluded_otr_and_first_ofr_pairs([wi_day, post_issue], auc)

    # During WI window: NEW_WI, LIVE_OTR, AND PREV_1ST_OFR are all excluded; OLD_2ND is eligible.
    assert (wi_day, "NEW_WI") in excl
    assert (wi_day, "LIVE_OTR") in excl
    assert (wi_day, "PREV_1ST_OFR") in excl
    assert (wi_day, "OLD_2ND") not in excl

    # After issue date: NEW_WI (OTR) and LIVE_OTR (1st OFR) excluded; PREV_1ST_OFR now eligible.
    assert (post_issue, "NEW_WI") in excl
    assert (post_issue, "LIVE_OTR") in excl
    assert (post_issue, "PREV_1ST_OFR") not in excl


def test_futures_and_cash_bracket_hedges_and_fallbacks() -> None:
    """Verify exact DV01 + modified duration matching and fitted-range fallback."""
    desk_models = _synthetic_desk_models(dv01_min_k=0.5, dv01_max_k=10.0)
    fut_durs = {
        "ZT": np.array([1.7]),
        "ZF": np.array([4.0]),
        "ZN": np.array([6.2]),
        "TN": np.array([8.8]),
        "ZB": np.array([13.0]),
        "UB": np.array([20.0]),
    }
    # Bond in ZF with mod_dur = 5.1 sits cleanly between ZF (4.0) and ZN (6.2) -> 50/50 split.
    legs, fb, _ = scr.build_futures_bracket_hedge(
        bucket="ZF", bond_mod_dur=5.1, day_idx=0, fut_ctd_durs=fut_durs, desk_models=desk_models
    )
    assert not fb
    assert len(legs) == 2
    assert abs(sum(lg.weight for lg in legs) - 1.0) < 1e-12
    matched_dur = legs[0].weight * 4.0 + legs[1].weight * 6.2
    assert abs(matched_dur - 5.1) < 1e-12

    # Tiny weight (mod_dur = 4.05 -> w_ZN = 0.05/2.2 * 3k = 0.068k < 0.5k min) falls back to ZF!
    legs_fb, fb2, reason2 = scr.build_futures_bracket_hedge(
        bucket="ZF", bond_mod_dur=4.05, day_idx=0, fut_ctd_durs=fut_durs, desk_models=desk_models
    )
    assert fb2
    assert reason2 == "outside_desk_fitted_range"
    assert len(legs_fb) == 1
    assert legs_fb[0].instrument == "ZF"

    # Outer edge: bond shorter than ZT CTD falls back to ZT.
    legs_edge, fb3, reason3 = scr.build_futures_bracket_hedge(
        bucket="ZT", bond_mod_dur=1.5, day_idx=0, fut_ctd_durs=fut_durs, desk_models=desk_models
    )
    assert fb3
    assert reason3 == "outer_short_edge"
    assert legs_edge[0].instrument == "ZT"

    # Cash bracket hedge: B at 7.0y (dur 6.0) bracketed by L (6.0y, dur 5.0) & H (8.0y, dur 7.0).
    day_elig = pd.DataFrame(
        [
            {
                "cusip": "B",
                "rem_years_dec": 7.0,
                "buy_mod_dur": 6.0,
                "surprise_s": 2.5,
                "cash_bucket": "UST7YR",
            },
            {
                "cusip": "L_FAIR",
                "rem_years_dec": 6.0,
                "buy_mod_dur": 5.0,
                "surprise_s": 0.2,
                "cash_bucket": "UST7YR",
            },
            {
                "cusip": "H_FAIR",
                "rem_years_dec": 8.0,
                "buy_mod_dur": 7.0,
                "surprise_s": -0.3,
                "cash_bucket": "UST7YR",
            },
            {
                "cusip": "TOO_RICH",
                "rem_years_dec": 6.5,
                "buy_mod_dur": 5.5,
                "surprise_s": -1.8,
                "cash_bucket": "UST7YR",
            },
        ]
    )
    built = scr.build_cash_bracket_hedge(
        bought_cusip="B",
        bond_rem_years=7.0,
        bond_mod_dur=6.0,
        day_elig=day_elig,
        excluded_longs={"B"},
        desk_models=desk_models,
    )
    assert built is not None
    c_legs, c_fb, _ = built
    assert not c_fb
    assert {lg.instrument for lg in c_legs} == {"L_FAIR", "H_FAIR"}
    assert abs(c_legs[0].weight - 0.5) < 1e-12
    assert abs(c_legs[1].weight - 0.5) < 1e-12


def test_short_cash_soma_specials_and_spike_delay_and_floored_se() -> None:
    """Verify SOMA specials (>5 bp), spike carry-forward/exit delay, and SE floor."""
    # 1. SOMA specials > 5 bp deducts exact (fee - 5) / 10_000 * nights / 360 * dirty_L.
    sl_df = pd.DataFrame(
        [
            {
                "operation_date": pd.Timestamp("2020-06-01", tz="UTC"),
                "cusip": "SPEC_BOND",
                "par_accepted_usd": 1e8,
                "wavg_fee_bp": 105.0,  # 100 bp above 5 bp floor
                "available_at": pd.Timestamp("2020-06-01 16:20:00", tz="UTC"),
            },
            {
                "operation_date": pd.Timestamp("2020-06-01", tz="UTC"),
                "cusip": "LATE_PUB",
                "par_accepted_usd": 1e8,
                "wavg_fee_bp": 200.0,
                # Published strictly AFTER operation_date -> must be ignored causally!
                "available_at": pd.Timestamp("2020-06-02 16:20:00", tz="UTC"),
            },
        ]
    )
    spec_map, n2op = scr.build_soma_specials_lookup(sl_df, date(2020, 6, 1), date(2020, 6, 10))
    cost_100, had = scr.short_specials_cost_per_100(
        date(2020, 6, 1),
        date(2020, 6, 4),  # 3 calendar nights
        cusip="SPEC_BOND",
        entry_dirty_px=100.0,
        specials_lookup=spec_map,
        night_to_op=n2op,
    )
    assert had
    assert abs(cost_100 - 100.0 * (100.0 / 10_000.0) * (3.0 / 360.0)) < 1e-12
    late_cost, late_had = scr.short_specials_cost_per_100(
        date(2020, 6, 1),
        date(2020, 6, 4),
        cusip="LATE_PUB",
        entry_dirty_px=100.0,
        specials_lookup=spec_map,
        night_to_op=n2op,
    )
    assert not late_had
    assert late_cost == 0.0

    # 2. Exit spike rule delays exit up to 3 full sessions and skips early-close days.
    dates = [
        date(2020, 6, 1),
        date(2020, 6, 2),  # sched exit: spike!
        date(2020, 6, 3),  # +1: spike!
        date(2020, 6, 4),  # +2: clean -> should exit here!
        date(2020, 6, 5),
    ]

    def _mk_q(d: date, spike: bool) -> scr.BondDayQuote:
        return scr.BondDayQuote(
            settle_date=d + timedelta(days=1),
            coupon_pct=2.0,
            clean_eod_px=100.0,
            accrued_100=0.0,
            dirty_eod_px=100.0,
            n_coupons_rem=10,
            eod_dv01_100=0.05,
            eod_mod_dur=5.0,
            rem_years_dec=5.0,
            eod_buy_diff_bp=15.0 if spike else 0.5,
            is_spike=spike,
            survey_half_spread_bp=0.3,
        )

    bl = {
        (0, "X"): _mk_q(dates[0], False),
        (1, "X"): _mk_q(dates[1], True),
        (2, "X"): _mk_q(dates[2], True),
        (3, "X"): _mk_q(dates[3], False),
        (4, "X"): _mk_q(dates[4], False),
    }
    assert scr.resolve_actual_exit_idx(1, ["X"], dates, bl) == 3

    # 3. Floored SE prevents negative lag-1 autocorrelation from shrinking SE below i.i.d. SE.
    alt = np.array([1.0 if k % 2 == 0 else -1.0 for k in range(200)], dtype=np.float64) + 0.1
    st = scr.floored_t_stats(alt)
    assert st.se_nw10_bp < st.se_iid_bp
    assert st.se_floor_bp == pytest.approx(st.se_iid_bp)
    assert st.t_floored < st.t_nw10

    # 4. Data seal rejects 2021-01-01.
    scr.assert_dev_date(date(2020, 12, 31))
    with pytest.raises(ValueError, match="outside dev window"):
        scr.assert_dev_date(date(2021, 1, 1))


def test_18c_cash_hedge_end_to_end_specials_spike_mtm_and_stress() -> None:
    """End-to-end 18c cash-bracket trade: specials, intermediate spike carry, and Mar-Apr stress."""
    # Trade inside March 2020 so cost stress doubles desk-v1 and checks survey half-spread.
    marked = [
        date(2020, 3, 2),
        date(2020, 3, 3),  # intermediate spike on B -> clean price carried forward
        date(2020, 3, 4),
    ]
    next_bday = scr.build_bond_next_business_day_map(date(2020, 3, 1), date(2020, 3, 15))
    rate_lookup = {date(2020, 3, 1) + timedelta(days=k): 1.5 for k in range(15)}
    sl_df = pd.DataFrame(
        [
            {
                "operation_date": pd.Timestamp("2020-03-03", tz="UTC"),
                "cusip": "LEG_L",
                "par_accepted_usd": 5e7,
                "wavg_fee_bp": 65.0,  # 60 bp/yr specials above 5 bp floor
                "available_at": pd.Timestamp("2020-03-03 17:20:00", tz="UTC"),
            }
        ]
    )
    spec_map, n2op = scr.build_soma_specials_lookup(sl_df, date(2020, 3, 1), date(2020, 3, 15))

    def _q(d: date, px: float, spike: bool = False, hs: float = 0.01) -> Any:
        return scr.BondDayQuote(
            settle_date=next_bday[d],
            coupon_pct=0.0,
            clean_eod_px=px,
            accrued_100=0.0,
            dirty_eod_px=px,
            n_coupons_rem=10,
            eod_dv01_100=0.05,
            eod_mod_dur=5.0,
            rem_years_dec=5.0,
            eod_buy_diff_bp=20.0 if spike else 0.5,
            is_spike=spike,
            survey_half_spread_bp=hs,
        )

    # B rises from 100.00 to 100.10 (+2.0 bp before financing); intermediate spike 105.00 ignored!
    # L stays at 100.00, H stays at 100.00 -> short legs earn GC financing minus L's specials!
    bl = {
        (0, "B"): _q(marked[0], 100.00, spike=False, hs=0.50),  # hs=0.50 > 2*0.02=0.04
        (1, "B"): _q(marked[1], 105.00, spike=True, hs=0.50),
        (2, "B"): _q(marked[2], 100.10, spike=False, hs=0.01),  # 2*0.02=0.04 > hs=0.01
        (0, "LEG_L"): _q(marked[0], 100.00, spike=False, hs=0.01),
        (1, "LEG_L"): _q(marked[1], 100.00, spike=False, hs=0.01),
        (2, "LEG_L"): _q(marked[2], 100.00, spike=False, hs=0.01),
        (0, "LEG_H"): _q(marked[0], 100.00, spike=False, hs=0.01),
        (1, "LEG_H"): _q(marked[1], 100.00, spike=False, hs=0.01),
        (2, "LEG_H"): _q(marked[2], 100.00, spike=False, hs=0.01),
    }
    intent = scr.TradeIntent(
        decision_idx=0,
        entry_idx=0,
        sched_exit_idx=2,
        cusip="B",
        hedge_bucket="ZF",
        cash_bucket="UST5YR",
        entry_s=2.5,
        entry_r_bp=2.0,
        entry_rem_years=5.0,
        entry_mod_dur_buy=5.0,
        hedge_kind="cash",
        hedge_legs=(
            scr.HedgeLegSpec(instrument="LEG_L", cost_bucket="UST5YR", weight=0.4),
            scr.HedgeLegSpec(instrument="LEG_H", cost_bucket="UST5YR", weight=0.6),
        ),
        used_fallback=False,
        fallback_reason="",
    )
    sim = scr.simulate_intents(
        [intent],
        marked,
        bond_lookup=bl,
        fut_marks=_flat_fut_marks(marked),
        rate_lookup=rate_lookup,
        specials_lookup=spec_map,
        night_to_op=n2op,
        desk_models=_synthetic_desk_models(c1=0.02, c2=0.0),
    )
    assert sim.reconcile_gross_err_bp < 1e-12
    assert sim.reconcile_net_err_bp < 1e-12
    assert sim.reconcile_stress_net_err_bp < 1e-12
    # Intermediate spike day (index 1) spans both cash and hedge jointly -> zero fake MTM jump.
    assert float(sim.daily.loc[1, "gross_bp"]) == 0.0
    tr = sim.trades.iloc[0]
    # Because B, L, H all have dirty=100, dv01=0.05, GC financing cancels out identically;
    # gross = +2.0 bp (B price move) - specials on LEG_L (weight 0.4, 60 bp/yr, 2 nights)!
    expected_spec_bp = -0.4 * (100.0 * (60.0 / 10_000.0) * (2.0 / 360.0)) / 0.05
    assert bool(tr["had_special_short"])
    assert abs(float(tr["specials_bp"]) - expected_spec_bp) < 1e-12
    assert abs(float(tr["gross_bp"]) - (2.0 + expected_spec_bp)) < 1e-12
    # Normal 6-order RT cost: 2 * (0.02 + 0.4*0.02 + 0.6*0.02) = 0.08 bp.
    assert abs(float(tr["rt_bp"]) - 0.08) < 1e-12
    # Stress cost in Mar 2020: B entry max(0.04, 0.50)=0.50, B exit max(0.04, 0.01)=0.04,
    # L+H entry/exit each max(0.04, 0.01)=0.04 -> 0.50 + 0.04 + 2*(0.4+0.6)*0.04 = 0.62 bp.
    assert abs(float(tr["stress_cost_bp"]) - 0.62) < 1e-12


def test_futures_roll_booking_and_early_close_exit_shift() -> None:
    """Verify intermediate futures roll books 2 leg orders and early-close shifts exit."""
    # Include SIFMA early close 2020-05-22 (Fri) -> exit scheduled on 2020-05-22 shifts to 05-26.
    marked = [
        date(2020, 5, 19),
        date(2020, 5, 20),  # roll_out day for ZF!
        date(2020, 5, 21),
        date(2020, 5, 22),  # SIFMA early close!
        date(2020, 5, 26),
    ]
    assert scr.compute_scheduled_exit_idx(0, marked, hold_sessions=3) == 4
    # If shifting past early close exceeds window, returns None.
    assert scr.compute_scheduled_exit_idx(0, marked[:4], hold_sessions=3) is None

    next_bday = scr.build_bond_next_business_day_map(date(2020, 5, 1), date(2020, 5, 31))
    rate_lookup = {date(2020, 5, 1) + timedelta(days=k): 0.0 for k in range(35)}
    bl = {
        (i, "B"): scr.BondDayQuote(
            settle_date=next_bday[d],
            coupon_pct=0.0,
            clean_eod_px=100.0,
            accrued_100=0.0,
            dirty_eod_px=100.0,
            n_coupons_rem=10,
            eod_dv01_100=0.05,
            eod_mod_dur=5.0,
            rem_years_dec=5.0,
            eod_buy_diff_bp=0.0,
            is_spike=False,
            survey_half_spread_bp=0.0,
        )
        for i, d in enumerate(marked)
    }
    fut_marks = _flat_fut_marks(marked, px=120.0)
    # Put a roll_out on index 1 for ZF (old contract stays 120, new contract is 119 -> zero move!).
    zf = fut_marks["ZF"].copy()
    zf.loc[1, "roll_out"] = True
    zf.loc[1, "next_px"] = 119.0
    zf.loc[2:, "mark_px"] = 119.0
    zf.loc[2:, "prev_px"] = 119.0
    fut_marks["ZF"] = zf

    intent = scr.TradeIntent(
        decision_idx=0,
        entry_idx=0,
        sched_exit_idx=4,
        cusip="B",
        hedge_bucket="ZF",
        cash_bucket="UST5YR",
        entry_s=2.5,
        entry_r_bp=2.0,
        entry_rem_years=5.0,
        entry_mod_dur_buy=5.0,
        hedge_kind="futures",
        hedge_legs=(
            scr.HedgeLegSpec(instrument="ZF", cost_bucket="ZF", weight=0.6),
            scr.HedgeLegSpec(instrument="ZN", cost_bucket="ZN", weight=0.4),
        ),
        used_fallback=False,
        fallback_reason="",
    )
    sim = scr.simulate_intents(
        [intent],
        marked,
        bond_lookup=bl,
        fut_marks=fut_marks,
        rate_lookup=rate_lookup,
        specials_lookup={},
        night_to_op={},
        desk_models=_synthetic_desk_models(c1=0.02, c2=0.0),
    )
    tr = sim.trades.iloc[0]
    # Zero roll gap (same-contract returns are 0.0 everywhere)!
    assert abs(float(tr["hedge_gross_bp"])) < 1e-12
    assert int(tr["n_rolls"]) == 1
    # Roll fee for ZF leg (weight 0.6): 2 * 0.6 * 0.02 = 0.024 bp booked on day index 1.
    assert abs(float(tr["roll_cost_bp"]) - 0.024) < 1e-12
    assert abs(float(sim.daily.loc[1, "cost_bp"]) - 0.024) < 1e-12
    assert sim.reconcile_net_err_bp < 1e-12
