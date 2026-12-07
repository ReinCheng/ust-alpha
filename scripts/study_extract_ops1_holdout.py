#!/usr/bin/env python3
"""Build the OPS-1 holdout extract: six roots' bars 2024-04..2026-11, the buybacks, the desk cost.

Usage: uv run --locked python scripts/study_extract_ops1_holdout.py [--rebuild]

OPS-1's holdout (``research/signals/OPS-1/HOLDOUT.md``, ``configs/holdouts.toml`` ``[ops1]``
holdout 2024-05-01..2026-11-20) runs H1 and R1 once on Treasury buybacks of nominal coupons. This
script only copies data; it computes no price statistic. Writes ``data/studies/ops1_holdout/``
(local, never committed; refuses to overwrite an existing extract unless ``--rebuild``, and never
rebuilds once ``research/signals/OPS-1/holdout/results.json`` exists):
- ``bars_1m/root=<R>/part.parquet`` for ZT, ZF, ZN, TN, ZB, UB: 1-minute OHLCV of the session's
  front and second contract (``rolls_volume``), ALL hours, with ``is_front`` (the OPS-1 / CARRY-1
  construction), sessions 2024-04-01..2026-11-20 (the month before the window holds the first entry
  marks and the first benchmark days);
- ``rolls.parquet`` (six roots, same sessions), ``instruments.parquet``, ``sessions.parquet`` (per ZN
  session: bar count, first and last bar New York, first- and last-hour flags);
- ``ops/buybacks_events.csv``: the holdout events, i.e. every row of ``data/ops/tsy_buybacks.csv``
  with ``security_type`` "Nominal Coupons", ``operation_type`` "Liquidity Support" or "Cash
  Management", ``operation_date`` in the holdout window and ``total_par_amt_accepted`` > 0;
- ``ops/buybacks_all_span.csv``: every buyback row (any type or amount) dated inside the extract
  span, used only to keep buyback days out of benchmark (b);
- ``calendars/coupon_auctions.csv``: note and bond auction dates in the span (date, type, term,
  TIPS and FRN flags, closing time; no result column), for the auction-day split;
- ``desk_cost.toml``: the desk cost table (same copy as the CARRY-1 / OPS-1 extracts; read at USD
  3k DV01 per order only; never printed, never committed);
- ``MANIFEST.json``.
"""

from __future__ import annotations

import json
import shutil
import sys
import tomllib

import pandas as pd

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.data._duckdb import connect_utc
from ustalpha.data._duckdb import sql_string_literal as lit

DATA = REPO_ROOT / "data"
NORM, REF = DATA / "norm" / "v1", DATA / "ref" / "v1"
OUT = DATA / "studies" / "ops1_holdout"
BUYBACKS = DATA / "ops" / "tsy_buybacks.csv"
AUCTIONS = CONFIG_DIR / "calendars" / "treasury_auctions_notes_bonds.csv"
RESULTS = REPO_ROOT / "research" / "signals" / "OPS-1" / "holdout" / "results.json"
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
TN_LAUNCH = "2016-01-11"
SPAN_START = "2024-04-01"  # HOLDOUT.md: sessions 2024-04-01..2026-11-20
HOLDOUT = ("2024-05-01", "2026-11-20")
NY = "America/New_York"
SECURITY_TYPE = "Nominal Coupons"
OPERATION_TYPES = ("Liquidity Support", "Cash Management")
AUCTION_COLS = [
    "auction_date",
    "security_type",
    "security_term",
    "original_security_term",
    "reopening",
    "inflation_index_security",
    "floating_rate",
    "closing_time_comp",
]


def buyback_rows(start: str, end: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The holdout events (HOLDOUT.md filter) and every buyback row dated in [start, end]."""
    raw = pd.read_csv(BUYBACKS, comment="#", dtype=str, keep_default_na=False)
    span = raw[(raw["operation_date"] >= start) & (raw["operation_date"] <= end)]
    par = pd.to_numeric(span["total_par_amt_accepted"], errors="coerce")
    keep = (
        (span["security_type"] == SECURITY_TYPE)
        & span["operation_type"].isin(OPERATION_TYPES)
        & (span["operation_date"] >= HOLDOUT[0])
        & (span["operation_date"] <= HOLDOUT[1])
        & (par > 0)
    )
    return span[keep], span


def write_tables(start: str, end: str) -> dict[str, int]:
    """Write the buyback and auction tables of the extract; return their row counts."""
    events, all_span = buyback_rows(start, end)
    (OUT / "ops").mkdir()
    events.to_csv(OUT / "ops" / "buybacks_events.csv", index=False)
    all_span.to_csv(OUT / "ops" / "buybacks_all_span.csv", index=False)
    auc = pd.read_csv(AUCTIONS, comment="#", dtype=str, keep_default_na=False)
    auc = auc[(auc["auction_date"] >= start) & (auc["auction_date"] <= end)][AUCTION_COLS]
    (OUT / "calendars").mkdir()
    auc.to_csv(OUT / "calendars" / "coupon_auctions.csv", index=False)
    return {
        "ops/buybacks_events": len(events),
        "ops/buybacks_events_days": int(events["operation_date"].nunique()),
        "ops/buybacks_all_span": len(all_span),
        "calendars/coupon_auctions": len(auc),
    }


def main() -> int:
    """Write the extract."""
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["ops1"]
    if tuple(win["holdout"]) != HOLDOUT:
        sys.exit(f"[ops1] holdout {win['holdout']} differs from HOLDOUT.md {list(HOLDOUT)}")
    if RESULTS.exists():
        sys.exit("the OPS-1 holdout has run (holdout/results.json exists): the extract is frozen")
    if OUT.exists():
        if "--rebuild" not in sys.argv:
            sys.exit(f"{OUT.name} exists; pass --rebuild to rebuild it before the holdout run")
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    start, end = SPAN_START, HOLDOUT[1]
    con = connect_utc()
    span = f"session_date >= DATE '{start}' AND session_date <= DATE '{end}'"
    rolls = f"read_parquet({lit(REF / 'rolls_volume.parquet')})"
    roots = ",".join(lit(r) for r in ROOTS)
    con.execute(f"COPY (SELECT * FROM {rolls} WHERE root IN ({roots}) AND {span}) "
                f"TO {lit(OUT / 'rolls.parquet')} (FORMAT parquet)")  # fmt: skip
    shutil.copy2(REF / "instruments.parquet", OUT / "instruments.parquet")
    zn = NORM / "ohlcv-1m" / "root=ZN" / "**" / "*.parquet"
    con.execute(f"""COPY (
        SELECT session_date, count(*) AS n_bars,
               min(timezone('{NY}', ts_event)) AS first_bar_ny,
               max(timezone('{NY}', ts_event)) AS last_bar_ny,
               bool_or(hour(timezone('{NY}', ts_event)) = 18) AS has_first_hour,
               bool_or(hour(timezone('{NY}', ts_event)) = 16) AS has_last_hour
        FROM read_parquet({lit(zn)}, hive_partitioning = true, union_by_name = true)
        WHERE {span} GROUP BY 1 ORDER BY 1
    ) TO {lit(OUT / "sessions.parquet")} (FORMAT parquet)""")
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
              AND (b.root IS DISTINCT FROM 'TN' OR b.session_date >= DATE '{TN_LAUNCH}')
            ORDER BY b.ts_event
        """
        con.execute(f"COPY ({q}) TO {lit(dst / 'part.parquet')} (FORMAT parquet, COMPRESSION zstd)")
        n = con.execute(
            f"SELECT count(*) FROM read_parquet({lit(dst / 'part.parquet')})"
        ).fetchone()
        counts[f"bars_1m/{root}"] = int(n[0]) if n else 0
    n = con.execute(f"SELECT count(*) FROM read_parquet({lit(OUT / 'rolls.parquet')})").fetchone()
    counts["rolls"] = int(n[0]) if n else 0
    n = con.execute(
        f"SELECT count(*) FROM read_parquet({lit(OUT / 'sessions.parquet')})"
    ).fetchone()
    counts["sessions"] = int(n[0]) if n else 0

    counts |= write_tables(start, end)

    manifest = {
        "study": "OPS-1 holdout",
        "windows": {"holdout": list(HOLDOUT)},
        "span": [start, end],
        "roots": list(ROOTS),
        "hours_ny": "all (CME session)",
        "event_filter": {
            "security_type": SECURITY_TYPE,
            "operation_type": list(OPERATION_TYPES),
            "operation_date": list(HOLDOUT),
            "total_par_amt_accepted": "> 0",
        },
        "sources": {
            "futures": "OPS-1 / CARRY-1 construction (Databento GLBX.MDP3 ohlcv-1m, rolls_volume)",
            "buybacks": "Treasury Fiscal Data, buybacks_operations (data/ops/tsy_buybacks.csv)",
            "auctions": "configs/calendars/treasury_auctions_notes_bonds.csv (dates and types)",
        },
        "counts": counts,
    }
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    desk = DATA / "private" / "execution_cost_desk.toml"
    if desk.is_file():
        shutil.copy2(desk, OUT / "desk_cost.toml")
    else:
        print("warning: desk cost table missing; desk_cost.toml not written")
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
