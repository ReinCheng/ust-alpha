"""Synthetic known answers for B13 pack formation, clocks, and accounting."""

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
from study import (
    GE,
    SPANS,
    VARIANTS,
    Decisions,
    Order,
    Pack,
    assert_causal_settlements,
    assert_reconciled,
    book_trades,
    decide,
    gate,
    holm,
    make_pack,
    plan_orders,
    prepare_strip,
    summarize,
    trend_forecast,
    windows,
)

from ustalpha.eval.lookahead import assert_causal


def fixture_pack(
    dates: pd.DatetimeIndex,
    *,
    expiry: int | None = None,
    unmarked: int | None = None,
    unmarked_front_on_expiry: bool = False,
    varying_moves: bool = False,
) -> Pack:
    """Give each contract a distinct level and a known 1 bp or leg-specific daily move."""
    months = pd.date_range("2018-03-01", periods=14, freq="3MS")
    after_sample = dates[-1] + pd.Timedelta(days=90)
    records = []
    for i, day in enumerate(dates):
        front = int(expiry is not None and i > expiry)
        early = unmarked_front_on_expiry and i == expiry
        for position, j in enumerate(range(front, front + 13), start=1):
            last_trade = dates[expiry] if j == 0 and expiry is not None else after_sample
            receipt = day + pd.Timedelta(hours=20, minutes=position)
            marked = i != unmarked and not (early and j == 0)
            move_bp = j + 1 if varying_moves else 1
            records.append(
                {
                    "root": "GE",
                    "trade_date": day,
                    "contract_key": f"GE|{months[j]:%Y-%m}",
                    "contract_month": months[j],
                    "last_trade_date": last_trade,
                    "position": position - int(early) if marked else None,
                    "live_position": position,
                    "tick_px": 0.0025 if j == 0 else 0.005,
                    "settle_px": 90 + j + 0.01 * i * move_bp if marked else None,
                    "settle_at": receipt if marked else pd.NaT,
                }
            )
    return make_pack(prepare_strip(pd.DataFrame.from_records(records), GE), 1, 4)


def test_pack_formation_and_same_contract_returns_at_expiry() -> None:
    """A quarterly expiry trades one changed leg per side and contributes zero price splice."""
    dates = pd.date_range("2018-03-06", periods=7, freq="B", tz="UTC")
    pack = fixture_pack(dates, expiry=4)
    assert pack.legs[:4].tolist() == [[0, 1, 2, 3]] * 4
    assert pack.legs[4:].tolist() == [[1, 2, 3, 4]] * 3
    assert pack.roll_leg_sides.tolist() == [0, 0, 0, 0, 2, 0, 0]
    np.testing.assert_allclose(pack.changes_bp(), [0, 1, 1, 1, 1, 1, 1])
    assert pack.roll_tick_bp[4] == pytest.approx((0.25 + 0.50) / 8)


@pytest.mark.parametrize("early", [False, True])
def test_red_returns_use_starting_ranks_at_reformation(early: bool) -> None:
    """A roll-day return is +6.5 bp on old legs and +7.5 bp on the next interval."""
    dates = pd.date_range("2018-03-13" if early else "2018-03-06", periods=7, freq="B", tz="UTC")
    whites = fixture_pack(dates, expiry=4, unmarked_front_on_expiry=early, varying_moves=True)
    reds = make_pack(whites.strip, 5, 4)
    roll = 4 if early else 5
    assert reds.dates.equals(dates)
    assert whites.strip.coverage["early_ge_reformations"] == int(early)
    assert reds.legs[roll - 1].tolist() == [4, 5, 6, 7]
    assert reds.legs[roll].tolist() == [5, 6, 7, 8]
    np.testing.assert_allclose(reds.changes_bp()[roll : roll + 2], [6.5, 7.5])
    assert reds.roll_leg_sides[roll] == 2
    assert whites.roll_leg_sides[3 if early else 4] == 2
    assert make_pack(whites.strip, 9, 4).legs[roll].tolist() == [9, 10, 11, 12]


def test_missing_settlement_bridges_only_within_each_held_contract() -> None:
    """A fully missing mark is skipped and the subsequent move includes both intervals."""
    dates = pd.date_range("2018-07-02", periods=7, freq="B", tz="UTC")
    pack = fixture_pack(dates, unmarked=2)
    assert pack.strip.coverage["dates_with_no_marks"] == 1
    assert pack.dates.tolist() == dates.delete(2).tolist()
    np.testing.assert_allclose(pack.changes_bp(), [0, 1, 2, 1, 1, 1])
    order = Order(decision=0, entry=1, exit=2, side=1)
    ledger = book_trades(pack, (order,), np.ones(len(pack.dates), dtype=bool))
    np.testing.assert_allclose(ledger.gross_bp, [0, 0, 2, 0, 0, 0])
    assert_reconciled(pack, ledger)
    with pytest.raises(AssertionError, match="missing same-contract exit or return endpoint"):
        fixture_pack(dates, expiry=2, unmarked=2)


def test_trend_uses_next_mark_and_stops_before_unexecutable_terminal_entry() -> None:
    """A decision at index 2 earns its first P&L at index 4, after entering at 3."""
    dates = pd.date_range("2018-03-13", periods=7, freq="B", tz="UTC")
    pack = fixture_pack(dates)
    decisions = Decisions(
        day=np.arange(7), forecast=np.zeros(7), side=np.array([0, 0, 1, 1, -1, 1, 1])
    )
    orders, eligible = plan_orders(VARIANTS[0], pack, decisions)
    assert orders == (
        Order(decision=2, entry=3, exit=5, side=1),
        Order(decision=4, entry=5, exit=6, side=-1),
    )
    ledger = book_trades(pack, orders, eligible)
    np.testing.assert_allclose(ledger.gross_bp, [0, 0, 0, 0, 1, 1, -1])
    assert ledger.order_sides[5] == 8
    assert_reconciled(pack, ledger)
    late = pack.decision_ns.copy()
    late[2] = pack.first_fill_ns[3]
    with pytest.raises(ValueError, match="too late"):
        plan_orders(VARIANTS[0], replace(pack, decision_ns=late), decisions)


def test_month_end_uses_first_and_last_next_month_marks() -> None:
    """A positive complete month triggers the next month, with zero entry-day gross."""
    dates = pd.date_range("2018-01-02", "2018-05-31", freq="B", tz="UTC")
    pack = fixture_pack(dates)
    variant = VARIANTS[5]
    decisions = decide(variant, pack, pack.changes_nano())
    orders, eligible = plan_orders(variant, pack, decisions)
    assert [dates[o.decision].month for o in orders] == [2, 3, 4]
    assert [dates[o.entry].month for o in orders] == [3, 4, 5]
    for order in orders:
        assert order.entry == order.decision + 1
        assert dates[order.entry].month == dates[order.exit].month
        if order.exit != len(dates) - 1:
            assert dates[order.exit + 1].month != dates[order.exit].month
    ledger = book_trades(pack, orders, eligible)
    assert ledger.gross_bp[orders[0].entry] == pytest.approx(0)
    assert ledger.gross_bp[orders[0].entry + 1] == pytest.approx(1)
    assert_reconciled(pack, ledger)


def test_zero_month_is_flat_and_negative_month_is_short_only_in_symmetric_variant() -> None:
    """The asymmetric rule buys falling yields and is flat for ties and rising yields."""
    dates = pd.date_range("2018-01-02", "2018-05-31", freq="B", tz="UTC")
    pack = fixture_pack(dates)
    changes = pack.changes_nano()
    changes[dates.month == 2] = 0
    changes[dates.month == 3] *= -1
    assert decide(VARIANTS[5], pack, changes).side.tolist() == [0, 0, 1, 1]
    assert decide(VARIANTS[8], pack, changes).side.tolist() == [0, -1, 1, 1]


@pytest.mark.parametrize("side", [1, -1])
def test_rate_bp_sign_roll_and_stress_cost(side: int) -> None:
    """A rising IMM price earns one bp for a long and loses one bp for a short per interval."""
    dates = pd.date_range("2018-03-06", periods=7, freq="B", tz="UTC")
    pack = fixture_pack(dates, expiry=4)
    order = Order(decision=1, entry=2, exit=6, side=side)
    sample = np.ones(7, dtype=bool)
    ledger = book_trades(pack, (order,), sample)
    stats = summarize(pack, ledger, sample, monthly=False)
    expected_ticks_bp = (0.25 + 3 * 0.5 + 4 * 0.5 + 0.25 + 0.5) / 8
    expected_fees_bp = 10 * 30 * 1.25 / 3000
    assert stats["gross_total_bp"] == pytest.approx(side * 4)
    assert stats["net_total_bp"] == pytest.approx(side * 4 - expected_ticks_bp - expected_fees_bp)
    stress_bp = side * 4 - 2 * expected_ticks_bp - expected_fees_bp
    assert stats["stress_total_bp"] == pytest.approx(stress_bp)
    assert stats["contract_sides"] == 300
    assert stats["roll_contract_sides"] == 60
    assert_reconciled(pack, ledger)


def test_no_future_settlement_affects_trend_or_month_end_decisions() -> None:
    """Replay all later quote corruptions and the shared feature prefix and truncation check."""
    dates = pd.date_range("2018-01-02", "2018-05-31", freq="B", tz="UTC")
    pack = fixture_pack(dates)
    checks = assert_causal_settlements({"reds": pack})["GE"]
    assert checks["decision_cutoffs"] == len(dates)
    assert checks["settlements_corrupted_across_cutoffs"] > len(dates) ** 2
    data = pd.DataFrame({"change_bp": np.sin(np.arange(len(dates)))}, index=dates)
    assert_causal(lambda frame: trend_forecast(frame["change_bp"], SPANS), data)

    def monthly_on_fixed_calendar(frame: pd.DataFrame) -> pd.DataFrame:
        """Expose forecasts at completed scheduled month-ends in the available prefix."""
        changes = np.zeros(len(dates), dtype=np.int64)
        changes[: len(frame)] = np.rint(frame["changes_nano"]).to_numpy(dtype=np.int64)
        out = decide(VARIANTS[5], pack, changes)
        decisions = pd.DataFrame({"forecast": out.forecast, "side": out.side}, index=dates[out.day])
        return decisions.loc[: frame.index[-1]]

    monthly_data = pd.DataFrame({"changes_nano": pack.changes_nano()}, index=dates)
    assert_causal(monthly_on_fixed_calendar, monthly_data)


def test_holm_and_gate_ties() -> None:
    """Holm leaves H1 out and inclusive thresholds still require the 2016-18 sign."""
    adjusted = holm({"a": 2.5, "b": 2.0, "c": 2.0, "d": None})
    a = adjusted["a"]["p_one_sided"]
    assert a is not None
    assert adjusted["a"]["p_holm"] == pytest.approx(4 * a)
    assert adjusted["b"]["p_holm"] == adjusted["c"]["p_holm"]
    assert adjusted["d"]["p_holm"] is None
    dates = pd.date_range("2018-03-13", periods=7, freq="B", tz="UTC")
    pack = fixture_pack(dates)
    sample = np.ones(7, dtype=bool)
    ledger = book_trades(pack, (Order(decision=1, entry=2, exit=6, side=1),), sample)
    positive = summarize(pack, ledger, sample, monthly=False)
    positive.update(net_bp_per_trade=1.0, net_nw_t_daily=2.0, gross_over_pack_round_trip=3.0)
    negative = positive.copy()
    negative["net_total_bp"] = -1
    assert all(gate(positive, [positive, negative, positive], 1.0).values())
    assert not gate(positive, [positive, positive, negative], 1.0)["positive_in_2016_18"]


def test_reporting_windows_partition_development() -> None:
    """The year and regime cuts preserve the independent 2016-18 evaluation window."""
    dates = pd.date_range("2010-12-31", "2018-12-31", freq="YE", tz="UTC")
    cuts = windows(dates)
    np.testing.assert_array_equal(cuts["2010-15"], cuts["2010-12"] | cuts["2013-15"])
    np.testing.assert_array_equal(cuts["full"], cuts["2010-15"] | cuts["2016-18"])
    assert dates[cuts["2016-18"]].year.tolist() == [2016, 2017, 2018]
