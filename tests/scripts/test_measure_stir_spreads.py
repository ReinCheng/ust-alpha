from datetime import date

import pandas as pd
import pytest

from scripts import measure_stir_spreads as measurement
from ustalpha.data._duckdb import connect_utc


def test_half_spread_requires_consecutive_sided_same_session_prints_and_definition_ticks():
    t0 = pd.Timestamp("2026-06-01 22:00", tz="UTC")
    one, two = date(2026, 6, 1), date(2026, 6, 2)
    observations = [
        (one, -10, "A", 95.000, 4),
        (one, 0, "B", 95.005, 21),
        (two, 1, "A", 95.000, 1),
        (two, 2, "N", 95.005, 1),
        (two, 3, "B", 95.005, 3),
        (two, 64, "A", 95.000, 1),
        (two, 124, "B", 94.995, 6),
        (two, 135, "A", 94.990, 1),
    ]
    tape = pd.DataFrame(
        [
            (
                day,
                t0 + pd.Timedelta(seconds=elapsed),
                t0 + pd.Timedelta(seconds=elapsed),
                1,
                "SR3Z6",
                sequence,
                price,
                size,
                side,
                True,
            )
            for sequence, (day, elapsed, side, price, size) in enumerate(observations)
        ],
        columns=[
            "trade_date",
            "ts_recv",
            "ts_event",
            "instrument_id",
            "symbol",
            "sequence",
            "price",
            "size",
            "side",
            "outright",
        ],
    )
    ranks = pd.DataFrame(
        {
            "trade_date": [one, two],
            "instrument_id": 1,
            "symbol": "SR3Z6",
            "contract_key": "SR3|2027-03",
            "family": "quarterly",
            "position": 2,
            "rank_source": "Settlement",
        }
    )
    definitions = pd.DataFrame(
        {
            "root": ["SR3", "SR3"],
            "contract_key": "SR3|2027-03",
            "symbol": "SR3Z6",
            "instrument_id": 1,
            "activated_at": t0 - pd.Timedelta(days=30),
            "security_update_action": "A",
            "tick_px": [0.005, 0.0025],
            "definition_at": [t0 - pd.Timedelta(days=1), t0 + pd.Timedelta(seconds=130)],
        }
    )
    with connect_utc() as con:
        con.register("stir_tape", tape)
        con.register("stir_ranks", ranks)
        con.register("stir_definitions", definitions)
        pairs = con.execute(measurement.PAIRS_SQL, {"root": "SR3"}).df().set_index("size_bucket")
    assert set(pairs.index) == {"1", "6-20", "21-100"}
    assert pairs.loc["21-100", "half_ticks"] == pytest.approx(0.5)
    assert pairs.loc["21-100", "half_bp"] == pytest.approx(0.25)
    assert pairs.loc["6-20", "half_bp"] == pytest.approx(-0.25)
    assert pairs.loc["1", ["prior_tick_px", "tick_px"]].tolist() == [0.005, 0.0025]


def test_listed_spread_counts_include_unsigned_prints_and_require_the_dated_legs():
    trade_date = date(2026, 6, 1)
    receipt = pd.Timestamp(trade_date, tz="UTC") + pd.Timedelta(hours=15)
    symbol = "SR3Z6-SR3H7"
    with connect_utc() as con:
        con.register(
            "stir_tape",
            pd.DataFrame(
                {
                    "trade_date": [trade_date, trade_date, trade_date],
                    "instrument_id": [8, 8, 9],
                    "symbol": symbol,
                    "side": ["A", "N", "B"],
                    "ts_recv": receipt,
                    "strategy": "Calendar",
                }
            ),
        )
        con.execute(
            """
            CREATE TABLE stir_listed AS
            SELECT 8 AS instrument_id, ? AS symbol, 'Calendar' AS strategy,
                ?::TIMESTAMPTZ - INTERVAL 1 HOUR AS definition_at,
                ?::TIMESTAMPTZ - INTERVAL 1 DAY AS activation,
                ?::TIMESTAMPTZ + INTERVAL 1 DAY AS expiration,
                'A' AS security_update_action, 2 AS leg_count,
                [{'id': 1, 'symbol': 'SR3Z6'}, {'id': 2, 'symbol': 'SR3H7'}] AS legs
        """,
            [symbol, receipt, receipt, receipt],
        )
        con.register(
            "stir_ranks",
            pd.DataFrame(
                {
                    "trade_date": [trade_date, trade_date],
                    "instrument_id": [1, 2],
                    "symbol": ["SR3Z6", "SR3H7"],
                    "contract_month": [date(2026, 12, 1), date(2027, 3, 1)],
                    "position": [2, 3],
                    "family": "quarterly",
                    "rank_source": "Settlement",
                }
            ),
        )
        counts = con.execute(measurement.LISTED_COUNTS_SQL).df().set_index("matched")
    assert counts.loc[True, ["position", "months", "trades"]].tolist() == [2, 3, 2]
    assert counts.loc[False, "trades"] == 1
