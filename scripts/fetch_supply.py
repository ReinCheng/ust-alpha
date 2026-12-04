#!/usr/bin/env python3
"""Fetch Treasury supply inputs into ``data/supply/`` (local, not committed): MSPD by security, SOMA.

Usage: uv run --locked python scripts/fetch_supply.py

- ``mspd_market.csv``: the Monthly Statement of the Public Debt, table 3 (detail of marketable
  securities), every row from 2001 (Treasury Fiscal Data API,
  https://fiscaldata.treasury.gov/datasets/monthly-statement-public-debt/): record date (month end),
  class, CUSIP (``security_class2_desc``), coupon, issue and maturity dates, outstanding (USD
  millions). The statement for month m is published about the fourth business day of month m + 1.
- ``soma_tsy.csv``: the New York Fed's SOMA Treasury holdings by CUSIP
  (https://markets.newyorkfed.org/static/docs/markets-api.html) for the last weekly as-of date
  (Wednesday) of every month from 2003-07: as-of date, CUSIP, security type, coupon, maturity, par
  (USD). Published the Thursday after the as-of date.
Standard library and ``curl`` only; no keys; a generic client name.
"""

from __future__ import annotations

import csv
import json
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "data" / "supply"
UA = "research-client"
MSPD = (
    "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/debt/mspd/"
    "mspd_table_3_market?page%5Bsize%5D=10000&page%5Bnumber%5D={}&sort=record_date"
)
SOMA = "https://markets.newyorkfed.org/api/soma/"
MSPD_COLS = [
    "record_date",
    "security_class1_desc",
    "security_class2_desc",
    "interest_rate_pct",
    "issue_date",
    "maturity_date",
    "outstanding_amt",
]
SOMA_COLS = ["asOfDate", "cusip", "securityType", "coupon", "maturityDate", "parValue"]


def get_json(url: str) -> dict:  # type: ignore[type-arg]
    """GET JSON through curl (OS trust store), with retries."""
    cmd = ["/usr/bin/curl", "-sSf", "--retry", "3", "-m", "180", "-A", UA, url]
    return json.loads(subprocess.run(cmd, capture_output=True, check=True).stdout)


def mspd() -> None:
    """Every MSPD table-3 row, paged."""
    rows: list[list[str]] = []
    page = 1
    while True:
        d = get_json(MSPD.format(page))
        rows += [[r[c] for c in MSPD_COLS] for r in d["data"]]
        if page >= d["meta"]["total-pages"]:
            break
        page += 1
    with (OUT / "mspd_market.csv").open("w", newline="") as f:
        f.write("# source: Treasury Fiscal Data API, MSPD table 3 (marketable), USD millions\n")
        w = csv.writer(f)
        w.writerow(MSPD_COLS)
        w.writerows(rows)
    print(f"mspd_market.csv: {len(rows)} rows")


def soma() -> None:
    """SOMA Treasury holdings on the last as-of date of every month."""
    dates = sorted(get_json(SOMA + "asofdates/list.json")["soma"]["asOfDates"])
    last: dict[str, str] = {}
    for d in dates:
        last[d[:7]] = d
    rows: list[list[str]] = []
    for d in sorted(last.values()):
        hold = get_json(SOMA + f"tsy/get/asof/{d}.json")["soma"]["holdings"]
        rows += [[str(h.get(c, "")) for c in SOMA_COLS] for h in hold]
        time.sleep(0.2)
    with (OUT / "soma_tsy.csv").open("w", newline="") as f:
        f.write(f"# source: {SOMA}tsy/get/asof/<date>.json (New York Fed), par in USD\n")
        w = csv.writer(f)
        w.writerow(SOMA_COLS)
        w.writerows(rows)
    print(f"soma_tsy.csv: {len(rows)} rows over {len(last)} months")


def main() -> int:
    """Fetch both sources."""
    OUT.mkdir(parents=True, exist_ok=True)
    mspd()
    soma()
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
