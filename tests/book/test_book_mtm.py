"""Known-answer tests of daily marks, fill clocks and fail-closed reconciliation."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from ustalpha.book.ledger import WindowSet, open_trades, sleeve_daily, study_window_daily
from ustalpha.book.mtm import (
    MarkMismatchError,
    TradeTotal,
    booking_delta,
    fixed_gross,
    reconcile_trade,
)
from ustalpha.book.mtm_replay import Marking, replay_sleeve
from ustalpha.book.mtm_sources import Extract, Fill, Leg, fixed_path, relative_path


@pytest.mark.parametrize("side", [1, -1])
def test_fills_marks_and_costs_reconcile_on_their_sessions(side):
    days = pd.Index(pd.bdate_range("2022-06-23", periods=4).date)
    marks = pd.Series([102.0, np.nan, 103.0, 99.0], index=days)
    gross = fixed_gross(marks, entry_px=100.0, exit_px=101.0, bp_per_point=side * 2.0)
    legacy = TradeTotal(exit_day=days[-1], gross_bp=side * 2.0, net_bp=side * 2.0 - 0.4)
    daily, error = reconcile_trade(gross, legacy)

    assert daily["gross_bp"].tolist() == [side * 4.0, 0.0, side * 2.0, -side * 4.0]
    assert (daily["gross_bp"] - daily["net_bp"]).tolist() == pytest.approx([0.2, 0, 0, 0.2])
    assert daily["net_bp"].sum() == pytest.approx(legacy.net_bp)
    assert marks.isna().sum() == 1
    assert error == 0.0
    np.testing.assert_allclose(booking_delta(daily, legacy).sum(), 0.0, atol=1e-12)


def test_same_session_charges_both_orders_and_source_rounding_is_explicit():
    day = date(2022, 6, 23)
    gross = fixed_gross(pd.Series([99.0], index=[day]), entry_px=100.0, exit_px=101.0,
                        bp_per_point=1.0)  # fmt: skip
    legacy = TradeTotal(exit_day=day, gross_bp=1.000004, net_bp=0.600004)
    with pytest.raises(MarkMismatchError, match="beyond source precision"):
        reconcile_trade(gross, legacy)
    daily, error = reconcile_trade(gross, legacy, rounding_bp=5e-6)
    assert error == pytest.approx(4e-6)
    assert daily.loc[day].tolist() == pytest.approx([1.000004, 0.600004], abs=1e-12)


def _write_extract(directory, rows, *, fronts=None):
    bars = directory / "bars_1m" / "root=ZN" / "part.parquet"
    bars.parent.mkdir(parents=True)
    frame = pd.DataFrame(rows, columns=["ts", "session_date", "symbol", "open", "close"])
    frame = frame.assign(ts=pd.to_datetime(frame["ts"], utc=True),
                         session_date=pd.to_datetime(frame["session_date"]).dt.date,
                         instrument_id=frame["symbol"].map({"ZNH2": 12, "ZNM2": 22}))  # fmt: skip
    frame.to_parquet(bars, index=False)
    if fronts is not None:
        pd.DataFrame(fronts, columns=["session_date", "front_symbol"]).assign(root="ZN").to_parquet(
            directory / "rolls.parquet", index=False
        )
    return Extract(directory=directory)


def test_extract_marks_are_causal_across_dst_and_fills_use_their_own_clocks(tmp_path):
    days = pd.Index(pd.bdate_range("2022-03-11", periods=3).date)
    rows = [
        ("2022-03-11 19:00:00", days[0], "ZNH2", 100, 98),  # 14:00 entry open
        ("2022-03-11 19:59:00", days[0], "ZNH2", 98, 101),  # 14:59 EST bar close
        ("2022-03-11 20:00:00", days[0], "ZNH2", 101, 999),  # unavailable by 15:00
        ("2022-03-14 18:59:00", days[1], "ZNH2", 102, 103),  # 14:59 EDT bar close
        ("2022-03-14 19:00:00", days[1], "ZNH2", 103, 999),
        ("2022-03-14 18:59:00", days[1], "ZNM2", 200, 300),
        ("2022-03-15 14:29:00", days[2], "ZNH2", 104, 105),  # 10:30 EDT exit fill
        ("2022-03-15 18:59:00", days[2], "ZNH2", 105, 999),  # after exit
    ]
    tape = _write_extract(tmp_path, rows)
    leg = Leg(root="ZN", symbol="ZNH2", weight=1.0, entry=Fill(minute=840, field="open"),
              exit=Fill(minute=630, lookback=5))  # fmt: skip
    replay = fixed_path(tape, days, [leg])
    assert replay.gross.tolist() == pytest.approx(np.array([1, 2, 2]) * 100 / 6.3)
    revised_rows = [(*r[:-1], -500) if r[-1] == 999 else r for r in rows]
    revised = fixed_path(_write_extract(tmp_path / "alternative", revised_rows), days, [leg])
    pd.testing.assert_series_equal(revised.gross, replay.gross)


def test_roll_marks_each_return_on_one_dated_contract(tmp_path):
    days = pd.Index(pd.bdate_range("2022-03-14", periods=3).date)
    rows = [
        ("2022-03-14 18:59:00", days[0], "ZNH2", 100, 100),
        ("2022-03-14 18:59:00", days[0], "ZNM2", 200, 200),
        ("2022-03-15 18:59:00", days[1], "ZNM2", 202, 202),
        ("2022-03-16 18:59:00", days[2], "ZNM2", 205, 205),
    ]
    fronts = list(zip(days, ["ZNH2", "ZNM2", "ZNM2"], strict=True))
    tape = _write_extract(tmp_path, rows, fronts=fronts)
    expected = np.array([0.0, 2 / 200, 3 / 202]) * 1e4 / 6.3
    np.testing.assert_allclose(relative_path(tape, "ZN", days), expected, atol=1e-12)


def test_replay_keeps_trade_window_and_falls_back_as_a_sleeve(tmp_path):
    days = pd.Index(pd.bdate_range("2021-12-29", periods=5).date, name="session_date")
    rows = [(f"{day} 19:59:00", day, "ZNH2", 100 + i, 100 + i) for i, day in enumerate(days)]
    _write_extract(tmp_path / "studies" / "eom1", rows)
    ws = WindowSet(key="eom1", development=(days[0], days[2]), validation=(days[3], days[4]),
                   forbidden=())  # fmt: skip
    gross0, gross1 = 4 / 100 * 1e4 / 6.3, 2 / 102 * 1e4 / 6.3
    trades = pd.DataFrame({"entry_day": [days[0], days[2]], "exit_day": [days[4], days[4]],
                           "study_window": ["development", "development"],
                           "gross_bp": [gross0, gross1], "net_bp": [gross0 - 0.4, gross1 - 0.4],
                           "study_contract": ["ZNH2", "ZNH2"]})  # fmt: skip

    def mark(rows):
        base = Marking(
            book=sleeve_daily(rows, days, ws),
            admission=study_window_daily(rows, days, ws),
            open=open_trades(rows, days),
        )
        return base, replay_sleeve("EOM-1", "eom1", rows, data=tmp_path, calendar=days, legacy=base)

    base, replay = mark(trades)
    assert replay.marked == 2
    assert replay.book.loc[days[0], "net_bp"] == pytest.approx(-0.2)
    assert replay.book.loc[days[2], "net_bp"] == pytest.approx(gross0 / 4 - 0.2)
    assert replay.book["active"].all()
    assert replay.admission.query("window == 'development'")["net_bp"].sum() == pytest.approx(
        trades["net_bp"].sum()
    )
    assert replay.admission.query("window == 'validation'")["net_bp"].eq(0).all()
    assert replay.admission.query("window == 'development'").loc[days[3], "active"]
    pd.testing.assert_series_equal(replay.open, base.open)

    bad = trades.copy()
    bad.loc[1, "gross_bp"] += 2e-9
    bad.loc[1, "net_bp"] += 2e-9
    base, replay = mark(bad)
    assert replay.holds == 2
    assert replay.marked == 0
    assert replay.max_error_bp == pytest.approx(2e-9, rel=1e-5)
    assert "1 rows" in replay.failures[0]
    pd.testing.assert_frame_equal(replay.book, base.book)
