#!/usr/bin/env python3
"""Fetch CFTC legacy Commitments of Traders (futures only) history into ``data/cftc/`` (local).

Usage: uv run --locked python scripts/fetch_cftc_cot.py [--last-year 2026]

Source: the CFTC's historical compressed files (https://www.cftc.gov/MarketReports/
CommitmentsofTraders/HistoricalCompressed/index.htm): ``deacot1986_2016.zip`` and one
``deacot<year>.zip`` per later year, each holding ``annual.txt``. Writes
``data/cftc/cot_legacy_futures.csv`` with one row per market and report date: ``report_date``
(the Tuesday the positions are as of), ``market`` (CFTC market and exchange name), ``code``
(CFTC contract market code) and ``open_interest`` (all, contracts). The report for Tuesday t is
released on the Friday after t at 15:30 New York; a study must use it only from then.
Standard library and ``curl`` only; no keys; a generic client name.
"""

from __future__ import annotations

import csv
import io
import subprocess
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "data" / "cftc"
BASE = "https://www.cftc.gov/files/dea/history/"
UA = "research-client"


def get(url: str) -> bytes:
    """GET through curl (OS trust store), with retries."""
    cmd = ["/usr/bin/curl", "-sSf", "--retry", "3", "-m", "300", "-A", UA, url]
    return subprocess.run(cmd, capture_output=True, check=True).stdout


def rows(blob: bytes) -> list[tuple[str, str, str, int]]:
    """The (date, market, code, open interest) rows of one zip."""
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        text = z.read(z.namelist()[0]).decode("latin-1")
    out = []
    for raw in csv.DictReader(io.StringIO(text)):
        r = {k.strip(): v for k, v in raw.items() if k}
        out.append(
            (
                r["As of Date in Form YYYY-MM-DD"].strip(),
                r["Market and Exchange Names"].strip(),
                r["CFTC Contract Market Code"].strip(),
                int(r["Open Interest (All)"].strip()),
            )
        )
    return out


def main() -> int:
    """Fetch every file and write one table."""
    last = 2026
    if "--last-year" in sys.argv:
        last = int(sys.argv[sys.argv.index("--last-year") + 1])
    OUT.mkdir(parents=True, exist_ok=True)
    names = ["deacot1986_2016.zip"] + [f"deacot{y}.zip" for y in range(2017, last + 1)]
    data: set[tuple[str, str, str, int]] = set()
    for name in names:
        part = rows(get(BASE + name))
        print(f"{name}: {len(part)} rows")
        data.update(part)
    with (OUT / "cot_legacy_futures.csv").open("w", newline="") as f:
        f.write(f"# source: {BASE} (legacy futures-only annual files)\n")
        w = csv.writer(f)
        w.writerow(["report_date", "market", "code", "open_interest"])
        w.writerows(sorted(data))
    print(f"cot_legacy_futures.csv: {len(data)} rows")
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
