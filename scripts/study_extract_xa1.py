#!/usr/bin/env python3
"""Build the XA-1 study extract: rates bars plus cross-asset futures bars, holdout removed.

Usage: uv run --locked python scripts/study_extract_xa1.py
       uv run --locked python scripts/study_extract_xa1.py --holdout-run   # Claude only, once

Writes ``data/studies/xa1/`` (local, never committed), sessions 2010-06-07 .. 2022-12-31
(``configs/holdouts.toml`` ``[xa1]``; everything from the holdout start on is removed):
- everything of the SEAS-1 extract (rates bars ``bars_1m/root=<R>``, sessions, rolls, instruments,
  quality, dataset condition, desk cost), rebuilt for the same span;
- ``xbars_1m/root=<X>/part.parquet`` for X in ES NQ CL GC 6E 6J: 1-minute OHLCV of the day's most
  traded outright contract (by that New York day's 07:00-16:00 volume; the previous day's choice is
  used, so the choice is known before the day), 07:00-16:00 New York on weekdays.
``--holdout-run`` writes ``data/studies/xa1_full/`` through the holdout end (Claude only).
"""

from __future__ import annotations

import datetime as dt
import json
import sys
import tomllib

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.data._duckdb import connect_utc
from ustalpha.data._duckdb import sql_string_literal as lit

DATA = REPO_ROOT / "data"
NORM = DATA / "norm" / "v1"
OUT = DATA / "studies" / "xa1"
CROSS = {"ES": "[HMUZ]", "NQ": "[HMUZ]", "CL": "[FGHJKMNQUVXZ]", "GC": "[GJMQVZ]",
         "6E": "[HMUZ]", "6J": "[HMUZ]"}  # fmt: skip
NY = "America/New_York"


def main() -> int:
    """Rates extract (via the SEAS-1 builder) plus the cross-asset bars."""
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["xa1"]
    start, end = win["development"][0], win["holdout"][0]
    out = OUT
    if "--holdout-run" in sys.argv:
        out = OUT.with_name("xa1_full")
        end = (dt.date.fromisoformat(win["holdout"][1]) + dt.timedelta(days=1)).isoformat()
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import study_extract_seas1 as s1  # noqa: PLC0415

    s1.build(win, start, end, out)
    con = connect_utc()
    src = NORM / "ohlcv-1m" / "root=_unknown" / "**" / "*.parquet"
    counts = json.loads((out / "MANIFEST.json").read_text())["counts"]
    for root, months in CROSS.items():
        pat = f"^{root}{months}[0-9]{{1,2}}$"
        q = f"""
        WITH b AS (
            SELECT ts_event AS ts, instrument_id, symbol, open, high, low, close, volume,
                   CAST(timezone('{NY}', ts_event) AS DATE) AS ny_date
            FROM read_parquet({lit(src)}, hive_partitioning = true, union_by_name = true)
            WHERE regexp_matches(symbol, {lit(pat)})
              AND dayofweek(timezone('{NY}', ts_event)) BETWEEN 1 AND 5
              AND strftime(timezone('{NY}', ts_event), '%H:%M') >= '07:00'
              AND strftime(timezone('{NY}', ts_event), '%H:%M') < '16:00'
              AND CAST(timezone('{NY}', ts_event) AS DATE) >= DATE '{start}'
              AND CAST(timezone('{NY}', ts_event) AS DATE) < DATE '{end}'
        ), v AS (
            SELECT ny_date, symbol, sum(volume) AS vol FROM b GROUP BY 1, 2
        ), top AS (
            SELECT ny_date, arg_max(symbol, vol) AS top_symbol FROM v GROUP BY 1
        ), pick AS (  -- yesterday's most traded contract (known before the day); day 1 uses its own
            SELECT ny_date, coalesce(lag(top_symbol) OVER (ORDER BY ny_date), top_symbol) AS symbol
            FROM top
        )
        SELECT b.ts, b.ny_date AS session_date, b.instrument_id, b.symbol,
               b.open, b.high, b.low, b.close, b.volume
        FROM b JOIN pick USING (ny_date, symbol)
        ORDER BY b.ts
        """
        dst = out / "xbars_1m" / f"root={root}"
        dst.mkdir(parents=True, exist_ok=True)
        con.execute(f"COPY ({q}) TO {lit(dst / 'part.parquet')} (FORMAT parquet, COMPRESSION zstd)")
        n = con.execute(
            f"SELECT count(*) FROM read_parquet({lit(dst / 'part.parquet')})"
        ).fetchone()
        counts[f"xbars_1m/{root}"] = int(n[0]) if n else 0
    man = json.loads((out / "MANIFEST.json").read_text())
    man.update({"study": "XA-1", "windows": win, "counts": counts, "cross_roots": list(CROSS)})
    (out / "MANIFEST.json").write_text(json.dumps(man, indent=1) + "\n")
    print(json.dumps({k: v for k, v in counts.items() if k.startswith("xbars")}, indent=1))
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
