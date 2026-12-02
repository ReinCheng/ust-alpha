"""Known-answer pytest suite for the execution-research skill (simulated data only)."""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"


def _load(name: str) -> Any:
    """Dynamically load a script module from scripts/."""
    spec = importlib.util.spec_from_file_location(f"exr_{name}", SCRIPTS_DIR / f"{name}.py")
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[f"exr_{name}"] = mod
    spec.loader.exec_module(mod)
    return mod


mt = _load("markout_tca")
sf = _load("shortfall")
qs = _load("queue_sim")
sc = _load("schedule")
sim = _load("simulate")


# ------------------------------------------------------------------ validation & markout / TCA


def test_validate_catches_every_injected_execution_bug() -> None:
    """Audit must report every injected data defect and block execution."""
    fills, quotes, injected = sim.sim_dirty_execution(seed=1)
    rep = mt.validate_execution_data(fills, quotes)
    found = {item["check"]: item["count"] for item in rep["issues"]}
    for check, expected_count in injected.items():
        assert check in found, f"Missing audit check {check!r}"
        assert found[check] >= expected_count
    assert not rep["ok"]
    assert rep["blocking"] >= 5


def test_markout_algebraic_identity_and_causality() -> None:
    """Verify exact TCA identity: effective_cost == realized_cost + mid_markout, strictly causal."""
    quotes = pd.DataFrame(
        {
            "ts": [
                "2025-01-06T14:00:00Z",
                "2025-01-06T14:00:01Z",
                "2025-01-06T14:00:05Z",
                "2025-01-06T14:00:10Z",
            ],
            "bid_px": [99.5, 99.0, 98.5, 100.5],
            "ask_px": [100.5, 100.0, 99.5, 101.5],
        }
    )
    # Passive buy at 99.5 (mid=100.0 -> eff=-0.5); mid drops to 99.5 at +1s, 99.0 at +5s
    # Aggressive sell at 99.0 at 14:00:01.5 (mid=99.5 -> eff=+0.5); mid moves to 99.0 at +5s
    fills = pd.DataFrame(
        {
            "fill_id": ["A", "B"],
            "ts": ["2025-01-06T14:00:00.500Z", "2025-01-06T14:00:01.500Z"],
            "side": ["buy", "sell"],
            "qty": [10.0, 10.0],
            "fill_px": [99.5, 99.0],
            "fee": [0.0, 0.1],
        }
    )
    aligned, summary = mt.compute_markouts(
        fills, quotes, horizons_s=(1.0, 5.0), unit="ticks", tick_size=1.0
    )

    # Fill A: buy at 99.5 (mid=100.0); causal mid at +1s is 99.5, at +5s is 99.0
    row_a = aligned.iloc[0]
    assert row_a["liquidity_flag"] == "passive"
    assert row_a["effective_cost"] == pytest.approx(-0.5)
    assert row_a["spread_capture"] == pytest.approx(0.5)
    assert row_a["mid_markout_1s"] == pytest.approx(-0.5)
    assert row_a["adverse_selection_1s"] == pytest.approx(0.5)
    assert row_a["fill_markout_1s"] == pytest.approx(0.0)
    assert row_a["mid_markout_5s"] == pytest.approx(-1.0)
    assert row_a["fill_markout_5s"] == pytest.approx(-0.5)

    # Exact identity on every row & horizon
    for lbl in ("1s", "5s"):
        lhs = aligned["effective_cost"].to_numpy()
        rhs = aligned[f"realized_cost_{lbl}"].to_numpy() + aligned[f"mid_markout_{lbl}"].to_numpy()
        assert np.allclose(lhs, rhs, atol=1e-12)
        assert np.allclose(
            aligned[f"fill_markout_{lbl}"].to_numpy(),
            aligned["spread_capture"].to_numpy() + aligned[f"mid_markout_{lbl}"].to_numpy(),
            atol=1e-12,
        )
    assert summary["passive_qty_share"] == pytest.approx(0.5)


def test_markout_masks_session_break() -> None:
    """Markout horizon crossing a session gap must be NaN (never spliced across break)."""
    quotes = pd.DataFrame(
        {
            "ts": [
                "2025-01-06T21:59:50Z",
                "2025-01-06T21:59:55Z",
                "2025-01-06T23:00:00Z",  # 1-hour session break
            ],
            "bid_px": [100.0, 100.0, 105.0],
            "ask_px": [100.2, 100.2, 105.2],
        }
    )
    fills = pd.DataFrame(
        {
            "ts": ["2025-01-06T21:59:51Z"],
            "side": [1],
            "qty": [5.0],
            "fill_px": [100.2],
        }
    )
    aligned, _ = mt.compute_markouts(
        fills, quotes, horizons_s=(5.0, 4000.0), unit="ticks", tick_size=0.1, session_gap_s=1800.0
    )
    assert math.isfinite(aligned["mid_markout_5s"].iloc[0])
    assert math.isnan(aligned["mid_markout_4000s"].iloc[0])


def test_simulated_toxic_passive_markouts_recovered() -> None:
    """Simulated passive fills with 1.5-tick adverse selection recover exact sign and scale."""
    fills, quotes = sim.sim_fills_and_quotes(
        n_fills=200,
        tick_size=0.015625,
        passive_share=0.5,
        passive_adverse_ticks=1.5,
        aggressive_impact_ticks=0.4,
        seed=2,
    )
    _, summary = mt.compute_markouts(
        fills, quotes, horizons_s=(0.1, 1.0, 5.0, 30.0), unit="ticks", tick_size=0.015625
    )
    pas = summary["by_liquidity"]["passive"]
    aggr = summary["by_liquidity"]["aggressive"]
    assert pas["spread_capture_vw"] == pytest.approx(0.5, abs=1e-6)
    assert aggr["effective_cost_vw"] == pytest.approx(0.5, abs=1e-6)
    pas_30 = next(x for x in pas["markout_curve"] if x["label"] == "30s")
    aggr_30 = next(x for x in aggr["markout_curve"] if x["label"] == "30s")
    # Passive fill loses net ~1.0 tick (0.5 capture - 1.5 adverse selection)
    assert pas_30["adverse_selection_vw"] == pytest.approx(1.5, abs=0.15)
    assert pas_30["fill_markout_vw"] == pytest.approx(-1.0, abs=0.15)
    assert pas_30["fill_markout_nw_t"] < -5.0
    # Aggressive fill gets +0.4 tick favorable impact -> realized cost ~0.1 tick
    assert aggr_30["mid_markout_vw"] == pytest.approx(0.4, abs=0.15)


def test_alpha_survival_verdicts_and_breakevens() -> None:
    """Alpha survival distinguishes SURVIVES, MARGINAL, and FAILS_EXECUTION accurately."""
    strong = mt.evaluate_alpha_survival(
        gross_alpha=6.0,
        unit="bps",
        aggressive_cost=1.5,
        passive_spread_capture=0.5,
        passive_adverse_selection=0.6,
        passive_fill_prob=0.6,
        passive_share=0.0,
        stress_mult=1.5,
    )
    assert strong["verdict"] == "SURVIVES"
    assert strong["base"]["blended_net"] == pytest.approx(4.5)
    assert strong["stress"]["blended_net"] == pytest.approx(3.75)

    dead = mt.evaluate_alpha_survival(
        gross_alpha=1.0,
        unit="bps",
        aggressive_cost=1.5,
        passive_spread_capture=0.5,
        passive_adverse_selection=2.0,
        passive_fill_prob=0.5,
        passive_share=1.0,
    )
    assert dead["verdict"] == "FAILS_EXECUTION"
    assert dead["base"]["blended_net"] < 0

    marginal = mt.evaluate_alpha_survival(
        gross_alpha=2.0,
        unit="bps",
        aggressive_cost=1.6,
        passive_share=0.0,
        stress_mult=1.5,
    )
    assert marginal["verdict"] == "MARGINAL"


# ------------------------------------------------------------------ implementation shortfall


def test_shortfall_exact_perold_and_kissell_reconciliation() -> None:
    """Components must sum to exact paper-vs-real Total IS to machine precision."""
    # Buy 1000 target, decision=100.00, arrival=100.10 (+10 bps delay on filled),
    # filled 800 at avg=100.25 (+15 bps exec on filled), end=100.50 (+50 bps opp on unfilled),
    # post_trade=100.20, fees = $40 (0.04 per target unit = 4 bps)
    res = sf.decompose_single_order(
        side=1,
        target_qty=1000.0,
        decision_px=100.0,
        arrival_px=100.10,
        end_px=100.50,
        filled_qty=800.0,
        avg_fill_px=100.25,
        total_fees=40.0,
        unit="bps",
        post_trade_px=100.20,
        interval_vwap_px=100.22,
    )
    assert res["fill_rate"] == pytest.approx(0.8)
    assert res["delay_cost"] == pytest.approx(0.8 * 10.0)
    assert res["execution_cost"] == pytest.approx(0.8 * 15.0)
    assert res["opportunity_cost"] == pytest.approx(0.2 * 50.0)
    assert res["explicit_fee_cost"] == pytest.approx(4.0)
    assert res["total_is"] == pytest.approx(8.0 + 12.0 + 10.0 + 4.0)
    assert abs(res["reconciliation_error"]) < 1e-12
    assert res["permanent_impact"] + res["temporary_impact"] == pytest.approx(res["execution_cost"])
    assert res["vwap_slippage_filled"] == pytest.approx(3.0)


def test_shortfall_batch_parent_and_child_reconciles() -> None:
    """Batch parent + child IS decomposition reconciles spread + drift == execution_cost."""
    parents, children = sim.sim_parent_orders(
        n_orders=30, delay_bps=4.0, exec_bps=3.0, unfilled_share=0.25, opp_drift_bps=12.0, seed=3
    )
    per_order, summary = sf.decompose_orders(parents, children, unit="bps")
    assert summary["max_reconciliation_error"] < 1e-9
    assert np.allclose(
        per_order["spread_cost"] + per_order["intraday_drift_cost"],
        per_order["execution_cost"],
        atol=1e-9,
    )
    assert np.allclose(
        per_order["permanent_impact"] + per_order["temporary_impact"],
        per_order["execution_cost"],
        atol=1e-9,
    )
    assert summary["qty_weighted"]["fill_rate"] == pytest.approx(0.75, abs=1e-4)
    assert summary["qty_weighted"]["delay_cost"] > 2.0
    assert summary["qty_weighted"]["opportunity_cost"] > 2.0


# ------------------------------------------------------------------ queue-position simulator


def test_fifo_queue_ordering_and_cancel_models() -> None:
    """Conservative <= proportional <= optimistic fill quantity under FIFO depth cancellation."""
    quotes = pd.DataFrame(
        {
            "ts": [
                "2025-01-07T14:00:00Z",
                "2025-01-07T14:00:01Z",  # depth drops from 100 to 60 (40 cancelled)
                "2025-01-07T14:00:03Z",
                "2025-01-07T14:00:40Z",
            ],
            "bid_px": [100.0, 100.0, 100.0, 100.0],
            "bid_sz": [100.0, 60.0, 60.0, 60.0],
            "ask_px": [100.1, 100.1, 100.1, 100.1],
            "ask_sz": [100.0, 100.0, 100.0, 100.0],
        }
    )
    # Trade of 65 at 100.0 at t=2s:
    # - conservative: q_ahead stays min(100, 60)=60 -> fills 5 of 10
    # - proportional: q_ahead was 100, drop=40, frac=1.0 -> q_ahead=60 -> fills 5 of 10
    # Add a second depth increase first so proportional != conservative!
    quotes2 = pd.DataFrame(
        {
            "ts": [
                "2025-01-07T14:00:00Z",
                "2025-01-07T14:00:00.500Z",  # 100 more joins behind us -> depth=200
                "2025-01-07T14:00:01Z",  # 80 cancels -> depth=120
                "2025-01-07T14:00:40Z",
            ],
            "bid_px": [100.0, 100.0, 100.0, 100.0],
            "bid_sz": [100.0, 200.0, 120.0, 120.0],
            "ask_px": [100.1, 100.1, 100.1, 100.1],
            "ask_sz": [100.0, 100.0, 100.0, 100.0],
        }
    )
    trades = pd.DataFrame(
        {
            "ts": ["2025-01-07T14:00:02Z"],
            "trade_px": [100.0],
            "trade_sz": [70.0],
        }
    )
    orders = pd.DataFrame(
        {
            "order_id": ["O1"],
            "decision_ts": ["2025-01-07T14:00:00.010Z"],
            "side": [1],
            "qty": [20.0],
            "limit_px": [100.0],
            "latency_ms": [0.0],
            "ttl_s": [5.0],
        }
    )
    # After 80 cancels from depth 200 with q_ahead=100:
    # - conservative: q_ahead = min(100, 120) = 100 -> trade 70 fills 0
    # - proportional: q_ahead = 100 - 80*(100/200) = 60 -> trade 70 fills 10
    # - optimistic:   q_ahead = 100 - 80 = 20 -> trade 70 fills 20
    df_c, _ = qs.simulate_orders(
        orders, quotes2, trades, cancel_model="conservative", markout_horizon_s=10.0
    )
    df_p, _ = qs.simulate_orders(
        orders, quotes2, trades, cancel_model="proportional", markout_horizon_s=10.0
    )
    df_o, _ = qs.simulate_orders(
        orders, quotes2, trades, cancel_model="optimistic", markout_horizon_s=10.0
    )
    assert df_c["passive_filled_qty"].iloc[0] == pytest.approx(0.0)
    assert df_p["passive_filled_qty"].iloc[0] == pytest.approx(10.0)
    assert df_o["passive_filled_qty"].iloc[0] == pytest.approx(20.0)
    assert len(quotes) == 4


def test_prorata_allocates_proportionally_without_clearing_queue() -> None:
    """Pro-rata engine gives partial fill proportional to our resting size share."""
    quotes = pd.DataFrame(
        {
            "ts": ["2025-01-07T14:00:00Z", "2025-01-07T14:00:30Z"],
            "bid_px": [100.0, 100.0],
            "bid_sz": [90.0, 90.0],
            "ask_px": [100.1, 100.1],
            "ask_sz": [90.0, 90.0],
        }
    )
    trades = pd.DataFrame({"ts": ["2025-01-07T14:00:01Z"], "trade_px": [100.0], "trade_sz": [50.0]})
    orders = pd.DataFrame(
        {
            "order_id": ["PR1"],
            "decision_ts": ["2025-01-07T14:00:00.010Z"],
            "side": [1],
            "qty": [10.0],
            "limit_px": [100.0],
            "latency_ms": [0.0],
            "ttl_s": [5.0],
        }
    )
    # Total depth = 90 + 10 = 100 -> our share = 10% -> trade of 50 fills 5.0
    df, _ = qs.simulate_orders(orders, quotes, trades, matching="prorata", markout_horizon_s=10.0)
    assert df["passive_filled_qty"].iloc[0] == pytest.approx(5.0)


def test_queue_sim_detects_winners_curse_on_simulated_lob() -> None:
    """In toxic/favorable LOB, filled orders have negative markout and missed orders positive."""
    orders, quotes, trades = sim.sim_lob_queue_study(
        n_orders=60, tick_size=0.015625, toxic_prob=0.5, seed=4
    )
    _, summary = qs.simulate_orders(
        orders,
        quotes,
        trades,
        matching="fifo",
        fallback="cancel",
        markout_horizon_s=30.0,
        unit="ticks",
        tick_size=0.015625,
    )
    assert summary["filled_decision_markout"] == pytest.approx(-2.0, abs=1e-6)
    assert summary["missed_decision_markout"] == pytest.approx(2.0, abs=1e-6)
    assert summary["adverse_selection_gap"] == pytest.approx(4.0, abs=1e-6)
    # Aggressive crossing pays 0.5 tick spread, beating passive winner's curse
    assert summary["immediate_aggressive_cost"] < summary["passive_strategy_cost"]


# ------------------------------------------------------------------ optimal scheduling


def test_almgren_chriss_satisfies_discrete_euler_lagrange_and_limits() -> None:
    """Discrete Almgren-Chriss must reduce to TWAP at lambda=0 and satisfy Euler-Lagrange."""
    x_tot, n_steps, horizon = 10_000.0, 10, 1.0
    sigma, gamma, eta = 0.02, 2e-7, 1e-6
    tau = horizon / n_steps
    eta_tilde = eta - 0.5 * gamma * tau

    twap = sc.twap_schedule(
        x_tot, n_steps, horizon, sigma=sigma, gamma=gamma, eta=eta, risk_aversion=0.0
    )
    ac0 = sc.almgren_chriss_schedule(
        x_tot, n_steps, horizon, sigma=sigma, gamma=gamma, eta=eta, risk_aversion=0.0
    )
    assert np.allclose(ac0["slices"], twap["slices"], atol=1e-9)

    lam = 5e-3
    ac = sc.almgren_chriss_schedule(
        x_tot, n_steps, horizon, sigma=sigma, gamma=gamma, eta=eta, risk_aversion=lam
    )
    inv = np.array(ac["inventory"], dtype=float)
    assert sum(ac["slices"]) == pytest.approx(x_tot)
    # Front-loading: slice sizes strictly decrease over time when lambda > 0
    assert all(ac["slices"][i] > ac["slices"][i + 1] for i in range(n_steps - 1))

    # Exact discrete Euler-Lagrange optimality condition at every interior step j=1..N-1:
    # (eta_tilde / tau) * (x_{j-1} - 2*x_j + x_{j+1}) == lam * sigma^2 * tau * x_j
    for j in range(1, n_steps):
        lhs = (eta_tilde / tau) * (inv[j - 1] - 2.0 * inv[j] + inv[j + 1])
        rhs = lam * (sigma**2) * tau * inv[j]
        assert lhs == pytest.approx(rhs, rel=1e-9)

    # AC strictly beats TWAP on the mean-variance objective at lam > 0
    twap_lam = sc.twap_schedule(
        x_tot, n_steps, horizon, sigma=sigma, gamma=gamma, eta=eta, risk_aversion=lam
    )
    assert ac["objective"] < twap_lam["objective"]


def test_efficient_frontier_is_monotone_and_compare_works() -> None:
    """Increasing risk aversion trades higher expected cost for lower variance monotonically."""
    prof = sim.sim_volume_profile(n_steps=12, total_volume=50_000.0)
    vols = prof["expected_volume"].to_numpy()

    pts = sc.efficient_frontier(
        total_qty=5000.0,
        n_steps=12,
        horizon=1.0,
        sigma=0.03,
        gamma=1e-7,
        eta=2e-6,
        lambdas=(0.0, 1e-4, 1e-3, 1e-2, 1e-1),
    )
    costs = [p["expected_cost_total"] for p in pts]
    variances = [p["variance_total"] for p in pts]
    assert all(costs[i] <= costs[i + 1] + 1e-12 for i in range(len(costs) - 1))
    assert all(variances[i] >= variances[i + 1] - 1e-12 for i in range(len(variances) - 1))

    cmp_res = sc.compare_schedules(
        total_qty=5000.0,
        horizon=1.0,
        sigma=0.03,
        gamma=1e-7,
        eta=2e-6,
        risk_aversion=1e-3,
        volume_profile=vols,
        pov_rate=0.15,
    )
    assert cmp_res["best_complete_by_objective"] == "almgren_chriss"
    assert cmp_res["schedules"]["pov"]["completion_rate"] == pytest.approx(1.0)
    assert cmp_res["schedules"]["vwap"]["max_participation"] == pytest.approx(0.10, abs=1e-3)


def test_positive_alpha_drift_front_loads_even_at_zero_risk_aversion() -> None:
    """Urgent alpha drift causes Almgren-Chriss to front-load even when lambda == 0."""
    ac_drift = sc.almgren_chriss_schedule(
        total_qty=1000.0,
        n_steps=10,
        horizon=1.0,
        sigma=0.02,
        gamma=0.0,
        eta=1e-5,
        risk_aversion=0.0,
        alpha_drift=0.05,
        alpha_halflife=0.3,
    )
    assert ac_drift["slices"][0] > ac_drift["slices"][-1]
    twap = sc.twap_schedule(
        total_qty=1000.0,
        n_steps=10,
        horizon=1.0,
        sigma=0.02,
        gamma=0.0,
        eta=1e-5,
        risk_aversion=0.0,
        alpha_drift=0.05,
        alpha_halflife=0.3,
    )
    assert ac_drift["expected_cost_total"] < twap["expected_cost_total"]


# ------------------------------------------------------------------ CLI smoke tests


def test_all_clis_smoke(tmp_path: Path) -> None:
    """Run every script CLI end-to-end on simulated files and check outputs."""
    assert sim.main(["fills", "--out-dir", str(tmp_path / "f"), "--n", "40", "--seed", "10"]) == 0
    assert (
        mt.main(
            [
                "report",
                "--fills",
                str(tmp_path / "f" / "fills.csv"),
                "--quotes",
                str(tmp_path / "f" / "quotes.csv"),
                "--unit",
                "ticks",
                "--tick-size",
                "0.015625",
                "--gross-alpha",
                "1.2",
                "--out",
                str(tmp_path / "rep"),
            ]
        )
        == 0
    )
    assert (tmp_path / "rep" / "report.md").exists()
    rep_json = json.loads((tmp_path / "rep" / "results.json").read_text(encoding="utf-8"))
    assert rep_json["audit"]["ok"] is True

    assert (
        sim.main(["parent-orders", "--out-dir", str(tmp_path / "p"), "--n", "15", "--seed", "11"])
        == 0
    )
    assert (
        sf.main(
            [
                "--orders",
                str(tmp_path / "p" / "parent_orders.csv"),
                "--fills",
                str(tmp_path / "p" / "child_fills.csv"),
                "--out",
                str(tmp_path / "is.json"),
            ]
        )
        == 0
    )
    assert json.loads((tmp_path / "is.json").read_text(encoding="utf-8"))["n_orders"] == 15

    assert sim.main(["lob", "--out-dir", str(tmp_path / "l"), "--n", "20", "--seed", "12"]) == 0
    assert (
        qs.main(
            [
                "--orders",
                str(tmp_path / "l" / "orders.csv"),
                "--quotes",
                str(tmp_path / "l" / "quotes.csv"),
                "--trades",
                str(tmp_path / "l" / "trades.csv"),
                "--unit",
                "ticks",
                "--tick-size",
                "0.015625",
                "--out",
                str(tmp_path / "qsim.json"),
            ]
        )
        == 0
    )
    assert json.loads((tmp_path / "qsim.json").read_text(encoding="utf-8"))["n_orders"] == 20

    assert sim.main(["profile", "--out-dir", str(tmp_path / "prof"), "--n", "10"]) == 0
    assert (
        sc.main(
            [
                "compare",
                "--qty",
                "1000",
                "--horizon",
                "1.0",
                "--sigma",
                "0.02",
                "--eta",
                "1e-5",
                "--risk-aversion",
                "1e-3",
                "--profile",
                str(tmp_path / "prof" / "volume_profile.csv"),
                "--out",
                str(tmp_path / "sched.json"),
            ]
        )
        == 0
    )
    assert (
        json.loads((tmp_path / "sched.json").read_text(encoding="utf-8"))[
            "best_complete_by_objective"
        ]
        == "almgren_chriss"
    )


def test_skill_frontmatter_and_help_flags(tmp_path: Path) -> None:
    """Verify SKILL.md constraints, script --help flags, and deterministic eval file generator."""
    skill_dir = Path(__file__).resolve().parents[1]
    skill_text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    assert len(skill_text.splitlines()) < 500
    frontmatter = skill_text.split("---", 2)[1]
    assert "name: execution-research" in frontmatter
    desc_lines = [
        line.strip()
        for line in frontmatter.splitlines()
        if line.startswith("  ") and not line.strip().startswith("version:")
    ]
    desc = " ".join(desc_lines)
    assert len(desc) <= 1024, f"SKILL.md description is {len(desc)} chars (> 1024)"

    for mod in (mt, sf, qs, sc, sim):
        with pytest.raises(SystemExit) as exc:
            mod.main(["--help"])
        assert exc.value.code == 0

    mf_spec = importlib.util.spec_from_file_location(
        "exr_make_files", skill_dir / "evals" / "make_files.py"
    )
    assert mf_spec is not None
    assert mf_spec.loader is not None
    mf = importlib.util.module_from_spec(mf_spec)
    mf_spec.loader.exec_module(mf)
    assert mf.main(out_root=tmp_path) == 0
    assert (tmp_path / "toxic-passive-markouts" / "files" / "fills.csv").exists()
    assert (tmp_path / "shortfall-and-schedule" / "files" / "parent_orders.csv").exists()
    assert (tmp_path / "dirty-execution-audit" / "files" / "lob_orders.csv").exists()


def test_bp_yield_unit_and_cross_fallback() -> None:
    """Verify bp_yield DV01 scaling and passive-then-cross fallback mechanics."""
    res = sf.decompose_single_order(
        side=1,
        target_qty=100.0,
        decision_px=100.0,
        arrival_px=100.08,
        end_px=100.16,
        filled_qty=100.0,
        avg_fill_px=100.16,
        total_fees=0.0,
        unit="bp_yield",
        dv01_per_price_unit=0.08,
    )
    assert res["delay_cost"] == pytest.approx(1.0)
    assert res["execution_cost"] == pytest.approx(1.0)
    assert res["total_is"] == pytest.approx(2.0)

    orders, quotes, trades = sim.sim_lob_queue_study(
        n_orders=20, tick_size=0.015625, toxic_prob=0.5, seed=7
    )
    out_df, summary = qs.simulate_orders(
        orders,
        quotes,
        trades,
        matching="fifo",
        fallback="cross",
        markout_horizon_s=30.0,
        unit="ticks",
        tick_size=0.015625,
    )
    assert summary["unfilled_qty_share"] == pytest.approx(0.0)
    assert (out_df["passive_filled_qty"] + out_df["fallback_filled_qty"]).sum() == pytest.approx(
        out_df["qty"].sum()
    )
