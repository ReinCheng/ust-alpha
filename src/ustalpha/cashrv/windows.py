"""Cash lane sample boundaries and FedInvest calendar conventions."""

from collections.abc import Collection, Iterable
from datetime import date, timedelta
from functools import cache
from runpy import run_path
from typing import Final, cast
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.config import REPO_ROOT
from ustalpha.data import cash
from ustalpha.screen.windows import HoldoutSealedError, Sample, Window, check_day

NY: Final = ZoneInfo("America/New_York")
EARLY_CLOSES: Final = frozenset(
    date.fromisoformat(day)
    for day in (
        "2018-03-29",
        "2018-05-25",
        "2018-07-03",
        "2018-11-23",
        "2018-12-24",
        "2018-12-31",
        "2019-04-18",
        "2019-05-24",
        "2019-07-03",
        "2019-11-29",
        "2019-12-24",
        "2019-12-31",
        "2020-04-09",
        "2020-05-22",
        "2020-07-02",
        "2020-11-27",
        "2020-12-24",
        "2020-12-31",
        # 2021-2024: SIFMA 14:00 early closes (2021-2022 as used by batch 19c; 2023-2024 added
        # 2026-12-08 when the recent window opened; check against SIFMA before relying on them)
        "2021-04-01",
        "2021-05-28",
        "2021-07-02",
        "2021-11-26",
        "2021-12-23",
        "2021-12-31",
        "2022-04-14",
        "2022-05-27",
        "2022-07-01",
        "2022-11-25",
        "2022-12-23",
        "2022-12-30",
        "2023-04-06",
        "2023-05-26",
        "2023-07-03",
        "2023-11-24",
        "2023-12-22",
        "2023-12-29",
        "2024-03-28",
        "2024-05-24",
        "2024-07-03",
        "2024-11-29",
        "2024-12-24",
        "2024-12-31",
    )
)
WINDOWS: Final = {
    "development": Window(sample="development", start=date(2018, 1, 2), end=date(2020, 12, 31)),
    "validation": Window(sample="validation", start=date(2021, 1, 1), end=date(2022, 12, 31)),
    # opened for research by the owner, 2026-12-08; the cash holdout is now 2025-01-01 on
    "recent": Window(sample="recent", start=date(2023, 1, 1), end=date(2024, 12, 31)),
    # FedInvest history added by the owner, 2026-12-08; first read by the one-time OTRPRE-1 test
    # (research/signals/OTRPRE-1/PRESAMPLE.md)
    # The shared Window type names the three futures samples; the cash-only presample is cast.
    "presample": Window(
        sample=cast("Sample", "presample"), start=date(2011, 7, 1), end=date(2017, 12, 29)
    ),
}


def window(sample: str) -> Window:
    """Return the inclusive cash lane window for a named, unsealed sample."""
    if sample == "holdout":
        msg = "the 2025+ cash holdout is sealed"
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
            "issue_date",
            "announcement_date",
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


@cache
def _bond_holidays(start: date, end: date) -> frozenset[date]:
    script = REPO_ROOT / ".claude/skills/ust-market-microstructure/scripts/ust_micro.py"
    bond_holidays = run_path(str(script))["bond_holidays"]
    base = {day for year in range(start.year, end.year + 1) for day in bond_holidays(year)}
    observed = {
        day.date()
        for day in USFederalHolidayCalendar().holidays(start, end)
        if day.month in (10, 11)
    }
    return frozenset(base | observed)


def development_holidays() -> frozenset[date]:
    """Return full development closures from the FedInvest coverage audit."""
    return _bond_holidays(date(2018, 1, 1), date(2021, 1, 4)) | {date(2018, 12, 5)}


def market_closures(sample: str) -> frozenset[date]:
    """Return the full bond-market closures of a sample (audited list for development)."""
    if sample == "development":
        return development_holidays()
    start, end = resolve_range(sample)
    return _bond_holidays(start, end + timedelta(days=7))


def settlement_holidays(sessions: Collection[date], *, sample: str) -> frozenset[date]:
    """Return the audited or bond-market holidays for the sample's T+1 calendar."""
    start, end = resolve_range(sample)
    check_dates(sessions, sample)
    if sample == "development":
        return development_holidays()
    return _bond_holidays(start, end + timedelta(days=7)).difference(sessions)


def settle_days(days: Iterable[date], holidays: Collection[date]) -> pd.DatetimeIndex:
    """Return T+1 settlement dates on the supplied bond-market calendar."""
    labels = pd.DatetimeIndex(list(days)).as_unit("ns")
    # The NumPy weekmask applies the holiday calendar without a slow per-row DateOffset.
    settled = np.busday_offset(
        labels.to_numpy(dtype="datetime64[D]"),
        1,
        roll="backward",
        holidays=np.asarray(sorted(holidays), dtype="datetime64[D]"),
    )
    return pd.DatetimeIndex(settled).as_unit("ns")
