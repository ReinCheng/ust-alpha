#!/usr/bin/env python3
"""Fetch public macro series from FRED into ``data/macro/`` (local, not committed).

Usage: uv run --locked python scripts/fetch_macro.py

- ``payems.csv``: total nonfarm payrolls (BLS via FRED ``PAYEMS``, thousands, monthly, LATEST
  vintage: revised values, so a study must lag it and treat revisions as a small look-ahead);
- ``effr.csv``: effective federal funds rate (NY Fed via FRED ``EFFR``, percent, daily);
- ``sofr.csv``: secured overnight financing rate (NY Fed via FRED ``SOFR``, percent, daily);
- ``rrp.csv``: overnight reverse repo (FRED ``RRPONTSYD``, USD bn, daily);
- ``core_cpi.csv``: CPI less food and energy (BLS via FRED ``CPILFESL``, index, monthly, seasonally
  adjusted, LATEST vintage: a month's value is published about mid next month);
- ``vix.csv``: CBOE VIX close (FRED ``VIXCLS``, index points, daily; the close is after 16:00 New
  York, so it is usable from the next session);
- ``gdp.csv``: US nominal GDP (BEA via FRED ``GDP``, USD bn, quarterly, seasonally adjusted annual
  rate, LATEST vintage: a quarter's advance estimate is published about four weeks after it ends).
Columns: ``date`` (observation date) and the series value; each file carries its source URL in the
header comment. Standard library only; no API key (FRED's public CSV endpoint). Kept out of the
repository so that study workspaces see these series only through a study extract that stops
where that study's holdout begins.
"""

from __future__ import annotations

import csv
import io
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "data" / "macro"
UA = {"User-Agent": "research-client"}
SERIES = {
    "payems": "PAYEMS",
    "effr": "EFFR",
    "sofr": "SOFR",
    "rrp": "RRPONTSYD",
    "core_cpi": "CPILFESL",
    "vix": "VIXCLS",
    "gdp": "GDP",
}
URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"


def get(url: str) -> str:
    """GET with certificate verification; fall back to curl (OS trust store) on a CA mismatch."""
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return str(r.read().decode("utf-8"))
    except urllib.error.URLError as e:
        if not isinstance(e.reason, ssl.SSLCertVerificationError):
            raise
    out = subprocess.run(
        ["/usr/bin/curl", "-sSf", "-m", "120", "-A", UA["User-Agent"], url],
        capture_output=True,
        check=True,
    )
    return out.stdout.decode("utf-8")


def fetch(name: str, series: str) -> int:
    """Write one series; returns the number of rows with a value."""
    url = URL.format(series)
    rows = list(csv.reader(io.StringIO(get(url))))
    body = [(d, v) for d, v in rows[1:] if v not in ("", ".")]
    with (OUT / f"{name}.csv").open("w", newline="") as f:
        f.write(f"# source: {url} (FRED, Federal Reserve Bank of St. Louis)\n")
        w = csv.writer(f)
        w.writerow(["date", name])
        w.writerows(body)
    return len(body)


def main() -> int:
    """Fetch every series."""
    OUT.mkdir(parents=True, exist_ok=True)
    for name, series in SERIES.items():
        print(f"{name}: {fetch(name, series)} rows")
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
