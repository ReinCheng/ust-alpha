"""Known-answer tests for FPUT-1 timing and dated-contract accounting."""

from datetime import date

import numpy as np
import pandas as pd
import pytest
from fput1 import (
    CUTOFF,
    HOLD,
    Mark,
    Plan,
    book_trade,
    fomc_mask,
    front_segments,
    schedule,
    sr3_strip,
    trigger_z,
    zero_cost,
)

from ustalpha.eval.lookahead import assert_causal


def _index(start: str, n: int) -> pd.DatetimeIndex:
    return pd.bdate_range(f"{start} 20:00", periods=n, tz="UTC", normalize=False)


def _marks(prices: list[float], symbols: list[str]) -> list[Mark]:
    return [
        Mark(contract=(1, symbol), before=price - 1, fill=price, fill_delay_min=0, later=None)
        for price, symbol in zip(prices, symbols, strict=True)
    ]


def _fixed_cost(_day: date, _ref_price: float) -> float:
    return 0.25


def test_trigger_z_is_causal_and_masks_roll() -> None:
    """A roll gap leaves one return missing and today's r20 is excluded from its history."""
    index = _index("2015-01-01", 380)
    changes = 0.002 * np.sin(np.arange(len(index)) / 5)
    prices = 100 * np.exp(changes.cumsum())
    prices[309:] *= 1.5
    es = pd.DataFrame(
        {"price": prices, "contract": ["ES1"] * 309 + ["ES2"] * (len(index) - 309)},
        index=index,
    )
    assert_causal(trigger_z, es)

    returns = changes.copy()
    returns[0] = returns[309] = np.nan
    i = 316
    raw = np.nansum(returns[i - 19 : i + 1])
    window = [np.nansum(returns[j - 19 : j + 1]) for j in range(i - 252, i)]
    expected = (raw - np.mean(window)) / np.std(window, ddof=1)
    assert trigger_z(es).iloc[i] == pytest.approx(expected, abs=1e-11)


def test_only_one_position_including_the_exit_day() -> None:
    """Only the first breach after the exit clock can open the next position."""
    index = _index("2017-10-02", 190)
    sessions = list(index.date)
    signal = pd.Series(0.0, index=index)
    signal.iloc[[0, 1, HOLD - 1, HOLD, HOLD + 1]] = -2.0
    plans, triggers = schedule(signal, sessions)
    assert plans == [Plan(entry=0, exit=HOLD), Plan(entry=HOLD + 1, exit=2 * HOLD + 1)]
    assert [hit.status for hit in triggers] == [
        "scheduled",
        "position_open",
        "position_open",
        "position_open",
        "scheduled",
    ]
    assert triggers[0].day.year == 2017
    assert triggers[0].exit_day == sessions[HOLD]
    assert sessions[HOLD].year == 2017


def test_exit_uses_sixty_observed_treasury_sessions() -> None:
    """A missing day and weekends leave the exit sixty marked sessions after entry."""
    index = _index("2017-11-13", 100)
    sessions = list(index.delete(11).date)
    signal = pd.Series([-2.0], index=index[:1])
    plans, triggers = schedule(signal, sessions)
    assert plans == [Plan(entry=0, exit=HOLD)]
    assert triggers[0].exit_day == index[HOLD + 1].date()
    assert sessions[HOLD].year == 2018


def test_validation_cutoff_counts_flat_triggers_with_late_exits() -> None:
    """The cutoff accepts equality, counts overflow, and ignores post-cutoff rows."""
    index = _index("2021-08-02", 130)
    sessions = list(index.date)
    end = sessions.index(CUTOFF)
    on_time = pd.Series([-2.0], index=index[[end - HOLD]])
    plans, _ = schedule(on_time, sessions)
    assert plans == [Plan(entry=end - HOLD, exit=end)]

    overflow = pd.Series([-2.0, -2.3, -5.0], index=index[[end - HOLD + 1, end, end + 1]])
    plans, triggers = schedule(overflow, sessions)
    assert not plans
    assert [hit.day for hit in triggers] == [sessions[end - HOLD + 1], CUTOFF]
    assert [hit.status for hit in triggers] == ["after_cutoff", "after_cutoff"]


def test_roll_splits_segments_and_charges_four_orders() -> None:
    """A contract price gap has zero market P&L, with two extra roll orders."""
    sessions = list(_index("2020-01-02", 5).date)
    quotes = _marks([100, 101, 140, 142, 143], ["A", "A", "B", "B", "B"])
    marks = dict(zip(sessions, quotes, strict=True))
    fronts = {day: mark.contract for day, mark in marks.items()}
    plan = Plan(entry=0, exit=4)
    legs, end_switch = front_segments(plan, sessions, fronts, marks)
    trade = book_trade(
        plan,
        legs,
        sessions,
        fomc_mask(sessions, []),
        1.9,
        order_cost=_fixed_cost,
        exit_on_switch=end_switch,
    )
    expected = (1 / 100 + 3 / 140) * 1e4 / 1.9
    assert trade.gross_bp.sum() == pytest.approx(expected)
    assert trade.net_bp.sum() == pytest.approx(expected - 4 * 0.25)
    assert trade.roll_days == (sessions[2],)
    assert trade.gross_bp[2] == 0.0
    assert trade.net_bp[1] == trade.gross_bp[1]
    assert trade.net_bp[2] == -0.5

    exit_plan = Plan(entry=0, exit=2)
    legs, end_switch = front_segments(exit_plan, sessions, fronts, marks)
    trade = book_trade(
        exit_plan,
        legs,
        sessions,
        fomc_mask(sessions, []),
        1.9,
        order_cost=_fixed_cost,
        exit_on_switch=end_switch,
    )
    assert trade.exit_on_switch
    assert trade.roll_days == ()
    assert trade.net_bp.sum() == pytest.approx(1 / 100 * 1e4 / 1.9 - 2 * 0.25)
    assert trade.net_bp[2] == -0.25


def test_fomc_attribution_splits_at_1500_before_the_execution_bar_close() -> None:
    """The T+1 release window ends one minute before the order bar's close."""
    sessions = list(_index("2021-01-04", 5).date)
    quotes = _marks([100, 103, 106, 109, 112], ["A"] * 5)
    marks = dict(zip(sessions, quotes, strict=True))
    fronts = {day: mark.contract for day, mark in marks.items()}
    plan = Plan(entry=0, exit=4)
    segments, _ = front_segments(plan, sessions, fronts, marks)
    trade = book_trade(
        plan,
        segments,
        sessions,
        fomc_mask(sessions, [sessions[2]]),
        1.9,
        order_cost=zero_cost,
    )
    assert trade.fomc_bp.sum() == pytest.approx(8 * 1e4 / (100 * 1.9))
    assert (trade.gross_bp - trade.fomc_bp).sum() == pytest.approx(4 * 1e4 / (100 * 1.9))


def test_sr3_imm_transition_keeps_three_legs() -> None:
    """IMM Wednesday drops the fixing front and advances the strip by one quarter."""
    assert sr3_strip(date(2020, 12, 15)) == ("SR3H1", "SR3M1", "SR3U1", "SR3Z1")
    assert sr3_strip(date(2020, 12, 16)) == ("SR3M1", "SR3U1", "SR3Z1", "SR3H2")
