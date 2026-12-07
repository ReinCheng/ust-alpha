"""Tests for ``ustalpha.ta.bars``, ``signals`` and ``stats``."""

import math
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from ustalpha.eval.lookahead import assert_causal
from ustalpha.ta import bars as tb
from ustalpha.ta import signals as sg
from ustalpha.ta import stats as st

NY = ZoneInfo("America/New_York")
D = date(2016, 3, 1)


def minutes(d: date, start: str, n: int, inst: int = 1, base: float = 100.0) -> pd.DataFrame:
    t0 = pd.Timestamp(datetime.combine(d, time.fromisoformat(start)), tz=NY).tz_convert("UTC")
    ts = pd.date_range(t0, periods=n, freq="1min")
    k = np.arange(n, dtype=float)
    return pd.DataFrame({"ts": ts, "session_date": d, "instrument_id": inst, "open": base + k,
                         "high": base + k + 0.5, "low": base + k - 0.5, "close": base + k + 0.25,
                         "volume": k + 1})  # fmt: skip


# ---------------------------------------------------------------------------------------------
# bars
# ---------------------------------------------------------------------------------------------


def test_resample_known() -> None:
    m = tb.minute_bars(tb.front_only(minutes(D, "09:30", 10), {D: 1}))
    assert m.index[0] == pd.Timestamp("2016-03-01 14:31", tz="UTC")  # 09:30 bar closes 09:31 NY
    b = tb.resample(m, 5)
    assert list(b.index.tz_convert(NY).strftime("%H:%M")) == ["09:35", "09:40"]
    first = b.iloc[0]
    assert (first["open"], first["high"], first["low"], first["close"]) == (
        100,
        104.5,
        99.5,
        104.25,
    )
    assert first["volume"] == 15
    assert first["n_minutes"] == 5
    assert first["tod_ny"] == 9 * 60 + 35
    assert bool(first["on_day"])
    assert b["session_date"].tolist() == [D, D]


def test_resample_aligned_to_hour_and_partial_bars() -> None:
    m = tb.minute_bars(tb.front_only(minutes(D, "09:58", 4), {D: 1}))
    b = tb.resample(m, 60)
    assert list(b.index.tz_convert(NY).strftime("%H:%M")) == ["10:00", "11:00"]
    assert b["n_minutes"].tolist() == [2, 2]


def test_front_only_and_overnight_flag() -> None:
    d0 = date(2016, 3, 2)
    raw = pd.concat([minutes(d0, "18:00", 3, inst=1).assign(session_date=d0),
                     minutes(d0, "08:00", 3, inst=1), minutes(d0, "08:00", 3, inst=2)],
                    ignore_index=True)  # fmt: skip
    raw = raw.assign(session_date=d0)
    raw.loc[raw.index[:3], "ts"] = raw["ts"].iloc[:3] - pd.Timedelta(days=1)  # prior evening
    m = tb.minute_bars(tb.front_only(raw, {d0: 1}))
    assert len(m) == 6
    assert m["on_day"].tolist() == [False] * 3 + [True] * 3
    with pytest.raises(ValueError, match="no front"):
        tb.front_only(raw, {d0: 5})


def test_session_overlap_raises() -> None:
    a = minutes(D, "09:30", 3)
    b = minutes(date(2016, 3, 2), "09:30", 3).assign(ts=a["ts"] + pd.Timedelta(minutes=3))
    m = tb.minute_bars(tb.front_only(pd.concat([a, b]), {D: 1, date(2016, 3, 2): 1}))
    with pytest.raises(ValueError, match="share a close time"):
        tb.resample(m, 5)


def test_resample_causal() -> None:
    m = tb.minute_bars(tb.front_only(minutes(D, "07:00", 300), {D: 1}))
    num = m[["open", "high", "low", "close", "volume"]]

    def fn(x: pd.DataFrame) -> pd.DataFrame:
        full = x.assign(session_date=D, instrument_id=1, n_minutes=1, tod_ny=0, on_day=True)
        return tb.resample(full, 15)[["open", "high", "low", "close", "volume", "n_minutes"]]

    assert_causal(fn, num)


def test_segments() -> None:
    d = [date(2016, 3, k) for k in (1, 2, 3)]
    assert tb.segments({d[0]: 1, d[1]: 1, d[2]: 2}, d) == [(1, d[:2]), (2, d[2:])]


# ---------------------------------------------------------------------------------------------
# signals
# ---------------------------------------------------------------------------------------------


def b(*idx: int, n: int = 6) -> np.ndarray:
    z = np.zeros(n, dtype=bool)
    z[list(idx)] = True
    return z


def test_state_machine_cases() -> None:
    assert sg.state_machine(b(1), b(), b(3), b()).tolist() == [0, 1, 1, 0, 0, 0]
    assert sg.state_machine(b(1), b(3), b(), b()).tolist() == [0, 1, 1, -1, -1, -1]
    assert sg.state_machine(b(0, 2), b(), max_hold=2).tolist() == [1, 1, 1, 1, 0, 0]
    # an exit on the entry bar is not checked; both entries at once: no trade
    assert sg.state_machine(b(1), b(), b(1), b()).tolist() == [0, 1, 1, 1, 1, 1]
    assert sg.state_machine(b(1), b(1), b(), b()).tolist() == [0] * 6
    # exit then same-bar re-entry on a level condition
    assert sg.state_machine(b(0, 3), b(), b(3), b()).tolist() == [1, 1, 1, 1, 1, 1]


def test_hold_until_reverse_and_crosses() -> None:
    assert sg.hold_until_reverse(b(1), b(3)).tolist() == [0, 1, 1, -1, -1, -1]
    assert sg.hold_until_reverse(b(1, 3), b(3)).tolist() == [0, 1, 1, 1, 1, 1]
    a, one = np.array([0.0, 1, 2, 0, np.nan, 2]), np.ones(6)
    assert sg.cross_above(a, one).tolist() == [False, False, True, False, False, False]
    assert sg.cross_below(a, one).tolist() == [False, False, False, True, False, False]
    assert sg.cross_any(np.array([0.0, 1, 2, 1, 0]), np.ones(5)).tolist() == [
        False, True, False, True, False]  # fmt: skip
    assert sg.sign_target([1.0, -2.0, 0.0, np.nan]).tolist() == [1, -1, 0, 0]


def test_state_machine_causal() -> None:
    rng = np.random.default_rng(1)
    n = 300
    idx = pd.date_range("2016-01-04", periods=n, freq="5min", tz="UTC")
    data = pd.DataFrame(rng.random((n, 4)), index=idx, columns=["le", "se", "lx", "sx"])

    def fn(x: pd.DataFrame) -> pd.Series:
        f = [x[c].to_numpy() > 0.8 for c in ("le", "se", "lx", "sx")]
        return pd.Series(sg.state_machine(*f, max_hold=5), index=x.index)

    assert_causal(fn, data)


# ---------------------------------------------------------------------------------------------
# stats
# ---------------------------------------------------------------------------------------------


def test_nw_t_lag0_and_bh() -> None:
    x = np.array([1.0, 2.0, -1.0, 3.0, 0.5])
    t0 = x.mean() / (x.std(ddof=0) / math.sqrt(len(x)))
    assert st.nw_t(x, 0) == pytest.approx(t0)
    assert st.nw_se_columns(x[:, None], 0)[0] == pytest.approx(x.std(ddof=0) / math.sqrt(5))
    q = st.bh_q([0.01, 0.04, 0.03, 0.5, np.nan])
    np.testing.assert_allclose(q[:4], [0.04, 0.16 / 3, 0.16 / 3, 0.5])
    assert np.isnan(q[4])


def test_subperiods_and_mde() -> None:
    days = [date(2011, 1, 3), date(2014, 1, 2), date(2017, 1, 3), date(2017, 1, 4)]
    sp = st.subperiods(days, [1.0, -1.0, 2.0, 4.0])
    assert sp["2010-12"]["mean_bp"] == 1.0
    assert sp["2016-18"]["mean_bp"] == 3.0
    span = ((days[-1] - days[0]).days + 1) / 365.25
    mde = 2.0 * np.std([1.0, -1.0, 2.0, 4.0], ddof=1) / math.sqrt(4 * len(days) / span)
    assert st.validation_mde(days, [1.0, -1.0, 2.0, 4.0]) == pytest.approx(mde)


def test_stationary_bootstrap_blocks() -> None:
    idx = st.stationary_bootstrap(1000, 50, 5.0, 7)
    assert idx.shape == (50, 1000)
    assert idx.min() >= 0
    assert idx.max() < 1000
    cont = (np.diff(idx, axis=1) % 1000) == 1
    assert 1 / (1 - cont.mean()) == pytest.approx(5.0, rel=0.1)


def test_family_test_finds_the_real_effect_only() -> None:
    rng = np.random.default_rng(11)
    x = rng.normal(0.0, 1.0, (1500, 30))
    x[:, 7] += 0.3
    x[:, 3] = 0.0  # never trades
    ft = st.family_test(x, draws=500)
    assert ft.rw_reject.tolist() == [j == 7 for j in range(30)]
    assert ft.spa_best == 7
    assert ft.spa_p < 0.01
    assert np.isnan(ft.t[3])
    assert not ft.rw_reject[3]
    assert ft.n_tested == 29
    assert ft.q_bh[7] < 0.01


def test_family_test_null() -> None:
    rng = np.random.default_rng(12)
    x = rng.normal(0.0, 1.0, (1000, 40))
    ft = st.family_test(x, draws=500)
    assert not ft.rw_reject.any()
    assert ft.spa_p > 0.05
    assert (np.diff(np.sort(ft.rw_p)) >= 0).all()
