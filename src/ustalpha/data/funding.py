"""Funding, specialness and real-yield tables built from free public sources.

Sources and release timing are documented in ``research/data_reports/``:
``nyfed_seclending.md`` (SOMA securities lending by CUSIP), ``repo_rates.md`` (NY Fed reference
rates and the OFR Short-term Funding Monitor), ``primary_dealer.md`` (NY Fed primary dealer
statistics) and ``tips_fred.md`` (FRED TIPS yields and breakevens).

The module has three parts. Pure parsers turn one raw response into a tidy frame with an
``available_at`` column (UTC, the first time the value was public). Small I/O helpers
(``PoliteClient``, ``write_table``, ``append_manifest``) are used by the ``scripts/fetch_*.py``
builders. Readers load the clean Parquet tables under ``ustalpha.config.DATA_DIR``. Nothing is
read or fetched at import.

Causal use: at a decision time ``t`` (UTC), keep rows with ``available_at <= t``.
"""

import csv
import gzip
import hashlib
import io
import json
import logging
import shutil
import ssl
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from time import monotonic, sleep
from typing import Any, Final
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

import pandas as pd
import truststore
from pandas.tseries.holiday import USFederalHolidayCalendar
from pandas.tseries.offsets import CustomBusinessDay

from ustalpha.config import DATA_DIR

LOG = logging.getLogger(__name__)
NEW_YORK: Final = ZoneInfo("America/New_York")
USER_AGENT: Final = "ustalpha-research-data-builder/1.0 (public data; polite batch client)"
RAW_DIR: Final = DATA_DIR / "raw"
FUNDING_DIR: Final = DATA_DIR / "funding"
MACRO_DIR: Final = DATA_DIR / "macro"

# Federal government business days: federal holidays, with Saturday holidays observed on Friday
# and Sunday holidays on Monday, plus national days of mourning. Federal Reserve Banks open on
# some of these days (Saturday-holiday Fridays, 2004-06-11, 2007-01-02, 2018-12-05: EFFR exists),
# so this calendar has at least as many closures as any source here and release rules built on it
# err late, never early. Reference rates use each series' own next observation instead.
EXTRA_CLOSURES: Final = (date(2004, 6, 11), date(2007, 1, 2), date(2018, 12, 5), date(2025, 1, 9))
FEDERAL_BUSINESS_DAY: Final = CustomBusinessDay(
    calendar=USFederalHolidayCalendar(), holidays=list(EXTRA_CLOSURES)
)

# NY Fed securities lending: results follow the operation's close (12:15 New York in most years;
# the per-operation ``closeTime`` field is used). Publication allowance after the close.
SECLENDING_PUBLICATION_LAG: Final = timedelta(minutes=5)
# Overnight extensions are posted the next business morning (``lastUpdated`` ~06:00 New York).
SECLENDING_EXTENSION_TIME: Final = time(6, 0)
# ``lastUpdated`` later than this after the rule time is a backfill (e.g. 2006 for 1999 rows).
_BACKFILL_GAP: Final = timedelta(days=3)

# NY Fed reference rates, published the next business day (New York time).
# https://www.newyorkfed.org/markets/reference-rates/additional-information-about-reference-rates
RATE_PUBLICATION_TIME: Final = {
    "SOFR": time(8, 0),
    "BGCR": time(8, 0),
    "TGCR": time(8, 0),
    "SOFRAI": time(8, 0),
    "EFFR": time(9, 0),
    "OBFR": time(9, 0),
}
# Rate types whose effective date is the publication date (checked 2026-12-06: on a Sunday the
# latest SOFRAI row is dated Friday while the latest SOFR row is dated Thursday).
RATES_DATED_BY_PUBLICATION: Final = frozenset({"SOFRAI"})
# A published rate can be revised the same day at about 14:30 New York (change > 1 bp).
RATE_REVISION_TIME: Final = time(14, 30)

# Primary dealer statistics: updated Thursdays ~16:15 New York with the previous week's data.
# https://www.newyorkfed.org/markets/counterparties/primary-dealers-statistics
PD_RELEASE_TIME: Final = time(16, 15)
PD_MIN_LAG_DAYS: Final = 8

# OFR Short-term Funding Monitor repo: preliminary at 15:00 New York, centrally cleared (DVP,
# GCF) with a one-day lag, tri-party with a two-day lag; final series quarterly, covering the
# previous quarter. https://www.financialresearch.gov/short-term-funding-monitor/datasets/repo/
OFR_RELEASE_TIME: Final = time(15, 0)
OFR_FINAL_LAG_QUARTERS: Final = 3
OFR_LAG_BUSINESS_DAYS: Final = {"DVP": 1, "GCF": 1, "TRI": 2, "TRIV1": 2}

# H.15 is posted Monday-Friday at 16:15 (New York) with the previous business day's values.
# https://www.federalreserve.gov/releases/h15/ (checked 2026-12-06)
H15_RELEASE_TIME: Final = time(16, 15)
FRED_TIPS_SERIES: Final = (
    "DFII5",
    "DFII7",
    "DFII10",
    "DFII20",
    "DFII30",
    "T5YIE",
    "T10YIE",
    "T5YIFR",
)


class SourceRefusedError(RuntimeError):
    """A source refused a request (HTTP 4xx other than 408/429, or retries exhausted)."""


# ---------------------------------------------------------------------------------------------
# Time helpers


def ny_to_utc(days: pd.Series, clock: time) -> pd.Series:
    """Combine calendar dates with a New York wall-clock time and convert to UTC.

    Args:
        days: Dates (naive or UTC-midnight timestamps); only the calendar date is used.
        clock: New York local time.

    Returns:
        tz-aware UTC timestamps, index-aligned with ``days``.
    """
    naive = pd.to_datetime(days).dt.tz_localize(None).dt.normalize()
    offset = pd.Timedelta(hours=clock.hour, minutes=clock.minute, seconds=clock.second)
    return (naive + offset).dt.tz_localize(NEW_YORK).dt.tz_convert("UTC")


def business_days_after(days: pd.Series, n: int) -> pd.Series:
    """The ``n``-th federal business day after each date (naive midnight).

    Args:
        days: Dates (naive or UTC midnight).
        n: Business days to add, at least 1.

    Returns:
        Naive midnight timestamps on ``FEDERAL_BUSINESS_DAY`` (federal holidays as observed
        and ``EXTRA_CLOSURES`` skipped).
    """
    if n < 1:
        msg = "n must be at least 1"
        raise ValueError(msg)
    naive = pd.to_datetime(days).dt.tz_localize(None).dt.normalize()
    return _roll_unique(naive, n)


def _roll_unique(naive: pd.Series, n: int) -> pd.Series:
    """``naive + n * FEDERAL_BUSINESS_DAY``, once per distinct date (the offset is slow)."""
    unique = pd.DatetimeIndex(naive.dropna().unique()).as_unit("ns")
    shifted = pd.Series(
        pd.DatetimeIndex([day + n * FEDERAL_BUSINESS_DAY for day in unique]).as_unit("ns"),
        index=unique,
    )
    looked_up = shifted.reindex(pd.DatetimeIndex(naive).as_unit("ns"))
    return pd.Series(looked_up.to_numpy(dtype="datetime64[ns]"), index=naive.index)


_MISSING_TOKENS: Final = frozenset({"", "NA", "N/A", "n.a."})


def _to_float(values: pd.Series) -> pd.Series:
    """Numbers to float64; missing tokens ("NA", "N/A", '"N/A"', "") to NaN; other text raises."""
    cleaned = values.map(
        lambda v: None if isinstance(v, str) and v.strip().strip('"') in _MISSING_TOKENS else v
    )
    return pd.to_numeric(cleaned).astype("float64")


def _utc_midnight(values: Iterable[str] | pd.Series) -> pd.Series:
    return pd.Series(pd.to_datetime(list(values), format="%Y-%m-%d", utc=True))


# ---------------------------------------------------------------------------------------------
# HTTP and storage helpers (used by the fetch scripts)


@dataclass(slots=True, kw_only=True)
class PoliteClient:
    """One-request-at-a-time HTTP GET client with spacing, retries and backoff.

    Attributes:
        min_interval_s: Minimum seconds between the starts of two requests.
        retries: Retries after a timeout, connection error, HTTP 408, 429 or 5xx.
        backoff_s: First backoff in seconds, doubled on every retry.
        timeout_s: Socket timeout in seconds.
        user_agent: Descriptive client name without personal details.
    """

    min_interval_s: float = 1.0
    retries: int = 4
    backoff_s: float = 5.0
    timeout_s: float = 180.0
    user_agent: str = USER_AGENT
    _last_start: float = field(default=-1e9, init=False)
    _context: ssl.SSLContext = field(
        default_factory=lambda: truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT), init=False
    )

    def get(self, url: str, *, headers: Mapping[str, str] | None = None) -> bytes:
        """GET ``url`` and return the (gzip-decoded) body.

        Raises:
            SourceRefusedError: The source refused the request or retries ran out.
        """
        request_headers = {"User-Agent": self.user_agent, "Accept-Encoding": "gzip"}
        request_headers.update(headers or {})
        for attempt in range(self.retries + 1):
            wait = self.min_interval_s - (monotonic() - self._last_start)
            if wait > 0:
                sleep(wait)
            self._last_start = monotonic()
            try:
                with urlopen(
                    Request(url, headers=request_headers),
                    timeout=self.timeout_s,
                    context=self._context,
                ) as response:
                    body: bytes = response.read()
                    if response.headers.get("Content-Encoding", "").lower() == "gzip":
                        body = gzip.decompress(body)
                    return body
            except HTTPError as exc:
                exc.close()
                if exc.code not in {408, 429} and exc.code < 500:
                    msg = f"HTTP {exc.code} from {url}"
                    raise SourceRefusedError(msg) from exc
                reason = f"HTTP {exc.code}"
            except (URLError, TimeoutError, ConnectionError) as exc:
                reason = repr(exc)
            if attempt == self.retries:
                msg = f"giving up on {url} after {attempt + 1} attempts ({reason})"
                raise SourceRefusedError(msg)
            delay = self.backoff_s * 2**attempt
            LOG.warning("retry %s in %.0fs: %s", url, delay, reason)
            sleep(delay)
        msg = f"unreachable: {url}"
        raise AssertionError(msg)


def save_raw(path: Path, payload: bytes, *, url: str) -> None:
    """Write raw vendor bytes (gzip-compressed when ``path`` ends in .gz) and log the download.

    The bytes are stored exactly as delivered (gzip is lossless). A line with the URL, UTC
    download time, byte count and SHA-256 of the delivered bytes is appended to
    ``manifest.jsonl`` in the source's raw directory (the parent of ``path`` or its parent).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    data = gzip.compress(payload, mtime=0) if path.suffix == ".gz" else payload
    tmp = path.with_name(path.name + ".part")
    tmp.write_bytes(data)
    tmp.replace(path)
    append_manifest(
        path.parent,
        {
            "url": url,
            "path": path.name,
            "downloaded_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        },
    )


def append_manifest(directory: Path, record: Mapping[str, Any]) -> None:
    """Append one JSON line to ``directory/manifest.jsonl``."""
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "manifest.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(dict(record), sort_keys=True) + "\n")


def read_raw(path: Path) -> bytes:
    """Read a raw file written by ``save_raw`` (gunzip when it ends in .gz)."""
    data = path.read_bytes()
    return gzip.decompress(data) if path.suffix == ".gz" else data


def write_table(frame: pd.DataFrame, path: Path, *, by_year: str | None = None) -> None:
    """Write a clean table as zstd Parquet, replacing any previous build atomically.

    Args:
        frame: The table.
        path: Output directory (``by_year``) or ``.parquet`` file.
        by_year: Name of a datetime column; when given, write Hive ``year=`` partitions.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    staging = path.with_name(path.name + ".staging")
    if staging.exists():
        shutil.rmtree(staging) if staging.is_dir() else staging.unlink()
    if by_year is None:
        frame.to_parquet(staging, index=False, compression="zstd")
    else:
        staging.mkdir()
        years = pd.to_datetime(frame[by_year]).dt.year
        for year, part in frame.groupby(years.to_numpy(), sort=True):
            directory = staging / f"year={year}"
            directory.mkdir()
            part.to_parquet(directory / "part.parquet", index=False, compression="zstd")
    if path.exists():
        shutil.rmtree(path) if path.is_dir() else path.unlink()
    staging.rename(path)


def read_table(path: Path) -> pd.DataFrame:
    """Read a table written by ``write_table`` (drops the ``year`` partition key).

    Raises:
        FileNotFoundError: The table has not been built.
    """
    if not path.exists():
        msg = f"{path} not found; run the matching scripts/fetch_*.py builder first"
        raise FileNotFoundError(msg)
    frame = pd.read_parquet(path)
    return frame.drop(columns=["year"], errors="ignore")


# ---------------------------------------------------------------------------------------------
# NY Fed SOMA securities lending

_SECLENDING_DETAIL_FIELDS: Final = {
    "parAmtSubmitted": "par_submitted_usd",
    "parAmtAccepted": "par_accepted_usd",
    "parAmtExtended": "par_extended_usd",
    "weightedAverageRate": "wavg_rate_pct",
    "somaHoldings": "soma_holdings_usd",
    "theoAvailToBorrow": "theo_avail_to_borrow_usd",
    "actualAvailToBorrow": "actual_avail_to_borrow_usd",
    "outstandingLoans": "outstanding_loans_usd",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class SeclendingTables:
    """Parsed securities lending results.

    Attributes:
        operations: One row per operation (primary key ``operation_id``).
        details: One row per operation, CUSIP and line (primary key ``operation_id, cusip,
            detail_seq``; ``detail_seq`` is 0 except when an operation lists a CUSIP twice).
    """

    operations: pd.DataFrame
    details: pd.DataFrame


def seclending_available_at(operations: pd.DataFrame) -> pd.Series:
    """When each operation's results were first public (UTC).

    Lending operations: the operation date at its ``close_time_ny`` (12:15 when missing) plus
    ``SECLENDING_PUBLICATION_LAG``. Extensions: the next federal business day at
    ``SECLENDING_EXTENSION_TIME``. Either is moved later to ``last_updated_ny`` when that stamp
    falls within ``_BACKFILL_GAP`` (3 days) after the rule time (a late posting or revision);
    later stamps are archive backfills and are ignored.
    """
    days = pd.to_datetime(operations["operation_date"]).dt.tz_localize(None)
    close = operations["close_time_ny"].fillna("12:15")
    close_offset = pd.to_timedelta(close.str.slice(0, 5) + ":00")
    lending = (days + close_offset).dt.tz_localize(NEW_YORK).dt.tz_convert("UTC")
    lending += SECLENDING_PUBLICATION_LAG
    extension = ny_to_utc(business_days_after(days, 1), SECLENDING_EXTENSION_TIME)
    rule = lending.where(operations["operation_type"].ne("Extensions"), extension)
    stamp = operations["last_updated_ny"]
    recent = stamp.notna() & (stamp <= rule + _BACKFILL_GAP)
    return rule.where(~recent | (stamp <= rule), stamp)


def parse_seclending(payload: Mapping[str, Any]) -> SeclendingTables:
    """Parse one ``/api/seclending/all/results/details/search.json`` response.

    Args:
        payload: The decoded JSON (``{"seclending": {"operations": [...]}}``).

    Returns:
        Operations (dates as UTC midnight, par amounts in USD, ``close_time_ny`` text,
        ``last_updated_ny`` as UTC, ``available_at`` UTC) and details: ``wavg_rate_pct`` is the
        weighted average lending fee in percent (0.05 = 5 bp; NaN for extensions),
        ``wavg_fee_bp`` the same in bp, par, SOMA holdings and availability in USD.

    Raises:
        ValueError: The payload is malformed or an operation id repeats.
    """
    try:
        raw_ops = payload["seclending"]["operations"]
    except (KeyError, TypeError) as exc:
        msg = "not a seclending results payload"
        raise ValueError(msg) from exc
    op_rows: list[dict[str, Any]] = []
    detail_rows: list[dict[str, Any]] = []
    for op in raw_ops:
        op_id = str(op["operationId"]).strip()
        op_rows.append(
            {
                "operation_id": op_id,
                "operation_type": op.get("operationType"),
                "auction_status": op.get("auctionStatus"),
                "operation_date": op["operationDate"],
                "settlement_date": op.get("settlementDate"),
                "maturity_date": op.get("maturityDate"),
                "release_time_ny": op.get("releaseTime"),
                "close_time_ny": op.get("closeTime"),
                "last_updated_ny": op.get("lastUpdated"),
                "total_par_submitted_usd": op.get("totalParAmtSubmitted"),
                "total_par_accepted_usd": op.get("totalParAmtAccepted"),
                "total_par_extended_usd": op.get("totalParAmtExtended"),
                "note": op.get("note") or "",
            }
        )
        detail_rows.extend(
            {
                "operation_id": op_id,
                "operation_date": op["operationDate"],
                "operation_type": op.get("operationType"),
                "cusip": str(d["cusip"]).strip(),
                "security_description": d.get("securityDescription"),
                **{name: d.get(key) for key, name in _SECLENDING_DETAIL_FIELDS.items()},
            }
            for d in op.get("details", [])
        )
    ops = pd.DataFrame(
        op_rows,
        columns=[
            "operation_id",
            "operation_type",
            "auction_status",
            "operation_date",
            "settlement_date",
            "maturity_date",
            "release_time_ny",
            "close_time_ny",
            "last_updated_ny",
            "total_par_submitted_usd",
            "total_par_accepted_usd",
            "total_par_extended_usd",
            "note",
        ],
    )
    if ops["operation_id"].duplicated().any():
        msg = "seclending payload repeats an operation id"
        raise ValueError(msg)
    raw_dates = ops["operation_date"].copy()
    for col in ("operation_date", "settlement_date", "maturity_date"):
        ops[col] = _utc_midnight(ops[col].fillna(raw_dates))
    stamp = pd.to_datetime(ops["last_updated_ny"], format="%Y-%m-%d %H:%M:%S", errors="coerce")
    ops["last_updated_ny"] = stamp.dt.tz_localize(NEW_YORK).dt.tz_convert("UTC")
    for col in ("total_par_submitted_usd", "total_par_accepted_usd", "total_par_extended_usd"):
        ops[col] = _to_float(ops[col])
    ops["available_at"] = seclending_available_at(ops)

    details = pd.DataFrame(
        detail_rows,
        columns=[
            "operation_id",
            "operation_date",
            "operation_type",
            "cusip",
            "security_description",
            *_SECLENDING_DETAIL_FIELDS.values(),
        ],
    )
    # One operation in 1999-2026 (SL 052710 1) lists a CUSIP twice with different amounts and
    # rates; both lines are kept and numbered.
    details.insert(4, "detail_seq", details.groupby(["operation_id", "cusip"]).cumcount())
    details["operation_date"] = _utc_midnight(details["operation_date"])
    for col in _SECLENDING_DETAIL_FIELDS.values():
        details[col] = _to_float(details[col])
    details["wavg_fee_bp"] = details["wavg_rate_pct"] * 100.0
    details = details.merge(ops[["operation_id", "available_at"]], on="operation_id", how="left")
    return SeclendingTables(operations=ops, details=details)


# ---------------------------------------------------------------------------------------------
# NY Fed reference rates

_RATE_FIELDS: Final = {
    "percentRate": "rate_pct",
    "percentPercentile1": "p01_pct",
    "percentPercentile25": "p25_pct",
    "percentPercentile75": "p75_pct",
    "percentPercentile99": "p99_pct",
    "volumeInBillions": "volume_usd_bn",
    "targetRateFrom": "target_from_pct",
    "targetRateTo": "target_to_pct",
    "intraDayLow": "intraday_low_pct",
    "intraDayHigh": "intraday_high_pct",
    "stdDeviation": "std_dev_pct",
    "average30day": "avg30d_pct",
    "average90day": "avg90d_pct",
    "average180day": "avg180d_pct",
    "index": "sofr_index",
}


def rates_available_at(frame: pd.DataFrame) -> pd.Series:
    """Publication time (UTC) of each reference rate row.

    The rate for business day t is published on the next business day of its own series at
    ``RATE_PUBLICATION_TIME`` (08:00 SOFR, BGCR, TGCR; 09:00 EFFR, OBFR). The next business day is
    the series' next observation date, which follows each rate's own calendar (SOFR skips Good
    Friday and bond-market closures, EFFR follows the Federal Reserve); the latest row falls back
    to ``FEDERAL_BUSINESS_DAY``. SOFR averages and index rows (SOFRAI) are dated by their
    publication day (they compound SOFR through the previous business day), so they are public at
    08:00 on their own date. Rows flagged as revised are dated at the same-day revision time
    ``RATE_REVISION_TIME`` (14:30), because the API serves the revised value.

    Args:
        frame: Rows with ``date`` (UTC midnight), ``rate_type`` and ``revision_indicator``;
            each rate type must hold its full history so that the next observation is known.
    """
    own_day = pd.to_datetime(frame["date"]).dt.tz_localize(None).dt.normalize()
    next_obs = own_day.groupby(frame["rate_type"]).transform(
        lambda days: days.sort_values().shift(-1).reindex(days.index)
    )
    publish_day = next_obs.fillna(business_days_after(frame["date"], 1))
    same_day = frame["rate_type"].isin(RATES_DATED_BY_PUBLICATION)
    publish_day = publish_day.where(~same_day, own_day)
    out = pd.Series(pd.NaT, index=frame.index, dtype="datetime64[ns, UTC]")
    for rate_type, clock in RATE_PUBLICATION_TIME.items():
        mask = frame["rate_type"].eq(rate_type)
        out.loc[mask] = ny_to_utc(publish_day[mask], clock)
    revised = frame["revision_indicator"].fillna("").str.strip().ne("")
    out.loc[revised] = ny_to_utc(publish_day[revised], RATE_REVISION_TIME)
    if out.isna().any():
        unknown = sorted(set(frame.loc[out.isna(), "rate_type"]))
        msg = f"no publication time for rate types {unknown}"
        raise ValueError(msg)
    return out


def parse_reference_rates(payload: Mapping[str, Any]) -> pd.DataFrame:
    """Parse one ``/api/rates/all/search.json`` response into one row per date and rate type.

    Returns:
        ``date`` (UTC midnight, the business day the rate applies to), ``rate_type`` (SOFR, BGCR,
        TGCR, EFFR, OBFR, SOFRAI), rates and percentiles in percent, ``volume_usd_bn`` (USD bn),
        old-EFFR intraday fields, SOFR averages and index, ``revision_indicator`` and
        ``available_at`` (UTC).

    Raises:
        ValueError: The payload is malformed or a (date, rate type) repeats.
    """
    try:
        rows = payload["refRates"]
    except (KeyError, TypeError) as exc:
        msg = "not a reference rates payload"
        raise ValueError(msg) from exc
    frame = pd.DataFrame(
        [
            {
                "date": r["effectiveDate"],
                "rate_type": str(r["type"]).strip(),
                **{name: r.get(key) for key, name in _RATE_FIELDS.items()},
                "revision_indicator": (r.get("revisionIndicator") or "").strip(),
            }
            for r in rows
        ],
        columns=["date", "rate_type", *_RATE_FIELDS.values(), "revision_indicator"],
    )
    frame["date"] = _utc_midnight(frame["date"])
    for col in _RATE_FIELDS.values():
        frame[col] = _to_float(frame[col])
    if frame.duplicated(["date", "rate_type"]).any():
        msg = "reference rates payload repeats a (date, type)"
        raise ValueError(msg)
    frame["available_at"] = rates_available_at(frame)
    return frame.sort_values(["date", "rate_type"], ignore_index=True)


# ---------------------------------------------------------------------------------------------
# NY Fed primary dealer statistics


def pd_available_at(asof: pd.Series) -> pd.Series:
    """Release time (UTC) of primary dealer statistics for each as-of date.

    The weekly report is released on Thursday at 16:15 New York with the previous week's data
    (as-of Wednesday W -> Thursday W + 8 days). Rule used for every as-of date: the first
    Thursday at least ``PD_MIN_LAG_DAYS`` days after the as-of date, moved to the next Federal
    Reserve business day when that Thursday is a holiday. For non-Wednesday as-of dates (MBS
    settlement-class rows) this is an upper bound.
    """
    days = pd.to_datetime(asof).dt.tz_localize(None).dt.normalize()
    earliest = days + pd.Timedelta(days=PD_MIN_LAG_DAYS)
    thursday = earliest + pd.to_timedelta((3 - earliest.dt.day_of_week) % 7, unit="D")
    release = _roll_unique(thursday - pd.Timedelta(days=1), 1)
    return ny_to_utc(release, PD_RELEASE_TIME)


def parse_primary_dealer(
    csv_text: str,
    asof_breaks: Mapping[str, str],
    descriptions: Mapping[str, str] | None = None,
) -> pd.DataFrame:
    """Parse ``/api/pd/get/all/timeseries.csv`` into one row per as-of date and series.

    Args:
        csv_text: The CSV (columns "As Of Date", "Time Series", "Value (millions)").
        asof_breaks: As-of date (YYYY-MM-DD) -> series break id, from ``/api/pd/list/asof.json``.
        descriptions: Key id -> description, from ``/api/pd/list/timeseries.json`` (current
            series break only).

    Returns:
        ``asof_date`` (UTC midnight), ``keyid``, ``value_usd_mn`` (USD millions; NaN when
        withheld), ``value_flag`` ("" for a number, "*" withheld, "N/A" not available),
        ``series_break``, ``description`` and ``available_at`` (UTC). Primary key
        ``(asof_date, keyid)``. The same key id can change definition across series breaks.

    Raises:
        ValueError: Missing header, unknown as-of date, or duplicate keys.
    """
    reader = csv.reader(io.StringIO(csv_text))
    header = next(reader, None)
    expected = ["As Of Date", "Time Series", "Value (millions)"]
    if header is None or [h.strip() for h in header] != expected:
        msg = f"unexpected primary dealer CSV header {header!r}"
        raise ValueError(msg)
    rows = [r for r in reader if r]
    frame = pd.DataFrame(rows, columns=["asof", "keyid", "value"])
    frame["keyid"] = frame["keyid"].str.strip()
    raw_value = frame["value"].str.strip()
    numeric = pd.to_numeric(raw_value, errors="coerce")
    frame["value_flag"] = raw_value.where(numeric.isna(), "")
    frame["value_usd_mn"] = numeric.astype("float64")
    frame["series_break"] = frame["asof"].map(asof_breaks)
    if frame["series_break"].isna().any():
        missing = sorted(set(frame.loc[frame["series_break"].isna(), "asof"]))[:5]
        msg = f"as-of dates without a series break: {missing}"
        raise ValueError(msg)
    frame["description"] = frame["keyid"].map(descriptions or {})
    frame["asof_date"] = _utc_midnight(frame["asof"])
    if frame.duplicated(["asof_date", "keyid"]).any():
        msg = "primary dealer CSV repeats an (as-of date, key id)"
        raise ValueError(msg)
    frame["available_at"] = pd_available_at(frame["asof_date"])
    columns = ["asof_date", "keyid", "value_usd_mn", "value_flag", "series_break", "description"]
    return (
        frame.loc[:, [*columns, "available_at"]]
        .sort_values(["asof_date", "keyid"])
        .reset_index(drop=True)
    )


# ---------------------------------------------------------------------------------------------
# OFR Short-term Funding Monitor (repo)

_OFR_MEASURES: Final = {
    "AR": "average_rate",
    "OV": "outstanding_volume",
    "TV": "transaction_volume",
}


def split_ofr_mnemonic(mnemonic: str) -> tuple[str, str, str, str]:
    """Split ``REPO-<SERVICE>_<MEASURE>_<SEGMENT>-<P|F>`` into its parts.

    Returns:
        (service, measure, segment, vintage): e.g. ("GCF", "average_rate", "T", "preliminary").

    Raises:
        ValueError: The mnemonic does not follow the repo pattern.
    """
    try:
        prefix, body, vintage_code = mnemonic.split("-")
        service, measure, segment = body.split("_")
        vintage = {"P": "preliminary", "F": "final"}[vintage_code]
        measure_name = _OFR_MEASURES[measure]
    except (ValueError, KeyError) as exc:
        msg = f"unexpected OFR repo mnemonic {mnemonic!r}"
        raise ValueError(msg) from exc
    if prefix != "REPO":
        msg = f"unexpected OFR repo mnemonic {mnemonic!r}"
        raise ValueError(msg)
    return service, measure_name, segment, vintage


def ofr_available_at(frame: pd.DataFrame) -> pd.Series:
    """Release time (UTC) of OFR repo values.

    Preliminary: ``OFR_LAG_BUSINESS_DAYS`` federal business days after the date
    (1 for DVP and GCF, 2 for tri-party) at 15:00 New York. Final: the OFR states only that final
    series are updated quarterly with the previous quarter, so the value is dated at the start of
    the third quarter after its own (a conservative bound: on 2026-12-06 the final series ended
    2026-06-30, so Q3 finals were still unpublished 67 days after the quarter; e.g. 2024-02-15 ->
    2024-10-01 00:00 New York).
    """
    out = pd.Series(pd.NaT, index=frame.index, dtype="datetime64[ns, UTC]")
    prelim = frame["vintage"].eq("preliminary")
    for service, lag in OFR_LAG_BUSINESS_DAYS.items():
        mask = prelim & frame["service"].eq(service)
        out.loc[mask] = ny_to_utc(
            business_days_after(frame.loc[mask, "date"], lag), OFR_RELEASE_TIME
        )
    final = frame["vintage"].eq("final")
    quarters = pd.PeriodIndex(
        pd.to_datetime(frame.loc[final, "date"]).dt.tz_localize(None), freq="Q"
    )
    bound = pd.Series((quarters + OFR_FINAL_LAG_QUARTERS).start_time, index=frame.index[final])
    out.loc[final] = ny_to_utc(bound, time(0))
    if out.isna().any():
        unknown = sorted(set(frame.loc[out.isna(), "service"]))
        msg = f"no OFR release rule for services {unknown}"
        raise ValueError(msg)
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class OfrTables:
    """Parsed OFR repo dataset.

    Attributes:
        observations: One row per (date, mnemonic); primary key ``(date, mnemonic)``.
        metadata: One row per mnemonic.
    """

    observations: pd.DataFrame
    metadata: pd.DataFrame


def parse_ofr_dataset(payload: Mapping[str, Any]) -> OfrTables:
    """Parse one ``/v1/series/dataset?dataset=repo`` response.

    Returns:
        Values: ``date`` (UTC midnight), ``mnemonic``, ``service`` (DVP, GCF, TRI, TRIV1 = tri-party
        excluding Federal Reserve transactions), ``measure``, ``segment`` (collateral or term
        bucket), ``vintage`` (preliminary or final, kept apart), ``rate_pct`` for average rates,
        ``volume_usd`` for volumes, ``available_at`` (UTC). Missing observations (no trading or
        disclosure edits) are dropped. Metadata: name, description, unit, start date and last
        update per mnemonic.

    Raises:
        ValueError: The payload is malformed or a unit is unexpected.
    """
    try:
        series = payload["timeseries"]
    except (KeyError, TypeError) as exc:
        msg = "not an OFR dataset payload"
        raise ValueError(msg) from exc
    value_rows: list[tuple[str, str, float]] = []
    meta_rows: list[dict[str, Any]] = []
    for mnemonic, body in series.items():
        points = body["timeseries"]["aggregation"] or []
        value_rows.extend((d, mnemonic, v) for d, v in points if v is not None)
        meta = body.get("metadata") or {}
        description = meta.get("description") or {}
        unit = meta.get("unit") or {}
        schedule = meta.get("schedule") or {}
        meta_rows.append(
            {
                "mnemonic": mnemonic,
                "name": description.get("name"),
                "description": description.get("description"),
                "vintage_label": description.get("vintage"),
                "unit_type": unit.get("type"),
                "unit_name": unit.get("name"),
                "start_date": schedule.get("start_date"),
                "last_update": schedule.get("last_update"),
            }
        )
    values = pd.DataFrame(value_rows, columns=["date", "mnemonic", "value"])
    parts = pd.DataFrame(
        [split_ofr_mnemonic(m) for m in values["mnemonic"]],
        columns=["service", "measure", "segment", "vintage"],
        index=values.index,
    )
    values = pd.concat([values, parts], axis=1)
    values["date"] = _utc_midnight(values["date"])
    number = pd.to_numeric(values["value"]).astype("float64")
    is_rate = values["measure"].eq("average_rate")
    values["rate_pct"] = number.where(is_rate)
    values["volume_usd"] = number.where(~is_rate)
    metadata = pd.DataFrame(
        meta_rows,
        columns=[
            "mnemonic",
            "name",
            "description",
            "vintage_label",
            "unit_type",
            "unit_name",
            "start_date",
            "last_update",
        ],
    )
    units = dict(zip(metadata["mnemonic"], metadata["unit_name"], strict=True))
    bad = {
        m
        for m, rate in zip(values["mnemonic"], is_rate, strict=True)
        if units.get(m) not in ({"Percent"} if rate else {"USD"})
    }
    if bad:
        msg = f"unexpected OFR units for {sorted(bad)[:5]}"
        raise ValueError(msg)
    if values.duplicated(["date", "mnemonic"]).any():
        msg = "OFR payload repeats a (date, mnemonic)"
        raise ValueError(msg)
    values["available_at"] = ofr_available_at(values)
    columns = ["date", "mnemonic", "service", "measure", "segment", "vintage", "rate_pct"]
    values = values.loc[:, [*columns, "volume_usd", "available_at"]]
    return OfrTables(
        observations=values.sort_values(["date", "mnemonic"], ignore_index=True), metadata=metadata
    )


# ---------------------------------------------------------------------------------------------
# FRED TIPS yields and breakevens


def parse_fred_csv(text: str, series_id: str) -> pd.DataFrame:
    """Parse a ``fredgraph.csv?id=<series>`` download.

    Returns:
        ``date`` (UTC midnight) and ``value`` (float) for dates with a value ("." and blanks
        dropped).

    Raises:
        ValueError: The header does not name ``series_id`` or dates repeat.
    """
    reader = csv.reader(io.StringIO(text))
    header = next(reader, None)
    if header is None or len(header) != 2 or header[1].strip() != series_id:
        msg = f"unexpected FRED header {header!r} for {series_id}"
        raise ValueError(msg)
    rows = [(d, v) for d, v in reader if v.strip() not in {"", "."}]
    frame = pd.DataFrame(rows, columns=["date", "value"])
    frame["date"] = _utc_midnight(frame["date"])
    frame["value"] = pd.to_numeric(frame["value"]).astype("float64")
    if frame["date"].duplicated().any():
        msg = f"FRED {series_id} repeats a date"
        raise ValueError(msg)
    return frame


def build_tips_table(series: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """Combine FRED TIPS series into one wide daily table.

    Args:
        series: FRED id -> frame from ``parse_fred_csv``.

    Returns:
        ``date`` (UTC midnight), one ``<id lower>_pct`` column per series (percent) and
        ``available_at``: the next federal business day at 16:15 New York, when the H.15
        carrying that date's TIPS yields is posted. T5YIE, T10YIE and T5YIFR are computed by the St.
        Louis Fed from the same H.15 inputs.
    """
    wide = pd.concat(
        [
            frame.set_index("date")["value"].rename(f"{sid.lower()}_pct")
            for sid, frame in series.items()
        ],
        axis=1,
    ).sort_index()
    wide.index.name = "date"
    out = wide.reset_index()
    out["available_at"] = ny_to_utc(business_days_after(out["date"], 1), H15_RELEASE_TIME)
    return out


def forward_5y5y_pct(t5yie_pct: pd.Series, t10yie_pct: pd.Series) -> pd.Series:
    """FRED's T5YIFR formula from the 5- and 10-year breakevens (percent).

    ``((1 + b10/100)^10 / (1 + b5/100)^5)^(1/5) - 1``, times 100.
    """
    ratio = (1 + t10yie_pct / 100) ** 10 / (1 + t5yie_pct / 100) ** 5
    return ((ratio**0.2 - 1) * 100).rename("t5yifr_pct")


# ---------------------------------------------------------------------------------------------
# Readers

SECLENDING_DIR: Final = FUNDING_DIR / "nyfed_seclending"
RATES_DIR: Final = FUNDING_DIR / "nyfed_rates"
PD_PATH: Final = FUNDING_DIR / "nyfed_primary_dealer.parquet"
OFR_DIR: Final = FUNDING_DIR / "ofr_repo"
OFR_META_PATH: Final = FUNDING_DIR / "ofr_repo_metadata.parquet"
TIPS_DIR: Final = MACRO_DIR / "tips_fred"


def _between(
    frame: pd.DataFrame, column: str, start: date | None, end: date | None
) -> pd.DataFrame:
    keep = pd.Series(data=True, index=frame.index)
    if start is not None:
        keep &= frame[column] >= pd.Timestamp(start, tz="UTC")
    if end is not None:
        keep &= frame[column] <= pd.Timestamp(end, tz="UTC")
    return frame.loc[keep].reset_index(drop=True)


def seclending_details(
    start: date | None = None,
    end: date | None = None,
    *,
    lending_only: bool = True,
    root: Path = SECLENDING_DIR,
) -> pd.DataFrame:
    """SOMA securities lending results by operation and CUSIP.

    Args:
        start: First operation date (inclusive).
        end: Last operation date (inclusive).
        lending_only: Drop overnight extension rows (no fee).
        root: Table directory.

    Returns:
        One row per (operation_id, cusip, detail_seq): ``wavg_fee_bp`` (weighted average
        lending fee, bp), par and SOMA holdings in USD, ``available_at`` (UTC; 12:15 New
        York close plus 5 minutes on the operation date for most rows).
    """
    frame = _between(read_table(root / "details"), "operation_date", start, end)
    if lending_only:
        frame = frame.loc[frame["operation_type"].eq("Securities Lending")]
    return frame.sort_values(["operation_date", "operation_id", "cusip"], ignore_index=True)


def seclending_operations(root: Path = SECLENDING_DIR) -> pd.DataFrame:
    """One row per securities lending or extension operation (totals in USD)."""
    return read_table(root / "operations").sort_values(
        ["operation_date", "operation_id"], ignore_index=True
    )


def reference_rates(
    rate_types: Sequence[str] | None = None,
    start: date | None = None,
    end: date | None = None,
    *,
    root: Path = RATES_DIR,
) -> pd.DataFrame:
    """NY Fed reference rates (SOFR, BGCR, TGCR, EFFR, OBFR, SOFRAI), long format.

    Returns:
        One row per (date, rate_type), percent and USD bn columns and ``available_at`` (UTC).
    """
    frame = _between(read_table(root), "date", start, end)
    if rate_types is not None:
        frame = frame.loc[frame["rate_type"].isin(list(rate_types))]
    return frame.sort_values(["date", "rate_type"], ignore_index=True)


def primary_dealer(keyids: Sequence[str] | None = None, *, path: Path = PD_PATH) -> pd.DataFrame:
    """NY Fed primary dealer statistics, one row per (asof_date, keyid), USD millions."""
    frame = read_table(path)
    if keyids is not None:
        frame = frame.loc[frame["keyid"].isin(list(keyids))]
    return frame.sort_values(["asof_date", "keyid"], ignore_index=True)


def ofr_repo(
    vintage: str = "preliminary",
    *,
    start: date | None = None,
    end: date | None = None,
    root: Path = OFR_DIR,
) -> pd.DataFrame:
    """OFR repo rates and volumes for one vintage ("preliminary" or "final").

    Raises:
        ValueError: Unknown vintage.
    """
    if vintage not in {"preliminary", "final"}:
        msg = f"vintage must be 'preliminary' or 'final', not {vintage!r}"
        raise ValueError(msg)
    frame = _between(read_table(root), "date", start, end)
    frame = frame.loc[frame["vintage"].eq(vintage)]
    return frame.sort_values(["date", "mnemonic"], ignore_index=True)


def tips_breakevens(root: Path = TIPS_DIR) -> pd.DataFrame:
    """FRED TIPS real yields and breakevens (percent), one row per date, with ``available_at``."""
    return read_table(root).sort_values("date", ignore_index=True)
