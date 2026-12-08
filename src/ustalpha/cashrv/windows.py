"""B18 sample boundaries and civil-date versus timestamp conventions."""

from collections.abc import Iterable
from datetime import date, timedelta
from typing import Final
from zoneinfo import ZoneInfo

import pandas as pd

from ustalpha.data import cash
from ustalpha.screen.windows import HoldoutSealedError, Window, check_day

NY: Final = ZoneInfo("America/New_York")
WINDOWS: Final = {
    "development": Window(sample="development", start=date(2018, 1, 2), end=date(2020, 12, 31)),
    "validation": Window(sample="validation", start=date(2021, 1, 1), end=date(2022, 12, 31)),
}


def window(sample: str) -> Window:
    """Return the inclusive cash lane window for a named, unsealed sample."""
    if sample == "holdout":
        msg = "the 2023+ cash holdout is sealed"
        raise HoldoutSealedError(msg)
    if sample not in WINDOWS:
        msg = f"unknown cash sample {sample!r}"
        raise ValueError(msg)
    return WINDOWS[sample]


def check_dates(days: Iterable[date], sample: str) -> None:
    """Reject price or decision dates outside the named cash lane window."""
    bounds = window(sample)
    labels = list(days)
    if not labels:
        return
    first, last = min(labels), max(labels)
    check_day(last, "cash sample date")
    if not (bounds.start <= first <= last <= bounds.end):
        msg = f"cash dates {first}..{last} are outside {sample} ({bounds.start}..{bounds.end})"
        raise ValueError(msg)


def resolve_range(
    sample: str, start: date | str | None = None, end: date | str | None = None
) -> tuple[date, date]:
    """Return inclusive query bounds, guarding both dates before any I/O."""
    bounds = window(sample)
    lo = (
        bounds.start
        if start is None
        else date.fromisoformat(start)
        if isinstance(start, str)
        else start
    )
    hi = bounds.end if end is None else date.fromisoformat(end) if isinstance(end, str) else end
    check_dates((lo, hi), sample)
    if lo > hi:
        msg = f"cash start {lo} is after end {hi}"
        raise ValueError(msg)
    return lo, hi


def ny_clock(days: Iterable[date], hour: int, minute: int = 0) -> pd.DatetimeIndex:
    """Return the specified New York wall clock time on each date, in UTC."""
    local = pd.DatetimeIndex(list(days)) + timedelta(hours=hour, minutes=minute)
    return local.tz_localize(NY).tz_convert("UTC")


def read_cash_prices(
    *, sample: str, start: date | str | None = None, end: date | str | None = None
) -> pd.DataFrame:
    """Read FedInvest clean prices per 100 par and release times for the sample."""
    lo, hi = resolve_range(sample, start, end)
    frame = cash.prices(lo, hi)
    check_dates(pd.DatetimeIndex(frame["date"]).date, sample)
    return frame


def read_auction_state(*, sample: str) -> pd.DataFrame:
    """Read auction identifiers known by sample end, including pre-window issue state."""
    _, end = resolve_range(sample)
    return pd.read_parquet(
        cash.SECURITIES_DIR / "auctions.parquet",
        columns=[
            "cusip",
            "auction_date",
            "security_type",
            "reopening",
            "cash_management_bill",
            "term_years",
            "results_at_utc",
        ],
        filters=[
            ("auction_date", "<=", pd.Timestamp(end)),
            ("security_type", "in", ["note", "bond"]),
        ],
    )
