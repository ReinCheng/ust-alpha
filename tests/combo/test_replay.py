from dataclasses import replace
from datetime import date

import pandas as pd
import pytest

from ustalpha.combo.replay import (
    CalendarHold,
    Fill,
    Price,
    SessionMark,
    calendar_reserve_usd,
    ofi_size_usd,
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


@pytest.mark.parametrize(("other_holds", "size"), [(0, 5000), (1, 3000), (2, 2000)])
def test_sized_calendar_orders_at_each_concurrency(other_holds, size):
    first = CalendarHold(trade_id="first", entry_day=JAN_2, exit_day=JAN_4)
    companions = tuple(
        CalendarHold(trade_id=f"other-{i}", entry_day=JAN_3, exit_day=JAN_5)
        for i in range(other_holds)
    )
    assert (
        planned_size_usd(
            first, (first, *companions), ts(JAN_2), cap_dv01_usd=6000, target_dv01_usd=5000
        )
        == size
    )


def test_calendar_reservation_uses_visible_peak_through_full_hold():
    first = CalendarHold(trade_id="first", entry_day=JAN_2, exit_day=JAN_4)
    second = CalendarHold(
        trade_id="second", entry_day=JAN_4, exit_day=JAN_5, announced_at=ts(JAN_3)
    )
    schedule = (first, second)
    sizing = {"cap_dv01_usd": 6000, "targets_dv01_usd": {"first": 5000, "second": 5000}}
    assert calendar_reserve_usd(JAN_2, (), ts(JAN_2), **sizing) == 0
    assert calendar_reserve_usd(JAN_2, schedule, ts(JAN_2), **sizing) == 5000
    assert calendar_reserve_usd(JAN_3, schedule, ts(JAN_3), **sizing) == 6000
    assert calendar_reserve_usd(JAN_4, schedule, ts(JAN_4), **sizing) == 6000
    assert calendar_reserve_usd(JAN_5, schedule, ts(JAN_5), **sizing) == 6000


@pytest.mark.parametrize(("reserve", "size"), [(0, 4400), (5000, 1000), (5000.01, 0), (6000, 0)])
def test_ofi_uses_residual_capacity_with_a_1000_dv01_minimum(reserve, size):
    assert ofi_size_usd(cap_dv01_usd=6000, reserved_dv01_usd=reserve, target_dv01_usd=4400) == size


def test_sized_3000_matches_round_one_calendar_priority():
    free = date(2024, 1, 8)
    first = CalendarHold(trade_id="fomc", entry_day=JAN_2, exit_day=JAN_4)
    second = CalendarHold(trade_id="eom", entry_day=JAN_4, exit_day=JAN_5)
    schedule = (first, second)
    targets = {"fomc": 20_000, "eom": 20_000}
    calendar = [
        (
            open_fill(hold.trade_id, hold.entry_day, 100, dv01),
            hold.exit_day,
        )
        for hold, dv01 in ((first, 1500), (second, 1500))
    ]
    free_ofi = open_fill("ofi-free", free, 100, 3000, rule="OFI", clock=ts(free, hour=19))
    legacy_fills = [
        *(fill for entry, day in calendar for fill in (entry, close_fill(entry, day, 101))),
        free_ofi,
        close_fill(free_ofi, free, 101, clock=ts(free, hour=19, minute=10)),
    ]
    sized_fills = []
    for hold in schedule:
        size = planned_size_usd(
            hold,
            schedule,
            ts(hold.entry_day),
            cap_dv01_usd=3000,
            target_dv01_usd=targets[hold.trade_id],
        )
        entry = open_fill(hold.trade_id, hold.entry_day, 100, size)
        sized_fills.extend((entry, close_fill(entry, hold.exit_day, 101)))
    for day, name in ((JAN_3, "ofi-calendar"), (free, "ofi-free")):
        decision = ts(day, hour=19)
        reserved = calendar_reserve_usd(
            day, schedule, decision, cap_dv01_usd=3000, targets_dv01_usd=targets
        )
        size = ofi_size_usd(cap_dv01_usd=3000, reserved_dv01_usd=reserved, target_dv01_usd=10_000)
        if size:
            entry = open_fill(name, day, 100, size, rule="OFI", clock=decision)
            exit_fill = close_fill(entry, day, 101, clock=ts(day, hour=19, minute=10))
            sized_fills.extend((entry, exit_fill))
    marks = [mark(day, **{MAR: 101}) for day in (JAN_2, JAN_3, JAN_4, JAN_5, free)]
    legacy = replay(legacy_fills, marks, {"ZN": COST})
    sized = replay(sized_fills, marks, {"ZN": COST}, cap_dv01_usd=3000)
    assert sized == legacy


def test_deliberate_breach_at_sized_cap():
    first = open_fill("first", JAN_2, 100, 6000)
    other = open_fill("other", JAN_2, 100, -6001, rule="EOM", contract=JUN)
    with pytest.raises(AssertionError, match="Sleeve gross DV01 12001 USD exceeds 12000 USD"):
        replay([first, other], [mark(JAN_2)], {"ZN": COST}, cap_dv01_usd=12_000)


@pytest.mark.parametrize("net_roots", [frozenset(), frozenset({"ZN"})])
def test_stress_is_exactly_one_and_a_half_times_each_order(net_roots):
    first = open_fill("first", JAN_2, 100, 6000)
    other = open_fill("other", JAN_2, 100, 6000, rule="EOM")
    fills = [first, other, *(close_fill(fill, JAN_3, 101) for fill in (first, other))]
    marks = [mark(JAN_2, **{MAR: 100}), mark(JAN_3)]
    kwargs = {"cap_dv01_usd": 12_000, "net_roots": net_roots, "extrapolate": True}
    normal = replay(fills, marks, {"ZN": COST}, **kwargs)
    stressed = replay(fills, marks, {"ZN": COST}, cost_mult=1.5, **kwargs)
    assert stressed.orders == tuple(
        replace(order, cost_usd=1.5 * order.cost_usd) for order in normal.orders
    )
    assert [trade.gross_usd for trade in stressed.trades] == [
        trade.gross_usd for trade in normal.trades
    ]
    if net_roots:
        assert [order.signed_dv01_usd for order in normal.orders] == [12_000, -12_000]
        with pytest.raises(ValueError, match=r"^order exceeds the fitted desk cost range$"):
            replay(fills, marks, {"ZN": COST}, cap_dv01_usd=12_000, net_roots=net_roots)
