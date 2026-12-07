"""Known-answer synthetic tests for the BOOK v1 sleeve ledger audit.

Uses synthetic trades and a made-up order cost (0.01 bp per order) — never touches vendor data
or private desk costs — to verify stream construction and demonstrate every material bug or
structural artifact found in the audit of ``ustalpha.book`` and ``scripts/build_book_ledger.py``.
"""

import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from ustalpha.book.build import (
    book_pnl,
    book_stats,
    build_book,
    calendar_windows,
    equal_risk_weights,
    risk_shares,
    shrunk_correlation,
)
from ustalpha.book.ledger import (
    DEVELOPMENT,
    VALIDATION,
    Candidate,
    HoldoutEvidence,
    SleeveStats,
    admit,
    nw_t,
    sleeve_daily,
    sleeve_stats,
    window_set,
    year_share,
)
from ustalpha.combo.panel import cme_sessions

MADE_UP_ORDER_COST_BP = 0.01

SECTION = {
    "declared": "2026-12-07",
    "development": ["2017-01-01", "2018-12-31"],
    "validation": ["2019-01-01", "2020-12-31"],
    "holdout": ["2021-01-01", "2021-12-31"],
}


def _sessions(start: date = date(2017, 1, 1), end: date = date(2021, 12, 31)) -> pd.Index[date]:
    days = cme_sessions()
    return days[(days >= start) & (days <= end)]


def test_synthetic_stream_building_single_leg_and_multi_pair_costing() -> None:
    """Known-answer check of single-leg (2 orders) and pair (4 orders) costing & exit booking."""
    ws = window_set("syn", SECTION, holdout_run=False)
    sessions = _sessions()
    # Single-leg sleeve (like EOM-1 ZF): 2 orders at 0.01 bp = 0.02 bp round-trip cost.
    eom_gross = 2.02
    eom_trades = pd.DataFrame(
        {
            "entry_day": [date(2018, 1, 26)],
            "exit_day": [date(2018, 1, 31)],
            "gross_bp": [eom_gross],
            "net_bp": [eom_gross - 2 * MADE_UP_ORDER_COST_BP],
        }
    )
    eom_daily = sleeve_daily(eom_trades, sessions, ws, start=date(2018, 1, 2))
    assert eom_daily.loc[date(2018, 1, 31), "net_bp"] == pytest.approx(2.00)
    assert eom_daily.loc[date(2018, 1, 31), "n_trades"] == 1
    assert eom_daily.loc[date(2018, 1, 29), "net_bp"] == 0.0
    assert bool(eom_daily.loc[date(2018, 1, 29), "active"])
    assert eom_daily["net_bp"].sum() == pytest.approx(2.00)

    # Multi-pair sleeve (like OPS-1 H1): 2 pairs exiting same day, 4 orders each = 0.04 bp/pair.
    ops_trades = pd.DataFrame(
        {
            "entry_day": [date(2018, 2, 1), date(2018, 2, 1)],
            "exit_day": [date(2018, 2, 2), date(2018, 2, 2)],
            "gross_bp": [0.54, -0.16],
            "net_bp": [0.54 - 4 * MADE_UP_ORDER_COST_BP, -0.16 - 4 * MADE_UP_ORDER_COST_BP],
        }
    )
    ops_daily = sleeve_daily(ops_trades, sessions, ws, start=date(2018, 1, 2))
    assert ops_daily.loc[date(2018, 2, 2), "net_bp"] == pytest.approx(0.30)
    assert ops_daily.loc[date(2018, 2, 2), "n_trades"] == 2
    assert bool(ops_daily.loc[date(2018, 2, 1), "active"])
    assert bool(ops_daily.loc[date(2018, 2, 2), "active"])
    assert not bool(ops_daily.loc[date(2018, 2, 5), "active"])


def test_dev_to_val_boundary_straddle_reclassifies_dev_pnl_as_validation() -> None:
    """Demonstrates F-boundary: sleeve_daily labels by exit_day, moving dev trades into val.

    In the real ledger this affects 19 sleeves (notably EQS-1 H1 +5.90 bp, SEP-1 H1 -23.85 bp,
    TAIL-1 H1 -14.78 bp, SUP-1 H1 +4.61 bp).
    """
    ws = window_set("syn", SECTION, holdout_run=False)
    sessions = _sessions()
    # A development decision made on 2018-12-28 that exits on 2019-01-03 (+10 bp),
    # plus one losing validation trade in 2019 (-1 bp).
    trades = pd.DataFrame(
        {
            "entry_day": [date(2018, 6, 1), date(2018, 12, 28), date(2019, 6, 3)],
            "exit_day": [date(2018, 6, 4), date(2019, 1, 3), date(2019, 6, 4)],
            "gross_bp": [1.02, 10.02, -0.98],
            "net_bp": [1.00, 10.00, -1.00],
            "study_window": [DEVELOPMENT, DEVELOPMENT, VALIDATION],
        }
    )
    daily = sleeve_daily(trades, sessions, ws, start=date(2018, 1, 2))
    val_slice = daily.loc[daily["window"].eq(VALIDATION)]
    dev_slice = daily.loc[daily["window"].eq(DEVELOPMENT)]
    # True study validation net is -1.00 bp (FAILS val mean > 0),
    # but sleeve_daily credits the +10.00 bp development trade to validation -> +9.00 bp!
    assert float(dev_slice["net_bp"].sum()) == pytest.approx(1.00)
    assert float(val_slice["net_bp"].sum()) == pytest.approx(9.00)
    assert sleeve_stats(val_slice).mean_bp > 0.0


def test_shrunk_correlation_diagonal_kurtosis_over_shrinks_sparse_sleeves() -> None:
    """Demonstrates F-LW: calling ledoit_wolf on standardized sparse series inflates beta_bar.

    Because columns are normalized to unit variance, sample[i, i] == target[i, i] == 1.0
    identically, so delta depends ONLY on off-diagonal r^2, while ledoit_wolf's beta_bar still
    accumulates diagonal fourth-moment noise (E[z^4] - 1) / (N * T). For sparse event sleeves
    with true r = 0.10 and kurtosis ~ 60, shrunk_correlation forces shrinkage = 1.000 (r -> 0).
    """
    rng = np.random.default_rng(42)
    t_obs = 3000
    # Two sparse sleeves active on ~5% of days (150 days each, 20 overlapping days -> r ~ 0.11).
    a = np.zeros(t_obs)
    b = np.zeros(t_obs)
    common = rng.normal(0.0, 1.0, size=20)
    a[:20] = 0.9 * common + math.sqrt(1 - 0.9**2) * rng.normal(size=20)
    b[:20] = 0.9 * common + math.sqrt(1 - 0.9**2) * rng.normal(size=20)
    a[20:150] = rng.normal(size=130)
    b[150:280] = rng.normal(size=130)
    wide = pd.DataFrame({"a": a, "b": b})
    raw_r = float(wide.corr().iloc[0, 1])
    assert 0.08 < raw_r < 0.14

    corr_lw, shrink_lw, _ = shrunk_correlation(wide)
    # Compute exact off-diagonal-only shrinkage intensity (ignoring zero-error diagonal terms).
    z = ((wide - wide.mean()) / wide.std(ddof=0)).to_numpy(dtype=float)
    kurt = (z**4).mean(axis=0)
    cross4 = float(((z[:, 0] ** 2) * (z[:, 1] ** 2)).mean())
    delta = raw_r**2
    offdiag_beta = (2.0 * (cross4 - raw_r**2)) / (2 * t_obs)
    offdiag_shrink = min(max(offdiag_beta, 0.0), delta) / delta

    assert float(kurt.mean()) > 40.0
    # Generic Ledoit-Wolf on standardized sparse series falsely clips shrinkage to 1.0 (corr -> 0),
    # whereas off-diagonal-only shrinkage preserves most of the correlation!
    assert shrink_lw == pytest.approx(1.0)
    assert float(corr_lw.iloc[0, 1]) == pytest.approx(0.0)
    assert offdiag_shrink < 0.35


def test_two_sleeve_inverse_vol_always_has_equal_risk_shares_for_any_corr() -> None:
    """For N=2 with w_i proportional to 1/sd_i, Euler risk shares are 0.5/0.5 for any r > -1."""
    sd = pd.Series({"EOM-1 ZF": 1.790607, "OPS-1 H1": 0.767149})
    for r in (-0.5, 0.0, 0.006289, 0.5, 0.9):
        corr = pd.DataFrame([[1.0, r], [r, 1.0]], index=sd.index, columns=sd.index)
        res = equal_risk_weights(sd, corr, cap=0.20)
        assert not res.cap_feasible
        assert res.weights["EOM-1 ZF"] == pytest.approx(0.29993, abs=1e-4)
        assert res.weights["OPS-1 H1"] == pytest.approx(0.70007, abs=1e-4)
        assert res.risk_share["EOM-1 ZF"] == pytest.approx(0.5)
        assert res.risk_share["OPS-1 H1"] == pytest.approx(0.5)


def test_pooled_year_share_masks_single_year_validation_dominance() -> None:
    """Demonstrates F-year: 85% validation concentration in one year passes pooled 40% cap."""
    days = _sessions(date(2015, 1, 1), date(2020, 12, 31))
    net = pd.Series(0.0, index=days)
    # Dev (2015-2018): steady +25 bp/year -> +100 bp total.
    for yr in (2015, 2016, 2017, 2018):
        d = next(day for day in days if day.year == yr)
        net.loc[d] = 25.0
    # Val (2019-2020): 2019 loses -5 bp, 2020 earns +45 bp -> +40 bp val net (112.5% from 2020!).
    net.loc[next(day for day in days if day.year == 2019)] = -5.0
    net.loc[next(day for day in days if day.year == 2020)] = 45.0

    val_share, val_yr = year_share(net.loc[[d.year >= 2019 for d in net.index]])
    pooled_share, pooled_yr = year_share(net)
    assert val_yr == 2020
    assert val_share > 1.0  # 112.5% of validation net in one year
    assert pooled_yr == 2020
    assert pooled_share == pytest.approx(45.0 / 140.0)
    assert pooled_share <= 0.40  # passes BOOK's pooled cap despite failing validation alone


def test_drought_dilutes_unconditional_sd_and_skews_active_regime_risk_share() -> None:
    """Demonstrates F-drought: multi-year zero drought cuts daily SD and overweights a sleeve."""
    rng = np.random.default_rng(7)
    n = 2000
    a = rng.normal(0.0, 1.0, size=n)  # always active (sd = 1.0)
    b = np.zeros(n)
    b[:1000] = rng.normal(0.0, 1.0, size=1000)  # active first half (sd = 1.0), flat second half
    sd_full = pd.Series({"a": float(a.std(ddof=1)), "b": float(b.std(ddof=1))})
    corr_id = pd.DataFrame(np.eye(2), index=["a", "b"], columns=["a", "b"])
    w = equal_risk_weights(sd_full, corr_id, cap=0.20).weights.to_numpy()
    # Unconditional SD of b is ~1/sqrt(2), so b gets ~58.6% weight vs 41.4% for a.
    assert w[1] > 0.56
    # During the active regime (first 1000 days), b's true risk share is ~2/3, not 1/2!
    cov_active = np.cov(np.vstack([a[:1000], b[:1000]]), ddof=1)
    sh_active = risk_shares(w, cov_active)
    assert sh_active[1] > 0.64


def test_single_sleeve_tail_zeros_distort_book_sharpe_and_units() -> None:
    """Demonstrates F-tail: appending dead zero sessions (sleeve A NaN, sleeve B 0) cuts Sharpe."""
    rng = np.random.default_rng(99)
    days = _sessions(date(2019, 1, 1), date(2022, 12, 31))
    n_both = sum(d <= date(2022, 6, 30) for d in days)
    a = np.full(len(days), np.nan)
    a[:n_both] = rng.normal(0.15, 1.8, size=n_both)
    b = np.zeros(len(days))
    b[:n_both] = rng.normal(0.06, 0.9, size=n_both)
    # After 2022-06-30: a is NaN (in holdout), b is flat zero (QE ended).
    wide = pd.DataFrame({"a": a, "b": b}, index=days)
    w = pd.Series({"a": 0.3, "b": 0.7})
    pnl_full = book_pnl(wide, w)
    pnl_both = pnl_full.loc[pnl_full.index <= date(2022, 6, 30)]
    st_full = book_stats(pnl_full)
    st_both = book_stats(pnl_both)
    assert st_full.sessions == len(days)
    assert st_both.sessions == n_both
    # Trailing exact zeros shrink mean by n_both/n_full and sd by ~sqrt(n_both/n_full),
    # reducing Sharpe by ~sqrt(n_both/n_full) while leaving NW t nearly unchanged.
    assert st_full.mean_bp == pytest.approx(st_both.mean_bp * n_both / len(days))
    assert st_full.sharpe < st_both.sharpe * 0.96
    assert abs(st_full.nw_t - st_both.nw_t) < 0.05


def test_admit_suppresses_corr_failure_when_standalone_check_fails() -> None:
    """Demonstrates F-admit-suppress: admit() omits corr failure if any standalone check fails."""

    def _mk(mean: float, t_val: float) -> SleeveStats:
        return SleeveStats(
            sessions=1000,
            active=100,
            trades=100,
            mean_bp=mean,
            sd_bp=1.0,
            sharpe=mean * math.sqrt(252),
            nw_t=t_val,
            mean_ex_best5_bp=mean,
            year_share=0.2,
            top_year=2018,
        )

    c_top = Candidate(
        name="top",
        development=_mk(0.1, 3.0),
        validation=_mk(0.1, 2.0),
        pooled_year_share=0.2,
        mechanism=True,
        preregistered=True,
    )
    c_twin_fail = Candidate(
        name="twin_fail",
        development=_mk(0.1, 2.0),
        validation=_mk(0.1, 1.5),
        pooled_year_share=0.2,
        mechanism=True,
        preregistered=False,  # fails standalone check
        holdout=HoldoutEvidence(status="passed", nw_t=1.2, verdict="ok", source="syn"),
    )
    corr = pd.DataFrame(
        [[1.0, 0.95], [0.95, 1.0]], index=["top", "twin_fail"], columns=["top", "twin_fail"]
    )
    res = {a.name: a for a in admit([c_top, c_twin_fail], corr)}
    assert res["twin_fail"].max_corr_with_admitted == pytest.approx(0.95)
    assert res["twin_fail"].failed == ("pre-registered rule",)  # corr >= 0.30 not listed!


def test_usd_5k_arithmetic_vs_multi_leg_gross_dv01() -> None:
    """Known-answer check of USD 5k/day scaling vs actual per-order and peak multi-pair DV01."""
    mean_bp = 0.0724856
    sd_bp = 0.882235
    w_eom, w_ops = 0.30, 0.70
    units = 5000.0 / (mean_bp * 3000.0)
    alloc_dv01 = units * 3000.0
    daily_sd_usd = sd_bp * 3000.0 * units
    assert units == pytest.approx(22.993, abs=1e-2)
    assert alloc_dv01 == pytest.approx(68979.0, abs=10.0)
    assert daily_sd_usd == pytest.approx(60856.0, abs=10.0)
    # Actual per-order DV01 and peak 5-pair day gross DV01:
    eom_order_dv01 = w_eom * alloc_dv01
    ops_order_dv01 = w_ops * alloc_dv01
    ops_5pair_gross_dv01 = 5 * 2 * ops_order_dv01
    assert eom_order_dv01 == pytest.approx(20694.0, abs=10.0)
    assert ops_order_dv01 == pytest.approx(48285.0, abs=10.0)
    assert ops_5pair_gross_dv01 == pytest.approx(482854.0, abs=50.0)


def test_nw_t_zero_padding_deflates_sparse_monthly_t_and_sharpe() -> None:
    """Known-answer verification of why EOM-1 ZF daily Sharpe/NW t < monthly Sharpe/NW t."""
    rng = np.random.default_rng(123)
    n_months = 103
    monthly = rng.normal(3.2, 7.3, size=n_months)
    n_days = 2199
    daily = np.zeros(n_days)
    # Book one trade every ~21 days.
    idx = np.linspace(15, n_days - 1, n_months, dtype=int)
    daily[idx] = monthly
    sr_mo = float(monthly.mean() / monthly.std(ddof=1) * math.sqrt(12))
    sr_day = float(daily.mean() / daily.std(ddof=1) * math.sqrt(252))
    # Zero-padding adds (1-p)*m^2 to variance and divides by ~258 sessions/yr instead of 252.
    assert sr_day < sr_mo
    assert nw_t(daily) < nw_t(monthly)
    # Also verify build_book on calendar_windows works end-to-end on synthetic data.
    days = _sessions(date(2017, 1, 1), date(2020, 12, 31))
    wide = pd.DataFrame(
        {"a": rng.normal(0.05, 1.0, len(days)), "b": rng.normal(0.05, 0.5, len(days))},
        index=days,
    )
    sd = wide.std(ddof=1)
    book = build_book(wide, sd, calendar_windows(days[0], date(2019, 1, 1), days[-1]))
    assert book.weights.weights.sum() == pytest.approx(1.0)


def test_superset_sleeve_smuggles_failed_holdout_subset_into_book() -> None:
    """Demonstrates F-superset: excluding R1 (holdout failed) still admits H1 = R1 + non_R1.

    Even when non_R1 alone fails val ex-best-5 > 0 and year_share <= 40%, combining it with
    the rejected R1 subset lets H1 pass admission and bring 100% of R1's trades into the book.
    """
    days = _sessions(date(2017, 1, 1), date(2020, 12, 31))
    dev_days = days[days <= date(2018, 12, 31)]
    val_days = days[days >= date(2019, 1, 1)]
    # R1 (failed holdout): steady positive contributor in dev & val.
    r1 = pd.Series(0.0, index=days)
    r1.loc[dev_days[::10]] = 1.0
    r1.loc[val_days[::10]] = 1.0
    # non_R1: barely positive in dev, loses on all but 5 best days in val (fails ex5 > 0!).
    non_r1 = pd.Series(0.0, index=days)
    non_r1.loc[dev_days[:5]] = 0.5
    non_r1.loc[val_days[:5]] = 1.5
    non_r1.loc[val_days[5:30]] = -0.2
    h1 = r1 + non_r1

    def _frame(s: pd.Series[float]) -> pd.DataFrame:
        return pd.DataFrame({"net_bp": s, "active": s != 0, "n_trades": (s != 0).astype(int)})

    non_r1_val_st = sleeve_stats(_frame(non_r1.loc[val_days]))
    h1_dev_st = sleeve_stats(_frame(h1.loc[dev_days]))
    h1_val_st = sleeve_stats(_frame(h1.loc[val_days]))
    r1_dev_st = sleeve_stats(_frame(r1.loc[dev_days]))
    r1_val_st = sleeve_stats(_frame(r1.loc[val_days]))
    assert non_r1_val_st.mean_ex_best5_bp < 0.0  # non_R1 alone FAILS admission
    assert h1_val_st.mean_ex_best5_bp > 0.0  # H1 passes ONLY because of R1's trades!

    cands = [
        Candidate(
            name="R1",
            development=r1_dev_st,
            validation=r1_val_st,
            pooled_year_share=year_share(r1)[0],
            mechanism=True,
            preregistered=True,
            holdout=HoldoutEvidence(status="failed", nw_t=-0.5, verdict="rejected", source="syn"),
        ),
        Candidate(
            name="H1",
            development=h1_dev_st,
            validation=h1_val_st,
            pooled_year_share=year_share(h1)[0],
            mechanism=True,
            preregistered=True,
            holdout=HoldoutEvidence(status="passed", nw_t=1.2, verdict="thin", source="syn"),
        ),
    ]
    corr = pd.DataFrame({"R1": r1, "H1": h1}).corr()
    res = {a.name: a for a in admit(cands, corr)}
    assert not res["R1"].admitted
    assert res["H1"].admitted
