# ruff: noqa: PLR0915
"""CLOCKWF-2 (L0 batch 44, screen G): the frozen CLOCKWF-1 machine with longer lists.

Binding text: ``research/signals/L0/batch_2026-12-09_b44_clockwf2.md`` (pre-registration) and the
frozen machine ``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` (sha256 ``8a0b623d...``,
rulings in its ``RECON.md``). This file is a copy of that script in which only the lists grow:
clocks, instruments and windows (``LISTS_V2``); the selection, lag, sizing, netting, costs and
placebo are the frozen ones. ``LISTS_V1`` reruns the original CLOCKWF-1 lists through this code.
The added rulings are ``RULINGS_B44G``. Run from the repo root::

    uv run --locked python research/signals/L0/claude/b44g/run_b44g.py            # full run
    uv run --locked python research/signals/L0/claude/b44g/run_b44g.py --counts   # clocks only

Test years 2013-2024 only; data are loaded through 2024-12-31 and any later test year is refused
(there is no post-pass read in this batch). Writes ``results.json``: aggregates only (no price
level, no trade ledger, no cost parameter).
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
OUT_DEFAULT: Final = "results.json"
SEAL_END: Final = date(2024, 12, 31)  # last date this run may read
LAST_SEALED_YEAR: Final = 2024
FIRST_TEST_YEAR: Final = 2013
DEFAULT_YEARS: Final = tuple(range(2013, 2025))
PERIODS: Final[dict[str, tuple[int, int]]] = {
    "2013-2018": (2013, 2018),
    "2019-2024": (2019, 2024),
}
DECISION: Final = "2019-2024"
K_DV01: Final = desk_cost.DECISION_K
T_MIN: Final = 2.5
MIN_TRAIN: Final = 30
PRIMARY_LAG: Final[Lag] = "auto"  # training NW lag (frozen ruling 5)
VARIANT_LAG: Final[Lag] = 10  # reported only
BOOK_NW_LAG: Final = 10  # book NW t on the daily net (frozen ruling 8)
N_PLACEBO: Final = 200
SEED: Final = 20261209
ANNUAL: Final = 252.0
OPS_FROM: Final = date(2024, 5, 1)
STIR_SWITCH: Final = marks.STIR_SWITCH
# CLOCKWF-1 H1 gates (frozen, reported for the V1 rerun)
PASS_SHARPE: Final = 0.7
PASS_T: Final = 2.0
PASS_YEARS: Final = 4
PASS_PLACEBO_PCT: Final = 95.0
# CLOCKWF-2 gates (batch 44 pass rule)
PASS2_SHARPE: Final = 1.2
PASS2_T: Final = 2.5
PASS2_YEARS: Final = 5
CLOCKWF1_SHARPE: Final = 1.04  # CLOCKWF-1 2019-2024 Sharpe named in the pre-registration
FOMC_MINUTES_MIN: Final = 14 * 60
MARK_MIN: Final = 900  # 15:00 New York, minutes after midnight
DAY: Final = 2000  # time code = session index * DAY + minute of the New York day
KIND_MM, KIND_PRE, KIND_POST = 0, 1, 2
BILL_DEFAULT_CLOSE: Final = "11:30"  # pre-registration: close time from the file or 11:30
CLAIMS_MIN: Final = 8 * 60 + 30
COT_MIN: Final = 15 * 60 + 30
TFF_DIR: Final = DATA_DIR / "positioning" / "cftc_tff"

TREASURY: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
# STIR packs: base name -> forward positions (red = the frozen "PACK"; white and green added)
PACKS: Final[dict[str, tuple[int, int]]] = {"PACK": (5, 8), "PACK_W": (1, 4), "PACK_G": (9, 12)}
BASES: Final = (*TREASURY, *PACKS)
BASE_INDEX: Final = {b: i for i, b in enumerate(BASES)}
# Every instrument either list may use; legs sum to one unit of absolute DV01.
INSTRUMENTS: Final[dict[str, tuple[tuple[str, float], ...]]] = {
    **{r: ((r, 1.0),) for r in TREASURY},
    "ZT/ZF": (("ZT", 0.5), ("ZF", -0.5)),
    "ZF/ZN": (("ZF", 0.5), ("ZN", -0.5)),
    "ZN/ZB": (("ZN", 0.5), ("ZB", -0.5)),
    "ZB/UB": (("ZB", 0.5), ("UB", -0.5)),
    "ZT/ZN": (("ZT", 0.5), ("ZN", -0.5)),
    "PACK": (("PACK", 1.0),),
    "PACK_W": (("PACK_W", 1.0),),
    "PACK_G": (("PACK_G", 1.0),),
    "ZT/ZF/ZN": (("ZT", 0.25), ("ZF", -0.5), ("ZN", 0.25)),
    "ZF/ZN/ZB": (("ZF", 0.25), ("ZN", -0.5), ("ZB", 0.25)),
    "ZN/UB": (("ZN", 0.5), ("UB", -0.5)),
}
PACK_INSTRUMENTS: Final = frozenset(PACKS)  # outside the OPS-1 footprint (frozen ruling 9)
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
BILL_CLOCKS: Final[dict[str, tuple[str, ...]]] = {
    "bill_short": ("4-Week", "6-Week", "8-Week"),
    "bill_13_26": ("13-Week", "26-Week"),
    "bill_52": ("52-Week",),
}
UNTIMED: Final = frozenset(
    {"month_end", "quarter_end", "coupon15", "first_session", "fomc_blackout", "fnd"}
)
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
ADDED_CLOCKS: Final = (
    "fomc_sep",
    "fomc_nonsep",
    *TIPS_TENORS,
    *BILL_CLOCKS,
    "frn",
    "claims",
    "first_session",
    "fomc_blackout",
    "fnd",
    "cot",
)
REPLACED_CLOCKS: Final = frozenset({"fomc_statement", "auc_tips"})
CLOCKS_V2: Final = (*(c for c in CLOCKS_V1 if c not in REPLACED_CLOCKS), *ADDED_CLOCKS)
CLOCKS: Final = CLOCKS_V2  # default order


@dataclass(frozen=True, slots=True, kw_only=True)
class Lists:
    """The lists the machine may choose from (the only thing CLOCKWF-2 changes)."""

    name: str
    clocks: tuple[str, ...]
    windows: tuple[str, ...]
    instruments: tuple[str, ...]


LISTS_V1: Final = Lists(
    name="CLOCKWF-1",
    clocks=CLOCKS_V1,
    windows=("W1", "W2", "W3", "W4"),
    instruments=(*TREASURY, "ZT/ZF", "ZF/ZN", "ZN/ZB", "ZB/UB", "ZT/ZN", "PACK"),
)
LISTS_V2: Final = Lists(
    name="CLOCKWF-2",
    clocks=CLOCKS_V2,
    windows=("W0", "W1", "W2", "W3", "W4", "W5"),
    instruments=(*LISTS_V1.instruments, "PACK_W", "PACK_G", "ZT/ZF/ZN", "ZF/ZN/ZB", "ZN/UB"),
)
WINDOWS: Final = LISTS_V2.windows


def is_new_cell(clock: str, window: str, instrument: str) -> bool:
    """True for a cell CLOCKWF-1 could not hold: new clock, window or instrument."""
    return (
        clock not in LISTS_V1.clocks
        or window not in LISTS_V1.windows
        or instrument not in LISTS_V1.instruments
    )


type CellFilter = Callable[[str, str, str], bool]  # (clock, window, instrument) -> drop?


def _drop_clocks(names: frozenset[str]) -> CellFilter:
    return lambda clock, _w, _i: clock in names


def _drop_old(clock: str, window: str, instrument: str) -> bool:
    return not is_new_cell(clock, window, instrument)


SPLIT_CLOCKS: Final = frozenset({"fomc_sep", "fomc_nonsep", *TIPS_TENORS})


def _drop_old_strict(clock: str, window: str, instrument: str) -> bool:
    return _drop_old(clock, window, instrument) or (
        clock in SPLIT_CLOCKS and window in LISTS_V1.windows and instrument in LISTS_V1.instruments
    )


BOOKS: Final[dict[str, CellFilter]] = {
    "full": _drop_clocks(frozenset()),
    "ex_month_end": _drop_clocks(frozenset({"month_end"})),
    "ex_month_quarter_end": _drop_clocks(frozenset({"month_end", "quarter_end"})),
    "new_only": _drop_old,
    "new_only_strict": _drop_old_strict,
}
PLACEBO_BOOKS: Final[dict[str, CellFilter]] = {"full": BOOKS["full"], "new_only": _drop_old}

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

RULINGS_B44G: Final = (
    "G1 Lists only: the frozen rulings 1-12 hold with the longer lists; ruling 13's post-pass "
    "read is removed (no 2025-2026 read in batch 44): every year after 2024 is refused before "
    "anything is read, and data are cut at 2024-12-31.",
    "G2 Bills (auctions.parquet, security_type bill, by security_term = the auctioned tenor; "
    "original_security_term names the first issue of a reopened bill and is not used): "
    "bill_short = 4-, 6- and 8-week (the 6-week bill is recorded as the 42-day cash management "
    "bill; every other CMB and the 17-week bill are not listed and are left out), bill_13_26 = "
    "13- and 26-week, bill_52 = 52-week. Close time = close_time_et, or 11:30 when missing. One "
    "event per session at the earliest close of that clock's auctions on the day.",
    "G3 FRN: auctions.parquet security_type frn (2-year FRN, new issues and reopenings), "
    "close_time_et or 11:30.",
    "G4 TIPS: treasury_auctions_notes_bonds.csv TIPS by original_security_term 5-, 10- and "
    "30-Year (three clocks replacing auc_tips; the two 2009 20-year TIPS reopenings are in no "
    "clock), closing_time_comp.",
    "G5 FOMC: statements dated in sep_medians.csv (SEP released with the statement, 2012-01 on) "
    "form fomc_sep; every other statement of the frozen clock (scheduled or not) forms "
    "fomc_nonsep; the pooled fomc_statement clock is replaced by the two (the pre-registration's "
    "'separate clock from non-SEP statements'). The three 2011 statement-day SEPs (before the "
    "file) are in fomc_nonsep. Times from fomc_events.csv as frozen.",
    "G6 Claims: every Thursday 08:30 New York; Wednesday when the Thursday is a federal holiday "
    "(pandas USFederalHolidayCalendar, observed dates: Thanksgiving, and Christmas, New Year, "
    "Independence Day and Veterans Day when they fall on a Thursday). Built by date from the DOL "
    "rule; 08:30 BLS days are kept.",
    "G7 first_session: the first master session of each calendar month (untimed).",
    "G8 FOMC blackout: scheduled meetings only (fomc_events scheduled = 1). First day = the "
    "statement date for a one-day meeting, the day before for a two-day meeting (from the "
    "meeting label). Blackout starts at midnight on the second Saturday before the first day "
    "(Fed external communications policy); the event is the next master session (untimed).",
    "G9 First notice day: Treasury futures FND = last CBOT business day of the month before the "
    "delivery month (Feb, May, Aug, Nov; CME rule as coded in ustalpha.studies.roll2."
    "first_notice_day); untimed. It falls on the month-end session of those months.",
    "G10 COT: as-of dates from the TFF files on disk (partitions 2009-2024 only); release date "
    "by ustalpha.data.positioning.cot_release_date (Friday of the as-of week; the next federal "
    "business day when a federal holiday falls between the as-of date and that Friday); 15:30 New "
    "York. Shutdown backlogs (2013-10, 2018-12..2019-03) have no published per-report dates: "
    "those releases are dropped. Releases after 2024-12-31 are cut. Several as-of dates released "
    "the same day count once.",
    "G11 A release after the 15:00 mark (COT at 15:30): W3 (release + 1 minute to mark D) does "
    "not exist, because mark D precedes the release. W2 runs from mark D-1 to 15:29 on D (it "
    "spans mark D; no roll inside, the contract held into mark D is exited at 15:29).",
    "G12 Windows W0 = mark D-5 to mark D-3 and W5 = mark D+2 to mark D+5 (kind mark-to-mark, as "
    "W1 and W4). Instruments: white (forward positions 1-4) and green (9-12) GE/SR3 packs built "
    "exactly as the red pack (tick-v1); flies ZT/ZF/ZN and ZF/ZN/ZB with legs +0.25/-0.5/+0.25 "
    "unit (DV01 1:-2:1, one unit of absolute DV01); ZN/UB +0.5/-0.5.",
    "G13 A clock date that is not a master session (no ZN 15:00 mark) is dropped, as frozen; "
    "duplicates on one session count once.",
    "G14 New-only book: the CLOCKWF-2 book restricted to its held cells whose clock, window or "
    "instrument is not in the CLOCKWF-1 lists (sizes unchanged). The split clocks (fomc_sep, "
    "fomc_nonsep, the three TIPS tenors) count as new clocks; a stricter variant that counts "
    "them as old is reported for information.",
    "G15 Placebo as frozen: the free pool is the sessions that are no real date of any clock of "
    "the run's list; with the weekly clocks that pool is small, and the shortfall is reported.",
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
    """Validate the request: no year after 2024 (no post-pass read in this batch).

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


def first_session_sessions(cal: Calendar) -> IntArray:
    """Index of the first session of each calendar month."""
    return np.flatnonzero(np.r_[True, cal.month[1:] != cal.month[:-1]]).astype(np.int64)


def claims_dates(start: date, end: date) -> list[date]:
    """Initial jobless claims release days: Thursdays, Wednesday when Thursday is a federal holiday.

    Built by date from the DOL rule (no data read), so every date is known years ahead.
    """
    hol = {
        d.date()
        for d in USFederalHolidayCalendar().holidays(
            pd.Timestamp(start) - pd.Timedelta(days=7), pd.Timestamp(end) + pd.Timedelta(days=7)
        )
    }
    out: list[date] = []
    d = start + timedelta(days=(3 - start.weekday()) % 7)
    while d <= end:
        out.append(d - timedelta(days=1) if d in hol else d)
        d += timedelta(days=7)
    return [x for x in out if start <= x <= end]


def meeting_first_day(statement: date, label: str) -> date:
    """First day of an FOMC meeting from its statement date and label ('June 18-19 Meeting')."""
    head = label.split("Meeting", maxsplit=1)[0]
    return statement - timedelta(days=1) if re.search(r"\d+\s*-\s*\d+", head) else statement


def blackout_saturday(first_day: date) -> date:
    """The second Saturday before the first day of a meeting (blackout starts at its midnight)."""
    back = (first_day.weekday() - 5) % 7 or 7
    return first_day - timedelta(days=back + 7)


def fnd_dates(first_year: int, end: date) -> list[date]:
    """First notice days of the quarterly Treasury futures (CME rule) from ``first_year`` to end."""
    out = [first_notice_day(y, m) for y in range(first_year, end.year + 2) for m in (3, 6, 9, 12)]
    return [d for d in out if d <= end]


def cot_releases(asof: Iterable[date], end: date) -> tuple[list[date], int]:
    """Distinct COT release dates (published rule) on or before ``end``; and the estimates dropped.

    The as-of date (a Tuesday, or Monday/Wednesday in holiday weeks) precedes its release by
    two or more days; releases whose date is only an upper bound (shutdown backlogs) are dropped.
    """
    out: set[date] = set()
    estimated = 0
    for a in sorted(set(asof)):
        rel, est = cot_release_date(a)
        if est:
            estimated += 1
            continue
        if rel <= end:
            out.add(rel)
    return sorted(out), estimated


def bill_events(auctions: pd.DataFrame, terms: Sequence[str]) -> tuple[list[date], list[int]]:
    """Auction sessions and close minutes of the bills with ``security_term`` in ``terms``.

    The 6-week bill is the 42-day cash management bill of the file; other CMBs are left out.
    Sorted by (date, close) so that a day's earliest close is the one kept.
    """
    b = auctions.loc[auctions["security_type"].eq("bill")]
    regular = b["security_term"].isin(terms) & ~b["cash_management_bill"].astype(bool)
    six = b["security_term"].eq("42-Day") & b["cash_management_bill"].astype(bool)
    sel = b.loc[regular | (six if "6-Week" in terms else False)]
    close = sel["close_time_et"].fillna(BILL_DEFAULT_CLOSE).map(_hhmm)
    pairs = sorted(zip(sel["auction_date"], close, strict=True))
    return [d for d, _ in pairs], [m for _, m in pairs]


def _auctions_parquet(root: Path, end: date) -> pd.DataFrame:
    path = root / "data" / "cash" / "securities" / "auctions.parquet"
    cols = ["auction_date", "security_type", "security_term", "cash_management_bill"]
    a = pd.read_parquet(path, columns=[*cols, "close_time_et"])
    a = a.assign(auction_date=pd.to_datetime(a["auction_date"]).dt.date)
    a = a.loc[(a["auction_date"] <= end) & (a["auction_date"] >= date(2009, 1, 1))]
    guard("auctions.parquet", a["auction_date"], end)
    return a.reset_index(drop=True)


def _tff_asof(end: date) -> list[date]:
    """COT as-of dates from the TFF files of the years up to ``end`` (later partitions unread)."""
    parts = [TFF_DIR / f"year={y}" for y in range(2009, end.year + 1)]
    frames = [pd.read_parquet(p, columns=["report_date"]) for p in parts if p.exists()]
    days = pd.to_datetime(pd.concat(frames, ignore_index=True)["report_date"]).dt.date
    days = days.loc[days <= end]
    guard("cftc_tff", days, end)
    return sorted(set(days))


def raw_calendars(root: Path, end: date) -> RawClocks:
    """Dated, timed events of every file- or rule-based timed clock, cut at ``end``."""
    out: RawClocks = {}
    cal_dir, ev_dir = root / "configs" / "calendars", root / "configs" / "events"
    fd = _csv(cal_dir / "fomc_dates.csv", "date", end)
    fe = _csv(cal_dir / "fomc_events.csv", "date", end)
    sep = set(_csv(cal_dir / "sep_medians.csv", "release_date", end)["release_date"])
    times = dict(zip(fe["date"], fe["statement_et"], strict=True))
    st = fd.loc[fd["kind"].eq("statement"), "date"].tolist()
    missing = [d for d in st if d not in times]
    # Amendment 2 (2026-12-09): a "statement" with no meeting time (2025-08-22, the revised
    # longer-run framework statement, no policy meeting) is not a policy-statement clock event.
    DROPPED_STATEMENTS.extend(missing)
    st = [d for d in st if d in times]
    out["fomc_statement"] = (st, [_hhmm(times[d]) for d in st])
    for name, keep in (("fomc_sep", True), ("fomc_nonsep", False)):
        sub = [d for d in st if (d in sep) == keep]
        out[name] = (sub, [_hhmm(times[d]) for d in sub])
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
    for clock, term in TIPS_TENORS.items():
        sub = tips.loc[tips["original_security_term"].eq(term)]
        out[clock] = (sub["auction_date"].tolist(), [_hhmm(t) for t in sub["closing_time_comp"]])
    ref = _csv(cal_dir / "treasury_refunding.csv", "statement_date", end)
    ref = ref.sort_values("statement_date")
    rt = ["09:00" if t.strip().upper() == "NOT STATED" else t for t in ref["statement_time_et"]]
    out["refunding"] = (ref["statement_date"].tolist(), [_hhmm(t) for t in rt])
    bills = _auctions_parquet(root, end)
    for clock, terms in BILL_CLOCKS.items():
        out[clock] = bill_events(bills, terms)
    frn = bills.loc[bills["security_type"].eq("frn")]
    pairs = sorted(
        zip(
            frn["auction_date"],
            frn["close_time_et"].fillna(BILL_DEFAULT_CLOSE).map(_hhmm),
            strict=True,
        )
    )
    out["frn"] = ([d for d, _ in pairs], [m for _, m in pairs])
    cl = claims_dates(date(2009, 1, 1), end)
    out["claims"] = (cl, [CLAIMS_MIN] * len(cl))
    cot, n_est = cot_releases(_tff_asof(end), end)
    COT_ESTIMATED.clear()
    COT_ESTIMATED.append(n_est)
    out["cot"] = (cot, [COT_MIN] * len(cot))
    return out


COT_ESTIMATED: list[int] = []


def blackout_dates(root: Path, end: date) -> list[date]:
    """Blackout-start Saturdays of the scheduled FOMC meetings with a statement up to ``end``."""
    cal_dir = root / "configs" / "calendars"
    fd = _csv(cal_dir / "fomc_dates.csv", "date", end)
    fe = _csv(cal_dir / "fomc_events.csv", "date", end)
    scheduled = set(fe.loc[fe["scheduled"].eq("1"), "date"])
    st = fd.loc[fd["kind"].eq("statement") & fd["date"].isin(scheduled)]
    return sorted(
        blackout_saturday(meeting_first_day(d, str(lab)))
        for d, lab in zip(st["date"], st["meeting"], strict=True)
    )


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


def _untimed(name: str, idx: IntArray) -> Clock:
    idx = np.unique(idx).astype(np.int64)
    return Clock(name=name, d=idx, slot=np.full(len(idx), -1, dtype=np.int64))


def build_clocks(
    cal: Calendar,
    raw: RawClocks,
    slots: Slots,
    *,
    blackout: Sequence[date] = (),
    fnd: Sequence[date] = (),
    names: Sequence[str] = CLOCKS,
) -> tuple[dict[str, Clock], dict[str, int]]:
    """The requested clocks on the master calendar and the count of events dropped (no ZN mark)."""
    clocks: dict[str, Clock] = {}
    dropped: dict[str, int] = {}
    days = np.array(cal.days, dtype=object)
    sat = np.searchsorted(days, np.array(list(blackout), dtype=object), side="right")
    fnd_in = [d for d in fnd if cal.days[0] <= d <= cal.days[-1]]
    fnd_idx = np.array([cal.pos[d] for d in fnd_in if d in cal.pos], dtype=np.int64)
    for name, idx in (
        ("month_end", month_end_sessions(cal)),
        ("quarter_end", quarter_end_sessions(cal)),
        ("coupon15", coupon15_sessions(cal)),
        ("first_session", first_session_sessions(cal)),
        ("fomc_blackout", sat[(sat < cal.n) & (sat > 0)].astype(np.int64)),
        ("fnd", fnd_idx),
    ):
        clocks[name] = _untimed(name, idx)
        dropped[name] = len(fnd_in) - len(fnd_idx) if name == "fnd" else 0
    for name, (dd, minutes) in raw.items():
        clocks[name], dropped[name] = clock_from_dates(name, cal, dd, minutes, slots)
    missing = [c for c in names if c not in clocks]
    if missing:
        msg = f"clocks not built: {missing}"
        raise ValueError(msg)
    return {c: clocks[c] for c in names}, {c: dropped[c] for c in names}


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
    after_mark = timed and bool(len(d)) and bool((slot_min >= MARK_MIN).all())
    match window:
        case "W0":
            kind, a, b = KIND_MM, d - 5, d - 3
        case "W1":
            kind, a, b = KIND_MM, d - 3, d - 1
        case "W2" if timed:
            kind, a, b = KIND_PRE, d - 1, d.copy()
        case "W2":
            kind, a, b = KIND_MM, d - 1, d.copy()
        case "W3" if timed and not after_mark:  # ruling G11: no W3 after the 15:00 mark
            kind, a, b = KIND_POST, d.copy(), d.copy()
        case "W3":
            return None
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
    """Every defined cell of every clock in ``lists`` (972 with the CLOCKWF-1 lists)."""
    cells: list[Cell] = []
    used = sorted(
        {b for i in lists.instruments for b, _ in INSTRUMENTS[i]}, key=BASE_INDEX.__getitem__
    )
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
        if c.instrument not in PACK_INSTRUMENTS and footprints:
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
    order = dict.fromkeys(c.clock for c in cells)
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


def book_legs(held: Iterable[Held], drop: CellFilter | None = None) -> LegEvents:
    """Legs of every traded event of the held cells not dropped by ``drop`` (signed sizes)."""
    names = ("base", "kind", "a", "b", "d", "slot", "size")
    parts: dict[str, list[npt.NDArray[Any]]] = {k: [] for k in names}
    for h in held:
        c = h.cell
        if (drop is not None and drop(c.clock, c.window, c.instrument)) or not h.test.any():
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


def period_stats(
    net: FloatArray, cal: Calendar, years: Sequence[int], gross: FloatArray | None = None
) -> dict[str, Any]:
    """Daily-ledger statistics of the sessions in ``years``."""
    m = np.isin(cal.year, list(years))
    x = net[m]
    extra: dict[str, Any] = {"active_sessions": int((x != 0).sum())}
    if gross is not None:
        extra |= {
            "gross_sharpe": round(sharpe(gross[m]), 4),
            "mean_daily_gross_bp": round(float(gross[m].mean()), 5),
        }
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
        **extra,
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class Machine:
    """One run of the machine on one calendar set."""

    held: dict[int, list[Held]]
    net: dict[str, FloatArray]  # book -> daily net
    gross: dict[str, FloatArray]  # book -> daily gross
    n_cells: int


def run_machine(
    clocks: Mapping[str, Clock],
    bases: Mapping[str, Base],
    cal: Calendar,
    *,
    slots: Slots,
    years: Sequence[int],
    lag: Lag,
    footprints: Sequence[tuple[int, int]],
    books: Mapping[str, CellFilter] = BOOKS,
    lists: Lists = LISTS_V2,
) -> Machine:
    """Cells, walk-forward selection, sizes and netted daily books."""
    cells = build_cells(clocks, bases, cal.n, slots, lists)
    held = {y: select_year(cells, cal, y, lag, footprints) for y in years}
    every = [h for hs in held.values() for h in hs]
    base_list = [bases[b] for b in BASES]
    net: dict[str, FloatArray] = {}
    gross_d: dict[str, FloatArray] = {}
    for book, drop in books.items():
        gross, cost = ledger(base_list, book_legs(every, drop), cal.n, slots)
        net[book] = gross - cost
        gross_d[book] = gross
    return Machine(held=held, net=net, gross=gross_d, n_cells=len(cells))


def periods_for(years: Sequence[int]) -> dict[str, list[int]]:
    """Reported periods: each named period's years that are test years of this run."""
    out: dict[str, list[int]] = {}
    for name, (a, b) in PERIODS.items():
        ys = [y for y in years if a <= y <= b]
        if ys:
            out[name] = ys
    return out


def placebo_clocks(
    real: Mapping[str, Clock],
    cal: Calendar,
    rng: np.random.Generator,
    margin: int = 3,
    *,
    own_only: bool = False,
) -> tuple[dict[str, Clock], int]:
    """Fake calendars: same count per (year, weekday), dates off every real clock date.

    ``own_only`` (b44g sensitivity, never deciding): each clock's dates avoid only its own real
    dates, so the weekly clocks are not starved by the other clocks' dates.
    """
    used = np.zeros(cal.n, dtype=bool)
    for c in real.values():
        used[c.d] = True
    free = ~used
    free[:margin] = False
    free[cal.n - margin :] = False
    shortfall = 0
    out: dict[str, Clock] = {}
    shared_free = free
    for name, c in real.items():
        if own_only:
            free = np.ones(cal.n, dtype=bool)
            free[c.d] = False
            free[:margin] = False
            free[cal.n - margin :] = False
        else:
            free = shared_free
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
    """Harness 15:00 marks of the six roots through 2024-12-31 (GSW cut there first).

    Uses the public reader (sample ``recent``, which refuses anything after 2024-12-31).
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
    """GE/SR3 pack ``name`` (settlements, legs fixed at entry, leg-level intraday prices)."""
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


ALL_CLOCKS: Final = tuple(dict.fromkeys((*CLOCKS_V1, *CLOCKS_V2)))


def load_clocks(cal: Calendar, cfg: RunConfig) -> tuple[Slots, dict[str, Clock], dict[str, int]]:
    """Release slots and every clock of either list on the master calendar (no price read)."""
    raw = raw_calendars(REPO_ROOT, cfg.data_end)
    slots = slots_of(raw)
    blackout = blackout_dates(REPO_ROOT, cfg.data_end)
    fnd = fnd_dates(2009, cfg.data_end)
    clocks, dropped = build_clocks(cal, raw, slots, blackout=blackout, fnd=fnd, names=ALL_CLOCKS)
    return slots, clocks, dropped


def load_inputs(cfg: RunConfig) -> Inputs:
    """Calendar, clocks, six Treasury roots, three STIR packs and the OPS-1 footprint."""
    tm = load_treasury_marks(cfg)
    cal = make_calendar(sorted(set(tm.loc[tm["root"].eq("ZN"), "session_date"])))
    slots, clocks, dropped = load_clocks(cal, cfg)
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
        "cells_defined": mach.n_cells,
        "periods": {
            b: {p: period_stats(mach.net[b], cal, ys, mach.gross[b]) for p, ys in per.items()}
            for b in mach.net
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
                    "new": is_new_cell(h.cell.clock, h.cell.window, h.cell.instrument),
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


def most_held(mach: Machine, years: Sequence[int], top: int = 25) -> list[dict[str, Any]]:
    """Cells ranked by the number of test years they were held (ties by key)."""
    count: Counter[str] = Counter()
    late: Counter[str] = Counter()
    signs: dict[str, set[int]] = {}
    new: dict[str, bool] = {}
    for y in years:
        for h in mach.held[y]:
            k = h.cell.key
            count[k] += 1
            late[k] += int(y >= PERIODS[DECISION][0])
            signs.setdefault(k, set()).add(h.sign)
            new[k] = is_new_cell(h.cell.clock, h.cell.window, h.cell.instrument)
    ranked = sorted(count, key=lambda k: (-count[k], k))[:top]
    return [
        {
            "cell": k,
            "new": new[k],
            "years_held": count[k],
            "years_held_2019_2024": late[k],
            "signs": sorted(signs[k]),
        }
        for k in ranked
    ]


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def clock_counts(
    clocks: Mapping[str, Clock], dropped: Mapping[str, int], cal: Calendar, names: Sequence[str]
) -> dict[str, Any]:
    """Events per calendar year (all loaded years) of each clock, and the dates dropped."""
    years = sorted(set(cal.year.tolist()))
    return {
        name: {
            "events": len(clocks[name].d),
            "dropped_no_mark": int(dropped[name]),
            "per_year": {str(y): int((cal.year[clocks[name].d] == y).sum()) for y in years},
        }
        for name in names
    }


def free_pool(clocks: Mapping[str, Clock], cal: Calendar, margin: int = 3) -> dict[str, int]:
    """Sessions per year that are no real date of any clock (the placebo's draw pool)."""
    used = np.zeros(cal.n, dtype=bool)
    for c in clocks.values():
        used[c.d] = True
    used[:margin] = True
    used[cal.n - margin :] = True
    return {str(y): int((~used & (cal.year == y)).sum()) for y in sorted(set(cal.year.tolist()))}


def placebo_runs(
    inp: Inputs,
    lists: Lists,
    years: Sequence[int],
    n_placebo: int,
    *,
    pbooks: Mapping[str, CellFilter],
    real_net: Mapping[str, FloatArray],
    own_only: bool = False,
) -> dict[str, Any]:
    """``n_placebo`` fake calendars through the machine; percentiles of the real books."""
    cal = inp.cal
    clocks = {c: inp.clocks[c] for c in lists.clocks}
    common = {"slots": inp.slots, "years": years, "footprints": inp.footprints, "lists": lists}
    per = periods_for(years)
    pl: dict[str, dict[str, list[float]]] = {b: {p: [] for p in per} for b in pbooks}
    shortfall = 0
    real_events = sum(len(c.d) for c in clocks.values())
    fake_events = 0
    for k in range(n_placebo):
        rng = np.random.default_rng(SEED + k)
        fake, sf = placebo_clocks(clocks, cal, rng, own_only=own_only)
        shortfall += sf
        fake_events += sum(len(c.d) for c in fake.values())
        m = run_machine(fake, inp.bases, cal, lag=PRIMARY_LAG, books=pbooks, **common)
        for b in pbooks:
            for p, ys in per.items():
                pl[b][p].append(sharpe(m.net[b][np.isin(cal.year, ys)]))
        if (k + 1) % 25 == 0:
            tag = "own-only" if own_only else "frozen"
            print(f"{lists.name} placebo ({tag}) {k + 1}/{n_placebo}", file=sys.stderr)
    out: dict[str, Any] = {
        "n": n_placebo,
        "pool": "own dates only (sensitivity)" if own_only else "frozen (off every clock date)",
        "fake_dates_off_weekday": shortfall,
        "fake_to_real_event_ratio": round(fake_events / max(real_events * n_placebo, 1), 4),
    }
    for b in pbooks:
        out[b] = {}
        for p, ys in per.items():
            if not n_placebo:
                continue
            v = np.array(pl[b][p])
            real = sharpe(real_net[b][np.isin(cal.year, ys)])
            out[b][p] = {
                "percentile": _pct(v, real),
                "p50": round(float(np.percentile(v, 50)), 4),
                "p95": round(float(np.percentile(v, 95)), 4),
                "p99": round(float(np.percentile(v, 99)), 4),
            }
    return out


def run_lists(
    inp: Inputs,
    lists: Lists,
    years: Sequence[int],
    n_placebo: int,
    books: Mapping[str, CellFilter],
    *,
    sensitivity: bool = False,
) -> dict[str, Any]:
    """Primary run, lag-10 variant and placebo of one set of lists."""
    cal = inp.cal
    clocks = {c: inp.clocks[c] for c in lists.clocks}
    common = {"slots": inp.slots, "years": years, "footprints": inp.footprints, "lists": lists}
    primary = run_machine(clocks, inp.bases, cal, lag=PRIMARY_LAG, books=books, **common)
    variant = run_machine(
        clocks, inp.bases, cal, lag=VARIANT_LAG, books={"full": BOOKS["full"]}, **common
    )
    pbooks = {b: f for b, f in PLACEBO_BOOKS.items() if b in books}
    placebo = placebo_runs(inp, lists, years, n_placebo, pbooks=pbooks, real_net=primary.net)
    placebo["free_pool_per_year"] = free_pool(clocks, cal)
    out = {
        "lists": {
            "clocks": list(lists.clocks),
            "windows": list(lists.windows),
            "instruments": list(lists.instruments),
        },
        "primary_lag_auto": summarise(primary, cal, years),
        "variant_lag_10": summarise(variant, cal, years)["periods"],
        "placebo_primary": placebo,
        "most_held": most_held(primary, years),
    }
    if sensitivity:
        out["placebo_own_dates_sensitivity"] = placebo_runs(
            inp, lists, years, n_placebo, pbooks=pbooks, real_net=primary.net, own_only=True
        )
    return out


def verdicts(v2: dict[str, Any], v1: dict[str, Any]) -> dict[str, Any]:
    """Batch 44 pass rule (CLOCKWF-2) and the frozen H1 gates of the CLOCKWF-1 rerun."""
    p2, p1 = v2["primary_lag_auto"]["periods"], v1["primary_lag_auto"]["periods"]
    if DECISION not in p2["full"] or p2["full"][DECISION]["years"] != list(range(2019, 2025)):
        return {}
    d2, d1 = p2["full"][DECISION], p1["full"][DECISION]
    pl2 = v2["placebo_primary"].get("full", {}).get(DECISION, {}).get("percentile", 0.0)
    pl1 = v1["placebo_primary"].get("full", {}).get(DECISION, {}).get("percentile", 0.0)
    new = p2["new_only"][DECISION]
    g2 = {
        "sharpe_ge_1.2": d2["sharpe"] >= PASS2_SHARPE,
        "nw_t_ge_2.5": d2["nw_t_lag10"] >= PASS2_T,
        "years_positive_ge_5": d2["years_positive"] >= PASS2_YEARS,
        "above_placebo_p95": pl2 > PASS_PLACEBO_PCT,
    }
    inc = {
        "sharpe_above_clockwf1_1.04": d2["sharpe"] > CLOCKWF1_SHARPE,
        "sharpe_above_clockwf1_rerun": d2["sharpe"] > d1["sharpe"],
        "new_only_book_positive": new["mean_daily_net_bp"] > 0,
    }
    g1 = {
        "sharpe_ge_0.7": d1["sharpe"] >= PASS_SHARPE,
        "nw_t_ge_2": d1["nw_t_lag10"] >= PASS_T,
        "years_positive_ge_4": d1["years_positive"] >= PASS_YEARS,
        "above_placebo_p95": pl1 > PASS_PLACEBO_PCT,
    }
    return {
        "clockwf2_gates": g2,
        "clockwf2_incremental": inc,
        "clockwf2_pass_rules_1_2": all(g2.values()) and all(inc.values()),
        "rule_3_both_builds_agree": "judged at reconciliation (b44g vs b44h)",
        "clockwf1_rerun_h1_gates": g1,
        "clockwf1_rerun_h1_pass": all(g1.values()),
    }


def run(cfg: RunConfig, n_placebo: int = N_PLACEBO) -> dict[str, Any]:
    """CLOCKWF-2 and the CLOCKWF-1 rerun through the same code; write the output."""
    inp = load_inputs(cfg)
    cal, years = inp.cal, cfg.test_years
    v1_books = {b: BOOKS[b] for b in ("full", "ex_month_end", "ex_month_quarter_end")}
    v2 = run_lists(inp, LISTS_V2, years, n_placebo, BOOKS, sensitivity=True)
    v1 = run_lists(inp, LISTS_V1, years, n_placebo, v1_books)
    results = {
        "card": CARD,
        "screen": "b44g",
        "machine": "run_b44g.py (copy of clockwf1_frozen.py sha256 8a0b623d..., lists extended)",
        "code_sha256": code_hash(),
        "rulings_frozen": list(RULINGS),
        "rulings_b44g": list(RULINGS_B44G),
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
            "cot_estimated_releases_dropped": COT_ESTIMATED[0] if COT_ESTIMATED else 0,
        },
        "clocks": clock_counts(inp.clocks, inp.dropped, cal, ALL_CLOCKS),
        "clockwf2": v2,
        "clockwf1_rerun": v1,
        "verdict": verdicts(v2, v1),
    }
    (OUT / cfg.out_name).write_text(json.dumps(results, indent=1, default=str) + "\n")
    return results


def counts_only(cfg: RunConfig) -> dict[str, Any]:
    """Event counts of the added clocks (sessions only; no return is computed)."""
    tm = load_treasury_marks(cfg)
    cal = make_calendar(sorted(set(tm.loc[tm["root"].eq("ZN"), "session_date"])))
    _slots, clocks, dropped = load_clocks(cal, cfg)
    added = [c for c in ALL_CLOCKS if c in ADDED_CLOCKS or c in REPLACED_CLOCKS]
    return {
        "counts": clock_counts(clocks, dropped, cal, added),
        "cot_estimated_releases_dropped": COT_ESTIMATED[0] if COT_ESTIMATED else 0,
        "free_pool_v1": free_pool({c: clocks[c] for c in CLOCKS_V1}, cal),
        "free_pool_v2": free_pool({c: clocks[c] for c in CLOCKS_V2}, cal),
        "latest_date_loaded": max(LOADED.values()),
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--test-years``, ``--placebo``, ``--counts``."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--test-years", default=None, help="e.g. 2013-2024 (default) or 2019,2020")
    ap.add_argument("--placebo", type=int, default=N_PLACEBO)
    ap.add_argument("--counts", action="store_true", help="clock event counts only")
    args = ap.parse_args(argv)
    years = parse_years(args.test_years) if args.test_years else None
    cfg = make_config(years)
    if args.counts:
        print(json.dumps(counts_only(cfg), indent=1))
        return 0
    res = run(cfg, args.placebo)
    show = {
        "verdict": res["verdict"],
        "clockwf2": res["clockwf2"]["primary_lag_auto"]["periods"]["full"],
        "clockwf2_new_only": res["clockwf2"]["primary_lag_auto"]["periods"]["new_only"],
        "clockwf1_rerun": res["clockwf1_rerun"]["primary_lag_auto"]["periods"]["full"],
        "placebo_v2": res["clockwf2"]["placebo_primary"].get("full"),
        "placebo_v1": res["clockwf1_rerun"]["placebo_primary"].get("full"),
        "latest_date_loaded": max(LOADED.values()),
    }
    print(json.dumps(show, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
