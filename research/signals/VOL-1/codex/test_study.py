"""Known-answer tests for the registered VOL-1 feature and fill clocks."""

import math
from dataclasses import replace
from datetime import date
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
from study import (
    DURATIONS,
    MINUTE,
    WING_FLAGS,
    Contract,
    Futures,
    _clock,
    _direction,
    _expanding_z,
    _futures,
    _option_inputs,
    _option_months,
    _path_return,
    _realized_pairs,
    _residual_z,
    _stats,
    _toolkit,
    _trade_row,
)

from ustalpha.eval.desk_cost import DeskCost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.units import spec


def test_select_then_filter_and_release_at_exact_cutoff() -> None:
    """Drop bad nearest wings and honor the inclusive publication boundary."""
    days = [date(2018, 7, i) for i in range(1, 9)]
    available = pd.date_range("2018-07-02 17:00", periods=8, tz="UTC").as_unit("ns")
    chosen = pd.DataFrame(
        {
            "trade_date": days,
            "available_at": available,
            "option_root": "OZN",
            "family": "serial_monthly",
            "time_to_expiry_days": 31.0,
            "expiry_at": pd.Timestamp("2018-08-01 18:00", tz="UTC"),
            "series": "Q",
            "underlying": "ZNU8",
            "underlying_id": 1,
            "rr25_iv_ann": -0.001 * np.arange(1, 9),
            **dict.fromkeys(WING_FLAGS, False),
        }
    )
    chosen.loc[2, "call25_stale"] = True
    chosen.loc[6, "put25_zero_oi"] = True
    alternate = chosen.iloc[[2, 6]].assign(
        series="U", time_to_expiry_days=50.0, rr25_iv_ann=-0.8, **dict.fromkeys(WING_FLAGS, False)
    )
    weekly = chosen.iloc[[-1]].assign(
        option_root="ZN1", family="friday", time_to_expiry_days=30.0, rr25_iv_ann=0.8
    )
    cm = chosen[["trade_date", "available_at"]].assign(target_days=30, atm_iv_ann=0.04)
    expiries, atm = _option_inputs(pd.concat([chosen, alternate, weekly]), cm)
    decisions = pd.DataFrame(
        {
            "entry_date": [date(2018, 7, 9)] * 2,
            "cutoff_at": [available[-1] - pd.Timedelta(nanoseconds=1), available[-1]],
        }
    )
    got = _option_months(decisions, expiries, atm)
    assert got["isk_iv_ann"].tolist() == pytest.approx([0.0036, 0.005])
    assert got["last_isk_date"].tolist() == [days[5], days[7]]
    assert got["isk_available_at"].tolist() == [available[5], available[7]]


def test_prior_only_normalization() -> None:
    """Check the exact warm-up, threshold signs and independence from future months."""
    data = pd.DataFrame(
        {"isk": np.arange(38, dtype=float), "atm": 0.05 + np.sin(np.arange(38)) / 100},
        index=pd.date_range("2013-01-31", periods=38, freq="ME", tz="UTC"),
    )
    z = _expanding_z(data["isk"])
    assert z.iloc[:24].isna().all()
    assert z.iloc[24] == pytest.approx((24 - 11.5) / np.std(np.arange(24), ddof=1))
    assert _direction(pd.Series([0.84, -0.84, 0.839, -0.839])).tolist() == [-1.0, 1.0, 0.0, 0.0]
    assert_causal(lambda frame: _direction(_expanding_z(frame["isk"])), data)
    assert_causal(lambda frame: _residual_z(frame["isk"], frame["atm"]), data)


@pytest.fixture
def roll_book() -> Futures:
    """Return a notice-day switch with disjoint old and new price levels."""
    entry, roll, exit_ = date(2021, 1, 29), date(2021, 2, 26), date(2021, 3, 31)
    observations = [
        (entry, "ZNH1", 1, True, 100.0, -1),
        (entry, "ZNM1", 2, False, 119.0, -1),
        (roll, "ZNH1", 1, True, 101.0, -1),
        (roll, "ZNM1", 2, False, 120.0, -1),
        (roll, "ZNH1", 1, True, 700.0, 0),
        (exit_, "ZNM1", 2, True, 123.0, -1),
        (exit_, "ZNM1", 2, True, 800.0, 0),
    ]
    bars = pd.DataFrame.from_records(
        [
            {
                "session_date": day,
                "ts": _clock(day) + offset * MINUTE,
                "symbol": symbol,
                "instrument_id": iid,
                "is_front": front,
                **dict.fromkeys(("open", "high", "low", "close"), px),
            }
            for day, symbol, iid, front, px, offset in observations
        ]
    )
    return _futures("ZN", bars, (entry, roll, exit_))


def test_notice_roll_prices_costs_and_exit_boundary(roll_book: Futures) -> None:
    """Charge two extra orders, sum dated returns and exclude the 15:00-start bar."""
    entry, roll, exit_ = roll_book.sessions
    assert roll_book.active[roll] == Contract(symbol="ZNM1", instrument_id=2)
    assert Contract(symbol="ZNM1", instrument_id=2).first_notice(exit_) == date(2021, 5, 28)
    path = _path_return(roll_book, entry, exit_)
    expected_gross_bp = (1 / 100 + 3 / 120) * 10_000 / DURATIONS["ZN"]
    expected_stress_cost_bp = (spec("ZN").tick_usd + 2.50) * (1 / 100 + 1 / 120) / 0.63
    assert path.roll_days == (roll,)
    assert path.gross_long_bp == pytest.approx(expected_gross_bp)
    assert path.stress_cost_bp == pytest.approx(expected_stress_cost_bp)
    desk = Mock(spec=DeskCost)
    desk.order_cost_bp.return_value = 0.5  # Synthetic, known-answer charge.
    short = _trade_row(roll_book, entry, exit_, -1, desk)
    assert short["orders"] == 4
    assert short["desk_net_bp"] == pytest.approx(-expected_gross_bp - 2)
    assert short["stress_bp"] == pytest.approx(-expected_gross_bp - expected_stress_cost_bp)
    desk.order_cost_bp.assert_called_once_with(3.0)
    assert _path_return(roll_book, entry, roll).roll_days == ()


def test_missing_roll_and_same_contract_realized_inputs(roll_book: Futures) -> None:
    """Keep an unpriced roll out of returns and compute realized changes on one contract."""
    entry, roll, exit_ = roll_book.sessions
    old = roll_book.front[roll]
    no_old = replace(
        roll_book,
        marks={key: value for key, value in roll_book.marks.items() if key != (roll, old)},
    )
    outcome = _path_return(no_old, entry, exit_)
    assert math.isnan(outcome.gross_long_bp)
    assert outcome.issues == ({"date": str(roll), "reason": "outgoing_roll_15_00_mark_missing"},)
    pairs = _realized_pairs(no_old)
    assert pairs.loc[0, "previous_bar"] == no_old.mark(entry, roll_book.second[entry], exact=True)
    assert pairs.loc[0, "current_bar"] == no_old.mark(roll, roll_book.second[roll], exact=True)


def test_hac_minimum_lag() -> None:
    """Check Bartlett HAC against the known four-return answer."""
    observed = _stats(np.arange(1, 5, dtype=float), _toolkit())
    assert observed.nw_lag == 2
    assert observed.nw_t == pytest.approx(2.5 / math.sqrt(17 / 48))
