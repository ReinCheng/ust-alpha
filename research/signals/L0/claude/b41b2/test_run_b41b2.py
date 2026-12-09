# ruff: noqa: D103
"""Known-answer tests for the L0 batch 41 screen B2 (SEMI-1, ZQZT-1)."""

import json
import math
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_b41b2 as m

HERE = Path(__file__).resolve().parent


# ---------------------------------------------------------------------------------------------
# Seal
# ---------------------------------------------------------------------------------------------


def test_seal_refuses_2025_partition() -> None:
    with pytest.raises(m.SealError):
        m.read_bars(HERE, 2025, "test")


def test_check_sealed_rejects_2025_day() -> None:
    m.check_sealed([m.eday(date(2024, 12, 31))])
    with pytest.raises(m.SealError):
        m.check_sealed([m.eday(date(2025, 1, 1))])


def test_seal_log_fails_closed() -> None:
    log = m.SealLog()
    log.note("a", [m.eday(date(2024, 12, 30))])
    assert log.overall() == date(2024, 12, 30)
    with pytest.raises(m.SealError):
        log.note("b", [m.eday(date(2025, 1, 2))])


def test_calendars_cut_at_seal() -> None:
    cal = m.load_calendars()
    assert max(cal.release_days) < m.SEAL
    assert max(cal.fomc_statements) < m.SEAL
    assert max(cal.auctions) < m.eday(m.SEAL)


def test_results_max_date_loaded_before_seal() -> None:
    res_path = HERE / "results.json"
    if not res_path.is_file():
        pytest.skip("results.json not written yet")
    res = json.loads(res_path.read_text())
    assert date.fromisoformat(res["seal"]["max_session_loaded"]) < date(2025, 1, 1)
    for v in res["seal"]["by_source"].values():
        assert date.fromisoformat(v) < date(2025, 1, 1)


def test_real_read_stops_before_seal() -> None:
    path = m.DATA_DIR / "norm" / "v1" / "ohlcv-1m" / "root=ZQ" / "year=2024"
    if not path.is_dir():
        pytest.skip("local data not present")
    log_before = dict(m.SEAL_LOG.max_day)
    bars = m.read_bars(path, 2024, "test-zq", days=[date(2024, 12, 31)])
    assert bars.empty or int(bars["day"].max()) < m.eday(m.SEAL)
    m.SEAL_LOG.max_day.clear()
    m.SEAL_LOG.max_day.update(log_before)


# ---------------------------------------------------------------------------------------------
# SEMI-1 features
# ---------------------------------------------------------------------------------------------


def test_parzen_known_values() -> None:
    np.testing.assert_allclose(m.parzen(np.array([0.0, 0.5, 1.0, 1.2])), [1.0, 0.25, 0.0, 0.0])


def test_drift_burst_t_null_is_standard() -> None:
    rng = np.random.default_rng(7)
    r = rng.normal(0.0, 1e-5, size=(4000, m.LOOK_S + m.PREAVG_K))
    y = np.cumsum(r, axis=1)
    rb = (y[:, m.PREAVG_K :] - y[:, : -m.PREAVG_K]) / m.PREAVG_K
    t = m.drift_burst_t(rb)
    assert abs(float(np.mean(t))) < 0.06
    assert 0.9 < float(np.std(t)) < 1.25


def test_drift_burst_t_detects_drift() -> None:
    rng = np.random.default_rng(3)
    r = rng.normal(0.0, 1e-5, size=m.LOOK_S + m.PREAVG_K)
    r[-300:] += 3e-6  # a late one-sided burst
    y = np.cumsum(r)
    rb = (y[m.PREAVG_K :] - y[: -m.PREAVG_K]) / m.PREAVG_K
    assert m.drift_burst_t(rb)[0] > 4.0
    assert m.drift_burst_t(-rb)[0] < -4.0


def test_drift_burst_t_flat_is_nan() -> None:
    assert math.isnan(m.drift_burst_t(np.zeros(m.LOOK_S))[0])


def test_rs_asym_known_answer() -> None:
    r = np.array([[0.2, -0.1, 0.0, 0.1]])
    up, dn = 0.04 + 0.01, 0.01
    assert m.rs_asym(r)[0] == pytest.approx((up - dn) / (up + dn))
    assert math.isnan(m.rs_asym(np.zeros((1, 3)))[0])


def test_grid_prices_and_volume() -> None:
    g0 = 1_000 * m.SEC_NS
    ts = np.array([g0 - 5 * m.SEC_NS, g0 + 2 * m.SEC_NS, g0 + 3 * m.SEC_NS], dtype=np.int64)
    close = np.array([100.0, 101.0, 102.0])
    vol = np.array([5, 1, 2], dtype=np.int64)
    p = m.grid_prices(ts, close, g0, 4)
    np.testing.assert_allclose(p, [100.0, 100.0, 101.0, 102.0])
    np.testing.assert_allclose(m.grid_volume(ts, vol, g0, 4), [0.0, 0.0, 1.0, 2.0])


def _session_grid(seed: int) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    price = 120.0 * np.exp(np.cumsum(rng.normal(0, 2e-5, m.GRID_LEN)))
    vol = rng.integers(0, 20, m.GRID_LEN).astype(float)
    return price, vol


def test_semi_features_no_lookahead() -> None:
    price, vol = _session_grid(11)
    base = m.semi_features(price, vol)
    j = 100
    cut = m.PRE_S + m.LOOK_S + 60 * j  # grid index of the second that starts at decision t
    p2, v2 = price.copy(), vol.copy()
    p2[cut:] *= 1.05
    v2[cut:] += 1000.0
    alt = m.semi_features(p2, v2)
    for k in base:
        np.testing.assert_array_equal(base[k][: j + 1], alt[k][: j + 1])
    assert not np.array_equal(base["t_db"][j + 1 :], alt["t_db"][j + 1 :])


def test_semi_volume_window_sum() -> None:
    price, _ = _session_grid(2)
    vol = np.ones(m.GRID_LEN)
    f = m.semi_features(price, vol)
    np.testing.assert_allclose(f["vol15"], m.LOOK_S)


def test_select_triggers_thresholds_and_no_overlap() -> None:
    n = m.N_DEC
    t = np.zeros(n)
    rs = np.zeros(n)
    vr = np.zeros(n)
    elig = np.ones(n, dtype=bool)
    for j in (10, 12, 25, 40):
        t[j], rs[j], vr[j] = 5.0, 0.6, 3.0
    rs[40] = 0.4  # fails RS
    assert m.select_triggers(t, rs, vr, elig).tolist() == [10, 25]
    elig[10] = False
    assert m.select_triggers(t, rs, vr, elig).tolist() == [12]


def test_decision_eligibility_spans() -> None:
    cal = m.Calendars(
        fomc_sched=frozenset(),
        fomc_unsched=frozenset(),
        minutes=frozenset(),
        auctions={0: (m.hms(13, 0),)},
        fomc_statements=(),
        release_days=(),
    )
    ok = m.decision_eligible(0, cal)
    sec = m.FIRST_DEC_SEC + 60 * np.arange(m.N_DEC)

    def at(h: int, mi: int) -> bool:
        return bool(ok[np.flatnonzero(sec == m.hms(h, mi))[0]])

    assert at(9, 0)
    assert at(9, 40)
    assert not at(9, 41)
    assert not at(10, 29)
    assert at(10, 30)
    assert at(12, 40)
    assert not at(12, 41)
    assert not at(13, 29)
    assert at(13, 30)


# ---------------------------------------------------------------------------------------------
# ZQZT-1 helpers
# ---------------------------------------------------------------------------------------------


def test_zq_contract_weighting() -> None:
    assert m.zq_contract(date(2018, 6, 13)) == (2018, 6, pytest.approx(30 / 17))
    assert m.zq_contract(date(2019, 1, 30)) == (2019, 2, 1.0)  # last seven days: next month
    assert m.zq_contract(date(2018, 12, 19)) == (2018, 12, pytest.approx(31 / 12))
    assert m.zq_contract(date(2022, 12, 28))[:2] == (2023, 1)


def test_next_meeting_on_or_after() -> None:
    st = (date(2024, 5, 1), date(2024, 6, 12), date(2024, 7, 31))
    assert m.next_meeting(date(2024, 6, 12), st) == date(2024, 6, 12)
    assert m.next_meeting(date(2024, 6, 13), st) == date(2024, 7, 31)
    assert m.next_meeting(date(2024, 8, 1), st) is None


def test_symbols_and_ticks() -> None:
    assert m.zq_symbol(2012, 1) == "ZQF2"
    assert m.zq_symbol(2019, 12) == "ZQZ9"
    assert m.zq_tick(2012, 3, date(2012, 3, 9)) == 0.0025
    assert m.zq_tick(2012, 4, date(2012, 3, 9)) == 0.005
    assert m.zt_tick(date(2019, 1, 11)) == 1 / 128
    assert m.zt_tick(date(2019, 1, 14)) == 1 / 256


def test_yield_change_sign() -> None:
    assert m.yield_change_bp(100.0, 100.0 * (1 - 1.9e-4), 1.9) == pytest.approx(1.0)


def test_trailing_beta_uses_prior_events_only() -> None:
    rng = np.random.default_rng(5)
    n = 60
    dzq = rng.normal(0, 1, n)
    dzt = 0.8 * dzq + rng.normal(0, 0.3, n)
    beta, e, thr = m.trailing_beta_resid(dzt, dzq)
    assert np.all(np.isnan(beta[: m.BETA_N]))
    w = np.arange(10, 34)
    assert beta[34] == pytest.approx(float(dzq[w] @ dzt[w]) / float(dzq[w] @ dzq[w]))
    assert e[34] == pytest.approx(dzt[34] - beta[34] * dzq[34])
    assert np.isnan(thr[2 * m.BETA_N - 1])
    assert np.isfinite(thr[2 * m.BETA_N])
    dzt2, dzq2 = dzt.copy(), dzq.copy()
    dzt2[40:] += 9.0
    dzq2[40:] -= 4.0
    b2, e2, t2 = m.trailing_beta_resid(dzt2, dzq2)
    np.testing.assert_array_equal(beta[:41], b2[:41])
    np.testing.assert_array_equal(e[:40], e2[:40])
    np.testing.assert_array_equal(thr[:41], t2[:41])


def test_trailing_beta_zero_dzq_undefined() -> None:
    dzq = np.zeros(30)
    dzt = np.ones(30)
    beta, e, _ = m.trailing_beta_resid(dzt, dzq)
    assert np.all(np.isnan(beta))
    assert np.all(np.isnan(e))


def test_zq_leg_cost_known_answer() -> None:
    # one unit of hedge = USD 3k of rate DV01 = 3000 / 41.67 contracts
    c = m.zq_leg_cost_bp(np.array([1.0]), np.array([0.005]))[0]
    contracts = 3000.0 / m.ZQ_DV01_USD
    assert c == pytest.approx(contracts * (0.005 * m.ZQ_USD_PER_POINT + 2.5) / 3000.0)
    assert m.zq_leg_cost_bp(np.array([-2.0]), np.array([0.005]))[0] == pytest.approx(2 * c)


# ---------------------------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------------------------


def test_holm_known_answer() -> None:
    adj = m.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert adj == {"a": pytest.approx(0.03), "c": pytest.approx(0.06), "b": pytest.approx(0.06)}


def test_floored_t_iid_floor() -> None:
    x = np.array([1.0, -1.0] * 50) + 0.1
    se_iid = float(np.std(x, ddof=1)) / math.sqrt(x.size)
    assert m.floored_t(x) <= 0.1 / se_iid + 1e-12


def test_daily_series_rejects_off_calendar() -> None:
    cal = np.array([1, 2, 3], dtype=np.int64)
    np.testing.assert_allclose(
        m.daily_series(np.array([2, 2]), np.array([1.0, 2.0]), cal), [0, 3, 0]
    )
    with pytest.raises(ValueError, match="calendar"):
        m.daily_series(np.array([5]), np.array([1.0]), cal)


def test_tick_stress_positive() -> None:
    s = m.tick_stress_bp("ZN", np.array([125.0]), m.TICK["ZN"])[0]
    assert s == pytest.approx(
        2 * ((1 / 64) / 125.0 * 1e4 / 6.3 + 1.25 / (125.0 * 1000.0 * 6.3 * 1e-4))
    )
