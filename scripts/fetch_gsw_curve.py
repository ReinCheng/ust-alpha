#!/usr/bin/env python3
"""Refresh the local Fed nominal yield-curve CSV and its download metadata."""

import argparse
import csv
import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

SOURCE_URL = "https://www.federalreserve.gov/data/yield-curve-tables/feds200628.csv"
OUTPUT = Path(__file__).resolve().parents[1] / "data" / "curves" / "feds200628.csv"


def _check_csv(path: Path) -> None:
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source)
        header = next((row for row in rows if row and row[0].strip().upper() == "DATE"), [])
        required = {"BETA0", "TAU2", "SVENY01", "SVENY30", "SVENPY01", "SVENPY30"}
        first_data_row = next(rows, [])
        if not required.issubset(header) or len(first_data_row) != len(header):
            msg = "Fed response does not have the expected GSW CSV header and data"
            raise ValueError(msg)


def main() -> int:
    """Download to staging and replace the local files after checking the response."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    request = Request(SOURCE_URL, headers={"User-Agent": "ustalpha-research"})
    with urlopen(request, timeout=120) as response:
        payload = response.read()
    metadata = {
        "source_url": SOURCE_URL,
        "downloaded_at": datetime.now(UTC).isoformat(),
        "sha256": sha256(payload).hexdigest(),
    }

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".gsw-", dir=OUTPUT.parent) as staging:
        snapshot = Path(staging) / OUTPUT.name
        snapshot.write_bytes(payload)
        _check_csv(snapshot)
        sidecar = snapshot.with_suffix(".json")
        sidecar.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        snapshot.replace(OUTPUT)
        sidecar.replace(OUTPUT.with_suffix(".json"))
    print(f"Refreshed {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
