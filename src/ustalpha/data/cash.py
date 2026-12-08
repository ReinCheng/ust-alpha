"""Cash Treasury prices per CUSIP (FedInvest) and the Treasury security master.

Sources, definitions and timing are documented in ``research/data_reports/fedinvest.md``.

FedInvest prices (one row per price date and CUSIP, primary key ``(date, cusip)``):

- ``buy_px``: mean of the bid and offer prices from the New York Fed's survey of dealers taken
  about 11:15-11:45 New York time; ``sell_px``: the bid price from the same survey. Both are
  per 100 par, clean, and posted after 13:00 New York (``buy_sell_available_at``).
- ``eod_px``: end-of-day portfolio valuation price per 100 par, filled in on a later day; it is
  used only from ``eod_available_at`` (13:00 New York on the next FedInvest price date).

A zero in the source means "no price" and is stored as NaN. TIPS prices are real (not
inflation-adjusted) clean prices; FRN prices have no yield here.
"""

import csv
import gzip
import json
import logging
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from html.parser import HTMLParser
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Final, override
from zipfile import ZipFile
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from ustalpha.config import DATA_DIR

log = logging.getLogger(__name__)

FEDINVEST_RAW_DIR: Final = DATA_DIR / "raw" / "fedinvest"
FEDINVEST_DIR: Final = DATA_DIR / "cash" / "fedinvest"
SECURITIES_DIR: Final = DATA_DIR / "cash" / "securities"
SECURITIES_RAW_DIR: Final = FEDINVEST_RAW_DIR / "securities"
FEDINVEST_COLUMNS: Final = (
    "CUSIP",
    "SECURITY TYPE",
    "RATE",
    "MATURITY DATE",
    "CALL DATE",
    "BUY",
    "SELL",
    "END OF DAY",
)
# "Current day prices are not available yet. Please try back after 1:00 p.m. EST."
# https://www.treasurydirect.gov/GA-FI/FedInvest/todaySecurityPriceDate.htm, read 2026-12-06.
PUBLISH_HOUR_ET: Final = 13
# Survey window for BUY and SELL: Fiscal Service, Appendix 1 to the Federal Investments
# Program terms, https://tfx.treasury.gov/system/files/2024-05/Appendix-1-2-4300.pdf.
SURVEY_START_ET: Final = "11:15"
SURVEY_END_ET: Final = "11:45"
EASTERN: Final = ZoneInfo("America/New_York")
_PRICES_FOR = re.compile(r"Prices For:\s*([A-Z][a-z]+ \d{1,2}, \d{4})")
_TERM = re.compile(r"(?:(\d+)-Year)?\s*(?:(\d+)-Month)?\s*(?:(\d+)-Week)?\s*(?:(\d+)-Day)?")
_PRICE_COLUMNS: Final = ("buy_px", "sell_px", "eod_px")
_CSV_DAY = re.compile(r"fedinvest_(\d{4}-\d{2}-\d{2})\.csv")
_ZIP_MONTH = re.compile(r"fedinvest_(\d{4}-\d{2})\.zip")


class SecurityType(StrEnum):
    """Treasury security types used in the cash tables."""

    BILL = "bill"
    NOTE = "note"
    BOND = "bond"
    TIPS = "tips"
    FRN = "frn"


_FEDINVEST_TYPES: Final = {
    "MARKET BASED BILL": SecurityType.BILL,
    "MARKET BASED NOTE": SecurityType.NOTE,
    "MARKET BASED BOND": SecurityType.BOND,
    "MARKET BASED FRN": SecurityType.FRN,
    "TIPS": SecurityType.TIPS,
}


class FedInvestParseError(ValueError):
    """A FedInvest page or CSV does not have the expected layout or values."""


class _TableParser(HTMLParser):
    """Collect the cell text of every ``table.data1`` row."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self._depth = 0
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    @override
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table" and ("class", "data1") in attrs:
            self._depth += 1
        elif self._depth and tag == "tr":
            self._row = []
        elif self._row is not None and tag in {"td", "th"}:
            self._cell = []

    @override
    def handle_endtag(self, tag: str) -> None:
        if tag == "table" and self._depth:
            self._depth -= 1
        elif tag in {"td", "th"} and self._row is not None and self._cell is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if self._row:
                self.rows.append(self._row)
            self._row = None

    @override
    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


def fedinvest_page_date(html: str) -> date | None:
    """Return the date in a FedInvest page's ``Prices For:`` heading, or None if absent."""
    match = _PRICES_FOR.search(html)
    if match is None:
        return None
    return datetime.strptime(match.group(1), "%B %d, %Y").date()


def fedinvest_rows(html: str) -> list[list[str]]:
    """Return the raw cell text of the FedInvest price table, header row excluded.

    Args:
        html: One ``securityPriceDetail`` page as text.

    Returns:
        One list of eight strings per security, in page order; empty if the page has no
        price table or an empty one (a date without prices answers with an empty table).

    Raises:
        FedInvestParseError: The table header differs from the eight documented columns,
            or a row does not have eight cells.
    """
    parser = _TableParser()
    parser.feed(html)
    parser.close()
    if not parser.rows:
        return []
    header, *body = parser.rows
    if tuple(header) != FEDINVEST_COLUMNS:
        msg = "unexpected FedInvest header, expected the eight documented columns"
        raise FedInvestParseError(msg)
    if bad := [row for row in body if len(row) != len(FEDINVEST_COLUMNS)]:
        msg = f"{len(bad)} FedInvest rows without eight cells"
        raise FedInvestParseError(msg)
    return body


def type_from_cusip(cusip: str) -> SecurityType | None:
    """Guess the type from the CUSIP issue prefix (bills 912795-7, bonds 912810).

    Notes (``912828``, ``91282C``) and TIPS share prefixes, so those return None.
    """
    if cusip.startswith(("912795", "912796", "912797")):
        return SecurityType.BILL
    if cusip.startswith("912810"):
        return SecurityType.BOND
    return None


def _ny_at(days: pd.Series, hour: int) -> pd.Series:
    """UTC timestamps of ``hour``:00 New York on calendar dates ``days``."""
    local = days + pd.Timedelta(hours=hour)
    return local.dt.tz_localize(EASTERN).dt.tz_convert("UTC")


def parse_fedinvest_page(html: str, day: date) -> pd.DataFrame:
    """Parse one FedInvest page into typed rows (without release times).

    Args:
        html: The ``securityPriceDetail`` page for ``day``.
        day: Requested price date; the page heading must agree when the table has rows.

    Returns:
        Columns ``date`` (calendar date, datetime64), ``cusip``, ``type_raw`` (as printed),
        ``security_type`` (missing when ``type_raw`` is blank), ``coupon_pct`` (percentage
        points), ``maturity``, ``call_date``, and ``buy_px``, ``sell_px``, ``eod_px`` per 100
        par with source zeros as NaN. Early pages (2008) print no type, a 0.000% rate and no
        maturity; there coupon and maturity are missing (``fill_terms`` supplies them).
        Empty for a page without prices.

    Raises:
        FedInvestParseError: Layout changes, a heading for another date, or bad numbers.
    """
    rows = fedinvest_rows(html)
    if rows:
        heading_day = fedinvest_page_date(html)
        if heading_day != day:
            msg = f"page for {day} shows prices for {heading_day}"
            raise FedInvestParseError(msg)
    return _parse_fedinvest_rows(rows, day)


def parse_fedinvest_csv(text: str, day: date) -> pd.DataFrame:
    """Parse a headerless FedInvest CSV into the same typed rows as the HTML parser.

    Args:
        text: The day's eight-column CSV export as text, with RATE as a decimal fraction.
        day: Price date from the export filename.

    Returns:
        Rows in source order, with coupon in percentage points and prices per 100 par.
        Source zeros are NaN. Apply ``add_release_times`` with all price dates, as for HTML.

    Raises:
        FedInvestParseError: Malformed CSV, a row without eight fields, or bad values.
    """
    try:
        reader = csv.reader(StringIO(text.removeprefix("\ufeff"), newline=""), strict=True)
        rows = [[" ".join(cell.split()) for cell in row] for row in reader if row]
    except csv.Error as exc:
        msg = f"malformed FedInvest CSV on {day}"
        raise FedInvestParseError(msg) from exc
    if bad := sum(len(row) != len(FEDINVEST_COLUMNS) for row in rows):
        msg = f"{bad} FedInvest CSV rows without eight fields on {day}"
        raise FedInvestParseError(msg)
    return _parse_fedinvest_rows(rows, day, rate_is_fraction=True)


def _parse_fedinvest_rows(
    rows: list[list[str]], day: date, *, rate_is_fraction: bool = False
) -> pd.DataFrame:
    frame = pd.DataFrame(rows, columns=list(FEDINVEST_COLUMNS), dtype="str")
    try:
        prices = {
            name: pd.to_numeric(frame[column]).astype("float64")
            for name, column in zip(_PRICE_COLUMNS, ("BUY", "SELL", "END OF DAY"), strict=True)
        }
        rate = frame["RATE"] if rate_is_fraction else frame["RATE"].str.removesuffix("%")
        coupon = pd.to_numeric(rate).astype("float64")
        if rate_is_fraction:
            # Match the HTML display precision, including for the printed FRN rate.
            coupon = (100 * coupon).round(3)
        maturity = pd.to_datetime(frame["MATURITY DATE"].replace("", None), format="%m/%d/%Y")
        call = pd.to_datetime(frame["CALL DATE"].replace("", None), format="%m/%d/%Y")
    except (ValueError, TypeError) as exc:
        msg = f"bad FedInvest values on {day}"
        raise FedInvestParseError(msg) from exc
    raw_type = frame["SECURITY TYPE"]
    unknown = set(raw_type) - set(_FEDINVEST_TYPES) - {""}
    if unknown:
        msg = f"unknown FedInvest security types on {day} ({len(unknown)} distinct labels)"
        raise FedInvestParseError(msg)
    security_type = raw_type.map(_FEDINVEST_TYPES)
    out = pd.DataFrame(
        {
            "date": pd.Series(pd.Timestamp(day), index=frame.index, dtype="datetime64[ns]"),
            "cusip": frame["CUSIP"],
            "type_raw": raw_type,
            "security_type": security_type.astype("str").where(security_type.notna()),
            "coupon_pct": coupon.where(maturity.notna()),
            "maturity": maturity.astype("datetime64[ns]"),
            "call_date": call.astype("datetime64[ns]"),
            **{name: values.where(values.gt(0)) for name, values in prices.items()},
        }
    )
    return out.astype({"cusip": "str", "type_raw": "str", "security_type": "str"})


def fill_terms(frame: pd.DataFrame, master: pd.DataFrame) -> pd.DataFrame:
    """Fill a missing type, coupon and maturity from the security master.

    Args:
        frame: Parsed FedInvest rows.
        master: ``securities()`` output.

    Returns:
        ``frame`` with ``security_type`` from the page, else the master, else the CUSIP prefix
        (``type_from_cusip``); ``coupon_pct``, ``maturity`` and ``call_date`` from the master
        where the page printed no maturity; and ``terms_from_master`` marking those rows.
    """
    terms = master.set_index("cusip")[["security_type", "coupon_pct", "maturity", "call_date"]]
    looked_up = terms.reindex(frame["cusip"]).set_axis(frame.index)
    missing = frame["maturity"].isna()
    guessed = frame["cusip"].map(type_from_cusip)
    security_type = (
        frame["security_type"].fillna(looked_up["security_type"]).fillna(guessed).astype("str")
    )
    return frame.assign(
        security_type=security_type,
        coupon_pct=frame["coupon_pct"].where(~missing, looked_up["coupon_pct"]),
        maturity=frame["maturity"].where(~missing, looked_up["maturity"]),
        call_date=frame["call_date"].where(~missing, looked_up["call_date"]),
        terms_from_master=missing,
    )


def read_manifest(raw_dir: Path = FEDINVEST_RAW_DIR) -> pd.DataFrame:
    """The fetch manifest, one row per requested date (the latest record wins).

    Returns:
        Columns ``date`` (datetime64), ``status`` ("prices" or "no_prices"), ``rows``,
        ``path`` (raw page, absolute) and ``fetched_at_utc``.

    Raises:
        FileNotFoundError: No manifest under ``raw_dir``.
    """
    path = raw_dir / "manifest.jsonl"
    with path.open(encoding="utf-8") as fh:
        records = [json.loads(line) for line in fh if line.strip()]
    frame = pd.DataFrame.from_records(records)
    frame["date"] = pd.to_datetime(frame["date"], format="%Y-%m-%d")
    default = frame["date"].map(lambda d: f"html/{d.year}/{d.date().isoformat()}.html.gz")
    relative = frame["path"].fillna(default) if "path" in frame else default
    frame["path"] = relative.map(lambda p: str(raw_dir / p))
    frame["fetched_at_utc"] = pd.to_datetime(frame["fetched_at_utc"], utc=True, format="ISO8601")
    frame = frame.sort_values(["date", "fetched_at_utc"]).drop_duplicates("date", keep="last")
    return frame.loc[:, ["date", "status", "rows", "path", "fetched_at_utc"]].reset_index(drop=True)


def add_release_times(frame: pd.DataFrame, price_dates: Sequence[pd.Timestamp]) -> pd.DataFrame:
    """Add ``buy_sell_available_at`` and ``eod_available_at`` (UTC) to parsed rows.

    Args:
        frame: Rows from ``parse_fedinvest_page`` or ``parse_fedinvest_csv``.
        price_dates: Every date with a FedInvest price table, used to find the next one.

    Returns:
        ``frame`` with BUY/SELL available at 13:00 New York on ``date`` and EOD available at
        13:00 New York on the next price date (the next weekday after the last known date).
    """
    known = pd.DatetimeIndex(sorted(set(price_dates)))
    dates = pd.DatetimeIndex(frame["date"])
    position = known.searchsorted(dates, side="right")
    following = np.where(
        position < len(known),
        known[np.minimum(position, len(known) - 1)].to_numpy(),
        (dates + pd.offsets.BDay(1)).to_numpy(),
    )
    return frame.assign(
        buy_sell_available_at=_ny_at(frame["date"], PUBLISH_HOUR_ET),
        eod_available_at=_ny_at(
            pd.Series(following, index=frame.index, dtype="datetime64[ns]"), PUBLISH_HOUR_ET
        ),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class FedInvestSources:
    """Normalized price days and input counts before merging the HTML and CSV sources."""

    web: dict[date, pd.DataFrame]
    manual: dict[date, pd.DataFrame]
    web_no_prices: frozenset[date]
    archives: int
    loose_files: int
    duplicate_copies: int


def _csv_day(name: str) -> date:
    match = _CSV_DAY.fullmatch(name)
    if match is None:
        msg = f"expected a FedInvest daily CSV filename, got {name}"
        raise FedInvestParseError(msg)
    return date.fromisoformat(match[1])


def _archive_exports(path: Path) -> Iterator[tuple[date, str]]:
    month = _ZIP_MONTH.fullmatch(path.name)
    if month is None:
        msg = f"expected a FedInvest monthly ZIP filename, got {path.name}"
        raise FedInvestParseError(msg)
    with ZipFile(path) as archive:
        members = [
            member
            for member in archive.infolist()
            if member.filename.endswith(".csv")
            and "__MACOSX" not in Path(member.filename).parts
            and not Path(member.filename).name.startswith("._")
        ]
        if not members:
            msg = f"no daily CSV files in {path.name}"
            raise FedInvestParseError(msg)
        for member in members:
            day = _csv_day(Path(member.filename).name)
            if day.isoformat()[:7] != month[1]:
                msg = f"daily CSV for {day} is outside the month of {path.name}"
                raise FedInvestParseError(msg)
            yield day, archive.read(member).decode("utf-8-sig")


def _validate_fedinvest_day(frame: pd.DataFrame, day: date, source: str) -> None:
    if frame.empty:
        msg = f"{source} has no price rows for {day}"
        raise FedInvestParseError(msg)
    if duplicates := int(frame.duplicated(["date", "cusip"]).sum()):
        msg = f"{source} repeats {duplicates} (date, cusip) keys on {day}"
        raise FedInvestParseError(msg)


def _read_fedinvest_inbox(
    archives: Sequence[Path], loose_files: Sequence[Path]
) -> tuple[dict[date, pd.DataFrame], int]:
    days: dict[date, pd.DataFrame] = {}
    duplicate_copies = 0
    conflicts: set[date] = set()
    archive_exports = (export for archive in archives for export in _archive_exports(archive))
    loose_exports = (
        (_csv_day(path.name), path.read_text(encoding="utf-8-sig")) for path in loose_files
    )
    for exports in (archive_exports, loose_exports):
        for day, csv_text in exports:
            frame = parse_fedinvest_csv(csv_text, day)
            _validate_fedinvest_day(frame, day, "manual CSV")
            if day not in days:
                days[day] = frame
                continue
            first = days[day].sort_values("cusip", ignore_index=True)
            if first.equals(frame.sort_values("cusip", ignore_index=True)):
                duplicate_copies += 1
            else:
                conflicts.add(day)
    if conflicts:
        dates = ", ".join(day.isoformat() for day in sorted(conflicts))
        msg = f"manual CSV copies disagree on {len(conflicts)} price dates: {dates}"
        raise FedInvestParseError(msg)
    return days, duplicate_copies


def read_fedinvest_sources(
    raw_dir: Path = FEDINVEST_RAW_DIR, *, inbox_dir: Path | None = None
) -> FedInvestSources:
    """Read the HTML manifest and the manual CSV inbox, retaining both on overlapping days.

    Args:
        raw_dir: Directory containing the manifest and compressed HTML pages.
        inbox_dir: Require CSV inputs in this directory. Otherwise look for ``manual_inbox``
            under ``raw_dir`` and support existing HTML-only builds if it does not exist.

    Returns:
        Normalized rows grouped by price date, without release times. Equal manual copies
        are counted once per extra file. The HTML source may be absent for a CSV-only build.

    Raises:
        FedInvestParseError: A bad price day or conflicting CSV copies.
        FileNotFoundError: A specified inbox has no exports, or neither source is present.
    """
    inbox = raw_dir / "manual_inbox" if inbox_dir is None else inbox_dir
    archives = sorted(inbox.glob("fedinvest_*.zip"))
    loose = sorted(inbox.rglob("fedinvest_*.csv"))
    if (inbox_dir is not None or inbox.exists()) and not (archives or loose):
        msg = f"no FedInvest CSV exports in {inbox}"
        raise FileNotFoundError(msg)
    manual, duplicate_copies = _read_fedinvest_inbox(archives, loose)

    web: dict[date, pd.DataFrame] = {}
    no_prices: frozenset[date] = frozenset()
    if (raw_dir / "manifest.jsonl").is_file() or not manual:
        manifest = read_manifest(raw_dir)
        with_prices = manifest.loc[manifest["status"].eq("prices")]
        for timestamp, path in zip(with_prices["date"], with_prices["path"], strict=True):
            day = timestamp.date()
            html = gzip.decompress(Path(path).read_bytes()).decode("utf-8", "replace")
            frame = parse_fedinvest_page(html, day)
            _validate_fedinvest_day(frame, day, "HTML page")
            web[day] = frame
        no_prices = frozenset(manifest.loc[manifest["status"].eq("no_prices"), "date"].dt.date)
    return FedInvestSources(
        web=web,
        manual=manual,
        web_no_prices=no_prices,
        archives=len(archives),
        loose_files=len(loose),
        duplicate_copies=duplicate_copies,
    )


def build_fedinvest_table(
    raw_dir: Path = FEDINVEST_RAW_DIR,
    out_dir: Path = FEDINVEST_DIR,
    securities_root: Path = SECURITIES_DIR,
    *,
    sources: FedInvestSources | None = None,
) -> dict[str, int]:
    """Build ``out_dir/year=<Y>/part.parquet`` from HTML pages and manual CSV exports.

    Manual CSVs take precedence on days with both sources. Missing terms are filled from
    the security master, and release times use the union of the price dates. Years are
    rewritten whole, so the build is idempotent.

    Args:
        raw_dir: Directory for ``read_fedinvest_sources`` if no sources are passed.
        out_dir: Destination for the year partitions.
        securities_root: Directory containing the security master.
        sources: Already loaded inputs, for callers that compare the two sources first.

    Returns:
        Counts of dates with prices, dates without prices, rows and years written.

    Raises:
        FedInvestParseError: A price day fails to parse, or duplicates disagree.
        ValueError: No price days are available.
    """
    inputs = read_fedinvest_sources(raw_dir) if sources is None else sources
    days = inputs.web | inputs.manual
    if not days:
        msg = "no FedInvest price days to build"
        raise ValueError(msg)
    master_path = securities_root / "securities.parquet"
    if not master_path.is_file():
        msg = f"security master missing ({master_path}); run fetch_treasury_securities.py"
        raise FileNotFoundError(msg)
    price_dates = [pd.Timestamp(day) for day in days]
    parsed = pd.concat(list(days.values()), ignore_index=True)
    if duplicates := int(parsed.duplicated(["date", "cusip"]).sum()):
        msg = f"FedInvest input repeats {duplicates} (date, cusip) keys"
        raise FedInvestParseError(msg)
    table = add_release_times(fill_terms(parsed, pd.read_parquet(master_path)), price_dates)
    table = table.sort_values(["date", "cusip"], ignore_index=True)
    years = table["date"].dt.year
    out_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".build-", dir=out_dir) as temp:
        staging = Path(temp)
        for year, part in table.groupby(years):
            part.to_parquet(staging / f"year={year}", index=False, compression="zstd")
        parts = sorted(staging.iterdir())
        for part_path in parts:
            (out_dir / part_path.name).mkdir(exist_ok=True)
        for part_path in parts:
            part_path.replace(out_dir / part_path.name / "part.parquet")
    return {
        "price_dates": len(price_dates),
        "no_price_dates": len(inputs.web_no_prices.difference(days)),
        "rows": len(table),
        "years": int(years.nunique()),
    }


def _bound(value: date | str | pd.Timestamp | None) -> pd.Timestamp | None:
    return None if value is None else pd.Timestamp(value).tz_localize(None).normalize()


def prices(
    start: date | str | pd.Timestamp | None = None,
    end: date | str | pd.Timestamp | None = None,
    *,
    cusips: Iterable[str] | None = None,
    root: Path = FEDINVEST_DIR,
    with_yields: bool = False,
) -> pd.DataFrame:
    """FedInvest prices for price dates in ``[start, end]`` (inclusive calendar dates).

    Args:
        start: First price date, or None for the beginning.
        end: Last price date, or None for the end.
        cusips: Optional CUSIP filter.
        root: The ``cash/fedinvest`` table.
        with_yields: Add ``buy_yield_pct``, ``sell_yield_pct`` and ``eod_yield_pct``
            (``add_yields``; NaN for FRNs and missing prices).

    Returns:
        One row per ``(date, cusip)``. Use BUY/SELL only from ``buy_sell_available_at`` and
        EOD only from ``eod_available_at`` (both UTC).

    Raises:
        FileNotFoundError: The table has not been built.
        ValueError: No rows match.
    """
    if not any(root.glob("year=*/*.parquet")):
        msg = f"no FedInvest table under {root}; run scripts/fetch_fedinvest.py --build"
        raise FileNotFoundError(msg)
    lo, hi = _bound(start), _bound(end)
    parts = [
        path
        for path in sorted(root.glob("year=*/part.parquet"))
        if (lo is None or int(path.parent.name[5:]) >= lo.year)
        and (hi is None or int(path.parent.name[5:]) <= hi.year)
    ]
    if not parts:
        msg = f"no FedInvest prices between {start} and {end}"
        raise ValueError(msg)
    frame = pd.concat([pd.read_parquet(path) for path in parts], ignore_index=True)
    keep = pd.Series(True, index=frame.index)
    if lo is not None:
        keep &= frame["date"].ge(lo)
    if hi is not None:
        keep &= frame["date"].le(hi)
    if cusips is not None:
        keep &= frame["cusip"].isin(set(cusips))
    frame = frame.loc[keep].reset_index(drop=True)
    if frame.empty:
        msg = f"no FedInvest prices between {start} and {end}"
        raise ValueError(msg)
    if with_yields:
        frame = add_yields(frame)
    return frame


# ---------------------------------------------------------------------------------------------
# Yields
# ---------------------------------------------------------------------------------------------


def _civil(days: NDArray[np.datetime64]) -> tuple[NDArray[np.int64], ...]:
    months = days.astype("datetime64[M]")
    years = months.astype("datetime64[Y]").astype(np.int64) + 1970
    month = months.astype(np.int64) % 12 + 1
    day = (days - months.astype("datetime64[D]")).astype(np.int64) + 1
    return years, month, day


def _month_end(month_index: NDArray[np.int64]) -> NDArray[np.datetime64]:
    first_next = (month_index + 1).astype("datetime64[M]").astype("datetime64[D]")
    return np.asarray(first_next - np.timedelta64(1, "D"), dtype="datetime64[D]")


def _coupon_date(
    month_index: NDArray[np.int64], day: NDArray[np.int64], eom: NDArray[np.bool_]
) -> NDArray[np.datetime64]:
    """Coupon date in month ``month_index`` (months since 1970-01) for a maturity day."""
    last = _month_end(month_index)
    first = month_index.astype("datetime64[M]").astype("datetime64[D]")
    days_in_month = (last - first).astype(np.int64) + 1
    clipped = np.minimum(day, days_in_month)
    regular = first + (clipped - 1).astype("timedelta64[D]")
    return np.where(eom, last, regular)


def coupon_period(
    settle: NDArray[np.datetime64], maturity: NDArray[np.datetime64]
) -> tuple[NDArray[np.datetime64], NDArray[np.datetime64], NDArray[np.int64]]:
    """Previous and next semiannual coupon dates around ``settle`` and coupons remaining.

    Coupon dates run back from maturity every six months; a maturity on a month end pays on
    month ends. Odd first coupons are not modelled.

    Returns:
        ``(previous, next, n_remaining)`` with ``previous <= settle < next``.
    """
    settle = settle.astype("datetime64[D]")
    maturity = maturity.astype("datetime64[D]")
    mat_year, mat_month, mat_day = _civil(maturity)
    eom = maturity == _month_end(maturity.astype("datetime64[M]").astype(np.int64))
    mat_index = (mat_year - 1970) * 12 + mat_month - 1
    set_index = settle.astype("datetime64[M]").astype(np.int64)
    k = np.maximum((mat_index - set_index) // 6, 0)
    for _ in range(3):
        nxt = _coupon_date(mat_index - 6 * k, mat_day, eom)
        k = np.where((nxt <= settle) & (k > 0), k - 1, k)
    for _ in range(3):
        later = _coupon_date(mat_index - 6 * (k + 1), mat_day, eom)
        k = np.where(later > settle, k + 1, k)
    nxt = _coupon_date(mat_index - 6 * k, mat_day, eom)
    prev = _coupon_date(mat_index - 6 * (k + 1), mat_day, eom)
    return prev, nxt, k + 1


def _dirty_price(
    y: NDArray[np.float64],
    coupon: NDArray[np.float64],
    w: NDArray[np.float64],
    n: NDArray[np.int64],
) -> NDArray[np.float64]:
    """Street-convention dirty price per 100 for annual yield ``y`` (decimal, semiannual)."""
    half_c = coupon / 2
    g = 1 + y / 2
    v = 1 / g
    with np.errstate(divide="ignore", invalid="ignore"):
        annuity = np.where(np.abs(y) < 1e-12, n.astype(np.float64), (1 - v**n) / (1 - v))
    compound = v ** (w + n - 1) * 100 + half_c * v**w * annuity
    simple = (100 + half_c) / (1 + w * y / 2)  # final period: simple interest
    return np.where(n <= 1, simple, compound)


def price_from_yield(
    yield_pct: NDArray[np.float64] | pd.Series,
    coupon_pct: NDArray[np.float64] | pd.Series,
    maturity: NDArray[np.datetime64] | pd.Series,
    settle: NDArray[np.datetime64] | pd.Series,
) -> NDArray[np.float64]:
    """Clean price per 100 from a yield in percent; the inverse of ``yield_from_price``."""
    y = np.asarray(yield_pct, dtype=np.float64) / 100
    coupon = np.asarray(coupon_pct, dtype=np.float64)
    mat = np.asarray(maturity, dtype="datetime64[D]")
    stl = np.asarray(settle, dtype="datetime64[D]")
    out = np.full(y.shape, np.nan)
    valid = np.isfinite(y) & np.isfinite(coupon) & (stl < mat)
    if valid.any():
        prev, nxt, n = coupon_period(stl[valid], mat[valid])
        w = (nxt - stl[valid]).astype(np.float64) / (nxt - prev).astype(np.float64)
        dirty = _dirty_price(y[valid], coupon[valid], w, n)
        out[valid] = dirty - coupon[valid] / 2 * (1 - w)
    return out


def yield_from_price(
    clean_px: NDArray[np.float64] | pd.Series,
    coupon_pct: NDArray[np.float64] | pd.Series,
    maturity: NDArray[np.datetime64] | pd.Series,
    settle: NDArray[np.datetime64] | pd.Series,
) -> NDArray[np.float64]:
    """Clean price per 100 to yield in percent (actual/actual, semiannual, street convention).

    Accrued interest is ``coupon/2 * (settle - previous coupon) / (next - previous)``. With
    ``n`` coupons left and ``w = (next - settle) / (next - previous)`` the dirty price is
    ``sum_k (c/2) v^(w+k) + 100 v^(w+n-1)`` with ``v = 1 / (1 + y/2)``, and simple interest
    ``(100 + c/2) / (1 + w y / 2)`` in the final period. Zero-coupon bills use the same rule
    on a six-month grid running back from maturity, so a bill under six months gets a
    simple-interest semiannual yield (close to the bond-equivalent yield). Odd first coupons
    are not modelled. NaN prices give NaN yields.

    Args:
        clean_px: Clean prices per 100 par.
        coupon_pct: Annual coupon in percentage points (0 for bills).
        maturity: Maturity dates.
        settle: Settlement dates (strictly before maturity, else NaN).

    Returns:
        Yields in percent, solved by bisection to 1e-10 in decimal yield.
    """
    px = np.asarray(clean_px, dtype=np.float64)
    coupon = np.asarray(coupon_pct, dtype=np.float64)
    mat = np.asarray(maturity, dtype="datetime64[D]")
    stl = np.asarray(settle, dtype="datetime64[D]")
    valid = np.isfinite(px) & np.isfinite(coupon) & (stl < mat) & (px > 0)
    out = np.full(px.shape, np.nan)
    if not valid.any():
        return out
    px, coupon, mat, stl = px[valid], coupon[valid], mat[valid], stl[valid]
    prev, nxt, n = coupon_period(stl, mat)
    period = (nxt - prev).astype(np.float64)
    w = (nxt - stl).astype(np.float64) / period
    dirty = px + coupon / 2 * (1 - w)
    lo = np.full(px.shape, -0.5)
    hi = np.full(px.shape, 2.0)
    for _ in range(64):
        mid = (lo + hi) / 2
        too_low_yield = _dirty_price(mid, coupon, w, n) > dirty
        lo = np.where(too_low_yield, mid, lo)
        hi = np.where(too_low_yield, hi, mid)
    out[valid] = 100 * (lo + hi) / 2
    return out


def settlement_date(trade_date: pd.Series, security_type: pd.Series) -> pd.Series:
    """Settlement date that FedInvest prices imply (market holidays are ignored).

    Bills settle on the price date (T+0): FedInvest turns the survey's discount rate into a
    price with days counted from the price date, so a T+1 assumption makes every Friday bill
    yield jump by about 20 bp. Coupon securities are quoted as market clean prices, which
    are for the next weekday (T+1); with T+0 their yields show the Friday pattern instead.
    Both were checked on December 2025 to December 2026 data (``fedinvest.md``).
    """
    next_weekday = trade_date + pd.offsets.BDay(1)
    return trade_date.where(security_type.eq(SecurityType.BILL), next_weekday)


def add_yields(frame: pd.DataFrame) -> pd.DataFrame:
    """Add ``buy_yield_pct``, ``sell_yield_pct`` and ``eod_yield_pct`` to FedInvest rows.

    Settlement is T+0 for bills and T+1 otherwise (``settlement_date``). TIPS yields are
    real yields on the unadjusted price; FRN yields are NaN. A callable bond with a call date
    after settlement gets the lower of its yields to call and to maturity (yield to worst).
    """
    settle = settlement_date(frame["date"], frame["security_type"]).to_numpy()
    is_frn = frame["security_type"].eq(SecurityType.FRN).to_numpy()
    call = frame["call_date"].to_numpy()
    callable_ = ~np.isnat(call) & (call > settle)
    yields = {}
    for column in _PRICE_COLUMNS:
        args = (frame[column].to_numpy(), frame["coupon_pct"].to_numpy())
        values = yield_from_price(*args, frame["maturity"].to_numpy(), settle)
        if callable_.any():
            to_call = yield_from_price(*args, np.where(callable_, call, settle), settle)
            values = np.where(callable_, np.fmin(values, to_call), values)
        yields[column.replace("_px", "_yield_pct")] = np.where(is_frn, np.nan, values)
    return frame.assign(**yields)


# ---------------------------------------------------------------------------------------------
# Security master
# ---------------------------------------------------------------------------------------------


def term_years(term: str | None) -> float:
    """Length of a Treasury term string in years, e.g. ``"9-Year 10-Month"`` -> 9.833.

    Weeks count as 7/364 years and days as 1/365. Missing or unparsable terms give NaN.
    """
    if not term or not isinstance(term, str):
        return float("nan")
    match = _TERM.fullmatch(term.strip())
    if match is None or not any(match.groups()):
        return float("nan")
    years, months, weeks, days = (int(g) if g else 0 for g in match.groups())
    return years + months / 12 + weeks * 7 / 364 + days / 365


def _fiscal_type(row: Mapping[str, Any]) -> SecurityType:
    if row.get("inflation_index_security") == "Yes":
        return SecurityType.TIPS
    if row.get("floating_rate") == "Yes":
        return SecurityType.FRN
    return SecurityType(str(row["security_type"]).lower())


_TAWS_TYPES: Final = {
    "Bill": SecurityType.BILL,
    "CMB": SecurityType.BILL,
    "Note": SecurityType.NOTE,
    "Bond": SecurityType.BOND,
    "TIPS": SecurityType.TIPS,
    "FRN": SecurityType.FRN,
}


def _null(value: Any) -> Any:
    return None if value in {None, "", "null"} else value


def _day(value: Any) -> pd.Timestamp | None:
    value = _null(value)
    return None if value is None else pd.Timestamp(str(value)[:10])


def _number(value: Any) -> float:
    value = _null(value)
    return float("nan") if value is None else float(value)


def _close_time(value: Any) -> str | None:
    """``HH:MM`` 24-hour New York time from ``01:00 PM``, ``1:00 PM`` or ``13:00:00``."""
    value = _null(value)
    if value is None:
        return None
    text = str(value).strip().upper()
    for fmt in ("%I:%M %p", "%I:%M:%S %p", "%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(text, fmt).strftime("%H:%M")
        except ValueError:
            continue
    msg = f"unparsable auction close time {value!r}"
    raise ValueError(msg)


def auctions_from_fiscal(records: Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    """Fiscal Data ``auctions_query`` records to one row per auction (see ``auction_frame``)."""
    rows = [
        {
            "cusip": r["cusip"],
            "auction_date": _day(r["auction_date"]),
            "security_type": _fiscal_type(r).value,
            "security_term": _null(r.get("security_term")),
            "original_security_term": _null(r.get("original_security_term"))
            or _null(r.get("security_term")),
            "reopening": r.get("reopening") == "Yes",
            "cash_management_bill": r.get("cash_management_bill_cmb") == "Yes",
            "announcement_date": _day(r.get("announcemt_date")),
            "close_time_et": _close_time(r.get("closing_time_comp")),
            "issue_date": _day(r.get("issue_date")),
            "original_issue_date": _day(r.get("original_issue_date")),
            "dated_date": _day(r.get("dated_date")),
            "original_dated_date": _day(r.get("original_dated_date")),
            "first_coupon_date": _day(r.get("first_int_payment_date")),
            "maturity": _day(r.get("maturity_date")),
            "call_date": _day(r.get("call_date")),
            "coupon_pct": _number(r.get("int_rate")),
            "high_yield_pct": _number(r.get("high_yield")),
            "offering_amt_usd": _number(r.get("offering_amt")),
            "total_accepted_usd": _number(r.get("total_accepted")),
            "source": "fiscaldata",
        }
        for r in records
    ]
    return auction_frame(rows)


def auctions_from_treasurydirect(records: Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    """TreasuryDirect ``TA_WS/securities/auctioned`` records to rows like the Fiscal Data ones."""
    rows = [
        {
            "cusip": r["cusip"],
            "auction_date": _day(r.get("auctionDate") or r.get("competitiveAuctionCloseDate")),
            "security_type": _TAWS_TYPES[str(r.get("type") or r["securityType"])].value,
            "security_term": _null(r.get("securityTerm")),
            "original_security_term": _null(r.get("originalSecurityTerm"))
            or _null(r.get("securityTerm")),
            "reopening": r.get("reopening") == "Yes",
            "cash_management_bill": r.get("cashManagementBill") == "Yes",
            "announcement_date": _day(r.get("announcementDate")),
            "close_time_et": _close_time(r.get("competitiveAuctionCloseTime")),
            "issue_date": _day(r.get("issueDate")),
            "original_issue_date": _day(r.get("originalIssueDate")),
            "dated_date": _day(r.get("datedDate")),
            "original_dated_date": _day(r.get("originalDatedDate")),
            "first_coupon_date": None,  # not in this endpoint
            "maturity": _day(r.get("maturityDate")),
            "call_date": _day(r.get("eligibleToCallDate")),
            "coupon_pct": _number(r.get("interestRate")),
            "high_yield_pct": _number(r.get("highYield")),
            "offering_amt_usd": _number(r.get("offeringAmount")),
            "total_accepted_usd": _number(r.get("totalParAwardedInsideOfOfferingAmount"))
            + _number(r.get("totalParAwardedOutsideOfOfferingAmount")),
            "source": "treasurydirect",
        }
        for r in records
    ]
    return auction_frame(rows)


_AUCTION_DATES: Final = (
    "auction_date",
    "announcement_date",
    "issue_date",
    "original_issue_date",
    "dated_date",
    "original_dated_date",
    "first_coupon_date",
    "maturity",
    "call_date",
)


def auction_frame(rows: Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    """Type and order auction rows; primary key ``(cusip, auction_date)``.

    Adds ``term_years`` (original term in years) and ``results_at_utc`` (competitive close
    plus two minutes, the earliest the result is public).

    Raises:
        ValueError: No rows, or a CUSIP and auction date without both values.
    """
    if not rows:
        msg = "no auction rows"
        raise ValueError(msg)
    frame = pd.DataFrame.from_records(list(rows))
    if frame[["cusip", "auction_date"]].isna().any(axis=None):
        msg = "auction rows need a CUSIP and an auction date"
        raise ValueError(msg)
    for column in _AUCTION_DATES:
        frame[column] = pd.to_datetime(frame[column]).astype("datetime64[ns]")
    close = pd.to_timedelta(frame["close_time_et"].fillna("13:00") + ":00")
    close_local = (frame["auction_date"] + close).dt.tz_localize(EASTERN)
    results = close_local.dt.tz_convert("UTC") + pd.Timedelta(minutes=2)
    return (
        frame.assign(
            term_years=frame["original_security_term"].map(term_years).astype("float64"),
            results_at_utc=results.where(frame["close_time_et"].notna()),
        )
        .astype({"cusip": "str", "security_type": "str", "source": "str", "reopening": "bool"})
        .sort_values(["auction_date", "cusip"], ignore_index=True)
    )


def merge_auction_sources(fiscal: pd.DataFrame, treasurydirect: pd.DataFrame) -> pd.DataFrame:
    """Fiscal Data auctions, gaps filled from TreasuryDirect, plus auctions it lacks yet.

    Fiscal Data values win; a value Fiscal Data leaves empty (for example the coupon of a
    recent auction) is taken from the TreasuryDirect row with the same key.

    Raises:
        ValueError: Either input repeats a ``(cusip, auction_date)`` key.
    """
    key = ["cusip", "auction_date"]
    for name, frame in (("Fiscal Data", fiscal), ("TreasuryDirect", treasurydirect)):
        if frame.duplicated(key).any():
            dupes = frame.loc[frame.duplicated(key, keep=False), key].head(4)
            msg = f"{name} repeats auction keys {dupes.to_dict('records')}"
            raise ValueError(msg)
    merged = fiscal.set_index(key).combine_first(treasurydirect.set_index(key))
    return (
        merged.reset_index()
        .loc[:, list(fiscal.columns)]
        .astype(fiscal.dtypes.to_dict())
        .sort_values(["auction_date", "cusip"], ignore_index=True)
    )


def securities_from_auctions(auctions: pd.DataFrame) -> pd.DataFrame:
    """One row per CUSIP from its auctions; primary key ``cusip``.

    Returns:
        ``security_type``, ``original_security_term``, ``term_years``, ``coupon_pct``,
        ``issue_date`` (original issue), ``dated_date``, ``first_coupon_date``, ``maturity``,
        ``call_date``, ``first_auction_date`` (the original auction), ``last_auction_date``,
        ``n_auctions``, ``n_reopenings`` and ``cash_management_bill``. Descriptive fields come
        from the first auction, except the coupon, which comes from the first auction that
        has one (a coupon is set at the original auction's results); bills get 0 and FRNs
        NaN (their rate resets).
    """
    ordered = auctions.sort_values(["cusip", "auction_date"])
    grouped = ordered.groupby("cusip", sort=True)
    first = grouped.first()  # first non-null value per column
    head = grouped.head(1).set_index("cusip")
    out = pd.DataFrame(
        {
            "security_type": head["security_type"],
            "original_security_term": head["original_security_term"],
            "term_years": head["term_years"],
            "coupon_pct": first["coupon_pct"].where(head["security_type"].ne("bill"), 0.0),
            "issue_date": head["original_issue_date"].fillna(head["issue_date"]),
            "dated_date": head["original_dated_date"].fillna(head["dated_date"]),
            "first_coupon_date": first["first_coupon_date"],
            "maturity": first["maturity"],
            "call_date": first["call_date"],
            "first_auction_date": head["auction_date"],
            "last_auction_date": grouped["auction_date"].max(),
            "n_auctions": grouped.size(),
            "n_reopenings": grouped["reopening"].sum(),
            "cash_management_bill": grouped["cash_management_bill"].any(),
        }
    )
    return out.reset_index().astype({"n_auctions": "int64", "n_reopenings": "int64"})


def securities(root: Path = SECURITIES_DIR) -> pd.DataFrame:
    """The security master (``cash/securities/securities.parquet``), one row per CUSIP.

    Coverage starts with the Fiscal Data auction history (1979); CUSIPs never auctioned in
    that history are absent. Use ``auctions()`` for auction times.
    """
    return pd.read_parquet(root / "securities.parquet")


def auctions(root: Path = SECURITIES_DIR) -> pd.DataFrame:
    """Every auction (``cash/securities/auctions.parquet``); primary key ``(cusip, auction_date)``.

    ``results_at_utc`` is when the result is public (competitive close plus two minutes).
    """
    return pd.read_parquet(root / "auctions.parquet")


def on_the_run_history(
    term: float,
    *,
    kind: SecurityType | str = SecurityType.NOTE,
    auction_table: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Every issue that became on-the-run for an original term, with its validity interval.

    The on-the-run issue of a term is the most recently auctioned new issue (reopenings do
    not start a new issue) of that original term, from its auction date. Notes and bonds are
    pooled for nominal coupons, so ``kind="note"`` and ``kind="bond"`` both mean
    "nominal fixed coupon"; ``"tips"`` and ``"frn"`` select those types, ``"bill"`` bills
    (cash management bills excluded).

    Args:
        term: Original term in years, matched after rounding (a 29-year 9-month bond counts as
            30); for bills use the week-based term in years, e.g. ``13 * 7 / 364``.
        kind: Security type family.
        auction_table: ``auctions()`` output; read from disk when None.

    Returns:
        Columns ``cusip``, ``auction_date`` (on-the-run from this date), ``until`` (the next
        new issue's auction date, exclusive; NaT for the current one) and
        ``results_at_utc``.

    Raises:
        ValueError: No issue matches.
    """
    table = auctions() if auction_table is None else auction_table
    family = SecurityType(kind)
    types = (
        {SecurityType.NOTE, SecurityType.BOND}
        if family in {SecurityType.NOTE, SecurityType.BOND}
        else {family}
    )
    rounding = 4 if family is SecurityType.BILL else 0
    matched = table["term_years"].round(rounding).eq(round(term, rounding))
    keep = (
        table["security_type"].isin({t.value for t in types})
        & ~table["reopening"]
        & matched
        & ~table["cash_management_bill"]
    )
    new_issues = (
        table.loc[keep, ["cusip", "auction_date", "results_at_utc"]]
        .sort_values("auction_date")
        .drop_duplicates("cusip")
        .reset_index(drop=True)
    )
    if new_issues.empty:
        msg = f"no new issues of {kind} with term {term} years"
        raise ValueError(msg)
    return new_issues.assign(until=new_issues["auction_date"].shift(-1)).loc[
        :, ["cusip", "auction_date", "until", "results_at_utc"]
    ]


def on_the_run(
    as_of: date | str | pd.Timestamp,
    term: float,
    *,
    kind: SecurityType | str = SecurityType.NOTE,
    auction_table: pd.DataFrame | None = None,
) -> str:
    """CUSIP of the on-the-run issue of ``term`` years on calendar date ``as_of``.

    Uses the auction date: on an auction day the new issue is already on the run (it trades
    when-issued before its issue date and may lack a FedInvest price until then).

    Raises:
        ValueError: No issue of that term had been auctioned by ``as_of``.
    """
    history = on_the_run_history(term, kind=kind, auction_table=auction_table)
    day = pd.Timestamp(as_of).tz_localize(None).normalize()
    eligible = history.loc[history["auction_date"].le(day)]
    if eligible.empty:
        msg = f"no {kind} of term {term} years auctioned by {day.date()}"
        raise ValueError(msg)
    return str(eligible["cusip"].iloc[-1])


def on_the_run_panel(
    dates: Iterable[pd.Timestamp],
    term: float,
    *,
    kind: SecurityType | str = SecurityType.NOTE,
    auction_table: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Vectorised ``on_the_run``: columns ``date`` and ``cusip`` (NaN before the first issue)."""
    history = on_the_run_history(term, kind=kind, auction_table=auction_table)
    left = pd.DataFrame({"date": pd.DatetimeIndex(sorted(set(dates))).astype("datetime64[ns]")})
    right = history.loc[:, ["auction_date", "cusip"]].astype({"auction_date": "datetime64[ns]"})
    return pd.merge_asof(left, right, left_on="date", right_on="auction_date").loc[
        :, ["date", "cusip"]
    ]


# ---------------------------------------------------------------------------------------------
# Checks used by the data report
# ---------------------------------------------------------------------------------------------


def yield_outliers(frame: pd.DataFrame, column: str, threshold_bp: float = 25.0) -> pd.DataFrame:
    """Rows whose yield is more than ``threshold_bp`` above both or below both neighbours.

    A steady move (above one neighbour, below the other) is not flagged. Neighbours are the
    CUSIP's previous and next rows with a finite yield in ``column`` (percent). Returns those
    rows with ``jump_prev_bp`` and ``jump_next_bp`` (this value minus each neighbour, bp).
    This is a full-sample check, not a causal filter.
    """
    data = frame.loc[np.isfinite(frame[column]), ["date", "cusip", "security_type", column]]
    data = data.sort_values(["cusip", "date"])
    by_cusip = data.groupby("cusip")[column]
    jump_prev = 100 * (data[column] - by_cusip.shift(1))
    jump_next = 100 * (data[column] - by_cusip.shift(-1))
    spike = np.sign(jump_prev) == np.sign(jump_next)
    flagged = spike & (jump_prev.abs() > threshold_bp) & (jump_next.abs() > threshold_bp)
    out: pd.DataFrame = data.assign(jump_prev_bp=jump_prev, jump_next_bp=jump_next).loc[flagged]
    return out


def gsw_par_yield_at(curve: pd.DataFrame, maturity_years: pd.Series) -> NDArray[np.float64]:
    """GSW par yield (percent) at fractional maturities, linear between published tenors.

    Args:
        curve: Rows of ``ustalpha.data.gsw.load_gsw_curve`` aligned with ``maturity_years``.
        maturity_years: Remaining maturity per row, 1 to 30 years; outside gives NaN.
    """
    par = curve.loc[:, [f"SVENPY{year:02d}" for year in range(1, 31)]].to_numpy(np.float64)
    years = np.asarray(maturity_years, dtype=np.float64)
    inside = (years >= 1) & (years <= 30)
    low = np.clip(np.floor(np.where(inside, years, 1.0)), 1, 29).astype(np.int64)
    frac = years - low
    rows = np.arange(len(par))
    value = par[rows, low - 1] * (1 - frac) + par[rows, low] * frac
    return np.where(inside, value, np.nan)


def snapshot_time_profile(
    cash: pd.DataFrame, futures: pd.DataFrame, *, min_days: int = 50
) -> pd.DataFrame:
    """How well daily cash yield changes match futures price changes at each clock time.

    For every New York clock time ``t`` (minute resolution, by bar end), the futures change
    is ``close(d, t) - close(d_prev, t)`` on the same contract, and the cash change is
    ``yield(d) - yield(d_prev)`` on the same CUSIP, where ``d_prev`` is the previous cash
    date. The clock time with the highest squared correlation estimates when the cash price
    was taken.

    Args:
        cash: Columns ``date`` (calendar date), ``cusip`` and ``yield_pct``.
        futures: Columns ``ts`` (UTC bar start), ``instrument_id`` and ``close``.
        min_days: Minimum day pairs for a clock time to be scored.

    Returns:
        One row per clock time: ``time_et`` (``HH:MM``), ``n_days``, ``corr`` and ``r2``.
    """
    cash = cash.sort_values("date").dropna(subset=["yield_pct"])
    same = cash["cusip"].eq(cash["cusip"].shift(1))
    changes = pd.DataFrame(
        {
            "date": cash["date"],
            "prev": cash["date"].shift(1),
            "dy": cash["yield_pct"].diff(),
        }
    ).loc[same]
    local = (futures["ts"] + pd.Timedelta(minutes=1)).dt.tz_convert(EASTERN)
    bars = pd.DataFrame(
        {
            "date": local.dt.tz_localize(None).dt.normalize().astype("datetime64[ns]"),
            "minute": local.dt.hour * 60 + local.dt.minute,
            "close": futures["close"].to_numpy(),
            "contract": futures["instrument_id"].astype("int64").to_numpy(),
        }
    )
    close = bars.pivot_table(index="date", columns="minute", values="close", aggfunc="last")
    contract = bars.pivot_table(index="date", columns="minute", values="contract", aggfunc="last")
    close_now = close.reindex(changes["date"]).to_numpy()
    close_prev = close.reindex(changes["prev"]).to_numpy()
    same_contract = (
        contract.reindex(changes["date"]).to_numpy() == contract.reindex(changes["prev"]).to_numpy()
    )
    df = np.where(same_contract, close_now - close_prev, np.nan)
    dy = changes["dy"].to_numpy()[:, None]
    ok = np.isfinite(df) & np.isfinite(dy)
    n = ok.sum(axis=0)
    x = np.where(ok, df, 0.0)
    y = np.where(ok, dy, 0.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        mx, my = x.sum(axis=0) / n, y.sum(axis=0) / n
        cov = (x * y).sum(axis=0) / n - mx * my
        vx = (x * x).sum(axis=0) / n - mx**2
        vy = (y * y).sum(axis=0) / n - my**2
        corr = cov / np.sqrt(vx * vy)
    minutes = close.columns.to_numpy()
    out = pd.DataFrame(
        {
            "time_et": [f"{m // 60:02d}:{m % 60:02d}" for m in minutes],
            "n_days": n,
            "corr": corr,
            "r2": corr**2,
        }
    )
    return out.loc[out["n_days"].ge(min_days)].reset_index(drop=True)
