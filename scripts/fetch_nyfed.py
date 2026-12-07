#!/usr/bin/env python3
"""Fetch NY Fed Markets API data and build clean funding tables (local, not committed).

Usage:
    uv run --locked python scripts/fetch_nyfed.py [--datasets seclending rates pd]
        [--start 1999-04-01] [--end 2026-12-06] [--no-fetch]

Datasets (https://markets.newyorkfed.org/api, no key):
- ``seclending``: SOMA securities lending results with per-CUSIP details, one request per month
  (``/api/seclending/all/results/details/search.json``) from 1999-04 (the first operation is
  1999-04-29). Raw: ``data/raw/nyfed/seclending/YYYY-MM.json.gz``. Clean:
  ``data/funding/nyfed_seclending/{operations,details}/year=YYYY/``.
- ``rates``: reference rates (SOFR, BGCR, TGCR, EFFR, OBFR, SOFR averages and index) with
  percentiles and volumes, one request per year (``/api/rates/all/search.json``) from 2000 (EFFR
  starts 2000-07-03). Raw: ``data/raw/nyfed/rates/YYYY.json.gz``. Clean:
  ``data/funding/nyfed_rates/year=YYYY/``.
- ``pd``: primary dealer statistics, every series and as-of date in one bulk CSV
  (``/api/pd/get/all/timeseries.csv``), plus the as-of list (series break per date), the series
  list (descriptions) and the series breaks. Raw: ``data/raw/nyfed/pd/``. Clean:
  ``data/funding/nyfed_primary_dealer.parquet``.

Polite: one request at a time, at least 1.5 s apart, retries with backoff, a descriptive client
name. Resumable: a monthly or yearly raw file is reused when it was downloaded more than 7 days
after its period ended; anything newer is fetched again. ``--no-fetch`` rebuilds the clean
tables from raw only. Set ``USTALPHA_DATA_DIR`` to choose the data tree.
"""

import argparse
import json
import logging
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd

from ustalpha.data import funding as fd

API = "https://markets.newyorkfed.org/api"
RAW = fd.RAW_DIR / "nyfed"
SETTLE_DAYS = 7
LOG = logging.getLogger("fetch_nyfed")


def months(start: date, end: date) -> list[tuple[date, date]]:
    out = []
    cur = date(start.year, start.month, 1)
    while cur <= end:
        nxt = date(cur.year + (cur.month == 12), cur.month % 12 + 1, 1)
        out.append((cur, min(nxt - timedelta(days=1), end)))
        cur = nxt
    return out


def years(start: date, end: date) -> list[tuple[date, date]]:
    return [(date(y, 1, 1), min(date(y, 12, 31), end)) for y in range(start.year, end.year + 1)]


def is_settled(path: Path, period_end: date) -> bool:
    """A raw chunk is final when downloaded at least SETTLE_DAYS after its period ended."""
    if not path.exists():
        return False
    written = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC).date()
    return written >= period_end + timedelta(days=SETTLE_DAYS)


def fetch_chunks(
    client: fd.PoliteClient,
    url_template: str,
    directory: Path,
    chunks: list[tuple[date, date]],
    label,
) -> None:
    for lo, hi in chunks:
        path = directory / f"{label(lo)}.json.gz"
        if is_settled(path, hi):
            continue
        url = url_template.format(start=lo.isoformat(), end=hi.isoformat())
        payload = client.get(url)
        json.loads(payload)  # fail fast on a non-JSON answer
        fd.save_raw(path, payload, url=url)
        LOG.info("saved %s (%d bytes)", path.name, len(payload))


def build_seclending() -> None:
    files = sorted((RAW / "seclending").glob("*.json.gz"))
    if not files:
        raise SystemExit("no raw seclending files")
    parts = [fd.parse_seclending(json.loads(fd.read_raw(p))) for p in files]
    ops = pd.concat([p.operations for p in parts], ignore_index=True)
    details = pd.concat([p.details for p in parts], ignore_index=True)
    # Month chunks do not overlap, but a re-fetched month replaces its file, so keys stay unique.
    if ops["operation_id"].duplicated().any():
        raise SystemExit("duplicate operation ids across monthly files")
    if details.duplicated(["operation_id", "cusip", "detail_seq"]).any():
        dup = details.loc[details.duplicated(["operation_id", "cusip", "detail_seq"], keep=False)]
        raise SystemExit(f"duplicate (operation_id, cusip, detail_seq) rows:\n{dup.head()}")
    out = fd.SECLENDING_DIR
    fd.write_table(
        ops.sort_values(["operation_date", "operation_id"]),
        out / "operations",
        by_year="operation_date",
    )
    fd.write_table(
        details.sort_values(["operation_date", "operation_id", "cusip"]),
        out / "details",
        by_year="operation_date",
    )
    LOG.info(
        "seclending: %d operations, %d detail rows, %s to %s",
        len(ops),
        len(details),
        ops["operation_date"].min().date(),
        ops["operation_date"].max().date(),
    )


def build_rates() -> None:
    files = sorted((RAW / "rates").glob("*.json.gz"))
    if not files:
        raise SystemExit("no raw rates files")
    frame = pd.concat(
        [fd.parse_reference_rates(json.loads(fd.read_raw(p))) for p in files], ignore_index=True
    )
    if frame.duplicated(["date", "rate_type"]).any():
        raise SystemExit("duplicate (date, rate_type) across yearly files")
    # Publication follows each series' next observation, which can sit in the next yearly file.
    frame["available_at"] = fd.rates_available_at(frame)
    fd.write_table(frame.sort_values(["date", "rate_type"]), fd.RATES_DIR, by_year="date")
    LOG.info(
        "rates: %d rows; %s",
        len(frame),
        frame.groupby("rate_type")["date"].agg(["min", "max", "size"]).to_dict("index"),
    )


def fetch_pd(client: fd.PoliteClient) -> None:
    targets = {
        "timeseries_all.csv.gz": f"{API}/pd/get/all/timeseries.csv",
        "asof.json.gz": f"{API}/pd/list/asof.json",
        "list_timeseries.json.gz": f"{API}/pd/list/timeseries.json",
        "seriesbreaks.json.gz": f"{API}/pd/list/seriesbreaks.json",
    }
    for name, url in targets.items():
        payload = client.get(url)
        fd.save_raw(RAW / "pd" / name, payload, url=url)
        LOG.info("saved pd/%s (%d bytes)", name, len(payload))


def build_pd() -> None:
    base = RAW / "pd"
    asof = json.loads(fd.read_raw(base / "asof.json.gz"))["pd"]["asofdates"]
    listing = json.loads(fd.read_raw(base / "list_timeseries.json.gz"))["pd"]["timeseries"]
    frame = fd.parse_primary_dealer(
        fd.read_raw(base / "timeseries_all.csv.gz").decode("utf-8-sig"),
        {a["asof"]: a["seriesbreak"] for a in asof},
        {s["keyid"]: s["description"] for s in listing},
    )
    fd.write_table(frame, fd.PD_PATH)
    LOG.info(
        "primary dealer: %d rows, %d series, %s to %s",
        len(frame),
        frame["keyid"].nunique(),
        frame["asof_date"].min().date(),
        frame["asof_date"].max().date(),
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--datasets",
        nargs="+",
        default=["seclending", "rates", "pd"],
        choices=["seclending", "rates", "pd"],
    )
    parser.add_argument("--start", type=date.fromisoformat, default=None)
    parser.add_argument("--end", type=date.fromisoformat, default=datetime.now(UTC).date())
    parser.add_argument(
        "--no-fetch", action="store_true", help="rebuild clean tables from raw only"
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    client = fd.PoliteClient(min_interval_s=1.5)
    if "seclending" in args.datasets:
        if not args.no_fetch:
            fetch_chunks(
                client,
                API + "/seclending/all/results/details/search.json?startDate={start}&endDate={end}",
                RAW / "seclending",
                months(args.start or date(1999, 4, 1), args.end),
                lambda d: f"{d:%Y-%m}",
            )
        build_seclending()
    if "rates" in args.datasets:
        if not args.no_fetch:
            fetch_chunks(
                client,
                API + "/rates/all/search.json?startDate={start}&endDate={end}",
                RAW / "rates",
                years(args.start or date(2000, 1, 1), args.end),
                lambda d: f"{d:%Y}",
            )
        build_rates()
    if "pd" in args.datasets:
        if not args.no_fetch:
            fetch_pd(client)
        build_pd()
    return 0


if __name__ == "__main__":
    sys.exit(main())
