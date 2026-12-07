"""Synthetic checks for the registered clocks, contract changes, and ES signal timing."""

from datetime import date

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal
from study import NY, emr1_trades

from ustalpha.eval.lookahead import assert_causal


def _utc(day: str, clock: str) -> pd.Timestamp:
    return pd.Timestamp(f"{day} {clock}", tz=NY).tz_convert("UTC")


def _fixture() -> tuple[pd.DataFrame, pd.DataFrame]:
    rates = [
        ("2020-11-30", "15:00", 1, "ZFH1", 110.0, True),
        ("2020-12-30", "16:00", 1, "ZFH1", 110.0, True),
        ("2020-12-31", "15:00", 1, "ZFH1", 110.0, True),
        ("2020-12-31", "16:00", 1, "ZFH1", 112.0, True),
        ("2021-01-04", "15:00", 1, "ZFH1", 111.0, True),
        ("2021-01-28", "16:00", 1, "ZFH1", 100.0, True),
        ("2021-01-29", "15:00", 1, "ZFH1", 100.0, True),
        ("2021-01-29", "15:59", 2, "ZFM1", 98.0, False),
        ("2021-01-29", "16:00", 1, "ZFH1", 100.0, True),
        ("2021-01-29", "16:00", 2, "ZFM1", 99.0, False),
        ("2021-02-01", "15:00", 2, "ZFM1", 101.0, True),
        ("2021-02-01", "15:59", 2, "ZFM1", 102.0, True),
        ("2021-02-02", "16:00", 2, "ZFM1", 101.0, True),
    ]
    equity = [
        ("2020-11-30", "14:54", 3, "ESH1", 98.0, 100.0),
        ("2020-12-30", "14:54", 3, "ESH1", 105.0, 107.0),
        ("2020-12-30", "15:54", 3, "ESH1", 108.0, 110.0),
        ("2020-12-31", "14:54", 3, "ESH1", 115.0, 120.0),
        ("2020-12-31", "15:53", 3, "ESH1", 115.0, 119.0),
        ("2020-12-31", "15:55", 3, "ESH1", 117.0, 118.0),
        ("2021-01-04", "15:54", 3, "ESH1", 116.0, 115.0),
        ("2021-01-04", "15:59", 3, "ESH1", 115.0, 120.0),
        ("2021-01-05", "07:00", 4, "ESM1", 240.0, 237.0),
        ("2021-01-05", "15:54", 4, "ESM1", 230.0, 225.0),
        ("2021-01-28", "15:54", 4, "ESM1", 220.0, 213.0),
        ("2021-01-29", "14:54", 4, "ESM1", 240.0, 250.0),
        ("2021-01-29", "15:54", 4, "ESM1", 212.0, 210.0),
        ("2021-01-29", "15:55", 4, "ESM1", 210.0, 220.0),
        ("2021-01-29", "15:59", 4, "ESM1", 220.0, 257.0),
        ("2021-02-02", "07:00", 4, "ESM1", 245.0, 250.0),
    ]
    schema = ["session_date", "clock", "instrument_id", "symbol", "open"]
    return (
        _timestamps(pd.DataFrame(rates, columns=[*schema, "is_front"])).assign(close=500.0),
        _timestamps(pd.DataFrame(equity, columns=[*schema, "close"])),
    )


def _timestamps(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.assign(
        ts=[
            _utc(day, clock)
            for day, clock in zip(frame["session_date"], frame["clock"], strict=True)
        ],
        session_date=pd.to_datetime(frame["session_date"]).dt.date,
    ).drop(columns="clock")


def _run(rates: pd.DataFrame, es: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    return emr1_trades(
        rates, es, root="ZF", clock="registered", es_mark="clock-5", start=start, end=end
    )


def test_marks_anchor_roll_and_next_marked_session() -> None:
    """The next front supplies both exact opens and the missing first exit is skipped."""
    rates, es = _fixture()
    before_rates, before_es = rates.copy(deep=True), es.copy(deep=True)
    dec, jan = _run(rates, es, date(2020, 12, 1), date(2021, 1, 31)).itertuples(index=False)
    assert (dec.e, dec.e_plus_1, dec.clock, dec.side) == (
        date(2020, 12, 31),
        date(2021, 1, 4),
        "15:00",
        -1,
    )
    assert dec.exit_ts == _utc("2021-01-04", "15:00")
    assert dec.gross_bp == pytest.approx(-1e4 * (111 / 110 - 1) / 4.1)
    assert jan.es_start_session == date(2020, 12, 30)
    assert jan.x_pct == pytest.approx(100 * ((120 / 110) * (210 / 240) - 1))
    assert (jan.e, jan.e_plus_1, jan.clock, jan.side, jan.contract) == (
        date(2021, 1, 29),
        date(2021, 2, 2),
        "16:00",
        1,
        "ZFM1",
    )
    assert jan.signal_ready_ts == _utc("2021-01-29", "15:55")
    assert jan.entry_ts == _utc("2021-01-29", "16:00")
    assert jan.exit_ts == _utc("2021-02-02", "16:00")
    assert jan.gross_bp == pytest.approx(1e4 * (101 / 99 - 1) / 4.1)
    assert_frame_equal(rates, before_rates)
    assert_frame_equal(es, before_es)


def test_missing_marks_and_exact_flat_are_auditable() -> None:
    """A missing mark never borrows another minute or an old contract's open."""
    rates, es = _fixture()
    january = date(2021, 1, 1), date(2021, 1, 31)
    jan_entry = rates["ts"].eq(_utc("2021-01-29", "16:00"))
    missing_second = _run(rates.loc[~(jan_entry & ~rates["is_front"])], es, *january).iloc[0]
    assert missing_second["exclusion_reason"] == "no_entry_mark_in_exit_front"
    assert missing_second["contract"] == "ZFM1"
    assert pd.isna(missing_second["gross_bp"])
    missing_front = _run(rates.loc[~(jan_entry & rates["is_front"])], es, *january).iloc[0]
    assert (missing_front["e"], missing_front["e_plus_1"]) == (date(2021, 1, 28), date(2021, 2, 2))

    flat = es.copy()
    flat.loc[flat["ts"].eq(_utc("2021-01-29", "15:54")), "close"] = 220.0
    result = _run(rates, flat, *january).iloc[0]
    assert (result["side"], result["x_pct"], result["exclusion_reason"]) == (
        0,
        0.0,
        "zero_es_return",
    )
    assert pd.isna(result["gross_bp"])
    assert _run(rates, es, date(2021, 1, 30), january[1]).empty
    feb = _run(rates, es, date(2021, 2, 1), date(2021, 2, 28)).iloc[0]
    assert feb["exclusion_reason"] == "no_joint_month_end_mark"


def test_equity_signal_is_causal_at_a_fixed_eligible_month_end() -> None:
    """Exercise the price feature on a truncatable UTC index with fixed rates metadata."""
    rates, es = _fixture()
    e = date(2021, 1, 29)
    indexed = es.set_index("ts")
    metadata = indexed.drop(columns=["open", "close"])

    def signal(prices: pd.DataFrame) -> pd.Series:
        current = prices.join(metadata).rename_axis("ts").reset_index()
        ledger = _run(rates, current, e, e).dropna(subset=["x_pct"])
        return ledger.set_index("signal_ready_ts")["x_pct"]

    assert_causal(signal, indexed[["open", "close"]], cut_points=10)
