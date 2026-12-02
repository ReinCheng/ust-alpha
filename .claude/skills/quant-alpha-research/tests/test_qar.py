"""Known-answer tests for the quant-alpha-research toolkit (simulated data only)."""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parents[1] / "scripts"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    assert spec
    assert spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


qar = _load("qar")
sim = _load("simulate")


# ---------------------------------------------------------------- data validation


def test_validate_finds_every_injected_problem():
    df, injected = sim.dirty(seed=1)
    rep = qar.validate(df)
    found = {i["check"]: i["count"] for i in rep["issues"]}
    for check in injected:
        assert check in found, check
    assert found["duplicate_keys"] == 7
    assert found["point_in_time_violation"] == 11
    assert not rep["ok"]


def test_validate_clean_panel_is_ok():
    rep = qar.validate(sim.panel(n_assets=30, n_dates=200, seed=2))
    assert rep["ok"], rep["issues"]


# ---------------------------------------------------------------- causality


def test_causality_catches_centered_window_and_shift():
    df = sim.ts(n=400, seed=3)

    def leaky(x: pd.DataFrame) -> pd.Series:
        return x["signal"].rolling(5, center=True).mean()

    def leaky_shift(x: pd.DataFrame) -> pd.Series:
        return x["fwd_ret"].shift(-1)

    def causal(x: pd.DataFrame) -> pd.Series:
        return x["signal"].rolling(20).mean() - x["signal"].ewm(span=10).mean()

    assert not qar.causality_check(leaky, df)["causal"]
    assert not qar.causality_check(leaky_shift, df)["causal"]
    assert qar.causality_check(causal, df)["causal"]


# ---------------------------------------------------------------- statistics


def test_true_panel_signal_is_detected_and_noise_is_not():
    d = sim.panel(n_assets=150, n_dates=800, ic=0.04, seed=4)
    st = qar.window_stats(d, "panel", 1, 252, cost_bps=0.0)
    assert st["ic"]["nw_t"] > 3
    assert st["gross"]["mean"] > 0
    assert st["monotonicity"] > 0.8
    d0 = sim.panel(n_assets=150, n_dates=800, ic=0.0, seed=5)
    st0 = qar.window_stats(d0, "panel", 1, 252, cost_bps=0.0)
    assert abs(st0["ic"]["nw_t"]) < 3


def test_ts_predictive_regression_recovers_sign():
    d = sim.ts(n=4000, rho=0.08, seed=6)
    st = qar.window_stats(d, "ts", 1, 252, cost_bps=0.0)
    assert st["predictive_regression"]["beta"] > 0
    assert st["predictive_regression"]["nw_t"] > 2.5


def test_nw_t_is_smaller_than_naive_t_for_overlapping_returns():
    rng = np.random.default_rng(7)
    e = rng.standard_normal(3000)
    x = np.convolve(e, np.ones(10), mode="valid") / 10 + 0.02  # 10-period overlap
    naive = x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))
    assert abs(qar.nw_t_mean(x, lags=9)) < abs(naive) / 2


def test_costs_and_breakeven_are_exact():
    sr = pd.DataFrame({"gross": [0.001, 0.001], "turnover": [1.0, 1.0]})
    net = qar.apply_costs(sr, cost_bps=4)
    assert net["net"].tolist() == pytest.approx([0.0006, 0.0006])
    d = sim.panel(n_assets=60, n_dates=400, ic=0.05, seed=8)
    st = qar.window_stats(d, "panel", 1, 252, cost_bps=0.0)
    be = st["breakeven_cost_bps"]
    st2 = qar.window_stats(d, "panel", 1, 252, cost_bps=be)
    assert abs(st2["net"]["mean"]) < 1e-12


# ---------------------------------------------------------------- Sharpe inference


def test_psr_and_dsr_behave():
    assert qar.psr(0.0, 1000, 0.0, 3.0, 0.0) == pytest.approx(0.5)
    rng = np.random.default_rng(9)
    r = rng.normal(0.05, 1, 1000)  # per-period SR about 0.05
    one = qar.dsr(r, 1)
    many = qar.dsr(r, 1000)
    assert one["dsr"] > many["dsr"]
    assert many["sr0"] > 0
    assert qar.expected_max_sr(1000, 1.0) == pytest.approx(3.25, abs=0.05)


def test_min_track_record_is_inf_for_nonpositive_sharpe():
    assert math.isinf(qar.min_track_record(0.0, 0.0, 3.0))
    assert qar.min_track_record(0.1, 0.0, 3.0) > qar.min_track_record(0.2, 0.0, 3.0)


def test_multiple_testing_adjustments():
    p = [0.01, 0.04, 0.03, 0.005]
    assert qar.adjust_pvalues(p, "bonferroni") == pytest.approx([0.04, 0.16, 0.12, 0.02])
    assert qar.adjust_pvalues(p, "holm") == pytest.approx([0.03, 0.06, 0.06, 0.02])
    assert qar.adjust_pvalues(p, "bh") == pytest.approx([0.02, 0.04, 0.04, 0.02])
    by = qar.adjust_pvalues(p, "by")
    assert all(b >= h for b, h in zip(by, qar.adjust_pvalues(p, "bh"), strict=True))
    h = qar.haircut_sharpe(1.5, 3.0, 100)
    assert 0 < h["haircut"] <= 1
    assert h["sr_annual_adj"] < 1.5


# ---------------------------------------------------------------- out-of-sample designs


def test_purged_kfold_has_no_label_overlap_and_respects_embargo():
    n, h = 500, 10
    t1 = np.minimum(np.arange(n) + h, n - 1)
    for train, test in qar.purged_kfold(t1, k=5, embargo=5):
        a, b, end = test[0], test[-1], t1[test].max()
        assert not np.any((train >= a) & (train <= b))
        assert not np.any((t1[train] >= a) & (train <= end))
        assert not np.any((train > end) & (train <= end + 5))


def test_walk_forward_is_strictly_forward():
    for tr, te in qar.walk_forward(1000, 300, 100, embargo=5):
        assert tr.max() + 5 < te.min()


def test_pbo_noise_vs_skill():
    # one noise sample's PBO varies a lot (5th-95th percentile about 0.23-0.84); its mean is 0.5
    grids = [sim.grid(t_len=800, n_cfg=40, seed=s).to_numpy() for s in range(8)]
    p_noise = np.mean([qar.pbo_cscv(g, n_blocks=10)["pbo"] for g in grids])
    assert 0.35 < p_noise < 0.7
    noise = sim.grid(t_len=800, n_cfg=40, seed=10).to_numpy()
    skill = noise.copy()
    skill[:, 0] += 0.004  # one configuration with a real edge
    assert qar.pbo_cscv(skill, n_blocks=10)["pbo"] < 0.1


# ---------------------------------------------------------------- robustness, holdout, pipeline


def test_permutation_and_bootstrap():
    d = sim.panel(n_assets=80, n_dates=300, ic=0.06, seed=11)
    assert qar.permutation_test(d, "panel", 1, n_perm=50)["p_value"] < 0.05
    ci = qar.block_bootstrap_ci(np.random.default_rng(0).normal(0.1, 1, 2000), np.mean)
    assert ci["lo"] < 0.1 < ci["hi"]


def test_neighbourhood_flags_a_lonely_peak():
    g = pd.DataFrame([(a, b) for a in range(5) for b in range(5)], columns=["L", "h"])
    g["sr"] = -0.1
    g.loc[(g["L"] == 2) & (g["h"] == 2), "sr"] = 2.0
    nb = qar.neighbourhood(g, ["L", "h"], "sr", {"L": 2, "h": 2})
    assert nb["neighbour_share_positive"] == 0.0


def test_holdout_ledger_allows_one_run(tmp_path: Path):
    qar.holdout_ledger(tmp_path / "ledger.json", {"rule": "x"})
    with pytest.raises(RuntimeError):
        qar.holdout_ledger(tmp_path / "ledger.json", {"rule": "x"})


def test_pipeline_rejects_decayed_signal_and_writes_report(tmp_path: Path):
    d = sim.panel(n_assets=120, n_dates=1200, ic=0.04, decay_after="2018-06-30", seed=12)
    res = qar.pipeline(d, "panel", "2018-06-30", "2019-12-31", 1, 252, cost_bps=2.0,
                       n_trials=10, out=tmp_path, n_perm=30)  # fmt: skip
    assert res["windows"]["development"]["ic"]["nw_t"] > 3
    assert res["decision"]["verdict"] in ("REJECT", "WATCH")
    rep = (tmp_path / "report.md").read_text()
    assert "Verdict" in rep
    assert json.loads((tmp_path / "results.json").read_text())["decision"]["verdict"]


def test_pipeline_blocks_dirty_data(tmp_path: Path):
    df, _ = sim.dirty(seed=13)
    res = qar.pipeline(df, "panel", "2015-06-30", None, 1, 252, 1.0, 1, tmp_path, n_perm=10)
    assert res["decision"]["verdict"] == "FIX_DATA"


def test_pipeline_holdout_runs_once(tmp_path: Path):
    d = sim.panel(n_assets=80, n_dates=900, ic=0.05, seed=14)
    kw = {"n_perm": 10}
    qar.pipeline(d, "panel", "2016-12-31", "2017-12-31", 1, 252, 1.0, 1, tmp_path,
                 holdout_run=True, **kw)  # fmt: skip
    with pytest.raises(RuntimeError):
        qar.pipeline(d, "panel", "2016-12-31", "2017-12-31", 1, 252, 1.0, 1, tmp_path,
                     holdout_run=True, **kw)  # fmt: skip


def test_cli_smoke(tmp_path: Path):
    d = sim.ts(n=800, seed=15)
    f = tmp_path / "ts.csv"
    d.to_csv(f, index=False)
    rc = qar.main(["pipeline", str(f), "--mode", "ts", "--dev-end", "2013-12-31", "--val-end",
                   "2014-06-30", "--cost-bps", "1", "--n-trials", "3", "--n-perm", "10",
                   "--out", str(tmp_path / "o")])  # fmt: skip
    assert rc == 0
    assert (tmp_path / "o" / "report.md").exists()


def test_too_good_result_is_suspicious_until_features_are_shown_causal(tmp_path: Path):
    d = sim.ts(n=1500, seed=16)
    d["signal"] = d["fwd_ret"] + 0.001 * np.random.default_rng(0).standard_normal(len(d))
    res = qar.pipeline(d, "ts", "2015-12-31", "2016-12-31", 1, 252, 1.0, 1, tmp_path, n_perm=10)
    assert res["decision"]["verdict"] == "SUSPICIOUS"
    res2 = qar.pipeline(d, "ts", "2015-12-31", "2016-12-31", 1, 252, 1.0, 1, tmp_path / "b",
                        n_perm=10, features_causal=True)  # fmt: skip
    assert res2["decision"]["verdict"] != "SUSPICIOUS"
