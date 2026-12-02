#!/usr/bin/env python3
"""Build ``features/v1/tickflow_1m``: tick-rule signed volume per minute from 1-second bars.

Usage: uv run --locked python scripts/build_tickflow.py [ROOT ...]

For every 1-second bar (``norm/v1/ohlcv-1s``) the sign is that of the change of its close from the
previous 1-second bar of the same contract; a zero change keeps the last non-zero sign (the tick
rule, Lee and Ready 1991, applied to 1-second bars). Volume is summed per minute and contract into
``buy_volume`` (sign +), ``sell_volume`` (sign -) and ``unsigned_volume`` (no sign yet). The minute is
the bar's start (UTC); its values are known at the minute's end (``available_at``).

Against true aggressor flow (``flow_1m``, 2025-12..2026-11) the one-minute imbalance correlates
0.37 (TN) to 0.58 (ZN); the sign agrees on 66-77% of minutes. It is a noisy proxy with 16 years of
history. Writes ``data/features/v1/tickflow_1m/root=<R>/year=<Y>/part.parquet``.
"""

from __future__ import annotations

import sys

import duckdb

from ustalpha.config import REPO_ROOT
from ustalpha.data._duckdb import connect_utc
from ustalpha.data._duckdb import sql_string_literal as lit

DATA = REPO_ROOT / "data"
SRC = DATA / "norm" / "v1" / "ohlcv-1s"
OUT = DATA / "features" / "v1" / "tickflow_1m"
ROOTS = ["ZT", "ZF", "ZN", "TN", "ZB", "UB"]


def build(con: duckdb.DuckDBPyConnection, root: str) -> int:
    """Write one root, year by year; returns the number of minute rows."""
    files = SRC / f"root={root}" / "**" / "*.parquet"
    src = f"read_parquet({lit(files)}, hive_partitioning = true, union_by_name = true)"
    years = [r[0] for r in con.execute(f"SELECT DISTINCT year FROM {src} ORDER BY 1").fetchall()]
    total = 0
    for y in years:
        dst = OUT / f"root={root}" / f"year={y}"
        dst.mkdir(parents=True, exist_ok=True)
        # The previous second of the same contract may sit in the previous year: start a day early.
        q = f"""
        WITH s AS (
            SELECT instrument_id, symbol, session_date, ts_event, volume::DOUBLE AS v,
                   close - lag(close) OVER w AS d
            FROM {src}
            WHERE year IN ({y - 1}, {y})
            WINDOW w AS (PARTITION BY instrument_id ORDER BY ts_event)
        ), t AS (
            SELECT *, last_value(CASE WHEN d <> 0 THEN sign(d) END IGNORE NULLS) OVER (
                       PARTITION BY instrument_id ORDER BY ts_event
                       ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS tr
            FROM s
        )
        SELECT instrument_id, any_value(symbol) AS symbol, any_value(session_date) AS session_date,
               time_bucket(INTERVAL 1 MINUTE, ts_event) AS minute,
               sum(CASE WHEN tr > 0 THEN v ELSE 0 END) AS buy_volume,
               sum(CASE WHEN tr < 0 THEN v ELSE 0 END) AS sell_volume,
               sum(CASE WHEN tr IS NULL THEN v ELSE 0 END) AS unsigned_volume,
               count(*) AS n_seconds,
               time_bucket(INTERVAL 1 MINUTE, ts_event) + INTERVAL 1 MINUTE AS available_at
        FROM t
        WHERE year(timezone('UTC', ts_event)) = {y}
        GROUP BY instrument_id, time_bucket(INTERVAL 1 MINUTE, ts_event)
        ORDER BY minute, instrument_id
        """
        out = dst / "part.parquet"
        con.execute(f"COPY ({q}) TO {lit(out)} (FORMAT parquet, COMPRESSION zstd)")
        n = con.execute(f"SELECT count(*) FROM read_parquet({lit(out)})").fetchone()
        total += int(n[0]) if n else 0
    return total


def main() -> int:
    """Build the requested roots (default: all six)."""
    con = connect_utc()
    for root in sys.argv[1:] or ROOTS:
        print(root, build(con, root), flush=True)
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
