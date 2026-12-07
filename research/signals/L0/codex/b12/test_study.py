"""Known-answer tests for clocks, curve signs, causal filters and L0 decisions."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest
from study import (
    AMENDED_RULES,
    AUCTION_PAIRS,
    AUCTION_RULES,
    RELEASE_RULES,
    Event,
    Order,
    RootBars,
    Summary,
    _path_clocks,
    auction_orders,
    audit_causality,
    bar_close_ns,
    book,
    execute,
    gate,
    impulse,
    prior_nonzero_median,
    project_power,
    release_orders,
    release_signals,
    summarize,
)

from ustalpha.eval.lookahead import assert_causal


def _tape(rows: Sequence[tuple[date, int, float, int]]) -> RootBars:
    records = sorted(rows, key=lambda row: bar_close_ns(row[0], row[1]))
    return RootBars(
        close_ns=np.array([bar_close_ns(day, minute) for day, minute, _, _ in records]),
        session_ord=np.array([day.toordinal() for day, _, _, _ in records]),
        points=np.array([points for _, _, points, _ in records]),
        identity=np.array([code for _, _, _, code in records]),
        front={day: code for day, _, _, code in records},
    )


def _auction_order(day: date) -> Order:
    return auction_orders([Event(day=day, group="2-Year")], AUCTION_RULES[0], {})[0]


def test_named_bar_close_uses_utc_dst() -> None:
    """Check the timestamp of a vendor-labelled bar in both NY offsets."""
    assert bar_close_ns(date(2018, 1, 11), 13 * 60 + 1) == pd.Timestamp("2018-01-11 18:02Z").value
    assert bar_close_ns(date(2018, 7, 11), 13 * 60 + 1) == pd.Timestamp("2018-07-11 17:02Z").value


def test_auction_uses_exact_bar_labels_and_two_leg_costs() -> None:
    """Use the two registered marks, dollar multipliers and four desk orders."""
    day = date(2018, 4, 26)
    rows = [
        (day, 13 * 60, 90.0, 7),
        (day, 13 * 60 + 1, 100.0, 7),
        (day, 15 * 60, 100.019, 7),
        (day, 15 * 60 + 1, 90.0, 7),
    ]
    tape = {
        "ZT": _tape(rows),
        "ZF": _tape([(day, 13 * 60 + 1, 100.0, 2), (day, 15 * 60, 99.978, 2)]),
    }
    order = _auction_order(day)
    fill = execute(order, tape, {"ZT": 0.04, "ZF": 0.05})
    assert fill.trade is not None
    assert fill.trade.gross_bp == pytest.approx(1.5)
    assert fill.trade.net_bp == pytest.approx(1.41)
    stress = (100 / 1.9) * (1 / 128 + 2.50 / 2000) + (100 / 4.4) * (1 / 128 + 2.50 / 1000)
    assert fill.trade.stress_bp == pytest.approx(stress)
    clocks = _path_clocks(13 * 60 + 1, 15 * 60, overnight=False, context=True)
    path = impulse(tape, [fill.trade], clocks)
    starts = [point for point in path if point["minutes"] == 0]
    ends = [point for point in path if point["minutes"] == 119]
    assert len(starts) == len(ends) == 1
    assert starts[0]["gross_bp"] == 0.0
    assert ends[0]["gross_bp"] == pytest.approx(1.5)
    assert path[-1]["n_obs"] == 0
    assert summarize([fill.trade]).net_nw_t is None


def test_overnight_next_session_roll_and_missing_exact_bar() -> None:
    """Use the next listed session and count a roll even if its exit mark is absent."""
    day, nxt = date(2018, 8, 31), date(2018, 9, 4)
    event = Event(day=day, group="2-Year")
    order = auction_orders([event], AUCTION_RULES[2], {day: nxt})[0]
    assert order.exit_day == nxt
    unchanged = _tape([(day, 781, 100.0, 1), (nxt, 600, 100.015625, 1)])
    rolled = _tape([(day, 781, 100.0, 3), (nxt, 600, 100.015625, 4)])
    costs = {"ZT": 0.1, "ZF": 0.1}
    assert execute(order, {"ZT": unchanged, "ZF": unchanged}, costs).trade is not None
    fills, counts = book([order], {"ZT": rolled, "ZF": unchanged}, costs, selected={"events": 1})
    assert not fills
    assert counts["rolled"] == counts["unfilled"] == 1
    missing = _tape([(day, 781, 100.0, 3), (nxt, 601, 100.0, 4)])
    fill = execute(order, {"ZT": missing, "ZF": unchanged}, costs)
    assert fill.rolled
    assert fill.missing_exit
    assert fill.trade is None
    assert execute(replace(order, exit_day=None), {"ZT": rolled}, costs).no_next_session


def test_auction_variants_are_the_registered_universes_and_signs() -> None:
    """Verify the pre-auction short, 10y/30y restriction and TN-era expression."""
    events = [Event(day=date(2015, 7, 8), group="10-Year")] + [
        Event(day=date(2016, 1, 13), group=tenor) for tenor in AUCTION_PAIRS
    ]
    pre = auction_orders(events, AUCTION_RULES[1], {})
    assert len(pre) == len(events)
    assert (pre[0].side, pre[0].entry_minute, pre[0].exit_minute) == (-1, 600, 779)
    assert [o.event.group for o in auction_orders(events, AUCTION_RULES[3], {})] == [
        "10-Year",
        "10-Year",
        "30-Year",
    ]
    tn = auction_orders(events, AUCTION_RULES[4], {})
    assert len(tn) == 1
    assert tn[0].pair == ("TN", "ZF")
    assert tn[0].event.day.year == 2016


def _release_fixture() -> tuple[list[Event], dict[str, RootBars]]:
    days = [date(2018, 1, 1) + timedelta(days=i) for i in range(45)]
    events = [Event(day=day, group="cpi", tags=frozenset({"cpi"})) for day in days]
    changes = [1.0] * 41 + [-3.0, 0.0, 1.0, 5.0]
    zn = [(day, 509, 100.0, 2) for i, day in enumerate(days) if i != 43] + [
        (day, 515, 100 - 0.063 * move, 2) for day, move in zip(days, changes, strict=True)
    ]
    zt = [(day, clock, 100.0, 1) for day in days for clock in (509, 515)]
    return events, {"ZN": _tape(zn), "ZT": _tape(zt)}


def test_release_uses_strict_40_event_history_fades_both_signs_and_skips_gaps() -> None:
    """Require 40 previous calendar moves and accept exact ties at the median."""
    events, tape = _release_fixture()
    pair = ("ZN", "ZT")
    decisions = release_signals(tape, events, pair)
    assert pd.isna(decisions["threshold_bp"].iloc[39])
    assert decisions["threshold_bp"].iloc[40] == decisions["curve_bp"].iloc[40]
    assert decisions["curve_bp"].iloc[40] == pytest.approx(1.0)
    assert decisions["filtered"].iloc[40:].tolist() == [1, -1, 0, 0, 0]
    assert pd.isna(decisions["threshold_bp"].iloc[-1])
    orders, counts = release_orders(events, decisions, RELEASE_RULES[0])
    assert [o.side for o in orders] == [1, -1]
    assert orders[0].decision_ns == bar_close_ns(events[40].day, 515)
    assert orders[0].entry_minute == 516
    assert counts == {
        "events": 45,
        "missing_signal": 1,
        "zero_signal": 1,
        "warmup": 40,
        "incomplete_history": 1,
        "below_threshold": 0,
    }
    raw_orders, _ = release_orders(events, decisions, RELEASE_RULES[3])
    assert len(raw_orders) == 43
    assert audit_causality(tape, events, {pair: decisions}, [])["release_cutoffs"] == 45


def test_amended_threshold_skips_missing_and_zero_moves() -> None:
    """Amendment 1: median |c5| of the 40 previous defined, non-zero moves, strictly before."""
    moves = np.r_[np.arange(1.0, 41.0) * np.tile([1.0, -1.0], 20), np.nan, 0.0, 100.0, 7.0]
    threshold = prior_nonzero_median(moves)
    assert np.isnan(threshold[:40]).all()
    # The missing and the zero move neither void the window nor enter it.
    assert threshold[40:43].tolist() == [20.5, 20.5, 20.5]
    # Next window drops |1| and adds |100|: 2..40 and 100, median of 21 and 22.
    assert threshold[43] == 21.5


def test_release_amended_reading_keeps_trades_after_a_gap() -> None:
    """A missing bar voids 40 strict thresholds but no amended one, and the replay is causal."""
    events, tape = _release_fixture()
    pair = ("ZN", "ZT")
    strict = release_signals(tape, events, pair)
    amended = release_signals(tape, events, pair, amended=True)
    pd.testing.assert_series_equal(amended["curve_bp"], strict["curve_bp"])
    assert pd.isna(amended["threshold_bp"].iloc[39])
    assert amended["threshold_bp"].iloc[44] == pytest.approx(1.0)
    assert amended["filtered"].iloc[40:].tolist() == [1, -1, 0, 0, 1]
    orders, counts = release_orders(events, amended, AMENDED_RULES[0])
    assert [o.side for o in orders] == [1, -1, 1]
    assert counts == {
        "events": 45,
        "missing_signal": 1,
        "zero_signal": 1,
        "warmup": 40,
        "incomplete_history": 0,
        "below_threshold": 0,
    }
    audit = audit_causality(tape, events, {pair: amended}, [], amended=True)
    assert audit["release_cutoffs"] == 45


def test_release_positive_c5_flattener_profits_if_zn_yield_falls() -> None:
    """Fade a steepening with long duration at the longer tenor."""
    events, tape = _release_fixture()
    decisions = release_signals(tape, events, RELEASE_RULES[0].pair)
    orders, _ = release_orders(events, decisions, RELEASE_RULES[0])
    day = orders[0].event.day
    fills = {
        "ZN": _tape([(day, 516, 100.0, 2), (day, 600, 100.063, 2)]),
        "ZT": _tape([(day, 516, 100.0, 1), (day, 600, 100.0, 1)]),
    }
    fill = execute(orders[0], fills, {"ZN": 0.03, "ZT": 0.04})
    assert fill.trade is not None
    assert fill.trade.gross_bp == pytest.approx(1.0)


@pytest.mark.parametrize("amended", [False, True])
def test_release_factor_passes_repository_corruption_truncation_and_purity_checks(
    amended: bool,
) -> None:
    """Apply the repository factor audit to actual release signal construction."""
    events, _ = _release_fixture()
    days = [event.day for event in events]
    index = pd.to_datetime(
        [bar_close_ns(day, minute) for day in days for minute in (509, 515)], utc=True, unit="ns"
    )
    frame = pd.DataFrame({"ZN": np.tile([100.0, 99.937], len(days)), "ZT": 100.0}, index=index)

    def factor(prices: pd.DataFrame) -> pd.DataFrame:
        timestamps = pd.DatetimeIndex(prices.index).as_unit("ns")
        ords = np.array([d.toordinal() for d in timestamps.tz_convert("America/New_York").date])
        tape = {
            root: RootBars(
                close_ns=timestamps.asi8,
                session_ord=ords,
                points=prices[root].to_numpy(dtype=float),
                identity=np.zeros(len(prices), dtype=np.int64),
                front={},
            )
            for root in ("ZN", "ZT")
        }
        return release_signals(tape, events, ("ZN", "ZT"), amended=amended)

    assert_causal(factor, frame, cut_points=12, seed=20261207)


def test_l1_gate_needs_latest_period_and_validation_power() -> None:
    """Enforce the latest period and MDE separately from the main t gate."""
    summary = Summary(
        n_obs=250,
        gross_bp_per_trade=1.2,
        net_bp_per_trade=0.8,
        stress_net_bp_per_trade=0.5,
        gross_nw_t=4.0,
        net_nw_t=2.0,
        stress_net_nw_t=2.0,
        gross_cost_ratio=3.0,
        net_sd_bp=1.0,
        net_ci95_bp=None,
    )
    periods = dict.fromkeys(("2010-12", "2013-15", "2016-18"), summary)
    assert all(gate(summary, periods).values())
    assert project_power(summary).mde_bp == pytest.approx(0.1851, rel=0.002)
    periods["2016-18"] = replace(summary, net_bp_per_trade=0.0)
    assert not gate(summary, periods)["positive_at_least_two_subperiods_and_2016_18"]
    assert not gate(replace(summary, net_sd_bp=20.0), periods)["validation_mde_le_dev_net_mean"]
