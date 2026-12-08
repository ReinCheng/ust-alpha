from datetime import date

import numpy as np
import pandas as pd
import pytest

from tests.screen._helpers import NY, leg, mark_times, sessions
from ustalpha.screen.engine import (
    decision_times,
    execution_index,
    simulate,
    stir_pack,
    treasury,
)
from ustalpha.screen.windows import HoldoutSealedError

ZN = {"ZN": treasury("ZN")}


def ny(ts: str) -> pd.Timestamp:
    return pd.Timestamp(ts, tz=NY)


# ------------------------------------------------------------------ execution clock


def test_decision_before_15_trades_same_session_after_trades_next():
    days = sessions(3)  # 2015-03-02 .. 03-04
    marks = mark_times(days)
    t = pd.DatetimeIndex(
        [
            ny("2015-03-02 14:00"),
            ny("2015-03-02 15:30"),
            ny("2015-03-02 15:00"),
            ny("2015-03-04 16:00"),
        ]
    )
    ns, _ = decision_times(t)
    assert execution_index(marks, ns).tolist() == [0, 1, 1, 3]  # 15:00 itself is not "after"


def test_date_label_means_end_of_new_york_day():
    days = sessions(3)
    ns, labels = decision_times(pd.Index([days[0]]))
    assert labels == [days[0]]
    assert pd.Timestamp(ns[0], tz="UTC") == ny("2015-03-03 00:00")
    assert execution_index(mark_times(days), ns).tolist() == [1]


def test_naive_timestamps_with_time_are_refused():
    with pytest.raises(ValueError, match="tz-aware"):
        decision_times(pd.DatetimeIndex(["2015-03-02 14:00"]))


def test_signal_after_15_trades_next_session_in_simulation():
    days = sessions(4)
    m = {"ZN": leg(days, [np.nan, 1.0, 2.0, 4.0])}
    # known at 15:30 on day 0 -> held after day 1's mark -> earns days 2 and 3
    target = pd.DataFrame({"ZN": [1.0]}, index=pd.DatetimeIndex([ny("2015-03-02 15:30")]))
    sim = simulate(target, ZN, sample="development", marks=m)
    assert sim.daily["units_ZN"].tolist() == [0.0, 1.0, 1.0, 0.0]
    assert sim.daily["gross_bp"].tolist() == [0.0, 0.0, 2.0, 4.0]
    # the same decision at 14:00 is held after day 0's mark and also earns day 1
    early = target.set_axis(pd.DatetimeIndex([ny("2015-03-02 14:00")]))
    sim = simulate(early, ZN, sample="development", marks=m)
    assert sim.daily["gross_bp"].tolist() == [0.0, 1.0, 2.0, 4.0]


def test_last_decision_per_mark_wins_and_positions_persist():
    days = sessions(4)
    m = {"ZN": leg(days, [np.nan, 1.0, 1.0, 1.0])}
    t = pd.DatetimeIndex([ny("2015-03-02 09:00"), ny("2015-03-02 10:00")])
    sim = simulate(pd.DataFrame({"ZN": [1.0, -2.0]}, index=t), ZN, sample="development", marks=m)
    assert sim.daily["units_ZN"].tolist() == [-2.0, -2.0, -2.0, 0.0]


# ------------------------------------------------------------------ P&L sign, spreads, costs


@pytest.mark.parametrize(("units", "sign"), [(1.0, 1.0), (-1.0, -1.0)])
def test_long_and_short_pnl_sign(units, sign):
    days = sessions(3)
    m = {"ZN": leg(days, [np.nan, 2.0, 3.0], cost=0.0)}  # long_ret > 0: price up / yields down
    target = pd.DataFrame({"ZN": [units]}, index=pd.Index([date(2015, 2, 27)]))
    sim = simulate(target, ZN, sample="development", marks=m)
    assert sim.daily["gross_bp"].sum() == pytest.approx(sign * 5.0)
    assert sim.trades["direction"].tolist() == [int(sign)]


def test_dv01_neutral_spread_earns_only_the_relative_move():
    days = sessions(3)
    legs = {"ZN": treasury("ZN"), "ZF": treasury("ZF")}
    target = pd.DataFrame({"ZN": [1.0], "ZF": [-1.0]}, index=pd.Index([date(2015, 2, 27)]))
    parallel = {
        "ZN": leg(days, [np.nan, 3.0, -2.0], cost=0),
        "ZF": leg(days, [np.nan, 3.0, -2.0], cost=0),
    }
    sim = simulate(target, legs, sample="development", marks=parallel)
    assert np.allclose(sim.daily["gross_bp"], 0.0)
    twist = {
        "ZN": leg(days, [np.nan, 3.0, 0.0], cost=0),
        "ZF": leg(days, [np.nan, 1.0, 0.0], cost=0),
    }
    sim = simulate(target, legs, sample="development", marks=twist)
    assert sim.daily["gross_bp"].sum() == pytest.approx(2.0)
    assert sim.daily["gross_bp_ZN"].sum() == pytest.approx(3.0)
    assert sim.daily["gross_bp_ZF"].sum() == pytest.approx(-1.0)
    assert sim.trades["signs"].tolist() == ["ZN:+,ZF:-"]


def test_cost_is_charged_on_abs_change_in_units():
    days = sessions(5)
    m = {"ZN": leg(days, [np.nan, 0.0, 0.0, 0.0, 0.0], cost=0.1)}
    labels = pd.Index([date(2015, 2, 27), *days[:3]])
    target = pd.DataFrame({"ZN": [1.0, 3.0, -1.0, 0.0]}, index=labels)
    sim = simulate(target, ZN, sample="development", marks=m)
    # units after marks: 1, 3, -1, 0, 0 -> orders 1, 2, 4, 1, 0
    assert sim.daily["units_ZN"].tolist() == [1.0, 3.0, -1.0, 0.0, 0.0]
    assert sim.daily["cost_bp"].tolist() == pytest.approx([0.1, 0.2, 0.4, 0.1, 0.0])
    assert sim.daily["turnover_units"].tolist() == pytest.approx([1, 2, 4, 1, 0])


def test_roll_is_one_exit_and_one_entry_order():
    days = sessions(5)
    roll = [0.0, 0.0, 1.0, 0.0, 0.0]
    m = {"ZN": leg(days, [np.nan, 1.0, 1.0, 1.0, 1.0], roll=roll, cost=0.1)}
    target = pd.DataFrame({"ZN": [2.0]}, index=pd.Index([date(2015, 2, 27)]))
    sim = simulate(target, ZN, sample="development", marks=m)
    # enter 2 at day 0; roll at day 2 (exit 2 + enter 2); close 2 at the last mark
    assert sim.daily["cost_bp"].tolist() == pytest.approx([0.2, 0.0, 0.4, 0.0, 0.2])
    assert sim.roll_orders == 1
    assert sim.daily["roll_units"].tolist() == pytest.approx([0, 0, 4, 0, 0])
    assert len(sim.trades) == 1  # a roll does not end a trade
    # resizing on the roll mark: exit 2 old, enter 1 new
    target2 = pd.DataFrame({"ZN": [2.0, 1.0]}, index=pd.Index([date(2015, 2, 27), days[1]]))
    sim2 = simulate(target2, ZN, sample="development", marks=m)
    assert sim2.daily["cost_bp"].iloc[2] == pytest.approx(0.3)


def test_partial_pack_reform_charges_only_replaced_legs():
    days = sessions(4)
    m = {"reds": leg(days, [np.nan, 0.0, 0.0, 0.0], roll=[0.0, 0.25, 0.0, 0.0], cost=0.3)}
    target = pd.DataFrame({"reds": [4.0]}, index=pd.Index([date(2015, 2, 27)]))
    sim = simulate(target, {"reds": stir_pack(5, 8)}, sample="development", marks=m)
    assert sim.daily["cost_bp"].iloc[1] == pytest.approx(0.3 * 0.25 * 8)
    assert sim.cost_id == "tick-v1"


def test_missing_return_contributes_zero_and_window_closes_flat():
    days = sessions(4)
    m = {"ZN": leg(days, [np.nan, 1.0, np.nan, 2.0], cost=0.0)}
    target = pd.DataFrame({"ZN": [1.0]}, index=pd.Index([date(2015, 2, 27)]))
    sim = simulate(target, ZN, sample="development", marks=m)
    assert sim.daily["gross_bp"].tolist() == [0.0, 1.0, 0.0, 2.0]
    assert sim.daily["units_ZN"].iloc[-1] == 0.0


# ------------------------------------------------------------------ trades


def test_trades_split_on_sign_change_and_reconcile():
    days = sessions(7)
    rng = np.random.default_rng(1)
    ret = [np.nan, *rng.normal(0, 1, 6)]
    m = {"ZN": leg(days, ret, cost=0.1)}
    labels = pd.Index([date(2015, 2, 27), days[0], days[1], days[2], days[3]])
    target = pd.DataFrame({"ZN": [1.0, 2.0, -1.0, 0.0, 1.0]}, index=labels)
    sim = simulate(target, ZN, sample="development", marks=m)
    t = sim.trades
    assert t["direction"].tolist() == [1, -1, 1]
    assert t["entry"].tolist() == [days[0], days[2], days[4]]
    assert t["exit"].tolist() == [days[2], days[3], days[6]]
    assert t["net_bp"].sum() == pytest.approx(sim.daily["net_bp"].sum())
    assert t["gross_bp"].sum() == pytest.approx(sim.daily["gross_bp"].sum())
    # the flip at day 2 (2 -> -1, 3 orders) splits 2:1 between the trades
    flip = 0.1 * 3
    assert t["cost_bp"].iloc[0] == pytest.approx(0.1 + 0.1 + flip * 2 / 3)
    assert t["rt_bp"].tolist() == pytest.approx([0.2, 0.2, 0.2])


# ------------------------------------------------------------------ guards


def test_target_in_holdout_raises():
    days = sessions(3)
    target = pd.DataFrame({"ZN": [1.0]}, index=pd.Index([date(2023, 1, 3)]))
    with pytest.raises(HoldoutSealedError):
        simulate(target, ZN, sample="validation", marks={"ZN": leg(days, [np.nan, 0, 0])})


def test_columns_must_match_legs_and_values_be_finite():
    days = sessions(3)
    m = {"ZN": leg(days, [np.nan, 0, 0])}
    with pytest.raises(ValueError, match="columns"):
        simulate(pd.DataFrame({"ZF": [1.0]}, index=[days[0]]), ZN, sample="development", marks=m)
    with pytest.raises(ValueError, match="finite"):
        simulate(pd.DataFrame({"ZN": [np.nan]}, index=[days[0]]), ZN, sample="development", marks=m)


def test_unsupported_treasury_root_is_refused():
    with pytest.raises(ValueError, match="desk-v1"):
        treasury("TWE")
