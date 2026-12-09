"""Known-answer tests of the L0 batch-41 screen A2 (``run_b41a2.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b41a2 -q``. Synthetic data, except the
seal checks (``results.json`` and one sealed read of the local ZT panel). The tests fix the
drift-burst formula (REPORT ruling 12), causality of every feature, the fill latency, the event
blocks, the next-meeting ZQ weighting and the trailing beta / median rule.
"""

import importlib.util
import json
import math
import sys
from datetime import date
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from ustalpha.eval.lookahead import assert_causal


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b41a2.py"
    spec = importlib.util.spec_from_file_location("l0b41a2_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()


def _bars(sec: list[int], cl: list[float], op: list[float] | None = None) -> object:
    return R.Bars(
        sec=np.asarray(sec, dtype=np.int64),
        op=np.asarray(op if op is not None else cl, dtype=float),
        cl=np.asarray(cl, dtype=float),
        vol=np.ones(len(sec)),
    )


# ------------------------------------------------------------------ drift-burst t (ruling 12)


def test_constant_drift_known_answer() -> None:
    """Constant drift: mu, HAC variance, T_db and RS_asym match the closed form."""
    win, lag = 900, R.HAC_LAG
    c = 1e-5
    px = 100.0 * np.exp(c * np.arange(1200))
    b = R.burst_features(px, np.ones(1200), np.array([1000]), start=0, lag=lag, win=win)
    mu = win * c
    sig2 = win * c**2 + 2 * sum(
        (1 - ell / (lag + 1)) * (win - ell) * c**2 for ell in range(1, lag + 1)
    )
    assert b.mu[0] == pytest.approx(mu, rel=1e-9)
    assert b.sigma2[0] == pytest.approx(sig2, rel=1e-9)
    assert b.tdb[0] == pytest.approx(mu / math.sqrt(sig2), rel=1e-9)
    assert b.rsa[0] == pytest.approx(1.0)
    assert b.v15[0] == pytest.approx(900.0)


def test_subsampled_variant_known_answer_and_causal() -> None:
    """Ruling 12b: constant drift gives T = sqrt(900 / k); the bar of second t is ignored."""
    c = 1e-5
    px = 100.0 * np.exp(c * np.arange(1500))
    b = R.subsampled_features(px, np.ones(1500), np.array([1400]), start=0, k=300)
    assert b.tdb[0] == pytest.approx(math.sqrt(3.0), rel=1e-9)
    assert b.rsa[0] == pytest.approx(1.0)
    px2 = px.copy()
    px2[1400:] *= 1.05
    b2 = R.subsampled_features(px2, np.ones(1500), np.array([1400]), start=0, k=300)
    assert b2.tdb[0] == b.tdb[0]


def test_flat_kernel_without_hac_is_sum_over_root_sum_squares() -> None:
    """With L = 0, T_db is the sum of returns over the root of their sum of squares."""
    rng = np.random.default_rng(1)
    r = rng.normal(0, 1e-4, 1200)
    px = 100.0 * np.exp(np.cumsum(r))
    b = R.burst_features(px, np.zeros(1200), np.array([1100]), start=0, lag=0, win=900)
    w = np.diff(np.log(px))[1100 - 900 - 1 : 1100 - 1]  # returns of seconds 200..1099
    assert b.tdb[0] == pytest.approx(w.sum() / math.sqrt((w * w).sum()), rel=1e-9)
    rp, rm = (w[w > 0] ** 2).sum(), (w[w < 0] ** 2).sum()
    assert b.rsa[0] == pytest.approx((rp - rm) / (rp + rm), rel=1e-9)


def test_bounce_has_small_t_and_hac_lowers_variance() -> None:
    """A pure bid-ask bounce gives T_db near 0; the Bartlett HAC lowers its variance."""
    px = np.where(np.arange(1200) % 2 == 0, 100.0, 100.015625)
    b0 = R.burst_features(px, np.zeros(1200), np.array([1100]), start=0, lag=0, win=900)
    b30 = R.burst_features(px, np.zeros(1200), np.array([1100]), start=0, lag=30, win=900)
    assert abs(b0.tdb[0]) < 0.1
    assert b30.sigma2[0] < b0.sigma2[0]
    assert abs(b0.rsa[0]) < 0.01


def test_features_are_causal() -> None:
    """Features at clock t use only bars starting before t."""
    rng = np.random.default_rng(7)
    n = 400
    idx = pd.date_range("2015-03-02 14:00:00", periods=n, freq="1s", tz="UTC")
    data = pd.DataFrame(
        {"px": 100.0 + np.cumsum(rng.normal(0, 0.01, n)), "vol": rng.integers(0, 50, n)},
        index=idx,
    )

    def fn(df: pd.DataFrame) -> pd.DataFrame:
        m = len(df)
        out = pd.DataFrame(np.nan, index=df.index, columns=["tdb", "rsa", "v15", "mu"])
        if m <= 60:
            return out
        clocks = np.arange(60, m, dtype=np.int64)
        b = R.burst_features(
            df["px"].to_numpy(float), df["vol"].to_numpy(float), clocks, start=0, lag=5, win=60
        )
        out.iloc[clocks] = np.column_stack([b.tdb, b.rsa, b.v15, b.mu])
        return out

    assert_causal(fn, data)
    # stricter: the value at clock t ignores the bar of second t itself
    px = data["px"].to_numpy(float).copy()
    vol = data["vol"].to_numpy(float).copy()
    a = R.burst_features(px, vol, np.array([200]), start=0, lag=5, win=60)
    px[200:] *= 1.01
    vol[200:] += 1000
    b = R.burst_features(px, vol, np.array([200]), start=0, lag=5, win=60)
    assert a.tdb[0] == b.tdb[0]
    assert a.v15[0] == b.v15[0]


def test_dense_grid_carries_last_trade_and_is_nan_before_first() -> None:
    """The 1-second grid carries the last trade and is NaN before the first."""
    bars = _bars([R.GRID0 + 5, R.GRID0 + 8], [101.0, 102.0])
    px, vol = R.dense_second_grid(bars, start=R.GRID0, end=R.GRID0 + 12)
    assert np.isnan(px[:5]).all()
    assert list(px[5:12]) == [101.0, 101.0, 101.0, 102.0, 102.0, 102.0, 102.0]
    assert vol[5] == 1.0
    assert vol[6] == 0.0


# ------------------------------------------------------------------ fills, events, triggers


def test_fill_uses_only_trades_after_the_decision() -> None:
    """Entry never uses a price printed before the decision (ruling 2)."""
    t = 50_000
    # trade in second t -> entry at its close
    p_in, s_in, p_out = R.fill(
        _bars([t - 3, t, t + 900 - 1], [1.0, 2.0, 3.0]), np.array([t]), np.array([t + 1]),
        np.array([t + 900]),
    )  # fmt: skip
    assert (p_in[0], s_in[0], p_out[0]) == (2.0, t, 3.0)
    # no trade in second t: the open of the first bar within 60 s, never the stale close
    p_in, s_in, _ = R.fill(
        _bars([t - 3, t + 30], [1.0, 2.5], op=[1.0, 2.2]), np.array([t]), np.array([t + 1]),
        np.array([t + 900]),
    )  # fmt: skip
    assert (p_in[0], s_in[0]) == (2.2, t + 30)
    # nothing within 60 s: no trade
    p_in, s_in, _ = R.fill(
        _bars([t - 3, t + 90], [1.0, 2.5]), np.array([t]), np.array([t + 1]), np.array([t + 900])
    )
    assert np.isnan(p_in[0])
    assert s_in[0] == -1
    # exit bar not later than entry bar: gross zero
    p_in, _, p_out = R.fill(
        _bars([t], [2.0]), np.array([t]), np.array([t + 1]), np.array([t + 900])
    )
    assert p_out[0] == p_in[0]


def test_event_blocks() -> None:
    """Event blocks [E-5m, E+20m) remove clocks whose look-back or hold touches them."""
    ok = R.eligible_clocks(R.CLOCKS, [R.hms("08:30"), R.hms("10:00")])
    first = int(R.CLOCKS[np.argmax(ok)])
    assert first == R.hms("09:05")
    blocked = R.CLOCKS[~ok]
    assert R.hms("09:39") not in blocked  # hold ends 09:54, before the 09:55 block
    assert R.hms("09:40") in blocked  # hold end touches 09:55
    assert R.hms("10:34") in blocked
    assert R.hms("10:35") not in blocked


def test_trailing_median_is_strictly_prior() -> None:
    """The volume median uses the previous 20 history sessions only."""
    v = np.arange(30, dtype=float).reshape(30, 1)
    hist = np.ones(30, dtype=bool)
    hist[3] = False
    med = R.trailing_median(v, hist, n=20)
    assert np.isnan(med[20]).all()  # only 19 history rows before row 20 (row 3 excluded)
    assert med[21, 0] == np.median([x for x in range(21) if x != 3])


def test_triggers_fade_side_and_one_position_at_a_time() -> None:
    """Triggers need every threshold and allow one position at a time."""
    k = 5
    clocks = np.arange(0, k * 60, 60, dtype=np.int64)
    burst = R.Burst(
        mu=np.full(k, 0.01), sigma2=np.ones(k), tdb=np.full(k, 5.0),
        rsa=np.full(k, 0.9), v15=np.full(k, 10.0),
    )  # fmt: skip
    trig = R.semi_triggers(burst, np.full(k, 1.0), np.ones(k, bool), np.ones(k, bool), clocks)
    assert trig == [0]  # the next clock is free only at 0 + 900 s
    low_vol = R.semi_triggers(burst, np.full(k, 5.0), np.ones(k, bool), np.ones(k, bool), clocks)
    assert low_vol == []


# ------------------------------------------------------------------ ZQZT-1


def test_next_meeting_contract_and_weight() -> None:
    """Next-meeting ZQ contract and weight (ruling 21)."""
    assert R.zq_contract(date(2015, 12, 16)) == (2015, 12, 31 / 15)
    assert R.zq_contract(date(2016, 1, 27)) == (2016, 2, 1.0)
    assert R.zq_contract(date(2016, 12, 14)) == (2016, 12, 31 / 17)
    sched = (date(2016, 1, 27), date(2016, 3, 16))
    assert R.next_meeting(date(2016, 1, 27), sched) == date(2016, 1, 27)
    assert R.next_meeting(date(2016, 1, 28), sched) == date(2016, 3, 16)
    assert R.next_meeting(date(2016, 3, 17), sched) is None


def test_residual_rule_known_answer_and_causal() -> None:
    """Trailing beta and median rule match by hand and ignore the future."""
    rng = np.random.default_rng(3)
    n = 80
    dzq = rng.normal(0, 1, n)
    dzt = 0.5 * dzq + rng.normal(0, 0.1, n)
    beta, e, trade = R.residual_rule(dzt, dzq)
    i = 60
    x, y = dzq[i - 24 : i], dzt[i - 24 : i]
    assert beta[i] == pytest.approx(float(x @ y) / float(x @ x))
    assert e[i] == pytest.approx(dzt[i] - beta[i] * dzq[i])
    assert not trade[:48].any()
    assert trade[48] == (abs(e[48]) > np.median(np.abs(e[24:48])))
    # future values never change past beta, e or the flag
    dzt2, dzq2 = dzt.copy(), dzq.copy()
    dzt2[i:] += 9.0
    dzq2[i:] *= -3.0
    b2, e2, t2 = R.residual_rule(dzt2, dzq2)
    np.testing.assert_array_equal(b2[:i], beta[:i])
    np.testing.assert_array_equal(e2[:i], e[:i])
    np.testing.assert_array_equal(t2[:i], trade[:i])


def test_residual_rule_zero_zq_gives_beta_zero_and_no_trade() -> None:
    """No ZQ variation: beta 0, e = dZT, and no trade without a ZQ move."""
    dzt = np.linspace(-1, 1, 60)
    beta, e, trade = R.residual_rule(dzt, np.zeros(60))
    assert np.all(beta[24:] == 0.0)
    np.testing.assert_allclose(e[24:], dzt[24:])
    assert not trade.any()  # dZQ == 0 never trades


# ------------------------------------------------------------------ statistics


def test_floored_t_and_holm() -> None:
    """Floored t is never above the iid t; Holm by hand."""
    x = np.array([1.0, -1.0] * 50) + 0.1
    se_iid = x.std(ddof=1) / math.sqrt(len(x))
    assert R.floored_t(x) <= x.mean() / se_iid + 1e-12
    h = R.holm({"a": 0.01, "b": 0.04})
    assert h == {"a": 0.02, "b": 0.04}


def test_yield_units_and_stress() -> None:
    """Yield-bp units and the one-tick stress by hand."""
    assert R.ybp(np.array([100.63]), np.array([100.0]), "ZN")[0] == pytest.approx(10.0, rel=1e-3)
    st = R.stress_bp(np.array([100.0]), np.array([1 / 64]), "ZN")[0]
    tick = 2 * (1 / 64) / 100 * 1e4 / 6.3
    fee = 2 * 1.25 / (100 * 1000 * 6.3 * 1e-4)
    assert st == pytest.approx(tick + fee)


# ------------------------------------------------------------------ seal


def test_check_seal_rejects_2025() -> None:
    """The seal refuses 2025 sessions and partitions."""
    with pytest.raises(AssertionError):
        R.check_seal([R.day_num(date(2025, 1, 2))])
    with pytest.raises(AssertionError):
        R.read_rows(Path(), [2025], ["close"])
    R.check_seal([R.day_num(date(2024, 12, 31))])


def test_results_max_date_loaded_before_seal() -> None:
    """The run loaded nothing dated 2025-01-01 or later."""
    path = Path(__file__).resolve().parent / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    assert date.fromisoformat(res["max_session_loaded"]) < date(2025, 1, 1)


@pytest.mark.localdata
def test_sealed_read_of_local_panel() -> None:
    """A real read of the local panel stops before 2025-01-01."""
    base = R.DATA_DIR / "panels" / "rates_1m" / "v1" / "root=ZT"
    if not (base / "year=2024").exists():
        pytest.skip("local ZT panel not available")
    df = R.read_rows(base, [2024], ["close"], ts_col="ts")
    assert R.num_day(int(df["sess"].max())) < date(2025, 1, 1)
    assert R.SEALED_MAX
    assert max(R.SEALED_MAX) < date(2025, 1, 1)
