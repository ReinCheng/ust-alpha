#!/usr/bin/env python3
"""Build the AUC-1 study extract: the only data the four independent studies may read.

Usage: uv run --locked python scripts/study_extract_auc1.py

Writes ``data/studies/auc1/`` (local, never committed). Everything from the holdout start declared
in ``configs/holdouts.toml`` ``[auc1]`` on is physically removed:
- ``bars_1s/root=<R>/year=<Y>/``: 1-second OHLCV of the front contract (``rolls_volume``) on every
  weekday, 09:45-16:30 New York (auction days and control days), with ``session_date``;
- ``bars_1m/root=<R>/part.parquet``: the rates_1m panel rows in the same hours (flags included);
- ``auctions.parquet``: Treasury note and bond auctions (``configs/calendars``) with derived columns
  ``tenor_years``, ``kind`` (nominal, tips, frn), ``close_et`` (HH:MM), ``close_utc``;
- ``fomc.parquet``: FOMC statement and minutes days;
- ``instruments.parquet``, ``rolls.parquet``, ``dataset_condition.parquet``, ``quality.csv``;
- ``MANIFEST.json``: windows, row counts, what was excluded.
The 09:45 start keeps the GK-112 holdout's 08:25-09:05 release windows out of this extract.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import tomllib

import pandas as pd

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.data._duckdb import connect_utc
from ustalpha.data._duckdb import sql_string_literal as lit

DATA = REPO_ROOT / "data"
NORM, REF, PANELS = DATA / "norm" / "v1", DATA / "ref" / "v1", DATA / "panels"
OUT = DATA / "studies" / "auc1"
ROOTS = ["ZT", "ZF", "ZN", "TN", "ZB", "UB"]
HOURS = ("09:45", "16:30")
NY = "America/New_York"


def tenor_years(term: str) -> int:
    """'10-Year' -> 10, '9-Year 10-Month' -> 10, '29-Year 11-Month' -> 30, '1-Year 10-Month' -> 2."""
    y = re.search(r"(\d+)-Year", term)
    m = re.search(r"(\d+)-Month", term)
    years = (int(y.group(1)) if y else 0) + (int(m.group(1)) if m else 0) / 12
    return round(years)


def auctions_table(cutoff: str) -> pd.DataFrame:
    a = pd.read_csv(CONFIG_DIR / "calendars" / "treasury_auctions_notes_bonds.csv", dtype=str)
    a["auction_date"] = pd.to_datetime(a["auction_date"]).dt.date
    a = a[a["auction_date"] < pd.Timestamp(cutoff).date()].copy()
    term = a["original_security_term"].where(
        (a["reopening"] == "Yes") & a["original_security_term"].notna(), a["security_term"]
    )
    a["tenor_years"] = term.map(tenor_years).astype(int)
    a["kind"] = "nominal"
    a.loc[a["inflation_index_security"] == "Yes", "kind"] = "tips"
    a.loc[a["floating_rate"] == "Yes", "kind"] = "frn"
    a["reopening"] = a["reopening"] == "Yes"
    t = pd.to_datetime(a["closing_time_comp"], format="%I:%M %p")
    a["close_et"] = t.dt.strftime("%H:%M")
    local = pd.to_datetime(a["auction_date"].astype(str) + " " + a["close_et"])
    a["close_utc"] = local.dt.tz_localize(NY).dt.tz_convert("UTC")
    num = [
        "offering_amt",
        "total_tendered",
        "total_accepted",
        "bid_to_cover_ratio",
        "high_yield",
        "avg_med_yield",
        "low_yield",
        "int_rate",
        "primary_dealer_accepted",
        "direct_bidder_accepted",
        "indirect_bidder_accepted",
        "soma_accepted",
    ]
    for c in num:
        a[c] = pd.to_numeric(a[c], errors="coerce")
    keep = ["auction_date", "close_et", "close_utc", "kind", "tenor_years", "reopening",
            "security_type", "security_term", "cusip", "issue_date", *num, "source"]  # fmt: skip
    return a[keep].sort_values(["auction_date", "close_et"], ignore_index=True)


def main() -> int:
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["auc1"]
    h0 = win["holdout"][0]
    start = win["development"][0]
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    con = connect_utc()
    span = f"session_date >= DATE '{start}' AND session_date < DATE '{h0}'"
    hours = (
        f"strftime(timezone('{NY}', {{ts}}), '%H:%M') >= '{HOURS[0]}' "
        f"AND strftime(timezone('{NY}', {{ts}}), '%H:%M') < '{HOURS[1]}' "
        f"AND dayofweek(timezone('{NY}', {{ts}})) BETWEEN 1 AND 5"
    )

    auc = auctions_table(h0)
    auc.to_parquet(OUT / "auctions.parquet", index=False)
    fomc = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_dates.csv")
    fomc["date"] = pd.to_datetime(fomc["date"]).dt.date
    fomc[fomc["date"] < pd.Timestamp(h0).date()].to_parquet(OUT / "fomc.parquet", index=False)

    rolls = f"read_parquet({lit(REF / 'rolls_volume.parquet')})"
    con.execute(
        f"COPY (SELECT * FROM {rolls} WHERE root IN ({','.join(lit(r) for r in ROOTS)}) "
        f"AND {span}) TO {lit(OUT / 'rolls.parquet')} (FORMAT parquet)"
    )
    shutil.copy2(REF / "instruments.parquet", OUT / "instruments.parquet")
    shutil.copy2(DATA / "meta" / "dataset_condition.parquet", OUT / "dataset_condition.parquet")
    shutil.copy2(CONFIG_DIR / "data_quality.csv", OUT / "quality.csv")

    counts: dict[str, int] = {
        "auctions": len(auc),
        "fomc": int((fomc["date"] < pd.Timestamp(h0).date()).sum()),
    }
    for root in ROOTS:
        src = NORM / "ohlcv-1s" / f"root={root}" / "**" / "*.parquet"
        dst = OUT / "bars_1s" / f"root={root}"
        q = f"""
            SELECT b.ts_event AS ts, b.session_date, b.instrument_id, b.symbol,
                   b.open, b.high, b.low, b.close, b.volume, year(b.ts_event) AS year
            FROM read_parquet({lit(src)}, hive_partitioning = true, union_by_name = true) b
            JOIN (SELECT * FROM {rolls} WHERE root = {lit(root)}) f
              ON f.session_date = b.session_date AND f.front_id = b.instrument_id
            WHERE {span.replace("session_date", "b.session_date")}
              AND {hours.format(ts="b.ts_event")}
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
            f"WHERE {span} AND {hours.format(ts='ts')} ORDER BY ts) "
            f"TO {lit(pdst / 'part.parquet')} (FORMAT parquet, COMPRESSION zstd)"
        )
        n = con.execute(
            f"SELECT count(*) FROM read_parquet({lit(pdst / 'part.parquet')})"
        ).fetchone()
        counts[f"bars_1m/{root}"] = int(n[0]) if n else 0
        print(root, counts[f"bars_1s/{root}"], counts[f"bars_1m/{root}"], flush=True)

    manifest = {
        "study": "AUC-1",
        "windows": win,
        "excluded": f"every row with session_date >= {h0} (holdout and later)",
        "span": [start, h0],
        "roots": ROOTS,
        "hours_ny": list(HOURS),
        "counts": counts,
    }
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=1, default=str) + "\n")
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
