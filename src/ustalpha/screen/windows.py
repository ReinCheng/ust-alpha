"""Sample windows of the slow-signal screen and the holdout guard.

Three samples exist (PROCESS sections 1 and 4; ``research/BOOK_2026-12-07.md`` section 2):

- ``development``: sessions 2010-06-07..2018-12-31;
- ``validation``: sessions 2019-01-01..2022-12-31;
- ``recent``: sessions 2023-01-01..2024-12-31, opened for research by the owner on 2026-12-08
  (it was part of the sealed holdout before that day).

Everything dated 2025-01-01 or later is the sealed holdout: no reader, engine or verdict function
of ``ustalpha.screen`` accepts or produces a row dated there (``HoldoutSealedError``). A development
run also refuses to read data past 2018-12-31, so later samples stay unread until asked for.
Inputs may start before a window (lookback); only the end is guarded.
"""

from dataclasses import dataclass
from datetime import date
from typing import Final, Literal, get_args

import pandas as pd

type Sample = Literal["development", "validation", "recent"]

HOLDOUT_START: Final = date(2025, 1, 1)  # moved from 2023-01-01 by the owner, 2026-12-08
DATA_START: Final = date(2010, 1, 1)  # earliest date any screen reader looks at (lookback)


class HoldoutSealedError(ValueError):
    """A request or a produced row is dated in the sealed holdout (2025-01-01 or later)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """One sample window: session dates ``start..end`` inclusive."""

    sample: Sample
    start: date
    end: date

    @property
    def years(self) -> float:
        """Length in years (365.25-day years, inclusive of both ends)."""
        return ((self.end - self.start).days + 1) / 365.25

    def contains(self, day: date) -> bool:
        """True when ``day`` lies inside the window."""
        return self.start <= day <= self.end

    def clip[T: (pd.DataFrame, pd.Series)](self, frame: T) -> T:
        """Rows of a date- or timestamp-indexed frame dated inside the window (New York dates)."""
        days = index_dates(frame.index)
        keep = (days >= self.start) & (days <= self.end)
        return frame.loc[keep]


WINDOWS: Final[dict[str, Window]] = {
    "development": Window(sample="development", start=date(2010, 6, 7), end=date(2018, 12, 31)),
    "validation": Window(sample="validation", start=date(2019, 1, 1), end=date(2022, 12, 31)),
    "recent": Window(sample="recent", start=date(2023, 1, 1), end=date(2024, 12, 31)),
}
SAMPLES: Final[tuple[str, ...]] = get_args(Sample.__value__)


def window(sample: str) -> Window:
    """The window of ``sample`` (``"development"`` or ``"validation"``).

    Raises:
        ValueError: unknown sample (the holdout is never a sample of this package).
    """
    try:
        return WINDOWS[sample]
    except KeyError:
        msg = f"sample must be one of {SAMPLES}, got {sample!r} (the 2025+ holdout is sealed)"
        raise ValueError(msg) from None


def check_day(day: date, what: str = "row") -> None:
    """Raise ``HoldoutSealedError`` when ``day`` is in the sealed holdout."""
    if day >= HOLDOUT_START:
        msg = f"{what} dated {day} is in the sealed holdout (>= {HOLDOUT_START})"
        raise HoldoutSealedError(msg)


def check_read(end: date, sample: str) -> Window:
    """Validate the last date a reader may return for ``sample``; returns the window.

    Raises:
        HoldoutSealedError: ``end`` is 2025-01-01 or later.
        ValueError: ``end`` is after the sample's window (e.g. a development run reading 2019).
    """
    w = window(sample)
    check_day(end, "requested end")
    if end > w.end:
        msg = f"{sample} reads end at {w.end}; requested end {end} (pass a later sample)"
        raise ValueError(msg)
    return w


def resolve_range(
    start: date | str | None, end: date | str | None, sample: str
) -> tuple[date, date]:
    """Start and end dates of a reader call: defaults ``DATA_START`` and the sample's end."""
    w = window(sample)
    s = DATA_START if start is None else pd.Timestamp(start).date()
    e = w.end if end is None else pd.Timestamp(end).date()
    check_read(e, sample)
    if s > e:
        msg = f"start {s} is after end {e}"
        raise ValueError(msg)
    return s, e


def index_dates(index: pd.Index) -> pd.Index:
    """Dates of an index: dates as they are, tz-aware timestamps as New York calendar dates.

    Raises:
        ValueError: a naive timestamp with a time of day (ambiguous clock).
    """
    if isinstance(index, pd.DatetimeIndex):
        if index.tz is None:
            if not (index == index.normalize()).all():
                msg = "naive timestamps with a time of day are ambiguous; make them tz-aware"
                raise ValueError(msg)
            return pd.Index(index.date)
        return pd.Index(index.tz_convert("America/New_York").date)
    return pd.Index([pd.Timestamp(v).date() for v in index])
