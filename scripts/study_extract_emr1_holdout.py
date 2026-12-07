#!/usr/bin/env python3
"""Build the EMR-1 holdout extract: ES, ZF and ZN 1-minute bars for sessions 2023-02-15..2026-11-20.

Usage: uv run --locked python scripts/study_extract_emr1_holdout.py

EMR-1's holdout (``research/signals/EMR-1/HOLDOUT.md``, ``configs/holdouts.toml`` ``[emr1]``
holdout 2023-03-20..2026-11-20) scores the month ends E of 2023-03..2026-10 once. This script only
copies data; it computes no price statistic and prints row counts only (never the cost). Writes
``data/studies/emr1_holdout/`` (local, never committed) with the layout of ``data/studies/emr1/``
(``scripts/study_extract_emr1.py``), built the same way from the same sources:

- ``bars_1m/root=ZF`` and ``bars_1m/root=ZN``: 1-minute OHLCV of each session's front and second
  contract (``rolls_volume``), 07:00-17:00 New York on weekdays, with ``is_front``;
- ``xbars_1m/root=ES``: 1-minute OHLCV of the previous New York day's most traded ES outright (by
  07:00-16:00 volume; the REB-1 construction), 07:00-16:00 New York on weekdays. The pick is made
  on volume from 2023-02-01 so that 2023-02-15 uses the previous day's contract, as a continuous
  build does;
- ``sessions.parquet`` (the SEAS-1 construction from the ZN panel), ``rolls.parquet`` (ZF and ZN),
  ``instruments.parquet``, ``dataset_condition.parquet`` and ``quality.csv`` (the current project
  tables);
- ``desk_cost.toml``: the desk's cost per order at USD 3k DV01 for ZF and ZN only, written by the
  round-1 extract's ``desk_at_decision_size`` from the private desk table;
- ``MANIFEST.json``.

Sessions 2023-02-15..2026-11-20, both included: the ES mark on E of February 2023 starts the March
2023 signal (HOLDOUT.md), and the October 2026 trade exits on 2026-11-02. Before writing, the rows of
2023-02-15..2023-03-17 (already in the round-1 extract) are checked equal to the round-1 extract's
(every column of the bars, rolls and sessions); the build refuses if they differ. Refuses to
overwrite an existing extract, and refuses once ``research/signals/EMR-1/holdout/results.json``
exists.
"""

import argparse
import json
import shutil
import sys
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import duckdb

from ustalpha.config import CONFIG_DIR, DATA_DIR, REPO_ROOT
from ustalpha.data._duckdb import connect_utc
from ustalpha.data._duckdb import sql_string_literal as lit
from ustalpha.eval import desk_cost

sys.path.insert(0, str(Path(__file__).resolve().parent))
from study_extract_emr1 import desk_at_decision_size

START, END = "2023-02-15", "2026-11-20"  # sessions, both included (HOLDOUT.md)
ES_PICK_FROM = "2023-02-01"  # volume history for the first day's previous-day ES pick
OVERLAP_END = "2023-03-17"  # last session of the round-1 extract
HOLDOUT = ["2023-03-20", "2026-11-20"]
ROOTS = ("ZF", "ZN")
CROSS = ("ES",)
ES_MONTHS = "[HMUZ]"
HOURS_NY = ("07:00", "17:00")
ES_HOURS_NY = ("07:00", "16:00")
NY = "America/New_York"
NORM, REF, PANELS = DATA_DIR / "norm" / "v1", DATA_DIR / "ref" / "v1", DATA_DIR / "panels"
DESK = DATA_DIR / "private" / "execution_cost_desk.toml"
ROUND1 = DATA_DIR / "studies" / "emr1"
OUTPUT = DATA_DIR / "studies" / "emr1_holdout"
RESULTS = REPO_ROOT / "research" / "signals" / "EMR-1" / "holdout" / "results.json"


def _count(con: duckdb.DuckDBPyConnection, path: Path) -> int:
    n = con.execute(f"SELECT count(*) FROM read_parquet({lit(path)})").fetchone()
    return int(n[0]) if n else 0


def rates_query(root: str, rolls: Path) -> str:
    """SQL of ``root``'s front and second contract bars, 07:00-17:00 New York, in the span."""
    src = NORM / "ohlcv-1m" / f"root={root}" / "**" / "*.parquet"
    hm = f"strftime(timezone('{NY}', b.ts_event), '%H:%M')"
    return f"""
        SELECT b.ts_event AS ts, b.session_date, b.instrument_id, b.symbol,
               b.open, b.high, b.low, b.close, b.volume,
               b.instrument_id = f.front_id AS is_front
        FROM read_parquet({lit(src)}, hive_partitioning = true, union_by_name = true) b
        JOIN (SELECT * FROM read_parquet({lit(rolls)}) WHERE root = {lit(root)}) f
          ON f.session_date = b.session_date
         AND (b.instrument_id = f.front_id OR b.instrument_id = f.second_id)
        WHERE b.session_date >= DATE '{START}' AND b.session_date <= DATE '{END}'
          AND dayofweek(timezone('{NY}', b.ts_event)) BETWEEN 1 AND 5
          AND {hm} >= '{HOURS_NY[0]}' AND {hm} < '{HOURS_NY[1]}'
        ORDER BY b.ts_event
    """


def es_query(root: str = "ES") -> str:
    """SQL of the previous New York day's most traded ES outright, 07:00-16:00 New York."""
    src = NORM / "ohlcv-1m" / f"root={root}" / "**" / "*.parquet"
    pat = f"^{root}{ES_MONTHS}[0-9]{{1,2}}$"
    local = f"timezone('{NY}', ts_event)"
    return f"""
        WITH b AS (
            SELECT ts_event AS ts, instrument_id, symbol, open, high, low, close, volume,
                   CAST({local} AS DATE) AS ny_date
            FROM read_parquet({lit(src)}, hive_partitioning = true, union_by_name = true)
            WHERE regexp_matches(symbol, {lit(pat)})
              AND dayofweek({local}) BETWEEN 1 AND 5
              AND strftime({local}, '%H:%M') >= '{ES_HOURS_NY[0]}'
              AND strftime({local}, '%H:%M') < '{ES_HOURS_NY[1]}'
              AND CAST({local} AS DATE) >= DATE '{ES_PICK_FROM}'
              AND CAST({local} AS DATE) <= DATE '{END}'
        ), v AS (
            SELECT ny_date, symbol, sum(volume) AS vol FROM b GROUP BY 1, 2
        ), top AS (
            SELECT ny_date, arg_max(symbol, vol) AS top_symbol FROM v GROUP BY 1
        ), pick AS (  -- yesterday's most traded contract (known before the day)
            SELECT ny_date, lag(top_symbol) OVER (ORDER BY ny_date) AS symbol FROM top
        )
        SELECT b.ts, b.ny_date AS session_date, b.instrument_id, b.symbol,
               b.open, b.high, b.low, b.close, b.volume
        FROM b JOIN pick USING (ny_date, symbol)
        WHERE b.ny_date >= DATE '{START}'
        ORDER BY b.ts
    """


def sessions_query() -> str:
    """SQL of one row per CME session (ZN panel; the SEAS-1 construction)."""
    zn = PANELS / "rates_1m" / "v1" / "root=ZN" / "**" / "*.parquet"
    return f"""
        SELECT session_date, count(*) AS n_bars,
               min(strftime(timezone('{NY}', ts), '%H:%M')) AS first_hm_own_date,
               max(strftime(timezone('{NY}', ts), '%H:%M')) AS last_hm_own_date,
               count(*) > 300 AS regular
        FROM read_parquet({lit(zn)}, hive_partitioning = true)
        WHERE session_date >= DATE '{START}' AND session_date <= DATE '{END}'
          AND CAST(timezone('{NY}', ts) AS DATE) = session_date
        GROUP BY 1 ORDER BY 1
    """


def overlap_differences(con: duckdb.DuckDBPyConnection, new: Path, old: Path) -> tuple[int, int]:
    """Rows of 2023-02-15..2023-03-17 only in the new table, and only in the round-1 table."""
    span = f"session_date >= DATE '{START}' AND session_date <= DATE '{OVERLAP_END}'"
    a = f"(SELECT * FROM read_parquet({lit(new)}) WHERE {span})"
    b = f"(SELECT * FROM read_parquet({lit(old)}) WHERE {span})"
    out: list[int] = []
    for x, y in ((a, b), (b, a)):
        n = con.execute(f"SELECT count(*) FROM (SELECT * FROM {x} EXCEPT ALL SELECT * FROM {y})")
        row = n.fetchone()
        out.append(int(row[0]) if row else 0)
    return out[0], out[1]


def check_windows(win: dict[str, Any]) -> None:
    """Refuse if the registered holdout differs from HOLDOUT.md's."""
    if list(win["holdout"]) != HOLDOUT:
        raise ValueError(f"[emr1] holdout {win['holdout']} differs from HOLDOUT.md {HOLDOUT}")


def build(output: Path, *, win: dict[str, Any], round1: Path = ROUND1) -> dict[str, int]:
    """Write the extract to ``output`` (which must not exist); return the row counts."""
    check_windows(win)
    if RESULTS.exists():
        raise FileExistsError("the EMR-1 holdout has run (holdout/results.json exists)")
    output = output.resolve()
    if output.exists():
        raise FileExistsError(f"extract already exists (frozen; never overwritten): {output}")
    if not (round1 / "MANIFEST.json").is_file():
        raise FileNotFoundError(f"round-1 extract {round1} is needed for the overlap check")
    if not DESK.is_file():
        raise FileNotFoundError("the desk cost table is missing")
    output.parent.mkdir(parents=True, exist_ok=True)
    con = connect_utc()
    counts: dict[str, int] = {}
    with TemporaryDirectory(prefix=".emr1_holdout-", dir=output.parent) as staging:
        out = Path(staging) / "extract"
        out.mkdir()
        roots = ",".join(lit(r) for r in ROOTS)
        rolls_in = f"read_parquet({lit(REF / 'rolls_volume.parquet')})"
        con.execute(f"COPY (SELECT * FROM {rolls_in} WHERE root IN ({roots}) "
                    f"AND session_date >= DATE '{START}' AND session_date <= DATE '{END}' "
                    f"ORDER BY root, session_date) TO {lit(out / 'rolls.parquet')} (FORMAT parquet)")  # fmt: skip
        counts["rolls"] = _count(con, out / "rolls.parquet")
        shutil.copy2(REF / "instruments.parquet", out / "instruments.parquet")
        shutil.copy2(
            DATA_DIR / "meta" / "dataset_condition.parquet", out / "dataset_condition.parquet"
        )
        shutil.copy2(CONFIG_DIR / "data_quality.csv", out / "quality.csv")
        con.execute(
            f"COPY ({sessions_query()}) TO {lit(out / 'sessions.parquet')} (FORMAT parquet)"
        )
        counts["sessions"] = _count(con, out / "sessions.parquet")
        tables: dict[str, tuple[Path, Path]] = {
            "rolls": (out / "rolls.parquet", round1 / "rolls.parquet"),
            "sessions": (out / "sessions.parquet", round1 / "sessions.parquet"),
        }
        for root in ROOTS:
            dst = out / "bars_1m" / f"root={root}"
            dst.mkdir(parents=True)
            q = rates_query(root, out / "rolls.parquet")
            con.execute(
                f"COPY ({q}) TO {lit(dst / 'part.parquet')} (FORMAT parquet, COMPRESSION zstd)"
            )
            counts[f"bars_1m/{root}"] = _count(con, dst / "part.parquet")
            tables[f"bars_1m/{root}"] = (
                dst / "part.parquet",
                round1 / "bars_1m" / f"root={root}" / "part.parquet",
            )
        for root in CROSS:
            dst = out / "xbars_1m" / f"root={root}"
            dst.mkdir(parents=True)
            con.execute(
                f"COPY ({es_query(root)}) TO {lit(dst / 'part.parquet')} (FORMAT parquet, COMPRESSION zstd)"
            )
            counts[f"xbars_1m/{root}"] = _count(con, dst / "part.parquet")
            tables[f"xbars_1m/{root}"] = (
                dst / "part.parquet",
                round1 / "xbars_1m" / f"root={root}" / "part.parquet",
            )
        overlap = {name: overlap_differences(con, new, old) for name, (new, old) in tables.items()}
        if bad := {k: v for k, v in overlap.items() if any(v)}:
            raise ValueError(
                "rows of 2023-02-15..2023-03-17 differ from the round-1 extract "
                f"(only new, only round 1): {bad}"
            )
        text, desk_roots = desk_at_decision_size(DESK.read_text(), ROOTS)
        if tuple(desk_roots) != ROOTS:
            raise ValueError(f"desk table lacks a root: found {desk_roots}")
        (out / "desk_cost.toml").write_text(text)
        manifest = {
            "study": "EMR-1 holdout",
            "windows": win,
            "span": [START, END],
            "span_note": "sessions (rates: CME session_date; ES: New York date), both included",
            "roots": list(ROOTS),
            "cross_roots": list(CROSS),
            "hours_ny": {"rates": list(HOURS_NY), "ES": list(ES_HOURS_NY)},
            "sources": {
                "rates": "Databento GLBX.MDP3 ohlcv-1m (norm v1), front and second contract from "
                "ref rolls_volume (the round-1 construction)",
                "ES": "Databento GLBX.MDP3 ohlcv-1m (norm v1), the previous New York day's most "
                "traded outright (the REB-1 construction)",
                "desk_cost": f"desk-v1 cost per order at USD {desk_cost.DECISION_K:g}k DV01 only",
            },
            "overlap_check": f"rows of {START}..{OVERLAP_END} equal to the round-1 extract "
            f"(every column): {sorted(tables)}",
            "desk_cost_roots": desk_roots,
            "counts": counts,
        }
        (out / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
        out.rename(output)
    return counts


def main(argv: list[str] | None = None) -> int:
    """Write the extract and print its row counts."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args(argv)
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["emr1"]
    counts = build(args.output, win=win)
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
