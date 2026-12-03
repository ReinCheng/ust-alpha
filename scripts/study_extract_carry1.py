#!/usr/bin/env python3
"""Build the CARRY-1 study extract: ZT/ZF/ZN/ZB bars, GSW curve and EFFR, holdout removed.

Usage: uv run --locked python scripts/study_extract_carry1.py
       uv run --locked python scripts/study_extract_carry1.py --holdout-run   # Claude only, once

Same futures construction as ``study_extract_seas2.py`` with the ``[carry1]`` windows.
Writes ``data/studies/carry1/`` (local, never committed) for CME sessions before the holdout
(``--holdout-run``: ``carry1_full`` through 14 days after its end, for the last weekly exit):
- ``bars_1m/root=<R>/part.parquet``: 1-minute OHLCV of the session's front and second contract
  (``rolls_volume``), ALL hours (18:00 the previous evening to 17:00 New York), with ``is_front``;
- ``sessions.parquet``: per ZN session, bar count, first and last bar (New York time) and whether
  the first (18:00) and last (16:00) hours have bars;
- ``rolls.parquet``, ``instruments.parquet``, ``dataset_condition.parquet``, ``quality.csv``,
  ``desk_cost.toml`` (desk execution cost; never committed), ``MANIFEST.json``;
- ``curves/gsw.parquet``: the Fed GSW curve (``ustalpha.data.gsw.load_gsw_curve``) with every row
  whose ``available_at`` is before the end;
- ``macro/effr.csv``: EFFR (FRED) observations dated before the end.
"""

from __future__ import annotations

import datetime as dt
import json
import shutil
import sys
import tomllib

import pandas as pd

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.data._duckdb import connect_utc
from ustalpha.data._duckdb import sql_string_literal as lit
from ustalpha.data.gsw import load_gsw_curve

DATA = REPO_ROOT / "data"
NORM, REF = DATA / "norm" / "v1", DATA / "ref" / "v1"
OUT = DATA / "studies" / "carry1"
ROOTS = ["ZT", "ZF", "ZN", "ZB"]
NY = "America/New_York"


def main() -> int:
    """Write the extract."""
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["carry1"]
    start, end, out = win["development"][0], win["holdout"][0], OUT
    if "--holdout-run" in sys.argv:
        out = OUT.with_name("carry1_full")
        end = (dt.date.fromisoformat(win["holdout"][1]) + dt.timedelta(days=14)).isoformat()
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
    manifest = {"study": "CARRY-1", "windows": win, "span": [start, end], "roots": ROOTS,
                "hours_ny": "all (CME session)", "counts": counts}  # fmt: skip
    (out / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    (out / "curves").mkdir(exist_ok=True)
    gsw = load_gsw_curve(DATA / "curves" / "feds200628.csv")
    gsw = gsw[gsw["available_at"] < pd.Timestamp(end, tz="UTC")]
    gsw.to_parquet(out / "curves" / "gsw.parquet", index=False)
    counts["curves/gsw"] = len(gsw)
    print("gsw", len(gsw), gsw["date"].max(), gsw["available_at"].max())
    (out / "macro").mkdir(exist_ok=True)
    effr = pd.read_csv(DATA / "macro" / "effr.csv", comment="#", parse_dates=["date"])
    effr = effr[effr["date"] < pd.Timestamp(end)]
    effr.to_csv(out / "macro" / "effr.csv", index=False)
    counts["macro/effr"] = len(effr)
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
