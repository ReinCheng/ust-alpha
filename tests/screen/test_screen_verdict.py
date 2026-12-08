import json
import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from ustalpha.decisions import validate_trial
from ustalpha.screen.verdict import (
    booked_on_exit,
    l0_verdict,
    newey_west_t,
    sleeve_admission,
    trial_rows,
)
from ustalpha.screen.windows import WINDOWS, HoldoutSealedError, window

EMPTY = pd.Series(dtype=float)


def _daily(sample: str, net: np.ndarray | None = None, seed: int = 0) -> pd.DataFrame:
    w = window(sample)
    days = pd.Index([d.date() for d in pd.bdate_range(w.start, w.end)], name="session_date")
    rng = np.random.default_rng(seed)
    v = rng.normal(0.0, 1.0, len(days)) if net is None else net
    return pd.DataFrame(
        {
            "gross_bp": v + 0.01,
            "cost_bp": 0.01,
            "net_bp": v,
            "turnover_units": 0.0,
            "roll_units": 0.0,
            "active": v != 0,
        },
        index=days,
    )


def _trades(daily: pd.DataFrame, every: int = 5) -> pd.DataFrame:
    days = list(daily.index)
    rows = []
    for i in range(0, len(days) - every, every):
        chunk = daily.iloc[i + 1 : i + every + 1]
        rows.append(
            {
                "entry": days[i],
                "exit": days[i + every],
                "direction": 1 if (i // every) % 2 == 0 else -1,
                "gross_bp": chunk["gross_bp"].sum(),
                "cost_bp": 0.02,
                "net_bp": chunk["net_bp"].sum(),
                "rt_bp": 0.02,
            }
        )
    return pd.DataFrame(rows)


def test_newey_west_t_known_answers():
    x = np.array([1.0, -1.0] * 10)  # mean 0
    assert newey_west_t(x, lag=1) == 0.0
    y = np.arange(1.0, 21.0)
    e = y - y.mean()
    s0 = e @ e / 20
    s1 = e[1:] @ e[:-1] / 20
    expected = y.mean() / math.sqrt((s0 + 2 * 0.5 * s1) / 20)
    assert newey_west_t(y, lag=1) == pytest.approx(expected)
    z = np.random.default_rng(3).normal(0.5, 1.0, 500)
    assert newey_west_t(z, lag=0) == pytest.approx(z.mean() / (z.std(ddof=0) / math.sqrt(500)))
    assert math.isnan(newey_west_t(np.ones(5)))


def test_subperiods_and_gates_on_a_known_series():
    d = _daily("development")
    days = pd.Index(d.index)
    mean = np.where(days < date(2013, 1, 1), 0.5, np.where(days < date(2016, 1, 1), -0.5, 0.5))
    d = d.assign(net_bp=mean, gross_bp=mean + 0.01)
    v = l0_verdict(d, _trades(d), "TEST-1/H1/x", "desk-v1", eom1_book=EMPTY)
    assert [p.name for p in v.subperiods] == ["2010-12", "2013-15", "2016-18"]
    assert [p.mean_daily_net_bp for p in v.subperiods] == pytest.approx([0.5, -0.5, 0.5])
    assert v.subperiods[0].start == date(2010, 6, 7)
    assert v.gates["sign_right_2_of_3"]
    assert v.gates["positive_2016_18"]
    assert v.by_year[0].name == "2010"


def test_noise_fails_and_strong_signal_passes():
    noise = _daily("development", seed=1)
    v = l0_verdict(noise, _trades(noise), "TEST-1/H1/noise", "desk-v1", eom1_book=EMPTY)
    assert v.passed is False
    strong = _daily("development", net=np.random.default_rng(2).normal(0.3, 1.0, len(noise)))
    v = l0_verdict(strong, _trades(strong), "TEST-1/H1/strong", "desk-v1", eom1_book=EMPTY)
    assert v.nw_t_net > 2
    trades = _trades(strong)
    dev_years = WINDOWS["development"].years
    n_eff = len(trades) / dev_years * 4.0
    assert v.n_val_trades_expected == pytest.approx(n_eff)
    assert v.mde_per_trade_bp == pytest.approx(
        2.0 * trades["net_bp"].std(ddof=1) / math.sqrt(n_eff)
    )
    assert v.gates["mde_per_trade_le_dev_mean_per_trade"] == (
        v.mde_per_trade_bp <= v.net_per_trade_bp
    )
    # the daily MDE is reported, not deciding
    assert v.mde_bp == pytest.approx(
        2.8016 * v.sd_daily_net_bp / math.sqrt(v.n_val_sessions_expected), rel=1e-3
    )
    assert v.n_val_sessions_expected == pytest.approx(len(strong) / dev_years * 4.0)
    assert set(v.info_gates) == {"mde_daily_le_dev_mean_daily"}
    assert "mde_daily_le_dev_mean_daily" not in v.gates
    assert v.passed is True
    assert v.gross_over_round_trip == pytest.approx(v.gross_per_trade_bp / 0.02)


def test_validation_verdict_has_no_gates():
    d = _daily("validation")
    v = l0_verdict(d, _trades(d), "TEST-1/H1/x", "desk-v1", sample="validation", eom1_book=EMPTY)
    assert v.passed is None
    assert v.gates == {}
    assert [p.name for p in v.subperiods] == ["2019", "2020", "2021", "2022"]


def test_rows_outside_the_window_or_in_the_holdout_raise():
    d = _daily("development")
    with pytest.raises(ValueError, match="outside"):
        l0_verdict(d, _trades(d), "TEST-1/H1/x", "desk-v1", sample="validation", eom1_book=EMPTY)
    late = d.set_axis(pd.Index([date(2023, 1, 2), *list(d.index)[1:]]))
    with pytest.raises(HoldoutSealedError):
        l0_verdict(late.sort_index(), _trades(d), "TEST-1/H1/x", "desk-v1", eom1_book=EMPTY)


def test_top5_share_long_short_and_booking():
    d = _daily("development", seed=4)
    t = _trades(d)
    v = l0_verdict(d, t, "TEST-1/H1/x", "desk-v1", eom1_book=EMPTY)
    assert v.long.trades + v.short.trades == len(t)
    total = d["net_bp"].sum()
    if total > 0:
        assert v.top5_trade_share == pytest.approx(t["net_bp"].nlargest(5).sum() / total)
    booked = booked_on_exit(t, pd.Index(d.index))
    assert booked.sum() == pytest.approx(t["net_bp"].sum())
    assert booked.loc[t["exit"].iloc[0]] == pytest.approx(t["net_bp"].iloc[0])


def test_admission_checks_and_flag():
    rng = np.random.default_rng(7)
    dev = _daily("development", net=rng.normal(0.1, 1.0, len(_daily("development"))))
    val = _daily("validation", net=rng.normal(0.1, 1.0, len(_daily("validation"))))
    adm = sleeve_admission(
        dev, _trades(dev), val, _trades(val), card_id="TEST-1/H1/x", eom1_mtm=None, eom1_book=EMPTY
    )
    checks = {c.name: c for c in adm.checks}
    assert checks["dev_mean_net_gt_0"].value == pytest.approx(dev["net_bp"].mean())
    assert checks["dev_nw_t_ge_1"].passed == (checks["dev_nw_t_ge_1"].value >= 1.0)
    assert not checks["corr_eom1_lt_0.3"].passed  # no EOM-1 series: NaN fails
    assert adm.book_candidate is False
    eom = pd.concat([dev["net_bp"], val["net_bp"]]).rename("eom")
    adm = sleeve_admission(
        dev, _trades(dev), val, _trades(val), card_id="TEST-1/H1/x", eom1_mtm=eom, eom1_book=EMPTY
    )
    assert {c.name: c for c in adm.checks}["corr_eom1_mtm"].value == pytest.approx(1.0)
    independent = pd.Series(rng.normal(0, 1, len(eom)), index=eom.index)
    adm = sleeve_admission(
        dev,
        _trades(dev),
        val,
        _trades(val),
        card_id="TEST-1/H1/x",
        eom1_mtm=independent,
        eom1_book=EMPTY,
    )
    c = {c.name: c for c in adm.checks}
    expected = all(c[k].passed for k in c if k not in {"corr_eom1_booked", "corr_eom1_mtm"})
    assert adm.book_candidate == expected


def test_trial_rows_match_the_ledger_format():
    d = _daily("development")
    v = l0_verdict(d, _trades(d), "TEST-1/H1/x", "desk-v1", eom1_book=EMPTY)
    rows = trial_rows(v, run_id="claude-r0-20261207", code="abc")
    keys = [
        "candidate_id",
        "run_id",
        "sample",
        "metric",
        "value",
        "unit",
        "n_obs",
        "cost_id",
        "code",
        "status",
        "note",
    ]
    assert all(list(r) == keys for r in rows)
    json.dumps(rows, allow_nan=False)
    assert all(validate_trial(r) == [] for r in rows)  # no undefined (null) values
    metrics = {r["metric"] for r in rows}
    assert {
        "daily_net_nw_t",
        "gross_over_round_trip",
        "rule_all_pass",
        "rule_mde_per_trade_le_dev_mean_per_trade",
        "info_mde_daily_le_dev_mean_daily",
        "validation_mde_bp_per_trade",
        "sub_2016-18_mean_net_bp",
    } <= metrics
    with pytest.raises(ValueError, match="candidate id"):
        trial_rows(
            l0_verdict(d, _trades(d), "TEST-1/H-1/x", "desk-v1", eom1_book=EMPTY),
            run_id="r",
            code="c",
        )
