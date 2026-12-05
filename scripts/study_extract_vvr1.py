#!/usr/bin/env python3
"""Build VVR-1 inputs from CARRY-1 and normalized CME equity futures bars.

Usage: uv run --locked python scripts/study_extract_vvr1.py [--data-dir PATH] [--output-dir PATH]

The default destination is <data-dir>/studies/vvr1. Use a fresh destination for each build.
"""

import argparse
import json
import shutil
import tomllib
from datetime import date, time
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import pandas as pd
from pandas.tseries.holiday import GoodFriday, USFederalHolidayCalendar

from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.data import store
from ustalpha.data._duckdb import sql_string_literal
from ustalpha.data.frames import utc_frame
from ustalpha.studies.vvr1 import NAME

# USD per index point, as specified in the VVR-1 data brief (2026-12-04).
MULTIPLIERS = {"ES": 50, "MES": 5, "NQ": 20, "YM": 5, "RTY": 50}
REQUIRED_ROOTS = ("ES", "MES", "NQ", "YM")
NY = "America/New_York"


def _holiday_candidates(dates: pd.Series) -> pd.Series:
    # CME's holiday schedules include non-federal dates. Some candidate days are full sessions.
    start, end = dates.min() - pd.Timedelta(days=1), dates.max()
    federal = USFederalHolidayCalendar().holidays(start, end)
    thanksgiving = federal[(federal.month == 11) & (federal.day >= 22)]
    holidays = (
        federal.union(GoodFriday.dates(start, end))
        .union(thanksgiving + pd.Timedelta(days=1))
        .union(pd.to_datetime(["2018-12-05"]))  # CME SER-8289, national day of mourning
    )
    independence_eve = dates.dt.month.eq(7) & dates.dt.day.between(1, 3)
    christmas_eve = dates.dt.month.eq(12) & dates.dt.day.between(22, 24)
    new_years_eve = dates.dt.month.eq(12) & dates.dt.day.eq(31)
    return dates.isin(holidays) | independence_eve | christmas_eve | new_years_eve


def equity_daily(con: duckdb.DuckDBPyConnection, start: date, cutoff: date) -> pd.DataFrame:
    """Equity session volume and current and previous marks of the current front contract."""
    roots = ", ".join(map(sql_string_literal, MULTIPLIERS))
    table = utc_frame(
        con.execute(
            f"""
            WITH bars AS (
                SELECT root, session_date, instrument_id, symbol, close, volume, ts_event,
                       timezone('{NY}', ts_event)::TIME AS local_time
                FROM norm_ohlcv_1m
                WHERE root IN ({roots}) AND year BETWEEN year($start) AND year($end - 1)
                    AND session_date >= $start AND session_date < $end
                    AND isodow(session_date) BETWEEN 1 AND 5
                    AND regexp_full_match(symbol, root || '[HMUZ][0-9]{{1,2}}')
                    AND ts_event >= timezone('{NY}', session_date::TIMESTAMP - INTERVAL 6 HOURS)
                    AND ts_event < timezone('{NY}', session_date::TIMESTAMP + INTERVAL 17 HOURS)
            ), contracts AS (
                SELECT root, session_date, instrument_id, symbol, sum(volume) AS contracts_traded,
                       max(ts_event) AS last_bar,
                       max(ts_event) FILTER (WHERE in_mark AND close IS NOT NULL) AS mark_ts,
                       arg_max(close, ts_event) FILTER (WHERE in_mark) AS mark_close
                FROM (SELECT *, local_time BETWEEN TIME '15:00' AND TIME '15:59' AS in_mark FROM bars)
                GROUP BY root, session_date, instrument_id, symbol
            ), volumes AS (
                SELECT root, session_date, CAST(sum(contracts_traded) AS BIGINT) AS volume_contracts,
                       max(last_bar) AS last_bar
                FROM contracts GROUP BY root, session_date
            ), sessions AS (
                SELECT session_date, lag(session_date) OVER (ORDER BY session_date) AS prev_session_date,
                       timezone('{NY}', max(last_bar))::TIME AS last_market_time
                FROM volumes GROUP BY session_date
            ), marks_by_symbol AS (
                SELECT root, session_date, symbol, max(mark_ts) AS mark_ts,
                       arg_max(mark_close, mark_ts) AS mark_close
                FROM contracts GROUP BY root, session_date, symbol
            )
            SELECT r.root, s.session_date, f.front_symbol, b.mark_close AS close, b.mark_ts,
                   s.prev_session_date, p.mark_close AS prev_close, p.mark_ts AS prev_mark_ts,
                   v.volume_contracts, s.last_market_time,
                   timezone('{NY}', s.session_date::TIMESTAMP + INTERVAL 17 HOURS) AS available_at,
                   b.mark_ts IS NULL OR timezone('{NY}', b.mark_ts)::TIME < TIME '15:59' AS missing_1559,
                   coalesce(timezone('{NY}', b.mark_ts)::TIME < TIME '15:59', false) AS used_fallback,
                   coalesce(timezone('{NY}', p.mark_ts)::TIME < TIME '15:59', false) AS prev_used_fallback
            FROM sessions s CROSS JOIN (SELECT DISTINCT root FROM volumes) r
            LEFT JOIN rolls f ON f.root = r.root AND f.session_date = s.session_date
            LEFT JOIN contracts b ON b.root = r.root AND b.session_date = s.session_date
                AND b.instrument_id = f.front_id AND b.symbol = f.front_symbol
            LEFT JOIN marks_by_symbol p ON p.root = r.root AND p.session_date = s.prev_session_date
                AND p.symbol = f.front_symbol
            LEFT JOIN volumes v ON v.root = r.root AND v.session_date = s.session_date
            ORDER BY r.root, s.session_date
            """,
            {"start": start, "end": cutoff},
        ).df()
    )
    if table.empty:
        msg = "No outright equity futures bars in the requested sessions"
        raise ValueError(msg)
    dates = pd.to_datetime(table["session_date"])
    holiday_shortened = _holiday_candidates(dates) & table["last_market_time"].lt(time(16))
    return table.drop(columns="last_market_time").assign(
        session_date=dates.dt.date,
        prev_session_date=pd.to_datetime(table["prev_session_date"]).dt.date,
        contract_multiplier=table["root"].map(MULTIPLIERS),
        holiday_shortened=holiday_shortened,
    )


def build_extract(data: Path, output: Path) -> dict[str, object]:
    """Write a fresh VVR-1 extract and return the manifest metadata."""
    if output.exists() or output.is_symlink():
        msg = f"Extract already exists: {output}"
        raise FileExistsError(msg)
    windows = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())[NAME]
    start, cutoff = map(date.fromisoformat, (windows["development"][0], windows["holdout"][0]))
    carry = data / "studies" / "carry1"
    source = json.loads((carry / "MANIFEST.json").read_text())
    if source["study"] != "CARRY-1" or source["span"] != [start.isoformat(), cutoff.isoformat()]:
        msg = (
            "VVR-1 requires the CARRY-1 extract with matching development start and holdout cutoff"
        )
        raise ValueError(msg)
    with store.connect(data) as con:
        table = equity_daily(con, start, cutoff)
    roots = table["root"].unique().tolist()
    if missing := set(REQUIRED_ROOTS).difference(roots):
        msg = f"Required equity roots have no outright bars: {sorted(missing)}"
        raise ValueError(msg)
    spans = (
        table.loc[table["volume_contracts"].notna()]
        .groupby("root")["session_date"]
        .agg(["min", "max"])
    )
    manifest = {
        **source,
        "study": "VVR-1",
        "windows": windows,
        "source_extract": "carry1",
        "sources": {"bars": "norm/v1/ohlcv-1m", "fronts": "ref/v1/rolls_volume.parquet"},
        "equity_roots": roots,
        "contract_multipliers": {root: MULTIPLIERS[root] for root in roots},
        "equity_session_hours_ny": "18:00 prior evening to 17:00 session date",
        "equity_spans": spans.astype(str).to_dict(orient="index"),
        "counts": {**source["counts"], "equity/daily": len(table)},
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=f".{output.name}-", dir=output.parent) as temp:
        staged = Path(temp) / output.name
        shutil.copytree(carry, staged)
        (staged / "equity").mkdir()
        table.to_parquet(staged / "equity" / "daily.parquet", index=False)
        (staged / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
        staged.rename(output)
    return manifest


def main() -> None:
    """Parse local paths and build the extract."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    output = args.output_dir or args.data_dir / "studies" / NAME
    build_extract(args.data_dir, output)
    print(f"Wrote VVR-1 extract to {output}")


if __name__ == "__main__":
    main()
