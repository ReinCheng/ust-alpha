# ruff: noqa: PLR0915
"""CLOCKWF-2 screen H (b44h): the frozen CLOCKWF-1 machine with the batch-44 lists.

Binding text: ``research/signals/L0/batch_2026-12-09_b44_clockwf2.md`` (pre-registration). The
machine is ``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` (sha256 ``8a0b623d...``),
copied here unchanged except for its lists: the added clocks, instruments and windows of the
pre-registration (``CLOCKS``, ``INSTRUMENTS``, ``WINDOWS``; the CLOCKWF-1 lists are kept as
``LISTS_V1`` and run through the same code as a reproduction). Rulings for the added lists are
``RULINGS_B44H``. Run from the repo root::

    uv run --locked python research/signals/L0/claude/b44h/run_b44h.py --counts-only
    uv run --locked python research/signals/L0/claude/b44h/run_b44h.py

Test years 2013-2024 only; every input is cut at 2024-12-31 and any later test year is refused
(no post-pass read in this batch). Writes ``results.json`` (aggregates only: no price level, no
trade ledger, no cost parameter); ``--counts-only`` writes ``counts.json`` (event counts per clock
and year, no return computed).
"""

import argparse
import hashlib
import itertools
import json
import math
import re
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Final

import duckdb
import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.data.positioning import cot_release_date
from ustalpha.data.stir_strip import read_stir_strip
from ustalpha.eval import desk_cost
from ustalpha.screen import marks
from ustalpha.screen.verdict import newey_west_t
from ustalpha.studies.roll2 import first_notice_day

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]
type Lag = int | str

OUT: Final = Path(__file__).resolve().parent
CARD: Final = "CLOCKWF-2"
CARD_V1: Final = "CLOCKWF-1"
OUT_DEFAULT: Final = "results.json"
OUT_COUNTS: Final = "counts.json"
SEAL_END: Final = date(2024, 12, 31)  # last date this batch may read (seal 2025-01-01)
LAST_SEALED_YEAR: Final = 2024
FIRST_TEST_YEAR: Final = 2013
FIRST_DATA_YEAR: Final = 2010
DEFAULT_YEARS: Final = tuple(range(2013, 2025))
PERIODS: Final[dict[str, tuple[int, int]]] = {
    "2013-2018": (2013, 2018),
    "2019-2024": (2019, 2024),
}
DECISION: Final = "2019-2024"
K_DV01: Final = desk_cost.DECISION_K
T_MIN: Final = 2.5
MIN_TRAIN: Final = 30
PRIMARY_LAG: Final[Lag] = "auto"  # training NW lag (ruling 5)
VARIANT_LAG: Final[Lag] = 10  # reported only
BOOK_NW_LAG: Final = 10  # book NW t on the daily net (ruling 8)
N_PLACEBO: Final = 200
SEED: Final = 20261209
ANNUAL: Final = 252.0
OPS_FROM: Final = date(2024, 5, 1)
STIR_SWITCH: Final = marks.STIR_SWITCH
PACKS: Final[dict[str, tuple[int, int]]] = {"PACK": (5, 8), "WHITE": (1, 4), "GREEN": (9, 12)}
# CLOCKWF-1 H1 gates (reproduction only)
PASS_SHARPE: Final = 0.7
PASS_T: Final = 2.0
PASS_YEARS: Final = 4
PASS_PLACEBO_PCT: Final = 95.0
# CLOCKWF-2 gates (batch 44 pass rule)
PASS2_SHARPE: Final = 1.2
PASS2_T: Final = 2.5
PASS2_YEARS: Final = 5
CLOCKWF1_DECISION_SHARPE: Final = 1.04  # the pre-registration's comparison value
FOMC_MINUTES_MIN: Final = 14 * 60
CLAIMS_MIN: Final = 8 * 60 + 30
COT_MIN: Final = 15 * 60 + 30
BILL_DEFAULT_CLOSE: Final = "11:30"
MARK_MIN: Final = 900  # 15:00 New York, minutes after midnight
DAY: Final = 2000  # time code = session index * DAY + minute of the New York day
KIND_MM, KIND_PRE, KIND_POST = 0, 1, 2

TREASURY: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
BASES: Final = (*TREASURY, *PACKS)
BASE_INDEX: Final = {b: i for i, b in enumerate(BASES)}
type Legs = tuple[tuple[str, float], ...]
INSTRUMENTS_V1: Final[dict[str, Legs]] = {
    **{r: ((r, 1.0),) for r in TREASURY},
    "ZT/ZF": (("ZT", 0.5), ("ZF", -0.5)),
    "ZF/ZN": (("ZF", 0.5), ("ZN", -0.5)),
    "ZN/ZB": (("ZN", 0.5), ("ZB", -0.5)),
    "ZB/UB": (("ZB", 0.5), ("UB", -0.5)),
    "ZT/ZN": (("ZT", 0.5), ("ZN", -0.5)),
    "PACK": (("PACK", 1.0),),
}
INSTRUMENTS: Final[dict[str, Legs]] = {
    **INSTRUMENTS_V1,
    "ZN/UB": (("ZN", 0.5), ("UB", -0.5)),
    "ZT/ZF/ZN": (("ZT", 0.25), ("ZF", -0.5), ("ZN", 0.25)),
    "ZF/ZN/ZB": (("ZF", 0.25), ("ZN", -0.5), ("ZB", 0.25)),
    "WHITE": (("WHITE", 1.0),),
    "GREEN": (("GREEN", 1.0),),
}
WINDOWS_V1: Final = ("W1", "W2", "W3", "W4")
WINDOWS: Final = ("W0", *WINDOWS_V1, "W5")
AUCTION_TENORS: Final = {
    "auc_2y": "2-Year",
    "auc_3y": "3-Year",
    "auc_5y": "5-Year",
    "auc_7y": "7-Year",
    "auc_10y": "10-Year",
    "auc_20y": "20-Year",
    "auc_30y": "30-Year",
}
TIPS_TENORS: Final = {"auc_tips5": "5-Year", "auc_tips10": "10-Year", "auc_tips30": "30-Year"}
BILL_CLOCKS: Final = {
    "bill_short": ("4-Week", "6-Week", "8-Week"),
    "bill_13_26": ("13-Week", "26-Week"),
    "bill_52w": ("52-Week",),
}
CLOCKS_V1: Final = (
    "month_end",
    "quarter_end",
    "coupon15",
    "fomc_statement",
    "fomc_minutes",
    "nfp",
    "cpi",
    "ppi",
    "eci_import",
    "ism_mfg",
    "ism_svc",
    "cb_conf",
    *AUCTION_TENORS,
    "auc_tips",
    "refunding",
)
REPLACED: Final = frozenset({"fomc_statement", "auc_tips"})  # split into the clocks below
ADDED_CLOCKS: Final = (
    "first_session",
    "fomc_sep",
    "fomc_nonsep",
    "fomc_blackout",
    "claims",
    *TIPS_TENORS,
    *BILL_CLOCKS,
    "frn",
    "fnd",
    "cot",
)
CLOCKS: Final = (*(c for c in CLOCKS_V1 if c not in REPLACED), *ADDED_CLOCKS)
UNTIMED: Final = frozenset(
    {"month_end", "quarter_end", "coupon15", "first_session", "fomc_blackout", "fnd"}
)
BOOKS: Final[dict[str, frozenset[str]]] = {
    "full": frozenset(),
    "ex_month_end": frozenset({"month_end"}),
    "ex_month_quarter_end": frozenset({"month_end", "quarter_end"}),
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Lists:
    """The lists the machine chooses from: clocks (in selection order), windows, instruments."""

    name: str
    clocks: tuple[str, ...]
    windows: tuple[str, ...]
    instruments: tuple[str, ...]


LISTS_V1: Final = Lists(
    name=CARD_V1, clocks=CLOCKS_V1, windows=WINDOWS_V1, instruments=tuple(INSTRUMENTS_V1)
)
LISTS_V2: Final = Lists(name=CARD, clocks=CLOCKS, windows=WINDOWS, instruments=tuple(INSTRUMENTS))


def is_new_cell(clock: str, window: str, instrument: str) -> bool:
    """A cell CLOCKWF-1 could not hold: a new clock, window or instrument."""
    return clock not in CLOCKS_V1 or window not in WINDOWS_V1 or instrument not in INSTRUMENTS_V1


def is_new_strict(clock: str, window: str, instrument: str) -> bool:
    """New cells, counting the SEP / non-SEP and TIPS-by-tenor splits as old clocks."""
    split = clock in {"fomc_sep", "fomc_nonsep", *TIPS_TENORS}
    return (not split and clock not in CLOCKS_V1) or (
        window not in WINDOWS_V1 or instrument not in INSTRUMENTS_V1
    )


RULINGS: Final = (
    "1 Clocks: all 21 clocks the card lists (its '20' is a miscount); W3 does not exist for the "
    "untimed month-end, quarter-end and 15th clocks: 972 cells. Calendars as screens A and B "
    "(identical event sessions): FOMC statements of fomc_dates.csv with fomc_events.csv times; "
    "minutes at 14:00; BLS 08:30 file (ECI and import prices one clock); 10:00 file; nominal "
    "auctions by original term (not TIPS, not FRN), TIPS one clock, closing_time_comp; refunding "
    "statement time (2013-Q1 'NOT STATED' = 09:00). Sessions = days with a ZN 15:00 mark; a clock "
    "date without one is dropped.",
    "2 Windows: W1 mark D-3 to mark D-1; W2 mark D-1 to the price one minute before the event "
    "(last close of bars starting T-60..T-2; screen B), untimed clocks mark D-1 to mark D; W3 "
    "from the first price after the release minute (close of the first bar starting T..T+29) "
    "to mark D; W4 mark D to mark D+2. Marks = the harness 15:00 New York marks "
    "(ustalpha.screen.marks).",
    "3 Instruments: ZT, ZF, ZN, TN (from 2016-01-11), ZB, UB outrights (+1 = USD 3k DV01 unit, "
    "GSW DV01 at entry); DV01-neutral pairs 0.5 unit long / 0.5 short; red pack = GE/SR3 positions "
    "5-8 (harness stir_pack_marks; legs fixed at entry; leg minute bars for W2/W3).",
    "4 Costs: desk-v1 per order at USD 3k DV01 (ustalpha.eval.desk_cost) for Treasury legs, "
    "tick-v1 for the pack; never written. Training uses each cell's unnetted entry + exit + "
    "roll cost; the book nets orders of the same contract at the same minute before cost.",
    "5 Training statistic: direction = sign of the training mean gross; net = direction x gross - "
    "cost; eligible when n >= 30, Newey-West t of that net >= 2.5 with the AUTOMATIC lag "
    "floor(4 (n/100)^(2/9)) (desk_cost.nw_t), and the net mean > 0 in both halves (first "
    "floor(n/2) events, rest). The card does not fix the lag; this ruling was written after both "
    "screens were known (RECON.md). A fixed-lag-10 variant is reported, never deciding.",
    "6 Walk-forward: training for test year Y = valid events whose exit session is before 1 "
    "January Y; an event is traded in the test year of its entry session; per clock the "
    "eligible cell with the highest training t is held (at most 21 cells).",
    "7 Size (screen A's rule): equal risk, weight = r_Y / sd, sd = training sd of net per event; "
    "one common scale r_Y per test year = min over held cells of sd / c, c = the most events of "
    "that cell open at one time in the year, so no clock ever holds more than one USD 3k unit of "
    "summed absolute DV01 and every held cell has equal risk. Overlapping events are scaled, not "
    "skipped. No per-cell cap.",
    "8 Book: daily net ledger on every session (flat = 0), Sharpe = mean / sd x sqrt(252), NW t of "
    "the daily net at lag 10 (harness L0 convention; the automatic-lag t is reported), a year is "
    "positive when its summed net > 0. A December event whose exit falls after the last loaded "
    "session is not traded.",
    "9 OPS-1 footprint (configs/holdouts.toml [ops1]): a Treasury-futures event whose holding "
    "interval overlaps [15:00 mark of the session before a buyback operation, operation close] "
    "for an operation from 2024-05-01 is not traded (all roots; the pack is outside the "
    "footprint). Applied in every run, the post-pass read included.",
    "10 Month-end: the ex-month-end book drops the month-end clock's cells (sizes unchanged); a "
    "book without month-end and quarter-end is also reported.",
    "11 Placebo: 200 fake calendars (seed 20261209 + k): per clock and year the real count per "
    "weekday drawn without replacement from sessions that are no clock's real date and lie at "
    "least 3 sessions from either end of the data (other weekdays of the year if a pool is short); "
    "timed clocks keep the year's real release times, shuffled. Same machine (primary lag). "
    "Percentile = share of placebo Sharpes below the real one (ties half).",
    "12 Pass (H1, decision 2019-2024): Sharpe >= 0.7, NW t >= 2, >= 4 of 6 years positive, above "
    "the placebo's 95th percentile; the ex-month-end book reported beside it.",
    "13 Seal: the default run reads through 2024-12-31 only (public screen readers, sample "
    "'recent'; every input is cut and guard() raises on a later row). --post-pass-read is the "
    "card's single frozen read: loading ends 2026-11-30, test years may include 2025 and 2026, "
    "training is everything before each test year, output goes to a separate file.",
)

RULINGS_B44H: Final = (
    "B1 Lists: CLOCKWF-2 = CLOCKWF-1's 21 clocks without the pooled FOMC-statement and pooled TIPS "
    "clocks (each split, below) plus 14 added clocks = 33 clocks; windows W0 (mark D-5 to mark "
    "D-3), W1-W4 as frozen, W5 (mark D+2 to mark D+5); 17 instruments (CLOCKWF-1's 12, ZN/UB, "
    "flies ZT/ZF/ZN and ZF/ZN/ZB, white and green packs). The machine (rulings 2-11) is unchanged; "
    "CLOCKWF-1's lists run through this code as a reproduction.",
    "B2 FOMC SEP: the scheduled statements of CLOCKWF-1's clock (fomc_dates.csv kind 'statement' "
    "with an fomc_events.csv time) whose date is a release_date of sep_medians.csv (2012-01-25 on) "
    "form fomc_sep; the other statements form fomc_nonsep. The pooled clock is replaced (the "
    "pre-registration makes SEP statements 'a separate clock from non-SEP statements'). The 2011 "
    "press-conference meetings are non-SEP because the file starts in 2012.",
    "B3 TIPS: inflation-indexed auctions of treasury_auctions_notes_bonds.csv split by "
    "original_security_term 5-, 10- and 30-Year (reopenings keep the original term; 20-year TIPS "
    "ended in 2009), closing_time_comp; they replace the pooled TIPS clock.",
    "B4 Bills and FRN: data/cash/securities/auctions.parquet (read with SQL cut at 2024-12-31), "
    "cash-management bills excluded. The auction's own term is security_term (the file's "
    "original_security_term is the CUSIP's first term: most 4-, 13- and 8-week auctions reopen "
    "longer CUSIPs). bill_short = 4-, 6- and 8-Week (the file has no 6-week auction before 2025); "
    "bill_13_26 = 13- and 26-Week; bill_52w = 52-Week; 17-week bills are in no list; frn = "
    "security_type 'frn'. One event per date; release minute = the earliest close_time_et of that "
    "date's auctions of the clock, 11:30 when missing.",
    "B5 Claims: every Thursday at 08:30; when the Thursday is a federal holiday (pandas "
    "USFederalHolidayCalendar, observed dates; Juneteenth from 2021, Columbus and Veterans Day "
    "included) the Wednesday before. Days with an 08:30 BLS release are kept.",
    "B6 First session: the first master session of each calendar month (untimed).",
    "B7 FOMC blackout: for each scheduled statement of B2, the meeting starts on the statement "
    "date (one-day meeting) or the day before (two-day meeting, from the meeting label in "
    "fomc_dates.csv); the blackout starts the second Saturday before the meeting starts (Fed "
    "policy on external communications); the event is the first master session after that "
    "Saturday (untimed). The rule is applied to every year 2010-2024. Unscheduled meetings have "
    "no blackout.",
    "B8 First notice day: of each quarterly Treasury contract, the last CBOT business day of the "
    "month before the delivery month (CME rule; ustalpha.studies.roll2.first_notice_day), untimed. "
    "It always falls on the last business day of February, May, August or November, so the clock "
    "is a quarterly subset of the month-end sessions; kept because it is listed.",
    "B9 COT: release dates from the as-of dates of the CFTC TFF futures-only reports on disk "
    "(data/positioning/cftc_tff, report dates to 2024-12-31) with "
    "ustalpha.data.positioning.cot_release_date: the Friday of the as-of week, or the next federal "
    "business day when a federal holiday falls after the as-of date through that Friday (the "
    "library matches the CFTC 2026 schedule; older schedules were not checked); 15:30. Reports in "
    "the 2013 and 2018-19 shutdown backlogs have only an estimated release date and are dropped; "
    "a release after 2024-12-31 is not loaded.",
    "B10 Dates without a master session (no ZN 15:00 mark) are dropped (ruling 1), counted per "
    "clock. W3 is undefined for a release after the 15:00 mark (COT at 15:30: the interval from "
    "the minute after the release to mark D is empty), as for untimed clocks; COT's W2 runs from "
    "mark D-1 to 15:29 on D.",
    "B11 Instruments: flies DV01 1:-2:1 as 0.25 / -0.5 / 0.25 unit (summed absolute DV01 one unit, "
    "as the pairs' 0.5 / 0.5); ZN/UB 0.5 / -0.5; white (forward positions 1-4) and green (9-12) "
    "packs built exactly as the red pack (harness stir_pack_marks, GE then SR3, legs fixed at "
    "entry, leg minute bars, tick-v1). The OPS-1 footprint covers Treasury futures only, so no "
    "pack is excluded by it.",
    "B12 New-only book: the CLOCKWF-2 book restricted to its held cells whose clock, window or "
    "instrument is outside CLOCKWF-1's lists, at the same sizes (the split clocks count as new). "
    "A strict variant counting the split clocks as old is reported.",
    "B13 Pass (decision 2019-2024): CLOCKWF-2 Sharpe >= 1.2, NW t (lag 10) >= 2.5, >= 5 of 6 years "
    "positive, above the 95th percentile of 200 placebo calendars through the same machine; "
    "incremental: Sharpe above CLOCKWF-1's 1.04 and the new-only book's 2019-2024 net positive; "
    "gate 3 (both builds agree) is judged against screen G.",
    "B14 Placebo: frozen ruling 11 on the CLOCKWF-2 clock set. The weekly clocks leave few "
    "sessions that are no clock's real date, so many fake dates come from other weekdays and a "
    "fake clock has fewer events when a year's free pool is short; the fake event count is "
    "reported.",
    "B15 Seal: every input cut at 2024-12-31 (SQL filters for parquet, calendar files cut on "
    "load), guard() raises on a later row, any test year after 2024 is refused; no post-pass read.",
)

LOADED: dict[str, str] = {}


class SealError(ValueError):
    """An input row is dated after the run's last readable date."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RunConfig:
    """Test years and the last readable date of one run."""

    test_years: tuple[int, ...]
    data_end: date
    out_name: str


def parse_years(text: str) -> tuple[int, ...]:
    """Years from ``'2013-2024'`` or ``'2019,2021'`` (ranges inclusive), ascending and unique."""
    years: set[int] = set()
    for part in text.split(","):
        p = part.strip()
        if "-" in p:
            a, b = (int(x) for x in p.split("-"))
            years.update(range(a, b + 1))
        elif p:
            years.add(int(p))
    return tuple(sorted(years))


def make_config(test_years: Sequence[int] | None) -> RunConfig:
    """Validate the request: test years 2013-2024 only (no post-pass read in batch 44).

    Raises:
        ValueError: a year after 2024, a year before 2013, or no year.
    """
    years = tuple(sorted(set(test_years))) if test_years else DEFAULT_YEARS
    if not years:
        msg = "no test year requested"
        raise ValueError(msg)
    if years[0] < FIRST_TEST_YEAR:
        msg = f"test years start in {FIRST_TEST_YEAR} (three training years); got {years[0]}"
        raise ValueError(msg)
    if years[-1] > LAST_SEALED_YEAR:
        msg = (
            f"test year {years[-1]} is after {LAST_SEALED_YEAR}: sealed. Batch 44 has no "
            "post-pass read"
        )
        raise ValueError(msg)
    return RunConfig(test_years=years, data_end=SEAL_END, out_name=OUT_DEFAULT)


def guard(name: str, days: Iterable[Any], end: date) -> None:
    """Raise ``SealError`` on any date after ``end``; record the latest date seen per input."""
    vals = [pd.Timestamp(d).date() for d in days if not pd.isna(d)]
    if not vals:
        msg = f"{name}: no dated rows"
        raise ValueError(msg)
    latest = max(vals)
    if latest > end:
        msg = f"{name}: row dated {latest} is after the last readable date {end}"
        raise SealError(msg)
    prev = LOADED.get(name)
    LOADED[name] = max(prev, latest.isoformat()) if prev else latest.isoformat()


# ------------------------------------------------------------------ calendar, slots and clocks


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Master sessions (days with a ZN 15:00 mark), ascending."""

    days: tuple[date, ...]
    year: IntArray
    month: IntArray
    weekday: IntArray
    pos: dict[date, int] = field(repr=False)

    @property
    def n(self) -> int:
        """Number of sessions."""
        return len(self.days)


def make_calendar(days: Sequence[date]) -> Calendar:
    """Calendar from ascending unique session dates."""
    ds = tuple(days)
    if any(b <= a for a, b in itertools.pairwise(ds)):
        msg = "sessions must be ascending and unique"
        raise ValueError(msg)
    return Calendar(
        days=ds,
        year=np.array([d.year for d in ds], dtype=np.int64),
        month=np.array([d.year * 12 + d.month - 1 for d in ds], dtype=np.int64),
        weekday=np.array([d.weekday() for d in ds], dtype=np.int64),
        pos={d: i for i, d in enumerate(ds)},
    )


@dataclass(frozen=True, slots=True)
class Slots:
    """Release minutes (New York minute of day) of the timed clocks, ascending."""

    minutes: tuple[int, ...]

    @property
    def index(self) -> dict[int, int]:
        """Minute -> slot index."""
        return {m: i for i, m in enumerate(self.minutes)}

    @property
    def array(self) -> IntArray:
        """Minutes as an array."""
        return np.array(self.minutes, dtype=np.int64)


@dataclass(frozen=True, slots=True, kw_only=True)
class Clock:
    """Event sessions of one clock (ascending) and the release-time slot (-1 = untimed)."""

    name: str
    d: IntArray
    slot: IntArray

    @property
    def timed(self) -> bool:
        """True when the clock has a release minute."""
        return bool(len(self.slot)) and bool((self.slot >= 0).all())


def month_end_sessions(cal: Calendar) -> IntArray:
    """Index of the last session of each calendar month."""
    return np.flatnonzero(np.r_[cal.month[1:] != cal.month[:-1], True]).astype(np.int64)


def quarter_end_sessions(cal: Calendar) -> IntArray:
    """Month-end sessions of March, June, September and December."""
    me = month_end_sessions(cal)
    return me[(cal.month[me] % 12) % 3 == 2]


def coupon15_sessions(cal: Calendar) -> IntArray:
    """First session on or after the 15th of each month (inside that month)."""
    out: list[int] = []
    seen: set[int] = set()
    for i, d in enumerate(cal.days):
        if d.day >= 15 and int(cal.month[i]) not in seen:
            seen.add(int(cal.month[i]))
            out.append(i)
    return np.array(out, dtype=np.int64)


def _hhmm(text: str) -> int:
    t = text.strip().upper()
    if t.endswith(("AM", "PM")):
        hm, ampm = t[:-2].strip(), t[-2:]
        h, m = (int(x) for x in hm.split(":"))
        return (h % 12 + (12 if ampm == "PM" else 0)) * 60 + m
    h, m = (int(x) for x in t.split(":"))
    return h * 60 + m


def _csv(path: Path, date_col: str, end: date) -> pd.DataFrame:
    df = pd.read_csv(path, comment="#", dtype=str)
    df[date_col] = pd.to_datetime(df[date_col]).dt.date
    df = df.loc[df[date_col] <= end].reset_index(drop=True)
    guard(f"calendar:{path.name}", df[date_col], end)
    return df


type RawClocks = dict[str, tuple[list[date], list[int]]]


DROPPED_STATEMENTS: list[object] = []


def raw_calendars(root: Path, end: date) -> RawClocks:
    """Dated, timed events of every file- or rule-based timed clock (both lists), cut at ``end``."""
    out: RawClocks = {}
    cal_dir, ev_dir = root / "configs" / "calendars", root / "configs" / "events"
    fd = _csv(cal_dir / "fomc_dates.csv", "date", end)
    fe = _csv(cal_dir / "fomc_events.csv", "date", end)
    times = dict(zip(fe["date"], fe["statement_et"], strict=True))
    st = fd.loc[fd["kind"].eq("statement"), "date"].tolist()
    missing = [d for d in st if d not in times]
    # Amendment 2 (2026-12-09): a "statement" with no meeting time (2025-08-22, the revised
    # longer-run framework statement, no policy meeting) is not a policy-statement clock event.
    DROPPED_STATEMENTS.extend(missing)
    st = [d for d in st if d in times]
    out["fomc_statement"] = (st, [_hhmm(times[d]) for d in st])
    mins = fd.loc[fd["kind"].eq("minutes"), "date"].tolist()
    out["fomc_minutes"] = (mins, [FOMC_MINUTES_MIN] * len(mins))
    bls = _csv(ev_dir / "us_bls_0830_2009_2026.csv", "date", end)
    for clock, events in (
        ("nfp", ("empsit",)),
        ("cpi", ("cpi",)),
        ("ppi", ("ppi",)),
        ("eci_import", ("eci", "ximpim")),
    ):
        sub = bls.loc[bls["event"].isin(events)].sort_values("date")
        out[clock] = (sub["date"].tolist(), [_hhmm(t) for t in sub["time_et"]])
    ten = _csv(ev_dir / "us_1000_rule_releases.csv", "date", end)
    for clock in ("ism_mfg", "ism_svc", "cb_conf"):
        sub = ten.loc[ten["event"].eq(clock)].sort_values("date")
        out[clock] = (sub["date"].tolist(), [_hhmm(t) for t in sub["time_et"]])
    auc = _csv(cal_dir / "treasury_auctions_notes_bonds.csv", "auction_date", end)
    nominal = auc.loc[auc["inflation_index_security"].eq("No") & auc["floating_rate"].eq("No")]
    for clock, term in AUCTION_TENORS.items():
        sub = nominal.loc[nominal["original_security_term"].eq(term)].sort_values("auction_date")
        out[clock] = (sub["auction_date"].tolist(), [_hhmm(t) for t in sub["closing_time_comp"]])
    tips = auc.loc[auc["inflation_index_security"].eq("Yes")].sort_values("auction_date")
    out["auc_tips"] = (tips["auction_date"].tolist(), [_hhmm(t) for t in tips["closing_time_comp"]])
    ref = _csv(cal_dir / "treasury_refunding.csv", "statement_date", end)
    ref = ref.sort_values("statement_date")
    rt = ["09:00" if t.strip().upper() == "NOT STATED" else t for t in ref["statement_time_et"]]
    out["refunding"] = (ref["statement_date"].tolist(), [_hhmm(t) for t in rt])
    # ---- batch 44 additions (RULINGS_B44H)
    sep_days = set(_csv(cal_dir / "sep_medians.csv", "release_date", end)["release_date"])
    sep = [d for d in st if d in sep_days]
    nonsep = [d for d in st if d not in sep_days]
    out["fomc_sep"] = (sep, [_hhmm(times[d]) for d in sep])
    out["fomc_nonsep"] = (nonsep, [_hhmm(times[d]) for d in nonsep])
    for clock, term in TIPS_TENORS.items():
        sub = tips.loc[tips["original_security_term"].eq(term)]
        out[clock] = (sub["auction_date"].tolist(), [_hhmm(t) for t in sub["closing_time_comp"]])
    out.update(bill_frn_calendars(DATA_DIR / "cash" / "securities" / "auctions.parquet", end))
    claims = claims_dates(date(FIRST_DATA_YEAR, 1, 1), end)
    out["claims"] = (claims, [CLAIMS_MIN] * len(claims))
    cot = cot_dates(DATA_DIR / "positioning" / "cftc_tff", end)
    out["cot"] = (cot, [COT_MIN] * len(cot))
    return out


def _earliest_per_date(df: pd.DataFrame) -> tuple[list[date], list[int]]:
    """One event per auction date at the earliest close time of that date (11:30 if missing)."""
    if df.empty:
        return [], []
    mins = df["close_time_et"].fillna(BILL_DEFAULT_CLOSE).map(_hhmm)
    first = df.assign(m=mins).groupby("auction_date")["m"].min().sort_index()
    return first.index.tolist(), [int(m) for m in first]


def bill_frn_calendars(path: Path, end: date) -> RawClocks:
    """Bill clocks by the auction's own term (``security_term``) and the FRN clock (B4)."""
    with _connect() as con:
        df = con.execute(
            "SELECT CAST(auction_date AS DATE) AS auction_date, security_type, security_term, "
            "close_time_et FROM read_parquet($p) WHERE auction_date < $cut "
            "AND auction_date >= $start AND security_type IN ('bill', 'frn') "
            "AND NOT coalesce(cash_management_bill, false)",
            {"p": str(path), "cut": end + timedelta(days=1), "start": date(FIRST_DATA_YEAR, 1, 1)},
        ).df()
    df["auction_date"] = pd.to_datetime(df["auction_date"]).dt.date
    guard("auctions.parquet", df["auction_date"], end)
    out: RawClocks = {}
    bills = df.loc[df["security_type"].eq("bill")]
    for clock, terms in BILL_CLOCKS.items():
        out[clock] = _earliest_per_date(bills.loc[bills["security_term"].isin(terms)])
    out["frn"] = _earliest_per_date(df.loc[df["security_type"].eq("frn")])
    return out


def claims_dates(start: date, end: date) -> list[date]:
    """Initial jobless claims release dates (B5): Thursdays, the Wednesday before if a holiday."""
    hol = {
        d.date()
        for d in USFederalHolidayCalendar().holidays(
            pd.Timestamp(start) - pd.Timedelta(days=7), pd.Timestamp(end) + pd.Timedelta(days=7)
        )
    }
    first = start + timedelta(days=(3 - start.weekday()) % 7)
    out: list[date] = []
    d = first
    while d <= end:
        out.append(d - timedelta(days=1) if d in hol else d)
        d += timedelta(days=7)
    return [x for x in out if start <= x <= end]


def cot_dates(tff_dir: Path, end: date) -> list[date]:
    """COT release dates (B9) of the TFF as-of dates on disk; estimated releases dropped."""
    with _connect() as con:
        asof = con.execute(
            "SELECT DISTINCT CAST(report_date AS DATE) AS d FROM read_parquet($p, "
            "hive_partitioning = true) WHERE year BETWEEN $y0 AND $y1 AND report_date < $cut "
            "AND report_type = 'futures_only' ORDER BY d",
            {
                "p": str(tff_dir / "**" / "*.parquet"),
                "y0": FIRST_DATA_YEAR - 1,
                "y1": end.year,
                "cut": pd.Timestamp(end + timedelta(days=1), tz="UTC"),
            },
        ).df()
    days = pd.to_datetime(asof["d"]).dt.date
    guard("cftc_tff", days, end)
    out: set[date] = set()
    for a in days:
        rel, estimated = cot_release_date(a)
        if not estimated and date(FIRST_DATA_YEAR, 1, 1) <= rel <= end:
            out.add(rel)
    return sorted(out)


type RawUntimed = dict[str, tuple[list[date], bool]]  # dates, True = map to the next session


def raw_untimed(root: Path, end: date) -> RawUntimed:
    """Date-based untimed clocks (B7, B8): blackout Saturdays (next session) and FNDs (exact)."""
    fd = _csv(root / "configs" / "calendars" / "fomc_dates.csv", "date", end)
    fe = _csv(root / "configs" / "calendars" / "fomc_events.csv", "date", end)
    sched = set(fe.loc[fe["scheduled"].eq("1") & fe["statement_et"].notna(), "date"])
    st = fd.loc[fd["kind"].eq("statement") & fd["date"].isin(sched)]
    saturdays = [
        blackout_saturday(meeting_start(d, label))
        for d, label in zip(st["date"], st["meeting"], strict=True)
    ]
    fnds = [
        first_notice_day(y, m) for y in range(FIRST_DATA_YEAR, end.year + 2) for m in (3, 6, 9, 12)
    ]
    return {
        "fomc_blackout": ([d for d in saturdays if d <= end], True),
        "fnd": ([d for d in fnds if d <= end], False),
    }


def meeting_start(statement: date, label: str) -> date:
    """First day of the meeting: the day before the statement for a two-day meeting label."""
    head = label.split(" - ", maxsplit=1)[0]
    return statement - timedelta(days=1) if re.search(r"\d+-\d+", head) else statement


def blackout_saturday(start: date) -> date:
    """The second Saturday before ``start`` (the FOMC blackout begins at its midnight)."""
    first = start - timedelta(days=(start.weekday() - 5) % 7 or 7)
    return first - timedelta(days=7)


def slots_of(raw: RawClocks) -> Slots:
    """Every release minute used by the timed clocks."""
    return Slots(tuple(sorted({m for _, ms in raw.values() for m in ms})))


def clock_from_dates(
    name: str, cal: Calendar, days: Sequence[date], minutes: Sequence[int], slots: Slots
) -> tuple[Clock, int]:
    """Clock of the event dates (duplicates kept once) and the count dropped inside the data."""
    pairs: dict[int, int] = {}
    dropped = 0
    lo, hi = cal.days[0], cal.days[-1]
    index = slots.index
    for k, d in enumerate(days):
        i = cal.pos.get(d)
        if i is None:
            dropped += int(lo <= d <= hi)
            continue
        pairs.setdefault(i, index[minutes[k]])
    idx = np.array(sorted(pairs), dtype=np.int64)
    return Clock(name=name, d=idx, slot=np.array([pairs[i] for i in idx], dtype=np.int64)), dropped


def first_session_sessions(cal: Calendar) -> IntArray:
    """Index of the first session of each calendar month (B6)."""
    return np.flatnonzero(np.r_[True, cal.month[1:] != cal.month[:-1]]).astype(np.int64)


def build_clocks(
    cal: Calendar, raw: RawClocks, untimed: RawUntimed, slots: Slots
) -> tuple[dict[str, Clock], dict[str, int]]:
    """Every clock of both lists on the master calendar and the count of events dropped."""
    clocks: dict[str, Clock] = {}
    dropped: dict[str, int] = {}
    for name, idx in (
        ("month_end", month_end_sessions(cal)),
        ("quarter_end", quarter_end_sessions(cal)),
        ("coupon15", coupon15_sessions(cal)),
        ("first_session", first_session_sessions(cal)),
    ):
        clocks[name] = Clock(name=name, d=idx, slot=np.full(len(idx), -1, dtype=np.int64))
        dropped[name] = 0
    for name, (days, minutes) in raw.items():
        clocks[name], dropped[name] = clock_from_dates(name, cal, days, minutes, slots)
    arr = np.array(cal.days, dtype=object)
    lo, hi = cal.days[0], cal.days[-1]
    for name, (days, to_next) in untimed.items():
        idx_set: set[int] = set()
        drop = 0
        for d in days:
            if to_next:
                i = int(np.searchsorted(arr, d, side="right"))
                if i < cal.n and lo <= d:
                    idx_set.add(i)
                continue
            j = cal.pos.get(d)
            if j is None:
                drop += int(lo <= d <= hi)
                continue
            idx_set.add(j)
        idx = np.array(sorted(idx_set), dtype=np.int64)
        clocks[name] = Clock(name=name, d=idx, slot=np.full(len(idx), -1, dtype=np.int64))
        dropped[name] = drop
    every = set(CLOCKS) | set(CLOCKS_V1)
    if set(clocks) != every:
        msg = f"clock set mismatch: {sorted(set(clocks) ^ every)}"
        raise ValueError(msg)
    return {c: clocks[c] for c in (*CLOCKS_V1, *ADDED_CLOCKS)}, dropped


# ------------------------------------------------------------------ instruments and cells


@dataclass(frozen=True, slots=True, kw_only=True)
class Base:
    """One tradable base instrument on the master sessions (n sessions, L leg contracts).

    ``r[i]``: long P&L (bp per USD 3k DV01 unit) from the previous mark to the mark of session i
    (NaN when unknown). ``pre[s, i]`` / ``post[s, i]``: long P&L from the previous mark to one
    minute before slot s on session i / from the first price after slot s's minute to the mark of
    i. ``into[i]`` / ``after[i]``: contract codes held into / after the mark of i. ``side[i]``: cost
    of one order of one unit on session i. ``roll_unit[i]``: cost of carrying one unit across the
    mark of i.
    """

    name: str
    r: FloatArray
    has_mark: BoolArray
    side: FloatArray
    roll_unit: FloatArray
    into: IntArray
    after: IntArray
    pre: FloatArray
    post: FloatArray
    cum_r: FloatArray = field(repr=False)
    cum_nan: IntArray = field(repr=False)
    cum_roll: FloatArray = field(repr=False)


def make_base(
    name: str,
    *,
    r: FloatArray,
    has_mark: BoolArray,
    side: FloatArray,
    roll_unit: FloatArray,
    into: IntArray,
    after: IntArray,
    pre: FloatArray,
    post: FloatArray,
) -> Base:
    """Build a ``Base`` with its prefix sums."""
    n = len(r)
    if into.ndim != 2 or into.shape != after.shape or into.shape[0] != n:
        msg = f"{name}: contract arrays must be (n, L)"
        raise ValueError(msg)
    if pre.shape != post.shape or pre.shape[1] != n:
        msg = f"{name}: pre/post must be (slots, n)"
        raise ValueError(msg)
    return Base(
        name=name,
        r=r,
        has_mark=has_mark,
        side=side,
        roll_unit=roll_unit,
        into=into,
        after=after,
        pre=pre,
        post=post,
        cum_r=np.cumsum(np.nan_to_num(r)),
        cum_nan=np.cumsum(np.isnan(r)).astype(np.int64),
        cum_roll=np.cumsum(np.nan_to_num(roll_unit)),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Spans:
    """Entry and exit of one clock's events in one window."""

    kind: int
    a: IntArray  # entry session (mark) for MM/PRE; = d for POST
    b: IntArray  # exit session
    d: IntArray  # event session
    slot: IntArray
    ok: BoolArray  # inside the data
    entry_t: IntArray
    exit_t: IntArray


def spans(clock: Clock, window: str, n: int, slots: Slots) -> Spans | None:
    """Window of every event of ``clock`` (None when undefined: W3 of an untimed clock)."""
    d = clock.d
    slot_min = slots.array[np.clip(clock.slot, 0, None)] if slots.minutes else np.zeros_like(d)
    timed = clock.timed
    match window:
        case "W0":
            kind, a, b = KIND_MM, d - 5, d - 3
        case "W1":
            kind, a, b = KIND_MM, d - 3, d - 1
        case "W2" if timed:
            kind, a, b = KIND_PRE, d - 1, d.copy()
        case "W2":
            kind, a, b = KIND_MM, d - 1, d.copy()
        case "W3" if timed and bool((slot_min < MARK_MIN).all()):
            kind, a, b = KIND_POST, d.copy(), d.copy()
        case "W3":
            return None  # untimed, or released after the 15:00 mark (B10)
        case "W4":
            kind, a, b = KIND_MM, d.copy(), d + 2
        case "W5":
            kind, a, b = KIND_MM, d + 2, d + 5
        case _:
            msg = f"unknown window {window}"
            raise ValueError(msg)
    ok = (a >= 0) & (b < n)
    entry_t = a * DAY + MARK_MIN
    exit_t = b * DAY + MARK_MIN
    if kind == KIND_PRE:
        exit_t = d * DAY + slot_min - 1
    elif kind == KIND_POST:
        entry_t = d * DAY + slot_min + 1
    return Spans(kind=kind, a=a, b=b, d=d, slot=clock.slot, ok=ok, entry_t=entry_t, exit_t=exit_t)


def leg_stats(base: Base, sp: Spans) -> tuple[FloatArray, FloatArray, BoolArray]:
    """Gross P&L, standalone cost (entry + exit + rolls) and validity of one unit long."""
    n = len(base.r)
    a, b, d = np.clip(sp.a, 0, n - 1), np.clip(sp.b, 0, n - 1), np.clip(sp.d, 0, n - 1)
    s = np.clip(sp.slot, 0, None)
    if sp.kind == KIND_MM:
        gross = base.cum_r[b] - base.cum_r[a]
        clean = (base.cum_nan[b] - base.cum_nan[a]) == 0
        roll = base.cum_roll[np.maximum(b - 1, a)] - base.cum_roll[a]
        cost = base.side[a] + base.side[b] + roll
        valid = sp.ok & base.has_mark[a] & base.has_mark[b] & clean
    elif sp.kind == KIND_PRE:
        gross = base.pre[s, d]
        cost = base.side[a] + base.side[d]
        valid = sp.ok & base.has_mark[a] & base.has_mark[d]
    else:
        gross = base.post[s, d]
        cost = 2.0 * base.side[d]
        valid = sp.ok & base.has_mark[d]
    return gross, cost, valid & np.isfinite(gross) & np.isfinite(cost)


@dataclass(frozen=True, slots=True, kw_only=True)
class Cell:
    """One (clock, window, instrument) cell: per-event figures of one unit long."""

    clock: str
    window: str
    instrument: str
    sp: Spans
    gross: FloatArray
    cost: FloatArray
    valid: BoolArray

    @property
    def key(self) -> str:
        """Cell label."""
        return f"{self.clock}/{self.window}/{self.instrument}"


def build_cells(
    clocks: Mapping[str, Clock],
    bases: Mapping[str, Base],
    n: int,
    slots: Slots,
    lists: Lists = LISTS_V2,
) -> list[Cell]:
    """Every defined cell of the listed clocks, windows and instruments (972 for CLOCKWF-1)."""
    cells: list[Cell] = []
    used = sorted({b for i in lists.instruments for b, _ in INSTRUMENTS[i]}, key=BASE_INDEX.get)
    for name in lists.clocks:
        clock = clocks[name]
        for w in lists.windows:
            sp = spans(clock, w, n, slots)
            if sp is None:
                continue
            per_base = {b: leg_stats(bases[b], sp) for b in used}
            for inst in lists.instruments:
                legs = INSTRUMENTS[inst]
                gross = np.zeros(len(clock.d))
                cost = np.zeros(len(clock.d))
                valid = sp.ok.copy()
                for b, f in legs:
                    g, c, v = per_base[b]
                    gross = gross + f * np.nan_to_num(g)
                    cost = cost + abs(f) * np.nan_to_num(c)
                    valid = valid & v
                cells.append(
                    Cell(
                        clock=name,
                        window=w,
                        instrument=inst,
                        sp=sp,
                        gross=gross,
                        cost=cost,
                        valid=valid,
                    )
                )
    return cells


# ------------------------------------------------------------------ walk-forward selection, sizing


@dataclass(frozen=True, slots=True, kw_only=True)
class Held:
    """A cell held in one test year."""

    cell: Cell
    year: int
    sign: int
    t: float
    n_train: int
    sd: float
    conc: int
    weight: float
    test: BoolArray  # events traded in the test year


def nw_t(x: FloatArray, lag: Lag) -> float:
    """Newey-West t: ``'auto'`` = desk_cost.nw_t (lag floor(4 (n/100)^(2/9))), else fixed lag."""
    return float(desk_cost.nw_t(x) if lag == "auto" else newey_west_t(x, int(lag)))


def train_screen(gross: FloatArray, cost: FloatArray, lag: Lag) -> tuple[int, float, float, bool]:
    """Direction, NW t of the directional net, its sd, and the halves rule (time order)."""
    sign = 1 if float(gross.mean()) >= 0 else -1
    net = sign * gross - cost
    h = len(net) // 2
    agree = float(net[:h].mean()) > 0 and float(net[h:].mean()) > 0
    return sign, nw_t(net, lag), float(net.std(ddof=1)), agree


def max_concurrency(entry_t: IntArray, exit_t: IntArray) -> int:
    """Most intervals [entry, exit) open at one time."""
    if len(entry_t) == 0:
        return 0
    e = entry_t[:, None]
    open_at = (entry_t[None, :] <= e) & (exit_t[None, :] > e)
    return int(open_at.sum(axis=1).max())


def ops_excluded(sp: Spans, footprints: Sequence[tuple[int, int]]) -> BoolArray:
    """Events whose holding interval overlaps an OPS-1 footprint interval."""
    out = np.zeros(len(sp.d), dtype=bool)
    for start, end in footprints:
        out |= (sp.entry_t < end) & (sp.exit_t > start)
    return out


def select_year(
    cells: Sequence[Cell],
    cal: Calendar,
    year: int,
    lag: Lag,
    footprints: Sequence[tuple[int, int]] = (),
    *,
    order: Sequence[str] = CLOCKS,
) -> list[Held]:
    """Cells held in test ``year`` (walk-forward on events that ended before it), sized."""
    best: dict[str, Held] = {}
    excl: dict[int, BoolArray] = {}
    for c in cells:
        if len(c.valid) == 0:
            continue
        exit_year = cal.year[np.clip(c.sp.b, 0, cal.n - 1)]
        train = c.valid & (exit_year < year)
        k = int(train.sum())
        if k < MIN_TRAIN:
            continue
        sign, t, sd, agree = train_screen(c.gross[train], c.cost[train], lag)
        if not (math.isfinite(t) and t >= T_MIN and agree and sd > 0):
            continue
        prev = best.get(c.clock)
        if prev is not None and prev.t >= t:
            continue
        entry_year = cal.year[np.clip(c.sp.a, 0, cal.n - 1)]
        test = c.valid & (entry_year == year)
        if c.instrument not in PACKS and footprints:
            key = id(c.sp)
            if key not in excl:
                excl[key] = ops_excluded(c.sp, footprints)
            test = test & ~excl[key]
        conc = max(max_concurrency(c.sp.entry_t[test], c.sp.exit_t[test]), 1)
        best[c.clock] = Held(
            cell=c,
            year=year,
            sign=sign,
            t=t,
            n_train=k,
            sd=sd,
            conc=conc,
            weight=math.nan,
            test=test,
        )
    return size_year([best[k] for k in order if k in best])


def size_year(held: Sequence[Held]) -> list[Held]:
    """Equal risk with one scale per year: weight = r / sd, r = min over cells of sd / conc.

    Every cell's leg weights sum to one unit of absolute DV01 (pairs 0.5 + 0.5), so a cell's
    summed absolute DV01 on any session is at most weight x conc = r x conc / sd <= 1 unit.
    """
    if not held:
        return []
    r = min(h.sd / h.conc for h in held)
    return [replace(h, weight=r / h.sd) for h in held]


# ------------------------------------------------------------------ book ledger


@dataclass(frozen=True, slots=True, kw_only=True)
class LegEvents:
    """Flat arrays of base-instrument legs of traded events."""

    base: IntArray
    kind: IntArray
    a: IntArray
    b: IntArray
    d: IntArray
    slot: IntArray
    size: FloatArray


def book_legs(held: Iterable[Held], drop: frozenset[str] = frozenset()) -> LegEvents:
    """Legs of every traded event of the held cells (signed size per base instrument)."""
    names = ("base", "kind", "a", "b", "d", "slot", "size")
    parts: dict[str, list[npt.NDArray[Any]]] = {k: [] for k in names}
    for h in held:
        if h.cell.clock in drop or not h.test.any():
            continue
        sp, m = h.cell.sp, h.test
        k = int(m.sum())
        for b, f in INSTRUMENTS[h.cell.instrument]:
            parts["base"].append(np.full(k, BASE_INDEX[b], dtype=np.int64))
            parts["kind"].append(np.full(k, sp.kind, dtype=np.int64))
            parts["a"].append(sp.a[m])
            parts["b"].append(sp.b[m])
            parts["d"].append(sp.d[m])
            parts["slot"].append(sp.slot[m])
            parts["size"].append(np.full(k, h.sign * h.weight * f, dtype=float))
    if not parts["base"]:
        ei, ef = np.zeros(0, dtype=np.int64), np.zeros(0)
        return LegEvents(base=ei, kind=ei, a=ei, b=ei, d=ei, slot=ei, size=ef)
    cat = {k: np.concatenate(v) for k, v in parts.items()}
    return LegEvents(**cat)


def ledger(
    bases: Sequence[Base], legs: LegEvents, n: int, slots: Slots
) -> tuple[FloatArray, FloatArray]:
    """Daily gross P&L and netted cost (bp per USD 3k DV01 unit) of the leg events."""
    gross = np.zeros(n)
    cost = np.zeros(n)
    tb: list[IntArray] = []
    tc: list[IntArray] = []
    tt: list[IntArray] = []
    tq: list[FloatArray] = []
    smin = slots.array

    def add(bi: int, contracts: IntArray, time: IntArray, qty: FloatArray) -> None:
        width = contracts.shape[1]
        for j in range(width):
            tb.append(np.full(len(time), bi, dtype=np.int64))
            tc.append(contracts[:, j])
            tt.append(time)
            tq.append(qty / width)

    for bi, base in enumerate(bases):
        m = legs.base == bi
        if not m.any():
            continue
        r0 = np.nan_to_num(base.r)
        mm = m & (legs.kind == KIND_MM)
        if mm.any():
            a, b, s = legs.a[mm], legs.b[mm], legs.size[mm]
            for off in range(1, int((b - a).max()) + 1):
                keep = a + off <= b
                np.add.at(gross, (a + off)[keep], s[keep] * r0[(a + off)[keep]])
                inner = keep & (a + off < b)
                inner &= base.has_mark[np.minimum(a + off, n - 1)]
                if inner.any():
                    j = (a + off)[inner]
                    add(bi, base.into[j], j * DAY + MARK_MIN, -s[inner])
                    add(bi, base.after[j], j * DAY + MARK_MIN, s[inner])
            add(bi, base.after[a], a * DAY + MARK_MIN, s)
            add(bi, base.into[b], b * DAY + MARK_MIN, -s)
        pre = m & (legs.kind == KIND_PRE)
        if pre.any():
            a, d, sl, s = legs.a[pre], legs.d[pre], legs.slot[pre], legs.size[pre]
            np.add.at(gross, d, s * base.pre[sl, d])
            add(bi, base.after[a], a * DAY + MARK_MIN, s)
            add(bi, base.into[d], d * DAY + smin[sl] - 1, -s)
        post = m & (legs.kind == KIND_POST)
        if post.any():
            d, sl, s = legs.d[post], legs.slot[post], legs.size[post]
            np.add.at(gross, d, s * base.post[sl, d])
            add(bi, base.into[d], d * DAY + smin[sl] + 1, s)
            add(bi, base.into[d], d * DAY + MARK_MIN, -s)
    if tb:
        trades = pd.DataFrame(
            {
                "base": np.concatenate(tb),
                "contract": np.concatenate(tc),
                "time": np.concatenate(tt),
                "qty": np.concatenate(tq),
            }
        )
        net = trades.groupby(["base", "contract", "time"], sort=False)["qty"].sum().reset_index()
        q = net["qty"].abs().to_numpy()
        sess = (net["time"].to_numpy() // DAY).astype(np.int64)
        bidx = net["base"].to_numpy()
        side = np.empty(len(net))
        for bi, base in enumerate(bases):
            sel = bidx == bi
            side[sel] = base.side[sess[sel]]
        np.add.at(cost, sess, np.where(q > 1e-12, q * side, 0.0))
    return gross, cost


# ------------------------------------------------------------------ statistics and the machine


def sharpe(x: FloatArray) -> float:
    """Annualised Sharpe of a daily series (0 when flat)."""
    sd = float(x.std(ddof=1)) if len(x) > 1 else 0.0
    return float(x.mean()) / sd * math.sqrt(ANNUAL) if sd > 0 else 0.0


def period_stats(net: FloatArray, cal: Calendar, years: Sequence[int]) -> dict[str, Any]:
    """Daily-ledger statistics of the sessions in ``years``."""
    m = np.isin(cal.year, list(years))
    x = net[m]
    by_year = {int(y): float(net[cal.year == y].sum()) for y in years}
    t10 = newey_west_t(x, BOOK_NW_LAG) if x.std() > 0 else 0.0
    ta = desk_cost.nw_t(x) if x.std() > 0 else 0.0
    return {
        "years": [int(y) for y in years],
        "sessions": int(m.sum()),
        "sharpe": round(sharpe(x), 4),
        "nw_t_lag10": round(float(t10), 4) if math.isfinite(t10) else 0.0,
        "nw_t_auto": round(float(ta), 4) if math.isfinite(ta) else 0.0,
        "mean_daily_net_bp": round(float(x.mean()), 5),
        "years_positive": int(sum(v > 0 for v in by_year.values())),
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class Machine:
    """One run of the machine on one calendar set."""

    held: dict[int, list[Held]]
    net: dict[str, FloatArray]  # book -> daily net


def _new_only(c: Cell) -> bool:
    return is_new_cell(c.clock, c.window, c.instrument)


def _new_strict(c: Cell) -> bool:
    return is_new_strict(c.clock, c.window, c.instrument)


CELL_BOOKS: Final[dict[str, Callable[[Cell], bool]]] = {
    "new_only": _new_only,
    "new_only_strict": _new_strict,
}


def run_machine(
    clocks: Mapping[str, Clock],
    bases: Mapping[str, Base],
    cal: Calendar,
    *,
    slots: Slots,
    years: Sequence[int],
    lag: Lag,
    footprints: Sequence[tuple[int, int]],
    lists: Lists = LISTS_V2,
    books: Mapping[str, frozenset[str]] = BOOKS,
    cell_books: Mapping[str, Callable[[Cell], bool]] | None = None,
) -> Machine:
    """Cells, walk-forward selection, sizes and netted daily books.

    ``books`` drop whole clocks; ``cell_books`` keep only the held cells a predicate accepts (at
    the sizes of the full book).
    """
    cells = build_cells(clocks, bases, cal.n, slots, lists)
    held = {y: select_year(cells, cal, y, lag, footprints, order=lists.clocks) for y in years}
    every = [h for hs in held.values() for h in hs]
    base_list = [bases[b] for b in BASES]
    net: dict[str, FloatArray] = {}
    for book, drop in books.items():
        gross, cost = ledger(base_list, book_legs(every, drop), cal.n, slots)
        net[book] = gross - cost
    for book, keep in (cell_books or {}).items():
        sub = [h for h in every if keep(h.cell)]
        gross, cost = ledger(base_list, book_legs(sub), cal.n, slots)
        net[book] = gross - cost
    return Machine(held=held, net=net)


def periods_for(years: Sequence[int]) -> dict[str, list[int]]:
    """Reported periods: each named period's years that are test years of this run."""
    out: dict[str, list[int]] = {}
    for name, (a, b) in PERIODS.items():
        ys = [y for y in years if a <= y <= b]
        if ys:
            out[name] = ys
    return out


def placebo_clocks(
    real: Mapping[str, Clock], cal: Calendar, rng: np.random.Generator, margin: int = 3
) -> tuple[dict[str, Clock], int]:
    """Fake calendars: same count per (year, weekday), dates off every real clock date."""
    used = np.zeros(cal.n, dtype=bool)
    for c in real.values():
        used[c.d] = True
    free = ~used
    free[:margin] = False
    free[cal.n - margin :] = False
    shortfall = 0
    out: dict[str, Clock] = {}
    for name, c in real.items():
        new_d: list[int] = []
        new_s: list[int] = []
        years = cal.year[c.d]
        for y in np.unique(years):
            in_y = years == y
            taken = np.zeros(cal.n, dtype=bool)
            need_extra = 0
            for wd, k in Counter(cal.weekday[c.d[in_y]].tolist()).items():
                pool = np.flatnonzero(free & (cal.year == y) & (cal.weekday == wd))
                take = min(k, len(pool))
                pick = rng.choice(pool, size=take, replace=False) if take else pool[:0]
                taken[pick] = True
                need_extra += k - take
            if need_extra:
                pool = np.flatnonzero(free & (cal.year == y) & ~taken)
                pick = rng.choice(pool, size=min(need_extra, len(pool)), replace=False)
                taken[pick] = True
                shortfall += need_extra
            chosen = np.flatnonzero(taken)
            new_d.extend(chosen.tolist())
            new_s.extend(rng.permutation(c.slot[in_y])[: len(chosen)].tolist())
        order = np.argsort(new_d, kind="stable")
        out[name] = Clock(
            name=name,
            d=np.asarray(new_d, dtype=np.int64)[order],
            slot=np.asarray(new_s, dtype=np.int64)[order],
        )
    return out, shortfall


# ------------------------------------------------------------------ data loading


def _connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    return con


_SLOT_SQL: Final = """
WITH bars AS (
    SELECT session_date, instrument_id, {ts} AS ts, close,
        60 * hour(timezone('America/New_York', {ts}))
            + minute(timezone('America/New_York', {ts})) AS m
    FROM read_parquet($path, hive_partitioning = true) {join}
    WHERE year BETWEEN 2010 AND $y1 AND session_date <= $end
        AND CAST(timezone('America/New_York', {ts}) AS DATE) = session_date
        AND hour(timezone('America/New_York', {ts})) BETWEEN $h0 AND $h1
),
slots AS (SELECT unnest($slots) AS slot)
SELECT session_date, instrument_id, slot,
    arg_max(close, ts) FILTER (WHERE m BETWEEN slot - 60 AND slot - 2) AS pre_px,
    arg_min(close, ts) FILTER (WHERE m BETWEEN slot AND slot + 29) AS post_px
FROM bars JOIN slots ON m BETWEEN slot - 60 AND slot + 29
GROUP BY session_date, instrument_id, slot
"""


def slot_prices(
    path: Path, ts_col: str, slots: Slots, end: date, need: pd.DataFrame | None = None
) -> pd.DataFrame:
    """Last price known one minute before and first price after the minute of each slot."""
    join = ""
    params = {
        "path": str(path / "**" / "*.parquet"),
        "slots": list(slots.minutes),
        "y1": end.year,
        "end": end,
        "h0": (min(slots.minutes) - 60) // 60,
        "h1": (max(slots.minutes) + 29) // 60,
    }
    with _connect() as con:
        if need is not None:
            con.register("need", need)
            join = "SEMI JOIN need USING (session_date, instrument_id)"
        out = con.execute(_SLOT_SQL.format(ts=ts_col, join=join), params).df()
    out["session_date"] = pd.to_datetime(out["session_date"]).dt.date
    guard(f"intraday:{path.name}", out["session_date"], end)
    return out


def _slot_matrix(
    df: pd.DataFrame, col: str, pos: Mapping[date, int], n: int, slots: Slots
) -> FloatArray:
    out = np.full((len(slots.minutes), n), np.nan)
    if df.empty:
        return out
    i = df["session_date"].map(pos)
    ok = i.notna().to_numpy()
    s = df["slot"].map(slots.index).to_numpy()[ok]
    out[s, i.to_numpy()[ok].astype(np.int64)] = df[col].to_numpy(dtype=float)[ok]
    return out


def load_treasury_marks(cfg: RunConfig) -> pd.DataFrame:
    """Harness 15:00 marks of the six roots through ``cfg.data_end`` (GSW cut there first).

    The public reader (sample ``recent``) refuses anything after 2024-12-31.
    """
    gsw = load_gsw_curve()
    cut = pd.Timestamp(cfg.data_end + timedelta(days=1), tz="UTC")
    gsw = gsw.loc[pd.to_datetime(gsw["date"], utc=True) < cut]
    guard("gsw", gsw["date"], cfg.data_end)
    marks._gsw = lambda: gsw  # DV01s from the cut curve only
    tm = marks.treasury_marks(TREASURY, sample="recent")
    guard("treasury_marks", tm["session_date"], cfg.data_end)
    return tm


def treasury_base(
    root: str,
    tm: pd.DataFrame,
    intraday: pd.DataFrame,
    cal: Calendar,
    *,
    cost_side: float,
    slots: Slots,
) -> Base:
    """Base arrays of one Treasury root."""
    n = cal.n
    rows = tm.loc[tm["root"].eq(root)].sort_values("session_date").reset_index(drop=True)
    prev_dv01 = rows["dv01_bp"].shift(1)
    idx = rows["session_date"].map(cal.pos)
    on = idx.notna().to_numpy()
    pos = idx.to_numpy()[on].astype(np.int64)
    r = np.zeros(n)
    has = np.zeros(n, dtype=bool)
    into = np.full((n, 1), -1, dtype=np.int64)
    after = np.full((n, 1), -1, dtype=np.int64)
    roll = np.zeros(n)
    r[pos] = rows.loc[on, "long_ret_bp"].to_numpy(dtype=float)
    has[pos] = True
    inst = rows["instrument_id"].to_numpy(dtype=np.int64)
    rolled = rows["roll_out"].to_numpy(dtype=bool)
    nxt = rows["next_instrument_id"].fillna(-1).to_numpy(dtype=np.int64)
    into[pos, 0] = inst[on]
    after[pos, 0] = np.where(rolled, nxt, inst)[on]
    roll[pos] = np.where(rolled[on], 2.0 * cost_side, 0.0)
    days = np.array(cal.days, dtype=object)
    for d in rows.loc[~on, "session_date"]:  # a mark on a non-master session: next return unknown
        j = int(np.searchsorted(days, d))
        if j < n:
            r[j] = np.nan
    px = intraday.merge(
        rows[["session_date", "instrument_id", "mark_px", "prev_px"]].assign(prev_dv01=prev_dv01),
        on=["session_date", "instrument_id"],
        how="inner",
    )
    px = px.assign(
        pre_ret=(px["pre_px"] - px["prev_px"]) * 100.0 / px["prev_dv01"],
        post_ret=(px["mark_px"] - px["post_px"]) * 100.0 / px["prev_dv01"],
    )
    return make_base(
        root,
        r=r,
        has_mark=has,
        side=np.full(n, cost_side),
        roll_unit=roll,
        into=into,
        after=after,
        pre=_slot_matrix(px, "pre_ret", cal.pos, n, slots),
        post=_slot_matrix(px, "post_ret", cal.pos, n, slots),
    )


def load_pack(cal: Calendar, cfg: RunConfig, slots: Slots, name: str = "PACK") -> Base:
    """GE/SR3 pack at ``PACKS[name]`` positions (settlements, legs fixed at entry, leg bars)."""
    n = cal.n
    positions = PACKS[name]
    pk = marks.stir_pack_marks(positions, sample="recent")
    guard(f"stir_pack:{name}", pk["trade_date"], cfg.data_end)
    ge = read_stir_strip("GE", date(2010, 1, 1), STIR_SWITCH + timedelta(days=1))
    sr = read_stir_strip("SR3", date(2022, 1, 1), cfg.data_end + timedelta(days=1))
    strip = pd.concat([ge, sr], ignore_index=True)
    strip = strip.loc[strip["family"].eq("quarterly")].copy()
    strip["trade_date"] = pd.to_datetime(strip["trade_date"]).dt.date
    strip = strip.loc[strip["trade_date"] <= cfg.data_end]
    guard("stir_strip", strip["trade_date"], cfg.data_end)
    look = strip.set_index(["trade_date", "contract_key"])[["instrument_id", "settle_px"]]
    look = look[~look.index.duplicated()]
    pk = pk.assign(trade_date=pd.to_datetime(pk["trade_date"]).dt.date).reset_index(drop=True)
    codes: dict[str, int] = {}
    legs_after = [str(x).split(",") for x in pk["legs"]]
    legs_into: list[list[str] | None] = [None, *legs_after[:-1]]
    width = positions[1] - positions[0] + 1
    r = np.zeros(n)
    has = np.zeros(n, dtype=bool)
    into = np.full((n, width), -1, dtype=np.int64)
    after = np.full((n, width), -1, dtype=np.int64)
    side = np.full(n, np.nan)
    roll = np.zeros(n)
    need_rows: list[tuple[date, date, str, int]] = []
    days = np.array(cal.days, dtype=object)
    for j, row in pk.iterrows():
        i = cal.pos.get(row["trade_date"])
        if i is None:
            k = int(np.searchsorted(days, row["trade_date"]))
            if k < n:
                r[k] = np.nan
            continue
        r[i] = row["long_ret_bp"]
        has[i] = True
        side[i] = float(marks.stir_order_cost_bp(row["tick_bp"]))
        roll[i] = 2.0 * side[i] * float(row["reform_fraction"])
        after[i] = [codes.setdefault(k, len(codes)) for k in legs_after[j]]
        held = legs_into[j]
        if held is None:
            into[i] = after[i]
            continue
        into[i] = [codes.setdefault(k, len(codes)) for k in held]
        prev_day = pk.loc[j - 1, "trade_date"]
        need_rows.extend((row["trade_date"], prev_day, k, i) for k in held)
    need = pd.DataFrame(need_rows, columns=["session_date", "prev_date", "contract_key", "i"])
    cur = look.reindex(pd.MultiIndex.from_arrays([need["session_date"], need["contract_key"]]))
    prv = look.reindex(pd.MultiIndex.from_arrays([need["prev_date"], need["contract_key"]]))
    need = need.assign(
        instrument_id=cur["instrument_id"].to_numpy(),
        settle=cur["settle_px"].to_numpy(dtype=float),
        settle_prev=prv["settle_px"].to_numpy(dtype=float),
    )
    pairs = need.dropna(subset=["instrument_id"])[["session_date", "instrument_id"]]
    pairs = pairs.drop_duplicates().assign(
        instrument_id=lambda f: f["instrument_id"].astype(np.uint32),
        session_date=lambda f: pd.to_datetime(f["session_date"]),
    )
    norm = DATA_DIR / "norm" / "v1" / "ohlcv-1m"
    intr = pd.concat(
        [
            slot_prices(norm / f"root={rt}", "ts_event", slots, cfg.data_end, pairs)
            for rt in ("GE", "SR3")
        ],
        ignore_index=True,
    )
    legs = need.dropna(subset=["instrument_id"]).assign(
        instrument_id=lambda f: f["instrument_id"].astype(np.int64)
    )
    intr = intr.assign(instrument_id=intr["instrument_id"].astype(np.int64))
    m = legs.merge(intr, on=["session_date", "instrument_id"], how="left")
    m = m.assign(
        pre_ret=(m["pre_px"] - m["settle_prev"]) / 0.01,
        post_ret=(m["settle"] - m["post_px"]) / 0.01,
    )
    pre = np.full((len(slots.minutes), n), np.nan)
    post = np.full((len(slots.minutes), n), np.nan)
    agg = m.groupby(["i", "slot"]).agg(
        pre=("pre_ret", lambda s: s.mean() if s.notna().sum() == width else np.nan),
        post=("post_ret", lambda s: s.mean() if s.notna().sum() == width else np.nan),
    )
    if len(agg):
        ii = agg.index.get_level_values(0).to_numpy(dtype=np.int64)
        ss = agg.index.get_level_values(1).map(slots.index).to_numpy(dtype=np.int64)
        pre[ss, ii] = agg["pre"].to_numpy(dtype=float)
        post[ss, ii] = agg["post"].to_numpy(dtype=float)
    return make_base(
        name,
        r=r,
        has_mark=has,
        side=side,
        roll_unit=roll,
        into=into,
        after=after,
        pre=pre,
        post=post,
    )


def load_footprints(cal: Calendar, cfg: RunConfig) -> tuple[list[tuple[int, int]], int]:
    """OPS-1 buyback footprints from 2024-05-01 as time-code intervals; and the op count."""
    bb = pd.read_csv(DATA_DIR / "ops" / "tsy_buybacks.csv", comment="#", dtype=str)
    bb["operation_date"] = pd.to_datetime(bb["operation_date"]).dt.date
    bb = bb.loc[(bb["operation_date"] >= OPS_FROM) & (bb["operation_date"] <= cfg.data_end)]
    guard("tsy_buybacks", bb["operation_date"], cfg.data_end)
    days = np.array(cal.days, dtype=object)
    out: list[tuple[int, int]] = []
    for d, close in zip(bb["operation_date"], bb["operation_close_time_est"], strict=True):
        i = int(np.searchsorted(days, d))
        if i >= cal.n:
            continue
        end_min = _hhmm(close) if cal.days[i] == d else MARK_MIN
        out.append(((i - 1) * DAY + MARK_MIN, i * DAY + end_min))
    return out, len(bb)


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Everything the machine reads, cut at the run's last readable date."""

    cal: Calendar
    slots: Slots
    bases: dict[str, Base]
    clocks: dict[str, Clock]
    dropped: dict[str, int]
    footprints: list[tuple[int, int]]
    n_ops: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ClockSet:
    """Master sessions, release-minute slots and every clock of both lists."""

    tm: pd.DataFrame
    cal: Calendar
    slots: Slots
    clocks: dict[str, Clock]
    dropped: dict[str, int]


def load_clocks(cfg: RunConfig) -> ClockSet:
    """Sessions (days with a ZN 15:00 mark) and every clock; no return is computed here."""
    tm = load_treasury_marks(cfg)
    cal = make_calendar(sorted(set(tm.loc[tm["root"].eq("ZN"), "session_date"])))
    raw = raw_calendars(REPO_ROOT, cfg.data_end)
    slots = slots_of(raw)
    clocks, dropped = build_clocks(cal, raw, raw_untimed(REPO_ROOT, cfg.data_end), slots)
    return ClockSet(tm=tm, cal=cal, slots=slots, clocks=clocks, dropped=dropped)


def load_inputs(cfg: RunConfig) -> Inputs:
    """Calendar, clocks, six Treasury roots, the three packs and the OPS-1 footprint."""
    cs = load_clocks(cfg)
    tm, cal, slots, clocks, dropped = cs.tm, cs.cal, cs.slots, cs.clocks, cs.dropped
    desk = desk_cost.load()
    version = marks.store.latest_version("rates_1m", DATA_DIR)
    bases: dict[str, Base] = {}
    for root in TREASURY:
        panel = DATA_DIR / "panels" / "rates_1m" / str(version) / f"root={root}"
        intr = slot_prices(panel, "ts", slots, cfg.data_end)
        side = desk[root].order_cost_bp(K_DV01)
        bases[root] = treasury_base(root, tm, intr, cal, cost_side=side, slots=slots)
    for name in PACKS:
        bases[name] = load_pack(cal, cfg, slots, name)
    footprints, n_ops = load_footprints(cal, cfg)
    if max(LOADED.values()) > cfg.data_end.isoformat():
        msg = "seal breached"
        raise SealError(msg)
    return Inputs(
        cal=cal,
        slots=slots,
        bases=bases,
        clocks=clocks,
        dropped=dropped,
        footprints=footprints,
        n_ops=n_ops,
    )


# ------------------------------------------------------------------ outputs


def _pct(values: FloatArray, x: float) -> float:
    return float(100.0 * ((values < x).mean() + 0.5 * (values == x).mean()))


def summarise(mach: Machine, cal: Calendar, years: Sequence[int]) -> dict[str, Any]:
    """Period and year statistics of every book, and the cells held each year."""
    per = periods_for(years)
    out: dict[str, Any] = {
        "periods": {
            b: {p: period_stats(mach.net[b], cal, ys) for p, ys in per.items()} for b in mach.net
        },
        "years": {},
    }
    for y in years:
        out["years"][str(y)] = {
            **{f"sharpe_{b}": round(sharpe(mach.net[b][cal.year == y]), 3) for b in mach.net},
            **{f"net_bp_{b}": round(float(mach.net[b][cal.year == y].sum()), 2) for b in mach.net},
            "n_cells": len(mach.held[y]),
            "cells_held": [
                {
                    "cell": h.cell.key,
                    "sign": h.sign,
                    "train_t": round(h.t, 3),
                    "train_n": h.n_train,
                    "relative_weight": round(h.weight, 4),
                    "test_events": int(h.test.sum()),
                }
                for h in mach.held[y]
            ],
        }
    return out


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def _round(x: float, k: int = 4) -> float:
    return round(float(x), k)


def clock_counts(cs: ClockSet, names: Sequence[str]) -> dict[str, Any]:
    """Events per calendar year 2010-2024, total and dropped (no master session) per clock."""
    cal = cs.cal
    years = range(FIRST_DATA_YEAR, LAST_SEALED_YEAR + 1)
    out: dict[str, Any] = {}
    for name in names:
        c = cs.clocks[name]
        mins = Counter(int(cs.slots.minutes[s]) if s >= 0 else -1 for s in c.slot.tolist())
        wd = Counter(int(w) for w in cal.weekday[c.d].tolist())
        out[name] = {
            "events": len(c.d),
            "dropped_no_mark": cs.dropped[name],
            "per_year": {str(y): int((cal.year[c.d] == y).sum()) for y in years},
            "release_minutes": {
                ("untimed" if m < 0 else f"{m // 60:02d}:{m % 60:02d}"): k
                for m, k in sorted(mins.items())
            },
            "weekday_counts_mon0": {str(k): v for k, v in sorted(wd.items())},
        }
    return out


def write_counts(cfg: RunConfig) -> dict[str, Any]:
    """Counts of every added clock (and the replaced pooled clocks) before any return."""
    cs = load_clocks(cfg)
    names = (*ADDED_CLOCKS, *sorted(REPLACED))
    res = {
        "card": CARD,
        "rulings_b44h": list(RULINGS_B44H),
        "sessions": cs.cal.n,
        "first_session": cs.cal.days[0].isoformat(),
        "last_session": cs.cal.days[-1].isoformat(),
        "release_minutes": list(cs.slots.minutes),
        "clocks": clock_counts(cs, names),
        "seal": {"latest_date_loaded": dict(LOADED), "last_readable": cfg.data_end.isoformat()},
    }
    (OUT / OUT_COUNTS).write_text(json.dumps(res, indent=1) + "\n")
    return res


@dataclass(frozen=True, slots=True, kw_only=True)
class Placebo:
    """Placebo Sharpes per book and period, the off-weekday draws and fake event totals."""

    sharpes: dict[str, dict[str, list[float]]]
    shortfall: int
    fake_events: dict[str, float]


def run_placebo(
    real: Mapping[str, Clock],
    inp: Inputs,
    lists: Lists,
    years: Sequence[int],
    *,
    n: int,
    cell_books: Mapping[str, Callable[[Cell], bool]] | None = None,
) -> Placebo:
    """Frozen ruling 11: ``n`` fake calendars through the same machine (primary lag)."""
    cal = inp.cal
    per = periods_for(years)
    names = ["full", *(cell_books or {})]
    out: dict[str, dict[str, list[float]]] = {b: {p: [] for p in per} for b in names}
    shortfall = 0
    fake_events: Counter[str] = Counter()
    for k in range(n):
        fake, sf = placebo_clocks(real, cal, np.random.default_rng(SEED + k))
        shortfall += sf
        for c, clk in fake.items():
            fake_events[c] += len(clk.d)
        m = run_machine(
            fake,
            inp.bases,
            cal,
            slots=inp.slots,
            years=years,
            lag=PRIMARY_LAG,
            footprints=inp.footprints,
            lists=lists,
            books={"full": frozenset()},
            cell_books=cell_books,
        )
        for b in names:
            for p, ys in per.items():
                out[b][p].append(sharpe(m.net[b][np.isin(cal.year, ys)]))
        if (k + 1) % 50 == 0:
            print(f"{lists.name} placebo {k + 1}/{n}", file=sys.stderr)
    fe = {c: _round(fake_events[c] / max(n, 1) / max(len(real[c].d), 1), 3) for c in real}
    return Placebo(sharpes=out, shortfall=shortfall, fake_events=fe)


def placebo_summary(
    pl: Placebo, mach: Machine, cal: Calendar, years: Sequence[int]
) -> dict[str, Any]:
    """Percentile of the real Sharpe among the placebo Sharpes, per book and period."""
    per = periods_for(years)
    out: dict[str, Any] = {
        "n": len(next(iter(next(iter(pl.sharpes.values())).values()))),
        "fake_dates_off_weekday": pl.shortfall,
        "fake_events_over_real_per_clock": pl.fake_events,
    }
    for b, by_p in pl.sharpes.items():
        out[b] = {}
        for p, vals in by_p.items():
            if not vals:
                continue
            v = np.array(vals)
            real = sharpe(mach.net[b][np.isin(cal.year, per[p])])
            out[b][p] = {
                "percentile": _pct(v, real),
                "p50": _round(np.percentile(v, 50)),
                "p95": _round(np.percentile(v, 95)),
                "p99": _round(np.percentile(v, 99)),
            }
    return out


def most_held(mach: Machine, years: Sequence[int], top: int = 25) -> list[dict[str, Any]]:
    """Cells by the number of test years held (ties by cell key)."""
    cnt: Counter[str] = Counter()
    new: dict[str, bool] = {}
    for y in years:
        for h in mach.held.get(y, []):
            cnt[h.cell.key] += 1
            new[h.cell.key] = _new_only(h.cell)
    ranked = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))[:top]
    return [{"cell": k, "years_held": v, "new": new[k]} for k, v in ranked]


def held_composition(mach: Machine, years: Sequence[int]) -> dict[str, Any]:
    """Cell-years held, split by what makes a cell new."""
    tot = Counter[str]()
    for y in years:
        for h in mach.held.get(y, []):
            c = h.cell
            tot["cell_years"] += 1
            tot["new_cell_years"] += int(_new_only(c))
            tot["new_clock"] += int(c.clock not in CLOCKS_V1)
            tot["new_window"] += int(c.window not in WINDOWS_V1)
            tot["new_instrument"] += int(c.instrument not in INSTRUMENTS_V1)
    return dict(tot)


def run(cfg: RunConfig, n_placebo: int = N_PLACEBO) -> dict[str, Any]:
    """CLOCKWF-1 lists (reproduction) and CLOCKWF-2 lists through the frozen machine."""
    inp = load_inputs(cfg)
    cal, years = inp.cal, cfg.test_years
    common = {"slots": inp.slots, "years": years, "footprints": inp.footprints}
    real1 = {c: inp.clocks[c] for c in CLOCKS_V1}
    real2 = {c: inp.clocks[c] for c in CLOCKS}
    v1 = run_machine(real1, inp.bases, cal, lag=PRIMARY_LAG, lists=LISTS_V1, **common)
    v2 = run_machine(
        real2, inp.bases, cal, lag=PRIMARY_LAG, lists=LISTS_V2, cell_books=CELL_BOOKS, **common
    )
    v2_lag10 = run_machine(
        real2, inp.bases, cal, lag=VARIANT_LAG, lists=LISTS_V2, cell_books=CELL_BOOKS, **common
    )
    pl1 = run_placebo(real1, inp, LISTS_V1, years, n=n_placebo)
    pl2 = run_placebo(real2, inp, LISTS_V2, years, n=n_placebo, cell_books={"new_only": _new_only})
    s1, s2 = summarise(v1, cal, years), summarise(v2, cal, years)
    p1, p2 = placebo_summary(pl1, v1, cal, years), placebo_summary(pl2, v2, cal, years)
    per = periods_for(years)
    verdict: dict[str, Any] = {}
    if DECISION in per and per[DECISION] == list(range(2019, 2025)):
        dec = s2["periods"]["full"][DECISION]
        dec1 = s1["periods"]["full"][DECISION]
        new = s2["periods"]["new_only"][DECISION]
        gates = {
            "sharpe_ge_1.2": dec["sharpe"] >= PASS2_SHARPE,
            "nw_t_ge_2.5": dec["nw_t_lag10"] >= PASS2_T,
            "years_positive_ge_5": dec["years_positive"] >= PASS2_YEARS,
            "above_placebo_p95": bool(n_placebo)
            and p2["full"][DECISION]["percentile"] > PASS_PLACEBO_PCT,
            "incremental_sharpe_gt_1.04": dec["sharpe"] > CLOCKWF1_DECISION_SHARPE,
            "incremental_sharpe_gt_reproduced_v1": dec["sharpe"] > dec1["sharpe"],
            "new_only_book_positive": new["mean_daily_net_bp"] > 0,
        }
        m = np.isin(cal.year, per[DECISION])
        verdict = {
            "gates": gates,
            "pass_gates_1_2": all(v for k, v in gates.items() if k != "incremental_sharpe_gt_1.04"),
            "gate_3_builds_agree": "judged against screen G (claude/b44g)",
            "corr_daily_net_v2_v1_decision": _round(
                np.corrcoef(v2.net["full"][m], v1.net["full"][m])[0, 1]
            ),
            "corr_daily_net_new_only_v1_decision": _round(
                np.corrcoef(v2.net["new_only"][m], v1.net["full"][m])[0, 1]
            )
            if v2.net["new_only"][m].std() > 0
            else 0.0,
        }
    dec_years = per.get(DECISION, [])
    results = {
        "card": CARD,
        "screen": "H (b44h)",
        "machine": "copy of b42_recon/clockwf1_frozen.py, lists extended",
        "code_sha256": code_hash(),
        "rulings_frozen": list(RULINGS),
        "rulings_b44h": list(RULINGS_B44H),
        "config": {
            "test_years": list(years),
            "data_end": cfg.data_end.isoformat(),
            "primary_training_lag": PRIMARY_LAG,
            "variant_training_lag": VARIANT_LAG,
            "book_nw_lag": BOOK_NW_LAG,
            "n_placebo": n_placebo,
        },
        "seal": {"latest_date_loaded": dict(LOADED), "last_readable": cfg.data_end.isoformat()},
        "data": {
            "sessions": cal.n,
            "first_session": cal.days[0].isoformat(),
            "last_session": cal.days[-1].isoformat(),
            "release_minutes": list(inp.slots.minutes),
            "ops1_operations": inp.n_ops,
            "cells_defined_v1": len(build_cells(real1, inp.bases, cal.n, inp.slots, LISTS_V1)),
            "cells_defined_v2": len(build_cells(real2, inp.bases, cal.n, inp.slots, LISTS_V2)),
        },
        "clocks": {
            n: {
                "events": len(c.d),
                "dropped_no_mark": inp.dropped[n],
                "per_test_year": {str(y): int((cal.year[c.d] == y).sum()) for y in years},
            }
            for n, c in inp.clocks.items()
        },
        "clockwf1_reproduction": {
            "lists": "CLOCKWF-1 (21 clocks, W1-W4, 12 instruments)",
            "primary_lag_auto": s1,
            "placebo_primary_full": p1,
        },
        "clockwf2_primary_lag_auto": s2,
        "clockwf2_variant_lag_10": summarise(v2_lag10, cal, years),
        "clockwf2_placebo_primary": p2,
        "cells_most_held": {
            DECISION: most_held(v2, dec_years),
            "2013-2024": most_held(v2, years),
        },
        "held_composition": {
            DECISION: held_composition(v2, dec_years),
            "2013-2024": held_composition(v2, years),
        },
        "verdict": verdict,
    }
    (OUT / cfg.out_name).write_text(json.dumps(results, indent=1, default=str) + "\n")
    return results


NOTE: Final = "L0 batch 44 screen H (Claude); rulings in L0/claude/b44h/REPORT.md"


def trial_records(res: dict[str, Any]) -> list[dict[str, Any]]:
    """trials.jsonl rows: the CLOCKWF-2 book (H1) and the new-only book (NEW), both periods."""
    rows: list[dict[str, Any]] = []
    samples = {"2013-2018": "development", "2019-2024": "validation"}
    s2 = res["clockwf2_primary_lag_auto"]
    pl = res["clockwf2_placebo_primary"]
    for cand, book in (("CLOCKWF-2/H1/b44h", "full"), ("CLOCKWF-2/NEW/b44h", "new_only")):
        for period, sample in samples.items():
            st = s2["periods"][book][period]
            n = st["sessions"]
            vals = [
                ("sharpe", st["sharpe"], "ratio", n),
                ("nw_t_lag10", st["nw_t_lag10"], "t", n),
                ("mean_bp_per_session", st["mean_daily_net_bp"], "bp", n),
                ("years_positive", float(st["years_positive"]), "count", n),
            ]
            if book in pl and period in pl[book]:
                vals += [
                    ("placebo_percentile", pl[book][period]["percentile"], "pct", pl["n"]),
                    ("placebo_p95_sharpe", pl[book][period]["p95"], "ratio", pl["n"]),
                ]
            vals += [
                (f"sharpe_{y}", s2["years"][str(y)][f"sharpe_{book}"], "ratio", 1)
                for y in st["years"]
            ]
            if cand.endswith("H1/b44h") and sample == "validation" and res["verdict"]:
                vals.append(("pass_gates_1_2", float(res["verdict"]["pass_gates_1_2"]), "bool", 1))
            for metric, value, unit, n_obs in vals:
                v = float(value)
                if not math.isfinite(v):
                    msg = f"{cand} {sample} {metric} is not finite"
                    raise ValueError(msg)
                rows.append(
                    {
                        "candidate_id": cand,
                        "run_id": "claude-r1-20261209",
                        "sample": sample,
                        "metric": metric,
                        "value": round(v, 6),
                        "unit": unit,
                        "n_obs": int(n_obs),
                        "cost_id": "desk-v1+tick-v1",
                        "code": res["code_sha256"],
                        "status": "ok",
                        "note": NOTE,
                    }
                )
    return rows


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--counts-only``, ``--test-years``, ``--placebo``."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--test-years", default=None, help="e.g. 2013-2024 (default) or 2019,2020")
    ap.add_argument("--counts-only", action="store_true", help="write counts.json and stop")
    ap.add_argument("--placebo", type=int, default=N_PLACEBO)
    args = ap.parse_args(argv)
    years = parse_years(args.test_years) if args.test_years else None
    cfg = make_config(years)
    if args.counts_only:
        res = write_counts(cfg)
        print(json.dumps({k: v["per_year"] for k, v in res["clocks"].items()}))
        return 0
    res = run(cfg, args.placebo)
    if args.placebo == N_PLACEBO and cfg.test_years == DEFAULT_YEARS:
        rows = trial_records(res)
        (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    show = {
        "verdict": res["verdict"],
        "v1": res["clockwf1_reproduction"]["primary_lag_auto"]["periods"]["full"],
        "v2": {
            b: res["clockwf2_primary_lag_auto"]["periods"][b]
            for b in ("full", "new_only", "new_only_strict")
        },
        "latest_date_loaded": max(LOADED.values()),
    }
    print(json.dumps(show, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
