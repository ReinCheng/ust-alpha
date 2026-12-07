#!/usr/bin/env python3
"""Fetch FedInvest daily Treasury prices per CUSIP and build the clean table.

Usage:
    USTALPHA_DATA_DIR=<data> uv run --locked python scripts/fetch_fedinvest.py \
        [--start 2000-01-03] [--end today] [--dates 2026-12-04 ...] [--oldest-first]
    USTALPHA_DATA_DIR=<data> uv run --locked python scripts/fetch_fedinvest.py --build

Source: TreasuryDirect FedInvest "Historical Prices"
(https://www.treasurydirect.gov/GA-FI/FedInvest/selectSecurityPriceDate). The form needs a
browser-like session: GET the form (session cookie and hidden ``_csrf``), POST ``priceDate``
with the token and the form URL as Referer, then GET ``securityPriceDetail`` (the 302 target)
with the same cookie and Referer.

Politeness: one request at a time, at least 2 seconds apart, a generic User-Agent, retries with
backoff on network errors and 5xx. A 429, or a 403 that persists after one session renewal,
stops the run (exit code 3): the site is refusing and must not be worked around.

Every weekday in ``[start, end]`` is requested once; the raw page is kept gzipped under
``raw/fedinvest/html/<year>/<date>.html.gz`` and one JSON line per date is appended to
``raw/fedinvest/manifest.jsonl``. Dates already in the manifest are skipped (resume).
``--build`` parses every raw page into ``cash/fedinvest/year=<Y>/part.parquet``.

Manual pages: automated fetching stopped on 2026-12-06 (the site's robots.txt disallows automated
clients; see ``research/data_reports/fedinvest.md``). Pages saved by hand from a browser ("Save
Page As", HTML) are filed with ``--import DIR``: each file is dated by its own "Prices For:"
heading, stored like a fetched page (manifest ``source`` = ``manual``), and the table is rebuilt.
"""

import argparse
import fcntl
import gzip
import hashlib
import json
import logging
import re
import ssl
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from http.client import HTTPResponse
from http.cookiejar import CookieJar
from pathlib import Path
from typing import Final, override
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import (
    HTTPCookieProcessor,
    HTTPRedirectHandler,
    HTTPSHandler,
    OpenerDirector,
    Request,
    build_opener,
)

import numpy as np
import pandas as pd
import truststore
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.config import DATA_DIR
from ustalpha.data import store
from ustalpha.data.cash import (
    FEDINVEST_RAW_DIR,
    auctions,
    build_fedinvest_table,
    fedinvest_page_date,
    fedinvest_rows,
    gsw_par_yield_at,
    on_the_run_panel,
    prices,
    read_manifest,
    snapshot_time_profile,
    yield_outliers,
)
from ustalpha.data.frames import utc_frame
from ustalpha.data.gsw import load_gsw_curve

FORM_URL: Final = "https://www.treasurydirect.gov/GA-FI/FedInvest/selectSecurityPriceDate"
DETAIL_URL: Final = "https://www.treasurydirect.gov/GA-FI/FedInvest/securityPriceDetail"
USER_AGENT: Final = "Mozilla/5.0 (compatible; ustalpha-research/0.1; public data study)"
MIN_INTERVAL_S: Final = 2.0
TIMEOUT_S: Final = 60.0
MAX_RETRIES: Final = 4
BACKOFF_S: Final = 15.0
FIRST_PROBE: Final = date(2000, 1, 3)
_CSRF = re.compile(r'name="_csrf" value="([^"]+)"')
log = logging.getLogger("fetch_fedinvest")


class RefusedError(RuntimeError):
    """The site refused requests (429, or 403 after a fresh session)."""


class _NoRedirect(HTTPRedirectHandler):
    """Return 3xx responses to the caller so the redirect is followed with a Referer."""

    @override
    def redirect_request(
        self,
        req: Request,
        fp: object,
        code: int,
        msg: str,
        headers: object,
        newurl: str,
    ) -> None:
        return None


@dataclass
class FedInvestSession:
    """A polite browser-like FedInvest session (cookies, ``_csrf``, Referer, spacing)."""

    min_interval_s: float = MIN_INTERVAL_S
    jar: CookieJar = field(default_factory=CookieJar)
    csrf: str | None = None
    _last: float = 0.0
    _opener: OpenerDirector | None = None

    def _open(self) -> OpenerDirector:
        if self._opener is None:
            tls = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            self._opener = build_opener(
                HTTPSHandler(context=tls), HTTPCookieProcessor(self.jar), _NoRedirect()
            )
        return self._opener

    def _request(self, url: str, data: dict[str, str] | None = None) -> tuple[int, str, bytes]:
        """One spaced request with retries on network errors and 5xx; returns code, location, body."""
        body = None if data is None else urlencode(data).encode()
        headers = {"User-Agent": USER_AGENT, "Accept": "text/html", "Referer": FORM_URL}
        if body is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        for attempt in range(MAX_RETRIES + 1):
            wait = self._last + self.min_interval_s - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            try:
                response: HTTPResponse = self._open().open(
                    Request(url, data=body, headers=headers), timeout=TIMEOUT_S
                )
                with response:
                    return response.status, response.headers.get("Location", ""), response.read()
            except HTTPError as exc:
                with exc:
                    if exc.code in {301, 302, 303}:
                        return exc.code, exc.headers.get("Location", ""), b""
                    if exc.code in {403, 429} or not 500 <= exc.code < 600:
                        return exc.code, "", exc.read()
                    reason = f"HTTP {exc.code}"
            except (URLError, TimeoutError, ConnectionError) as exc:
                reason = repr(exc)
            if attempt == MAX_RETRIES:
                msg = f"{url}: giving up after {MAX_RETRIES} retries ({reason})"
                raise ConnectionError(msg)
            delay = BACKOFF_S * 2**attempt
            log.warning("%s: %s, retry in %.0f s", url, reason, delay)
            time.sleep(delay)
        raise AssertionError  # unreachable

    def start(self) -> None:
        """GET the form, keeping the session cookie and the hidden ``_csrf`` token."""
        code, _, body = self._request(FORM_URL)
        if code != 200:
            msg = f"form GET answered HTTP {code}"
            raise RefusedError(msg)
        self._take_csrf(body)

    def _take_csrf(self, body: bytes) -> None:
        if match := _CSRF.search(body.decode("utf-8", "replace")):
            self.csrf = match.group(1)

    def _post_and_follow(self, day: date) -> tuple[int, bytes]:
        if self.csrf is None:
            self.start()
        assert self.csrf is not None
        form = {"priceDate": day.isoformat(), "_csrf": self.csrf, "submit": "Show Prices"}
        code, location, body = self._request(FORM_URL, form)
        if code in {403, 429}:
            return code, body
        if code != 302 or not location.endswith("/securityPriceDetail"):
            msg = f"{day}: POST answered HTTP {code} location {location!r}"
            raise RuntimeError(msg)
        code, _, body = self._request(DETAIL_URL)
        if code == 200:
            self._take_csrf(body)
        return code, body

    def fetch_day(self, day: date) -> bytes:
        """Return the raw ``securityPriceDetail`` page for ``day``.

        Raises:
            RefusedError: HTTP 429, or 403 again after one session renewal.
        """
        code, body = self._post_and_follow(day)
        if code == 403:
            log.warning("%s: HTTP 403, renewing the session once after 60 s", day)
            time.sleep(60)
            self.jar.clear()
            self.csrf = None
            code, body = self._post_and_follow(day)
        if code in {403, 429}:
            msg = f"{day}: HTTP {code}; the site is refusing, stopping"
            raise RefusedError(msg)
        if code != 200:
            msg = f"{day}: detail GET answered HTTP {code}"
            raise RuntimeError(msg)
        return body


def weekdays(start: date, end: date) -> Iterator[date]:
    """Monday to Friday dates in ``[start, end]``, ascending."""
    day = start
    while day <= end:
        if day.weekday() < 5:
            yield day
        day += timedelta(days=1)


def raw_path(raw_dir: Path, day: date, stamp: str | None = None) -> Path:
    """Path of the gzipped raw page of ``day``; a refetch adds its UTC ``stamp``."""
    name = day.isoformat() if stamp is None else f"{day.isoformat()}__{stamp}"
    return raw_dir / "html" / f"{day.year}" / f"{name}.html.gz"


def done_dates(manifest: Path) -> set[date]:
    """Dates whose latest manifest record is final.

    A page with prices but an all-empty END OF DAY column (fetched before the valuation was
    filled in) is not final, so the next run fetches it again.
    """
    if not manifest.is_file():
        return set()
    latest: dict[date, dict[str, object]] = {}
    with manifest.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                record = json.loads(line)
                latest[date.fromisoformat(record["date"])] = record
    return {
        day
        for day, record in latest.items()
        if not (record["status"] == "prices" and record.get("eod_rows", 1) == 0)
    }


def save_day(raw_dir: Path, day: date, body: bytes) -> dict[str, object]:
    """Validate, store and describe one fetched page; returns its manifest record.

    Raw files are never overwritten: a refetch is stored beside the first copy.

    Raises:
        RuntimeError: The page has a price table for a different date than requested.
    """
    text = body.decode("utf-8", "replace")
    rows = fedinvest_rows(text)
    page_date = fedinvest_page_date(text)
    if rows and page_date != day:
        msg = f"{day}: page shows prices for {page_date}"
        raise RuntimeError(msg)
    fetched_at = datetime.now(UTC)
    path = raw_path(raw_dir, day)
    if path.exists():
        path = raw_path(raw_dir, day, fetched_at.strftime("%Y%m%dT%H%M%SZ"))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(body, mtime=0))
    tmp.replace(path)
    return {
        "date": day.isoformat(),
        "status": "prices" if rows else "no_prices",
        "rows": len(rows),
        "eod_rows": sum(row[7] not in {"", "0.000000"} for row in rows),
        "page_date": page_date.isoformat() if page_date else None,
        "bytes": len(body),
        "sha256": hashlib.sha256(body).hexdigest(),
        "path": str(path.relative_to(raw_dir)),
        "fetched_at_utc": fetched_at.isoformat(timespec="seconds"),
    }


def fetch(days: list[date], raw_dir: Path, *, refetch: bool = False) -> int:
    """Fetch every date not final in the manifest (all ``days`` with ``refetch``).

    Returns:
        A process exit code: 0 done, 2 another run holds the lock, 3 the site refused.
    """
    manifest = raw_dir / "manifest.jsonl"
    raw_dir.mkdir(parents=True, exist_ok=True)
    with (raw_dir / ".fetch.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log.error("another fetch_fedinvest run holds %s", lock.name)
            return 2
        done = set() if refetch else done_dates(manifest)
        todo = [d for d in days if d not in done]
        log.info("%d dates requested, %d to fetch", len(days), len(todo))
        return _fetch_locked(todo, raw_dir, manifest)


def _fetch_locked(todo: list[date], raw_dir: Path, manifest: Path) -> int:
    session = FedInvestSession()
    n_prices = 0
    for i, day in enumerate(todo, 1):
        try:
            body = session.fetch_day(day)
        except RefusedError:
            log.exception("stopping: refused")
            return 3
        record = save_day(raw_dir, day, body)
        with manifest.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record) + "\n")
        n_prices += record["status"] == "prices"
        if i % 25 == 0 or i == len(todo) or record["status"] != "prices":
            log.info(
                "%d/%d %s %s rows=%s (days with prices so far %d)",
                i,
                len(todo),
                day,
                record["status"],
                record["rows"],
                n_prices,
            )
    return 0


def import_pages(src_dir: Path, raw_dir: Path) -> dict[str, int]:
    """File browser-saved FedInvest pages from ``src_dir`` into the raw tree and manifest.

    Each ``*.htm``/``*.html`` file is dated by its "Prices For:" heading. Files without a heading
    or a price table, and dates whose identical page is already stored, are skipped.

    Returns:
        Counts: ``imported``, ``skipped_no_date``, ``skipped_duplicate``.
    """
    manifest = raw_dir / "manifest.jsonl"
    raw_dir.mkdir(parents=True, exist_ok=True)
    known: set[str] = set()
    if manifest.exists():
        for line in manifest.read_text(encoding="utf-8").splitlines():
            if line.strip():
                known.add(str(json.loads(line).get("sha256")))
    counts = {"imported": 0, "skipped_no_date": 0, "skipped_duplicate": 0}
    files = sorted(p for p in src_dir.iterdir() if p.suffix.lower() in {".htm", ".html"})
    for path in files:
        body = path.read_bytes()
        text = body.decode("utf-8", "replace")
        day = fedinvest_page_date(text)
        if day is None or not fedinvest_rows(text):
            log.warning("%s: no 'Prices For' heading or no price table; skipped", path.name)
            counts["skipped_no_date"] += 1
            continue
        if hashlib.sha256(body).hexdigest() in known:
            counts["skipped_duplicate"] += 1
            continue
        record = save_day(raw_dir, day, body) | {"source": "manual"}
        with manifest.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record) + "\n")
        known.add(str(record["sha256"]))
        counts["imported"] += 1
    return counts


# --- data-report checks (``--checks``): printed as Markdown -----------------------------------

CHECK_TERMS: Final = ((2, "ZT"), (5, "ZF"), (10, "ZN"), (30, "ZB"))
GSW_TERMS: Final = (2, 3, 5, 7, 10, 20, 30)
PERIODS: Final = ((2008, 2012), (2013, 2017), (2018, 2022), (2023, 2026))


def _md(frame: pd.DataFrame, floatfmt: str = ".3f") -> str:
    return frame.to_markdown(floatfmt=floatfmt)


def _coverage(table: pd.DataFrame, manifest: pd.DataFrame) -> None:
    days = manifest.loc[manifest["status"].eq("prices"), "date"]
    empty = manifest.loc[manifest["status"].eq("no_prices"), "date"]
    first = days.min()
    holidays = USFederalHolidayCalendar().holidays(first, days.max())
    odd = empty.loc[empty.ge(first) & ~empty.isin(holidays)]
    print("## Coverage\n")
    print(f"- first date with prices: {first.date()}, last: {days.max().date()}")
    print(f"- weekdays with prices: {len(days)}; weekdays without: {empty.ge(first).sum()}")
    print(f"- weekdays without prices that are not federal holidays: {len(odd)}")
    print(f"  {', '.join(str(d.date()) for d in odd)}\n")
    per_day = table.groupby("date").size()
    years = pd.DatetimeIndex(per_day.index).year
    by_year = per_day.groupby(years).agg(["count", "mean", "min", "max"])
    by_year.columns = ["days", "rows_mean", "rows_min", "rows_max"]
    types = table.assign(year=table["date"].dt.year).pivot_table(
        index="year", columns="security_type", values="cusip", aggfunc="size", fill_value=0
    )
    types = types.div(by_year["days"], axis=0).round(0)
    print(_md(by_year.join(types), ".0f") + "\n")
    missing = table[["buy_px", "sell_px", "eod_px"]].isna().groupby(table["security_type"]).mean()
    print("Share of rows without a price (source zero), by type:\n")
    print(_md(missing) + "\n")
    untyped = table["security_type"].isna() | table["security_type"].eq("None")
    print(f"- rows with no type (blank SECURITY TYPE, note/TIPS prefix): {int(untyped.sum())}")
    dupes = int(table.duplicated(["date", "cusip"]).sum())
    print(f"- duplicate (date, cusip) rows: {dupes}")
    spread = 32 * (table["buy_px"] - table["sell_px"])
    print(
        f"- BUY minus SELL in 32nds: median {spread.median():.3f}, "
        f"share negative {(spread < 0).mean():.4f}, share zero {(spread == 0).mean():.3f}\n"
    )


def _outliers(table: pd.DataFrame) -> None:
    print("## Yield outliers (more than 25 bp from both neighbours)\n")
    long_enough = table["maturity"] - table["date"] > pd.Timedelta(days=30)
    rows = []
    for column in ("buy_yield_pct", "sell_yield_pct", "eod_yield_pct"):
        flagged = yield_outliers(table.loc[long_enough], column)
        counts = flagged.groupby("security_type").size().rename(column)
        rows.append(counts)
        top = flagged.assign(size=flagged[["jump_prev_bp", "jump_next_bp"]].abs().min(axis=1))
        print(f"{column}: {len(flagged)} rows; largest:\n")
        print(_md(top.nlargest(5, "size").drop(columns="size"), ".2f") + "\n")
    print(_md(pd.concat(rows, axis=1).fillna(0), ".0f") + "\n")


def _otr(table: pd.DataFrame, auction_table: pd.DataFrame, term: float) -> pd.DataFrame:
    panel = on_the_run_panel(table["date"].unique(), term, auction_table=auction_table)
    return panel.merge(table, on=["date", "cusip"], how="left")


def _gsw(table: pd.DataFrame, auction_table: pd.DataFrame) -> None:
    curve = load_gsw_curve().assign(date=lambda f: f["date"].dt.tz_localize(None))
    print("## On-the-run yields minus GSW par yields (bp)\n")
    print("GSW par yield interpolated at the issue's remaining maturity, same date.\n")
    for column in ("buy_yield_pct", "eod_yield_pct"):
        rows = []
        for term in GSW_TERMS:
            data = _otr(table, auction_table, term).merge(curve, on="date", how="inner")
            remaining = (data["maturity"] - data["date"]).dt.days / 365.25
            diff = 100 * (data[column] - gsw_par_yield_at(data, remaining))
            frame = pd.DataFrame({"year": data["date"].dt.year, "diff": diff}).dropna()
            stats = frame.groupby("year")["diff"].agg(["mean", "std"])
            text = [f"{m:.1f} ({s:.1f})" for m, s in zip(stats["mean"], stats["std"], strict=True)]
            rows.append(pd.Series(text, index=stats.index))
        out = pd.concat(rows, axis=1, keys=[f"{t}y" for t in GSW_TERMS])
        print(f"{column}: mean (sd) by year\n")
        print(out.to_markdown() + "\n")


def _against_auctions(table: pd.DataFrame, auction_table: pd.DataFrame) -> None:
    print("## Yield arithmetic and listing checks against auctions\n")
    fixed = auction_table.loc[
        auction_table["security_type"].isin(["note", "bond"])
        & auction_table["high_yield_pct"].notna()
    ]
    on_day = fixed.merge(
        table, left_on=["cusip", "auction_date"], right_on=["cusip", "date"], how="inner"
    )
    diff = 100 * (on_day["buy_yield_pct"] - on_day["high_yield_pct"])
    stats = diff.groupby(on_day["auction_date"].dt.year).describe()[["count", "mean", "std"]]
    print("BUY yield (11:30 survey) on the auction day minus the auction high yield (13:00),")
    print("reopenings and new issues already listed that day, bp:\n")
    print(_md(stats, ".2f") + "\n")
    first_seen = table.groupby("cusip")["date"].min()
    new = fixed.loc[~fixed["reopening"]].drop_duplicates("cusip").set_index("cusip")
    new = new.loc[new.index.isin(first_seen.index) & new["issue_date"].gt(table["date"].min())]
    lag = pd.Series(
        np.busday_count(
            new["issue_date"].to_numpy().astype("datetime64[D]"),
            first_seen.reindex(new.index).to_numpy().astype("datetime64[D]"),
        ),
        index=new.index,
    )
    print("First FedInvest date minus issue date for new notes and bonds (business days):\n")
    print(_md(lag.describe().to_frame("lag_bdays").T, ".2f") + "\n")


def _timing(table: pd.DataFrame, auction_table: pd.DataFrame) -> None:
    print("## Clock time each price reflects (futures match)\n")
    con = store.connect()
    anchors = ["11:30", "13:00", "15:00", "15:30", "16:00", "17:00"]
    rows = []
    for term, root in CHECK_TERMS:
        cash = _otr(table, auction_table, term)
        futures = utc_frame(
            con.execute(
                "SELECT ts, instrument_id, close FROM rates_1m WHERE root = ? ORDER BY ts", [root]
            ).df()
        )
        for lo, hi in PERIODS:
            part = cash.loc[cash["date"].dt.year.between(lo, hi)]
            for column in ("buy", "sell", "eod"):
                prices_ = part.rename(columns={f"{column}_yield_pct": "yield_pct"})
                profile = snapshot_time_profile(prices_[["date", "cusip", "yield_pct"]], futures)
                if profile.empty:
                    continue
                best = profile.iloc[int(profile["r2"].to_numpy().argmax())]
                at = profile.set_index("time_et")["r2"].reindex(anchors)
                rows.append(
                    {
                        "term": f"{term}y/{root}",
                        "years": f"{lo}-{hi}",
                        "price": column,
                        "days": int(best["n_days"]),
                        "best_time_et": best["time_et"],
                        "best_r2": best["r2"],
                        **{f"r2@{a}": at[a] for a in anchors},
                    }
                )
    print(_md(pd.DataFrame(rows).set_index(["term", "years", "price"])) + "\n")


def run_checks() -> int:
    """Print the data-report checks as Markdown."""
    table = prices(with_yields=True)
    manifest = read_manifest()
    auction_table = auctions()
    _coverage(table, manifest)
    _outliers(table)
    _gsw(table, auction_table)
    _against_auctions(table, auction_table)
    _timing(table, auction_table)
    return 0


def main() -> int:
    """Parse arguments and fetch or build."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--start", type=date.fromisoformat, default=FIRST_PROBE)
    parser.add_argument("--end", type=date.fromisoformat, default=datetime.now(UTC).date())
    parser.add_argument("--dates", nargs="*", type=date.fromisoformat, default=None)
    parser.add_argument("--oldest-first", action="store_true")
    parser.add_argument("--refetch", action="store_true", help="fetch even final dates again")
    parser.add_argument("--build", action="store_true", help="parse raw pages into Parquet")
    parser.add_argument("--checks", action="store_true", help="print the data-report checks")
    parser.add_argument(
        "--import", dest="import_dir", type=Path, default=None, help="file hand-saved pages"
    )
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stderr
    )
    raw_dir = FEDINVEST_RAW_DIR
    log.info("data dir %s", DATA_DIR)
    if args.checks:
        return run_checks()
    if args.import_dir is not None:
        counts = import_pages(args.import_dir, raw_dir)
        log.info("imported %s", counts)
        log.info("built %s", build_fedinvest_table(raw_dir))
        return 0
    if args.build:
        summary = build_fedinvest_table(raw_dir)
        log.info("built %s", summary)
        return 0
    days = args.dates or list(weekdays(args.start, args.end))
    if not args.oldest_first:
        days = sorted(days, reverse=True)
    return fetch(days, raw_dir, refetch=args.refetch)


if __name__ == "__main__":
    raise SystemExit(main())
