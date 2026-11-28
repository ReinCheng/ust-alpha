#!/usr/bin/env python3
"""Free Databento cost/size quotes for the data gaps in docs/DATA.md.

Uses only metadata.get_cost / get_billable_size / get_record_count (no data is
downloaded, no credit is spent). The API key is read from the environment
(DATABENTO_API_KEY) or from ~/Desktop/ust-alpha/.env and is never printed.

Run (with the Signal_research env, which has `databento` installed):
  ~/.local/bin/uv run --project ~/Desktop/Signal_research --locked \
      python scripts/databento_quote.py
Writes research/data_quotes/<stamp>.csv and prints a summary table.
"""

from __future__ import annotations

import csv
import datetime as dt
import os
import sys
from pathlib import Path

import databento as db

ROOT = Path(__file__).resolve().parents[1]
DATASET = "GLBX.MDP3"

CORE6 = ["ZT.v.0", "ZF.v.0", "ZN.v.0", "TN.v.0", "ZB.v.0", "UB.v.0"]
ADD_CURVE = ["Z3N.v.0", "TWE.v.0"]
ADD_XASSET = ["ES.v.0", "NQ.v.0"]
SR3_STRIP = [f"SR3.c.{i}" for i in range(8)]  # 2 years of quarterly SOFR futures by calendar rank
ICS_PARENTS = ["TUT.FUT", "FYT.FUT", "NOB.FUT", "BOB.FUT", "TEX.FUT"]  # may not resolve; reported

W = ("2025-08-01", "2026-11-21")  # window we already hold (end exclusive)
NEW = ("2026-11-21", "2026-11-28")  # genuinely unseen data
HIST = ("2019-01-02", "2025-08-01")  # history extension
M3 = ("2026-08-21", "2026-11-21")  # last 3 months
M1 = ("2026-10-21", "2026-11-21")  # last month

SCENARIOS = [
    # id, description, symbols, stype, schemas, (start, end)
    # Z0 = calibration: what we already bought (Signal_research report says $119.81 total)
    (
        "Z0",
        "CALIBRATION existing purchase: ohlcv-1s+bbo-1s+statistics, core 6",
        CORE6,
        "continuous",
        ["ohlcv-1s", "bbo-1s", "statistics"],
        W,
    ),
    ("A1", "trades, core 6, existing window", CORE6, "continuous", ["trades"], W),
    ("A2", "tbbo (trades+BBO), core 6, existing window", CORE6, "continuous", ["tbbo"], W),
    ("B1", "mbp-10 depth, core 6, last 3 months", CORE6, "continuous", ["mbp-10"], M3),
    ("B2", "mbp-10 depth, core 6, existing window", CORE6, "continuous", ["mbp-10"], W),
    ("B3", "mbo full book, ZN only, last month", ["ZN.v.0"], "continuous", ["mbo"], M1),
    ("C1", "history 2019-2025: ohlcv-1s, core 6", CORE6, "continuous", ["ohlcv-1s"], HIST),
    ("C2", "history 2019-2025: bbo-1s, core 6", CORE6, "continuous", ["bbo-1s"], HIST),
    ("C3", "history 2019-2025: trades, core 6", CORE6, "continuous", ["trades"], HIST),
    ("C4", "history 2019-2025: statistics, core 6", CORE6, "continuous", ["statistics"], HIST),
    (
        "D1",
        "3Y + 20Y: bbo-1s + trades, existing window",
        ADD_CURVE,
        "continuous",
        ["bbo-1s", "trades"],
        W,
    ),
    (
        "D2",
        "SR3 strip (8): bbo-1s + trades, existing window",
        SR3_STRIP,
        "continuous",
        ["bbo-1s", "trades"],
        W,
    ),
    (
        "D3",
        "ES + NQ: bbo-1s + trades, existing window",
        ADD_XASSET,
        "continuous",
        ["bbo-1s", "trades"],
        W,
    ),
    (
        "D4",
        "3Y+20Y+SR3+ES+NQ: bbo-1s + trades, 2019-2025",
        ADD_CURVE + SR3_STRIP + ADD_XASSET,
        "continuous",
        ["bbo-1s", "trades"],
        HIST,
    ),
    (
        "E1",
        "CME ICS curve spreads (parent): bbo-1s + trades, existing window",
        ICS_PARENTS,
        "parent",
        ["bbo-1s", "trades"],
        W,
    ),
    (
        "F1",
        "new data since 2026-11-21: ohlcv-1s+bbo-1s+statistics+trades, core 6",
        CORE6,
        "continuous",
        ["ohlcv-1s", "bbo-1s", "statistics", "trades"],
        NEW,
    ),
]


def load_key() -> str:
    key = os.environ.get("DATABENTO_API_KEY")
    if not key:
        env = ROOT / ".env"
        if env.exists():
            for line in env.read_text().splitlines():
                if line.strip().startswith("DATABENTO_API_KEY="):
                    key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        sys.exit("No DATABENTO_API_KEY in environment or ~/Desktop/ust-alpha/.env")
    return key


def main() -> int:
    client = db.Historical(load_key())
    rows = []
    for sid, desc, syms, stype, schemas, (start, end) in SCENARIOS:
        for schema in schemas:
            row = {
                "id": sid,
                "desc": desc,
                "schema": schema,
                "start": start,
                "end": end,
                "symbols": " ".join(syms),
                "cost_usd": "",
                "size_gb": "",
                "records": "",
                "error": "",
            }
            try:
                kw = dict(
                    dataset=DATASET,
                    symbols=syms,
                    stype_in=stype,
                    schema=schema,
                    start=start,
                    end=end,
                )
                row["cost_usd"] = round(float(client.metadata.get_cost(**kw)), 2)
                row["size_gb"] = round(client.metadata.get_billable_size(**kw) / 1e9, 3)
                row["records"] = client.metadata.get_record_count(**kw)
            except Exception as e:  # report, keep going
                row["error"] = f"{type(e).__name__}: {str(e)[:160]}"
            rows.append(row)
            print(
                f"{sid:3s} {schema:10s} ${row['cost_usd']!s:>10}  {row['size_gb']!s:>8} GB  {desc}  {row['error']}"
            )
    out = ROOT / "research" / "data_quotes" / f"{dt.datetime.now():%Y%m%d-%H%M%S}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    total = sum(r["cost_usd"] for r in rows if isinstance(r["cost_usd"], float))
    print(f"\nwritten: {out}\nsum of all quoted rows (not a recommendation): ${total:,.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
