from dataclasses import replace
from datetime import date

import pandas as pd
import pytest

from ustalpha.combo.replay import (
    CalendarHold,
    Fill,
    Price,
    SessionMark,
    planned_size_usd,
    reconcile_windows,
    replay,
)
from ustalpha.eval.desk_cost import DeskCost

JAN_2, JAN_3, JAN_4, JAN_5 = (date(2024, 1, day) for day in (2, 3, 4, 5))
MAR, JUN = "ZNH2024", "ZNM2024"
COST = DeskCost(
    name="synthetic", root="ZN", c1_bp=0.02, c2_bp_per_k=0.005, dv01_min_k=0.0, dv01_max_k=10.0
)


def ts(day, *, hour=20, minute=0):
    return pd.Timestamp(day, tz="UTC") + pd.Timedelta(hours=hour, minutes=minute)


def mark(day, **prices):
    return SessionMark(
        day=day,
        ts=ts(day),
        prices={
            contract: Price(points=points, available_at=ts(day))
            for contract, points in prices.items()
        },
    )


def open_fill(trade, day, price, dv01=1500, *, rule="FOMC", contract=MAR, clock=None):
    when = clock if clock is not None else ts(day)
    return Fill(
        trade_id=trade,
        rule_id=rule,
        root="ZN",
        contract=contract,
        day=day,
        decision_ts=when,
        fill_ts=when,
        action="open",
        signed_dv01_usd=dv01,
        price=Price(points=price, available_at=when),
        duration_years=1.0,
    )


def close_fill(entry, day, price, *, clock=None):
    when = clock if clock is not None else ts(day)
    return replace(
        entry,
        day=day,
        fill_ts=when,
        action="close",
        signed_dv01_usd=-entry.signed_dv01_usd,
        price=Price(points=price, available_at=when),
    )


def test_calendar_size_uses_overlaps_known_at_entry():
    first = CalendarHold(trade_id="FOMC", entry_day=JAN_2, exit_day=JAN_4)
    second = CalendarHold(trade_id="EOM", entry_day=JAN_4, exit_day=JAN_5, cancelled_at=ts(JAN_3))
    schedule = (first, second)
    assert planned_size_usd(first, schedule, ts(JAN_2)) == 1500
    assert planned_size_usd(first, schedule, ts(JAN_3)) == 3000
    with pytest.raises(ValueError, match="was not on the calendar"):
        planned_size_usd(second, schedule, ts(JAN_4))
    later_announcement = replace(second, cancelled_at=None, announced_at=ts(JAN_3))
    assert planned_size_usd(first, (first, later_announcement), ts(JAN_2)) == 3000
    assert planned_size_usd(later_announcement, (first, later_announcement), ts(JAN_4)) == 1500


def test_same_contract_netting_only_nets_simultaneous_changes():
    first = open_fill("first", JAN_2, 100)
    second = open_fill("second", JAN_3, 101, rule="EOM")
    fills = [close_fill(second, JAN_4, 102), second, close_fill(first, JAN_3, 101), first]
    marks = [mark(JAN_2, **{MAR: 100}), mark(JAN_3, **{MAR: 101}), mark(JAN_4)]
    sleeve = replay(fills, marks, {"ZN": COST})
    netted = replay(fills, marks, {"ZN": COST}, net_roots=frozenset({"ZN"}))
    assert [o.signed_dv01_usd for o in sleeve.orders] == [1500, -1500, 1500, -1500]
    assert [o.signed_dv01_usd for o in netted.orders] == [1500, -1500]
    assert [o.gross_dv01_usd for o in netted.orders] == [1500, 0]
    assert sum(t.gross_usd for t in netted.trades) == sum(t.gross_usd for t in sleeve.trades)
    assert sum(t.cost_usd for t in netted.trades) == pytest.approx(
        sum(t.cost_usd for t in sleeve.trades) / 2
    )


def test_same_direction_batch_costs_the_aggregate_size():
    left = open_fill("left", JAN_2, 100)
    right = open_fill("right", JAN_2, 100, rule="EOM")
    exits = [close_fill(fill, JAN_3, 101) for fill in (left, right)]
    result = replay(
        [left, right, *exits],
        [mark(JAN_2, **{MAR: 100}), mark(JAN_3)],
        {"ZN": COST},
        net_roots=frozenset({"ZN"}),
    )
    assert [o.signed_dv01_usd for o in result.orders] == [3000, -3000]
    expected = 3000 * COST.order_cost_bp(3.0)
    assert [o.cost_usd for o in result.orders] == [expected, expected]
    assert [trade.cost_usd for trade in result.trades] == [expected, expected]


def test_roll_uses_two_fills_and_no_price_splice():
    start = open_fill("trade", JAN_2, 100, 3000)
    rolled = open_fill("trade", JAN_3, 120, 3000, contract=JUN)
    result = replay(
        [start, rolled, close_fill(start, JAN_3, 101), close_fill(rolled, JAN_5, 122.4)],
        [
            mark(JAN_2, **{MAR: 100}),
            mark(JAN_3, **{JUN: 120}),
            mark(JAN_4, **{JUN: 121.2}),
            mark(JAN_5),
        ],
        {"ZN": COST},
        net_roots=frozenset({"ZN"}),
    )
    assert [(order.contract, order.gross_dv01_usd) for order in result.orders] == [
        (MAR, 3000),
        (MAR, 0),
        (JUN, 3000),
        (JUN, 0),
    ]
    assert result.trades[0].gross_usd == pytest.approx(900_000)
    assert result.trades[0].cost_usd == pytest.approx(4 * 3000 * COST.order_cost_bp(3.0))
    assert result.trades[0].error_bp <= 1e-9


def test_missing_mark_carries_only_the_last_known_price():
    entry = open_fill("trade", JAN_2, 100)
    fills = [entry, close_fill(entry, JAN_5, 103)]
    marks = [mark(JAN_2, **{MAR: 100}), mark(JAN_3), mark(JAN_4, **{MAR: 102}), mark(JAN_5)]
    result = replay(fills, marks, {"ZN": COST})
    carried = next(leg for leg in result.legs if leg.carried)
    assert (carried.day, carried.price, carried.gross_usd) == (JAN_3, entry.price, 0)
    later = next(leg for leg in result.legs if leg.day == JAN_4)
    assert later.gross_usd == pytest.approx(300_000)
    future = replace(marks[1], prices=marks[2].prices)
    with pytest.raises(ValueError, match="off-clock mark"):
        replay(fills, [marks[0], future, *marks[2:]], {"ZN": COST})


def test_cross_window_marks_are_dated_and_trade_is_attributed_to_entry():
    entry = open_fill("trade", JAN_2, 100)
    result = replay(
        [entry, close_fill(entry, JAN_4, 103)],
        [mark(JAN_2, **{MAR: 100}), mark(JAN_3, **{MAR: 101}), mark(JAN_4)],
        {"ZN": COST},
    )
    totals = reconcile_windows(
        result, {JAN_2: "development", JAN_3: "development", JAN_4: "validation"}
    )
    assert list(totals) == ["development"]
    assert totals["development"].marked == totals["development"].exit_booked
    assert totals["development"].marked.gross_usd == pytest.approx(450_000)
    assert [(leg.day, leg.gross_usd) for leg in result.legs if leg.gross_usd] == [
        (JAN_3, 150_000),
        (JAN_4, 300_000),
    ]


def test_after_cutoff_exit_flows_to_next_daily_mark():
    entry = open_fill("trade", JAN_2, 100, -1500, clock=ts(JAN_2, hour=19, minute=55))
    exit_fill = close_fill(entry, JAN_2, 99, clock=ts(JAN_2, minute=5))
    result = replay([entry, exit_fill], [mark(JAN_2, **{MAR: 101}), mark(JAN_3)], {"ZN": COST})
    assert result.trades[0].exit_day == JAN_2
    assert [(leg.day, leg.gross_usd) for leg in result.legs if leg.gross_usd] == [
        (JAN_2, -150_000),
        (JAN_3, 300_000),
    ]
    assert result.trades[0].gross_usd == pytest.approx(150_000)


def test_gross_cap_breach_is_detected_after_open():
    first = open_fill("first", JAN_2, 100, 2000)
    opposite = open_fill("other", JAN_2, 100, -2000, rule="EOM")
    with pytest.raises(AssertionError, match="Sleeve gross DV01 4000 USD exceeds 3000 USD"):
        replay([first, opposite], [mark(JAN_2)], {"ZN": COST}, net_roots=frozenset({"ZN"}))
