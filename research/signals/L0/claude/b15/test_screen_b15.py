"""Known-answer tests of the L0 batch-15 screen (L3 ECON-1, L4 TFF-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b15 -q``. Synthetic data only.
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

from ustalpha.eval.lookahead import assert_causal


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b15.py")
    spec = importlib.util.spec_from_file_location("l0b15_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()


def _ns(ts: str) -> int:
    return int(pd.Timestamp(ts, tz="America/New_York").tz_convert("UTC").value)


# ---------------------------------------------------------------- entry clock


def test_mark_time_is_1500_new_york_in_both_dst_regimes() -> None:
    """15:00 New York is 19:00 UTC in EDT and 20:00 UTC in EST."""
    ns = M.ny_ns([date(2014, 7, 1), date(2014, 12, 1)])
    assert ns[0] == pd.Timestamp("2014-07-01 19:00", tz="UTC").value
    assert ns[1] == pd.Timestamp("2014-12-01 20:00", tz="UTC").value


def test_entry_is_first_mark_strictly_after_availability() -> None:
    """Friday 15:30 release -> Monday mark; an input at exactly 15:00 -> the next session."""
    days = [date(2014, 6, 12), date(2014, 6, 13), date(2014, 6, 16), date(2014, 6, 17)]
    marks = M.ny_ns(days)
    avail = [
        _ns("2014-06-13 15:30"),  # COT release Friday 15:30
        _ns("2014-06-13 15:00"),  # the Friday 15:00 mark itself
        _ns("2014-06-13 14:59"),  # one minute before the Friday mark
        _ns("2014-06-17 15:00"),  # the last mark: no entry inside the calendar
    ]
    got = M.entry_index(marks, avail)
    assert got.tolist() == [2, 2, 1, 4]


def test_asof_index_uses_only_rows_available_at_query() -> None:
    """A value available after the query time is not seen."""
    avail = np.array([10, 20, 30], dtype=np.int64)
    assert M.asof_index(avail, [5, 10, 29, 30, 99]).tolist() == [-1, 0, 1, 2, 2]


# ---------------------------------------------------------------- pillar z-scores


def test_pillar_z_known_answer() -> None:
    """The pillar is the change over c / sd of the last w changes (current included), clipped."""
    x = np.array([0.0, 1.0, 3.0, 4.0, 8.0, 9.0, 9.0])
    z = M.pillar_z(x, change=1, window=3, clip=10.0)
    # changes: nan, 1, 2, 1, 4, 1, 0
    ch = np.array([np.nan, 1, 2, 1, 4, 1, 0])
    assert np.isnan(z[:3]).all()
    for t in range(3, 7):
        sd = np.std(ch[t - 2 : t + 1], ddof=1)
        assert z[t] == pytest.approx(ch[t] / sd)


def test_pillar_z_clips_and_needs_full_windows() -> None:
    """Clipped at +-2; NaN until change + window - 1 observations exist."""
    rng = np.random.default_rng(3)
    x = np.r_[np.cumsum(rng.normal(0.0, 0.01, 30)), 100.0]
    z = M.pillar_z(x, change=1, window=20, clip=2.0)
    assert np.isnan(z[:20]).all()
    assert np.isfinite(z[20:]).all()
    assert z[-1] == 2.0
    assert np.nanmax(np.abs(z)) <= 2.0


def test_pillar_z_is_causal() -> None:
    """A pillar at t does not change when data after t change."""
    rng = np.random.default_rng(7)
    idx = pd.date_range("2012-01-02", periods=400, freq="D", tz="UTC")
    frame = pd.DataFrame({"x": np.cumsum(rng.normal(size=400))}, index=idx)

    def f(v: pd.DataFrame) -> pd.Series:
        return pd.Series(M.pillar_z(v["x"].to_numpy(), change=5, window=20), index=v.index)

    assert_causal(f, frame)


# ---------------------------------------------------------------- TFF crowding


def test_crowding_dv01_weighted_known_answer() -> None:
    """L = (net DV01 ZT + ZF - ZB - UB) / open-interest DV01 of the four roots."""
    long_c = {"ZT": 100.0, "ZF": 50.0, "ZB": 10.0, "UB": 0.0}
    short_c = {"ZT": 20.0, "ZF": 70.0, "ZB": 30.0, "UB": 5.0}
    oi = {"ZT": 1000.0, "ZF": 500.0, "ZB": 200.0, "UB": 100.0}
    dv = {"ZT": 40.0, "ZF": 45.0, "ZB": 200.0, "UB": 300.0}
    num = 80 * 40 + (-20) * 45 - (-20) * 200 - (-5) * 300
    den = 1000 * 40 + 500 * 45 + 200 * 200 + 100 * 300
    assert M.crowding(long_c, short_c, oi, dv) == pytest.approx(num / den)


def test_crowding_root_not_listed_counts_zero() -> None:
    """Before UB was listed only ZB stands on the long end."""
    long_c = {"ZT": 10.0, "ZF": 0.0, "ZB": 0.0}
    short_c = {"ZT": 0.0, "ZF": 0.0, "ZB": 10.0}
    oi = {"ZT": 100.0, "ZF": 100.0, "ZB": 100.0}
    dv = {"ZT": 1.0, "ZF": 1.0, "ZB": 2.0, "UB": 3.0}
    assert M.crowding(long_c, short_c, oi, dv) == pytest.approx((10 + 20) / (100 + 100 + 200))


def test_dv01_usd_per_contract() -> None:
    """Library DV01 in price bp per 100 par -> USD per contract (ZT face 200k, ZN 100k)."""
    assert M.dv01_usd("ZT", 1.9)[()] == pytest.approx(38.0)
    assert M.dv01_usd("ZN", 7.0)[()] == pytest.approx(70.0)


def test_decile_flags_include_current_value() -> None:
    """Top and bottom decile of the trailing window, the current report included."""
    v = np.r_[np.arange(10, dtype=float), 100.0, -100.0, 5.0]
    top, bot = M.decile_flags(v, window=10, q=0.1)
    assert not top[:9].any()
    assert top[9]  # 9 is the max of 0..9 and >= its 0.9 quantile
    assert top[10]
    assert bot[11]
    assert not top[12]
    assert not bot[12]


# ---------------------------------------------------------------- P&L sign and rolls


def _leg(root: str, close: list[float], inst: list[int], dv: float) -> object:
    n = len(close)
    return M.Leg(
        root=root,
        close=np.asarray(close, dtype=float),
        inst=np.asarray(inst, dtype=np.int64),
        dv01_bp=np.full(n, dv),
    )


def test_yield_change_sign() -> None:
    """A futures price rise is a yield fall."""
    assert M.yield_change_bp(100.0, 101.0, 6.0)[()] == pytest.approx(-100.0 / 6.0)


def test_flattener_earns_when_10y_yield_falls() -> None:
    """Long ZN / short ZT: ZN price up 0.5, ZT flat -> +0.5*100/dv bp."""
    zn = _leg("ZN", [120.0, 120.25, 120.5, 120.5], [1, 1, 1, 1], 7.0)
    zt = _leg("ZT", [108.0, 108.0, 108.0, 108.0], [2, 2, 2, 2], 1.9)
    cost = {"ZN": 0.0, "ZT": 0.0}
    b = M.run_pairs(
        long_leg=zn,
        short_leg=zt,
        entries=np.array([0]),
        sides=np.array([1]),
        hold=2,
        order_bp=cost,
        n=4,
    )
    assert b.trades["gross"].iloc[0] == pytest.approx(0.5 * 100 / 7.0)
    assert b.gross[1:3].sum() == pytest.approx(0.5 * 100 / 7.0)
    s = M.run_pairs(
        long_leg=zn,
        short_leg=zt,
        entries=np.array([0]),
        sides=np.array([-1]),
        hold=2,
        order_bp=cost,
        n=4,
    )
    assert s.trades["gross"].iloc[0] == pytest.approx(-0.5 * 100 / 7.0)


def test_pair_exits_before_a_roll_and_pays_both_legs() -> None:
    """Contract changes at index 2 -> exit at index 1; four orders charged."""
    zn = _leg("ZN", [120.0, 121.0, 90.0, 91.0], [1, 1, 3, 3], 7.0)
    zt = _leg("ZT", [108.0, 108.0, 108.0, 108.0], [2, 2, 2, 2], 1.9)
    b = M.run_pairs(
        long_leg=zn,
        short_leg=zt,
        entries=np.array([0]),
        sides=np.array([1]),
        hold=3,
        order_bp={"ZN": 0.01, "ZT": 0.02},
        n=4,
    )
    tr = b.trades.iloc[0]
    assert int(tr["exit"]) == 1
    assert tr["gross"] == pytest.approx(100 / 7.0)
    assert tr["cost"] == pytest.approx(0.06)
    assert b.rt == pytest.approx(0.06)


def test_rebalance_short_duration_earns_when_yields_rise() -> None:
    """Weight -0.5 (short ZN), price falls 1 point -> +0.5*100/dv; only the change is traded."""
    zn = _leg("ZN", [120.0, 119.5, 119.0, 119.0, 119.0], [1] * 5, 6.0)
    b = M.run_rebalance(
        leg=zn, entries=np.array([0, 2, 4]), weights=np.array([-0.5, -0.25, 0.0]), order_bp=0.1, n=5
    )
    g = b.trades["gross"].to_numpy()
    assert g[0] == pytest.approx(0.5 * 1.0 * 100 / 6.0)
    assert g[1] == pytest.approx(0.0)
    # orders: 0.5 at entry, 0.25 at the first rebalance; the last rebalance's period ends
    # beyond the calendar and is dropped, so the carried 0.25 closes there
    assert b.orders == pytest.approx(1.0)
    assert b.skipped["beyond_2018"] == 1


def test_rebalance_roll_forces_exit_and_full_reentry() -> None:
    """A roll inside a period exits there; the next rebalance re-enters the full position."""
    zn = _leg("ZN", [100.0, 101.0, 80.0, 81.0, 82.0, 83.0, 84.0], [1, 1, 2, 2, 2, 2, 2], 6.0)
    b = M.run_rebalance(
        leg=zn, entries=np.array([0, 3, 5]), weights=np.array([1.0, 1.0, 1.0]), order_bp=0.1, n=7
    )
    tr = b.trades
    assert tr["exit"].tolist()[:2] == [1, 5]
    assert tr["gross"].iloc[0] == pytest.approx(1.0 * 100 / 6.0)
    # orders: 1 in + 1 forced out, 1 in at index 3, carried at 5 unchanged, closed at 5
    assert b.orders == pytest.approx(4.0)
    assert math.isclose(float(b.net.sum()), float(tr["net"].sum()))


def test_last_same_contract() -> None:
    """Last index before the start contract stops being the front."""
    inst = np.array([1, 1, 1, 2, 2], dtype=np.int64)
    assert M.last_same_contract(inst, 0, 4) == 2
    assert M.last_same_contract(inst, 0, 1) == 1
    assert M.last_same_contract(inst, 3, 4) == 4


def test_nw_t_and_holm() -> None:
    """NW t of a constant-plus-noise series is positive; Holm is monotone."""
    rng = np.random.default_rng(1)
    x = 0.5 + rng.normal(size=500)
    assert M.nw_t(x) > 3
    h = M.holm({"a": 0.01, "b": 0.04, "c": 0.5})
    assert h == pytest.approx({"a": 0.03, "b": 0.08, "c": 0.5})
