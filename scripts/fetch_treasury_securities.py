#!/usr/bin/env python3
"""Fetch every Treasury auction and build the cash security master.

Usage:
    USTALPHA_DATA_DIR=<data> uv run --locked python scripts/fetch_treasury_securities.py \
        [--start 1979-01-01] [--end today] [--build-only]

Sources:
- Fiscal Data ``auctions_query`` (all fields, every auction since 1979):
  https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query
- TreasuryDirect ``TA_WS/securities/auctioned`` for the auctions Fiscal Data has not loaded yet
  (it lags by weeks): https://www.treasurydirect.gov/TA_WS/securities/auctioned?format=json&days=N

Raw JSON pages are kept gzipped under ``raw/fedinvest/securities/<UTC stamp>/``; each run writes
a new snapshot (the Fiscal Data history can be revised). The build uses the latest snapshot and
writes ``cash/securities/auctions.parquet`` (key cusip, auction_date) and
``cash/securities/securities.parquet`` (key cusip). One request at a time, 1 second apart.
"""

import argparse
import gzip
import json
import logging
import ssl
import sys
import time
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Final
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import truststore

from ustalpha.data.cash import (
    SECURITIES_DIR,
    SECURITIES_RAW_DIR,
    auctions_from_fiscal,
    auctions_from_treasurydirect,
    merge_auction_sources,
    securities_from_auctions,
)

FISCAL_URL: Final = (
    "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/"
    "auctions_query"
)
TAWS_URL: Final = "https://www.treasurydirect.gov/TA_WS/securities/auctioned"
USER_AGENT: Final = "ustalpha-research/0.1 (public data study)"
PAGE_SIZE: Final = 10_000
MIN_INTERVAL_S: Final = 1.0
TLS: Final = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
log = logging.getLogger("fetch_treasury_securities")
_last_request = 0.0


def get_json(url: str) -> Any:
    """GET JSON politely (spacing, retries with backoff on 429/5xx/network errors)."""
    global _last_request  # noqa: PLW0603 - one module-level clock for request spacing
    for attempt in range(5):
        wait = _last_request + MIN_INTERVAL_S - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_request = time.monotonic()
        try:
            request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            with urlopen(request, timeout=120, context=TLS) as response:
                return json.load(response)
        except HTTPError as exc:
            exc.close()
            if exc.code != 429 and not 500 <= exc.code < 600:
                raise
            reason = f"HTTP {exc.code}"
        except (URLError, TimeoutError, ConnectionError) as exc:
            reason = repr(exc)
        delay = 5.0 * 2**attempt
        log.warning("%s: %s, retry in %.0f s", url, reason, delay)
        time.sleep(delay)
    msg = f"{url}: giving up"
    raise ConnectionError(msg)


def save(path: Path, payload: Any) -> None:
    """Write one gzipped JSON file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(json.dumps(payload).encode(), mtime=0))


def fetch(start: date, end: date, snapshot: Path) -> None:
    """Download every Fiscal Data page, then the TreasuryDirect auctions since its last date."""
    page, pages, last = 1, 1, start
    while page <= pages:
        query = urlencode(
            {
                "filter": f"auction_date:gte:{start},auction_date:lte:{end}",
                "sort": "auction_date,cusip",
                "page[size]": PAGE_SIZE,
                "page[number]": page,
            }
        )
        payload = get_json(f"{FISCAL_URL}?{query}")
        save(snapshot / f"fiscaldata_auctions_{page:03d}.json.gz", payload)
        pages = int(payload["meta"]["total-pages"])
        rows = payload["data"]
        if rows:
            last = max(last, date.fromisoformat(max(r["auction_date"] for r in rows)))
        log.info("fiscal data page %d/%d: %d rows", page, pages, len(rows))
        page += 1
    days = (end - last).days + 14
    payload = get_json(f"{TAWS_URL}?{urlencode({'format': 'json', 'days': days})}")
    save(snapshot / "treasurydirect_auctioned.json.gz", payload)
    log.info("treasurydirect auctioned (last %d days): %d rows", days, len(payload))


def load(path: Path) -> Any:
    """Read one gzipped JSON file."""
    return json.loads(gzip.decompress(path.read_bytes()))


def build(snapshot: Path, out_dir: Path) -> dict[str, int]:
    """Build the auctions and securities tables from one raw snapshot."""
    fiscal_rows = [
        row
        for path in sorted(snapshot.glob("fiscaldata_auctions_*.json.gz"))
        for row in load(path)["data"]
    ]
    fiscal = auctions_from_fiscal(fiscal_rows)
    taws_path = snapshot / "treasurydirect_auctioned.json.gz"
    taws = auctions_from_treasurydirect(load(taws_path)) if taws_path.is_file() else fiscal.head(0)
    table = merge_auction_sources(fiscal, taws)
    master = securities_from_auctions(table)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, frame in (("auctions", table), ("securities", master)):
        tmp = out_dir / f"{name}.parquet.tmp"
        frame.to_parquet(tmp, index=False, compression="zstd")
        tmp.replace(out_dir / f"{name}.parquet")
    (out_dir / "SOURCE.json").write_text(
        json.dumps({"snapshot": snapshot.name, "built_at_utc": datetime.now(UTC).isoformat()})
        + "\n",
        encoding="utf-8",
    )
    return {
        "fiscal_rows": len(fiscal),
        "treasurydirect_added": len(table) - len(fiscal),
        "auctions": len(table),
        "securities": len(master),
    }


def main() -> int:
    """Fetch a new snapshot (unless ``--build-only``) and build the tables."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--start", type=date.fromisoformat, default=date(1979, 1, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=datetime.now(UTC).date())
    parser.add_argument("--build-only", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stderr
    )
    if args.build_only:
        snapshots = sorted(p for p in SECURITIES_RAW_DIR.iterdir() if p.is_dir())
        if not snapshots:
            log.error("no raw snapshot under %s", SECURITIES_RAW_DIR)
            return 1
        snapshot = snapshots[-1]
    else:
        snapshot = SECURITIES_RAW_DIR / datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        fetch(args.start, args.end, snapshot)
    log.info("built %s from %s", build(snapshot, SECURITIES_DIR), snapshot)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
