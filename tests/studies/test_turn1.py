"""Known-answer and timing checks for the batch 27 SR1 fly."""

from datetime import date, timedelta
from math import fsum

import pandas as pd
import pytest

from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies.turn1 import (
    ROOT,
    contract_key,
    decision_time,
    delivery_months,
    fly_bp,
    fomc_flag,
    implied_fly_bp,
    known_legs,
    prepare_strip,
    price_plan,
    realised_months_bp,
    scheduled_entry,
    settlement_pnl,
    settlement_sessions,
)

MONTH = date(2020, 11, 1)
ENTRY = date(2020, 10, 29)
LEFT_EXPIRY = date(2020, 10, 30)
BODY_EXPIRY = date(2020, 11, 30)
RIGHT_EXPIRY = date(2020, 12, 31)
EXPIRIES = (LEFT_EXPIRY, BODY_EXPIRY, RIGHT_EXPIRY)


def _row(
    day: date, month: date, expiry: date, price: float, *, tick: float = 0.005
) -> dict[str, date | str | float | pd.Timestamp]:
    return {
        "root": ROOT,
        "family": "monthly",
        "trade_date": day,
        "contract_key": contract_key(month),
        "contract_month": month,
        "last_trade_date": expiry,
        "definition_at": decision_time(day) - pd.Timedelta(days=1),
        "settle_at": decision_time(day) + pd.Timedelta(hours=5),
        "settle_px": price,
        "tick_px": tick,
    }


def test_month_mapping_and_twenty_scheduled_sessions() -> None:
    assert delivery_months(date(2021, 1, 1)) == (
        date(2020, 12, 1),
        date(2021, 1, 1),
        date(2021, 2, 1),
    )
    assert tuple(map(contract_key, delivery_months(date(2029, 12, 1)))) == (
        "SR1|2029-11",
        "SR1|2029-12",
        "SR1|2030-01",
    )
    sessions = settlement_sessions(date(2020, 1, 1), date(2020, 2, 5))
    assert scheduled_entry(date(2020, 2, 1), sessions) == date(2020, 1, 3)
    assert scheduled_entry(date(2020, 2, 1), sessions[3:]) is None


def test_realised_sofr_weights_weekends_holidays_and_month_start() -> None:
    month = date(2021, 5, 1)
    days = pd.bdate_range("2021-04-23", "2021-05-28", tz="UTC")
    fixings = pd.DataFrame(
        {
            "date": days,
            "rate_pct": [1.0 if day.month == 4 else 2.0 for day in days],
            "available_at": days + pd.Timedelta(hours=37),
        }
    )
    fixings.loc[days == pd.Timestamp("2021-05-28", tz="UTC"), "rate_pct"] = 3.0
    fixings.loc[days == pd.Timestamp("2021-05-28", tz="UTC"), "available_at"] = pd.Timestamp(
        "2021-06-01 12:00", tz="UTC"
    )
    cutoff = pd.Timestamp("2021-06-02", tz="UTC")
    rates = realised_months_bp(fixings, [month], known_before=cutoff)
    assert rates[month] == pytest.approx((2 * 100 + 25 * 200 + 4 * 300) / 31)
    assert not realised_months_bp(
        fixings, [month], known_before=pd.Timestamp("2021-06-01 12:00", tz="UTC")
    )
    hole = fixings.loc[fixings["date"] != pd.Timestamp("2021-05-14", tz="UTC")]
    assert not realised_months_bp(hole, [month], known_before=cutoff)


def test_fly_pnl_leg_expiry_missing_mark_and_round_trip() -> None:
    left, body, right = delivery_months(MONTH)
    rows = [
        _row(ENTRY, left, LEFT_EXPIRY, 98.0, tick=0.0025),
        _row(ENTRY, body, BODY_EXPIRY, 97.0),
        _row(ENTRY, right, RIGHT_EXPIRY, 98.0),
        _row(LEFT_EXPIRY, left, LEFT_EXPIRY, 97.5, tick=0.0025),
        _row(LEFT_EXPIRY, body, BODY_EXPIRY, 97.1),
        _row(BODY_EXPIRY, left, LEFT_EXPIRY, 99.0),  # Must never mark the closed wing.
        _row(BODY_EXPIRY, body, BODY_EXPIRY, 98.0, tick=0.0025),
        _row(BODY_EXPIRY, right, RIGHT_EXPIRY, 98.2),
    ]
    strip = prepare_strip(pd.DataFrame(rows).iloc[::-1])
    legs = known_legs(strip, MONTH, ENTRY, decision_time(ENTRY))
    plan = price_plan(strip, legs, ENTRY)
    assert plan is not None
    assert [o.exit for o in plan.orders] == [LEFT_EXPIRY, BODY_EXPIRY, BODY_EXPIRY]
    assert implied_fly_bp(strip, plan) == pytest.approx(100.0)
    assert fly_bp([230.0, 200.0, 220.0]) == -25.0
    fee_bp = 2 * 2.50 / 41.67
    tick_bp = 0.5 * (0.5 * (0.25 + 0.25) + 0.5 + 0.25 + 0.5 * (0.5 + 0.5))
    assert plan.round_trip_bp == pytest.approx(tick_bp + fee_bp)
    assert plan.stress_round_trip_bp == pytest.approx(1.5 * tick_bp + fee_bp)
    book = settlement_pnl(strip, plan, (ENTRY, LEFT_EXPIRY, date(2020, 11, 2), BODY_EXPIRY))
    assert book["gross_bp"].to_list() == pytest.approx([0.0, 35.0, 0.0, 80.0])
    assert fsum(book["net_bp"]) == pytest.approx(115.0 - tick_bp - fee_bp)

    without_exit = strip.drop((BODY_EXPIRY, contract_key(body)))
    with pytest.raises(ValueError, match="missing required SR1 exit"):
        price_plan(without_exit, legs, ENTRY)


def test_expiry_and_future_receipt_at_entry() -> None:
    rows = pd.DataFrame(
        [
            _row(ENTRY, month, expiry, 99.0)
            for month, expiry in zip(delivery_months(MONTH), EXPIRIES, strict=True)
        ]
    )
    decision = decision_time(ENTRY)
    rows.loc[0, "definition_at"] = decision + pd.Timedelta(microseconds=1)
    assert not known_legs(prepare_strip(rows), MONTH, ENTRY, decision)
    rows.loc[0, "definition_at"] = decision
    rows.loc[2, "settle_at"] = decision + pd.Timedelta(days=1)
    strip = prepare_strip(rows)
    legs = known_legs(strip, MONTH, ENTRY, decision)
    assert len(legs) == 3
    assert price_plan(strip, legs, ENTRY) is None


def test_order_decisions_are_causal() -> None:
    days = tuple(date(2020, 10, 1) + timedelta(days=i) for i in range(14))
    observations = pd.DataFrame(
        {"settle_px": 98.0}, index=pd.DatetimeIndex([decision_time(day) for day in days])
    )

    def decide(prices: pd.DataFrame) -> pd.Series:
        rows = [
            _row(t.date(), month, expiry, float(price))
            for t, price in prices["settle_px"].items()
            for month, expiry in zip(delivery_months(MONTH), EXPIRIES, strict=True)
        ]
        marks = prepare_strip(pd.DataFrame(rows))
        return pd.Series(
            [tuple(leg.key for leg in known_legs(marks, MONTH, t.date(), t)) for t in prices.index],
            index=prices.index,
        )

    expected = tuple(map(contract_key, delivery_months(MONTH)))
    assert decide(observations).iloc[0] == expected
    assert decide(observations.assign(settle_px=0.0)).iloc[0] == expected
    assert_causal(decide, observations)


def test_fomc_flag_includes_later_wing_but_obeys_the_read_cut() -> None:
    assert fomc_flag(MONTH, {date(2020, 12, 31)}, date(2020, 12, 31)) is True
    assert fomc_flag(MONTH, {date(2021, 1, 1)}, date(2021, 1, 1)) is False
    assert fomc_flag(MONTH, {date(2020, 12, 31)}, date(2020, 11, 30)) is None
