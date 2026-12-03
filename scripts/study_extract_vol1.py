#!/usr/bin/env python3
"""Build the VOL-1 study extract: ZN option panel and futures bars, holdout removed.

Usage: uv run --locked python scripts/study_extract_vol1.py
       uv run --locked python scripts/study_extract_vol1.py --holdout-run   # Claude only, once

Same futures construction as ``study_extract_seas2.py`` with the ``[vol1]`` windows (ZN and ZF only).
Writes ``data/studies/vol1/`` (local, never committed) for CME sessions before the holdout
(``--holdout-run``: ``vol1_full`` through 35 days after its end, for the last one-month exits):
- ``bars_1m/root=<R>/part.parquet``: 1-minute OHLCV of the session's front and second contract
  (``rolls_volume``), ALL hours (18:00 the previous evening to 17:00 New York), with ``is_front``;
- ``sessions.parquet``: per ZN session, bar count, first and last bar (New York time) and whether
  the first (18:00) and last (16:00) hours have bars;
- ``rolls.parquet``, ``instruments.parquet``, ``dataset_condition.parquet``, ``quality.csv``,
  ``desk_cost.toml`` (desk execution cost; never committed), ``MANIFEST.json``;
- ``options/expiries.parquet`` and ``options/constant_maturity.parquet``: the ZN option panel
  (``data/features/v1/zn_option_iv``) with every row available (``available_at``) before the end.
"""

from __future__ import annotations

import datetime as dt
import json
import shutil
import sys
import tomllib

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.data._duckdb import connect_utc
from ustalpha.data._duckdb import sql_string_literal as lit

DATA = REPO_ROOT / "data"
NORM, REF = DATA / "norm" / "v1", DATA / "ref" / "v1"
OUT = DATA / "studies" / "vol1"
ROOTS = ["ZF", "ZN"]
NY = "America/New_York"


def main() -> int:
    """Write the extract."""
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["vol1"]
    start, end, out = win["development"][0], win["holdout"][0], OUT
    if "--holdout-run" in sys.argv:
        out = OUT.with_name("vol1_full")
        end = (dt.date.fromisoformat(win["holdout"][1]) + dt.timedelta(days=35)).isoformat()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    con = connect_utc()
    span = f"session_date >= DATE '{start}' AND session_date < DATE '{end}'"
    rolls = f"read_parquet({lit(REF / 'rolls_volume.parquet')})"
    roots = ",".join(lit(r) for r in ROOTS)
    con.execute(f"COPY (SELECT * FROM {rolls} WHERE root IN ({roots}) AND {span}) "
                f"TO {lit(out / 'rolls.parquet')} (FORMAT parquet)")  # fmt: skip
    shutil.copy2(REF / "instruments.parquet", out / "instruments.parquet")
    shutil.copy2(DATA / "meta" / "dataset_condition.parquet", out / "dataset_condition.parquet")
    shutil.copy2(CONFIG_DIR / "data_quality.csv", out / "quality.csv")
    zn = NORM / "ohlcv-1m" / "root=ZN" / "**" / "*.parquet"
    con.execute(f"""COPY (
        SELECT session_date, count(*) AS n_bars,
               min(timezone('{NY}', ts_event)) AS first_bar_ny,
               max(timezone('{NY}', ts_event)) AS last_bar_ny,
               bool_or(hour(timezone('{NY}', ts_event)) = 18) AS has_first_hour,
               bool_or(hour(timezone('{NY}', ts_event)) = 16) AS has_last_hour
        FROM read_parquet({lit(zn)}, hive_partitioning = true, union_by_name = true)
        WHERE {span} GROUP BY 1 ORDER BY 1
    ) TO {lit(out / "sessions.parquet")} (FORMAT parquet)""")
    counts: dict[str, int] = {}
    for root in ROOTS:
        src = NORM / "ohlcv-1m" / f"root={root}" / "**" / "*.parquet"
        dst = out / "bars_1m" / f"root={root}"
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
            ORDER BY b.ts_event
        """
        con.execute(f"COPY ({q}) TO {lit(dst / 'part.parquet')} (FORMAT parquet, COMPRESSION zstd)")
        n = con.execute(
            f"SELECT count(*) FROM read_parquet({lit(dst / 'part.parquet')})"
        ).fetchone()
        counts[f"bars_1m/{root}"] = int(n[0]) if n else 0
    manifest = {"study": "VOL-1", "windows": win, "span": [start, end], "roots": ROOTS,
                "hours_ny": "all (CME session)", "counts": counts}  # fmt: skip
    (out / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    panel = DATA / "features" / "v1" / "zn_option_iv"
    (out / "options").mkdir(exist_ok=True)
    for table in ("expiries", "constant_maturity"):
        src_t = panel / table / "**" / "*.parquet"
        con.execute(f"""COPY (SELECT * FROM read_parquet({lit(src_t)}, hive_partitioning = true)
                     WHERE available_at < TIMESTAMPTZ '{end} 00:00:00+00')
                     TO {lit(out / "options" / f"{table}.parquet")} (FORMAT parquet)""")  # fmt: skip
        n = con.execute(f"SELECT count(*), max(available_at) FROM "
                        f"read_parquet({lit(out / 'options' / f'{table}.parquet')})").fetchone()  # fmt: skip
        counts[f"options/{table}"] = int(n[0]) if n else 0
        print(table, n)
    manifest["counts"] = counts
    (out / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    desk = DATA / "private" / "execution_cost_desk.toml"
    if desk.is_file():
        shutil.copy2(desk, out / "desk_cost.toml")
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
