#!/usr/bin/env python3
"""Fetch CFTC legacy Commitments of Traders (futures only) history into ``data/cftc/`` (local).

Usage: uv run --locked python scripts/fetch_cftc_cot.py [--last-year 2026] [--from DIR]

Source: the CFTC's historical compressed files (https://www.cftc.gov/MarketReports/
CommitmentsofTraders/HistoricalCompressed/index.htm): ``deacot1986_2016.zip`` and one
``deacot<year>.zip`` per later year, each holding ``annual.txt``. ``--from DIR`` reads zips
already downloaded to DIR (owner-approved download, 2026-12-08) instead of fetching them.

Writes two tables, one row per market and report date (the Tuesday the positions are as of):
``data/cftc/cot_legacy_futures.csv`` (``report_date``, ``market``, ``code``, ``open_interest``)
and ``data/cftc/cot_legacy_positions.csv`` (the same keys plus non-commercial long, short and
spreading, commercial long and short, and non-reportable long and short, all contracts). The
report for Tuesday t is released on the Friday after t at 15:30 New York; a study must use it only
from then (``ustalpha.data.positioning.cot_release_date``).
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
KEYS = {
    "report_date": "As of Date in Form YYYY-MM-DD",
    "market": "Market and Exchange Names",
    "code": "CFTC Contract Market Code",
}
COUNTS = {
    "open_interest": "Open Interest (All)",
    "noncomm_long": "Noncommercial Positions-Long (All)",
    "noncomm_short": "Noncommercial Positions-Short (All)",
    "noncomm_spread": "Noncommercial Positions-Spreading (All)",
    "comm_long": "Commercial Positions-Long (All)",
    "comm_short": "Commercial Positions-Short (All)",
    "nonrept_long": "Nonreportable Positions-Long (All)",
    "nonrept_short": "Nonreportable Positions-Short (All)",
}


def get(url: str) -> bytes:
    """GET through curl (OS trust store), with retries."""
    cmd = ["/usr/bin/curl", "-sSf", "--retry", "3", "-m", "300", "-A", UA, url]
    return subprocess.run(cmd, capture_output=True, check=True).stdout


def rows(blob: bytes) -> list[tuple[str | int, ...]]:
    """The (date, market, code, *counts) rows of one zip."""
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        text = z.read(z.namelist()[0]).decode("latin-1")
    out: list[tuple[str | int, ...]] = []
    for raw in csv.DictReader(io.StringIO(text)):
        r = {k.strip(): v for k, v in raw.items() if k}
        keys = [r[v].strip() for v in KEYS.values()]
        counts = [int(r[v].strip()) for v in COUNTS.values()]
        out.append((*keys, *counts))
    return out


def main() -> int:
    """Fetch (or read) every file and write both tables."""
    last = 2026
    if "--last-year" in sys.argv:
        last = int(sys.argv[sys.argv.index("--last-year") + 1])
    local = Path(sys.argv[sys.argv.index("--from") + 1]) if "--from" in sys.argv else None
    OUT.mkdir(parents=True, exist_ok=True)
    names = ["deacot1986_2016.zip"] + [f"deacot{y}.zip" for y in range(2017, last + 1)]
    data: set[tuple[str | int, ...]] = set()
    for name in names:
        blob = (local / name).read_bytes() if local else get(BASE + name)
        part = rows(blob)
        print(f"{name}: {len(part)} rows")
        data.update(part)
    ordered = sorted(data, key=lambda t: (str(t[0]), str(t[1]), str(t[2])))
    with (OUT / "cot_legacy_futures.csv").open("w", newline="") as f:
        f.write(f"# source: {BASE} (legacy futures-only annual files)\n")
        w = csv.writer(f)
        w.writerow([*KEYS, "open_interest"])
        w.writerows(
            sorted({t[:4] for t in ordered}, key=lambda t: (str(t[0]), str(t[1]), str(t[2])))
        )
    with (OUT / "cot_legacy_positions.csv").open("w", newline="") as f:
        f.write(f"# source: {BASE} (legacy futures-only annual files)\n")
        w = csv.writer(f)
        w.writerow([*KEYS, *COUNTS])
        w.writerows(ordered)
    print(f"cot_legacy_positions.csv: {len(ordered)} rows")
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
