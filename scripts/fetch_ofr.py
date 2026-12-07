#!/usr/bin/env python3
"""Fetch the OFR Short-term Funding Monitor repo dataset and build a clean table (local).

Usage:
    uv run --locked python scripts/fetch_ofr.py [--start 2014-01-01] [--end 2026-12-06] [--no-fetch]

Source: the OFR API (https://www.financialresearch.gov/short-term-funding-monitor/api/, no key),
``https://data.financialresearch.gov/v1/series/dataset?dataset=repo&start_date=..&end_date=..``:
every repo mnemonic (DVP, GCF and tri-party rates and volumes by collateral and term,
preliminary and final as separate series) for one calendar year per request, gzip.
Raw: ``data/raw/ofr/repo/YYYY.json.gz``. Clean: ``data/funding/ofr_repo/year=YYYY/`` (one row per
date and mnemonic) and ``data/funding/ofr_repo_metadata.parquet``. Tri-party starts 2014-08-22,
DVP and GCF 2018-05.

Polite: one request at a time, at least 1.5 s apart, retries with backoff. Resumable: a year's
raw file is reused when it was downloaded more than 7 days after the year ended (OFR finals are
quarterly, so recent years are fetched again each run). ``--no-fetch`` rebuilds from raw only.
"""

import argparse
import json
import logging
import sys
from datetime import UTC, date, datetime, timedelta

import pandas as pd

from ustalpha.data import funding as fd

URL = "https://data.financialresearch.gov/v1/series/dataset?dataset=repo&start_date={start}&end_date={end}"
RAW = fd.RAW_DIR / "ofr" / "repo"
# Final series are revised for the previous quarter, so a year settles a quarter after it ends.
SETTLE_DAYS = 120
LOG = logging.getLogger("fetch_ofr")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--start", type=date.fromisoformat, default=date(2014, 1, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=datetime.now(UTC).date())
    parser.add_argument("--no-fetch", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    client = fd.PoliteClient(min_interval_s=1.5)
    if not args.no_fetch:
        for year in range(args.start.year, args.end.year + 1):
            lo, hi = date(year, 1, 1), min(date(year, 12, 31), args.end)
            path = RAW / f"{year}.json.gz"
            if path.exists():
                written = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC).date()
                if written >= date(year, 12, 31) + timedelta(days=SETTLE_DAYS):
                    continue
            url = URL.format(start=lo.isoformat(), end=hi.isoformat())
            payload = client.get(url)
            json.loads(payload)
            fd.save_raw(path, payload, url=url)
            LOG.info("saved %s (%d bytes)", path.name, len(payload))
    files = sorted(RAW.glob("*.json.gz"))
    if not files:
        raise SystemExit("no raw OFR files")
    parts = [fd.parse_ofr_dataset(json.loads(fd.read_raw(p))) for p in files]
    values = pd.concat([p.observations for p in parts], ignore_index=True)
    if values.duplicated(["date", "mnemonic"]).any():
        raise SystemExit("duplicate (date, mnemonic) across yearly files")
    # Metadata from the newest file (last_update reflects the latest download).
    metadata = parts[-1].metadata
    fd.write_table(values.sort_values(["date", "mnemonic"]), fd.OFR_DIR, by_year="date")
    fd.write_table(metadata, fd.OFR_META_PATH)
    summary = values.groupby(["service", "vintage"])["date"].agg(["min", "max", "size"])
    LOG.info(
        "ofr repo: %d rows, %d mnemonics\n%s", len(values), values["mnemonic"].nunique(), summary
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
