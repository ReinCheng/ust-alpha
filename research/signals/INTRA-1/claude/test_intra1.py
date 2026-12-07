# ruff: noqa: D103
"""Unit tests for the INTRA-1 Claude build on synthetic data (no vendor data needed).

Run: ``uv run --locked pytest research/signals/INTRA-1/claude/test_intra1.py``.
"""

from datetime import date, timedelta

import intra1 as m1
import numpy as np
import pandas as pd
import pytest

from ustalpha.ta import bars as tabars

ROOTS = (*m1.RATES, *m1.CROSS)
PRICE0 = {
    "ZN": 125.0,
    "ZT": 108.0,
    "ZF": 118.0,
    "ZB": 150.0,
    "ES": 2000.0,
    "NQ": 4000.0,
    "CL": 60.0,
    "GC": 1200.0,
    "6E": 1.2,
    "6J": 0.009,
}


def _sessions(n: int, start: date = date(2017, 3, 1)) -> list[date]:
    out: list[date] = []
    d = start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def synth_minutes(root: str, sessions: list[date], seed: int) -> pd.DataFrame:
    """One-minute bars in ``minute_bars`` format, every minute 18:01-15:00, one contract."""
    rng = np.random.default_rng(seed)
    frames = []
    p = PRICE0[root]
    for i, d in enumerate(sessions):
        start = pd.Timestamp(d - timedelta(days=1)) + pd.Timedelta(hours=18)
        local = start + pd.to_timedelta(np.arange(1, m1.OFF_1500 + 1), unit="min")
        close_utc = pd.DatetimeIndex(local).tz_localize(tabars.NY).tz_convert("UTC")
        steps = rng.normal(0, 2e-5, len(local))
        px = p * np.exp(np.cumsum(steps))
        p = float(px[-1])
        frames.append(
            pd.DataFrame(
                {
                    "open": px,
                    "high": px * (1 + 1e-5),
                    "low": px * (1 - 1e-5),
                    "close": px,
                    "volume": rng.integers(1, 100, len(local)).astype(float),
                    "session_date": [d] * len(local),
                    "instrument_id": np.int64(100 + (i >= 1_000)),
                    "n_minutes": 1,
                },
                index=pd.DatetimeIndex(close_utc, name="close_time"),
            )
        )
    return pd.concat(frames)


def synth_calendars(sessions: list[date]) -> m1.Calendars:
    ev = {
        "bls": {sessions[2]: (870,), sessions[6]: (870,)},
        "auction": {sessions[6]: (1140,)},
        "fomc": {sessions[5]: (1200,)},
        "fedop": {sessions[6]: (1020,)},
    }
    iso = sessions[6].isocalendar()
    return m1.Calendars(events=ev, refunding_weeks=frozenset({(iso.year, iso.week)}))


def build(minutes: dict[str, pd.DataFrame], cal: m1.Calendars) -> dict[int, m1.Matrix]:
    panels = {r: m1.panel_from_minutes(minutes[r], r) for r in minutes}
    base = m1.build_base(panels, cal, beta_sessions=3, rel_sessions=2)
    return {h: m1.matrix_for(base, h) for h in m1.HORIZONS}


@pytest.fixture(scope="module")
def world() -> tuple[list[date], dict[str, pd.DataFrame], m1.Calendars]:
    sessions = _sessions(9)
    minutes = {r: synth_minutes(r, sessions, k) for k, r in enumerate(ROOTS)}
    return sessions, minutes, synth_calendars(sessions)


def test_input_names_canonical() -> None:
    names = m1.input_names()
    assert len(names) == len(set(names)) == 70
    assert names[:6] == [f"ret_ZN_{w}" for w in m1.WINDOWS_A]
    assert names[24:26] == ["resid_zn_15m", "resid_zn_60m"]
    assert names[-2:] == ["prev_target_h", "sum_ret5_session"]


def test_ffill_rows_stays_inside_row() -> None:
    a = np.array([[np.nan, 1.0, np.nan, 3.0], [2.0, np.nan, np.nan, np.nan]])
    out = m1.ffill_rows(a)
    np.testing.assert_array_equal(out, [[np.nan, 1.0, 1.0, 3.0], [2.0, 2.0, 2.0, 2.0]])


def test_causality_corrupt_future_bars(world: tuple) -> None:
    """Overwrite every bar after t with noise: no input at or before t changes."""
    sessions, minutes, cal = world
    base = build(minutes, cal)
    cut_sess, cut_off = 6, 1000
    d = sessions[cut_sess]
    cut_utc = (
        (
            pd.Timestamp(d - timedelta(days=1))
            + pd.Timedelta(hours=18)
            + pd.Timedelta(minutes=cut_off)
        )
        .tz_localize(tabars.NY)
        .tz_convert("UTC")
    )
    rng = np.random.default_rng(7)
    bad = {}
    for r, df in minutes.items():
        after = df.index > cut_utc
        noise = np.exp(rng.normal(0, 0.01, after.sum()))
        out = df.copy()
        for c in ("open", "high", "low", "close"):
            out.loc[after, c] = df.loc[after, c].to_numpy() * noise
        out.loc[after, "volume"] = rng.integers(1, 10_000, after.sum()).astype(float)
        bad[r] = out
    corrupt = build(bad, cal)
    for h in m1.HORIZONS:
        a, b = base[h], corrupt[h]
        assert a.dates == b.dates
        past = (a.sess < cut_sess) | ((a.sess == cut_sess) & (a.offset <= cut_off))
        np.testing.assert_array_equal(a.raw[past], b.raw[past])
        np.testing.assert_array_equal(a.x[past], b.x[past])
        # The corruption is real: targets and later inputs move.
        assert not np.allclose(a.y[~past], b.y[~past], equal_nan=True)
        assert not np.allclose(a.raw[~past], b.raw[~past], equal_nan=True)


def test_events_prev_target_and_flags(world: tuple) -> None:
    _, minutes, cal = world
    mats = build(minutes, cal)
    m = mats[15]
    names = list(m.names)
    s6 = m.sess == 6
    row = {int(o): i for i, o in zip(np.flatnonzero(s6), m.offset[s6], strict=True)}
    to_fed, since_fed = names.index("to_fedop"), names.index("since_fedop")
    assert m.raw[row[1015], to_fed] == 5
    assert m.raw[row[1015], since_fed] == m1.CAP
    assert m.raw[row[1020], since_fed] == 0
    assert m.raw[row[1020], to_fed] == 0  # an event at t is 0 minutes away both ways
    flag = names.index("evt_in_h")
    assert m.raw[row[1005], flag] == 1  # 1020 in (1005, 1020]
    assert m.raw[row[1000], flag] == 0  # (1000, 1016] holds no event
    assert m.raw[row[870], names.index("since_bls")] == 0
    assert m.raw[row[870], names.index("to_bls")] == 0
    assert m.raw[row[870], names.index("refund_wk")] == 1
    # prev_target_h at t is the target of the decision t - 20 (h = 15), t - 35 (h = 30).
    pt = names.index("prev_target_h")
    assert np.isnan(m.raw[row[885], pt])
    assert m.raw[row[890], pt] == m.y[row[870]]
    m30 = mats[30]
    assert m30.raw[row[905], pt] == m30.y[row[870]]
    # sum_ret5_session adds each grid time's 5-minute return to the running sum.
    j5, js = names.index("ret_ZN_5m"), names.index("sum_ret5_session")
    step = m.raw[row[1000], js] - m.raw[row[995], js]
    assert step == pytest.approx(m.raw[row[1000], j5], rel=1e-5)


def test_target_and_returns_known_answer(world: tuple) -> None:
    sessions, minutes, cal = world
    m = build(minutes, cal)[30]
    zn = minutes["ZN"]
    d = sessions[4]
    day = zn.loc[zn["session_date"] == d]
    start = pd.Timestamp(d - timedelta(days=1)) + pd.Timedelta(hours=18)

    def px(off: int) -> float:
        t = (start + pd.Timedelta(minutes=off)).tz_localize(tabars.NY).tz_convert("UTC")
        return float(day.loc[t, "close"])

    i = int(np.flatnonzero((m.sess == 4) & (m.offset == 900))[0])
    assert m.y[i] == pytest.approx((px(931) / px(901) - 1) * 1e4 / 6.3, rel=1e-12)
    j = list(m.names).index("ret_ZN_15m")
    assert m.raw[i, j] == pytest.approx((px(900) / px(885) - 1) * 1e4 / 6.3, rel=1e-12)
    # sum_ret5_session = sum of the 5-minute returns from 08:20 (offset 860) to t.
    k = list(m.names).index("sum_ret5_session")
    want = sum((px(e) / px(e - 5) - 1) * 1e4 / 6.3 for e in range(865, 901, 5))
    assert m.raw[i, k] == pytest.approx(want, rel=1e-9)


def _toy_matrix(seed: int = 0) -> m1.Matrix:
    rng = np.random.default_rng(seed)
    dates = list(pd.bdate_range("2010-06-07", "2018-12-31", freq="7B").date)
    k, p = len(dates), 6
    x = rng.normal(size=(k * m1.NGRID, p))
    y = x @ np.array([0.3, -0.2, 0.0, 0.1, 0.0, 0.05]) + rng.normal(size=k * m1.NGRID)
    return m1.Matrix(
        names=tuple(f"x{j}" for j in range(p)),
        raw=x,
        x=x,
        y=y,
        y_late=y,
        sess=np.repeat(np.arange(k), m1.NGRID),
        dates=tuple(dates),
        year=np.repeat([d.year for d in dates], m1.NGRID),
        offset=np.tile(m1.GRID, k),
        daily_ret=np.zeros(k),
    )


@pytest.mark.parametrize("spec", [m1.Spec(kind="M1", value=10), m1.Spec(kind="M2", value=20)])
def test_walk_forward_uses_only_past(spec: m1.Spec) -> None:
    m = _toy_matrix()
    seen: dict[int, np.ndarray] = {}

    def hook(year: int, train: np.ndarray) -> None:
        seen[year] = train

    fits = m1.walk_forward(m, spec, on_fit=hook, min_leaf=20)
    for ft in fits:
        tr = seen[ft.year]
        assert (m.year[tr] < ft.year).all()
        assert max(m.dates[s] for s in m.sess[tr]) < date(ft.year, 1, 1)
        assert ft.train_last < date(ft.year, 1, 1)
        assert (m.year[ft.test_idx] == ft.year).all()
    # Corrupting the predicted year and everything after it leaves that year's forecasts unchanged.
    for ft in fits:
        bad = _toy_matrix()
        fut = bad.year >= ft.year
        rng = np.random.default_rng(1)
        bad.x[fut] = rng.normal(size=bad.x[fut].shape) * 100
        bad.y[fut] = rng.normal(size=fut.sum()) * 100
        again = m1.fit_year(bad, spec, ft.year, min_leaf=20)
        assert again.threshold == ft.threshold
        np.testing.assert_allclose(
            again.model.predict(ft.std.transform(m.x[ft.test_idx])), ft.pred, rtol=1e-6
        )


def test_standardiser_train_only_and_zero_var() -> None:
    rng = np.random.default_rng(3)
    x = np.column_stack([rng.normal(size=1000), np.ones(1000), rng.normal(size=1000)])
    x[5, 2] = np.nan
    st = m1.Standardiser.fit(x)
    z = st.transform(x)
    assert z.dtype == np.float32
    assert (z[:, 1] == 0).all()
    assert z[5, 2] == 0
    assert abs(float(z[:, 0].mean())) < 1e-6
    assert float(np.abs(z[:, 0]).max()) <= 3.5
    big = st.transform(np.array([[1e9, 1.0, -1e9]]))
    assert big[0, 0] == pytest.approx((st.hi[0] - st.mean[0]) / st.sd[0], rel=1e-5)


def test_trade_rule_one_position_and_threshold() -> None:
    off = np.tile(m1.GRID[:8], 2)  # 870..905, two sessions
    sess = np.repeat([0, 1], 8)
    f = np.array([1.0, 1.0, 1.0, 1.0, -1.0, 0.1, 1.0, 1.0, -2.0, 0, 0, 0, 0, 0, 0, 3.0])
    y = np.arange(16, dtype=float) / 10
    thr = np.full(16, 0.5)
    tr = m1.run_trades(f, y, sess, off, thr, h=15)
    # 870 trades (busy until 886): 875-885 skipped; 890 trades (busy to 906): rest skipped.
    assert tr["row"].tolist() == [0, 4, 8, 15]
    assert tr["side"].tolist() == [1, -1, -1, 1]
    np.testing.assert_allclose(tr["gross_bp"], [0.0, -0.4, -0.8, 1.5])


def test_trade_rule_flat_by_1455() -> None:
    off = m1.GRID[-3:]  # 14:15, 14:20, 14:25
    sess = np.zeros(3, dtype=np.int64)
    f = np.array([0.0, 0.0, 1.0])
    y = np.ones(3)
    thr = np.full(3, 0.5)
    # h = 30: the 14:25 decision would exit at 14:56, after the 14:55 flat time.
    assert m1.run_trades(f, y, sess, off, thr, h=30).empty
    assert m1.run_trades(f, y, sess, off, thr, h=15)["row"].tolist() == [2]
    f2 = np.array([0.0, 1.0, 0.0])  # 14:20 at h = 30 exits 14:51: traded
    assert m1.run_trades(f2, y, sess, off, thr, h=30)["row"].tolist() == [1]


def test_block_picks_non_circular() -> None:
    picks = m1.block_picks(23, draws=400, block=5, seed=1)
    assert picks.shape == (400, 23)
    assert picks.min() == 0
    assert picks.max() == 22  # never wraps past the last session
    # Every block is 5 consecutive sessions (the last one truncated).
    blocks = picks[:, :20].reshape(400, 4, 5)
    assert (np.diff(blocks, axis=2) == 1).all()


def test_calendar_actual_clocks() -> None:
    bls = pd.DataFrame({"date": ["2016-01-08"], "time_et": ["08:30"]})
    auctions = pd.DataFrame(
        {
            "auction_date": ["2016-01-12", "2016-01-27", "2016-01-21", "2016-02-09"],
            "security_type": ["Note", "Note", "Bond", "Note"],
            "security_term": ["10-Year", "2-Year", "30-Year", "10-Year"],
            "closing_time_comp": ["01:00 PM", "11:30 AM", "11:30 AM", "01:00 PM"],
            "reopening": ["Yes", "No", "No", "No"],
            "inflation_index_security": ["No", "No", "Yes", "No"],
            "floating_rate": ["No", "Yes", "No", "No"],
        }
    )
    fomc = pd.DataFrame(
        {
            "date": ["2011-06-22", "2016-01-27", "2016-03-01"],
            "statement_et": ["12:30", "14:00", "10:00"],
            "scheduled": [1, 1, 0],
        }
    )
    ops = pd.DataFrame(
        {
            "operationDate": ["2016-01-13", "2016-01-13"],
            "closeTime": ["11:00", "10:15"],
            "operationType": ["Outright Coupon Purchase", "Outright Agency Debt Purchase"],
        }
    )
    ev = m1.calendars_from_frames(bls, auctions, fomc, ops).events
    assert ev["auction"] == {
        date(2016, 1, 12): (m1._offset("13:00"),),
        date(2016, 1, 21): (m1._offset("11:30"),),  # TIPS kept, actual time
        date(2016, 2, 9): (m1._offset("13:00"),),
    }  # the FRN (2016-01-27) is excluded
    assert ev["fomc"] == {
        date(2011, 6, 22): (m1._offset("12:30"),),
        date(2016, 1, 27): (m1._offset("14:00"),),
    }
    assert ev["fedop"] == {date(2016, 1, 13): (m1._offset("11:00"),)}


def test_ic_bootstrap_known() -> None:
    rng = np.random.default_rng(5)
    sess = np.repeat(np.arange(200), 10)
    y = rng.normal(size=2000)
    perfect = m1.ic_bootstrap(y.copy(), y, sess, draws=50)
    assert perfect["ic"] == pytest.approx(1.0)
    assert perfect["se"] == pytest.approx(0.0, abs=1e-12)
    noise = m1.ic_bootstrap(rng.normal(size=2000), y, sess, draws=200)
    assert abs(noise["ic"]) < 0.1
    assert 0.01 < noise["se"] < 0.04


def test_session_reasons() -> None:
    sessions = _sessions(4)
    df = synth_minutes("ZN", sessions, 0)
    p = m1.panel_from_minutes(df, "ZN")
    has = p.has_bar.copy()
    has[1, 1200:] = False  # closes 14:00: half day
    has[2, 900:940] = False  # 40 of 400 minutes missing: 360 left, kept
    contract = p.contract.copy()
    contract[3] = 999  # roll
    q = m1.Panel(
        root="ZN",
        sessions=p.sessions,
        contract=contract,
        close=p.close,
        high=p.high,
        low=p.low,
        volume=p.volume,
        has_bar=has,
    )
    assert m1.session_reasons(q).tolist() == ["kept", "half_day", "kept", "roll"]
    has[2, 900:941] = False  # 359 left: coverage fails
    q2 = m1.Panel(
        root="ZN",
        sessions=p.sessions,
        contract=contract,
        close=p.close,
        high=p.high,
        low=p.low,
        volume=p.volume,
        has_bar=has,
    )
    assert m1.session_reasons(q2).tolist()[2] == "coverage"


# --- Block F (options) -------------------------------------------------------------------------


def _utc(d: date, hh: int, mm: int = 0) -> pd.Timestamp:
    local = pd.Timestamp(d) + pd.Timedelta(hours=hh, minutes=mm)
    return local.tz_localize(tabars.NY).tz_convert("UTC")


def synth_options(sessions: list[date], seed: int = 0) -> tuple[pd.DataFrame, pd.DataFrame]:
    """OI on every session (published 02:00 next morning) and ATM IV (published next noon)."""
    rng = np.random.default_rng(seed)
    strikes = np.arange(122.0, 128.01, 0.5)
    oi_rows, iv_rows = [], []
    for t in sessions:
        nxt = t + timedelta(days=1)
        for und, exp_days, series in ((100, 40, "OZNA"), (200, 90, "OZNB")):
            settle = 125.0 + rng.normal(0, 0.3)
            oi_rows += [
                {
                    "trade_date": t,
                    "series": series,
                    "underlying_id": und,
                    "expiry_at": _utc(t + timedelta(days=exp_days), 16),
                    "strike_px": k,
                    "side": side,
                    "open_interest": int(rng.integers(1, 5000)),
                    "available_at": _utc(nxt, 2),
                    "future_settle_px": settle,
                }
                for k in strikes
                for side in ("C", "P")
            ]
            iv_rows.append(
                {
                    "trade_date": t,
                    "series": series,
                    "atm_iv_ann": 0.05 + rng.normal(0, 0.005),
                    "available_at": _utc(nxt, 12),
                }
            )
    return pd.DataFrame(oi_rows), pd.DataFrame(iv_rows)


def _f(
    sessions: list[date], oi: pd.DataFrame, iv: pd.DataFrame, front: int = 100
) -> dict[str, np.ndarray]:
    ids = np.full(len(sessions), front, dtype=np.int64)
    out, _ = m1.block_f_inputs(sessions, ids, sessions, oi, iv)
    return out


def test_block_f_known_answer() -> None:
    sessions = _sessions(5)
    oi, iv = synth_options(sessions)
    f = _f(sessions, oi, iv)
    assert np.isnan(f["f_oi_cp_atm1"][0])  # nothing published before the first session
    prev = oi.loc[(oi["trade_date"] == sessions[1]) & (oi["underlying_id"] == 100)]
    fut = float(prev["future_settle_px"].iloc[0])
    near = prev.loc[(prev["strike_px"] - fut).abs() <= 1.0]
    calls = near.loc[near["side"] == "C", "open_interest"].sum()
    puts = near.loc[near["side"] == "P", "open_interest"].sum()
    assert f["f_oi_cp_atm1"][2] == calls - puts
    # Gamma uses the IV of two sessions back on a Friday (Thursday IV is published Friday noon).
    ivs = iv.loc[(iv["trade_date"] == sessions[0]) & (iv["series"] == "OZNA"), "atm_iv_ann"]
    sig = np.full(len(prev), float(ivs.iloc[0]))
    cut = m1.decision_cutoff(sessions[2])
    tau = (prev["expiry_at"] - cut).dt.total_seconds().to_numpy() / (365.25 * 86400)
    g = m1.black76_gamma(np.full(len(prev), fut), prev["strike_px"].to_numpy(), sig, tau)
    want = float((prev["open_interest"].to_numpy() * g).sum())
    assert f["f_gamma_oi"][2] == pytest.approx(want)


def test_block_f_causality_corrupt_future_rows() -> None:
    """Corrupt option rows dated on or after S or published after 08:20 on S: F to S unchanged."""
    sessions = _sessions(7)
    oi, iv = synth_options(sessions)
    base = _f(sessions, oi, iv)
    j = 4
    cut = m1.decision_cutoff(sessions[j])
    rng = np.random.default_rng(9)
    fut_oi = ((oi["trade_date"] >= sessions[j]) | (oi["available_at"] > cut)).to_numpy()
    fut_iv = ((iv["trade_date"] >= sessions[j]) | (iv["available_at"] > cut)).to_numpy()
    bad_oi = oi.assign(
        open_interest=np.where(fut_oi, rng.integers(1, 10**6, len(oi)), oi["open_interest"]),
        future_settle_px=np.where(
            fut_oi, 125.0 + rng.normal(0, 1, len(oi)), oi["future_settle_px"]
        ),
    )
    bad_iv = iv.assign(
        atm_iv_ann=np.where(fut_iv, rng.uniform(0.01, 0.5, len(iv)), iv["atm_iv_ann"])
    )
    after = _f(sessions, bad_oi, bad_iv)
    for n in m1.F_NAMES:
        np.testing.assert_array_equal(base[n][: j + 1], after[n][: j + 1])
        assert not np.allclose(base[n][j + 1 :], after[n][j + 1 :])


def test_block_f_late_publication_and_fallback() -> None:
    sessions = _sessions(5)
    oi, iv = synth_options(sessions)
    ref = _f(sessions, oi, iv)
    late_at = oi["available_at"].where(oi["trade_date"] != sessions[2], _utc(sessions[3], 9))
    f = _f(sessions, oi.assign(available_at=late_at), iv)
    assert f["f_oi_cp_atm1"][3] == ref["f_oi_cp_atm1"][2]  # falls back to the date before
    # No live option on the front (id 999): the next contract's options are used.
    nxt = oi.loc[oi["underlying_id"] == 200]
    f2 = _f(sessions, nxt, iv, front=999)
    f3 = _f(sessions, nxt.assign(underlying_id=999), iv, front=999)
    np.testing.assert_array_equal(f2["f_oi_cp_atm1"], f3["f_oi_cp_atm1"])
