#!/usr/bin/env python3
"""Fetch free Federal Reserve and Treasury files by security (owner-approved download, 2026-12-08).

Usage: uv run --locked python scripts/fetch_fed_treasury_free.py [soma ops strips dts taxdep]

Writes local tables (never committed):

- ``data/supply/soma_tsy_weekly.csv``: New York Fed SOMA Treasury holdings by CUSIP on every weekly
  as-of date (Wednesday) from 2003 (https://markets.newyorkfed.org/static/docs/markets-api.html,
  ``/api/soma/tsy/get/asof/<date>.json``); published the Thursday after the as-of date.
- ``data/ops/fed_tsy_ops_details.csv``: every Federal Reserve outright Treasury operation with its
  CUSIP-level results (``/api/tsy/all/results/details/search.json``): operation id, date, type,
  direction, release and close time (New York), CUSIP, security, par accepted, weighted average and
  least-favourite accepted price, inclusion indicator. Results are public at the close time.
- ``data/supply/mspd_strips.csv``: Monthly Statement of the Public Debt table V (STRIPS) by CUSIP,
  from 2001 (Treasury Fiscal Data API, ``/v1/debt/mspd/mspd_table_5``): outstanding, unstripped,
  stripped and reconstituted amounts (USD thousands); the statement for month m is published about
  the fourth business day of month m + 1.
- ``data/macro/dts_operating_cash.csv`` and ``data/macro/dts_deposits_withdrawals.csv``: the Daily
  Treasury Statement tables I and II from 2005 (``/v1/accounting/dts/...``), USD millions; the
  statement for day d is published at about 16:00 New York on business day d + 1.
- ``data/macro/dts_federal_tax_deposits.csv``: Daily Treasury Statement table IV (Federal Tax
  Deposits) from 2005 (``/v1/accounting/dts/federal_tax_deposits``; owner-approved 2026-12-09),
  including withheld income and employment taxes by day, USD millions; same publication lag.

Standard library and ``curl`` only; no keys; a generic client name.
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
UA = "research-client"
NYFED = "https://markets.newyorkfed.org/api/"
FISCAL = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/"
SOMA_COLS = [
    "asOfDate",
    "cusip",
    "securityType",
    "coupon",
    "maturityDate",
    "parValue",
    "percentOutstanding",
]
OPS_COLS = [
    "operationId",
    "operationDate",
    "operationType",
    "operationDirection",
    "releaseTime",
    "closeTime",
    "settlementDate",
]
DET_COLS = [
    "inclusionIndicator",
    "cusip",
    "securityDescription",
    "parAmountAccepted",
    "weightedAvgAccptPrice",
    "leastFavoriteAccptPrice",
]


def get_json(url: str) -> dict:  # type: ignore[type-arg]
    """GET JSON through curl (OS trust store), with retries."""
    cmd = [
        "/usr/bin/curl",
        "-sSf",
        "--retry",
        "4",
        "--retry-delay",
        "2",
        "-m",
        "300",
        "-A",
        UA,
        url,
    ]
    return json.loads(subprocess.run(cmd, capture_output=True, check=True).stdout)


def write(path: Path, source: str, cols: list[str], rows: list[list[str]]) -> None:
    """Write one CSV with a source comment line."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        f.write(f"# source: {source}\n")
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)
    print(f"{path.name}: {len(rows)} rows", flush=True)


def soma() -> None:
    """SOMA Treasury holdings on every weekly as-of date."""
    dates = sorted(get_json(NYFED + "soma/asofdates/list.json")["soma"]["asOfDates"])
    rows: list[list[str]] = []
    for i, d in enumerate(dates):
        hold = get_json(NYFED + f"soma/tsy/get/asof/{d}.json")["soma"]["holdings"]
        rows += [[str(h.get(c, "")) for c in SOMA_COLS] for h in hold]
        if i % 100 == 0:
            print(f"soma {d} ({i + 1}/{len(dates)})", flush=True)
        time.sleep(0.15)
    write(
        REPO / "data/supply/soma_tsy_weekly.csv",
        NYFED + "soma/tsy/get/asof/<date>.json",
        SOMA_COLS,
        rows,
    )


def ops() -> None:
    """Every outright Treasury operation with its CUSIP-level results, year by year."""
    rows: list[list[str]] = []
    for y in range(2008, date.today().year + 1):
        url = NYFED + f"tsy/all/results/details/search.json?startDate={y}-01-01&endDate={y}-12-31"
        for op in get_json(url)["treasury"]["auctions"]:
            head = [str(op.get(c, "")) for c in OPS_COLS]
            rows += [head + [str(d.get(c, "")) for c in DET_COLS] for d in op.get("details", [])]
        print(f"ops {y}: {len(rows)} rows so far", flush=True)
    write(
        REPO / "data/ops/fed_tsy_ops_details.csv",
        NYFED + "tsy/all/results/details/search.json",
        OPS_COLS + DET_COLS,
        rows,
    )


def fiscal(endpoint: str, cols: list[str] | None = None) -> tuple[list[str], list[list[str]]]:
    """Every row of one Fiscal Data endpoint, paged."""
    rows: list[list[str]] = []
    page, keys = 1, cols
    while True:
        url = FISCAL + f"{endpoint}?page%5Bsize%5D=10000&page%5Bnumber%5D={page}&sort=record_date"
        d = get_json(url)
        if keys is None and d["data"]:
            keys = list(d["data"][0])
        rows += [[str(r.get(c, "")) for c in keys or []] for r in d["data"]]
        if page >= d["meta"]["total-pages"]:
            break
        page += 1
    return keys or [], rows


def strips() -> None:
    """MSPD table V (STRIPS) by CUSIP."""
    cols, rows = fiscal("v1/debt/mspd/mspd_table_5")
    write(REPO / "data/supply/mspd_strips.csv", FISCAL + "v1/debt/mspd/mspd_table_5", cols, rows)


def dts() -> None:
    """Daily Treasury Statement tables I and II."""
    for ep, name in [
        ("v1/accounting/dts/operating_cash_balance", "dts_operating_cash.csv"),
        ("v1/accounting/dts/deposits_withdrawals_operating_cash", "dts_deposits_withdrawals.csv"),
    ]:
        cols, rows = fiscal(ep)
        write(REPO / "data/macro" / name, FISCAL + ep, cols, rows)


def taxdep() -> None:
    """Daily Treasury Statement table IV (federal tax deposits)."""
    ep = "v1/accounting/dts/federal_tax_deposits"
    cols, rows = fiscal(ep)
    write(REPO / "data/macro/dts_federal_tax_deposits.csv", FISCAL + ep, cols, rows)


def main() -> int:
    """Fetch the named parts (all by default)."""
    parts = {"soma": soma, "ops": ops, "strips": strips, "dts": dts, "taxdep": taxdep}
    for name in sys.argv[1:] or list(parts):
        parts[name]()
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
