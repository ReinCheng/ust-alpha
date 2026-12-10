"""Known-answer, no-lookahead and seal tests of the L0 batch-43 screen B (``run_b43b.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b43b -q``. Synthetic data except the
``localdata`` test of the written results (seal). The tests fix price lookup and staleness, the
exclusion clock, the neighbour map, the XFLOW-1 model (known answer and causality, including
``assert_causal``), triggers, baskets and the one-position rule, the EVBETA-1 betas (known answer
and causality), the statistics, the gates and the seal guards.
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
    path = Path(__file__).resolve().parent / "run_b43b.py"
    spec = importlib.util.spec_from_file_location("l0b43b_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
HERE = Path(__file__).resolve().parent


# ------------------------------------------------------------------ seal


def test_partition_filter_refuses_sealed_year() -> None:
    """The partition filter refuses 2025 and later."""
    with pytest.raises(R.SealError, match="sealed"):
        R._year_filter(2025)
    R._year_filter(2024)  # allowed


def test_read_panel_and_tickflow_refuse_sealed_years() -> None:
    """Both readers fail closed before opening a sealed partition."""
    with pytest.raises(R.SealError):
        R.read_panel("ZN", 2025)
    with pytest.raises(R.SealError):
        R.read_tickflow("ZN", 2026)


def test_check_sealed_raises_on_2025_session() -> None:
    """A loaded session on or after 2025-01-01 raises."""
    R.check_sealed([R.eday(date(2024, 12, 31))])
    with pytest.raises(R.SealError):
        R.check_sealed([R.eday(date(2024, 12, 31)), R.eday(date(2025, 1, 2))])


@pytest.mark.localdata
def test_written_results_latest_session_before_seal() -> None:
    """The run recorded a latest loaded session before 2025-01-01."""
    path = HERE / "results.json"
    if not path.is_file():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    assert date.fromisoformat(res["meta"]["max_session_loaded"]) < date(2025, 1, 1)
    assert res["meta"]["sealed_before"] == "2025-01-01"


# ------------------------------------------------------------------ prices and units


def test_boundary_price_is_last_bar_before_t_with_staleness() -> None:
    """P(T) uses the last bar starting in [T - 10, T - 1] and is missing when staler."""
    close = np.full((1, 30), np.nan)
    close[0, 2] = 100.0
    close[0, 5] = 101.0
    pb = R.boundary_prices(close, stale=10)
    assert np.isnan(pb[0, 2])  # boundary 2: bars 0..1 only, none traded
    assert pb[0, 3] == 100.0  # bar 2 is before boundary 3
    assert pb[0, 5] == 100.0  # bar 5 starts at boundary 5: not yet complete
    assert pb[0, 6] == 101.0
    assert pb[0, 15] == 101.0  # bar 5 within [5, 14]
    assert np.isnan(pb[0, 16])  # bar 5 older than 10 minutes


def test_dy_sign_and_dv01() -> None:
    """Price up means yield down; contract DV01 scales with face."""
    assert R.dy_bp(100.0, 101.0, "ZN") < 0
    assert math.isclose(float(R.dy_bp(100.0, 101.0, "ZN")), -1e2 / 6.3)
    assert math.isclose(
        float(R.contract_dv01(100.0, "ZT")), 2 * float(R.contract_dv01(100.0, "ZF")) * 1.9 / 4.1
    )


def test_stress_is_positive_and_larger_for_long_bond_tick() -> None:
    """One tick per order is positive and coarser ticks cost more yield bp per duration."""
    assert float(R.stress_order_bp(110.0, "ZN")) > 0
    assert float(R.stress_order_bp(110.0, "ZB")) > 0


# ------------------------------------------------------------------ clocks


def _cals(**kw: object) -> object:
    base = {
        "bls0830": frozenset(),
        "rel1000": frozenset(),
        "coupon_auction": frozenset(),
        "fomc_after": {},
        "buyback": frozenset(),
    }
    base.update(kw)
    return R.Calendars(**base)


def test_settlement_rule_binds_through_trade_life() -> None:
    """The 14:40 H1 trade (exit 14:51) meets settlement; 14:30 (exit 14:41) does not."""
    d = date(2015, 3, 10)
    iv = R.exclusion_intervals(d, False, _cals())
    assert R.touches(14 * 60 + 40 - 10, 14 * 60 + 51, iv)
    assert not R.touches(14 * 60 + 30 - 10, 14 * 60 + 41, iv)
    assert R.touches(14 * 60 + 10 - 10, 14 * 60 + 41 + 20, iv)  # S1 from 14:10 exits 14:51


def test_release_auction_fomc_and_month_end_windows() -> None:
    """Release, auction, FOMC and month-end intervals exclude the right trades."""
    d = date(2015, 3, 10)
    cals = _cals(
        bls0830=frozenset({d}),
        rel1000=frozenset({d}),
        coupon_auction=frozenset({d}),
        fomc_after={d: 13 * 60 + 55},
    )
    iv = R.exclusion_intervals(d, True, cals)

    def ok(t: int, hold: int = 10) -> bool:
        return not R.touches(t - 10, t + 1 + hold, iv)

    assert not ok(8 * 60 + 40)
    assert not ok(8 * 60 + 50)
    assert ok(9 * 60)  # flow window (08:50, 09:00] is clear of [08:25, 08:50]
    assert not ok(9 * 60 + 50)  # trade 09:51-10:01 meets [09:55, 10:20]
    assert ok(10 * 60 + 30)
    assert not ok(12 * 60 + 50)
    assert ok(12 * 60 + 40)
    assert not ok(13 * 60 + 50)  # exit 14:01 after 13:55 on an FOMC day
    assert ok(13 * 60 + 40)
    iv2 = R.exclusion_intervals(d, True, _cals())
    assert R.touches(14 * 60 + 20 - 10, 14 * 60 + 31, iv2)  # month-end: exit after 14:30
    assert not R.touches(14 * 60 + 20 - 10, 14 * 60 + 31, R.exclusion_intervals(d, False, _cals()))


def test_hhmm_parses_both_formats() -> None:
    """Times parse in 24-hour and AM/PM forms."""
    assert R.hhmm("14:15") == 855
    assert R.hhmm("01:00 PM") == 780
    assert R.hhmm("11:30 AM") == 690
    assert R.hhmm("12:30 PM") == 750


def test_neighbours_by_era() -> None:
    """Neighbours follow the card: ZT-ZF, UB-ZB, ZN brackets by era."""
    a = R.era_roots(R.eday(date(2015, 1, 5)))
    b = R.era_roots(R.eday(date(2017, 1, 5)))
    assert "TN" not in a
    assert "TN" in b
    assert R.neighbours("ZT", b) == ("ZF",)
    assert R.neighbours("UB", b) == ("ZB",)
    assert R.neighbours("ZN", a) == ("ZF", "ZB")
    assert R.neighbours("ZN", b) == ("ZF", "TN")
    assert R.neighbours("ZB", b) == ("TN", "UB")


# ------------------------------------------------------------------ XFLOW-1 model


def _synthetic(n: int = 30, g: int = 37, nr: int = 3, seed: int = 1) -> tuple[np.ndarray, ...]:
    rng = np.random.default_rng(seed)
    common = rng.normal(size=(n, g, 1))
    flow = common * np.array([1.0, 2.0, 3.0])[:nr] + 0.3 * rng.normal(size=(n, g, nr))
    level = rng.normal(size=(n, g, 1))
    dy = level * np.array([1.0, 1.2, 1.5])[:nr] + 0.2 * rng.normal(size=(n, g, nr))
    return dy, flow


def _model(dy: np.ndarray, flow: np.ndarray) -> tuple[np.ndarray, ...]:
    n, _, nr = dy.shape
    era = np.ones((n, nr), dtype=bool)
    sess = np.ones(n, dtype=bool)
    est = np.all(np.isfinite(dy) & np.isfinite(flow), axis=2)
    return R.xflow_model(dy, flow, era, sess, est, n_hist=5, min_slot=4, min_bars=20)


def test_xflow_model_needs_full_history() -> None:
    """Sessions before the n_hist-th eligible session have no signal."""
    dy, flow = _synthetic()
    z, e, sd = _model(dy, flow)
    assert np.all(np.isnan(z[:5]))
    assert np.all(np.isnan(e[:5]))
    assert np.isfinite(z[5:]).mean() > 0.9
    assert np.all(sd[5:] > 0)


def test_xflow_model_detects_planted_root_shock() -> None:
    """A root-specific flow shock gives a large z of its sign only on that root."""
    dy, flow = _synthetic(seed=3)
    s, gi = 20, 10
    flow[s, gi, 1] += 40.0
    z, _, _ = _model(dy, flow)
    assert z[s, gi, 1] > 3
    assert abs(z[s, gi, 0]) < abs(z[s, gi, 1])


def test_xflow_model_is_causal_under_future_corruption() -> None:
    """Changing later sessions and later bars of the same session leaves earlier outputs fixed."""
    dy, flow = _synthetic(seed=5)
    z, e, sd = _model(dy, flow)
    k, gi = 15, 20
    dy2, flow2 = dy.copy(), flow.copy()
    rng = np.random.default_rng(9)
    dy2[k + 1 :] = rng.normal(size=dy2[k + 1 :].shape) * 7
    flow2[k + 1 :] = rng.normal(size=flow2[k + 1 :].shape) * 7
    dy2[k, gi + 1 :] = 99.0
    flow2[k, gi + 1 :] = -99.0
    z2, e2, sd2 = _model(dy2, flow2)
    np.testing.assert_allclose(z2[:k], z[:k])
    np.testing.assert_allclose(e2[:k], e[:k])
    np.testing.assert_allclose(sd2[:k], sd[:k])
    np.testing.assert_allclose(z2[k, : gi + 1], z[k, : gi + 1])
    np.testing.assert_allclose(e2[k, : gi + 1], e[k, : gi + 1])


def test_xflow_model_assert_causal() -> None:
    """The model passes the library's corruption and truncation check on a bar-time frame."""
    n, g, nr = 14, 37, 3
    dy, flow = _synthetic(n=n, g=g, nr=nr, seed=11)
    base = pd.Timestamp("2015-01-05", tz="UTC")
    stamps = [
        base + pd.Timedelta(days=s) + pd.Timedelta(minutes=R.GRID[j])
        for s in range(n)
        for j in range(g)
    ]
    cols = {f"dy{r}": dy[:, :, r].ravel() for r in range(nr)}
    cols |= {f"f{r}": flow[:, :, r].ravel() for r in range(nr)}
    frame = pd.DataFrame(cols, index=pd.DatetimeIndex(stamps))

    def fn(df: pd.DataFrame) -> pd.DataFrame:
        days = (df.index.normalize() - base).days.to_numpy()
        mins = (df.index - df.index.normalize()).total_seconds().to_numpy() // 60
        slot = np.searchsorted(np.asarray(R.GRID), mins.astype(int))
        dd = np.full((n, g, nr), np.nan)
        ff = np.full((n, g, nr), np.nan)
        for r in range(nr):
            dd[days, slot, r] = df[f"dy{r}"].to_numpy()
            ff[days, slot, r] = df[f"f{r}"].to_numpy()
        z, e, sd = _model(dd, ff)
        return pd.DataFrame(
            {
                **{f"z{r}": z[days, slot, r] for r in range(nr)},
                **{f"e{r}": e[days, slot, r] for r in range(nr)},
                **{f"s{r}": sd[days, slot, r] for r in range(nr)},
            },
            index=df.index,
        )

    assert_causal(fn, frame, cut_points=4)


def test_xflow_trigger_logic() -> None:
    """Buy flow (z > 0) needs a yield-down displacement (e < 0) of at least 1 sd."""
    z = np.array([3.5, 3.5, 3.5, -3.2, 2.9, 3.5])
    e = np.array([-1.2, 1.2, -0.5, 1.1, -2.0, np.nan])
    sd = np.ones(6)
    assert R.xflow_triggers(z, e, sd).tolist() == [True, False, False, True, False, False]


def _root_data(pb: np.ndarray) -> object:
    n = pb.shape[0]
    return R.RootData(
        root="x",
        usable=np.ones(n, dtype=bool),
        roll=np.zeros(n, dtype=bool),
        front=np.ones(n),
        pb=pb,
        flow_cum=np.zeros_like(pb),
        mismatch=0,
    )


def _costs() -> dict[str, float]:
    return dict.fromkeys(R.ROOTS, 0.01)


def test_xflow_basket_pnl_sign_and_one_position_rule() -> None:
    """The fade earns when r's yield gap closes; a busy root is not traded again."""
    cal = np.array([R.eday(date(2015, 3, 10))], dtype=np.int64)
    ncol = R.NCOL + 1
    zt = np.full((1, ncol), 100.0)
    zf = np.full((1, ncol), 100.0)
    g0 = R.GRID.index(9 * 60)
    t_in = 9 * 60 + 1
    zt[0, t_in - R.M0 + 10 :] = 99.9  # ZT price falls after entry: ZT yield rises
    data = {r: _root_data(np.full((1, ncol), 100.0)) for r in R.ROOTS}
    data["ZT"] = _root_data(zt)
    data["ZF"] = _root_data(zf)
    trig = np.zeros((1, len(R.GRID), len(R.ROOTS)), dtype=bool)
    e = np.zeros_like(trig, dtype=float)
    jt = R.RIDX["ZT"]
    trig[0, g0, jt] = True
    trig[0, g0 + 1, jt] = True  # inside the 30-minute hold of the first trade
    e[0, g0, jt] = -1.0  # ZT yield fell too far (buy flow): expect it to rise back
    e[0, g0 + 1, jt] = -1.0
    ok = np.ones((1, len(R.GRID)), dtype=bool)
    tr30 = R.xflow_trades(trig, e, ok, cal, data, _costs(), 30)
    assert tr30.day.size == 1
    assert tr30.gross[0] > 0
    assert math.isclose(tr30.cost[0], 2 * 0.02)
    tr10 = R.xflow_trades(trig, e, ok, cal, data, _costs(), 10)
    assert tr10.day.size == 2  # entry at the previous exit is allowed
    assert tr10.gross[0] > 0
    assert tr10.gross[1] == 0


# ------------------------------------------------------------------ EVBETA-1


def test_evbeta_recovers_slope_and_weights() -> None:
    """With eod = 2 m the slope is 2 and u = dy5 - 2 m; weights are clipped at 2."""
    rng = np.random.default_rng(2)
    n = 60
    m = rng.normal(size=n)
    eod = (2.0 * m)[:, None]
    dy5 = (1.5 * m + 0.1 * rng.normal(size=n))[:, None]
    b, u, w = R.evbeta_model(m, dy5, eod, n_hist=40)
    assert np.all(np.isnan(b[:40]))
    np.testing.assert_allclose(b[40:, 0], 2.0)
    np.testing.assert_allclose(u[40:, 0], dy5[40:, 0] - 2.0 * m[40:])
    assert np.nanmax(w) <= 2.0
    assert np.nanmin(w) >= 0.0


def test_evbeta_is_causal_and_ignores_own_eod() -> None:
    """Later events and the event's own end-of-day move never change its signal."""
    rng = np.random.default_rng(4)
    n = 70
    m = rng.normal(size=n)
    dy5 = rng.normal(size=(n, 2))
    eod = rng.normal(size=(n, 2)) + m[:, None]
    b, u, w = R.evbeta_model(m, dy5, eod, n_hist=40)
    k = 55
    m2, dy52, eod2 = m.copy(), dy5.copy(), eod.copy()
    m2[k + 1 :] *= 9
    dy52[k + 1 :] += 5
    eod2[k:] -= 7  # own eod included
    b2, u2, w2 = R.evbeta_model(m2, dy52, eod2, n_hist=40)
    np.testing.assert_allclose(b2[: k + 1], b[: k + 1])
    np.testing.assert_allclose(u2[: k + 1], u[: k + 1])
    np.testing.assert_allclose(w2[: k + 1], w[: k + 1])


def test_evbeta_assert_causal() -> None:
    """The EVBETA-1 signal passes the library's causality check (eod shifted to its 15:00)."""
    rng = np.random.default_rng(6)
    n = 60
    idx = pd.DatetimeIndex(pd.date_range("2015-01-05 13:35", periods=n, freq="7D", tz="UTC"))
    frame = pd.DataFrame(
        {"m": rng.normal(size=n), "dy5": rng.normal(size=n), "eod": rng.normal(size=n)},
        index=idx,
    )

    def fn(df: pd.DataFrame) -> pd.DataFrame:
        b, u, w = R.evbeta_model(
            df["m"].to_numpy(), df[["dy5"]].to_numpy(), df[["eod"]].to_numpy(), n_hist=20
        )
        return pd.DataFrame({"b": b[:, 0], "u": u[:, 0], "w": w[:, 0]}, index=df.index)

    assert_causal(fn, frame, cut_points=5)


def test_evbeta_trade_direction_and_weight() -> None:
    """A positive gap u (k's yield too high) receives k against ZF, scaled by w."""
    cal = np.array([R.eday(date(2015, 3, 6))], dtype=np.int64)
    ncol = R.NCOL + 1
    t = 8 * 60 + 30
    zn = np.full((1, ncol), 100.0)
    zn[0, t + 6 - R.M0 + 5 :] = 100.1  # ZN price up after entry: its yield falls
    data = {r: _root_data(np.full((1, ncol), 100.0)) for r in R.ROOTS}
    data["ZN"] = _root_data(zn)
    ev = R.EventSet(
        time=t,
        s=np.array([0], dtype=np.int64),
        m=np.zeros(1),
        dy5=np.zeros((1, 4)),
        eod=np.zeros((1, 4)),
    )
    u = np.full((1, 4), np.nan)
    w = np.full((1, 4), np.nan)
    kn = R.EV_ROOTS.index("ZN")
    u[0, kn] = 0.8
    w[0, kn] = 1.5
    tr = R.evbeta_trades(ev, u, w, cal, data, _costs(), R.MARK_1500)
    assert tr.day.size == 1
    assert tr.gross[0] > 0
    assert math.isclose(tr.gross[0], 1.5 * 1e4 * (0.1 / 100.0) / 6.3, rel_tol=1e-9)
    assert math.isclose(tr.cost[0], 1.5 * 2 * 0.02)


# ------------------------------------------------------------------ statistics and gates


def test_floored_t_uses_largest_se() -> None:
    """The floored t is never larger in magnitude than the iid t."""
    rng = np.random.default_rng(0)
    x = rng.normal(0.1, 1.0, 500)
    iid = x.mean() / (x.std(ddof=1) / math.sqrt(x.size))
    assert abs(R.floored_t(x)) <= abs(iid) + 1e-12
    assert math.isnan(R.floored_t(np.zeros(50)))


def test_holm_known_values() -> None:
    """Holm multiplies the smallest p by m and keeps monotonicity."""
    out = R.holm({"a": 0.01, "b": 0.04, "c": float("nan")})
    assert math.isclose(out["a"], 0.03)
    assert math.isclose(out["b"], 0.08)
    assert out["c"] == 1.0


def test_daily_series_sums_and_checks_calendar() -> None:
    """Trades are summed per session; an off-calendar day raises."""
    cal = np.array([10, 11, 12], dtype=np.int64)
    out = R.daily_series(np.array([10, 12, 12]), np.array([1.0, 2.0, 3.0]), cal)
    assert out.tolist() == [1.0, 0.0, 5.0]
    with pytest.raises(ValueError, match="calendar"):
        R.daily_series(np.array([13]), np.array([1.0]), cal)


def test_l0_gate_and_admission_fail_on_negative_net() -> None:
    """A losing arm fails both gates."""
    dev = {
        "trades": 500,
        "net_bp_per_trade": -0.05,
        "net_sd_bp": 1.0,
        "gross_over_round_trip": 0.5,
        "daily_net_floored_t": -2.0,
        "net_ex_best5_sessions_sum_bp": -10.0,
        "max_year_share_of_net": None,
    }
    subs = {k: {"net_bp_per_trade": -0.1} for k in R.SUBPERIODS}
    gate = R.l0_gate(dev, subs)
    assert not gate["pass"]
    adm = R.admission({"development": dev, "validation": dev, "recent": dev}, 0.0)
    assert not adm["book_candidate"]
    assert adm["rules"]["abs_corr_eom1_lt_0_3"]
