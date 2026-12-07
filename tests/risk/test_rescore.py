import runpy
from pathlib import Path

import duckdb
import pandas as pd


def test_operation_marks_exclude_the_bar_starting_at_the_deadline() -> None:
    script = Path(__file__).resolve().parents[2] / "research/risk/RISK-1/rescore.py"
    sql = runpy.run_path(str(script))["MARK_SQL"]
    day = pd.Timestamp("2022-03-09")
    deadline = pd.Timestamp("2022-03-09 15:30", tz="UTC")
    rolls = pd.DataFrame(
        {
            "root": ["ZN"],
            "session_date": [day],
            "front_id": [1],
            "front_symbol": ["ZNH2"],
            "second_id": [2],
            "second_symbol": ["ZNM2"],
        }
    )
    bars = pd.DataFrame(
        {
            "root": ["ZN"] * 5,
            "year": [2022] * 5,
            "session_date": [day] * 5,
            "instrument_id": [1] * 5,
            "symbol": ["ZNH2"] * 5,
            "ts_event": pd.to_datetime(
                [
                    "2022-03-09 15:14",
                    "2022-03-09 15:15",
                    "2022-03-09 15:30",
                    "2022-03-09 19:59",
                    "2022-03-09 20:00",
                ],
                utc=True,
            ),
            "close": [1.0, 2.0, 3.0, 4.0, 5.0],
        }
    )
    with duckdb.connect() as con:
        con.execute("SET TimeZone = 'UTC'")
        con.register("rolls", rolls)
        con.register("norm_ohlcv_1m", bars)
        con.register("ops_deadlines", pd.DataFrame({"mark_at": [deadline]}))
        marks = con.execute(sql, [["ZN"], ["ZN"]]).df()
    assert marks["close_px"].tolist() == [2.0, 4.0]
    assert marks["daily"].tolist() == [False, True]
