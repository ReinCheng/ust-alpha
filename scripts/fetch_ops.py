#!/usr/bin/env python3
"""Fetch official purchase operations into ``data/ops/`` (local, not committed): Fed and Treasury.

Usage: uv run --locked python scripts/fetch_ops.py

- ``fed_tsy_ops.csv``: every outright Treasury operation of the New York Fed's Desk (results summary,
  https://markets.newyorkfed.org/static/docs/markets-api.html, ``/api/tsy/all/results/summary``)
  from 2010-07-01: operation id, type (coupon, TIPS, bill; purchase or sale), date, window start
  (``releaseTime``) and close (``closeTime``), New York time, maturity range, direction, par
  submitted and accepted (USD).
- ``fed_ambs_ops.csv``: the Desk's agency MBS operations (``/api/ambs/all/results/summary``), same
  layout with par accepted.
- ``tsy_buybacks.csv``: Treasury buyback operations (Fiscal Data API, ``buybacks_operations``,
  https://fiscaldata.treasury.gov/datasets/treasury-securities-buybacks/): date, start and close time
  (Eastern), operation type, security type, maturity bucket, par accepted (USD).
Standard library and ``curl`` only; no keys; a generic client name. Queried one calendar year at a time.
"""

from __future__ import annotations

import csv
import json
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "data" / "ops"
UA = "research-client"
NYFED = (
    "https://markets.newyorkfed.org/api/{}/all/results/summary/search.json?startDate={}&endDate={}"
)
BUYBACKS = (
    "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/"
    "buybacks_operations?page%5Bsize%5D=10000&page%5Bnumber%5D={}&sort=operation_date"
)
TSY_COLS = [
    "operationId",
    "auctionStatus",
    "operationType",
    "operationDate",
    "settlementDate",
    "releaseTime",
    "closeTime",
    "maturityRangeStart",
    "maturityRangeEnd",
    "operationDirection",
    "totalParAmtSubmitted",
    "totalParAmtAccepted",
]
AMBS_COLS = [
    "operationId",
    "auctionStatus",
    "operationType",
    "operationDate",
    "settlementDate",
    "releaseTime",
    "closeTime",
    "operationDirection",
    "classType",
    "totalAmtSubmittedPar",
    "totalAmtAcceptedPar",
]
BB_COLS = [
    "operation_date",
    "operation_start_time_est",
    "operation_close_time_est",
    "settlement_date",
    "operation_type",
    "security_type",
    "maturity_bucket",
    "nbr_issues_accepted",
    "total_par_amt_offered",
    "max_par_amt_redeemed",
    "total_par_amt_accepted",
]


def get_json(url: str) -> dict:  # type: ignore[type-arg]
    """GET JSON through curl (OS trust store), with retries."""
    cmd = ["/usr/bin/curl", "-sSf", "--retry", "3", "-m", "180", "-A", UA, url]
    return json.loads(subprocess.run(cmd, capture_output=True, check=True).stdout)


def write(name: str, source: str, cols: list[str], rows: list[list[str]]) -> None:
    """One CSV with a source comment line."""
    with (OUT / name).open("w", newline="") as f:
        f.write(f"# source: {source}\n")
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)
    print(f"{name}: {len(rows)} rows")


def nyfed(kind: str, top: str, cols: list[str]) -> list[list[str]]:
    """Every operation of one Desk API family, a year at a time, deduplicated by id."""
    seen: dict[str, list[str]] = {}
    for year in range(2010, date.today().year + 1):
        d = get_json(NYFED.format(kind, f"{year}-01-01", f"{year}-12-31"))
        for r in d[top]["auctions"]:
            seen[r["operationId"] + r["operationDate"]] = [str(r.get(c, "")) for c in cols]
        time.sleep(0.3)
    return sorted(seen.values(), key=lambda r: (r[3], r[5], r[0]))


def buybacks() -> list[list[str]]:
    """Every Treasury buyback operation, paged."""
    rows: list[list[str]] = []
    page = 1
    while True:
        d = get_json(BUYBACKS.format(page))
        rows += [[str(r.get(c, "")) for c in BB_COLS] for r in d["data"]]
        if page >= d["meta"]["total-pages"]:
            break
        page += 1
    return rows


def main() -> int:
    """Fetch the three sources."""
    OUT.mkdir(parents=True, exist_ok=True)
    write(
        "fed_tsy_ops.csv",
        NYFED.format("tsy", "<y>", "<y>"),
        TSY_COLS,
        nyfed("tsy", "treasury", TSY_COLS),
    )
    write(
        "fed_ambs_ops.csv",
        NYFED.format("ambs", "<y>", "<y>"),
        AMBS_COLS,
        nyfed("ambs", "ambs", AMBS_COLS),
    )
    write("tsy_buybacks.csv", BUYBACKS.format("<n>"), BB_COLS, buybacks())
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
