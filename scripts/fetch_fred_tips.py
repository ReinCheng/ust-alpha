#!/usr/bin/env python3
"""Fetch FRED TIPS real yields and breakevens and build a clean daily table (local).

Usage:
    uv run --locked python scripts/fetch_fred_tips.py [--no-fetch]

Series (FRED public CSV endpoint ``https://fred.stlouisfed.org/graph/fredgraph.csv?id=<ID>``, no
key): DFII5, DFII7, DFII10, DFII20, DFII30 (H.15 TIPS constant-maturity real yields, percent),
T5YIE, T10YIE (breakevens = nominal CMT minus TIPS CMT, percent) and T5YIFR (5y5y forward
breakeven, percent), all daily, full history, latest vintage. Raw: ``data/raw/fred/<ID>.csv``.
Clean: ``data/macro/tips_fred/`` (``year=`` partitions), one row per date, ``available_at`` = the
next federal business day at 16:15 New York (the H.15 posting with that date's values).

Polite: one request per series (each is a single small file), at least 2 s apart. Every run
fetches again (the files are small and the latest values change daily); ``--no-fetch`` rebuilds
from raw only.
"""

import argparse
import logging
import sys

from ustalpha.data import funding as fd

URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"
RAW = fd.RAW_DIR / "fred"
LOG = logging.getLogger("fetch_fred_tips")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--no-fetch", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    client = fd.PoliteClient(min_interval_s=2.0)
    series = {}
    for sid in fd.FRED_TIPS_SERIES:
        path = RAW / f"{sid}.csv"
        if not args.no_fetch:
            payload = client.get(URL.format(sid))
            fd.parse_fred_csv(payload.decode("utf-8-sig"), sid)  # fail fast
            fd.save_raw(path, payload, url=URL.format(sid))
        series[sid] = fd.parse_fred_csv(path.read_bytes().decode("utf-8-sig"), sid)
        frame = series[sid]
        LOG.info(
            "%s: %d values, %s to %s",
            sid,
            len(frame),
            frame["date"].min().date(),
            frame["date"].max().date(),
        )
    table = fd.build_tips_table(series)
    fd.write_table(table, fd.TIPS_DIR, by_year="date")
    LOG.info(
        "tips_fred: %d rows, %s to %s",
        len(table),
        table["date"].min().date(),
        table["date"].max().date(),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
