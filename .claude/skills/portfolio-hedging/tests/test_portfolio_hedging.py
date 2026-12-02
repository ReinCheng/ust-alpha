"""Comprehensive known-answer, causality, and CLI tests for the portfolio-hedging skill."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_DIR / "scripts"
EVALS_DIR = SKILL_DIR / "evals"


def _load_module(name: str, path: Path) -> ModuleType:
    """Dynamically load a skill script module by path."""
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"Unable to load module {name} from {path}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


bond_risk = _load_module("ph_bond_risk", SCRIPTS_DIR / "bond_risk.py")
futures_ctd = _load_module("ph_futures_ctd", SCRIPTS_DIR / "futures_ctd.py")
key_rate = _load_module("ph_key_rate", SCRIPTS_DIR / "key_rate.py")
pca_hedge = _load_module("ph_pca_hedge", SCRIPTS_DIR / "pca_hedge.py")
minvar_hedge = _load_module("ph_minvar_hedge", SCRIPTS_DIR / "minvar_hedge.py")
hedge_report = _load_module("ph_hedge_report", SCRIPTS_DIR / "hedge_report.py")
simulate = _load_module("ph_simulate", SCRIPTS_DIR / "ph_simulate.py")


def test_skill_frontmatter_and_layout() -> None:
    """Verify SKILL.md frontmatter constraints, line count, and required artifacts."""
    skill_md = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    lines = skill_md.splitlines()
    assert len(lines) < 500
    assert lines[0] == "---"
    end_idx = lines.index("---", 1)
    fm_text = "\n".join(lines[1:end_idx])
    assert "name: portfolio-hedging" in fm_text

    # Extract description block length (folded YAML scalar)
    desc_lines: list[str] = []
    in_desc = False
    for line in lines[1:end_idx]:
        if line.startswith("description:"):
            in_desc = True
            continue
        if in_desc:
            if line.startswith("  "):
                desc_lines.append(line.strip())
            else:
                break
    desc_text = " ".join(desc_lines)
    assert 100 < len(desc_text) <= 1024
    assert "DV01" in desc_text
    assert "对冲" in desc_text

    assert (SKILL_DIR / "assets" / "hedge-plan.md").is_file()
    for ref_name in (
        "duration-and-convexity.md",
        "futures-ctd-and-roll.md",
        "key-rate-and-pca.md",
        "minvar-and-cross-hedging.md",
        "effectiveness-and-rebalancing.md",
        "pitfalls.md",
        "literature-and-tools.md",
    ):
        assert (SKILL_DIR / "references" / ref_name).is_file()


def test_bond_par_zero_and_ytm_roundtrip() -> None:
    """Check closed-form par bond, zero-coupon duration/convexity, and YTM solver."""
    clean, accrued, dirty = bond_risk.bond_price(
        coupon_rate=0.05, maturity_years=10.0, ytm=0.05, face_usd=100.0, freq=2
    )
    assert clean == pytest.approx(100.0, abs=1e-10)
    assert dirty == pytest.approx(100.0, abs=1e-10)
    assert accrued == pytest.approx(0.0, abs=1e-12)

    # Zero-coupon bond closed forms: MacDur = T, ModDur = T / (1 + y/2),
    # Convexity = T * (T + 0.5) / (1 + y/2)^2
    z_metrics = bond_risk.bond_risk(
        coupon_rate=0.0, maturity_years=10.0, ytm=0.04, face_usd=100.0, freq=2
    )
    assert z_metrics.macaulay_duration_yrs == pytest.approx(10.0, rel=1e-10)
    assert z_metrics.modified_duration_yrs == pytest.approx(10.0 / 1.02, rel=1e-10)
    assert z_metrics.convexity_analytical == pytest.approx(10.0 * 10.5 / (1.02**2), rel=1e-10)
    assert z_metrics.dv01_effective_usd == pytest.approx(z_metrics.dv01_analytical_usd, rel=1e-5)
    assert z_metrics.convexity_effective == pytest.approx(z_metrics.convexity_analytical, rel=1e-4)

    # Fractional maturity stub YTM round-trip
    clean_f, acc_f, dirty_f = bond_risk.bond_price(
        coupon_rate=0.0425, maturity_years=4.75, ytm=0.0462, face_usd=100.0, freq=2
    )
    assert acc_f > 0.0
    assert dirty_f == pytest.approx(clean_f + acc_f, abs=1e-12)
    solved_y = bond_risk.bond_ytm(
        target_price_usd=clean_f,
        coupon_rate=0.0425,
        maturity_years=4.75,
        face_usd=100.0,
        freq=2,
        is_clean=True,
    )
    assert solved_y == pytest.approx(0.0462, abs=1e-10)


def test_portfolio_curve_and_butterfly_weights() -> None:
    """Verify portfolio convexity Taylor accuracy, curve neutrality, and PC-neutral butterfly."""
    bonds_df, _ = simulate.sim_bond_portfolio(style="diversified")
    port = bond_risk.portfolio_bond_risk(bonds_df)
    assert float(port["net_dv01_analytical_usd"]) > 40_000.0
    shocks = port["parallel_shocks"]
    assert isinstance(shocks, list)
    for row in shocks:
        exact = float(row["exact_pnl_usd"])
        dur_only = float(row["duration_only_pnl_usd"])
        dur_conv = float(row["duration_convexity_pnl_usd"])
        assert abs(exact - dur_conv) < 0.05 * abs(exact - dur_only)

    cw = bond_risk.curve_weights(
        dv01_short_usd=190.0, dv01_long_usd=780.0, target_leg_dv01_usd=5000
    )
    assert cw.net_dv01_usd == pytest.approx(0.0, abs=1e-10)
    assert cw.short_leg_units > 0.0
    assert cw.long_leg_units < 0.0

    # Equal-DV01 butterfly
    fly_eq = bond_risk.butterfly_weights(
        dv01_short_usd=190.0,
        dv01_belly_usd=450.0,
        dv01_long_usd=780.0,
        belly_dv01_usd=1000.0,
        mode="equal_dv01",
    )
    assert fly_eq.net_dv01_usd == pytest.approx(0.0, abs=1e-10)

    # PC1+PC2-neutral butterfly
    fly_pc = bond_risk.butterfly_weights(
        dv01_short_usd=190.0,
        dv01_belly_usd=450.0,
        dv01_long_usd=780.0,
        belly_dv01_usd=1000.0,
        mode="pc_neutral",
        pc1_loadings=(0.35, 0.42, 0.36),
        pc2_loadings=(-0.55, -0.05, 0.60),
    )
    assert fly_pc.residual_pc1_usd == pytest.approx(0.0, abs=1e-10)
    assert fly_pc.residual_pc2_usd == pytest.approx(0.0, abs=1e-10)


def test_cme_conversion_factor_ctd_and_roll() -> None:
    """Verify exact CME 6% conversion factor identities, CTD ranking, switch flag, and roll."""
    assert futures_ctd.cme_conversion_factor(0.06, 10, 0, "quarter") == 1.0
    assert futures_ctd.cme_conversion_factor(0.06, 5, 0, "month") == 1.0
    # Quarter vs 1-month rounding diverges at 8 remaining months
    cf_q = futures_ctd.cme_conversion_factor(0.04, 4, 8, "quarter")
    cf_m = futures_ctd.cme_conversion_factor(0.04, 4, 8, "month")
    assert cf_q != cf_m

    basket_df, meta = simulate.sim_ctd_basket(near_switch=True)
    res = futures_ctd.deliverable_basket_analysis(
        basket_df=basket_df,
        futures_price=float(meta["futures_price"]),
        repo_rate=float(meta["repo_rate"]),
        days_to_delivery=int(meta["days_to_delivery"]),
        contract_face_usd=float(meta["contract_face_usd"]),
    )
    assert res["ctd_bond_id"] == meta["expected_ctd_bond_id"]
    assert bool(res["ctd_switch_risk"]) is True
    expected_fut_dv01 = (float(res["ctd_dv01_per_100"]) / float(res["ctd_cf"])) * 1000.0
    assert float(res["futures_dv01_usd"]) == pytest.approx(expected_fut_dv01, rel=1e-10)

    hedge = futures_ctd.futures_hedge_contracts(
        target_portfolio_dv01_usd=50_000.0,
        ctd_dv01_per_100=float(res["ctd_dv01_per_100"]),
        ctd_cf=float(res["ctd_cf"]),
        contract_face_usd=100_000.0,
    )
    assert hedge.exact_contracts < 0.0
    assert abs(hedge.residual_dv01_usd) <= 0.5 * hedge.futures_dv01_usd + 1e-9

    roll = futures_ctd.futures_roll_analysis(
        front_dv01_usd=68.0,
        back_dv01_usd=73.5,
        front_contracts=-500.0,
        front_price=110.50,
        back_price=110.1875,
    )
    assert roll.dv01_roll_ratio == pytest.approx(68.0 / 73.5, rel=1e-12)
    assert abs(roll.matched_rounded_dv01_drift_usd) < abs(roll.naive_1to1_dv01_drift_usd)
    assert len(roll.warnings) >= 1


def test_key_rate_partition_of_unity_and_barbell_hedge() -> None:
    """Verify Ho (1992) partition of unity, KR01 sum identity, and barbell non-parallel hedge."""
    tenors = np.array([0.5, 1.0, 2.0, 5.0, 10.0, 30.0])
    eval_t = np.array([0.25, 0.75, 1.5, 3.5, 7.2, 18.0, 35.0])
    shift_sum = sum(key_rate.tent_shift(tenors, j, eval_t) for j in range(len(tenors)))
    np.testing.assert_allclose(shift_sum, np.ones_like(eval_t), atol=1e-12)

    bonds_df, curve_df = simulate.sim_bond_portfolio(style="barbell_bullet")
    prof = key_rate.portfolio_key_rate_profile(bonds_df, curve_df)
    # Parallel DV01 is ~0 yet KR01 vector has large offsetting exposures
    assert abs(float(prof["parallel_dv01_usd"])) < 250.0
    assert abs(float(prof["reconcile_error_usd"])) < 5.0
    kr01_vec = np.asarray(prof["portfolio_kr01_usd"], dtype=float)
    assert float(np.linalg.norm(kr01_vec)) > 40_000.0

    # 3-instrument hedge (2y, 10y, 30y) neutralizes the barbell-vs-bullet KR01 profile
    hedges_df = pd.DataFrame(
        [
            {"bond_id": "H2", "coupon_rate": 0.0425, "maturity_years": 2.0, "face_usd": 1e6},
            {"bond_id": "H10", "coupon_rate": 0.04375, "maturity_years": 10.0, "face_usd": 1e6},
            {"bond_id": "H30", "coupon_rate": 0.0475, "maturity_years": 30.0, "face_usd": 1e6},
        ]
    )
    h_prof = key_rate.portfolio_key_rate_profile(hedges_df, curve_df)
    h_bonds = h_prof["bonds"]
    assert isinstance(h_bonds, list)
    h_mat = np.column_stack([np.asarray(b["kr01_usd"], dtype=float) for b in h_bonds])
    sol = key_rate.solve_key_rate_hedge(
        target_kr01_usd=kr01_vec,
        hedge_kr01_matrix=h_mat,
        hedge_names=["H2", "H10", "H30"],
    )
    assert float(sol["l2_kr01_reduction"]) > 0.99


def test_pca_recovery_and_strict_causality() -> None:
    """Verify 3-factor PCA loading recovery, PCA-neutral hedge, and walk-forward causality."""
    yields_df, truth = simulate.sim_yield_curve_panel(n_days=600, seed=11)
    _, tenors, changes_bp = pca_hedge.load_yield_changes_bp(yields_df, units="bp")
    pca = pca_hedge.fit_yield_pca(changes_bp, tenor_names=tenors, n_components=3)
    assert float(pca["cumulative_explained_variance"]) > 0.98

    est_v = np.asarray(pca["loadings_matrix"], dtype=float)
    true_v = np.asarray(truth["true_loadings"], dtype=float)
    for j in range(3):
        cos_sim = float(np.dot(est_v[:, j], true_v[:, j]))
        assert cos_sim > 0.97

    # Zero parallel DV01 curve exposure across all 7 tenors (including belly 5y/7y/20y)
    # hedged with only 3 liquid benchmark instruments (2y, 10y, 30y).
    target_dv01 = np.array([15_000.0, 10_000.0, -20_000.0, -25_000.0, -5_000.0, 10_000.0, 15_000.0])
    hedge_mat = np.zeros((7, 3), dtype=float)
    hedge_mat[0, 0] = 1000.0  # 2y hedge
    hedge_mat[4, 1] = 1000.0  # 10y hedge
    hedge_mat[6, 2] = 1000.0  # 30y hedge

    sol = pca_hedge.solve_pca_hedge(
        target_dv01_usd=target_dv01,
        hedge_dv01_matrix=hedge_mat,
        loadings_matrix=est_v,
        cov_bp2=np.asarray(pca["cov_bp2"], dtype=float),
        hedge_names=["H2", "H10", "H30"],
        n_factors=3,
    )
    post_pc = sol["post_pc_exposure_usd"]
    assert isinstance(post_pc, dict)
    for val in post_pc.values():
        assert abs(float(val)) < 1e-8
    assert float(sol["analytical_variance_reduction"]) > 0.90

    # Walk-forward causal check: perturb future data after day 300 on the full panel
    # and verify all OOS hedged P&Ls before day 300 are invariant to the future shock.
    wf_base = pca_hedge.walkforward_causal_pca_hedge(
        yield_changes_bp=changes_bp,
        tenor_names=tenors,
        target_dv01_usd=target_dv01,
        hedge_dv01_matrix=hedge_mat,
        hedge_names=["H2", "H10", "H30"],
        window=120,
    )
    perturbed = changes_bp.copy()
    perturbed[300:] += 50.0
    wf_pert = pca_hedge.walkforward_causal_pca_hedge(
        yield_changes_bp=perturbed,
        tenor_names=tenors,
        target_dv01_usd=target_dv01,
        hedge_dv01_matrix=hedge_mat,
        hedge_names=["H2", "H10", "H30"],
        window=120,
    )
    base_pnls = np.asarray(wf_base["step_pca_hedged_pnl_usd"], dtype=float)
    pert_pnls = np.asarray(wf_pert["step_pca_hedged_pnl_usd"], dtype=float)
    # Steps 0..(300 - 120 - 1) correspond to days 120..299 strictly before the perturbation
    np.testing.assert_allclose(base_pnls[:180], pert_pnls[:180], atol=1e-7)
    assert float(wf_base["oos_pca_variance_reduction"]) > 0.90
    assert float(wf_base["oos_naive_dv01_variance_reduction"]) < 0.05


def test_minvar_level_trap_beta_and_regime_breakdown() -> None:
    """Verify min-var recovery, level-series fail-closed error, beta hedge, and OOS breakdown."""
    df, meta = simulate.sim_cross_hedge_regime(n_days=750, break_day=500, seed=12)

    # Price-level regression trap must raise ValueError
    with pytest.raises(ValueError, match="LEVEL series"):
        minvar_hedge.estimate_minvar_hedge(
            target_ret=df["target_price"].to_numpy(dtype=float),
            hedge_rets=df["hedge_price"].to_numpy(dtype=float),
            hedge_names=["hedge_price"],
        )

    pre_df = df.iloc[:500]
    fit = minvar_hedge.estimate_minvar_hedge(
        target_ret=pre_df["target_ret"].to_numpy(dtype=float),
        hedge_rets=pre_df["hedge_ret"].to_numpy(dtype=float),
        hedge_names=["hedge_ret"],
        method="ols",
    )
    ratios = fit["hedge_ratios"]
    assert isinstance(ratios, dict)
    assert float(ratios["hedge_ret"]) == pytest.approx(1.25, abs=0.08)
    assert float(fit["variance_reduction"]) == pytest.approx(float(fit["r_squared"]), abs=1e-6)
    assert float(fit["variance_reduction"]) > 0.80

    # Walk-forward catches post-break regime collapse
    wf = minvar_hedge.walkforward_minvar_hedge(
        df=df,
        target_col="target_ret",
        hedge_cols=["hedge_ret"],
        window=60,
        method="ewma",
        ewma_halflife=25.0,
        cost_bps=2.0,
        oos_start=str(meta["oos_start"]),
    )
    assert bool(wf["regime_breakdown"]) is True
    oos_stats = wf["out_of_sample_walkforward"]
    assert isinstance(oos_stats, dict)
    assert float(oos_stats["net_variance_reduction"]) < 0.30

    b_res = minvar_hedge.beta_hedge(
        portfolio_value_usd=10_000_000.0,
        portfolio_beta=1.20,
        hedge_unit_value_usd=250_000.0,
        hedge_beta=1.0,
        target_beta=0.0,
    )
    assert b_res["exact_contracts"] == pytest.approx(-48.0, abs=1e-10)
    assert b_res["realized_beta_rounded"] == pytest.approx(0.0, abs=1e-10)


def test_hedge_report_verdicts_and_rebalancing(tmp_path: Path) -> None:
    """Verify EFFECTIVE, INEFFECTIVE, FIX_DATA verdicts, report files, and rebalancing bands."""
    rng = np.random.default_rng(99)
    dates = pd.bdate_range("2023-01-02", periods=200).date
    u = rng.normal(0.0, 10_000.0, size=200)
    h_good = -u + rng.normal(0.0, 2_000.0, size=200)
    good_df = pd.DataFrame({"date": dates, "unhedged_pnl": u, "hedge_pnl": h_good})

    out_dir = tmp_path / "good_report"
    res_good = hedge_report.evaluate_hedge_report(good_df, out_dir=out_dir)
    assert res_good["verdict"] == "EFFECTIVE"
    assert (out_dir / "report.md").is_file()
    assert (out_dir / "results.json").is_file()

    # Sign-reversed hedge triggers FIX_DATA
    bad_sign_df = pd.DataFrame({"date": dates, "unhedged_pnl": u, "hedge_pnl": -h_good})
    res_bad_sign = hedge_report.evaluate_hedge_report(bad_sign_df)
    assert res_bad_sign["verdict"] == "FIX_DATA"

    # Uncorrelated hedge triggers INEFFECTIVE
    h_noise = rng.normal(0.0, 10_000.0, size=200)
    noise_df = pd.DataFrame({"date": dates, "unhedged_pnl": u, "hedge_pnl": h_noise})
    res_noise = hedge_report.evaluate_hedge_report(noise_df)
    assert res_noise["verdict"] == "INEFFECTIVE"

    # Rebalancing band comparison on drifting hedge ratio
    reb_df = simulate.sim_rebalance_drift(n_days=500, seed=17)
    policies = hedge_report.simulate_rebalancing(
        unhedged_ret=reb_df["unhedged_ret"].to_numpy(dtype=float),
        hedge_instr_ret=reb_df["hedge_ret"].to_numpy(dtype=float),
        target_hedge_ratio=reb_df["target_h"].to_numpy(dtype=float),
        cost_bps=2.0,
    )
    by_name = {str(p["policy"]): p for p in policies}
    assert float(by_name["threshold_0.05"]["net_variance_reduction"]) > float(
        by_name["static"]["net_variance_reduction"]
    )
    assert float(by_name["threshold_0.10"]["total_turnover"]) < float(
        by_name["periodic_5"]["total_turnover"]
    )


def test_cli_help_and_eval_file_generator(tmp_path: Path) -> None:
    """Verify every script CLI supports --help and evals/make_files.py generates all 3 cases."""
    for mod in (
        bond_risk,
        futures_ctd,
        key_rate,
        pca_hedge,
        minvar_hedge,
        hedge_report,
        simulate,
    ):
        with pytest.raises(SystemExit) as exc:
            mod.main(["--help"])
        assert exc.value.code == 0

    make_files = _load_module("ph_make_files", EVALS_DIR / "make_files.py")
    make_files.generate_all(tmp_path)
    assert (tmp_path / "ctd-futures-and-roll-hedge" / "files" / "front_zn_basket.csv").is_file()
    assert (tmp_path / "nonparallel-curve-pca-and-krd" / "files" / "yield_history_bp.csv").is_file()
    assert (
        tmp_path / "cross-hedge-breakdown-audit" / "files" / "credit_cross_hedge_raw.csv"
    ).is_file()
