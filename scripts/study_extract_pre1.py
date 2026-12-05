#!/usr/bin/env python3
"""Build the PRE-1 study extract: 09:25-10:35 ET 1-second ZN and ZF bars, ES minutes, holdout removed.

Usage: uv run --locked python scripts/study_extract_pre1.py

PRE-1 declares the CARRY-1 windows (``[pre1]`` = ``[carry1]`` dates). Writes ``data/studies/pre1/``
(local, never committed):
- a copy of every file of ``data/studies/carry1/`` (ZT, ZF, ZN, ZB 1-minute bars with ``is_front``,
  sessions, rolls, instruments, quality, desk cost, GSW, EFFR; all before 2023);
- ``bars_1s/root=ZN|ZF/part.parquet``: every 1-second bar (all contracts, ``data/norm/v1/ohlcv-1s``)
  whose start lies in 09:25:00-10:34:59 New York on a weekday before 2023-01-01, release day or
  not (the study chooses release and matched non-release days from the calendar);
- ``bars_es_1m/part.parquet``: ES 1-minute bars (all contracts) in the same window;
- ``events/us_1000_rule_releases.csv``: the rule calendar (``scripts/build_calendar_1000.py``),
  rows before 2023 only;
- ``MANIFEST.json`` with the windows, sources and counts.
"""

from __future__ import annotations

import json
import shutil
import sys
import tomllib

import duckdb
import pandas as pd

from ustalpha.config import CONFIG_DIR, REPO_ROOT

DATA = REPO_ROOT / "data"
CARRY = DATA / "studies" / "carry1"
NORM = DATA / "norm" / "v1"
OUT = DATA / "studies" / "pre1"
CAL = CONFIG_DIR / "events" / "us_1000_rule_releases.csv"
WINDOW_SQL = """
    SELECT * EXCLUDE (root, year) FROM read_parquet('{glob}', union_by_name = true)
    WHERE ts_event < TIMESTAMPTZ '{cut} 00:00:00+00'
      AND isodow(timezone('America/New_York', ts_event)) <= 5
      AND strftime(timezone('America/New_York', ts_event), '%H:%M:%S') >= '09:25:00'
      AND strftime(timezone('America/New_York', ts_event), '%H:%M:%S') < '10:35:00'
    ORDER BY ts_event, instrument_id
"""


def window(con: duckdb.DuckDBPyConnection, schema: str, root: str, cut: str) -> pd.DataFrame:
    """Bars of one root in the 09:25-10:35 New York window before ``cut``."""
    frames = []
    for year in range(2010, int(cut[:4])):
        glob = NORM / schema / f"root={root}" / f"year={year}" / "*.parquet"
        frames.append(con.execute(WINDOW_SQL.format(glob=glob, cut=cut)).df())
    return pd.concat(frames, ignore_index=True)


def main() -> int:
    """Write the extract."""
    cfg = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())
    win, carry = cfg["pre1"], cfg["carry1"]
    if win["holdout"][0] != carry["holdout"][0]:
        sys.exit("pre1 must share carry1's holdout start: the copied bars stop there")
    cut = win["holdout"][0]
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(CARRY, OUT)
    con = duckdb.connect()
    counts: dict[str, int] = {}
    for root in ("ZN", "ZF"):
        bars = window(con, "ohlcv-1s", root, cut)
        part = OUT / "bars_1s" / f"root={root}"
        part.mkdir(parents=True)
        bars.to_parquet(part / "part.parquet", index=False)
        counts[f"bars_1s/{root}"] = len(bars)
    es = window(con, "ohlcv-1m", "ES", cut)
    (OUT / "bars_es_1m").mkdir()
    es.to_parquet(OUT / "bars_es_1m" / "part.parquet", index=False)
    counts["bars_es_1m"] = len(es)
    cal = pd.read_csv(CAL)
    cal = cal[cal["date"] < cut]
    (OUT / "events").mkdir()
    cal.to_csv(OUT / "events" / CAL.name, index=False)
    counts["events"] = len(cal)
    manifest = json.loads((CARRY / "MANIFEST.json").read_text())
    manifest.update(
        {
            "study": "PRE-1",
            "windows": win,
            "source_extract": "carry1 (copied unchanged) + 09:25-10:35 ET ZN/ZF 1s and ES 1m bars",
        }
    )
    manifest.setdefault("counts", {}).update(counts)
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"wrote {OUT}: {counts}")
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
