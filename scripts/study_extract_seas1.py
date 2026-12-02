#!/usr/bin/env python3
"""Build the SEAS-1 study extract: the only data the four independent studies may read.

Usage: uv run --locked python scripts/study_extract_seas1.py
       uv run --locked python scripts/study_extract_seas1.py --holdout-run   # Claude only, once

``--holdout-run`` writes ``data/studies/seas1_full/`` through the holdout end, for the one
holdout run (``research/signals/SEAS-1/HOLDOUT.md``); workers never read it.

Writes ``data/studies/seas1/`` (local, never committed). Every row from the holdout start declared
in ``configs/holdouts.toml`` ``[seas1]`` on is physically removed:
- ``bars_1m/root=<R>/part.parquet``: 1-minute OHLCV of the session's front AND second contract
  (``rolls_volume``), 07:00-16:00 New York on weekdays, with ``is_front``;
- ``sessions.parquet``: one row per CME session (ZN): bars, first and last bar time on the
  session's own New York date, ``regular`` (more than 300 one-minute bars);
- ``instruments.parquet``, ``rolls.parquet``, ``dataset_condition.parquet``, ``quality.csv``;
- ``MANIFEST.json``.
Calendars (auctions, FOMC, BLS releases) are public files in ``configs/``.
"""

from __future__ import annotations

import datetime as dt
import json
import shutil
import sys
import tomllib
from pathlib import Path

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.data._duckdb import connect_utc
from ustalpha.data._duckdb import sql_string_literal as lit

DATA = REPO_ROOT / "data"
NORM, REF, PANELS = DATA / "norm" / "v1", DATA / "ref" / "v1", DATA / "panels"
OUT = DATA / "studies" / "seas1"
ROOTS = ["ZT", "ZF", "ZN", "TN", "ZB", "UB"]
NY = "America/New_York"


def main() -> int:
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["seas1"]
    h0, start = win["holdout"][0], win["development"][0]
    out = OUT
    if "--holdout-run" in sys.argv:
        out = OUT.with_name("seas1_full")
        h0 = (dt.date.fromisoformat(win["holdout"][1]) + dt.timedelta(days=1)).isoformat()
    return build(win, start, h0, out)


def build(win: dict[str, object], start: str, h0: str, OUT: Path) -> int:  # noqa: N803
    """Write the extract for sessions in [start, h0) to ``OUT``."""
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    con = connect_utc()
    span = f"session_date >= DATE '{start}' AND session_date < DATE '{h0}'"
    rolls = f"read_parquet({lit(REF / 'rolls_volume.parquet')})"
    con.execute(
        f"COPY (SELECT * FROM {rolls} WHERE root IN ({','.join(lit(r) for r in ROOTS)}) "
        f"AND {span}) TO {lit(OUT / 'rolls.parquet')} (FORMAT parquet)"
    )
    shutil.copy2(REF / "instruments.parquet", OUT / "instruments.parquet")
    shutil.copy2(DATA / "meta" / "dataset_condition.parquet", OUT / "dataset_condition.parquet")
    shutil.copy2(CONFIG_DIR / "data_quality.csv", OUT / "quality.csv")

    zn = PANELS / "rates_1m" / "v1" / "root=ZN" / "**" / "*.parquet"
    con.execute(
        f"""COPY (
            SELECT session_date, count(*) AS n_bars,
                   min(strftime(timezone('{NY}', ts), '%H:%M')) AS first_hm_own_date,
                   max(strftime(timezone('{NY}', ts), '%H:%M')) AS last_hm_own_date,
                   count(*) > 300 AS regular
            FROM read_parquet({lit(zn)}, hive_partitioning = true)
            WHERE {span} AND CAST(timezone('{NY}', ts) AS DATE) = session_date
            GROUP BY 1 ORDER BY 1
        ) TO {lit(OUT / "sessions.parquet")} (FORMAT parquet)"""
    )
    counts: dict[str, int] = {}
    for root in ROOTS:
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
              AND dayofweek(timezone('{NY}', b.ts_event)) BETWEEN 1 AND 5
              AND strftime(timezone('{NY}', b.ts_event), '%H:%M') >= '07:00'
              AND strftime(timezone('{NY}', b.ts_event), '%H:%M') < '16:00'
            ORDER BY b.ts_event
        """
        con.execute(f"COPY ({q}) TO {lit(dst / 'part.parquet')} (FORMAT parquet, COMPRESSION zstd)")
        n = con.execute(
            f"SELECT count(*) FROM read_parquet({lit(dst / 'part.parquet')})"
        ).fetchone()
        counts[f"bars_1m/{root}"] = int(n[0]) if n else 0
    n = con.execute(
        f"SELECT count(*) FROM read_parquet({lit(OUT / 'sessions.parquet')})"
    ).fetchone()
    counts["sessions"] = int(n[0]) if n else 0
    manifest = {
        "study": "SEAS-1",
        "windows": win,
        "excluded": f"every row with session_date >= {h0} (holdout and later)",
        "span": [start, h0],
        "roots": ROOTS,
        "hours_ny": ["07:00", "16:00"],
        "counts": counts,
    }
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    desk = DATA / "private" / "execution_cost_desk.toml"
    if (
        desk.is_file()
    ):  # the desk's cost model (owner-approved for the researchers; never committed)
        shutil.copy2(desk, OUT / "desk_cost.toml")
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
