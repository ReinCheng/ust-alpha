#!/usr/bin/env python3
"""Build the OPS-1 study extract: CARRY-1 plus TN and UB bars and the Fed operation tables, before 2023.

Usage: uv run --locked python scripts/study_extract_ops1.py

OPS-1 (``research/signals/OPS-1/README.md``) uses operation days 2010-08..2022-12 for development and
validation; its holdout is Treasury buybacks 2024-05..2026-11, so no row from 2023 on is kept and no
buyback row is copied. Writes ``data/studies/ops1/`` (local, never committed):
- a copy of every file of ``data/studies/carry1/`` (ZT, ZF, ZN, ZB 1-minute bars, all hours, sessions
  before 2023; sessions, instruments, quality, desk cost, GSW, EFFR);
- ``bars_1m/root=TN`` and ``bars_1m/root=UB`` on the CARRY-1 construction (front and second contract,
  all hours, ``is_front``); TN from its CME launch on 2016-01-11 only;
- ``rolls.parquet`` rebuilt for ZT, ZF, ZN, TN, ZB, UB;
- ``ops/fed_tsy_ops.csv`` and ``ops/fed_ambs_ops.csv``: the New York Fed's Treasury and agency MBS
  operation results (``scripts/fetch_ops.py``) dated before 2023-01-01;
- ``MANIFEST.json``.
"""

from __future__ import annotations

import json
import shutil
import sys
import tomllib
from pathlib import Path

import pandas as pd

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.data._duckdb import connect_utc
from ustalpha.data._duckdb import sql_string_literal as lit

DATA = REPO_ROOT / "data"
NORM, REF = DATA / "norm" / "v1", DATA / "ref" / "v1"
CARRY = DATA / "studies" / "carry1"
OPS = DATA / "ops"
OUT = DATA / "studies" / "ops1"
NEW_ROOTS = ("TN", "UB")
TN_LAUNCH = "2016-01-11"  # CME launch of Ultra 10-Year futures; earlier TN rows are another product
ALL_ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
CUT = "2023-01-01"


def cut_ops(src: Path, dst: Path, date_col: str) -> int:
    """Copy an operation table keeping rows dated before ``CUT``; return the row count."""
    ops = pd.read_csv(src, comment="#", dtype=str)
    ops = ops[ops[date_col] < CUT]
    dst.parent.mkdir(parents=True, exist_ok=True)
    ops.to_csv(dst, index=False)
    return len(ops)


def main() -> int:
    """Write the extract."""
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["ops1"]
    start = "2010-06-07"
    if win["validation"][1] >= CUT or win["holdout"][0] < CUT:
        sys.exit("ops1 windows must end validation before 2023 and start the holdout after it")
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(CARRY, OUT)
    con = connect_utc()
    span = f"session_date >= DATE '{start}' AND session_date < DATE '{CUT}'"
    rolls = f"read_parquet({lit(REF / 'rolls_volume.parquet')})"
    roots = ",".join(lit(r) for r in ALL_ROOTS)
    con.execute(f"COPY (SELECT * FROM {rolls} WHERE root IN ({roots}) AND {span}) "
                f"TO {lit(OUT / 'rolls.parquet')} (FORMAT parquet)")  # fmt: skip
    counts: dict[str, int] = dict(json.loads((CARRY / "MANIFEST.json").read_text())["counts"])
    for root in NEW_ROOTS:
        src = NORM / "ohlcv-1m" / f"root={root}" / "**" / "*.parquet"
        dst = OUT / "bars_1m" / f"root={root}"
        dst.mkdir(parents=True, exist_ok=True)
        q = f"""
            SELECT b.ts_event AS ts, b.session_date, b.instrument_id, b.symbol,
                   b.open, b.high, b.low, b.close, b.volume,
                   b.instrument_id = f.front_id AS is_front
            FROM read_parquet({lit(src)}, hive_partitioning = true, union_by_name = true) b
            JOIN (SELECT * FROM {rolls} WHERE root = {lit(root)}) f
              ON f.session_date = b.session_date
             AND (b.instrument_id = f.front_id OR b.instrument_id = f.second_id)
            WHERE {span.replace("session_date", "b.session_date")}
              AND (b.root IS DISTINCT FROM 'TN' OR b.session_date >= DATE '{TN_LAUNCH}')
            ORDER BY b.ts_event
        """
        con.execute(f"COPY ({q}) TO {lit(dst / 'part.parquet')} (FORMAT parquet, COMPRESSION zstd)")
        n = con.execute(
            f"SELECT count(*) FROM read_parquet({lit(dst / 'part.parquet')})"
        ).fetchone()
        counts[f"bars_1m/{root}"] = int(n[0]) if n else 0
    counts["ops/fed_tsy_ops"] = cut_ops(
        OPS / "fed_tsy_ops.csv", OUT / "ops" / "fed_tsy_ops.csv", "operationDate"
    )
    counts["ops/fed_ambs_ops"] = cut_ops(
        OPS / "fed_ambs_ops.csv", OUT / "ops" / "fed_ambs_ops.csv", "operationDate"
    )
    manifest = {
        "study": "OPS-1",
        "windows": win,
        "span": [start, CUT],
        "roots": list(ALL_ROOTS),
        "hours_ny": "all (CME session)",
        "sources": {
            "futures": "CARRY-1 construction (Databento GLBX.MDP3 ohlcv-1m, rolls_volume)",
            "ops": "New York Fed Markets Data API, tsy and ambs results summary (scripts/fetch_ops.py)",
        },
        "counts": counts,
    }
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    if not (OUT / "desk_cost.toml").is_file():
        print("warning: desk_cost.toml missing from the CARRY-1 extract")
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
