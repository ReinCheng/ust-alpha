#!/usr/bin/env python3
"""Fetch CFTC Traders in Financial Futures (TFF) history and build a clean table (local).

Usage:
    uv run --locked python scripts/fetch_cftc_tff.py [--start 2006] [--end 2026] [--no-fetch]

Source: the CFTC historical compressed files
(https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalCompressed/index.htm):
futures only ``fin_fut_txt_2006_2016.zip`` and ``fut_fin_txt_<year>.zip``; futures and options
combined ``fin_com_txt_2006_2016.zip`` and ``com_fin_txt_<year>.zip``.
Raw: ``data/raw/cftc/tff/<file>.zip`` (as delivered). Clean: ``data/positioning/cftc_tff/``
(``year=`` partitions), Treasury, fed funds, SOFR and Eurodollar markets, both report types, one
row per (report_type, report_date, contract_code). Positions are as of Tuesday and released Friday
15:30 New York (holiday and shutdown rules in ``ustalpha.data.positioning``).

Polite: one request at a time, at least 2 s apart. Resumable: the 2006-2016 files and finished
years are downloaded once; the current year is fetched again on every run.
"""

import argparse
import logging
import sys
from datetime import UTC, datetime

import pandas as pd

from ustalpha.data import funding as fd
from ustalpha.data import positioning as pos

BASE = "https://www.cftc.gov/files/dea/history/"
RAW = fd.RAW_DIR / "cftc" / "tff"
LOG = logging.getLogger("fetch_cftc_tff")


def file_names(start: int, end: int) -> list[tuple[str, str, bool]]:
    """(file name, report type, final) for every file covering ``start..end``."""
    out = []
    if start <= 2016:
        out += [
            ("fin_fut_txt_2006_2016.zip", "futures_only", True),
            ("fin_com_txt_2006_2016.zip", "combined", True),
        ]
    current = datetime.now(UTC).year
    for year in range(max(start, 2017), end + 1):
        out += [
            (f"fut_fin_txt_{year}.zip", "futures_only", year < current),
            (f"com_fin_txt_{year}.zip", "combined", year < current),
        ]
    return out


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--start", type=int, default=2006)
    parser.add_argument("--end", type=int, default=datetime.now(UTC).year)
    parser.add_argument("--no-fetch", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    client = fd.PoliteClient(min_interval_s=2.0)
    names = file_names(args.start, args.end)
    if not args.no_fetch:
        for name, _, final in names:
            path = RAW / name
            if final and path.exists():
                continue
            blob = client.get(BASE + name)
            pos.read_tff_zip(blob)  # fail fast on a non-zip answer
            fd.save_raw(path, blob, url=BASE + name)
            LOG.info("saved %s (%d bytes)", name, len(blob))
    frames = []
    for name, report_type, _ in file_names(2006, datetime.now(UTC).year):
        path = RAW / name
        if not path.exists():
            raise SystemExit(f"missing raw file {path}")
        frames.append(pos.parse_tff(pos.read_tff_zip(path.read_bytes()), report_type=report_type))
    table = pd.concat(frames, ignore_index=True)
    key = ["report_type", "report_date", "contract_code"]
    dup = table.duplicated(key, keep=False)
    if dup.any():
        # The same report can sit in two files (e.g. an annual file and a late correction);
        # keep it only when the copies are identical.
        dups = table.loc[dup]
        if len(dups.drop_duplicates()) != dups[key].drop_duplicates().shape[0]:
            raise SystemExit(f"conflicting duplicate TFF rows:\n{dups[key].head()}")
        table = table.drop_duplicates(key)
    fd.write_table(table.sort_values(key), pos.TFF_DIR, by_year="report_date")
    summary = table.groupby(["report_type", "group"])["report_date"].agg(["min", "max", "size"])
    LOG.info("cftc tff: %d rows\n%s", len(table), summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
