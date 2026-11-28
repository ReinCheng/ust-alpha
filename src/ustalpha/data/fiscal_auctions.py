"""Load auction announcements and results from the U.S. Treasury Fiscal Data API.

Source:
https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query

Timing assumptions (2026-11-28): announcements are available at 11:00 New York time,
and results are available two minutes after the competitive close. These are estimated
availability times. Use results only at or after a nonmissing ``results_at_utc``.
The endpoint returns a current snapshot, which can include revisions to historical rows.

Measured 2026-11-28: the dataset lags by weeks (newest record_date 2026-10-30, so the
November auctions were absent) and recent rows can still carry null results. It is a
history source; live use needs TreasuryDirect's real-time auction results. FRN results
are a discount margin, not ``high_yield_pct``, so FRN yields stay missing.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from datetime import date, datetime, time, timedelta
from time import sleep as sleep_seconds
from typing import Any, Final, Protocol
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen
from zoneinfo import ZoneInfo

import pandas as pd

AUCTIONS_URL: Final = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query"
ANNOUNCEMENT_HOUR_ET: Final = 11
RESULTS_LAG: Final = timedelta(minutes=2)
_EASTERN: Final = ZoneInfo("America/New_York")
_PAGE_SIZE: Final = 10_000
_TIMEOUT_SECONDS: Final = 30.0
_MAX_RETRIES: Final = 4
_BACKOFF_SECONDS: Final = 1.0

_SECURITY_TYPES: Final = ("Note", "Bond", "TIPS", "FRN", "Bill")
# https://treasurydirect.gov/auctions/auction-query/auction-query-help/
# https://www.treasurydirect.gov/research-center/timeline/tips/
_API_TYPES: Final = {
    "Note": ("Note",),
    "Bond": ("Bond",),
    "TIPS": ("Note", "Bond"),
    "FRN": ("Note",),
    "Bill": ("Bill",),
}
_TEXT_FIELDS: Final = ("cusip", "security_type", "security_term")
_DATE_FIELDS: Final = ("auction_date", "issue_date", "maturity_date")
_RESULT_FIELDS: Final = {
    "total_tendered_usd": "total_tendered",
    "total_accepted_usd": "total_accepted",
    "bid_to_cover": "bid_to_cover_ratio",
    "high_yield_pct": "high_yield",
    "int_rate_pct": "int_rate",
    "primary_dealer_accepted_usd": "primary_dealer_accepted",
    "direct_bidder_accepted_usd": "direct_bidder_accepted",
    "indirect_bidder_accepted_usd": "indirect_bidder_accepted",
    "soma_accepted_usd": "soma_accepted",
}


class _ResponseBody(Protocol):
    def read(self, size: int = -1, /) -> bytes: ...


class _OpenUrl(Protocol):
    def __call__(self, url: str, /, *, timeout: float) -> AbstractContextManager[_ResponseBody]: ...


def _parse_close(value: str) -> time:
    value = value.strip().upper()
    if value.endswith(("AM", "PM")):
        clock = value[:-2].strip()
        fmt = "%I:%M:%S %p" if clock.count(":") == 2 else "%I:%M %p"
        return datetime.strptime(f"{clock} {value[-2:]}", fmt).time()
    close = time.fromisoformat(value)
    if close.tzinfo is not None:
        raise ValueError(f"Expected a local Eastern closing time, got {value!r}")
    return close


def tidy_auctions(raw: list[dict[str, Any]]) -> pd.DataFrame:
    """Convert Fiscal Data records to one row per CUSIP and auction date.

    Args:
        raw: Auction records from the ``auctions_query`` response's ``data`` list.

    Returns:
        Auction dates as calendar dates, amounts in USD, and yields and coupons in
        percentage points (e.g. 4.25 for 4.25%). Bidder shares are fractions of
        ``total_accepted_usd - soma_accepted_usd``. Shares require a positive,
        known denominator and can sum below one due to noncompetitive awards.
        TIPS and FRN flags identify those subtypes in ``security_type``. Availability
        timestamps are UTC, using 11:00 ET for announcements and the competitive
        close plus two minutes for results. Upcoming auctions retain announcement
        data and the estimated result time when the close is known. Their result
        values are missing. Use results only at or after ``results_at_utc``.

    Raises:
        ValueError: No rows, missing required fields, or conflicting auction rows.
    """
    if not raw:
        raise ValueError("Fiscal Data returned no auction rows")
    source = pd.DataFrame(raw)
    required = {
        *_TEXT_FIELDS,
        *_DATE_FIELDS,
        *_RESULT_FIELDS.values(),
        "reopening",
        "offering_amt",
        "announcemt_date",
        "closing_time_comp",
    }
    missing = required.difference(source.columns)
    if missing:
        raise ValueError(f"Missing Fiscal Data auction fields: {', '.join(sorted(missing))}")
    source = source.mask(source == "null")

    out = source[list(_TEXT_FIELDS)].copy()
    for flag, security_type in (("floating_rate", "FRN"), ("inflation_index_security", "TIPS")):
        if flag in source:
            out.loc[source[flag].eq("Yes"), "security_type"] = security_type
    out["reopening"] = source["reopening"].map({"Yes": True, "No": False}).astype("boolean")
    for field in _DATE_FIELDS:
        out[field] = pd.to_datetime(source[field], format="%Y-%m-%d")
    if out[["cusip", "auction_date"]].isna().any(axis=None):
        raise ValueError("Fiscal Data auction rows require a CUSIP and auction date")

    out["offering_amt_usd"] = pd.to_numeric(source["offering_amt"]).astype(float)
    for field, vendor_field in _RESULT_FIELDS.items():
        out[field] = pd.to_numeric(source[vendor_field]).astype(float)
    # A reopening can list the existing coupon before any auction results arrive.
    other_results = [field for field in _RESULT_FIELDS if field != "int_rate_pct"]
    out["int_rate_pct"] = out["int_rate_pct"].where(out[other_results].notna().any(axis=1))

    ex_soma_usd = out["total_accepted_usd"] - out["soma_accepted_usd"]
    denominator_usd = ex_soma_usd.where(ex_soma_usd.gt(0))
    out["dealer_share"] = out["primary_dealer_accepted_usd"] / denominator_usd
    out["direct_share"] = out["direct_bidder_accepted_usd"] / denominator_usd
    out["indirect_share"] = out["indirect_bidder_accepted_usd"] / denominator_usd

    announcement_day = pd.to_datetime(source["announcemt_date"], format="%Y-%m-%d")
    announcement_time = announcement_day + pd.Timedelta(hours=ANNOUNCEMENT_HOUR_ET)
    out["announced_at_utc"] = announcement_time.dt.tz_localize(_EASTERN).dt.tz_convert("UTC")
    closes = source["closing_time_comp"].map(_parse_close, na_action="ignore")
    close_times = [
        datetime.combine(day, close, tzinfo=_EASTERN) if isinstance(close, time) else None
        for day, close in zip(out["auction_date"], closes, strict=True)
    ]
    out["results_at_utc"] = pd.to_datetime(close_times, utc=True) + RESULTS_LAG

    out = out.drop_duplicates(ignore_index=True)
    if out.duplicated(["cusip", "auction_date"]).any():
        raise ValueError("Conflicting Fiscal Data rows for the same CUSIP and auction date")
    return out


def _fetch_page(
    url: str, open_url: _OpenUrl, sleep: Callable[[float], None]
) -> tuple[list[dict[str, Any]], int]:
    retries = 0
    while True:
        try:
            with open_url(url, timeout=_TIMEOUT_SECONDS) as response:
                payload = json.load(response)
            break
        except HTTPError as exc:
            if retries == _MAX_RETRIES or (exc.code != 429 and not 500 <= exc.code < 600):
                raise
            exc.close()
            sleep(_BACKOFF_SECONDS * 2**retries)
            retries += 1

    try:
        rows = payload["data"]
        total_pages = int(payload["meta"]["total-pages"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("Invalid Fiscal Data auction pagination response") from exc
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("Invalid Fiscal Data auction rows")
    if total_pages < 0:
        raise ValueError("Invalid Fiscal Data auction page count")
    return rows, total_pages


def fetch_auctions(
    start: date,
    end: date | None = None,
    *,
    security_types: Sequence[str] = _SECURITY_TYPES,
    session: _OpenUrl | None = None,
    sleep: Callable[[float], None] = sleep_seconds,
) -> pd.DataFrame:
    """Fetch and normalize a date range of auction announcements and results.

    Args:
        start: First auction date to include.
        end: Last auction date to include. ``None`` leaves the upper bound open.
        security_types: Any of Note, Bond, TIPS, FRN, or Bill. The Fiscal Data
            API groups TIPS and FRNs under Notes and Bonds, so subtype filtering
            also uses the identifying flags on the returned rows.
        session: Optional opener callable with the ``urlopen(url, timeout=...)``
            interface, for example ``urllib.request.OpenerDirector.open``.
        sleep: Backoff function taking seconds. Defaults to ``time.sleep``.

    Returns:
        The schema from ``tidy_auctions`` with USD amounts, percentage-point
        rates, and estimated availability timestamps in UTC.

    Raises:
        ValueError: Invalid filters or no matching auction rows.
        HTTPError: A non-retryable HTTP error or exhausted 429/5xx retries.
    """
    if end is not None and end < start:
        raise ValueError("Auction end date must be on or after the start date")
    requested = set(security_types)
    if not requested or not requested.issubset(_API_TYPES):
        raise ValueError(f"security_types must select from {_SECURITY_TYPES}")
    api_types = dict.fromkeys(
        api_type for security_type in security_types for api_type in _API_TYPES[security_type]
    )
    filters = [f"auction_date:gte:{start.isoformat()}"]
    if end is not None:
        filters.append(f"auction_date:lte:{end.isoformat()}")
    filters.append(f"security_type:in:({','.join(api_types)})")

    open_url = urlopen if session is None else session
    raw: list[dict[str, Any]] = []
    page_number, total_pages = 1, 1
    while page_number <= total_pages:
        query = urlencode(
            {
                "filter": ",".join(filters),
                "sort": "auction_date",
                "page[size]": _PAGE_SIZE,
                "page[number]": page_number,
            }
        )
        rows, total_pages = _fetch_page(f"{AUCTIONS_URL}?{query}", open_url, sleep)
        raw.extend(rows)
        page_number += 1

    out = tidy_auctions(raw)
    matching = out.loc[out["security_type"].isin(requested)].reset_index(drop=True)
    if matching.empty:
        raise ValueError(
            f"Fiscal Data returned no auctions for security types {tuple(security_types)}"
        )
    return matching
