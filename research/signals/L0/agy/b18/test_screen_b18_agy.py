"""Known-answer tests of timing, causality, accounting, rolls, and gates for ``screen_b18_agy``."""

import importlib.util
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from ustalpha.data import cash
from ustalpha.screen.verdict import newey_west_t as ref_newey_west_t


def _load_screen_module() -> ModuleType:
    """Import sibling ``screen_b18_agy.py`` without altering global ``sys.path``."""
    mod_path = Path(__file__).resolve().with_name("screen_b18_agy.py")
    spec = importlib.util.spec_from_file_location("screen_b18_agy", mod_path)
    if spec is None or spec.loader is None:
        msg = f"cannot load module spec from {mod_path}"
        raise RuntimeError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


S = _load_screen_module()


def test_dev_date_seal_blocks_2021_and_later() -> None:
    """Dates on or after 2021-01-01 must raise ``ValueError``."""
    S.assert_dev_date(date(2020, 12, 31), "ok")
    with pytest.raises(ValueError, match="outside dev window"):
        S.assert_dev_date(date(2021, 1, 1), "blocked")
    rates = pd.DataFrame(
        {
            "date": [pd.Timestamp("2021-01-04", tz="UTC")],
            "rate_type": ["SOFR"],
            "rate_pct": [0.09],
        }
    )
    with pytest.raises(ValueError, match="outside dev window"):
        S.build_overnight_rate_lookup(rates, date(2020, 12, 30), date(2020, 12, 31))


def test_bucket_mappings_boundaries() -> None:
    """Hedge and cash cost bucket boundaries match the pre-registration."""
    assert S.hedge_bucket_for_maturity(1.5) == "ZT"
    assert S.hedge_bucket_for_maturity(3.499) == "ZT"
    assert S.hedge_bucket_for_maturity(3.5) == "ZF"
    assert S.hedge_bucket_for_maturity(6.5) == "ZN"
    assert S.hedge_bucket_for_maturity(8.5) == "TN"
    assert S.hedge_bucket_for_maturity(12.0) == "ZB"
    assert S.hedge_bucket_for_maturity(22.0) == "UB"
    assert S.hedge_bucket_for_maturity(30.0) == "UB"
    with pytest.raises(ValueError, match="outside"):
        S.hedge_bucket_for_maturity(1.49)
    with pytest.raises(ValueError, match="outside"):
        S.hedge_bucket_for_maturity(30.01)

    assert S.cash_cost_bucket_for_maturity(2.49) == "UST2YR"
    assert S.cash_cost_bucket_for_maturity(2.5) == "UST3YR"  # tie breaks longer
    assert S.cash_cost_bucket_for_maturity(4.0) == "UST5YR"
    assert S.cash_cost_bucket_for_maturity(6.0) == "UST7YR"
    assert S.cash_cost_bucket_for_maturity(8.5) == "UST10YR"
    assert S.cash_cost_bucket_for_maturity(15.0) == "UST20YR"
    assert S.cash_cost_bucket_for_maturity(25.0) == "UST30YR"


def test_nss_exact_recovery() -> None:
    """NSS grid OLS recovers exact parameters and yields on noiseless synthetic curves."""
    maturities = np.linspace(1.75, 29.5, 45)
    true_t1, true_t2 = 1.0, 8.0
    true_beta = np.array([3.2, -1.1, 0.9, -0.6], dtype=np.float64)
    design = S.nss_design_matrix(maturities, true_t1, true_t2)
    y_true = design @ true_beta

    fit, pred = S.fit_nss_day(maturities, y_true)
    assert fit.tau1 == true_t1
    assert fit.tau2 == true_t2
    assert np.allclose(fit.beta, true_beta, atol=1e-10)
    assert np.allclose(pred, y_true, atol=1e-10)
    assert fit.sse < 1e-20


def test_causal_surprise_known_answer_and_no_lookahead() -> None:
    """Surprise ``s`` uses strictly prior survey days (< t) with ddof=1 and min 40 obs."""
    n = 65
    days = [date(2019, 1, 2) + timedelta(days=i) for i in range(n)]
    rng = np.random.default_rng(7)
    r_vals = rng.normal(0.0, 2.0, size=n)
    panel = pd.DataFrame({"date": days, "cusip": ["BOND1"] * n, "resid_bp": r_vals})

    scored = S.compute_causal_surprise(panel, lookback=60, min_obs=40)
    # First 40 rows (indices 0..39) have < 40 prior observations -> NaN.
    assert scored["surprise_s"].iloc[:40].isna().all()
    # Index 40 uses exactly indices 0..39.
    exp_mean_40 = float(np.mean(r_vals[:40]))
    exp_sd_40 = float(np.std(r_vals[:40], ddof=1))
    assert math.isclose(scored["surprise_s"].iloc[40], (r_vals[40] - exp_mean_40) / exp_sd_40)
    # Index 64 uses exactly indices 4..63 (last 60 strictly prior observations).
    exp_mean_64 = float(np.mean(r_vals[4:64]))
    exp_sd_64 = float(np.std(r_vals[4:64], ddof=1))
    assert math.isclose(scored["surprise_s"].iloc[64], (r_vals[64] - exp_mean_64) / exp_sd_64)

    # Perturb everything after index 50 and verify rows 0..50 are bit-for-bit unchanged.
    perturbed = panel.copy()
    perturbed.loc[51:, "resid_bp"] = 9999.0
    scored_pert = S.compute_causal_surprise(perturbed, lookback=60, min_obs=40)
    pd.testing.assert_series_equal(
        scored["surprise_s"].iloc[:51], scored_pert["surprise_s"].iloc[:51]
    )


def test_coupon_crossing_and_sofr_effr_financing_known_answer() -> None:
    """Crossing a coupon date pays exact c/2 without jump; SOFR switches on 2018-04-02."""
    # Bond maturing 2025-05-15 paying 4.0% coupon (2.00 per 100 semiannually on May 15 / Nov 15).
    mat = np.array([np.datetime64("2025-05-15", "D"), np.datetime64("2025-05-15", "D")])
    settles = np.array([np.datetime64("2019-05-14", "D"), np.datetime64("2019-05-15", "D")])
    cpn = np.array([4.0, 4.0])
    y_flat = np.array([4.0, 4.0])

    clean_px = cash.price_from_yield(y_flat, cpn, mat, settles)
    accrued, n_rem = S.accrued_and_coupons_remaining(settles, mat, cpn)
    dirty = clean_px + accrued

    assert int(n_rem[0] - n_rem[1]) == 1  # exactly one coupon paid on 2019-05-15
    assert math.isclose(float(accrued[1]), 0.0, abs_tol=1e-12)
    # At y == coupon, dirty[0] = 102 * 1.02^(-1/181) and dirty[1] = 100.
    total_step = float(dirty[1] - dirty[0]) + 2.0
    expected_1d = 102.0 * (1.0 - (1.0 + 0.02) ** (-1.0 / 181.0))
    assert math.isclose(total_step, expected_1d, abs_tol=1e-12)

    # Financing switchover: EFFR before 2018-04-02, SOFR on/after 2018-04-02, weekend carry-forward.
    rates_df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2018-03-30", "2018-04-02", "2018-04-03"], utc=True),
            "rate_type": ["EFFR", "SOFR", "SOFR"],
            "rate_pct": [1.70, 1.80, 1.85],
        }
    )
    lookup = S.build_overnight_rate_lookup(rates_df, date(2018, 3, 30), date(2018, 4, 3))
    # Fri 3/30, Sat 3/31, Sun 4/1 use EFFR 1.70%; Mon 4/2 uses SOFR 1.80%.
    fin, n_nights = S.financing_cost_per_100(date(2018, 3, 30), date(2018, 4, 3), 100.0, lookup)
    assert n_nights == 4
    expected_fin = 100.0 * (3 * 1.70 + 1.80) / 100.0 / 360.0
    assert math.isclose(fin, expected_fin, rel_tol=1e-12)


def test_hedged_pnl_roll_accounting_and_reconciliation() -> None:
    """Parallel shift cancels to zero; interior roll charges 2 orders with zero price-jump leak."""
    days = [
        date(2019, 5, 28),
        date(2019, 5, 29),
        date(2019, 5, 30),
        date(2019, 5, 31),
        date(2019, 6, 3),
    ]
    # Zero financing and 0% coupon synthetic bond with entry DV01 = 0.080 per 100 par per bp.
    # Day 0->1: yields +10bp (bond -0.80, ZN -0.80); Day 1->2: yields -5bp (bond +0.40, ZN +0.40).
    # Day 1 is a roll_out day: old contract closes at 124.20, new contract opens at 129.00 (+4.80!).
    dv01_cash = 0.08
    fut_dv01 = 8.0  # price bp of par per yield bp => 0.08 price points per 1 bp yield
    dirty_seq = [100.00, 99.20, 99.60, 99.60, 99.60]
    settles = [
        date(2019, 5, 29),
        date(2019, 5, 30),
        date(2019, 5, 31),
        date(2019, 6, 3),
        date(2019, 6, 4),
    ]
    bond_lookup = {
        (i, "TESTBOND"): {
            "settle_date": settles[i],
            "coupon_pct": 0.0,
            "dirty_eod_px": dirty_seq[i],
            "n_coupons_rem": 10,
            "eod_dv01_100": dv01_cash,
            "hedge_bucket": "ZN",
            "cash_bucket": "UST7YR",
            "rem_years_dec": 7.5,
            "resid_bp": 1.0,
        }
        for i in range(5)
    }
    # Futures prices:
    # i=0: old=125.00
    # i=1 (roll_out=True): old=124.20 (-0.80 => +10bp short), next_px=129.00
    # i=2: new=129.40 (+0.40 vs 129.00 => -5bp short)
    # i=3 (roll_out=True): new=129.40, next_px=131.00
    # i=4: new2=131.00
    fut_marks = {
        "ZN": pd.DataFrame(
            {
                "date": days,
                "mark_px": [125.00, 124.20, 129.40, 129.40, 131.00],
                "prev_px": [np.nan, 125.00, 129.00, 129.40, 131.00],
                "roll_out": [False, True, False, True, False],
                "next_px": [np.nan, 129.00, np.nan, 131.00, np.nan],
                "dv01_bp": [fut_dv01] * 5,
            }
        )
    }
    rate_lookup = {date(2019, 5, 28) + timedelta(days=k): 0.0 for k in range(10)}
    costs = {"ZN": 0.02, "UST7YR": 0.03}

    # Trade 1: enters i=0, exits i=3 (crosses roll at i=1, exits on roll_out i=3).
    t1 = S.EntrySpec(
        decision_idx=0,
        entry_idx=0,
        exit_idx=3,
        cusip="TESTBOND",
        hedge_bucket="ZN",
        cash_bucket="UST7YR",
        entry_s=2.5,
        entry_r_bp=1.0,
        entry_rem_years=7.5,
    )
    # Trade 2: enters ON roll_out day i=1, exits i=3 -> opens directly in new contract (0 rolls!).
    t2 = S.EntrySpec(
        decision_idx=1,
        entry_idx=1,
        exit_idx=3,
        cusip="TESTBOND",
        hedge_bucket="ZN",
        cash_bucket="UST7YR",
        entry_s=2.1,
        entry_r_bp=1.0,
        entry_rem_years=7.5,
    )

    sim = S.simulate_trades(
        [t1, t2],
        days,
        bond_lookup=bond_lookup,
        fut_marks=fut_marks,
        rate_lookup=rate_lookup,
        order_cost_bp=costs,
    )
    # Parallel shifts cancel identically to 0.0 gross on both trades!
    assert math.isclose(float(sim.trades.loc[0, "gross_bp"]), 0.0, abs_tol=1e-12)
    assert math.isclose(float(sim.trades.loc[1, "gross_bp"]), 0.0, abs_tol=1e-12)
    # Trade 1 has 1 interior roll (at i=1), NOT 2 (exit on roll_out i=3 does not roll).
    assert int(sim.trades.loc[0, "n_rolls"]) == 1
    assert math.isclose(float(sim.trades.loc[0, "rt_bp"]), 0.10, abs_tol=1e-12)
    assert math.isclose(float(sim.trades.loc[0, "roll_cost_bp"]), 0.04, abs_tol=1e-12)
    assert math.isclose(float(sim.trades.loc[0, "cost_bp"]), 0.14, abs_tol=1e-12)
    # Trade 2 enters ON roll_out i=1 -> 0 rolls, no contract-jump leak!
    assert int(sim.trades.loc[1, "n_rolls"]) == 0
    assert math.isclose(float(sim.trades.loc[1, "cost_bp"]), 0.10, abs_tol=1e-12)
    # Exact daily-to-trade reconciliation.
    assert sim.reconcile_gross_err_bp < 1e-12
    assert sim.reconcile_cost_err_bp < 1e-12
    assert sim.reconcile_net_err_bp < 1e-12
    # Cost booking dates: i=0 (0.05), i=1 (0.04 roll + 0.05 entry), i=3 (2*0.05 exit).
    assert math.isclose(float(sim.daily.loc[0, "cost_bp"]), 0.05, abs_tol=1e-12)
    assert math.isclose(float(sim.daily.loc[1, "cost_bp"]), 0.09, abs_tol=1e-12)
    assert math.isclose(float(sim.daily.loc[3, "cost_bp"]), 0.10, abs_tol=1e-12)


def test_already_held_blocks_reentry_and_delay_shifts_cleanly() -> None:
    """Already-held CUSIP blocks re-entry through exit day and does not cascade to runner-up."""
    days = [date(2019, 1, 2) + timedelta(days=i) for i in range(6)]
    rows = []
    for d in days:
        rows.append(
            {
                "d": d,
                "cusip": "A",
                "hedge_bucket": "ZN",
                "cash_bucket": "UST7YR",
                "surprise_s": 3.0,
                "resid_bp": 2.0,
                "rem_years_dec": 7.5,
            }
        )
        rows.append(
            {
                "d": d,
                "cusip": "B",
                "hedge_bucket": "ZN",
                "cash_bucket": "UST7YR",
                "surprise_s": 2.5,
                "resid_bp": 1.5,
                "rem_years_dec": 7.6,
            }
        )
    scored = pd.DataFrame(rows)
    entries = S.select_cres1_h1_entries(scored, days, hold_sessions=2, threshold=2.0)
    # Entered at idx=0 (exit=2) -> blocks idx=1 and idx=2; next entry is idx=3 (exit=5).
    assert [(e.entry_idx, e.exit_idx, e.cusip) for e in entries] == [
        (0, 2, "A"),
        (3, 5, "A"),
    ]
    # Delay +1 shifts (0, 2) -> (1, 3) and drops (3, 5) because exit 6 >= n_days=6.
    lookup = {
        (i, "A"): {"hedge_bucket": "ZN", "cash_bucket": "UST7YR", "rem_years_dec": 7.5}
        for i in range(6)
    }
    delayed = S.shift_entries_by_delay(entries, lookup, n_marked_days=6, delay=1)
    assert [(e.entry_idx, e.exit_idx, e.cusip) for e in delayed] == [(1, 3, "A")]


def test_newey_west_matches_reference_implementation() -> None:
    """Local Newey-West Bartlett lag-10 t matches ``ustalpha.screen.verdict.newey_west_t``."""
    rng = np.random.default_rng(123)
    x = rng.normal(0.05, 1.0, size=200)
    # Add AR(1) autocorrelation.
    y = np.zeros_like(x)
    for i in range(1, len(x)):
        y[i] = 0.4 * y[i - 1] + x[i]
    assert math.isclose(S.newey_west_t(y, lag=10), ref_newey_west_t(y, lag=10), rel_tol=1e-12)


def test_evaluate_gates_boundaries() -> None:
    """Five-gate evaluation enforces year-share cap, gross/RT multiple, power, and delay."""
    rng = np.random.default_rng(99)
    n = 300
    days = [date(2018, 1, 2) + timedelta(days=i) for i in range(n)]
    net = rng.normal(0.5, 0.8, size=n)
    daily = pd.DataFrame({"date": days, "gross_bp": net + 0.05, "cost_bp": 0.05, "net_bp": net})
    trades = pd.DataFrame(
        {
            "gross_bp": [0.30, 0.30],
            "rt_bp": [0.08, 0.08],
            "cost_bp": [0.08, 0.08],
            "net_bp": [0.22, 0.22],
        }
    )
    h1_sim = S.SimulationResult(
        daily=daily,
        trades=trades,
        reconcile_gross_err_bp=0.0,
        reconcile_cost_err_bp=0.0,
        reconcile_net_err_bp=0.0,
    )
    delay_neg = S.SimulationResult(
        daily=pd.DataFrame({"date": days, "net_bp": -np.ones(n)}),
        trades=pd.DataFrame({"net_bp": [-0.1]}),
        reconcile_gross_err_bp=0.0,
        reconcile_cost_err_bp=0.0,
        reconcile_net_err_bp=0.0,
    )
    total = float(daily["net_bp"].sum())
    balanced_years = [
        {"year": 2018, "net_sum_bp": 0.35 * total, "positive": True},
        {"year": 2019, "net_sum_bp": 0.35 * total, "positive": True},
        {"year": 2020, "net_sum_bp": 0.30 * total, "positive": True},
    ]
    concentrated_years = [
        {"year": 2018, "net_sum_bp": 0.70 * total, "positive": True},
        {"year": 2019, "net_sum_bp": 0.20 * total, "positive": True},
        {"year": 2020, "net_sum_bp": 0.10 * total, "positive": True},
    ]
    g_pass = S.evaluate_gates(h1_sim, h1_sim, balanced_years)
    assert g_pass.passed_all
    g_fail_yr = S.evaluate_gates(h1_sim, h1_sim, concentrated_years)
    assert not g_fail_yr.gate3_sign_and_year_share
    assert not g_fail_yr.passed_all
    g_fail_delay = S.evaluate_gates(h1_sim, delay_neg, balanced_years)
    assert not g_fail_delay.gate5_delay_positive_net
    assert not g_fail_delay.passed_all


def test_eod_lookup_retains_bond_rolling_below_1p5_years() -> None:
    """A bond entered at >=1.5y remains markable when its remaining maturity rolls below 1.5y."""
    days = [date(2018, 1, 29), date(2018, 1, 30)]
    px_df = pd.DataFrame(
        {
            "date": pd.to_datetime(days),
            "cusip": ["ROLL15", "ROLL15"],
            "security_type": ["note", "note"],
            "coupon_pct": [2.0, 2.0],
            "maturity": pd.to_datetime(["2019-07-31", "2019-07-31"]),
            "eod_px": [99.5, 99.55],
        }
    )
    lookup = S.build_bond_eod_lookup(px_df, days)
    assert (0, "ROLL15") in lookup
    assert (1, "ROLL15") in lookup
    assert lookup[(0, "ROLL15")]["rem_years_dec"] >= 1.5
    assert lookup[(1, "ROLL15")]["rem_years_dec"] < 1.5
