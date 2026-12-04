#!/usr/bin/env python3
"""Fetch public foreign 10-year yields and GDP weights into ``data/intl/`` (local, not committed).

Usage: uv run --locked python scripts/fetch_intl_yields.py

- ``bund10.csv``: German 10-year zero-coupon yield on listed federal securities (Bundesbank daily
  Svensson term structure, series BBSIS.D.I.ZST.ZI.EUR.S1311.B.A604.R10XX.R.A.A._Z._Z.A, percent);
- ``gilt10.csv``: UK 10-year nominal zero-coupon yield (Bank of England IADB series IUDSNZC,
  percent, daily);
- ``jgb10.csv``: Japan 10-year JGB yield (Ministry of Finance ``jgbcme_all.csv``, percent, daily;
  a par yield, not a zero);
- ``gdp_usd.csv``: annual nominal GDP in current USD for DEU, JPN and GBR (World Bank
  NY.GDP.MKTP.CD).
Columns: ``date`` and the value (``gdp_usd.csv``: ``year``, ``country``, ``gdp_usd``). Each file's
first line names its source. Values are observation-dated; a study must decide when each was public
(daily yields: published the same or next business day; annual GDP: use year Y - 2 in year Y).
Standard library and ``curl`` only; no keys; a generic client name.
"""

from __future__ import annotations

import csv
import io
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "data" / "intl"
UA = "research-client"
BBK = (
    "https://api.statistiken.bundesbank.de/rest/data/BBSIS/"
    "D.I.ZST.ZI.EUR.S1311.B.A604.R10XX.R.A.A._Z._Z.A"
)
BOE = (
    "https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp?csv.x=yes"
    "&Datefrom=01/Jan/1999&Dateto=now&SeriesCodes=IUDSNZC&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N"
)
MOF = "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/historical/jgbcme_all.csv"
WB = (
    "https://api.worldbank.org/v2/country/DEU;JPN;GBR/indicator/NY.GDP.MKTP.CD"
    "?format=json&per_page=500&date=1990:2030"
)
MONTHS = {
    m: i
    for i, m in enumerate(
        ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1
    )
}


def get(url: str, accept: str | None = None) -> str:
    """GET through curl (OS trust store), with retries."""
    cmd = ["/usr/bin/curl", "-sSf", "--retry", "3", "-m", "180", "-A", UA, url]
    if accept:
        cmd[1:1] = ["-H", f"Accept: {accept}"]
    return subprocess.run(cmd, capture_output=True, check=True).stdout.decode("utf-8-sig")


def write(name: str, source: str, header: list[str], rows: list[tuple[object, ...]]) -> None:
    """Write one CSV with a source comment line."""
    with (OUT / name).open("w", newline="") as f:
        f.write(f"# source: {source}\n")
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print(f"{name}: {len(rows)} rows")


def bund() -> None:
    """German 10-year zero yield, daily."""
    text = get(BBK, "application/vnd.sdmx.data+csv;version=1.0.0")
    rows = []
    for r in csv.DictReader(io.StringIO(text), delimiter=";"):
        value = r.get("OBS_VALUE", "")
        if value not in ("", "."):
            rows.append((r["TIME_PERIOD"], float(value.replace(",", "."))))
    write("bund10.csv", BBK, ["date", "bund10"], rows)


def gilt() -> None:
    """UK 10-year nominal zero yield, daily."""
    rows = []
    for r in csv.DictReader(io.StringIO(get(BOE))):
        day, mon, year = r["DATE"].split()
        if r["IUDSNZC"].strip():
            rows.append((f"{year}-{MONTHS[mon]:02d}-{int(day):02d}", float(r["IUDSNZC"])))
    write("gilt10.csv", BOE, ["date", "gilt10"], rows)


def jgb() -> None:
    """Japan 10-year JGB par yield, daily."""
    lines = get(MOF).splitlines()[1:]
    rows = []
    for r in csv.DictReader(lines):
        y, m, d = (int(x) for x in r["Date"].split("/"))
        if r["10Y"] not in ("", "-"):
            rows.append((f"{y}-{m:02d}-{d:02d}", float(r["10Y"])))
    write("jgb10.csv", MOF, ["date", "jgb10"], rows)


def gdp() -> None:
    """Annual nominal GDP in current USD."""
    data = json.loads(get(WB))[1]
    rows = sorted(
        (int(r["date"]), r["countryiso3code"], r["value"]) for r in data if r["value"] is not None
    )
    write("gdp_usd.csv", WB, ["year", "country", "gdp_usd"], rows)


def main() -> int:
    """Fetch every series."""
    OUT.mkdir(parents=True, exist_ok=True)
    for fetch in (bund, gilt, jgb, gdp):
        fetch()
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
