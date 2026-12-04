#!/usr/bin/env python3
"""Fetch the Baker-Bloom-Davis US policy uncertainty indices into ``data/epu/`` (local, not committed).

Usage: uv run --locked python scripts/fetch_epu.py

Source: https://www.policyuncertainty.com/ (free):
- ``Categorical_EPU_Data.xlsx``: monthly US categorical news-based indices (fiscal policy, taxes,
  government spending, monetary policy, ...), written as ``categorical_monthly.csv`` with ``date``
  (first of the observation month) and one column per category;
- ``All_Daily_Policy_Data.csv``: the daily US news-based EPU, written as ``daily_news.csv``.
The raw files are kept under ``data/epu/raw/<download date>/`` because the indices are revised;
every output file's first line names its source and the download date. A month's value is
published early in the next month; a study decides when each value was usable.
Standard library and ``curl`` only; no keys; a generic client name.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "data" / "epu"
BASE = "https://www.policyuncertainty.com/media/"
UA = "research-client"
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def get(url: str) -> bytes:
    """GET through curl (OS trust store), with retries."""
    cmd = ["/usr/bin/curl", "-sSf", "--retry", "3", "-m", "180", "-A", UA, url]
    return subprocess.run(cmd, capture_output=True, check=True).stdout


def col_index(ref: str) -> int:
    """Zero-based column of a cell reference such as ``C12``."""
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):  # type: ignore[union-attr]
        n = n * 26 + ord(ch) - 64
    return n - 1


def first_sheet(blob: bytes) -> list[list[str]]:
    """The cells of the first worksheet of an xlsx file, as strings (standard library only)."""
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            shared = ["".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")) for si in root]
        sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    table: list[list[str]] = []
    for row in sheet.iter(f"{{{NS['m']}}}row"):
        cells: dict[int, str] = {}
        for c in row.findall("m:c", NS):
            v = c.find("m:v", NS)
            if v is None or v.text is None:
                continue
            cells[col_index(c.get("r", "A1"))] = (
                shared[int(v.text)] if c.get("t") == "s" else v.text
            )
        if cells:
            table.append([cells.get(i, "") for i in range(max(cells) + 1)])
    return table


def categorical(blob: bytes, stamp: str) -> None:
    """Write the monthly categorical indices."""
    table = first_sheet(blob)
    head = [h.strip() for h in table[0]]
    i_year, i_month = head.index("Year"), head.index("Month")
    cats = [(i, h) for i, h in enumerate(head) if i not in (i_year, i_month) and h]
    rows = []
    for r in table[1:]:
        if len(r) <= i_month or not r[i_year].strip() or not r[i_month].strip():
            continue
        try:
            year, month = int(float(r[i_year])), int(float(r[i_month]))
        except ValueError:
            continue
        rows.append([f"{year}-{month:02d}-01"] + [r[i] if i < len(r) else "" for i, _ in cats])
    with (OUT / "categorical_monthly.csv").open("w", newline="") as f:
        f.write(f"# source: {BASE}Categorical_EPU_Data.xlsx, downloaded {stamp}\n")
        w = csv.writer(f)
        w.writerow(["date"] + [h for _, h in cats])
        w.writerows(rows)
    print(f"categorical_monthly.csv: {len(rows)} rows, {len(cats)} categories")


def daily(blob: bytes, stamp: str) -> None:
    """Write the daily news-based index."""
    rows = []
    for raw in csv.DictReader(io.StringIO(blob.decode("utf-8-sig"))):
        r = {k.strip(): v.strip() for k, v in raw.items() if k}
        if r.get("year") and r.get("month") and r.get("day"):
            d = dt.date(int(r["year"]), int(r["month"]), int(r["day"]))
            rows.append((d.isoformat(), r["daily_policy_index"]))
    with (OUT / "daily_news.csv").open("w", newline="") as f:
        f.write(f"# source: {BASE}All_Daily_Policy_Data.csv, downloaded {stamp}\n")
        w = csv.writer(f)
        w.writerow(["date", "epu_daily"])
        w.writerows(rows)
    print(f"daily_news.csv: {len(rows)} rows")


def main() -> int:
    """Fetch, keep the raw vintage, and write the tables."""
    stamp = dt.date.today().isoformat()
    raw = OUT / "raw" / stamp
    raw.mkdir(parents=True, exist_ok=True)
    cat = get(BASE + "Categorical_EPU_Data.xlsx")
    day = get(BASE + "All_Daily_Policy_Data.csv")
    (raw / "Categorical_EPU_Data.xlsx").write_bytes(cat)
    (raw / "All_Daily_Policy_Data.csv").write_bytes(day)
    categorical(cat, stamp)
    daily(day, stamp)
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
