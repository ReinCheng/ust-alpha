#!/usr/bin/env python3
"""Fetch SEC EDGAR quarterly form indexes and keep prospectus filings (owner-approved, 2026-12-09).

Usage: SEC_USER_AGENT="<name> <contact email>" uv run --locked python scripts/fetch_edgar_form_index.py [FIRST_YEAR LAST_YEAR]

SEC fair-access rules require a declared User-Agent with a contact address. It is read from the
environment variable ``SEC_USER_AGENT`` at run time and never written to any file.

Writes ``data/supply/edgar_prospectus_filings.csv`` (local, never committed): one row per filing of
form 424B2, 424B3, 424B5 or FWP from
``https://www.sec.gov/Archives/edgar/full-index/<year>/QTR<q>/form.idx``, with the columns
form, company, cik, date_filed and file_name. The index gives the filing date only, not the
acceptance time.

Where a quarter's form.idx is empty (2012 Q2-Q4 on the SEC server), the same quarter's master.idx
is read instead, and if that is empty too, the quarter's daily form indexes. Re-running for a sub-range of years replaces only those years' rows. A quarter that yields no kept
row has its raw index saved under ``data/raw/edgar_form_index/`` for inspection.

Requests are throttled to about two a second, well inside SEC's limit of ten. Standard library and
``curl`` only.
"""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BASE = "https://www.sec.gov/Archives/edgar/full-index/"
KEEP = ("424B2", "424B3", "424B5", "FWP")
OUT = REPO / "data/supply/edgar_prospectus_filings.csv"
RAW = REPO / "data/raw/edgar_form_index"


def fetch(url: str, agent: str) -> str:
    """GET one index file as text through curl, with retries."""
    for attempt in range(5):
        res = subprocess.run(
            ["/usr/bin/curl", "-sS", "--fail", "--compressed", "-m", "300", "-A", agent, url],
            capture_output=True,
            check=False,
        )
        if res.returncode == 0:
            return res.stdout.decode("latin-1")
        time.sleep(5 * (attempt + 1))
    msg = f"failed: {url}"
    raise RuntimeError(msg)


def parse(text: str) -> list[list[str]]:
    """Rows of a form.idx file whose form type is kept (fixed-width after the dashed rule)."""
    lines = text.splitlines()
    start = next((i + 1 for i, line in enumerate(lines) if line.startswith("-----")), 0)
    rows: list[list[str]] = []
    for line in lines[start:]:
        parts = line.split()
        if not parts or parts[0] not in KEEP:
            continue
        # columns: form type, company name (with spaces), CIK, date filed, file name
        form, cik, filed, name = parts[0], parts[-3], parts[-2], parts[-1]
        if len(filed) == 8 and filed.isdigit():  # daily indexes write YYYYMMDD
            filed = f"{filed[:4]}-{filed[4:6]}-{filed[6:]}"
        company = " ".join(parts[1:-3])
        rows.append([form, company, cik, filed, name])
    return rows


def parse_master(text: str) -> list[list[str]]:
    """Rows of a master.idx file (CIK|Company Name|Form Type|Date Filed|Filename) whose form is kept."""
    rows: list[list[str]] = []
    for line in text.splitlines():
        parts = line.split("|")
        if len(parts) == 5 and parts[2] in KEEP:
            cik, company, form, filed, name = parts
            rows.append([form, company, cik, filed, name])
    return rows


def daily(year: int, q: int, agent: str) -> list[list[str]]:
    """Kept rows from a quarter's daily form indexes (``daily-index/<year>/QTR<q>/form.<date>.idx``)."""
    folder = f"https://www.sec.gov/Archives/edgar/daily-index/{year}/QTR{q}/"
    listing = json.loads(fetch(folder + "index.json", agent))
    names = sorted(
        i["name"]
        for i in listing["directory"]["item"]
        if i["name"].startswith("form.") and i["name"].endswith(".idx")
    )
    rows: list[list[str]] = []
    for name in names:
        time.sleep(0.5)
        rows += parse(fetch(folder + name, agent))
    return rows


def main() -> int:
    """Fetch every quarter in the year range and write the kept filings."""
    agent = os.environ.get("SEC_USER_AGENT", "").strip()
    if "@" not in agent:
        print("set SEC_USER_AGENT to '<name> <contact email>'", file=sys.stderr)
        return 2
    first, last = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) == 3 else (2009, 2024)
    rows: list[list[str]] = []
    for year in range(first, last + 1):
        for q in range(1, 5):
            text = fetch(f"{BASE}{year}/QTR{q}/form.idx", agent)
            got = parse(text)
            if (
                not got
            ):  # some form.idx files are empty (2012 Q2-Q4); master.idx lists the same filings
                time.sleep(0.5)
                got = parse_master(fetch(f"{BASE}{year}/QTR{q}/master.idx", agent))
            if not got:  # then the quarter's daily form indexes
                got = daily(year, q, agent)
            if not got:  # keep the raw file for inspection; an empty quarter is never real
                RAW.mkdir(parents=True, exist_ok=True)
                (RAW / f"form_{year}Q{q}.idx").write_text(text, encoding="latin-1")
            rows += got
            print(f"{year} Q{q}: {len(got)} rows", flush=True)
            time.sleep(0.5)
    years = {str(y) for y in range(first, last + 1)}
    if OUT.exists():  # re-fetching a sub-range keeps the other years' rows
        with OUT.open(newline="") as f:
            old = list(csv.reader(line for line in f if not line.startswith("#")))[1:]
        rows = [r for r in old if r[3][:4] not in years] + rows
        rows.sort(key=lambda r: (r[3], r[2], r[4]))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as f:
        f.write(f"# source: {BASE}<year>/QTR<q>/form.idx, forms {', '.join(KEEP)}\n")
        w = csv.writer(f)
        w.writerow(["form", "company", "cik", "date_filed", "file_name"])
        w.writerows(rows)
    print(f"{OUT.name}: {len(rows)} rows")
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
