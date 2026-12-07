import calendar
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ustalpha.data.cash import (
    add_yields,
    coupon_period,
    price_from_yield,
    settlement_date,
    yield_from_price,
)


def _back_six_months(day: date, eom: bool) -> date:
    year, month = (day.year, day.month - 6) if day.month > 6 else (day.year - 1, day.month + 6)
    last = calendar.monthrange(year, month)[1]
    return date(year, month, last if eom else min(day.day, last))


def _reference_dirty(y: float, coupon: float, maturity: date, settle: date) -> float:
    """Independent cash-flow sum (street convention, simple interest in the last period)."""
    eom = maturity.day == calendar.monthrange(maturity.year, maturity.month)[1]
    dates = [maturity]
    while dates[-1] > settle:
        dates.append(_back_six_months(dates[-1], eom))
    prev, coupons = dates[-1], sorted(dates[:-1])
    w = (coupons[0] - settle).days / (coupons[0] - prev).days
    if len(coupons) == 1:
        return (100 + coupon / 2) / (1 + w * y / 2)
    flows = [coupon / 2] * len(coupons)
    flows[-1] += 100
    return sum(cf / (1 + y / 2) ** (w + k) for k, cf in enumerate(flows))


def _days(*values: str) -> np.ndarray:
    return np.array(values, dtype="datetime64[D]")


def test_coupon_period_regular_and_month_end() -> None:
    prev, nxt, n = coupon_period(
        _days("2026-12-08", "2027-10-01", "2026-12-01", "2026-11-15"),
        _days("2036-11-15", "2028-02-29", "2033-11-30", "2036-11-15"),
    )
    assert list(prev.astype(str)) == ["2026-11-15", "2027-08-31", "2026-11-30", "2026-11-15"]
    assert list(nxt.astype(str)) == ["2027-05-15", "2028-02-29", "2027-05-31", "2027-05-15"]
    assert list(n) == [20, 1, 14, 20]


def test_par_bond_on_a_coupon_date_yields_its_coupon() -> None:
    out = yield_from_price(
        np.array([100.0, 100.0]),
        np.array([4.0, 5.375]),
        _days("2036-11-15", "2056-11-15"),
        _days("2026-11-15", "2026-11-15"),
    )
    np.testing.assert_allclose(out, [4.0, 5.375], atol=1e-8)


@pytest.mark.parametrize(
    ("coupon", "maturity", "settle", "y"),
    [
        (5.0, date(2036, 11, 15), date(2026, 12, 4), 0.0501),
        (4.625, date(2033, 11, 30), date(2026, 12, 4), 0.0472),
        (2.375, date(2027, 1, 15), date(2026, 12, 4), 0.031),  # final period
        (0.0, date(2027, 3, 4), date(2026, 12, 4), 0.037),  # 13-week bill
        (0.0, date(2027, 11, 26), date(2026, 12, 4), 0.036),  # 52-week bill
        (12.0, date(2013, 8, 15), date(2008, 6, 3), 0.025),
        (0.125, date(2030, 4, 15), date(2021, 3, 1), -0.012),  # negative real yield
    ],
)
def test_matches_an_independent_cash_flow_sum(
    coupon: float, maturity: date, settle: date, y: float
) -> None:
    dirty = _reference_dirty(y, coupon, maturity, settle)
    prev, nxt, _ = coupon_period(_days(str(settle)), _days(str(maturity)))
    accrued = coupon / 2 * (settle - prev[0].item()).days / (nxt[0].item() - prev[0].item()).days
    clean = dirty - accrued
    args = (np.array([coupon]), _days(str(maturity)), _days(str(settle)))
    assert yield_from_price(np.array([clean]), *args)[0] == pytest.approx(100 * y, abs=1e-7)
    assert price_from_yield(np.array([100 * y]), *args)[0] == pytest.approx(clean, abs=1e-9)


def test_short_bill_is_simple_interest() -> None:
    # 91 days to maturity inside a 182-day virtual period: P = 100 / (1 + w y / 2).
    out = yield_from_price(
        np.array([99.0]), np.array([0.0]), _days("2027-03-05"), _days("2026-12-04")
    )
    prev, nxt, _ = coupon_period(_days("2026-12-04"), _days("2027-03-05"))
    w = 91 / (nxt[0] - prev[0]).astype(int)
    assert out[0] == pytest.approx(100 * 2 * (100 / 99 - 1) / w, abs=1e-8)


def test_missing_or_invalid_inputs_give_nan() -> None:
    out = yield_from_price(
        np.array([np.nan, 99.0, 0.0]),
        np.array([1.0, 1.0, 1.0]),
        _days("2030-01-15", "2026-01-15", "2030-01-15"),
        _days("2026-01-02", "2026-01-15", "2026-01-02"),
    )
    assert np.isnan(out).all()


@settings(max_examples=200, deadline=None)
@given(
    y=st.floats(-1.0, 15.0),
    coupon=st.sampled_from([0.0, 0.125, 1.5, 4.625, 7.25]),
    years=st.floats(0.02, 30.0),
    offset=st.integers(0, 4000),
)
def test_round_trip(y: float, coupon: float, years: float, offset: int) -> None:
    settle = date(2010, 1, 4) + timedelta(days=offset)
    maturity = settle + timedelta(days=max(1, round(years * 365.25)))
    args = (np.array([coupon]), _days(str(maturity)), _days(str(settle)))
    price = price_from_yield(np.array([y]), *args)
    assert yield_from_price(price, *args)[0] == pytest.approx(y, abs=1e-6)


def test_add_yields_types_callables_and_settlement() -> None:
    frame = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-12-04", "2026-12-04", "2008-06-02"]),
            "security_type": ["note", "frn", "bond"],
            "coupon_pct": [5.0, 4.363, 12.0],
            "maturity": pd.to_datetime(["2036-11-15", "2028-10-31", "2013-08-15"]),
            "call_date": pd.to_datetime([None, None, "2008-08-15"]),
            "buy_px": [99.953125, 99.98, np.nan],
            "sell_px": [99.9375, 99.97, 101.84375],
            "eod_px": [np.nan, 99.97, 101.875],
        }
    )
    out = add_yields(frame)
    settle = settlement_date(frame["date"], frame["security_type"])
    assert settle.iloc[0] == pd.Timestamp("2026-12-07")  # Friday -> Monday
    bills = settlement_date(pd.Series(pd.to_datetime(["2026-12-04"])), pd.Series(["bill"]))
    assert bills.iloc[0] == pd.Timestamp("2026-12-04")  # bills settle on the price date
    assert 5.0 < out["buy_yield_pct"].iloc[0] < 5.02
    assert np.isnan(out["eod_yield_pct"].iloc[0])
    assert out.loc[1, ["buy_yield_pct", "sell_yield_pct", "eod_yield_pct"]].isna().all()
    # Priced to its August 2008 call, not to its 2013 maturity (yield to worst).
    assert 0 < out["sell_yield_pct"].iloc[2] < 5
    to_maturity = yield_from_price(
        np.array([101.84375]), np.array([12.0]), _days("2013-08-15"), _days("2008-06-03")
    )
    assert to_maturity[0] > 11
