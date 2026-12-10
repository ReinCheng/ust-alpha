# ruff: noqa: PLR0915
"""CLOCKWF-1R build B: the frozen CLOCKWF-1 machine on repaired calendars (L0 batch 55, card A).

Binding text: card A of ``research/signals/L0/batch_2026-12-10_b55_repair.md``. This file is a
copy of ``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` with the card's three calendar
repairs behind separate switches (``Repairs``) and nothing else changed:

- ``holes``: 2014-10-03, 2020-02-27, 2020-02-28 and 2020-06-30 are sessions with no 15:00 mark on
  any root; windows count them; an event whose entry or exit mark falls on one is invalid (counted),
  never re-dated.
- ``tenor``: a reopening whose ``security_term`` is ``<n>-Year`` (regex ``YEAR_TERM``) is filed
  under that term (otherwise ``original_security_term``); auctions with ``offering_amt`` below
  USD 1bn are dropped.
- ``releases``: Conference Board and ISM dates replaced by ``actual_date`` of the verified rows of
  ``configs/events/rule_release_fixes.csv`` (read-only).

Arms: ``frozen`` (all off), ``holes``, ``tenor``, ``releases`` (each alone) and ``full`` (all on).
Run from the repo root (writes ``results.json`` and ``trials.jsonl`` in this folder)::

    uv run --locked python research/signals/L0/claude/b55b/clockwf1r_b.py

The default part reads through 2024-12-31 only; the 2025-2026 line (already read once for this
family, recorded only) is the frozen card's post-pass read, loading through 2026-11-30. Outputs are
aggregates only (no price level, no trade ledger, no cost parameter).
"""

import argparse
import hashlib
import itertools
import json
import math
import re
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Final

import duckdb
import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.data.stir_strip import read_stir_strip
from ustalpha.eval import desk_cost
from ustalpha.screen import marks
from ustalpha.screen.verdict import newey_west_t

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]
type Lag = int | str

OUT: Final = Path(__file__).resolve().parent
CARD: Final = "CLOCKWF-1R"
BUILD: Final = "B"
RUN_ID: Final = "claude-r1-20261210"
OUT_DEFAULT: Final = "results.json"
OUT_POSTPASS: Final = "results.json"
OUT_TRIALS: Final = "trials.jsonl"
SEAL_END: Final = date(2024, 12, 31)  # last date the default run may read
POSTPASS_END: Final = date(2026, 11, 30)  # last date the post-pass read may load
LAST_SEALED_YEAR: Final = 2024
FIRST_TEST_YEAR: Final = 2013
DEFAULT_YEARS: Final = tuple(range(2013, 2025))
POSTPASS_YEARS: Final = (2025, 2026)
PERIODS: Final[dict[str, tuple[int, int]]] = {
    "2013-2018": (2013, 2018),
    "2019-2024": (2019, 2024),
    "2025-2026": (2025, 2026),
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
PACK_POSITIONS: Final = (5, 8)
PASS_SHARPE: Final = 0.7
PASS_T: Final = 2.0
PASS_YEARS: Final = 4
PASS_PLACEBO_PCT: Final = 95.0
FOMC_MINUTES_MIN: Final = 14 * 60
MARK_MIN: Final = 900  # 15:00 New York, minutes after midnight
DAY: Final = 2000  # time code = session index * DAY + minute of the New York day
KIND_MM, KIND_PRE, KIND_POST = 0, 1, 2

TREASURY: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
BASES: Final = (*TREASURY, "PACK")
BASE_INDEX: Final = {b: i for i, b in enumerate(BASES)}
INSTRUMENTS: Final[dict[str, tuple[tuple[str, float], ...]]] = {
    **{r: ((r, 1.0),) for r in TREASURY},
    "ZT/ZF": (("ZT", 0.5), ("ZF", -0.5)),
    "ZF/ZN": (("ZF", 0.5), ("ZN", -0.5)),
    "ZN/ZB": (("ZN", 0.5), ("ZB", -0.5)),
    "ZB/UB": (("ZB", 0.5), ("UB", -0.5)),
    "ZT/ZN": (("ZT", 0.5), ("ZN", -0.5)),
    "PACK": (("PACK", 1.0),),
}
WINDOWS: Final = ("W1", "W2", "W3", "W4")
AUCTION_TENORS: Final = {
    "auc_2y": "2-Year",
    "auc_3y": "3-Year",
    "auc_5y": "5-Year",
    "auc_7y": "7-Year",
    "auc_10y": "10-Year",
    "auc_20y": "20-Year",
    "auc_30y": "30-Year",
}
CLOCKS: Final = (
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
BOOKS: Final[dict[str, frozenset[str]]] = {
    "full": frozenset(),
    "ex_month_end": frozenset({"month_end"}),
    "ex_month_quarter_end": frozenset({"month_end", "quarter_end"}),
}

# ------------------------------------------------------------------ CLOCKWF-1R repairs (card A)

HOLE_DAYS: Final = (date(2014, 10, 3), date(2020, 2, 27), date(2020, 2, 28), date(2020, 6, 30))
MIN_OFFERING_USD: Final = 1e9
YEAR_TERM: Final = re.compile(r"^\d+-Year$")
FIXES_FILE: Final = Path("configs") / "events" / "rule_release_fixes.csv"
FIX_CLOCKS: Final = ("cb_conf", "ism_mfg", "ism_svc")


@dataclass(frozen=True, slots=True, kw_only=True)
class Repairs:
    """Which of the card's calendar repairs are on (all off = the frozen machine)."""

    holes: bool = False
    tenor: bool = False
    releases: bool = False


ARMS: Final[dict[str, Repairs]] = {
    "frozen": Repairs(),
    "holes": Repairs(holes=True),
    "tenor": Repairs(tenor=True),
    "releases": Repairs(releases=True),
    "full": Repairs(holes=True, tenor=True, releases=True),
}
FROZEN_RECORD: Final = {"2013-2018": 0.5792, "2019-2024": 1.0405, "2025-2026": 1.2527}
REPAIR_RULINGS: Final = (
    "R1 Holes (card A.1): the four vendor-hole days are added to the ZN-mark sessions with no mark "
    "on any root, the red pack included (its settlement return on the day is kept so a window "
    "spanning the day sums correctly, but the day has no mark). Windows count them. An event whose "
    "entry or exit mark (W1/W4: marks D-3, D-1 / D, D+2; W2: mark D-1 and the event day's mark "
    "row; W3: the event day) is a hole is invalid for every instrument and counted. Month-end, "
    "quarter-end and the 15th are computed on the sessions including the holes, so they are not "
    "re-dated. The daily ledger has the four days as sessions (flat unless a held window spans "
    "them).",
    "R2 Tenor (card A.2): nominal (not TIPS, not FRN) auctions are filed under security_term when "
    "reopening == 'Yes' and security_term matches ^\\d+-Year$, otherwise original_security_term. "
    "Every auction (TIPS included) with offering_amt < USD 1bn is dropped.",
    "R3 Releases (card A.3): for cb_conf, ism_mfg and ism_svc each verified row of "
    "configs/events/rule_release_fixes.csv replaces its file_date with actual_date (dates only: "
    "the release minute stays the file's time_et; the one row whose fix time differs, ISM "
    "manufacturing 2015-08-03 09:31, keeps 10:00). Unverified rows keep the file date. The table "
    "is read, never written.",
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

LOADED: dict[str, str] = {}


class SealError(ValueError):
    """An input row is dated after the run's last readable date."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RunConfig:
    """Test years, the last readable date and the output file of one run."""

    test_years: tuple[int, ...]
    data_end: date
    post_pass: bool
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


def make_config(test_years: Sequence[int] | None, *, post_pass: bool) -> RunConfig:
    """Validate the request: any year after 2024 needs ``post_pass`` (the card's single read).

    Raises:
        ValueError: a year after 2024 without the flag, a year outside 2013-2026, or no year.
    """
    years = tuple(sorted(set(test_years))) if test_years else None
    if years is None:
        years = POSTPASS_YEARS if post_pass else DEFAULT_YEARS
    if not years:
        msg = "no test year requested"
        raise ValueError(msg)
    if years[0] < FIRST_TEST_YEAR:
        msg = f"test years start in {FIRST_TEST_YEAR} (three training years); got {years[0]}"
        raise ValueError(msg)
    if years[-1] > LAST_SEALED_YEAR and not post_pass:
        msg = (
            f"test year {years[-1]} is after {LAST_SEALED_YEAR}: sealed. Only the card's single "
            "post-pass read may use it (--post-pass-read)"
        )
        raise ValueError(msg)
    if years[-1] > POSTPASS_END.year:
        msg = f"no data after {POSTPASS_END}; got test year {years[-1]}"
        raise ValueError(msg)
    return RunConfig(
        test_years=years,
        data_end=POSTPASS_END if post_pass else SEAL_END,
        post_pass=post_pass,
        out_name=OUT_POSTPASS if post_pass else OUT_DEFAULT,
    )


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


def release_fixes(root: Path) -> dict[tuple[str, date], date]:
    """(event, file date) -> actual date of the verified rows of the release-fix table."""
    fx = pd.read_csv(root / FIXES_FILE, comment="#", dtype=str)
    fx = fx.loc[fx["status"].str.strip().eq("verified") & fx["event"].isin(FIX_CLOCKS)]
    fd = pd.to_datetime(fx["file_date"]).dt.date
    ad = pd.to_datetime(fx["actual_date"]).dt.date
    return dict(zip(zip(fx["event"], fd, strict=True), ad, strict=True))


def auction_clock_term(auc: pd.DataFrame, *, tenor_rule: bool) -> pd.Series:
    """Tenor each auction is filed under (repair R2 when ``tenor_rule``)."""
    if not tenor_rule:
        return auc["original_security_term"]
    new_issue = auc["reopening"].eq("Yes") & auc["security_term"].str.match(YEAR_TERM.pattern)
    return auc["security_term"].where(new_issue, auc["original_security_term"])


def raw_calendars(root: Path, end: date, repairs: Repairs = Repairs()) -> RawClocks:
    """Dated, timed events of the 18 file-based clocks, cut at ``end`` (repairs R2, R3 here)."""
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
    if repairs.releases:
        fixes = release_fixes(root)
        moved = [fixes.get((e, d), d) for e, d in zip(ten["event"], ten["date"], strict=True)]
        ten = ten.assign(date=moved)
        ten = ten.loc[ten["date"] <= end]
    for clock in ("ism_mfg", "ism_svc", "cb_conf"):
        sub = ten.loc[ten["event"].eq(clock)].sort_values("date")
        out[clock] = (sub["date"].tolist(), [_hhmm(t) for t in sub["time_et"]])
    auc = _csv(cal_dir / "treasury_auctions_notes_bonds.csv", "auction_date", end)
    if repairs.tenor:
        auc = auc.loc[auc["offering_amt"].astype(float) >= MIN_OFFERING_USD]
    auc = auc.assign(clock_term=auction_clock_term(auc, tenor_rule=repairs.tenor))
    nominal = auc.loc[auc["inflation_index_security"].eq("No") & auc["floating_rate"].eq("No")]
    for clock, term in AUCTION_TENORS.items():
        sub = nominal.loc[nominal["clock_term"].eq(term)].sort_values("auction_date")
        out[clock] = (sub["auction_date"].tolist(), [_hhmm(t) for t in sub["closing_time_comp"]])
    tips = auc.loc[auc["inflation_index_security"].eq("Yes")].sort_values("auction_date")
    out["auc_tips"] = (tips["auction_date"].tolist(), [_hhmm(t) for t in tips["closing_time_comp"]])
    ref = _csv(cal_dir / "treasury_refunding.csv", "statement_date", end)
    ref = ref.sort_values("statement_date")
    rt = ["09:00" if t.strip().upper() == "NOT STATED" else t for t in ref["statement_time_et"]]
    out["refunding"] = (ref["statement_date"].tolist(), [_hhmm(t) for t in rt])
    return out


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


def build_clocks(
    cal: Calendar, raw: RawClocks, slots: Slots
) -> tuple[dict[str, Clock], dict[str, int]]:
    """All 21 clocks on the master calendar and the count of events dropped (no ZN mark)."""
    clocks: dict[str, Clock] = {}
    dropped: dict[str, int] = {}
    for name, idx in (
        ("month_end", month_end_sessions(cal)),
        ("quarter_end", quarter_end_sessions(cal)),
        ("coupon15", coupon15_sessions(cal)),
    ):
        clocks[name] = Clock(name=name, d=idx, slot=np.full(len(idx), -1, dtype=np.int64))
        dropped[name] = 0
    for name, (days, minutes) in raw.items():
        clocks[name], dropped[name] = clock_from_dates(name, cal, days, minutes, slots)
    if set(clocks) != set(CLOCKS):
        msg = f"clock set mismatch: {sorted(set(clocks) ^ set(CLOCKS))}"
        raise ValueError(msg)
    return {c: clocks[c] for c in CLOCKS}, dropped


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
        case "W1":
            kind, a, b = KIND_MM, d - 3, d - 1
        case "W2" if timed:
            kind, a, b = KIND_PRE, d - 1, d.copy()
        case "W2":
            kind, a, b = KIND_MM, d - 1, d.copy()
        case "W3" if timed:
            kind, a, b = KIND_POST, d.copy(), d.copy()
        case "W3":
            return None
        case "W4":
            kind, a, b = KIND_MM, d.copy(), d + 2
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
    clocks: Mapping[str, Clock], bases: Mapping[str, Base], n: int, slots: Slots
) -> list[Cell]:
    """Every defined cell of every clock (972 with the real calendars)."""
    cells: list[Cell] = []
    for name, clock in clocks.items():
        for w in WINDOWS:
            sp = spans(clock, w, n, slots)
            if sp is None:
                continue
            per_base = {b: leg_stats(bases[b], sp) for b in BASES}
            for inst, legs in INSTRUMENTS.items():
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
        if c.instrument != "PACK" and footprints:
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
    return size_year([best[k] for k in CLOCKS if k in best])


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


def run_machine(
    clocks: Mapping[str, Clock],
    bases: Mapping[str, Base],
    cal: Calendar,
    *,
    slots: Slots,
    years: Sequence[int],
    lag: Lag,
    footprints: Sequence[tuple[int, int]],
    books: Mapping[str, frozenset[str]] = BOOKS,
) -> Machine:
    """Cells, walk-forward selection, sizes and netted daily books."""
    cells = build_cells(clocks, bases, cal.n, slots)
    held = {y: select_year(cells, cal, y, lag, footprints) for y in years}
    every = [h for hs in held.values() for h in hs]
    base_list = [bases[b] for b in BASES]
    net: dict[str, FloatArray] = {}
    for book, drop in books.items():
        gross, cost = ledger(base_list, book_legs(every, drop), cal.n, slots)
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

    The default run uses the public reader (sample ``recent``, which refuses anything after
    2024-12-31). Only the post-pass read calls the harness's per-root reader with a later end.
    """
    gsw = load_gsw_curve()
    cut = pd.Timestamp(cfg.data_end + timedelta(days=1), tz="UTC")
    gsw = gsw.loc[pd.to_datetime(gsw["date"], utc=True) < cut]
    guard("gsw", gsw["date"], cfg.data_end)
    marks._gsw = lambda: gsw  # DV01s from the cut curve only
    if not cfg.post_pass:
        tm = marks.treasury_marks(TREASURY, sample="recent")
    else:
        version = marks.store.latest_version("rates_1m", DATA_DIR)
        parts = [marks._treasury_root(r, cfg.data_end, str(version)) for r in TREASURY]
        tm = pd.concat(parts, ignore_index=True)
        tm = tm.loc[tm["session_date"] <= cfg.data_end]
        tm = tm.sort_values(["session_date", "root"], kind="stable").reset_index(drop=True)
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


def load_pack(cal: Calendar, cfg: RunConfig, slots: Slots) -> Base:
    """GE/SR3 reds pack (settlements, legs fixed at entry, leg-level intraday prices)."""
    n = cal.n
    if cfg.post_pass:
        pk = marks._stir_pack(*PACK_POSITIONS, cfg.data_end)
        pk = pk.loc[pk["trade_date"] <= cfg.data_end].reset_index(drop=True)
    else:
        pk = marks.stir_pack_marks(PACK_POSITIONS, sample="recent")
    guard("stir_pack", pk["trade_date"], cfg.data_end)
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
    width = PACK_POSITIONS[1] - PACK_POSITIONS[0] + 1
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
        "PACK",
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
class Shared:
    """Arm-independent loads of one run config (marks, intraday prices on every arm's minutes)."""

    tm: pd.DataFrame
    intraday: dict[str, pd.DataFrame]
    side: dict[str, float]
    zn_days: tuple[date, ...]
    pack_cache: dict[tuple[tuple[date, ...], tuple[int, ...]], Base] = field(repr=False)


def load_shared(cfg: RunConfig, arms: Iterable[Repairs]) -> Shared:
    """Treasury marks, 1-minute slot prices of the six roots on the union of every arm's minutes."""
    tm = load_treasury_marks(cfg)
    minutes = sorted(
        {m for r in arms for m in slots_of(raw_calendars(REPO_ROOT, cfg.data_end, r)).minutes}
    )
    union = Slots(tuple(minutes))
    desk = desk_cost.load()
    version = marks.store.latest_version("rates_1m", DATA_DIR)
    intraday: dict[str, pd.DataFrame] = {}
    side: dict[str, float] = {}
    for root in TREASURY:
        panel = DATA_DIR / "panels" / "rates_1m" / str(version) / f"root={root}"
        intraday[root] = slot_prices(panel, "ts", union, cfg.data_end)
        side[root] = desk[root].order_cost_bp(K_DV01)
    zn = tuple(sorted(set(tm.loc[tm["root"].eq("ZN"), "session_date"])))
    return Shared(tm=tm, intraday=intraday, side=side, zn_days=zn, pack_cache={})


def session_days(zn_days: Sequence[date], *, holes: bool) -> tuple[date, ...]:
    """ZN-mark sessions, plus the four vendor-hole days inside the data when ``holes`` (R1)."""
    if not holes:
        return tuple(zn_days)
    lo, hi = zn_days[0], zn_days[-1]
    return tuple(sorted(set(zn_days) | {d for d in HOLE_DAYS if lo <= d <= hi}))


def hole_index(cal: Calendar) -> IntArray:
    """Session index of each vendor-hole day on the calendar (empty when they are not sessions)."""
    return np.array(sorted(cal.pos[d] for d in HOLE_DAYS if d in cal.pos), dtype=np.int64)


def without_marks(base: Base, idx: IntArray) -> Base:
    """``base`` with no mark on the sessions ``idx`` (returns kept, so spanning sums stay right)."""
    if len(idx) == 0:
        return base
    has = base.has_mark.copy()
    has[idx] = False
    return replace(base, has_mark=has)


@dataclass(frozen=True, slots=True, kw_only=True)
class ArmClocks:
    """Calendar, release minutes, clocks and the per-clock count of dates with no session."""

    cal: Calendar
    slots: Slots
    clocks: dict[str, Clock]
    dropped: dict[str, int]
    holes: IntArray


def arm_clocks(cfg: RunConfig, repairs: Repairs, zn_days: Sequence[date]) -> ArmClocks:
    """The arm's sessions and its 21 clocks on them."""
    cal = make_calendar(session_days(zn_days, holes=repairs.holes))
    raw = raw_calendars(REPO_ROOT, cfg.data_end, repairs)
    slots = slots_of(raw)
    clocks, dropped = build_clocks(cal, raw, slots)
    return ArmClocks(cal=cal, slots=slots, clocks=clocks, dropped=dropped, holes=hole_index(cal))


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Everything the machine reads for one arm, cut at the run's last readable date."""

    cal: Calendar
    slots: Slots
    bases: dict[str, Base]
    clocks: dict[str, Clock]
    dropped: dict[str, int]
    footprints: list[tuple[int, int]]
    n_ops: int
    holes: IntArray


def build_inputs(cfg: RunConfig, repairs: Repairs, shared: Shared) -> Inputs:
    """Calendar, clocks, six Treasury roots, the red pack and the OPS-1 footprint of one arm."""
    ac = arm_clocks(cfg, repairs, shared.zn_days)
    cal, slots = ac.cal, ac.slots
    bases: dict[str, Base] = {}
    for root in TREASURY:
        intr = shared.intraday[root]
        intr = intr.loc[intr["slot"].isin(slots.minutes)]
        bases[root] = treasury_base(
            root, shared.tm, intr, cal, cost_side=shared.side[root], slots=slots
        )
    key = (cal.days, slots.minutes)
    if key not in shared.pack_cache:
        shared.pack_cache[key] = load_pack(cal, cfg, slots)
    bases["PACK"] = shared.pack_cache[key]
    bases = {b: without_marks(v, ac.holes) for b, v in bases.items()}
    footprints, n_ops = load_footprints(cal, cfg)
    if max(LOADED.values()) > cfg.data_end.isoformat():
        msg = "seal breached"
        raise SealError(msg)
    return Inputs(
        cal=cal,
        slots=slots,
        bases=bases,
        clocks=ac.clocks,
        dropped=ac.dropped,
        footprints=footprints,
        n_ops=n_ops,
        holes=ac.holes,
    )


# ------------------------------------------------------------------ calendar diagnostics


def hole_invalid(inp: ArmClocks | Inputs) -> dict[str, Any]:
    """Per clock: events dated on a hole day, and per window the events made invalid by a hole."""
    is_hole = np.zeros(inp.cal.n, dtype=bool)
    is_hole[inp.holes] = True
    out: dict[str, Any] = {}
    for name, c in inp.clocks.items():
        per_w: dict[str, int] = {}
        for w in WINDOWS:
            sp = spans(c, w, inp.cal.n, inp.slots)
            if sp is None:
                continue
            a = np.clip(sp.a, 0, inp.cal.n - 1)
            b = np.clip(sp.b, 0, inp.cal.n - 1)
            hit = (is_hole[a] | is_hole[b]) if sp.kind != KIND_POST else is_hole[b]
            per_w[w] = int((hit & sp.ok).sum())
        on = [inp.cal.days[i].isoformat() for i in c.d if is_hole[i]]
        if on or any(per_w.values()):
            out[name] = {"events_on_hole_days": on, "invalid_by_window": per_w}
    return out


def event_diff(old: ArmClocks, new: ArmClocks, max_gap_days: int = 7) -> dict[str, Any]:
    """Per clock: event dates changed (re-dated within ``max_gap_days``), added and dropped."""
    out: dict[str, Any] = {}
    for name in CLOCKS:
        a = {old.cal.days[i] for i in old.clocks[name].d}
        b = {new.cal.days[i] for i in new.clocks[name].d}
        gone, came = sorted(a - b), sorted(b - a)
        changed: list[tuple[date, date]] = []
        for d in list(gone):
            near = [e for e in came if abs((e - d).days) <= max_gap_days]
            if near:
                e = min(near, key=lambda x: abs((x - d).days))
                changed.append((d, e))
                gone.remove(d)
                came.remove(e)
        out[name] = {
            "events_old": len(a),
            "events_new": len(b),
            "n_changed": len(changed),
            "n_added": len(came),
            "n_dropped": len(gone),
            "changed": [f"{d.isoformat()}->{e.isoformat()}" for d, e in changed],
            "added": [d.isoformat() for d in came],
            "dropped": [d.isoformat() for d in gone],
        }
    return out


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


def held_map(mach: Machine) -> dict[tuple[int, str], str]:
    """(year, clock) -> held cell key."""
    return {(y, h.cell.clock): h.cell.key for y, hs in mach.held.items() for h in hs}


def held_changes(old: Machine, new: Machine, years: Sequence[int]) -> dict[str, Any]:
    """Every (year, clock) slot whose held cell differs, and the share of slots that agree."""
    a, b = held_map(old), held_map(new)
    rows = [
        {"year": y, "clock": c, "frozen": a.get((y, c)), "repaired": b.get((y, c))}
        for y in years
        for c in CLOCKS
        if a.get((y, c)) != b.get((y, c))
    ]
    n = len(years) * len(CLOCKS)
    return {
        "slots": n,
        "differ": len(rows),
        "agree_share": round(1 - len(rows) / n, 4),
        "rows": rows,
    }


def placebo_run(
    inp: Inputs,
    real: Machine,
    per: Mapping[str, list[int]],
    n_placebo: int,
    common: Mapping[str, Any],
) -> dict[str, Any]:
    """The frozen placebo (200 fake calendars, seed 20261209 + k) on this arm's inputs."""
    cal = inp.cal
    pl: dict[str, list[float]] = {p: [] for p in per}
    shortfall = 0
    for k in range(n_placebo):
        fake, sf = placebo_clocks(inp.clocks, cal, np.random.default_rng(SEED + k))
        shortfall += sf
        m = run_machine(
            fake, inp.bases, cal, lag=PRIMARY_LAG, books={"full": frozenset()}, **common
        )
        for p, ys in per.items():
            pl[p].append(sharpe(m.net["full"][np.isin(cal.year, ys)]))
        if (k + 1) % 50 == 0:
            print(f"placebo {k + 1}/{n_placebo}", file=sys.stderr)
    out: dict[str, Any] = {"n": n_placebo, "fake_dates_off_weekday": shortfall}
    for p in per:
        if n_placebo:
            v = np.array(pl[p])
            rs = sharpe(real.net["full"][np.isin(cal.year, per[p])])
            out[p] = {
                "percentile": _pct(v, rs),
                "p50": round(float(np.percentile(v, 50)), 4),
                "p95": round(float(np.percentile(v, 95)), 4),
                "p99": round(float(np.percentile(v, 99)), 4),
            }
    return out


def clock_counts(inp: Inputs, years: Sequence[int]) -> dict[str, Any]:
    """Events per clock, dates without a session, and events per test year."""
    cal = inp.cal
    return {
        name: {
            "events": len(c.d),
            "dropped_no_session": inp.dropped[name],
            "per_test_year": {str(y): int((cal.year[c.d] == y).sum()) for y in years},
        }
        for name, c in inp.clocks.items()
    }


def arm_block(inp: Inputs, mach: Machine, years: Sequence[int]) -> dict[str, Any]:
    """Results of one arm: periods, years, held cells, calendar size."""
    return {
        "sessions": inp.cal.n,
        "release_minutes": list(inp.slots.minutes),
        "hole_sessions": [inp.cal.days[i].isoformat() for i in inp.holes],
        "cells_defined": len(build_cells(inp.clocks, inp.bases, inp.cal.n, inp.slots)),
        "clocks": clock_counts(inp, years),
        "hole_invalid_events": hole_invalid(inp),
        "primary_lag_auto": summarise(mach, inp.cal, years),
    }


def step0(frozen: Mapping[str, Any]) -> dict[str, Any]:
    """Frozen arm against the recorded Sharpes (to four decimals)."""
    got = {p: v["sharpe"] for p, v in frozen.items()}
    ok = all(round(got[p], 4) == round(FROZEN_RECORD[p], 4) for p in got)
    return {"recorded": {p: FROZEN_RECORD[p] for p in got}, "reproduced": got, "match": ok}


def run_default(n_placebo: int, *, frozen_placebo: bool) -> dict[str, Any]:
    """2013-2024 (sealed at 2024-12-31): every arm, the placebo for ``full`` (and ``frozen``)."""
    LOADED.clear()
    cfg = make_config(None, post_pass=False)
    years = cfg.test_years
    shared = load_shared(cfg, ARMS.values())
    per = periods_for(years)
    out: dict[str, Any] = {"arms": {}, "placebo": {}}
    machines: dict[str, Machine] = {}
    for arm, rep in ARMS.items():
        inp = build_inputs(cfg, rep, shared)
        common: dict[str, Any] = {"slots": inp.slots, "years": years, "footprints": inp.footprints}
        mach = run_machine(inp.clocks, inp.bases, inp.cal, lag=PRIMARY_LAG, **common)
        machines[arm] = mach
        out["arms"][arm] = {"repairs": asdict(rep), **arm_block(inp, mach, years)}
        if arm == "frozen":
            s0 = step0(out["arms"]["frozen"]["primary_lag_auto"]["periods"]["full"])
            out["step0"] = s0
            print(json.dumps({"step0": s0}), file=sys.stderr)
            if not s0["match"]:
                return out
            if frozen_placebo:
                out["placebo"]["frozen"] = placebo_run(inp, mach, per, n_placebo, common)
        if arm == "full":
            out["placebo"]["full"] = placebo_run(inp, mach, per, n_placebo, common)
    out["held_changes_frozen_vs_full"] = held_changes(machines["frozen"], machines["full"], years)
    out["held_changes_frozen_vs_single"] = {
        a: held_changes(machines["frozen"], machines[a], years)
        for a in ("holes", "tenor", "releases")
    }
    out["seal"] = {"latest_date_loaded": dict(LOADED), "last_readable": cfg.data_end.isoformat()}
    return out


def run_postpass() -> dict[str, Any]:
    """The 2025-2026 line (already read once; recorded only) and the 2010-2026 event diffs."""
    LOADED.clear()
    cfg = make_config(None, post_pass=True)
    years = cfg.test_years
    pp_arms = {a: ARMS[a] for a in ("frozen", "full")}
    shared = load_shared(cfg, pp_arms.values())
    out: dict[str, Any] = {"arms": {}}
    machines: dict[str, Machine] = {}
    for arm, rep in pp_arms.items():
        inp = build_inputs(cfg, rep, shared)
        common: dict[str, Any] = {"slots": inp.slots, "years": years, "footprints": inp.footprints}
        mach = run_machine(inp.clocks, inp.bases, inp.cal, lag=PRIMARY_LAG, **common)
        machines[arm] = mach
        out["arms"][arm] = summarise(mach, inp.cal, years)
    out["held_changes_frozen_vs_full"] = held_changes(machines["frozen"], machines["full"], years)
    clocks = {a: arm_clocks(cfg, rep, shared.zn_days) for a, rep in ARMS.items()}
    out["event_diff_2010_2026"] = {
        a: event_diff(clocks["frozen"], clocks[a]) for a in ("holes", "tenor", "releases", "full")
    }
    out["hole_invalid_events_2010_2026"] = hole_invalid(clocks["holes"])
    out["seal"] = {"latest_date_loaded": dict(LOADED), "last_readable": cfg.data_end.isoformat()}
    return out


def trial_rows(res: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """trials.jsonl records (schema of L0/claude/b54b/trials.jsonl)."""
    rows: list[dict[str, Any]] = []
    note = "L0 batch 55 card A build B (Claude), CLOCKWF-1R; rulings in L0/claude/b55b/results.json"
    samples = {"2013-2018": "development", "2019-2024": "validation", "2025-2026": "reused holdout"}

    def add(arm: str, period: str, metric: str, value: float, unit: str, *, n: int) -> None:
        rows.append(
            {
                "candidate_id": f"{CARD}/{arm}/{BUILD}",
                "run_id": RUN_ID,
                "sample": samples[period],
                "metric": metric,
                "value": value,
                "unit": unit,
                "n_obs": n,
                "cost_id": "desk-v1+tick-v1",
                "code": code,
                "status": "ok",
                "note": f"{note}; window {period}",
            }
        )

    def add_period(arm: str, period: str, st: Mapping[str, Any]) -> None:
        n = int(st["sessions"])
        add(arm, period, "sharpe", st["sharpe"], "ratio", n=n)
        add(arm, period, "nw_t_lag10", st["nw_t_lag10"], "t", n=n)
        add(arm, period, "mean_bp_per_session", st["mean_daily_net_bp"], "bp", n=n)
        add(arm, period, "years_positive", float(st["years_positive"]), "count", n=n)

    for arm, blk in res["default"]["arms"].items():
        for period, st in blk["primary_lag_auto"]["periods"]["full"].items():
            add_period(arm, period, st)
        if arm == "full":
            for y, v in blk["primary_lag_auto"]["years"].items():
                period = "2013-2018" if int(y) <= 2018 else "2019-2024"
                add(arm, period, f"held_cells_{y}", float(v["n_cells"]), "count", n=1)
    for arm, pl in res["default"]["placebo"].items():
        for period in ("2013-2018", "2019-2024"):
            if period in pl:
                add(arm, period, "placebo_percentile", pl[period]["percentile"], "pct", n=pl["n"])
                add(arm, period, "placebo_p95_sharpe", pl[period]["p95"], "ratio", n=pl["n"])
    for arm, summ in res.get("postpass", {}).get("arms", {}).items():
        for period, st in summ["periods"]["full"].items():
            add_period(arm, period, st)
    return rows


def decision(res: Mapping[str, Any]) -> dict[str, Any]:
    """The card's fixed decision rule applied to this build (agreement with build A is Claude's)."""
    full = res["default"]["arms"]["full"]["primary_lag_auto"]["periods"]["full"]["2019-2024"]
    pct = res["default"]["placebo"]["full"]["2019-2024"]["percentile"]
    replace_headline = full["sharpe"] < PASS_SHARPE or pct < PASS_PLACEBO_PCT
    return {
        "repaired_2019_2024_sharpe": full["sharpe"],
        "repaired_2019_2024_placebo_percentile": pct,
        "sharpe_below_0.70": full["sharpe"] < PASS_SHARPE,
        "placebo_below_95": pct < PASS_PLACEBO_PCT,
        "replace_final_headline_and_tell_owner": replace_headline,
        "status_change": "none (no upward change; CLOCKWF-1 verdict and 2025-26 read stand)",
        "book3": "uses the repaired calendars and tenor rule in every case",
        "two_build_check": "held cells must agree on >= 90% of (year, clock) slots with build A",
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--placebo`` (default 200), ``--frozen-placebo``, ``--skip-postpass``."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--placebo", type=int, default=N_PLACEBO)
    ap.add_argument("--frozen-placebo", action="store_true", help="also rerun the frozen placebo")
    ap.add_argument("--skip-postpass", action="store_true")
    args = ap.parse_args(argv)
    code = code_hash()
    res: dict[str, Any] = {
        "card": CARD,
        "build": BUILD,
        "run_id": RUN_ID,
        "machine": Path(__file__).name,
        "code_sha256": code,
        "frozen_source": "research/signals/L0/claude/b42_recon/clockwf1_frozen.py",
        "rulings": list(RULINGS),
        "repair_rulings": list(REPAIR_RULINGS),
        "config": {
            "primary_training_lag": PRIMARY_LAG,
            "book_nw_lag": BOOK_NW_LAG,
            "n_placebo": args.placebo,
            "seed": SEED,
        },
    }
    res["default"] = run_default(args.placebo, frozen_placebo=args.frozen_placebo)
    if not res["default"]["step0"]["match"]:
        (OUT / OUT_DEFAULT).write_text(json.dumps(res, indent=1, default=str) + "\n")
        print("step 0 failed: frozen arm does not reproduce", file=sys.stderr)
        return 1
    if not args.skip_postpass:
        res["postpass"] = run_postpass()
        s0 = step0(res["postpass"]["arms"]["frozen"]["periods"]["full"])
        res["step0_postpass"] = s0
        if not s0["match"]:
            (OUT / OUT_DEFAULT).write_text(json.dumps(res, indent=1, default=str) + "\n")
            print("step 0 failed on 2025-2026", file=sys.stderr)
            return 1
    if args.placebo:
        res["decision"] = decision(res)
    (OUT / OUT_DEFAULT).write_text(json.dumps(res, indent=1, default=str) + "\n")
    rows = trial_rows(res, code)
    (OUT / OUT_TRIALS).write_text("".join(json.dumps(r) + "\n" for r in rows))
    show = {
        a: {p: v["sharpe"] for p, v in b["primary_lag_auto"]["periods"]["full"].items()}
        for a, b in res["default"]["arms"].items()
    }
    print(json.dumps({"sharpe": show, "placebo": res["default"]["placebo"]}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
