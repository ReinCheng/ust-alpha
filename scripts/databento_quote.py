#!/usr/bin/env python3
"""Free Databento cost/size quotes for the data gaps in docs/DATA.md.

Uses only metadata.get_cost / get_billable_size / get_record_count (no data is
downloaded, no credit is spent). The API key is read from the environment
(DATABENTO_API_KEY) or from ~/.config/ust-alpha/secrets.env, which lives OUTSIDE the repo so that
AI workers (who can read the whole repo) never see it. It is never printed or written.

Run:  uv run --locked python scripts/databento_quote.py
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

UST8 = [f"{r}.v.0" for r in ("ZT", "Z3N", "ZF", "ZN", "TN", "TWE", "ZB", "UB")]
CORE6 = ["ZT.v.0", "ZF.v.0", "ZN.v.0", "TN.v.0", "ZB.v.0", "UB.v.0"]
UST_PARENTS = [f"{r}.FUT" for r in ("ZT", "Z3N", "ZF", "ZN", "TN", "TWE", "ZB", "UB")]
XASSET_CME = [
    f"{r}.v.0" for r in ("ES", "NQ", "RTY", "CL", "NG", "GC", "HG", "6E", "6J", "6B", "ZQ")
]
SR3_STRIP = [f"SR3.c.{i}" for i in range(12)]  # 3 years of quarterly SOFR futures by calendar rank

W = ("2025-08-01", "2026-11-21")  # window we already hold at 1s (end exclusive)
NEW = ("2026-11-21", "2026-11-28")  # genuinely unseen data
LONG = ("2018-01-02", "2026-11-28")  # plan: 1-minute history, full session

# Plan agreed after the 2026-11-27 multi-agent data review (docs/DATA_STRATEGY.md):
# 1-minute bars everywhere; trades only for UST roots (aggregated to 1m signed volume, tape discarded).
SCENARIOS = [
    # id, description, symbols, stype, schemas, (start, end)
    (
        "Z0",
        "CALIBRATION existing purchase: ohlcv-1s+bbo-1s+statistics, core 6",
        CORE6,
        "continuous",
        ["ohlcv-1s", "bbo-1s", "statistics"],
        W,
    ),
    (
        "P1",
        "UST 8 front: ohlcv-1m + bbo-1m + statistics, 2018-now",
        UST8,
        "continuous",
        ["ohlcv-1m", "bbo-1m", "statistics"],
        LONG,
    ),
    (
        "P2",
        "UST 8 all expiries (parent): ohlcv-1m + definition, 2018-now",
        UST_PARENTS,
        "parent",
        ["ohlcv-1m", "definition"],
        LONG,
    ),
    (
        "P3",
        "cross-asset CME (ES NQ RTY CL NG GC HG 6E 6J 6B ZQ): ohlcv-1m, 2018-now",
        XASSET_CME,
        "continuous",
        ["ohlcv-1m"],
        LONG,
    ),
    (
        "P4",
        "SOFR futures strip (12): ohlcv-1m + bbo-1m, 2018-now",
        SR3_STRIP,
        "continuous",
        ["ohlcv-1m", "bbo-1m"],
        LONG,
    ),
    (
        "T1",
        "trades ZN only, 2018-now (for 1m signed volume)",
        ["ZN.v.0"],
        "continuous",
        ["trades"],
        LONG,
    ),
    (
        "T2",
        "trades other 7 UST roots, 2018-now",
        [s for s in UST8 if not s.startswith("ZN")],
        "continuous",
        ["trades"],
        LONG,
    ),
    (
        "F1",
        "new data since 2026-11-21 at 1s (continuity with Signal_research)",
        CORE6,
        "continuous",
        ["ohlcv-1s", "bbo-1s", "statistics"],
        NEW,
    ),
]


SECRETS = Path.home() / ".config" / "ust-alpha" / "secrets.env"  # outside the repo on purpose


def load_key() -> str:
    key = os.environ.get("DATABENTO_API_KEY")
    if not key and SECRETS.is_file():
        for line in SECRETS.read_text().splitlines():
            if line.strip().startswith("DATABENTO_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        sys.exit(f"No DATABENTO_API_KEY in the environment or {SECRETS}")
    if (ROOT / ".env").exists():
        sys.exit(f"{ROOT / '.env'} exists: move it to {SECRETS} (AI workers can read the repo)")
    return key


def main() -> int:
    key = load_key()
    client = db.Historical(key)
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
                row["error"] = f"{type(e).__name__}: {str(e).replace(key, '<key>')[:160]}"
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
