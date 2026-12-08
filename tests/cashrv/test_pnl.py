from datetime import date

import numpy as np
import pandas as pd
import pytest

from ustalpha.cashrv.pnl import (
    Order,
    OrderCosts,
    accrued_and_remaining,
    exact_close,
    execute,
    financing_fractions,
    hedge_path,
    known_funding_pct,
    prepare_market,
    read_futures_marks,
)
from ustalpha.cashrv.windows import ny_clock, read_cash_prices, resolve_range
from ustalpha.screen.marks import held_contract_returns
from ustalpha.screen.windows import HoldoutSealedError


def _rates(dates, series, pct):
    labels = pd.DatetimeIndex(dates, tz="UTC")
    return pd.DataFrame(
        {
            "date": labels,
            "rate_type": series,
            "rate_pct": pct,
            "available_at": labels + pd.Timedelta(days=1, hours=13),
        }
    )


def test_coupon_and_accrued_reconcile_dirty_pnl_at_t_plus_one():
    # January coupon of 2.00 per 100 par, 184 days from July and 181 days to July.
    days = (date(2019, 1, 29), date(2019, 1, 31))
    coupon = 4.0
    maturity = pd.Timestamp("2024-01-31")
    accrued, left = accrued_and_remaining(
        [coupon, coupon], [maturity, maturity], [date(2019, 1, 30), date(2019, 2, 1)]
    )
    np.testing.assert_allclose(accrued, [2 * 183 / 184, 2 / 181])
    assert left[0] - left[1] == 1
    prices = pd.DataFrame(
        {
            "date": days,
            "cusip": "TEST",
            "type_raw": "MARKET BASED NOTE",
            "maturity": maturity,
            "coupon_pct": coupon,
            "eod_px": [100.0, 101.0],
        }
    )
    rates = _rates(["2019-01-30", "2019-01-31"], ["SOFR", "SOFR"], [3.6, 3.6])
    costs = OrderCosts(cash_bp={5: 0.1}, futures_bp={})
    market = prepare_market(prices, rates, {}, costs, sample="development")
    long = execute(market, Order(cusip="TEST", entry=days[0], exit=days[1], root=None))
    short = execute(market, Order(cusip="TEST", entry=days[0], exit=days[1], root=None, side=-1))
    dv01 = market.cash_marks["TEST"]["dv01_usd_per_100"].iloc[0]
    expected = (101 + 2 / 181) - (100 + 2 * 183 / 184) + 2 - (100 + 2 * 183 / 184) * 0.036 * 2 / 360
    assert long.daily["cash_bp"].sum() * dv01 == pytest.approx(expected)
    assert short.daily["cash_bp"].sum() * dv01 == pytest.approx(-expected)
    assert long.daily["cost_bp"].sum() == pytest.approx(0.2)
    assert long.daily["net_usd"].sum() == pytest.approx(3_000 * (expected / dv01 - 0.2))


def test_financing_counts_weekend_nights_and_keeps_april_2_effr():
    rates = _rates(
        ["2018-03-29", "2018-04-02", "2018-04-02", "2018-04-03", "2018-04-04"],
        ["EFFR", "EFFR", "SOFR", "SOFR", "SOFR"],
        [1.8, 3.6, 9.0, 7.2, 3.6],
    )
    settles = (date(2018, 3, 30), date(2018, 4, 2), date(2018, 4, 5))
    np.testing.assert_allclose(
        financing_fractions(rates, settles), [0.0, 3 * 0.018 / 360, (0.036 + 0.072 + 0.036) / 360]
    )


def test_carry_funding_uses_release_time_and_first_available_sofr():
    rates = _rates(
        ["2018-03-30", "2018-04-02", "2018-04-03"],
        ["EFFR", "SOFR", "SOFR"],
        [1.75, 1.80, 1.90],
    )
    decisions = ny_clock([date(2018, 4, 2), date(2018, 4, 3), date(2018, 4, 4)], 13)
    np.testing.assert_allclose(known_funding_pct(rates, decisions), [1.75, 1.80, 1.90])


@pytest.mark.parametrize("day", [date(2019, 1, 4), date(2019, 7, 1)])
def test_mark_uses_bar_ending_at_1530_not_bar_starting_at_1530(day):
    start = ny_clock([day], 15, 29)[0]
    bars = pd.DataFrame(
        {
            "session_date": day,
            "ts": [start - pd.Timedelta(minutes=1), start, start + pd.Timedelta(minutes=1)],
            "mark_px": [98.0, 99.0, 101.0],
        }
    )
    mark = exact_close(bars, sample="development")
    assert mark["mark_px"].tolist() == [99.0]
    assert mark["mark_at"].tolist() == list(ny_clock([day], 15, 30))


def test_a_roll_uses_new_contract_mark_and_keeps_entry_dv01():
    days = tuple(pd.bdate_range("2019-06-13", periods=4).date)
    front = pd.DataFrame(
        {
            "session_date": days,
            "instrument_id": [1, 1, 2, 2],
            "symbol": ["A", "A", "B", "B"],
            "mark_px": [100.0, 101.0, 109.0, 110.0],
            "dv01_bp": [5.0, 9.0, 9.0, 9.0],
        }
    )
    others = pd.Series([110.0], index=pd.MultiIndex.from_tuples([(days[1], 2)]))
    marks = held_contract_returns(front, others).set_index("session_date")
    path = hedge_path(marks, days)
    np.testing.assert_allclose(path.long_bp, [0.0, 20.0, -20.0, 20.0])
    assert path.rolls.tolist() == [0, 1, 0, 0]
    assert path.gaps.sum() == 0
    assert hedge_path(marks, days[1:]).rolls.sum() == 0
    assert hedge_path(marks, days[:2]).rolls.sum() == 0


def test_sample_boundaries_guard_before_any_price_read():
    with pytest.raises(HoldoutSealedError):
        read_futures_marks(["ZN"], end="2023-01-03", sample="validation")
    with pytest.raises(HoldoutSealedError):
        read_cash_prices(sample="holdout")
    with pytest.raises(ValueError, match="outside development"):
        read_cash_prices(end="2021-01-01", sample="development")
    with pytest.raises(ValueError, match="outside validation"):
        resolve_range("validation", start="2020-12-31")
