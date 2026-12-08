"""Known-answer tests of the L0 batch-17 screen, cards N1-N5 (Claude agent C).

Run: ``uv run --locked pytest research/signals/L0/claude/b17a -q``. Synthetic data only.
"""

import importlib.util
import math
import sys
from datetime import date
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b17a.py")
    spec = importlib.util.spec_from_file_location("l0b17a_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()


def _ns(ts: str) -> int:
    return int(pd.Timestamp(ts, tz="America/New_York").tz_convert("UTC").value)


# ---------------------------------------------------------------- input timing


def test_mark_time_is_1500_new_york_in_both_dst_regimes() -> None:
    """15:00 New York is 19:00 UTC in EDT and 20:00 UTC in EST."""
    ns = M.ny_ns([date(2014, 7, 1), date(2014, 12, 1)])
    assert ns[0] == pd.Timestamp("2014-07-01 19:00", tz="UTC").value
    assert ns[1] == pd.Timestamp("2014-12-01 20:00", tz="UTC").value


def test_signal_from_a_sessions_own_mark_enters_next_session() -> None:
    """N1, N2, N3: an input public at a 15:00 mark trades at the following mark (R2)."""
    days = [date(2014, 6, 11), date(2014, 6, 12), date(2014, 6, 13), date(2014, 6, 16)]
    marks = M.ny_ns(days)
    assert M.entry_index(marks, marks).tolist() == [1, 2, 3, 4]


def test_auction_results_enter_the_same_days_mark_when_before_1500() -> None:
    """N5: results at 13:02 -> that day's mark; at 15:00 or later -> the next session."""
    days = [date(2014, 6, 11), date(2014, 6, 12)]
    marks = M.ny_ns(days)
    avail = [_ns("2014-06-11 13:02"), _ns("2014-06-11 11:32"), _ns("2014-06-11 15:00")]
    assert M.entry_index(marks, avail).tolist() == [0, 0, 1]


def test_stir_settlement_available_next_day_1300_enters_that_days_mark() -> None:
    """N4: a settlement of trade date d public d+1 13:00 New York enters at d+1's mark."""
    days = [date(2014, 6, 10), date(2014, 6, 11), date(2014, 6, 12)]
    marks = M.ny_ns(days)
    avail = pd.Series([pd.Timestamp("2014-06-11 17:00", tz="UTC")])  # 13:00 EDT
    assert M.entry_index(marks, M.utc_ns(avail)).tolist() == [1]


def test_asof_index_uses_only_rows_available_at_query() -> None:
    """A value available after the query time is not seen."""
    avail = np.array([10, 20, 30], dtype=np.int64)
    assert M.asof_index(avail, [5, 10, 29, 30, 99]).tolist() == [-1, 0, 1, 2, 2]


# ---------------------------------------------------------------- changes and rolls


def test_daily_changes_drop_a_change_across_a_roll() -> None:
    """Yield change uses the earlier session's DV01 and is NaN where the contract changes."""
    close = np.array([100.0, 100.5, 101.0, 99.0])
    inst = np.array([1, 1, 2, 2], dtype=np.int64)
    dv = np.array([5.0, 10.0, 8.0, 4.0])
    dy = M.daily_changes(close, inst, dv)
    assert math.isnan(dy[0])
    assert dy[1] == pytest.approx(-100 * 0.5 / 5.0)
    assert math.isnan(dy[2])
    assert dy[3] == pytest.approx(-100 * -2.0 / 8.0)


def test_last_same_contract() -> None:
    """The trade leaves at the last index before the contract changes."""
    inst = np.array([1, 1, 1, 2, 2], dtype=np.int64)
    assert M.last_same_contract(inst, 0, 4) == 2
    assert M.last_same_contract(inst, 3, 4) == 4
    assert M.last_same_contract(inst, 0, 1) == 1


# ---------------------------------------------------------------- N1 PCA fly


def _orthogonal_factors(n: int, sds: tuple[float, ...], seed: int = 1) -> np.ndarray:
    rng = np.random.default_rng(seed)
    x = rng.standard_normal((n, len(sds)))
    x -= x.mean(axis=0)
    q, _ = np.linalg.qr(x)
    return q * np.sqrt(n - 1) * np.asarray(sds)


def test_pca_fly_weights_recover_the_curvature_vector() -> None:
    """Exact orthogonal level, slope and curvature factors: PC3 = (1,-2,1) scaled to belly +1."""
    v = np.array([[1, 1, 1], [-1, 0, 1], [1, -2, 1]], dtype=float)
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    f = _orthogonal_factors(252, (10.0, 3.0, 1.0))
    dy = f @ v
    w = M.pca_fly_weights(dy, belly=1)
    assert w == pytest.approx([-0.5, 1.0, -0.5], abs=1e-9)
    dy_nan = dy.copy()
    dy_nan[:60, 0] = np.nan
    assert np.isnan(M.pca_fly_weights(dy_nan, belly=1)).all()  # fewer than 200 complete rows


def test_fly_z_known_answer() -> None:
    """Z-score of the last cumulative level against the window's levels; NaN changes count zero."""
    dy = np.array([[0.0, 1.0, 0.0], [0.0, np.nan, 0.0], [1.0, 2.0, 1.0], [0.0, 3.0, 0.0]])
    w = np.array([-0.5, 1.0, -0.5])
    lvl = np.cumsum([1.0, 0.0, 1.0, 3.0])
    assert M.fly_z(dy, w) == pytest.approx((lvl[-1] - lvl.mean()) / lvl.std(ddof=1))


def _fly_inputs(n: int = 420, seed: int = 3) -> tuple[np.ndarray, np.ndarray]:
    v = np.array([[1, 1, 1], [-1, 0, 1], [1, -2, 1]], dtype=float)
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    rng = np.random.default_rng(seed)
    f = rng.standard_normal((n, 3)) * np.array([10.0, 3.0, 1.0])
    f[:, 2] = np.cumsum(f[:, 2]) * 0.05 + f[:, 2]  # a persistent curvature component
    return f @ v, np.zeros((n, 3), dtype=np.int64)


def test_flypca_decisions_are_causal_and_enter_next_session() -> None:
    """Trades decided before session k are unchanged when data from k on is altered."""
    dy, inst = _fly_inputs()
    trades, _ = M.flypca_trades(dy, inst, belly=1)
    assert trades, "the synthetic path should trigger at least one trade"
    assert all(t.entry == t.decision + 1 for t in trades)
    assert all(t.decision >= M.PCA_N - 1 for t in trades)
    k = trades[len(trades) // 2].exit + 1
    dy2 = dy.copy()
    dy2[k:] = np.random.default_rng(9).standard_normal(dy2[k:].shape) * 50
    trades2, _ = M.flypca_trades(dy2, inst, belly=1)
    before = [t for t in trades if t.exit < k]
    assert trades2[: len(before)] == before


def test_flypca_side_and_exit_rules() -> None:
    """Entry at z >= 1.75 buys the belly; exits by target, stop, time (<= 20 sessions) or roll."""
    dy, inst = _fly_inputs()
    trades, _ = M.flypca_trades(dy, inst, belly=1)
    for t in trades:
        w = np.array(t.weights)
        z = M.fly_z(dy[t.decision - M.Z_N + 1 : t.decision + 1], w)
        assert abs(z) >= M.Z_IN
        assert t.side == (1 if z > 0 else -1)
        assert w[1] == pytest.approx(1.0)
        assert t.exit - t.entry <= M.FLY_HOLD
        if t.reason in {"target", "stop"}:
            ze = M.fly_z(dy[t.exit - M.Z_N : t.exit], w)
            assert abs(ze) <= M.Z_OUT or abs(ze) >= M.Z_STOP
    inst_roll = inst.copy()
    t0 = trades[0]
    inst_roll[t0.entry + 2 :, 2] = 7  # the UB leg rolls two sessions after entry
    tr_roll, _ = M.flypca_trades(dy, inst_roll, belly=1)
    assert tr_roll[0].entry == t0.entry
    assert tr_roll[0].exit == min(t0.exit, t0.entry + 1)


# ---------------------------------------------------------------- calendars and mappings


def test_last_session_of_week_handles_a_friday_holiday() -> None:
    """Thursday is the decision when Friday is not a session."""
    days = pd.DatetimeIndex(
        ["2014-07-01", "2014-07-02", "2014-07-03", "2014-07-07", "2014-07-11", "2014-07-14"]
    )
    assert M.last_session_of_week(days).tolist() == [False, False, True, False, True, True]


def test_no_stack_ignores_signals_entering_while_open() -> None:
    """A signal entering at or before the open trade's exit is ignored."""
    assert M.no_stack([10, 15, 30, 31, 52], [30, 35, 50, 51, 72]) == [0, 3, 4]


def test_reference_months_of_an_imm_period() -> None:
    """GE June 2014 (2014-06-18..2014-09-17): July, August, September (most days)."""
    got = M.reference_months(date(2014, 6, 18), date(2014, 9, 17))
    assert got == [date(2014, 7, 1), date(2014, 8, 1), date(2014, 9, 1)]
    got = M.reference_months(date(2017, 3, 15), date(2017, 6, 21))
    assert got == [date(2017, 4, 1), date(2017, 5, 1), date(2017, 6, 1)]


def test_reference_months_tie_goes_to_later_month() -> None:
    """Equal day counts in the first and last month pick the later month."""
    got = M.reference_months(date(2021, 1, 17), date(2021, 4, 16))  # 15 days each end
    assert got == [date(2021, 2, 1), date(2021, 3, 1), date(2021, 4, 1)]


def test_z_including_and_z_previous() -> None:
    """Rolling z with and without the current value."""
    x = np.array([1.0, 2.0, 4.0, 7.0, 11.0])
    zi = M.z_including(x, 3)
    assert np.isnan(zi[:2]).all()
    w = x[2:5]
    assert zi[4] == pytest.approx((11 - w.mean()) / w.std(ddof=1))
    zp = M.z_previous(x, 3)
    assert np.isnan(zp[:3]).all()
    prev = x[1:4]
    assert zp[4] == pytest.approx((11 - prev.mean()) / prev.std(ddof=1))


def test_stir_order_cost_matches_batch_13_round_trip() -> None:
    """A USD 3k DV01 red pack at 0.005 ticks: 0.30 bp per order, 0.60 bp round trip."""
    assert M.stir_order_bp([0.005] * 4) == pytest.approx(0.30)
    assert M.stir_order_bp([0.0025] * 4) == pytest.approx(0.175)


# ---------------------------------------------------------------- engine and statistics


def _leg(root: str, close: list[float], inst: list[int], dv: float = 5.0) -> object:
    n = len(close)
    return M.Leg(
        root=root,
        close=np.asarray(close, float),
        inst=np.asarray(inst, np.int64),
        dv01_bp=np.full(n, dv),
    )


def test_run_legs_curve_pnl_costs_roll_and_window_end() -> None:
    """Steepener P&L = dy(long-end) - dy(front); costs at entry and exit; rolls cut the trade."""
    zt = _leg("ZT", [100, 100.05, 100.10, 100.10, 100.10, 100.1], [1, 1, 1, 1, 2, 2])
    zn = _leg("ZN", [120, 119.95, 119.90, 119.90, 119.90, 119.9], [1, 1, 1, 1, 1, 1])
    legs = {"ZT": zt, "ZN": zn}
    order = {"ZT": 0.01, "ZN": 0.02}
    specs = [
        M.Spec(decision=0, entry=1, exit=5, side=-1, legs=(("ZT", 1.0), ("ZN", -1.0))),
        M.Spec(decision=4, entry=5, exit=9, side=-1, legs=(("ZT", 1.0), ("ZN", -1.0))),
    ]
    book = M.run_legs(specs, legs, order, 6)
    assert len(book.trades) == 1
    assert book.skipped["beyond_data"] == 1
    t = book.trades.iloc[0]
    assert int(t["exit"]) == 3  # ZT rolls at index 4
    dy_zt = -100 * 0.05 / 5.0
    dy_zn = -100 * -0.05 / 5.0
    assert t["gross"] == pytest.approx(-dy_zt + dy_zn)
    assert t["cost"] == pytest.approx(2 * (0.01 + 0.02))
    assert book.net.sum() == pytest.approx(t["net"])
    assert book.gross[2] == pytest.approx(-dy_zt + dy_zn)
    assert book.net[1] == pytest.approx(-0.03)


def test_run_legs_fly_wing_weights_scale_costs() -> None:
    """A leg of |w| units pays |w| times the 3k order cost."""
    a = _leg("ZF", [100.0] * 4, [1] * 4)
    b = _leg("ZN", [100.0] * 4, [1] * 4)
    book = M.run_legs(
        [M.Spec(decision=0, entry=1, exit=3, side=1, legs=(("ZF", -0.6), ("ZN", 1.0)))],
        {"ZF": a, "ZN": b},
        {"ZF": 0.01, "ZN": 0.02},
        4,
    )
    assert book.trades.iloc[0]["cost"] == pytest.approx(2 * (0.6 * 0.01 + 0.02))


def test_holm_and_year_share() -> None:
    """Holm step-down and the largest-year share."""
    assert M.holm({"a": 0.01, "b": 0.04}) == {"a": 0.02, "b": 0.04}
    s = pd.Series(
        [1.0, 3.0, -1.0], index=pd.DatetimeIndex(["2011-01-03", "2012-01-03", "2013-01-03"])
    )
    share, top = M.year_share(s)
    assert share == pytest.approx(1.0)
    assert top == 2012
    assert math.isnan(M.year_share(-s)[0])


def test_nw_t_of_constant_plus_noise() -> None:
    """NW t is the mean over its HAC standard error (white noise: close to the iid t)."""
    rng = np.random.default_rng(0)
    x = rng.standard_normal(5000) + 0.05
    iid = x.mean() / (x.std(ddof=0) / math.sqrt(len(x)))
    assert M.nw_t(x, lag=0) == pytest.approx(iid)
