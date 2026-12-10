# ruff: noqa: PLR0912, PLR0915
"""L0 batch 42 screen B (Claude, second build): CLOCKWF-1, a walk-forward clock book.

Binding rules: ``research/signals/L0/batch_2026-12-09_b42_breadth.md`` (wins where it differs) and
``research/ideas/round42_2026-12-09/SCOUT_BREADTH.md`` card 1 ("Exact rule"). The numbered rulings
are ``RULINGS`` below (also written to ``results.json`` and ``REPORT.md``); they were fixed before
any return was computed. Run from the worktree root::

    uv run --locked python research/signals/L0/claude/b42b/run_b42b.py

Writes ``results.json`` and ``trials.jsonl`` next to this file: aggregates only (no price level, no
trade ledger, no cost parameter). Nothing dated 2025-01-01 or later is used (``guard``).
"""

import hashlib
import itertools
import json
import math
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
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

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r1-20261209"
COST_ID: Final = "desk-v1+tick-v1"
CARD: Final = "CLOCKWF-1"
SEAL: Final = date(2025, 1, 1)
DATA_FROM: Final = date(2010, 1, 1)
K_DV01: Final = desk_cost.DECISION_K
TEST_YEARS: Final = tuple(range(2013, 2025))
PERIODS: Final[dict[str, tuple[int, int]]] = {"2013-2018": (2013, 2018), "2019-2024": (2019, 2024)}
SAMPLE_OF: Final[dict[str, str]] = {"2013-2018": "development", "2019-2024": "validation"}
T_MIN: Final = 2.5
MIN_TRAIN: Final = 30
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

MARK_MIN: Final = 900  # 15:00 New York, minutes after midnight
DAY: Final = 2000  # time code = session index * DAY + minute of the New York day
SLOTS: Final = (510, 540, 600, 660, 690, 750, 780, 840, 855)  # 08:30 ... 14:15 New York
SLOT_OF: Final = {m: i for i, m in enumerate(SLOTS)}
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
UNTIMED: Final = frozenset({"month_end", "quarter_end", "coupon15"})
ME_CLOCK: Final = "month_end"
QE_CLOCK: Final = "quarter_end"
BOOKS: Final[dict[str, frozenset[str]]] = {
    "full": frozenset(),
    "ex_month_end": frozenset({ME_CLOCK}),
    "ex_month_quarter_end": frozenset({ME_CLOCK, QE_CLOCK}),
}
CANDIDATE: Final[dict[str, str]] = {
    "full": f"{CARD}/H1/b42b",
    "ex_month_end": f"{CARD}/H1/b42b-exME",
    "ex_month_quarter_end": f"{CARD}/H1/b42b-exMEQE",
}

CODE_HASH: Final = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
LOADED: dict[str, str] = {}

RULINGS: Final = (
    "1 Seal: every input is cut to dates before 2025-01-01 at parse or in the query (year "
    "partitions and session dates); guard() raises on any later row and records the latest date "
    "kept per input (results.json 'seal'). The GSW curve is cut before futures DV01s are built. "
    "The STIR strip's snapshot time of the 2024-12-31 settlement falls on 2025-01-01; the row is a "
    "2024 trade date and is kept (the guard is on trade and session dates).",
    "2 Clock count: the card's 'Exact rule' lists 21 clocks (month-end, quarter-end, 15th, FOMC "
    "statement, FOMC minutes, NFP, CPI, PPI, ECI+import prices, ISM manufacturing, ISM services, "
    "Conference Board, seven nominal auction tenors, TIPS auctions, refunding statement) but says "
    "'20' and '960 cells'. The list is the rule and no clock may be dropped after the fact, so all "
    "21 are kept: 21 x 4 x 12 = 1,008 nominal cells; W3 is undefined for the three untimed clocks "
    "(month-end, quarter-end, 15th), so 972 cells exist. At most one cell per clock: at most 21.",
    "3 Calendars (files named in the card, all on disk): month-end = last session of each month, "
    "quarter-end = last session of March, June, September, December (also in month-end; separate "
    "clock), 15th = first session on or after the 15th; sessions = days with a ZN 15:00 mark. FOMC "
    "statement = configs/calendars/fomc_dates.csv kind 'statement' (scheduled only; the five "
    "unscheduled statements are not a clock), time from configs/calendars/fomc_events.csv "
    "(14:00, 14:15 or 12:30). FOMC minutes = fomc_dates kind 'minutes' at 14:00 New York (the "
    "Fed's release time; the file has no time). NFP, CPI, PPI, ECI and import prices from "
    "configs/events/us_bls_0830_2009_2026.csv (08:30; ECI and import prices pooled into one clock, "
    "one event per date). ISM manufacturing, ISM services, Conference Board from "
    "configs/events/us_1000_rule_releases.csv (10:00). Auctions from "
    "configs/calendars/treasury_auctions_notes_bonds.csv: nominal = not TIPS and not FRN, by "
    "original_security_term (reopenings included), time = closing_time_comp; TIPS = every TIPS "
    "auction. Refunding = statement_date and statement_time_et of "
    "configs/calendars/treasury_refunding.csv; 2013-Q1 says 'NOT STATED' and takes 09:00 (the "
    "time of the statements before and after it). An event on a date without a ZN 15:00 mark is "
    "dropped and counted.",
    "4 Windows (time code = session, New York minute): W1 mark D-3 to mark D-1; W2 mark D-1 to the "
    "price one minute before the event (close of the last bar starting T-60..T-2, i.e. known by "
    "T-1); for untimed clocks W2 = mark D-1 to mark D; W3 = the price one minute after the event "
    "(close of the first bar starting T..T+29, known at T+1 at the earliest) to mark D; W4 mark D "
    "to mark D+2. Marks = 15:00 New York marks of the screen harness (ustalpha.screen.marks: "
    "Treasury = close of the last bar starting 14:00-14:59 of the front, rolls at the mark into "
    "the next contract's own bar; pack = settlements). D-k counts sessions with a ZN mark; a "
    "window is valid only if its instrument has a mark at its entry and exit sessions and every "
    "return inside it is known (no roll gap). The marks start 2010-06-08 (first session of the "
    "rates_1m panel), so training for 2013 uses events from 2010-06 on.",
    "5 Instruments: ZT, ZF, ZN, TN (from 2016-01-11), ZB, UB outrights (+1 = long one USD 3k DV01 "
    "unit, P&L = price change x 100 / dv01_bp, GSW DV01 known before the session, the harness "
    "convention); pairs ZT/ZF, ZF/ZN, ZN/ZB, ZB/UB, ZT/ZN = 0.5 unit long the first leg and 0.5 "
    "unit short the second (summed absolute DV01 = one 3k unit, the card's cap); PACK = GE/SR3 "
    "forward positions 5-8, equal weight, legs fixed at entry, GE through 2022-06-06 then SR3 "
    "(marks.stir_pack_marks; no GE leg used carries ed_conversion_seam). Intraday pack prices are "
    "each leg's own 1-minute bars (norm ohlcv-1m) against its own settlements; the pack's "
    "settlement-to-settlement change is rebuilt from the legs and checked against the harness.",
    "6 Costs: desk-v1 per order at USD 3k DV01 (ustalpha.eval.desk_cost, private, never written) "
    "for Treasury futures; tick-v1 for the pack (half a tick plus USD 1.25 per contract per side, "
    "marks.stir_order_cost_bp). A fractional position pays the 3k per-order bp rate times its "
    "size. Rolls: a position held across a roll mark trades out of the old and into the new "
    "contract (pack: only the replaced legs). Selection uses each cell's own per-event net "
    "(entry + exit + roll costs).",
    "7 Walk-forward: an event belongs to the test year of its entry session. For test year Y "
    "(2013-2024) a cell's training events are its valid events whose exit session is before 1 "
    "January Y (so no training event ends after any test entry). Direction s = sign of the "
    "training mean gross; the cell's net per event in that direction is s x gross - cost (a "
    "short pays the same cost as a long). Eligible: at least 30 training events, NW t of that "
    "net >= 2.5 (desk_cost.nw_t, Bartlett, lag floor(4 (n/100)^(2/9))) and the mean net of the "
    "first and of the second half of the training events (by date; first half = floor(n/2)) both "
    "> 0. Per clock the eligible cell with the highest t is held, traded in direction s. "
    "Disclosure: the first run scored only the long net (gross - cost) and took its sign, which "
    "made cost-only cells (the pack: zero gross, net = -cost every event) 'significant shorts' "
    "with t up to -7; that run's held cells and book statistics were printed before the error was "
    "seen; this ruling is the correction (the card's 'net' is the net of the traded direction) and "
    "nothing else was changed after it.",
    "8 Size: weight = min(1 / sd, 1 / c) units, sd = training sd of net per event (bp per unit, "
    "ddof 1), c = the most events of that cell open at one time in the test year (calendars are "
    "public in advance). Each held cell then risks about 1 bp per event and no clock ever holds "
    "more than one 3k unit of summed absolute DV01. Book P&L is in bp per USD 3k DV01 unit.",
    "9 Netting: every entry, exit and roll trade of every held cell of every test year is pooled "
    "by (instrument, contract, time code); cost is paid on the absolute net quantity of each "
    "group (pack: per leg contract). Gross P&L is marked daily on the sessions each window spans "
    "(W2/W3 intraday returns on D). Statistics use the daily net ledger on every session of the "
    "period (flat sessions included): Sharpe = mean / sd x sqrt(252), NW t = desk_cost.nw_t of the "
    "daily net, a year is positive when its summed daily net is > 0.",
    "10 Month-end: the ex-month-end book drops every held cell of the month-end clock (without "
    "re-selection; the other cells and weights are unchanged and netting is redone). The "
    "batch file asks for the book without 'the month-end cells' and the card for the book without "
    "the EOM-1 cell (ZN or ZF, W1/W2 of month-end); every month-end cell is dropped, the stricter "
    "reading. A book that also drops the quarter-end clock is reported for information.",
    "11 Holdout footprint: OPS-1 buyback operations from 2024-05-01 (data/ops/tsy_buybacks.csv). "
    "A Treasury-futures event (outright or pair) whose holding interval overlaps the interval "
    "from the 15:00 mark of the session before an operation to the operation's close time is not "
    "traded (all roots, not only the sector-matched one: stricter). Pack events are not in the "
    "footprint. The same rule applies to placebo calendars.",
    "12 Placebo: 200 fake calendars (seed 20261209 + k). For each clock and year, the fake dates "
    "keep the real number of events per weekday and are drawn without replacement from sessions "
    "that are no clock's real date (union of all 21 clocks) and lie at least 3 sessions from "
    "either end of the data; if a weekday pool is too small the rest come from the year's other "
    "free sessions (counted). Timed clocks keep the year's real release times, shuffled over the "
    "fake dates. Each fake calendar runs through the same machine (cells, walk-forward, sizes, "
    "netting, holdout footprint). Percentile = share of placebo 2019-2024 Sharpes below the real "
    "one (ties count half).",
    "13 Pass (H1, decided on 2019-2024 only): Sharpe >= 0.7, NW t >= 2, at least 4 of 6 years "
    "positive and Sharpe above the placebo's 95th percentile; the ex-month-end book must be "
    "positive in 2019-2024 for the card to count as new breadth. 2013-2018 is information. A "
    "December event whose exit would fall in 2025 is not traded (sealed).",
)


class SealError(ValueError):
    """An input row is dated on or after the seal (2025-01-01)."""


def guard(name: str, days: Iterable[Any]) -> None:
    """Raise ``SealError`` on any date >= ``SEAL``; record the latest date seen per input."""
    vals = [pd.Timestamp(d).date() for d in days if not pd.isna(d)]
    if not vals:
        msg = f"{name}: no dated rows"
        raise ValueError(msg)
    latest = max(vals)
    if latest >= SEAL:
        msg = f"{name}: row dated {latest} is on or after the seal {SEAL}"
        raise SealError(msg)
    prev = LOADED.get(name)
    LOADED[name] = max(prev, latest.isoformat()) if prev else latest.isoformat()


# ------------------------------------------------------------------ calendar and clocks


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
    last = np.flatnonzero(np.r_[cal.month[1:] != cal.month[:-1], True])
    return last.astype(np.int64)


def quarter_end_sessions(cal: Calendar) -> IntArray:
    """Month-end sessions of March, June, September and December."""
    me = month_end_sessions(cal)
    return me[(cal.month[me] % 12) % 3 == 2]


def coupon15_sessions(cal: Calendar) -> IntArray:
    """First session on or after the 15th of each month (inside that month)."""
    out: list[int] = []
    seen: set[int] = set()
    for i, d in enumerate(cal.days):
        if d.day >= 15 and cal.month[i] not in seen:
            seen.add(int(cal.month[i]))
            out.append(i)
    return np.array(out, dtype=np.int64)


def clock_from_dates(
    name: str, cal: Calendar, days: Sequence[date], minutes: Sequence[int] | None
) -> tuple[Clock, int]:
    """Clock of the event dates (duplicates kept once) and the count dropped inside the data."""
    pairs: dict[int, int] = {}
    dropped = 0
    lo, hi = cal.days[0], cal.days[-1]
    for k, d in enumerate(days):
        i = cal.pos.get(d)
        if i is None:
            dropped += int(lo <= d <= hi)  # outside the data range: not an event of this screen
            continue
        slot = -1 if minutes is None else SLOT_OF[minutes[k]]
        pairs.setdefault(i, slot)
    idx = np.array(sorted(pairs), dtype=np.int64)
    slots = np.array([pairs[i] for i in idx], dtype=np.int64)
    return Clock(name=name, d=idx, slot=slots), dropped


def _hhmm(text: str) -> int:
    t = text.strip().upper()
    if t.endswith(("AM", "PM")):
        hm, ampm = t[:-2].strip(), t[-2:]
        h, m = (int(x) for x in hm.split(":"))
        h = h % 12 + (12 if ampm == "PM" else 0)
        return h * 60 + m
    h, m = (int(x) for x in t.split(":"))
    return h * 60 + m


def _csv(path: Path, date_col: str) -> pd.DataFrame:
    df = pd.read_csv(path, comment="#", dtype=str)
    df[date_col] = pd.to_datetime(df[date_col]).dt.date
    df = df.loc[df[date_col] < SEAL].reset_index(drop=True)
    guard(f"calendar:{path.name}", df[date_col])
    return df


def raw_calendars(root: Path) -> dict[str, tuple[list[date], list[int] | None]]:
    """Dated, timed events of the 18 file-based clocks (dates before the seal only)."""
    out: dict[str, tuple[list[date], list[int] | None]] = {}
    cal_dir, ev_dir = root / "configs" / "calendars", root / "configs" / "events"
    fd = _csv(cal_dir / "fomc_dates.csv", "date")
    fe = _csv(cal_dir / "fomc_events.csv", "date")
    times = dict(zip(fe["date"], fe["statement_et"], strict=True))
    st = fd.loc[fd["kind"].eq("statement"), "date"].tolist()
    missing = [d for d in st if d not in times]
    if missing:
        msg = f"FOMC statements without a time in fomc_events.csv: {missing[:5]}"
        raise ValueError(msg)
    out["fomc_statement"] = (st, [_hhmm(times[d]) for d in st])
    mins = fd.loc[fd["kind"].eq("minutes"), "date"].tolist()
    out["fomc_minutes"] = (mins, [840] * len(mins))
    bls = _csv(ev_dir / "us_bls_0830_2009_2026.csv", "date")
    for clock, events in (
        ("nfp", ("empsit",)),
        ("cpi", ("cpi",)),
        ("ppi", ("ppi",)),
        ("eci_import", ("eci", "ximpim")),
    ):
        sub = bls.loc[bls["event"].isin(events)].sort_values("date")
        out[clock] = (sub["date"].tolist(), [_hhmm(t) for t in sub["time_et"]])
    ten = _csv(ev_dir / "us_1000_rule_releases.csv", "date")
    for clock in ("ism_mfg", "ism_svc", "cb_conf"):
        sub = ten.loc[ten["event"].eq(clock)].sort_values("date")
        out[clock] = (sub["date"].tolist(), [_hhmm(t) for t in sub["time_et"]])
    auc = _csv(cal_dir / "treasury_auctions_notes_bonds.csv", "auction_date")
    nominal = auc.loc[auc["inflation_index_security"].eq("No") & auc["floating_rate"].eq("No")]
    for clock, term in AUCTION_TENORS.items():
        sub = nominal.loc[nominal["original_security_term"].eq(term)].sort_values("auction_date")
        out[clock] = (sub["auction_date"].tolist(), [_hhmm(t) for t in sub["closing_time_comp"]])
    tips = auc.loc[auc["inflation_index_security"].eq("Yes")].sort_values("auction_date")
    out["auc_tips"] = (tips["auction_date"].tolist(), [_hhmm(t) for t in tips["closing_time_comp"]])
    ref = _csv(cal_dir / "treasury_refunding.csv", "statement_date").sort_values("statement_date")
    rt = ["09:00" if t.strip().upper() == "NOT STATED" else t for t in ref["statement_time_et"]]
    out["refunding"] = (ref["statement_date"].tolist(), [_hhmm(t) for t in rt])
    return out


def build_clocks(
    cal: Calendar, raw: Mapping[str, tuple[list[date], list[int] | None]]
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
        clocks[name], dropped[name] = clock_from_dates(name, cal, days, minutes)
    if set(clocks) != set(CLOCKS):
        msg = f"clock set mismatch: {sorted(set(clocks) ^ set(CLOCKS))}"
        raise ValueError(msg)
    return {c: clocks[c] for c in CLOCKS}, dropped


# ------------------------------------------------------------------ instruments


@dataclass(frozen=True, slots=True, kw_only=True)
class Base:
    """One tradable base instrument on the master sessions (n sessions, L leg contracts).

    ``r[i]``: long P&L (bp per USD 3k DV01 unit) from the previous mark to the mark of session i;
    0 on a session without a mark (its move is in the next marked session), NaN when unknown.
    ``pre[s, i]`` / ``post[s, i]``: long P&L from the previous mark to one minute before slot s on
    session i / from one minute after slot s to the mark of i. ``into[i]`` / ``after[i]``:
    contract codes held into / after the mark of i (each leg carries 1/L of the position).
    ``side[i]``: cost of one order side of one unit traded on session i (bp). ``roll_unit[i]``:
    cost of carrying one unit across the mark of i (0 when the contracts do not change).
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
    if pre.shape != (len(SLOTS), n) or post.shape != (len(SLOTS), n):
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

    @property
    def entry_session(self) -> IntArray:
        """Session of the entry trade."""
        return self.a

    @property
    def exit_session(self) -> IntArray:
        """Session of the exit trade."""
        return self.b


def spans(clock: Clock, window: str, n: int) -> Spans | None:
    """Window of every event of ``clock`` (None when the window is undefined: W3 untimed)."""
    d = clock.d
    slot_min = np.array(SLOTS, dtype=np.int64)[np.clip(clock.slot, 0, None)]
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
    valid = valid & np.isfinite(gross) & np.isfinite(cost)
    return gross, cost, valid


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


def build_cells(clocks: Mapping[str, Clock], bases: Mapping[str, Base], n: int) -> list[Cell]:
    """Every defined cell of every clock (972 with the real calendars)."""
    cells: list[Cell] = []
    for name, clock in clocks.items():
        for w in WINDOWS:
            sp = spans(clock, w, n)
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


# ------------------------------------------------------------------ walk-forward selection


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


def train_screen(gross: FloatArray, cost: FloatArray) -> tuple[int, float, float, bool]:
    """Direction, NW t, sd and halves rule of a training series (time order).

    The direction is the sign of the mean gross; the net of that direction is
    ``sign * gross - cost`` (a short pays the same cost as a long). Returns (sign, NW t of the
    directional net, its sd, both halves' mean net > 0).
    """
    sign = 1 if float(gross.mean()) >= 0 else -1
    net = sign * gross - cost
    t = desk_cost.nw_t(net)
    sd = float(net.std(ddof=1))
    h = len(net) // 2
    agree = float(net[:h].mean()) > 0 and float(net[h:].mean()) > 0
    return sign, t, sd, agree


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
    footprints: Sequence[tuple[int, int]] = (),
) -> list[Held]:
    """Cells held in test ``year``: walk-forward screen on events that ended before it."""
    best: dict[str, Held] = {}
    excl_cache: dict[int, BoolArray] = {}
    for c in cells:
        n = len(c.valid)
        if n == 0:
            continue
        exit_year = cal.year[np.clip(c.sp.exit_session, 0, cal.n - 1)]
        train = c.valid & (exit_year < year)
        k = int(train.sum())
        if k < MIN_TRAIN:
            continue
        sign, t, sd, agree = train_screen(c.gross[train], c.cost[train])
        if not (math.isfinite(t) and t >= T_MIN and agree and sd > 0):
            continue
        prev = best.get(c.clock)
        if prev is not None and prev.t >= t:
            continue
        entry_year = cal.year[np.clip(c.sp.entry_session, 0, cal.n - 1)]
        test = c.valid & (entry_year == year)
        if c.instrument != "PACK" and footprints:
            key = id(c.sp)
            if key not in excl_cache:
                excl_cache[key] = ops_excluded(c.sp, footprints)
            test = test & ~excl_cache[key]
        conc = max(max_concurrency(c.sp.entry_t[test], c.sp.exit_t[test]), 1)
        best[c.clock] = Held(
            cell=c,
            year=year,
            sign=sign,
            t=t,
            n_train=k,
            sd=sd,
            conc=conc,
            weight=min(1.0 / sd, 1.0 / conc),
            test=test,
        )
    return [best[k] for k in CLOCKS if k in best]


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
    parts: dict[str, list[npt.NDArray[Any]]] = {k: [] for k in LegEvents.__slots__}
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
        empty_i, empty_f = np.zeros(0, dtype=np.int64), np.zeros(0)
        return LegEvents(
            base=empty_i, kind=empty_i, a=empty_i, b=empty_i, d=empty_i, slot=empty_i, size=empty_f
        )
    cat = {k: np.concatenate(v) for k, v in parts.items()}
    return LegEvents(**cat)


def ledger(bases: Sequence[Base], legs: LegEvents, n: int) -> tuple[FloatArray, FloatArray]:
    """Daily gross P&L and netted cost (bp per USD 3k DV01 unit) of the leg events."""
    gross = np.zeros(n)
    cost = np.zeros(n)
    tb: list[IntArray] = []
    tc: list[IntArray] = []
    tt: list[IntArray] = []
    tq: list[FloatArray] = []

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
            add(bi, base.into[d], d * DAY + np.array(SLOTS)[sl] - 1, -s)
        post = m & (legs.kind == KIND_POST)
        if post.any():
            d, sl, s = legs.d[post], legs.slot[post], legs.size[post]
            np.add.at(gross, d, s * base.post[sl, d])
            add(bi, base.into[d], d * DAY + np.array(SLOTS)[sl] + 1, s)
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


# ------------------------------------------------------------------ statistics


def period_stats(net: FloatArray, gross: FloatArray, cal: Calendar, y0: int, y1: int) -> dict:
    """Daily-ledger statistics of sessions in calendar years y0..y1."""
    m = (cal.year >= y0) & (cal.year <= y1)
    x, g = net[m], gross[m]
    sd = float(x.std(ddof=1)) if len(x) > 1 else math.nan
    sharpe = float(x.mean()) / sd * math.sqrt(ANNUAL) if sd > 0 else 0.0
    gsd = float(g.std(ddof=1)) if len(g) > 1 else math.nan
    by_year = {int(y): float(x[cal.year[m] == y].sum()) for y in range(y0, y1 + 1)}
    t = desk_cost.nw_t(x) if sd > 0 else 0.0
    return {
        "sessions": int(m.sum()),
        "active_sessions": int((np.abs(g) > 0).sum()),
        "sharpe": sharpe,
        "nw_t": float(t) if math.isfinite(t) else 0.0,
        "gross_sharpe": float(g.mean()) / gsd * math.sqrt(ANNUAL) if gsd > 0 else 0.0,
        "mean_daily_net_bp": float(x.mean()),
        "mean_daily_gross_bp": float(g.mean()),
        "sum_net_bp": float(x.sum()),
        "sum_gross_bp": float(g.sum()),
        "net_bp_by_year": by_year,
        "years_positive": int(sum(v > 0 for v in by_year.values())),
    }


def year_sharpe(net: FloatArray, cal: Calendar, year: int) -> float:
    """Annualised Sharpe of the daily net ledger inside one calendar year."""
    x = net[cal.year == year]
    sd = float(x.std(ddof=1)) if len(x) > 1 else 0.0
    return float(x.mean()) / sd * math.sqrt(ANNUAL) if sd > 0 else 0.0


@dataclass(frozen=True, slots=True, kw_only=True)
class Machine:
    """One run of the machine on one calendar set."""

    held: dict[int, list[Held]]
    ledgers: dict[str, tuple[FloatArray, FloatArray]]  # book -> (gross, net)
    stats: dict[str, dict[str, dict]]  # book -> period -> stats


def run_machine(
    clocks: Mapping[str, Clock],
    bases: Mapping[str, Base],
    cal: Calendar,
    footprints: Sequence[tuple[int, int]],
) -> Machine:
    """Cells, walk-forward selection, sizes, netted books and period statistics."""
    cells = build_cells(clocks, bases, cal.n)
    held = {y: select_year(cells, cal, y, footprints) for y in TEST_YEARS}
    every = [h for hs in held.values() for h in hs]
    base_list = [bases[b] for b in BASES]
    ledgers: dict[str, tuple[FloatArray, FloatArray]] = {}
    stats: dict[str, dict[str, dict]] = {}
    for book, drop in BOOKS.items():
        gross, cost = ledger(base_list, book_legs(every, drop), cal.n)
        net = gross - cost
        ledgers[book] = (gross, net)
        stats[book] = {p: period_stats(net, gross, cal, *yy) for p, yy in PERIODS.items()}
    return Machine(held=held, ledgers=ledgers, stats=stats)


# ------------------------------------------------------------------ placebo


def placebo_clocks(
    real: Mapping[str, Clock], cal: Calendar, rng: np.random.Generator, margin: int = 3
) -> tuple[dict[str, Clock], int]:
    """Fake calendars: same count per (year, weekday), dates off every real clock date.

    Returns the clocks and the number of fake dates taken from another weekday (pool too small).
    """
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
            wds = cal.weekday[c.d[in_y]]
            need_extra = 0
            for wd, k in Counter(wds.tolist()).items():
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
    WHERE year BETWEEN 2010 AND 2024 AND session_date < DATE '2025-01-01'
        AND CAST(timezone('America/New_York', {ts}) AS DATE) = session_date
        AND hour(timezone('America/New_York', {ts})) BETWEEN 7 AND 14
),
slots AS (SELECT unnest($slots) AS slot)
SELECT session_date, instrument_id, slot,
    arg_max(close, ts) FILTER (WHERE m BETWEEN slot - 60 AND slot - 2) AS pre_px,
    arg_min(close, ts) FILTER (WHERE m BETWEEN slot AND slot + 29) AS post_px
FROM bars JOIN slots ON m BETWEEN slot - 60 AND slot + 29
GROUP BY session_date, instrument_id, slot
"""


def slot_prices(path: Path, ts_col: str, need: pd.DataFrame | None = None) -> pd.DataFrame:
    """Last price known one minute before and first price one minute after each slot."""
    join = ""
    with _connect() as con:
        if need is not None:
            con.register("need", need)
            join = "SEMI JOIN need USING (session_date, instrument_id)"
        sql = _SLOT_SQL.format(ts=ts_col, join=join)
        out = con.execute(sql, {"path": str(path / "**" / "*.parquet"), "slots": list(SLOTS)}).df()
    out["session_date"] = pd.to_datetime(out["session_date"]).dt.date
    guard(f"intraday:{path.name}", out["session_date"])
    return out


def _slot_matrix(df: pd.DataFrame, col: str, pos: Mapping[date, int], n: int) -> FloatArray:
    out = np.full((len(SLOTS), n), np.nan)
    if df.empty:
        return out
    i = df["session_date"].map(pos)
    ok = i.notna().to_numpy()
    s = df["slot"].map(SLOT_OF).to_numpy()[ok]
    out[s, i.to_numpy()[ok].astype(np.int64)] = df[col].to_numpy(dtype=float)[ok]
    return out


def _sealed_gsw() -> pd.DataFrame:
    g = load_gsw_curve()
    g = g.loc[pd.to_datetime(g["date"], utc=True) < pd.Timestamp(SEAL, tz="UTC")]
    guard("gsw", g["date"])
    return g


def load_treasury(cal_days: Sequence[date] | None = None) -> tuple[pd.DataFrame, Calendar]:
    """15:00 marks of the six roots (GSW cut at the seal) and the ZN master calendar."""
    gsw = _sealed_gsw()
    marks._gsw = lambda: gsw  # DV01 conversions from the sealed curve only (ruling 1)
    tm = marks.treasury_marks(TREASURY, sample="recent")
    guard("treasury_marks", tm["session_date"])
    days = cal_days or sorted(set(tm.loc[tm["root"].eq("ZN"), "session_date"]))
    return tm, make_calendar(days)


def treasury_base(
    root: str, tm: pd.DataFrame, intraday: pd.DataFrame, cal: Calendar, cost_side: float
) -> tuple[Base, int]:
    """Base arrays of one Treasury root; returns it and the count of off-calendar marks."""
    n = cal.n
    rows = tm.loc[tm["root"].eq(root)].sort_values("session_date").reset_index(drop=True)
    prev_dv01 = rows["dv01_bp"].shift(1)
    check = (rows["mark_px"] - rows["prev_px"]) * 100.0 / prev_dv01
    ok = check.notna() & rows["long_ret_bp"].notna()
    if not np.allclose(check[ok], rows.loc[ok, "long_ret_bp"], atol=1e-9):
        msg = f"{root}: DV01 convention differs from the harness"
        raise ValueError(msg)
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
    off = 0
    for d in rows.loc[~on, "session_date"]:  # a mark on a non-master session: next return unknown
        j = int(np.searchsorted(np.array(cal.days, dtype=object), d))
        off += 1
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
    base = make_base(
        root,
        r=r,
        has_mark=has,
        side=np.full(n, cost_side),
        roll_unit=roll,
        into=into,
        after=after,
        pre=_slot_matrix(px, "pre_ret", cal.pos, n),
        post=_slot_matrix(px, "post_ret", cal.pos, n),
    )
    return base, off


def load_pack(cal: Calendar) -> tuple[Base, dict[str, Any]]:
    """GE/SR3 reds pack base (settlements, legs fixed at entry, leg-level intraday prices)."""
    n = cal.n
    pk = marks.stir_pack_marks(PACK_POSITIONS, sample="recent")
    guard("stir_pack", pk["trade_date"])
    ge = read_stir_strip("GE", DATA_FROM, STIR_SWITCH + timedelta(days=1))
    sr = read_stir_strip("SR3", date(2022, 1, 1), SEAL)
    strip = pd.concat([ge, sr], ignore_index=True)
    strip = strip.loc[strip["family"].eq("quarterly")]
    guard("stir_strip", strip["trade_date"])
    strip["trade_date"] = pd.to_datetime(strip["trade_date"]).dt.date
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
    off = 0
    for j, row in pk.iterrows():
        i = cal.pos.get(row["trade_date"])
        if i is None:
            off += 1
            k = int(np.searchsorted(np.array(cal.days, dtype=object), row["trade_date"]))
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
    rebuilt = (
        need.assign(ch=(need["settle"] - need["settle_prev"]) / 0.01).groupby("i")["ch"].mean()
    )
    harness = pd.Series(r[rebuilt.index.to_numpy()], index=rebuilt.index)
    both = rebuilt.notna() & harness.notna()
    max_diff = float((rebuilt[both] - harness[both]).abs().max())
    if max_diff > 1e-6:
        msg = f"pack: leg settlements do not rebuild the harness pack ({max_diff:.3g} bp)"
        raise ValueError(msg)
    pairs = need.dropna(subset=["instrument_id"])[["session_date", "instrument_id"]]
    pairs = pairs.drop_duplicates().assign(
        instrument_id=lambda f: f["instrument_id"].astype(np.uint32),
        session_date=lambda f: pd.to_datetime(f["session_date"]),
    )
    norm = DATA_DIR / "norm" / "v1" / "ohlcv-1m"
    intr = pd.concat(
        [slot_prices(norm / f"root={rt}", "ts_event", pairs) for rt in ("GE", "SR3")],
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
    pre = np.full((len(SLOTS), n), np.nan)
    post = np.full((len(SLOTS), n), np.nan)
    agg = m.groupby(["i", "slot"]).agg(
        pre=("pre_ret", lambda s: s.mean() if s.notna().sum() == width else np.nan),
        post=("post_ret", lambda s: s.mean() if s.notna().sum() == width else np.nan),
    )
    if len(agg):
        ii = agg.index.get_level_values(0).to_numpy(dtype=np.int64)
        ss = agg.index.get_level_values(1).map(SLOT_OF).to_numpy(dtype=np.int64)
        pre[ss, ii] = agg["pre"].to_numpy(dtype=float)
        post[ss, ii] = agg["post"].to_numpy(dtype=float)
    info = {
        "rows": len(pk),
        "off_calendar_rows": off,
        "rebuild_max_diff_bp": max_diff,
        "sessions_with_pre_0830": int(np.isfinite(pre[SLOT_OF[510]]).sum()),
        "seam_rows_used": int(strip["ed_conversion_seam"].fillna(False).astype(bool).sum()),
    }
    base = make_base(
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
    return base, info


def load_footprints(cal: Calendar) -> tuple[list[tuple[int, int]], int]:
    """OPS-1 buyback footprints from 2024-05-01 as time-code intervals; and the op count."""
    bb = pd.read_csv(DATA_DIR / "ops" / "tsy_buybacks.csv", comment="#", dtype=str)
    bb["operation_date"] = pd.to_datetime(bb["operation_date"]).dt.date
    bb = bb.loc[(bb["operation_date"] >= OPS_FROM) & (bb["operation_date"] < SEAL)]
    guard("tsy_buybacks", bb["operation_date"])
    days = np.array(cal.days, dtype=object)
    out: list[tuple[int, int]] = []
    for d, close in zip(bb["operation_date"], bb["operation_close_time_est"], strict=True):
        i = int(np.searchsorted(days, d))
        if i >= cal.n:
            continue
        end_min = _hhmm(close) if cal.days[i] == d else MARK_MIN
        out.append(((i - 1) * DAY + MARK_MIN, i * DAY + end_min))
    return out, len(bb)


# ------------------------------------------------------------------ outputs


def _held_record(h: Held, cal: Calendar) -> dict[str, Any]:
    c = h.cell
    ev = h.sign * c.gross[h.test] - c.cost[h.test]
    return {
        "cell": c.key,
        "sign": h.sign,
        "train_t": round(h.t, 3),
        "train_n": h.n_train,
        "train_sd_bp": round(h.sd, 3),
        "weight_units": round(h.weight, 4),
        "test_events": int(h.test.sum()),
        "test_net_bp_per_event_unit": round(float(ev.mean()), 4) if len(ev) else None,
        "test_net_bp_weighted_sum": round(float(h.weight * ev.sum()), 4),
    }


def trial_rows(stats: Mapping[str, Mapping[str, dict]], placebo: Mapping[str, Any]) -> list[dict]:
    """Trial records (one metric per row) for each book and period."""
    rows: list[dict] = []
    note = "L0 batch 42 screen B (Claude); rulings in L0/claude/b42b/REPORT.md; CLOCKWF-1"
    for book, per in stats.items():
        for period, s in per.items():
            sample = SAMPLE_OF[period]
            n = s["sessions"]
            metrics: list[tuple[str, float, str]] = [
                ("sharpe_annual", s["sharpe"], "ratio"),
                ("daily_net_nw_t", s["nw_t"], "t"),
                ("gross_sharpe_annual", s["gross_sharpe"], "ratio"),
                ("daily_mean_net_bp", s["mean_daily_net_bp"], "bp"),
                ("daily_mean_gross_bp", s["mean_daily_gross_bp"], "bp"),
                ("years_positive", float(s["years_positive"]), "count"),
                ("active_sessions", float(s["active_sessions"]), "count"),
            ]
            pl = placebo.get(book, {}).get(period)
            if pl:
                metrics += [
                    ("placebo_percentile", pl["percentile"], "ratio"),
                    ("placebo_p95_sharpe", pl["p95"], "ratio"),
                ]
            if book == "full" and period == "2019-2024":
                metrics.append(("h1_pass", float(placebo["verdict"]["h1_pass"]), "bool"))
            rows.extend(
                {
                    "candidate_id": CANDIDATE[book],
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": name,
                    "value": round(float(v), 6),
                    "unit": unit,
                    "n_obs": n,
                    "cost_id": COST_ID,
                    "code": CODE_HASH,
                    "status": "ok",
                    "note": note,
                }
                for name, v, unit in metrics
                if math.isfinite(v)
            )
    return rows


def _pct(values: FloatArray, x: float) -> float:
    return float(100.0 * ((values < x).mean() + 0.5 * (values == x).mean()))


def main() -> int:
    """Run the real calendars and the 200 placebos; write results.json and trials.jsonl."""
    tm, cal = load_treasury()
    desk = desk_cost.load()
    bases: dict[str, Base] = {}
    off_calendar: dict[str, int] = {}
    panel_version = marks.store.latest_version("rates_1m", DATA_DIR)
    for root in TREASURY:
        intr = slot_prices(
            DATA_DIR / "panels" / "rates_1m" / str(panel_version) / f"root={root}", "ts"
        )
        side = desk[root].order_cost_bp(K_DV01)
        bases[root], off_calendar[root] = treasury_base(root, tm, intr, cal, side)
    bases["PACK"], pack_info = load_pack(cal)
    footprints, n_ops = load_footprints(cal)
    raw = raw_calendars(REPO_ROOT)
    clocks, dropped = build_clocks(cal, raw)
    if max(LOADED.values()) >= SEAL.isoformat():
        msg = "seal breached"
        raise SealError(msg)

    real = run_machine(clocks, bases, cal, footprints)
    n_cells = len(build_cells(clocks, bases, cal.n))
    print(f"cells defined: {n_cells}", file=sys.stderr)
    for book, per in real.stats.items():
        for p, s in per.items():
            print(
                f"{book:22s} {p}: Sharpe {s['sharpe']:+.2f} t {s['nw_t']:+.2f} "
                f"years+ {s['years_positive']}",
                file=sys.stderr,
            )

    pl: dict[str, dict[str, list[float]]] = {b: {p: [] for p in PERIODS} for b in BOOKS}
    pl_t: dict[str, list[float]] = {p: [] for p in PERIODS}
    pl_cells: list[float] = []
    shortfall = 0
    for k in range(N_PLACEBO):
        rng = np.random.default_rng(SEED + k)
        fake, sf = placebo_clocks(clocks, cal, rng)
        shortfall += sf
        mach = run_machine(fake, bases, cal, footprints)
        for b in BOOKS:
            for p in PERIODS:
                pl[b][p].append(mach.stats[b][p]["sharpe"])
        for p in PERIODS:
            pl_t[p].append(mach.stats["full"][p]["nw_t"])
        pl_cells.append(float(np.mean([len(v) for v in mach.held.values()])))
        if (k + 1) % 20 == 0:
            print(f"placebo {k + 1}/{N_PLACEBO}", file=sys.stderr)

    placebo: dict[str, Any] = {"n": N_PLACEBO, "fake_dates_off_weekday": shortfall}
    for b in BOOKS:
        placebo[b] = {}
        for p in PERIODS:
            v = np.array(pl[b][p])
            x = real.stats[b][p]["sharpe"]
            placebo[b][p] = {
                "real_sharpe": x,
                "percentile": _pct(v, x),
                "p50": float(np.percentile(v, 50)),
                "p90": float(np.percentile(v, 90)),
                "p95": float(np.percentile(v, 95)),
                "p99": float(np.percentile(v, 99)),
                "mean": float(v.mean()),
            }
    placebo["full_nw_t_p95"] = {p: float(np.percentile(pl_t[p], 95)) for p in PERIODS}
    placebo["mean_cells_held_per_year"] = float(np.mean(pl_cells))

    dec = real.stats["full"]["2019-2024"]
    ex = real.stats["ex_month_end"]["2019-2024"]
    gates = {
        "sharpe_ge_0.7": dec["sharpe"] >= PASS_SHARPE,
        "nw_t_ge_2": dec["nw_t"] >= PASS_T,
        "years_positive_ge_4": dec["years_positive"] >= PASS_YEARS,
        "above_placebo_p95": placebo["full"]["2019-2024"]["percentile"] > PASS_PLACEBO_PCT,
    }
    h1 = all(gates.values())
    placebo["verdict"] = {
        "gates": gates,
        "h1_pass": h1,
        "ex_month_end_positive": ex["sum_net_bp"] > 0,
        "counts_as_new_breadth": h1 and ex["sum_net_bp"] > 0,
    }

    held_count = Counter(h.cell.key for hs in real.held.values() for h in hs)
    held_val = Counter(h.cell.key for y, hs in real.held.items() if y >= 2019 for h in hs)
    contrib: Counter[str] = Counter()
    for y, hs in real.held.items():
        if y >= 2019:
            for h in hs:
                ev = h.sign * h.cell.gross[h.test] - h.cell.cost[h.test]
                contrib[h.cell.key] += float(h.weight * ev.sum())
    ex2020: dict[str, float] = {}
    for b in BOOKS:
        x = real.ledgers[b][1][(cal.year >= 2019) & (cal.year != 2020)]
        ex2020[b] = float(x.mean() / x.std(ddof=1) * math.sqrt(ANNUAL))
    # Month-end exposure through other clocks (report only): P&L booked on the last three
    # sessions of each month (the sessions W1/W2 of month-end span) and the ledger without them.
    me_idx = month_end_sessions(cal)
    last3 = np.zeros(cal.n, dtype=bool)
    for k in (0, 1, 2):
        last3[np.clip(me_idx - k, 0, None)] = True
    val = (cal.year >= 2019) & (cal.year <= 2024)
    me_share: dict[str, dict[str, float]] = {}
    for b in BOOKS:
        x = real.ledgers[b][1]
        y = np.where(last3, 0.0, x)[val]
        me_share[b] = {
            "share_of_2019_2024_net_on_last3_sessions": float(x[val & last3].sum() / x[val].sum()),
            "sharpe_2019_2024_last3_sessions_zeroed": float(
                y.mean() / y.std(ddof=1) * math.sqrt(ANNUAL)
            ),
            "nw_t_2019_2024_last3_sessions_zeroed": float(desk_cost.nw_t(y)),
        }
    years: dict[str, Any] = {}
    for y in TEST_YEARS:
        years[str(y)] = {
            "cells_held": [_held_record(h, cal) for h in real.held[y]],
            "n_cells": len(real.held[y]),
            **{f"sharpe_{b}": year_sharpe(real.ledgers[b][1], cal, y) for b in BOOKS},
            **{f"net_bp_{b}": float(real.ledgers[b][1][cal.year == y].sum()) for b in BOOKS},
        }
    events = {
        name: {
            "events": len(c.d),
            "dropped_no_mark": dropped[name],
            "per_year_2019_2024": round(
                float(np.mean([(cal.year[c.d] == y).sum() for y in range(2019, 2025)])), 2
            ),
        }
        for name, c in clocks.items()
    }
    results = {
        "card": CARD,
        "batch": "research/signals/L0/batch_2026-12-09_b42_breadth.md",
        "run_id": RUN_ID,
        "code_sha256": CODE_HASH,
        "cost_id": COST_ID,
        "rulings": list(RULINGS),
        "seal": {"latest_date_loaded": LOADED, "seal": SEAL.isoformat()},
        "data": {
            "sessions": cal.n,
            "first_session": cal.days[0].isoformat(),
            "last_session": cal.days[-1].isoformat(),
            "rates_1m_panel": str(panel_version),
            "off_calendar_marks": off_calendar,
            "pack": pack_info,
            "ops1_operations_excluded_from": OPS_FROM.isoformat(),
            "ops1_operations": n_ops,
        },
        "clocks": events,
        "cells_defined": n_cells,
        "test_years": years,
        "periods": real.stats,
        "cells_most_often_held": held_count.most_common(15),
        "cells_most_often_held_2019_2024": held_val.most_common(15),
        "placebo": placebo,
        "diagnostics": {
            "sharpe_2019_2024_without_2020": ex2020,
            "cell_net_bp_2019_2024_top": [(k, round(v, 2)) for k, v in contrib.most_common(8)],
            "cell_net_bp_2019_2024_bottom": [
                (k, round(v, 2)) for k, v in sorted(contrib.items(), key=lambda kv: kv[1])[:5]
            ],
            "cell_net_bp_2019_2024_sum_before_netting": round(sum(contrib.values()), 2),
            "month_end_sessions": me_share,
        },
    }
    (OUT / "results.json").write_text(json.dumps(results, indent=2, default=str) + "\n")
    rows = trial_rows(real.stats, placebo)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(json.dumps(placebo["verdict"], indent=1), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
