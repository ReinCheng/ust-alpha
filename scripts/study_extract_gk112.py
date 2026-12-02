#!/usr/bin/env python3
"""Build the GK-112 study extract: the only data the four independent studies may read.

Usage: uv run --locked python scripts/study_extract_gk112.py

Writes ``data/studies/gk112/`` (local, never committed), with the holdout window declared in
``configs/holdouts.toml`` physically removed, so no study can touch it by accident:
- ``bars_1s/root=<R>/year=<Y>/``: 1-second OHLCV of the front contract (rolls_volume) on every
  weekday, 07:30-12:30 New York time (release days and placebo days), with ``session_date``;
- ``bars_1m/root=<R>/``: the rates_1m panel (front contract, full session, flags);
- ``events.parquet``: 08:30 BLS release mornings with their release types;
- ``spreads.parquet``: quoted spread of the front contract per second, 08:25-09:05 on release days
  from 2025-11-28 (bbo-1s), for the cost model;
- ``instruments.parquet``, ``rolls.parquet``, ``dataset_condition.parquet``, ``quality.csv``;
- ``MANIFEST.json``: windows, row counts, and what was excluded.
Workers point ``USTALPHA_DATA_DIR`` here; ``ustalpha.data.store.connect()`` then exposes these as
views (see ``connect_study``).
"""

from __future__ import annotations

import json
import shutil
import sys
import tomllib

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.data._duckdb import connect_utc
from ustalpha.data._duckdb import sql_string_literal as lit
from ustalpha.data.events import load_events

DATA = REPO_ROOT / "data"
NORM, REF, PANELS = DATA / "norm" / "v1", DATA / "ref" / "v1", DATA / "panels"
OUT = DATA / "studies" / "gk112"
ROOTS = ["ZT", "ZF", "ZN", "TN", "ZB", "UB"]
KINDS = ["empsit", "cpi", "ppi", "eci", "ximpim"]


def main() -> int:
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["gk112"]
    h0, h1 = win["holdout"]
    start, end = win["development"][0], win["seen"][1]
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    con = connect_utc()
    keep = f"(session_date < DATE '{h0}' OR session_date > DATE '{h1}')"
    span = f"session_date BETWEEN DATE '{start}' AND DATE '{end}'"

    ev = load_events(KINDS)
    ev = ev[ev["time_utc"].dt.tz_convert("America/New_York").dt.strftime("%H:%M") == "08:30"]
    ev["date"] = ev["time_utc"].dt.tz_convert("America/New_York").dt.date
    days = ev.groupby("date").agg(
        time_utc=("time_utc", "first"), kinds=("event", lambda s: "+".join(sorted(set(s))))
    )
    days = days.reset_index()
    con.register("ev", days)
    con.execute(
        f"COPY (SELECT date AS session_date, time_utc, kinds FROM ev WHERE "
        f"{keep.replace('session_date', 'date')} AND date BETWEEN DATE '{start}' AND DATE '{end}' "
        f"ORDER BY 1) TO {lit(OUT / 'events.parquet')} (FORMAT parquet)"
    )

    rolls = f"read_parquet({lit(REF / 'rolls_volume.parquet')})"
    con.execute(
        f"COPY (SELECT * FROM {rolls} WHERE root IN ({','.join(lit(r) for r in ROOTS)}) "
        f"AND {keep} AND {span}) TO {lit(OUT / 'rolls.parquet')} (FORMAT parquet)"
    )
    shutil.copy2(REF / "instruments.parquet", OUT / "instruments.parquet")
    shutil.copy2(DATA / "meta" / "dataset_condition.parquet", OUT / "dataset_condition.parquet")
    shutil.copy2(CONFIG_DIR / "data_quality.csv", OUT / "quality.csv")

    counts: dict[str, int] = {}
    for root in ROOTS:
        src = NORM / "ohlcv-1s" / f"root={root}" / "**" / "*.parquet"
        dst = OUT / "bars_1s" / f"root={root}"
        q = f"""
            SELECT b.ts_event AS ts, b.session_date, b.instrument_id, b.symbol,
                   b.open, b.high, b.low, b.close, b.volume, year(b.ts_event) AS year
            FROM read_parquet({lit(src)}, hive_partitioning = true, union_by_name = true) b
            JOIN (SELECT * FROM {rolls} WHERE root = {lit(root)}) f
              ON f.session_date = b.session_date AND f.front_id = b.instrument_id
            WHERE {keep.replace("session_date", "b.session_date")}
              AND {span.replace("session_date", "b.session_date")}
              AND dayofweek(timezone('America/New_York', b.ts_event)) BETWEEN 1 AND 5
              AND strftime(timezone('America/New_York', b.ts_event), '%H:%M') >= '07:30'
              AND strftime(timezone('America/New_York', b.ts_event), '%H:%M') < '12:30'
        """
        dst.mkdir(parents=True, exist_ok=True)
        con.execute(
            f"COPY ({q}) TO {lit(dst)} (FORMAT parquet, PARTITION_BY (year), COMPRESSION zstd)"
        )
        n = con.execute(
            f"SELECT count(*) FROM read_parquet({lit(dst / '**' / '*.parquet')})"
        ).fetchone()
        counts[f"bars_1s/{root}"] = int(n[0]) if n else 0

        psrc = PANELS / "rates_1m" / "v1" / f"root={root}" / "**" / "*.parquet"
        pdst = OUT / "bars_1m" / f"root={root}"
        pdst.mkdir(parents=True, exist_ok=True)
        con.execute(
            f"COPY (SELECT * FROM read_parquet({lit(psrc)}, hive_partitioning = true) "
            f"WHERE {keep} AND {span}) TO {lit(pdst / 'part.parquet')} (FORMAT parquet, COMPRESSION zstd)"
        )
        n = con.execute(
            f"SELECT count(*) FROM read_parquet({lit(pdst / 'part.parquet')})"
        ).fetchone()
        counts[f"bars_1m/{root}"] = int(n[0]) if n else 0

    bbo = NORM / "bbo-1s" / "**" / "*.parquet"
    con.execute(
        f"""COPY (
            SELECT q.ts_recv AS ts, q.session_date, f.root, q.instrument_id, q.symbol,
                   q.bid_px_00, q.ask_px_00, q.bid_sz_00, q.ask_sz_00
            FROM read_parquet({lit(bbo)}, hive_partitioning = true, union_by_name = true) q
            JOIN {rolls} f ON f.session_date = q.session_date AND f.front_id = q.instrument_id
            JOIN ev ON ev.date = q.session_date
            WHERE f.root IN ({",".join(lit(r) for r in ROOTS)})
              AND strftime(timezone('America/New_York', q.ts_recv), '%H:%M') BETWEEN '08:25' AND '09:05'
              AND {keep.replace("session_date", "q.session_date")}
        ) TO {lit(OUT / "spreads.parquet")} (FORMAT parquet, COMPRESSION zstd)"""
    )
    n = con.execute(f"SELECT count(*) FROM read_parquet({lit(OUT / 'spreads.parquet')})").fetchone()
    counts["spreads"] = int(n[0]) if n else 0
    n = con.execute(f"SELECT count(*) FROM read_parquet({lit(OUT / 'events.parquet')})").fetchone()
    counts["events"] = int(n[0]) if n else 0

    manifest = {
        "study": "GK-112",
        "windows": win,
        "excluded": f"every row with session_date in [{h0}, {h1}] (holdout)",
        "span": [start, end],
        "roots": ROOTS,
        "bars_1s_hours_ny": ["07:30", "12:30"],
        "event_kinds": KINDS,
        "counts": counts,
    }
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
