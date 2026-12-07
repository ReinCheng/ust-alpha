"""Known-answer synthetic tests for the BOOK v1.1 sleeve ledger re-audit.

Uses synthetic trades and a made-up order cost (0.01 bp per order) — never touches vendor data
or private desk costs — to verify every v1.1 fix (F1-F11) in ``ustalpha.book`` and demonstrate
residual edge cases and new v1.1 bugs identified in ``REVIEW_v1_1.md``.
"""

import math
from dataclasses import replace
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
    ledoit_wolf,
    risk_shares,
    schafer_strimmer_correlation,
    shrunk_correlation,
)
from ustalpha.book.ledger import (
    DEVELOPMENT,
    FAMILY_CHECK,
    HOLDOUT_SPENT,
    RUN_HOLDOUTS,
    VALIDATION,
    Candidate,
    HoldoutEvidence,
    SleeveStats,
    admit,
    nw_t,
    open_trades,
    sleeve_daily,
    sleeve_stats,
    study_window_daily,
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


def _mk_stats(
    mean: float,
    t_val: float,
    *,
    ex5: float | None = None,
    yr_share: float = 0.2,
    top_yr: int = 2018,
) -> SleeveStats:
    return SleeveStats(
        sessions=1000,
        active=100,
        trades=100,
        mean_bp=mean,
        sd_bp=1.0,
        sharpe=mean * math.sqrt(252),
        nw_t=t_val,
        mean_ex_best5_bp=mean if ex5 is None else ex5,
        year_share=yr_share,
        top_year=top_yr,
    )


def test_synthetic_stream_building_single_leg_and_multi_pair_costing() -> None:
    """Known-answer check of single-leg (2 orders) and pair (4 orders) costing & exit booking."""
    ws = window_set("syn", SECTION, holdout_run=False)
    sessions = _sessions()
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


def test_f7_study_window_daily_keeps_straddling_dev_trade_out_of_validation() -> None:
    """Verifies F7 fix: study_window_daily keeps a straddling development hold in development."""
    ws = window_set("syn", SECTION, holdout_run=False)
    sessions = _sessions()
    trades = pd.DataFrame(
        {
            "entry_day": [date(2018, 6, 1), date(2018, 12, 28), date(2019, 6, 3)],
            "exit_day": [date(2018, 6, 4), date(2019, 1, 3), date(2019, 6, 4)],
            "gross_bp": [1.02, 10.02, -0.98],
            "net_bp": [1.00, 10.00, -1.00],
            "study_window": [DEVELOPMENT, DEVELOPMENT, VALIDATION],
        }
    )
    book_view = sleeve_daily(trades, sessions, ws, start=date(2018, 1, 2))
    adm_view = study_window_daily(trades, sessions, ws, start=date(2018, 1, 2))

    # Book view still books on exit_day's calendar window (+9 bp in validation).
    assert float(
        book_view.loc[book_view["window"].eq(VALIDATION), "net_bp"].sum()
    ) == pytest.approx(9.00)
    # Admission view keeps the +10 bp development hold in development; validation stays -1 bp.
    dev_adm = adm_view.loc[adm_view["window"].eq(DEVELOPMENT)]
    val_adm = adm_view.loc[adm_view["window"].eq(VALIDATION)]
    assert float(dev_adm["net_bp"].sum()) == pytest.approx(11.00)
    assert float(val_adm["net_bp"].sum()) == pytest.approx(-1.00)
    assert sleeve_stats(val_adm).mean_bp < 0.0
    assert date(2019, 1, 3) in dev_adm.index
    assert val_adm.loc[date(2019, 1, 3), "net_bp"] == 0.0
    # Edge case (N4b): dev year_share buckets the Jan-2019 exit under calendar year 2019.
    dev_share, dev_top = year_share(dev_adm["net_bp"])
    assert dev_top == 2019
    assert dev_share == pytest.approx(10.0 / 11.0)


def test_f7_study_window_daily_accepts_exit_before_start_unlike_sleeve_daily() -> None:
    """Demonstrates N4a: study_window_daily omits the exit_day.isin(labels.index) guard."""
    ws = window_set("syn", SECTION, holdout_run=False)
    sessions = _sessions()
    trades = pd.DataFrame(
        {
            "entry_day": [date(2017, 2, 1)],
            "exit_day": [date(2017, 2, 2)],
            "gross_bp": [1.02],
            "net_bp": [1.00],
            "study_window": [DEVELOPMENT],
        }
    )
    # Coverage starts in 2018, so 2017-02-02 is outside covered labels.
    with pytest.raises(ValueError, match="outside the covered windows"):
        sleeve_daily(trades, sessions, ws, start=date(2018, 1, 2))
    # study_window_daily does not check labels.index and silently includes the 2017 exit.
    adm = study_window_daily(trades, sessions, ws, start=date(2018, 1, 2))
    assert date(2017, 2, 2) in adm.index
    assert float(adm["net_bp"].sum()) == pytest.approx(1.00)


def test_f4_schafer_strimmer_known_answer_and_sparse_preservation() -> None:
    """Verifies F4 fix: hand-derived Schafer-Strimmer formula and sparse-sleeve preservation."""
    # Hand-derived case: x = [1, 2, 3, 4], y = [1, 3, 2, 4] -> lambda = 25/48, r = 23/60.
    corr_2, lam_2 = schafer_strimmer_correlation([[1, 1], [2, 3], [3, 2], [4, 4]])
    assert lam_2 == pytest.approx(25 / 48)
    assert corr_2[0, 1] == pytest.approx(23 / 60)
    assert np.allclose(np.diag(corr_2), 1.0)

    # Second case: y = -x = [-1, -2, -3, -4]: w_k = -z_k^2 = [-1.35, -0.15, -0.15, -1.35],
    # wbar = -0.75, sum(w - wbar)^2 = 1.44, Var(r) = 4/27 * 1.44 = 16/75 -> lambda = 16/75.
    corr_neg, lam_neg = schafer_strimmer_correlation([[1, -1], [2, -2], [3, -3], [4, -4]])
    assert lam_neg == pytest.approx(16 / 75)
    assert corr_neg[0, 1] == pytest.approx(-59 / 75)

    # Third case: Rademacher collinear pair has constant w_k = -3/4 -> Var(r) = 0, lambda = 0.
    corr_rad, lam_rad = schafer_strimmer_correlation([[1, -1], [-1, 1], [1, -1], [-1, 1]])
    assert lam_rad == pytest.approx(0.0)
    assert corr_rad[0, 1] == pytest.approx(-1.0)

    # Sparse sleeves: Ledoit-Wolf on z gives 1.0; v1.1 shrunk_correlation preserves r.
    rng = np.random.default_rng(42)
    t_obs = 3000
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

    z_lw = ((wide - wide.mean()) / wide.std(ddof=0)).to_numpy(dtype=float)
    _, shrink_lw = ledoit_wolf(z_lw)
    assert shrink_lw == pytest.approx(1.0)

    corr_ss, shrink_ss, shared = shrunk_correlation(wide)
    assert shared == t_obs
    assert shrink_ss < 0.20
    assert float(corr_ss.iloc[0, 1]) == pytest.approx((1.0 - shrink_ss) * raw_r)
    assert 0.07 < float(corr_ss.iloc[0, 1]) < raw_r


def test_f4_disjoint_positive_sleeves_retain_spurious_negative_corr() -> None:
    """Demonstrates residual F4/exit-day artifact: disjoint positive sleeves yield lambda < 1."""
    t_obs = 2200
    a = np.zeros(t_obs)
    b = np.zeros(t_obs)
    # Disjoint booking days (like EOM-1 on E vs AUC-1 on E-3..E-1), both positive mean.
    a[::22] = 3.0
    b[5::11] = 0.5
    assert int(((a != 0) & (b != 0)).sum()) == 0
    raw_r = float(np.corrcoef(a, b)[0, 1])
    expected_r = -a.mean() * b.mean() / (a.std(ddof=1) * b.std(ddof=1))
    assert raw_r == pytest.approx(expected_r, rel=1e-2)
    assert raw_r < 0.0

    corr_ss, lam_ss = schafer_strimmer_correlation(np.column_stack([a, b]))
    # Because a_k * b_k == 0 everywhere, Var(r) is small relative to r^2, so lambda << 1.
    assert lam_ss < 0.25
    assert corr_ss[0, 1] < 0.0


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


def test_f9_per_window_year_shares_catch_single_year_validation_dominance() -> None:
    """Verifies F9 fix: 112.5% val single-year dominance passes pooled 40% but fails val 60%."""
    days = _sessions(date(2015, 1, 1), date(2020, 12, 31))
    net = pd.Series(0.0, index=days)
    for yr in (2015, 2016, 2017, 2018):
        d = next(day for day in days if day.year == yr)
        net.loc[d] = 25.0
    net.loc[next(day for day in days if day.year == 2019)] = -5.0
    net.loc[next(day for day in days if day.year == 2020)] = 45.0

    dev_share, _ = year_share(net.loc[[d.year <= 2018 for d in net.index]])
    val_share, val_yr = year_share(net.loc[[d.year >= 2019 for d in net.index]])
    pooled_share, _ = year_share(net)
    assert val_yr == 2020
    assert val_share == pytest.approx(45.0 / 40.0)
    assert pooled_share == pytest.approx(45.0 / 140.0)
    assert pooled_share <= 0.40
    assert dev_share == pytest.approx(0.25)

    cand = Candidate(
        name="lumpy_val",
        development=_mk_stats(0.1, 2.5, yr_share=dev_share),
        validation=_mk_stats(0.05, 1.2, yr_share=val_share, top_yr=2020),
        pooled_year_share=pooled_share,
        mechanism=True,
        preregistered=True,
    )
    corr = pd.DataFrame([[1.0]], index=["lumpy_val"], columns=["lumpy_val"])
    res = admit([cand], corr)[0]
    assert not res.admitted
    assert res.failed == ("no year > 60% of val net",)


def test_f8_dev_only_weights_and_corr_span_are_invariant_to_validation_data() -> None:
    """Verifies F8 fix: weights and shrinkage fit on development ignore validation mutations."""
    rng = np.random.default_rng(11)
    days = _sessions(date(2017, 1, 1), date(2020, 12, 31))
    wide = pd.DataFrame(
        {"a": rng.normal(0.05, 1.5, len(days)), "b": rng.normal(0.04, 0.7, len(days))},
        index=days,
    )
    windows = calendar_windows(days[0], date(2019, 1, 1), days[-1])
    dev_span = windows[DEVELOPMENT]
    dev_mask = (wide.index >= dev_span[0]) & (wide.index <= dev_span[1])
    sd_dev = wide.loc[dev_mask].std(ddof=1)

    book_orig = build_book(wide, sd_dev, windows, corr_span=dev_span)

    wide_mut = wide.copy()
    wide_mut.loc[~dev_mask, "b"] *= 5.0  # extreme volatility shock in validation only
    book_mut = build_book(wide_mut, sd_dev, windows, corr_span=dev_span)

    assert np.allclose(book_orig.weights.weights.to_numpy(), book_mut.weights.weights.to_numpy())
    assert book_orig.shrinkage == pytest.approx(book_mut.shrinkage)
    assert book_orig.shared_sessions == int(dev_mask.sum())
    assert book_orig.stats[DEVELOPMENT] == book_mut.stats[DEVELOPMENT]


def test_drought_dilutes_unconditional_sd_and_skews_active_regime_risk_share() -> None:
    """Residual F8 note (deferred to v2): zero drought still dilutes unconditional daily SD."""
    rng = np.random.default_rng(7)
    n = 2000
    a = rng.normal(0.0, 1.0, size=n)
    b = np.zeros(n)
    b[:1000] = rng.normal(0.0, 1.0, size=1000)
    sd_full = pd.Series({"a": float(a.std(ddof=1)), "b": float(b.std(ddof=1))})
    corr_id = pd.DataFrame(np.eye(2), index=["a", "b"], columns=["a", "b"])
    w = equal_risk_weights(sd_full, corr_id, cap=0.20).weights.to_numpy()
    assert w[1] > 0.56
    cov_active = np.cov(np.vstack([a[:1000], b[:1000]]), ddof=1)
    sh_active = risk_shares(w, cov_active)
    assert sh_active[1] > 0.64


def test_f10_coverage_start_and_all_covered_vs_union_book() -> None:
    """Verifies F10 fix: window-start coverage and union vs all_covered book stats."""
    ws = window_set("syn", SECTION, holdout_run=False)
    sessions = _sessions()
    trades = pd.DataFrame(
        {
            "entry_day": [date(2018, 6, 1)],
            "exit_day": [date(2018, 6, 4)],
            "gross_bp": [2.02],
            "net_bp": [2.00],
        }
    )
    daily = sleeve_daily(trades, sessions, ws, start=ws.development[0])
    dev_days = sessions[(sessions >= ws.development[0]) & (sessions <= ws.development[1])]
    assert daily.index[0] == dev_days[0]
    assert int(daily["window"].eq(DEVELOPMENT).sum()) == len(dev_days)

    # Union vs all_covered when sleeve A ends early and sleeve B runs flat zeros in the tail.
    rng = np.random.default_rng(99)
    days = _sessions(date(2017, 1, 1), date(2020, 12, 31))
    windows = calendar_windows(days[0], date(2019, 1, 1), days[-1])
    n_active = sum(d <= date(2020, 6, 30) for d in days)
    a = np.full(len(days), np.nan)
    a[:n_active] = rng.normal(0.15, 1.8, size=n_active)
    b = np.zeros(len(days))
    b[:n_active] = rng.normal(0.06, 0.9, size=n_active)
    wide = pd.DataFrame({"a": a, "b": b}, index=days)
    sd_dev = wide.loc[wide.index < date(2019, 1, 1)].std(ddof=1)
    book = build_book(wide, sd_dev, windows, corr_span=windows[DEVELOPMENT])
    st_union = book.stats[VALIDATION]
    st_all = book.stats_all_covered[VALIDATION]
    assert st_union.sessions == sum(d >= date(2019, 1, 1) for d in days)
    assert st_all.sessions == sum(date(2019, 1, 1) <= d <= date(2020, 6, 30) for d in days)
    assert st_union.sharpe < st_all.sharpe
    assert (
        book_stats(
            book_pnl(wide, book.weights.weights, all_covered=True).loc[
                lambda s: s.index >= date(2019, 1, 1)
            ]
        )
        == st_all
    )


def test_f11_admit_records_corr_failure_even_when_standalone_check_fails() -> None:
    """Verifies F11.3 fix: admit() records corr >= 0.30 alongside standalone failures."""
    c_top = Candidate(
        name="top",
        development=_mk_stats(0.1, 3.0),
        validation=_mk_stats(0.1, 2.0),
        pooled_year_share=0.2,
        mechanism=True,
        preregistered=True,
    )
    c_twin_fail = Candidate(
        name="twin_fail",
        development=_mk_stats(0.1, 2.0),
        validation=_mk_stats(0.1, 1.5),
        pooled_year_share=0.2,
        mechanism=True,
        preregistered=False,
        holdout=HoldoutEvidence(status="passed", nw_t=1.2, verdict="ok", source="syn"),
    )
    corr = pd.DataFrame(
        [[1.0, 0.95], [0.95, 1.0]], index=["top", "twin_fail"], columns=["top", "twin_fail"]
    )
    res = {a.name: a for a in admit([c_top, c_twin_fail], corr)}
    assert res["twin_fail"].max_corr_with_admitted == pytest.approx(0.95)
    assert res["twin_fail"].failed == ("pre-registered rule", "corr with admitted < 0.3")


def test_f6_run_holdouts_includes_ops1_emr1_intra2() -> None:
    """Verifies F6 fix: RUN_HOLDOUTS includes rows 1-10 of HOLDOUTS.md."""
    expected = {"auc1", "eom1", "fomc1", "seas1", "ofi1", "seas2", "oni1", "ops1", "emr1", "intra2"}
    assert expected <= RUN_HOLDOUTS


def test_f5_usd_5k_arithmetic_and_open_trades_holdout_leak() -> None:
    """Verifies F5 v1.1 sizing arithmetic and demonstrates N1 (open_trades holdout leak)."""
    # EOM-1 v1.1 single-sleeve arithmetic (dev & val).
    for mean_bp, sd_bp, exp_units, exp_alloc, exp_sd in (
        (0.136340, 1.727101, 12.2243, 36672.93, 63337.84),
        (0.122208, 1.949861, 13.6380, 40913.89, 79776.40),
    ):
        units = 5000.0 / (mean_bp * 3000.0)
        alloc = units * 3000.0
        assert units == pytest.approx(exp_units, abs=1e-2)
        assert alloc == pytest.approx(exp_alloc, abs=5.0)
        assert sd_bp * alloc == pytest.approx(exp_sd, abs=5.0)

    # Demonstrate N1: open_trades built on all trades (including holdout_spent) puts spent-holdout
    # trades inside a wider book validation span (e.g. sleeve val ends 2020-06, book val 2020-12).
    sessions = _sessions(date(2019, 1, 1), date(2020, 12, 31))
    trades_with_spent = pd.DataFrame(
        {
            "entry_day": [date(2020, 1, 28), date(2020, 9, 28), date(2020, 9, 28)],
            "exit_day": [date(2020, 1, 31), date(2020, 9, 30), date(2020, 9, 30)],
            "gross_bp": [1.0, 1.0, 1.0],
            "net_bp": [1.0, 1.0, 1.0],
            "study_window": [VALIDATION, HOLDOUT_SPENT, HOLDOUT_SPENT],
        }
    )
    open_all = open_trades(trades_with_spent, sessions)
    open_adm_only = open_trades(
        trades_with_spent.loc[trades_with_spent["study_window"].ne(HOLDOUT_SPENT)], sessions
    )
    book_val_slice = (sessions >= date(2019, 1, 1)) & (sessions <= date(2020, 12, 31))
    # True validation max_trades_open is 1; unfiltered open_trades leaks 2 from holdout_spent!
    assert int(open_adm_only.loc[book_val_slice].max()) == 1
    assert int(open_all.loc[book_val_slice].max()) == 2


def test_nw_t_zero_padding_deflates_sparse_monthly_t_and_sharpe() -> None:
    """Known-answer verification of why EOM-1 daily Sharpe/NW t < monthly Sharpe/NW t."""
    rng = np.random.default_rng(123)
    n_months = 103
    monthly = rng.normal(3.2, 7.3, size=n_months)
    n_days = 2212
    daily = np.zeros(n_days)
    idx = np.linspace(15, n_days - 1, n_months, dtype=int)
    daily[idx] = monthly
    sr_mo = float(monthly.mean() / monthly.std(ddof=1) * math.sqrt(12))
    sr_day = float(daily.mean() / daily.std(ddof=1) * math.sqrt(252))
    assert sr_day < sr_mo
    assert nw_t(daily) < nw_t(monthly)


def test_f1_superset_blocked_by_failed_holdout_subset_and_transitive_edge_case() -> None:
    """Verifies F1 fix (contains blocks H1, allows passing complement) and 2-hop edge case."""
    failed = HoldoutEvidence(status="failed", nw_t=-0.5, verdict="rejected", source="syn")
    passed = HoldoutEvidence(status="passed", nw_t=1.2, verdict="thin", source="syn")
    cands = [
        Candidate(
            name="R1",
            development=_mk_stats(0.10, 5.0),
            validation=_mk_stats(0.08, 2.5),
            pooled_year_share=0.25,
            mechanism=True,
            preregistered=False,
            holdout=failed,
        ),
        Candidate(
            name="H1",
            development=_mk_stats(0.05, 3.5),
            validation=_mk_stats(0.03, 1.2),
            pooled_year_share=0.34,
            mechanism=True,
            preregistered=True,
            holdout=passed,
            contains=("R1",),
        ),
        Candidate(
            name="H1 ex-R1 weak",
            development=_mk_stats(0.01, 1.1, yr_share=0.94),
            validation=_mk_stats(0.003, 0.13, ex5=-0.017, yr_share=9.5),
            pooled_year_share=0.96,
            mechanism=True,
            preregistered=True,
        ),
        Candidate(
            name="H1 ex-R1 strong",
            development=_mk_stats(0.04, 2.2),
            validation=_mk_stats(0.03, 1.3),
            pooled_year_share=0.28,
            mechanism=True,
            preregistered=True,
        ),
    ]
    names = [c.name for c in cands]
    corr = pd.DataFrame(np.eye(len(names)), index=names, columns=names)
    res = {a.name: a for a in admit(cands, corr)}
    assert not res["R1"].admitted
    assert not res["H1"].admitted
    assert res["H1"].failed == (FAMILY_CHECK,)
    assert not res["H1 ex-R1 weak"].admitted
    assert res["H1 ex-R1 strong"].admitted

    # Edge case (N4c): 2-hop transitive containment A -> B -> C (where C failed, B unrun).
    c_chain = [
        replace(cands[0], name="C"),
        Candidate(
            name="B",
            development=_mk_stats(0.05, 3.0),
            validation=_mk_stats(0.04, 1.5),
            pooled_year_share=0.2,
            mechanism=True,
            preregistered=True,
            contains=("C",),
        ),
        Candidate(
            name="A",
            development=_mk_stats(0.05, 2.5),
            validation=_mk_stats(0.04, 1.5),
            pooled_year_share=0.2,
            mechanism=True,
            preregistered=True,
            contains=("B",),
        ),
    ]
    corr_chain = pd.DataFrame(np.eye(3), index=["C", "B", "A"], columns=["C", "B", "A"])
    res_chain = {a.name: a for a in admit(c_chain, corr_chain)}
    assert not res_chain["B"].admitted
    assert FAMILY_CHECK in res_chain["B"].failed
    # Current 1-hop check does not propagate C's failure through B to A unless A lists C directly.
    assert res_chain["A"].admitted
