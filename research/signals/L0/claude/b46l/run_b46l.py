"""L0 batch 46, screen L (Claude, run ``claude-r1-20261209``): OPCOVER-1, RESDRAIN-1, DLEV-1.

Binding texts: ``research/signals/L0/batch_2026-12-09_b46_data.md`` (windows, pass rules), the
"Common rules" of ``batch_2026-12-08_b31_clocks.md`` and cards 1, 4 and 5 of
``research/ideas/round46_2026-12-09/SCOUT_DATA.md``. Built from those texts alone (screen K's folder
is not read). Every ruling is in ``RULINGS`` and in ``REPORT.md``. Run from the repo root::

    uv run --locked python research/signals/L0/claude/b46l/run_b46l.py

Seal: no row dated 2025-01-01 or later enters any computation. CSV inputs are filtered row by row
while they are parsed; parquet inputs are filtered by partition year and date at read time; the
futures marks and the STIR strip are read through the library with an end date of 2024-12-31.
``LOADED`` records the latest date of every input and ``run`` refuses to finish if any is past
2024-12-31. Outputs are aggregates only: no price level, no cost parameter.
"""

import argparse
import csv
import hashlib
import importlib.util
import json
import math
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path
from statistics import NormalDist
from types import ModuleType
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.book import ledger
from ustalpha.config import DATA_DIR
from ustalpha.data.stir_strip import read_stir_strip
from ustalpha.eval import desk_cost
from ustalpha.screen.marks import stir_outright_order_cost_bp, treasury_marks
from ustalpha.screen.reference import eom1_mtm
from ustalpha.screen.verdict import eom1_booked
from ustalpha.units import spec as futures_spec

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

HERE: Final = Path(__file__).resolve().parent
REPO: Final = HERE.parents[3]
NY: Final = ZoneInfo("America/New_York")
RUN_ID: Final = "claude-r1-20261209"
VARIANT: Final = "b46l"
NOTE: Final = "L0 batch 46 screen L (Claude, r1); rulings in claude/b46l/REPORT.md"
SEAL: Final = date(2025, 1, 1)
LAST_DAY: Final = date(2024, 12, 31)
READ_FROM: Final = date(2010, 1, 1)  # futures marks: lookback start
LOADED: dict[str, str] = {}

FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA256: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"

TREASURY: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
TN_START: Final = date(2016, 1, 11)  # first TN session in the marks (older rows: another contract)
FEE_USD_SIDE: Final = 1.25  # one-tick stress: USD 2.50 per contract per round trip
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
MIN_DEV_TRADES: Final = 100
RECENT_MIN_TRADES: Final = 30
CORR_MAX: Final = 0.30
ALPHA: Final = 0.05

# OPCOVER-1 (card 1)
DELIVERABLE_YEARS: Final[dict[str, tuple[float, float]]] = {
    "ZT": (1 + 9 / 12, 2.0),
    "ZF": (4 + 2 / 12, 5.25),
    "ZN": (6.5, 10.0),
    "TN": (9 + 5 / 12, 10.0),
    "ZB": (15.0, 25.0),
    "UB": (25.0, 30.0),
}
MONTH_CODES: Final = "FGHJKMNQUVXZ"
OP_LOOKBACK: Final = 20
OP_MIN_HISTORY: Final = 10
OP_Z: Final = 0.67
ENTRY_LAG: Final = timedelta(minutes=60)
MARK_TIME: Final = time(15, 0)

# RESDRAIN-1 (card 4)
RRP_REGULAR_FROM: Final = date(2013, 9, 23)
DRAIN_WEEKS: Final = 4
DRAIN_LOOKBACK: Final = 104
DRAIN_MIN: Final = 52
DRAIN_Z: Final = 1.0
DRAIN_HOLD: Final = 10
DTS_TIME: Final = time(16, 0)
SCARCE_REPO_PCT: Final = 0.05
OFR_MNEMONIC: Final = "REPO-TRI_AR_OO-P"

# DLEV-1 (card 5)
GROWTH_WEEKS: Final = 13
DLEV_LOOKBACK: Final = 104
DLEV_MIN: Final = 52
TRANCHES: Final = 4
TRANCHE_DAYS: Final = 28
LENT_PRE: Final = ("PDFSOUSTOC", "PDFSOUSTT")
LENT_POST: Final = "PDSOOS-UTSETTOT"
BORROWED_PRE: Final = ("PDFSIUSTOC", "PDFSIUSTT")
BORROWED_POST: Final = "PDSIOSB-UTSETTOT"
PRE_LAST: Final = date(2013, 3, 27)
CARRY_WEEKS: Final = 4
DIAGNOSTIC: Final = frozenset({"X1"})


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """One sample of one card: sessions ``start..end`` and three sub-periods (development)."""

    name: str
    start: date
    end: date
    subperiods: tuple[tuple[str, date, date], ...] = ()

    @property
    def years(self) -> float:
        """Length in years."""
        return ((self.end - self.start).days + 1) / 365.25


STD_SUB: Final = (
    ("2010-12", date(2010, 6, 7), date(2012, 12, 31)),
    ("2013-15", date(2013, 1, 1), date(2015, 12, 31)),
    ("2016-18", date(2016, 1, 1), date(2018, 12, 31)),
)
STD_WINDOWS: Final = (
    Window(name="development", start=date(2010, 6, 7), end=date(2018, 12, 31), subperiods=STD_SUB),
    Window(name="validation", start=date(2019, 1, 1), end=date(2022, 12, 31)),
    Window(name="recent", start=date(2023, 1, 1), end=date(2024, 12, 31)),
)
DRAIN_WINDOWS: Final = (
    Window(
        name="development",
        start=date(2014, 1, 1),
        end=date(2020, 12, 31),
        subperiods=(
            ("2014-16", date(2014, 1, 1), date(2016, 12, 31)),
            ("2017-18", date(2017, 1, 1), date(2018, 12, 31)),
            ("2019-20", date(2019, 1, 1), date(2020, 12, 31)),
        ),
    ),
    Window(name="validation", start=date(2021, 1, 1), end=date(2022, 12, 31)),
    Window(name="recent", start=date(2023, 1, 1), end=date(2024, 12, 31)),
)

RULINGS: Final = (
    "R1 Seal. Every input is cut before 2025-01-01: CSV rows are dropped while parsed, parquet "
    "partitions after 2024 are never opened and rows are filtered on their date at read, futures "
    "marks and the STIR strip are read with end 2024-12-31. LOADED records the latest date per "
    "input; the run stops if any is 2025-01-01 or later.",
    "R2 Clock and P&L. Master calendar = sessions with a ZN 15:00 mark (library treasury_marks: "
    "close of the last 1-minute bar starting 14:00-14:59 New York, front contract, rolled at the "
    "15:00 mark of its last session). P&L in yield bp per USD 3k DV01 unit (GSW DV01 of the "
    "library); STIR legs in rate bp per USD 3k DV01 of the contract. No return spans two "
    "contracts: 'no trade across a roll' is read as the library's roll (a held leg is carried "
    "into the next contract at the same 15:00 mark, charged one exit and one entry order).",
    "R3 Costs. Treasury legs desk-v1 per order at USD 3k DV01 (ustalpha.eval.desk_cost, "
    "DECISION_K); ZQ and SR3 legs tick-v1 per order side (marks.stir_outright_order_cost_bp, the "
    "held contract's tick on the order date). Stress: one tick per side plus USD 1.25 per "
    "contract per side on every order (Treasury: tick in yield bp from the root's GSW DV01; "
    "STIR: one full tick, stricter than tick-1.5). Orders of overlapping trades are never netted "
    "(conservative).",
    "R4 Trades and windows. A trade belongs to the window of its entry session; a trade whose "
    "exit falls after the window's last session is dropped from that window (counted as "
    "straddling), so no P&L crosses a window edge. Daily series = every session of the window, "
    "zero when flat.",
    "R5 Statistics. Floored daily t = mean daily net / max(iid SE, Newey-West SE lag 10, lag "
    "21). L0 (development): floored t >= 2, mean daily net > 0 in >= 2 of 3 sub-periods, mean "
    "gross per trade >= 3 x mean round trip (two orders per leg at entry units), validation MDE "
    "per trade (2 x sd of development net per trade / sqrt(development trades per year x "
    "validation years)) <= development net per trade, and at least 100 development trades "
    "(fewer: underpowered, no pass). Batch-16 admission on development and validation daily net "
    "(screen.verdict rule, EOM-1 correlation = max of the MTM proxy and the booked stream on "
    "pooled sessions). Recent net > 0 is a gate only where recent has power (>= 30 recent "
    "trades; OPCOVER-1: never, pre-stated). Holm within each card over every arm run, one-sided "
    "p from the development floored t.",
    "R6 CLOCKWF-1 correlation. The frozen machine (clockwf1_frozen.py, sha256 checked) run for "
    "test years 2019-2024, primary training lag, full book; Pearson correlation of its daily net "
    "with each H1's daily net (validation + recent windows joined) on common sessions 2019-2024.",
    "O1 Operations: fed_tsy_ops.csv rows 'Outright Coupon Purchase' (H1, S1, S2) and 'Outright "
    "Coupon Sale' (S3), every size (the card sets no size floor; small-value exercises stay in). "
    "c = log(totalParAmtSubmitted / totalParAmtAccepted); no row has zero accepted.",
    "O2 Target root: deliverable window in years of remaining maturity from the first day of the "
    "delivery month of the root's front contract (symbol of its last marked session on or before "
    "the operation date): ZT 1y9m-2y, ZF 4y2m-5y3m, ZN 6y6m-10y, TN 9y5m-10y (from 2016-01-11), "
    "ZB 15-25y, UB 25-30y (current CBOT rules applied to every year). The announced range is "
    "converted to years from the same date; overlap in years; the largest overlap wins; ties go "
    "to the narrower window. If no root overlaps, the root whose window is nearest to the range "
    "(ties: the shorter root).",
    "O3 Pair root: of the target's neighbours in the maturity order ZT, ZF, ZN, [TN], ZB, UB, "
    "the one with the least overlap with the range; ties: the neighbour on the side away from "
    "the range (shorter if the range midpoint is at or above the target window's midpoint).",
    "O4 Same day, same target: submitted and accepted are summed over the day's operations, the "
    "close time is the latest close, the range is their union (min start, max end) for the pair.",
    "O5 z: c minus the mean of c over the previous (strictly earlier dates) <= 20 events of the "
    "same target root, divided by their sd (ddof 1); at least 10 needed. Sales keep their own "
    "history.",
    "O6 Public time: results are public at the operation close at the latest; entry is the 15:00 "
    "mark of the operation date when close + 60 minutes <= 15:00 New York (close <= 14:00), else "
    "the next session's mark. Exit at the 15:00 mark of the second session after the operation "
    "date (D+2; S1: D+5). Both legs must be marked at entry and exit, else the event is skipped.",
    "O7 No stacking per unordered root pair: an event is skipped while a trade on the same pair "
    "is open (a new entry at the old trade's exit mark is allowed). S2 trades every event with "
    "weight clip(z/2, -1, 1) (short target at positive weight). S3 sign reversed (z >= 0.67: "
    "long target, short pair). S4 (TIPS) and S5 (agency MBS) are information-only proxies whose "
    "leg mapping the card leaves open: not run. S6 is excluded by the card (OPS-1 footprint).",
    "D1 TGA (USD bn): DTS operating cash 'Federal Reserve Account' close_today_bal to "
    "2021-09-30, 'Treasury General Account (TGA)' close_today_bal 2021-10-01..2022-04-15, and "
    "from 2022-04-18 the 'Treasury General Account (TGA) Closing Balance' row, whose value sits "
    "in open_today_bal (close_today_bal is empty on those rows). Tax and loan, SFP and "
    "cash-investment rows are not TGA. Wednesday value = the last record on or before the "
    "Wednesday.",
    "D2 ON RRP (USD bn): FRED RRPONTSYD, last value on or before the Wednesday within 7 days; "
    "undefined before 2013-09-23 (the facility was not regular before), so D starts in 2013-10 "
    "and z (>= 52 prior D) in 2014-10.",
    "D3 D = X(Wed) - X(Wed - 4 weeks), X = TGA + ON RRP; z = (D - mean of the previous 104 "
    "weekly D) / their sd, at least 52 prior values (the current D is not in its own baseline).",
    "D4 Public time: the Wednesday TGA close is published in the DTS at 16:00 New York on the "
    "next business day (weekday, not a US federal holiday); ON RRP results the same day about "
    "13:15. Decision time = that DTS time; entry = the first master session whose 15:00 mark is "
    "after it (Friday normally), at the ZQ settlement of that session (the STIR 15:00 mark).",
    "D5 Instrument: ZQ contract of the calendar month after the entry session's month (m+1), "
    "fixed at entry; z >= 1 short, z <= -1 long, one USD 3k DV01 unit; exit at the 10th master "
    "session after entry; no stacking (signals while a trade is open are skipped). P&L = rate "
    "change in bp of the fixed contract between settlements (rate = 100 - price).",
    "D6 Secondaries: S1 the SR3 quarterly with forward_position 1 at entry (data from 2018-05); "
    "S2 H1 only when the latest OFR tri-party overnight/open rate (preliminary, by available_at "
    "<= decision) is >= 5 bp above the bottom of the target range of the same date (NY Fed EFFR "
    "row target_from_pct); S3 H1 without signal weeks (the 7 days ending on the observation "
    "Wednesday) that contain the 15th of March, June, September or December or a quarter-end "
    "day.",
    "D7 Development 2014-01-01..2020-12-31 (batch table), first signal 2014-10; validation "
    "2021-2022; recent 2023-2024. Sub-periods 2014-16, 2017-18, 2019-20.",
    "L1 Lent (H1): PDFSOUSTOC + PDFSOUSTT to 2013-03-27 (series break SBP2013), PDSOOS-UTSETTOT "
    "from 2013-04-03 (breaks SBN2013, SBN2015, SBN2022, SBN2024). The definitions do NOT match: "
    "before 2013 the pair is all Treasury securities out (repo and lending, overnight/continuing "
    "plus term, about USD 3 trn); after, PDSOOS is securities lent only (about USD 0.1 trn; repo "
    "is PDSORA). The card names these series, so H1 uses them; growth never crosses a break.",
    "L2 g = log(X(t) / X(t - 13 weeks)), both as-of Wednesdays exactly 91 days apart, same break "
    "segment, both values present; z = (g - mean of the previous 104 weekly g) / their sd, at "
    "least 52 prior values (the baseline may span breaks: g itself never does).",
    "L3 Public time: available_at on file (Thursday 16:15 New York of the following week, Friday "
    "when Thursday is a holiday). Entry = the first master session whose 15:00 mark is after it.",
    "L4 Tranches: each week with a z opens one tranche of -clip(z, -1, 1) / 4 units of ZN (S3: "
    "ZB), exit at the first master session on or after entry + 28 days; a week without z opens "
    "none. Each tranche is one trade (orders not netted).",
    "L5 S1 borrowed: PDFSIUSTOC + PDFSIUSTT before, PDSIOSB-UTSETTOT after. S2 net = lent - "
    "borrowed (it changes sign, so no log): g = (N(t) - N(t - 13w)) / (lent + borrowed)(t - "
    "13w).",
    "L6 Suppressed FR 2004 values (flag '*', value missing; 54% of PDSOOS-UTSETTOT weeks after "
    "2013) stay missing in H1, S1-S3: a week without both values has no g. Diagnostic X1 "
    "(reported, outside Holm, never decides) carries the last published level of the same "
    "segment forward up to 4 weeks (causal: earlier releases only).",
)


class SealError(RuntimeError):
    """A row dated 2025-01-01 or later reached a computation."""


def guard(name: str, days: Iterable[Any]) -> None:
    """Raise ``SealError`` on any date on or after 2025-01-01; record the latest date per input."""
    vals = [pd.Timestamp(d).date() for d in days if not pd.isna(d)]
    if not vals:
        msg = f"{name}: no dated rows"
        raise ValueError(msg)
    latest = max(vals)
    if latest >= SEAL:
        msg = f"{name}: row dated {latest} is in the sealed period (>= {SEAL})"
        raise SealError(msg)
    prev = LOADED.get(name)
    LOADED[name] = max(prev, latest.isoformat()) if prev else latest.isoformat()


# ------------------------------------------------------------------ sealed readers


def read_csv_sealed(path: Path, date_col: str, name: str) -> pd.DataFrame:
    """Rows of a ``#``-commented CSV whose ISO date column is before 2025-01-01 (strings)."""
    rows: list[dict[str, str]] = []
    with path.open(newline="") as fh:
        lines = (ln for ln in fh if not ln.startswith("#"))
        for row in csv.DictReader(lines):
            day = row[date_col]
            if len(day) < 10 or day[4] != "-":
                msg = f"{name}: bad date {day!r}"
                raise ValueError(msg)
            if day[:10] < SEAL.isoformat():
                rows.append(row)
    out = pd.DataFrame(rows)
    guard(name, out[date_col])
    return out


def read_partitioned(directory: Path, date_col: str, name: str, **filters: Any) -> pd.DataFrame:
    """Year-partitioned parquet: partitions after 2024 are never opened; rows before 2025."""
    parts = sorted(p for p in directory.glob("year=*") if int(p.name.split("=")[1]) < SEAL.year)
    cut = pd.Timestamp(SEAL, tz="UTC")
    flt: list[tuple[str, str, Any]] = [(date_col, "<", cut)]
    flt += [(k, "in", list(v)) for k, v in filters.items()]
    frames = [pd.read_parquet(f, filters=flt) for p in parts for f in sorted(p.glob("*.parquet"))]
    out = pd.concat(frames, ignore_index=True)
    guard(name, out[date_col])
    return out


def read_ops() -> pd.DataFrame:
    """Fed Treasury operations (summary rows), sealed."""
    ops = read_csv_sealed(DATA_DIR / "ops" / "fed_tsy_ops.csv", "operationDate", "fed_tsy_ops")
    return ops.assign(
        day=pd.to_datetime(ops["operationDate"]).dt.date,
        start=pd.to_datetime(ops["maturityRangeStart"]).dt.date,
        end=pd.to_datetime(ops["maturityRangeEnd"]).dt.date,
        submitted=ops["totalParAmtSubmitted"].astype(float),
        accepted=ops["totalParAmtAccepted"].astype(float),
        close=ops["closeTime"].map(lambda s: time(int(s[:2]), int(s[3:5]))),
    )


def read_tga() -> pd.Series:
    """TGA closing balance, USD bn, by record date (ruling D1)."""
    d = read_csv_sealed(DATA_DIR / "macro" / "dts_operating_cash.csv", "record_date", "dts_tga")
    acct = d["account_type"]
    old = d.loc[acct.isin(["Federal Reserve Account", "Treasury General Account (TGA)"])]
    new = d.loc[acct.eq("Treasury General Account (TGA) Closing Balance")]
    vals = pd.concat(
        [
            pd.Series(old["close_today_bal"].astype(float).to_numpy(), index=old["record_date"]),
            pd.Series(new["open_today_bal"].astype(float).to_numpy(), index=new["record_date"]),
        ]
    )
    if vals.index.duplicated().any() or vals.isna().any():
        msg = "TGA: duplicate or missing balances"
        raise ValueError(msg)
    out = vals / 1000.0
    out.index = pd.Index([date.fromisoformat(s) for s in out.index])
    return out.sort_index()


def read_rrp() -> pd.Series:
    """ON RRP volume, USD bn, by date (FRED RRPONTSYD)."""
    d = read_csv_sealed(DATA_DIR / "macro" / "rrp.csv", "date", "fred_rrp")
    d = d.loc[d["rrp"].ne(".")]
    out = pd.Series(
        d["rrp"].astype(float).to_numpy(), index=[date.fromisoformat(s) for s in d["date"]]
    )
    return out.sort_index()


def read_dealer(keys: Sequence[str]) -> pd.DataFrame:
    """FR 2004 rows of ``keys`` (USD mn) with as-of dates before 2025-01-01."""
    cut = pd.Timestamp(SEAL, tz="UTC")
    d = pd.read_parquet(
        DATA_DIR / "funding" / "nyfed_primary_dealer.parquet",
        columns=["asof_date", "keyid", "value_usd_mn", "series_break", "available_at"],
        filters=[("asof_date", "<", cut), ("keyid", "in", list(keys))],
    )
    guard("fr2004", d["asof_date"].dt.date)
    if (d["available_at"] >= cut).any():
        late = d.loc[d["available_at"] >= cut]
        d = d.drop(index=late.index)  # published in 2025: unread by construction below
    return d.assign(asof=d["asof_date"].dt.date)


def read_ofr_overnight() -> pd.DataFrame:
    """OFR tri-party overnight/open average rate (preliminary vintage), percent."""
    d = read_partitioned(
        DATA_DIR / "funding" / "ofr_repo", "date", "ofr_repo", mnemonic=[OFR_MNEMONIC]
    )
    d = d.loc[d["vintage"].eq("preliminary")]
    return d.assign(day=d["date"].dt.date)[["day", "rate_pct", "available_at"]]


def read_target_floor() -> pd.Series:
    """Bottom of the FOMC target range (percent) by date, from the NY Fed EFFR rows."""
    d = read_partitioned(
        DATA_DIR / "funding" / "nyfed_rates", "date", "nyfed_rates", rate_type=["EFFR"]
    )
    return pd.Series(d["target_from_pct"].to_numpy(dtype=float), index=d["date"].dt.date)


def read_strip(root: str, first: date) -> pd.DataFrame:
    """STIR strip of ``root`` (library reader, end exclusive at 2025-01-01)."""
    s = read_stir_strip(root, first, SEAL)
    guard(f"stir_strip:{root}", s["trade_date"])
    return s


# ------------------------------------------------------------------ market (instrument arrays)


@dataclass(frozen=True, slots=True, kw_only=True)
class Instrument:
    """One tradable instrument on the master calendar (arrays of length n)."""

    ret: FloatArray  # P&L of +1 unit held from the previous marked session into this one
    marked: BoolArray
    roll: BoolArray  # the held contract is rolled at this session's mark
    cost: FloatArray  # decision cost of one order of one unit at this session
    stress: FloatArray  # one-tick-per-side cost of one order of one unit


@dataclass(slots=True, kw_only=True)
class Market:
    """Master calendar, its 15:00 mark times, and instruments (built lazily for STIR)."""

    days: tuple[date, ...]
    mark_ns: IntArray
    inst: dict[str, Instrument]
    symbols: dict[str, list[str | None]] = field(default_factory=dict)
    builders: dict[str, Callable[[str], Instrument]] = field(default_factory=dict)
    _pos: dict[date, int] = field(default_factory=dict)

    @property
    def n(self) -> int:
        """Number of sessions."""
        return len(self.days)

    def pos(self, day: date) -> int | None:
        """Session index of ``day`` (None if not a session)."""
        if not self._pos:
            self._pos.update({d: i for i, d in enumerate(self.days)})
        return self._pos.get(day)

    def get(self, name: str) -> Instrument:
        """Instrument by name (``ZN`` or ``ZQ|2014-05``); STIR contracts built on demand."""
        if name not in self.inst:
            root = name.split("|", maxsplit=1)[0]
            if root not in self.builders:
                msg = f"unknown instrument {name}"
                raise KeyError(msg)
            self.inst[name] = self.builders[root](name)
        return self.inst[name]

    def first_after(self, t: pd.Timestamp) -> int:
        """Index of the first session whose 15:00 mark is strictly after ``t``.

        Returns ``n`` (no session) when ``t`` is after the last mark or before the first one (a
        decision older than the calendar has no defined entry and is never piled onto day 0).
        """
        ns = pd.Timestamp(t).tz_convert("UTC").as_unit("ns").value
        i = int(np.searchsorted(self.mark_ns, ns, side="right"))
        return self.n if i == 0 else i


def build_market() -> Market:
    """Treasury instruments from the library's 15:00 marks (2010-01-01..2024-12-31)."""
    tm = treasury_marks(list(TREASURY), READ_FROM, LAST_DAY, sample="recent")
    guard("treasury_marks", tm["session_date"])
    zn = tm.loc[tm["root"].eq("ZN")].sort_values("session_date")
    days = tuple(zn["session_date"])
    idx = pd.Index(days)
    mark_ns = np.asarray(
        pd.DatetimeIndex(zn["available_at"]).tz_convert("UTC").as_unit("ns").asi8, dtype=np.int64
    )
    desk = desk_cost.load()
    inst: dict[str, Instrument] = {}
    symbols: dict[str, list[str | None]] = {}
    for root in TREASURY:
        r = tm.loc[tm["root"].eq(root)].set_index("session_date").reindex(idx)
        marked = r["mark_px"].notna().to_numpy()
        bpp = r["bp_per_point"].astype(float).ffill().bfill().to_numpy(dtype=float)
        sp = futures_spec(root)
        stress = sp.tick * bpp + FEE_USD_SIDE * bpp / sp.point_usd
        inst[root] = Instrument(
            ret=r["long_ret_bp"].astype(float).to_numpy(dtype=float),
            marked=marked,
            roll=r["roll_out"].fillna(value=False).astype(bool).to_numpy(),
            cost=np.full(len(idx), desk[root].order_cost_bp(desk_cost.DECISION_K)),
            stress=np.asarray(stress, dtype=float),
        )
        symbols[root] = [None if pd.isna(s) else str(s) for s in r["symbol"]]
    return Market(days=days, mark_ns=mark_ns, inst=inst, symbols=symbols)


def stir_instrument(strip: pd.DataFrame, days: Sequence[date], key: str, root: str) -> Instrument:
    """One STIR contract on the master calendar: rate-bp P&L of a long unit, tick-v1 costs."""
    rows = strip.loc[strip["contract_key"].eq(key) & strip["rate_pct"].notna()]
    rows = rows.drop_duplicates("trade_date").set_index("trade_date")
    rate = rows["rate_pct"].reindex(pd.Index(days)).astype(float).to_numpy(dtype=float)
    tick_bp = (rows["tick_px"].reindex(pd.Index(days)).astype(float) * 100.0).ffill().bfill()
    marked = np.isfinite(rate)
    ret = np.full(len(days), np.nan)
    last = np.nan
    for i in range(len(days)):
        if marked[i]:
            ret[i] = -(rate[i] - last) * 100.0 if np.isfinite(last) else np.nan
            last = rate[i]
    tb = tick_bp.to_numpy(dtype=float)
    return Instrument(
        ret=ret,
        marked=marked,
        roll=np.zeros(len(days), dtype=bool),
        cost=np.array([stir_outright_order_cost_bp(root, float(t)) for t in tb]),
        stress=np.array(
            [stir_outright_order_cost_bp(root, float(t), tick_multiple=2.0) for t in tb]
        ),
    )


# ------------------------------------------------------------------ trades and simulation


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One trade: signed units per instrument, entry and exit session indices."""

    legs: tuple[tuple[str, float], ...]
    entry: int
    exit: int
    label: str = ""

    @property
    def direction(self) -> int:
        """Sign of the first leg."""
        return 1 if self.legs[0][1] > 0 else -1


@dataclass(frozen=True, slots=True, kw_only=True)
class Booked:
    """A simulated trade: totals and its daily contributions (session index -> bp)."""

    trade: Trade
    gross: float
    cost: float
    stress: float
    rt: float
    gaps: int
    daily_gross: dict[int, float]
    daily_cost: dict[int, float]
    daily_stress: dict[int, float]


def tradable(m: Market, legs: Sequence[tuple[str, float]], i0: int, i1: int) -> bool:
    """All legs marked at entry and exit, inside the calendar, entry before exit."""
    if not 0 <= i0 < i1 < m.n:
        return False
    return all(m.get(k).marked[i0] and m.get(k).marked[i1] for k, _ in legs)


def book(m: Market, t: Trade) -> Booked:
    """P&L and costs of one trade (rulings R2-R3)."""
    dg: dict[int, float] = {}
    dc: dict[int, float] = {}
    ds: dict[int, float] = {}
    gaps = 0
    rt = 0.0
    for key, u in t.legs:
        ins = m.get(key)
        a = abs(u)
        rt += 2 * a * ins.cost[t.entry]
        for s in range(t.entry + 1, t.exit + 1):
            r = ins.ret[s]
            if ins.marked[s] and not np.isfinite(r):
                gaps += 1
            if np.isfinite(r):
                dg[s] = dg.get(s, 0.0) + u * float(r)
        orders = [(t.entry, a), (t.exit, a)]
        orders += [(s, 2 * a) for s in range(t.entry + 1, t.exit) if ins.roll[s]]
        for s, q in orders:
            dc[s] = dc.get(s, 0.0) + q * float(ins.cost[s])
            ds[s] = ds.get(s, 0.0) + q * float(ins.stress[s])
    return Booked(
        trade=t,
        gross=sum(dg.values()),
        cost=sum(dc.values()),
        stress=sum(ds.values()),
        rt=rt,
        gaps=gaps,
        daily_gross=dg,
        daily_cost=dc,
        daily_stress=ds,
    )


# ------------------------------------------------------------------ statistics


def nw_se(x: FloatArray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    n = len(x)
    e = x - x.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(max(s, 0.0) / n)


def floored_t(x: FloatArray) -> dict[str, float]:
    """iid, NW-10 and NW-21 t and the floored t (largest standard error)."""
    x = np.asarray(x, dtype=float)
    if len(x) < 10 or not np.any(x):
        return {"t_iid": math.nan, "t_nw10": math.nan, "t_nw21": math.nan, "t_floored": math.nan}
    m = float(x.mean())
    se = {
        "t_iid": float(x.std(ddof=1)) / math.sqrt(len(x)),
        "t_nw10": nw_se(x, 10),
        "t_nw21": nw_se(x, 21),
    }
    out = {k: m / v if v > 0 else math.nan for k, v in se.items()}
    floor = max(se.values())
    out["t_floored"] = m / floor if floor > 0 else math.nan
    return out


def holm(pvals: Mapping[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values (NaN p stays NaN and is not counted)."""
    finite = sorted((p, k) for k, p in pvals.items() if math.isfinite(p))
    m = len(finite)
    out = dict.fromkeys(pvals, math.nan)
    running = 0.0
    for i, (p, k) in enumerate(finite):
        running = max(running, min(1.0, (m - i) * p))
        out[k] = running
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class WindowResult:
    """Trades and daily series of one arm in one window."""

    window: Window
    booked: list[Booked]
    days: list[date]
    gross: FloatArray
    net: FloatArray
    stress_net: FloatArray
    straddling: int
    master: tuple[date, ...]

    def entry_day(self, b: Booked) -> date:
        """Entry session date of a booked trade."""
        return self.master[b.trade.entry]


def window_result(m: Market, booked: Sequence[Booked], w: Window) -> WindowResult:
    """Assign trades to the window by entry session; drop those exiting after it (R4)."""
    idx = [i for i, d in enumerate(m.days) if w.start <= d <= w.end]
    if not idx:
        msg = f"no sessions in {w.name}"
        raise ValueError(msg)
    lo, hi = idx[0], idx[-1]
    inside = [b for b in booked if lo <= b.trade.entry <= hi]
    keep = [b for b in inside if b.trade.exit <= hi]
    g = np.zeros(hi - lo + 1)
    c = np.zeros(hi - lo + 1)
    s = np.zeros(hi - lo + 1)
    for b in keep:
        for i, v in b.daily_gross.items():
            g[i - lo] += v
        for i, v in b.daily_cost.items():
            c[i - lo] += v
        for i, v in b.daily_stress.items():
            s[i - lo] += v
    return WindowResult(
        window=w,
        booked=keep,
        days=list(m.days[lo : hi + 1]),
        gross=g,
        net=g - c,
        stress_net=g - s,
        straddling=len(inside) - len(keep),
        master=m.days,
    )


def _r(x: float, k: int = 4) -> float | None:
    return round(float(x), k) if math.isfinite(x) else None


def _mean(xs: Sequence[float]) -> float:
    return float(np.mean(xs)) if len(xs) else math.nan


def window_stats(wr: WindowResult) -> dict[str, Any]:
    """Aggregates of one arm in one window (no price level, no cost parameter)."""
    b = wr.booked
    gross = [x.gross for x in b]
    net = [x.gross - x.cost for x in b]
    stress = [x.gross - x.stress for x in b]
    rt = [x.rt for x in b]
    ts = floored_t(wr.net)
    st = floored_t(wr.stress_net)
    day_year = np.array([d.year for d in wr.days])
    by_year = {
        str(y): {
            "trades": sum(1 for x in b if wr.entry_day(x).year == y),
            "net_bp": _r(float(wr.net[day_year == y].sum()), 3),
        }
        for y in sorted(set(day_year.tolist()))
    }
    subs: dict[str, Any] = {}
    for name, a, z in wr.window.subperiods:
        k = np.array([a <= d <= z for d in wr.days])
        nk = [x.gross - x.cost for x in b if a <= wr.entry_day(x) <= z]
        mean_daily = float(wr.net[k].mean()) if k.any() else math.nan
        subs[name] = {
            "trades": len(nk),
            "net_bp_per_trade": _r(_mean(nk)),
            "mean_daily_net_bp": _r(mean_daily, 5),
            "positive": bool(len(nk) > 0 and mean_daily > 0),
        }
    sides = {}
    for name, sgn in (("long_first_leg", 1), ("short_first_leg", -1)):
        sel = [x for x in b if x.trade.direction == sgn]
        sides[name] = {
            "trades": len(sel),
            "gross_bp_per_trade": _r(_mean([x.gross for x in sel])),
            "net_bp_per_trade": _r(_mean([x.gross - x.cost for x in sel])),
        }
    best5 = np.sort(wr.net)[:-5] if len(wr.net) > 5 else np.array([])
    return {
        "sessions": len(wr.days),
        "active_sessions": int((wr.gross != 0).sum()),
        "trades": len(b),
        "straddling_dropped": wr.straddling,
        "roll_gap_sessions": int(sum(x.gaps for x in b)),
        "gross_bp_per_trade": _r(_mean(gross)),
        "net_bp_per_trade": _r(_mean(net)),
        "sd_net_bp_per_trade": _r(float(np.std(net, ddof=1)) if len(net) > 1 else math.nan),
        "cost_bp_per_trade": _r(_mean([x.cost for x in b])),
        "gross_over_round_trip": _r(_mean(gross) / _mean(rt) if b and _mean(rt) > 0 else math.nan),
        "hit_rate": _r(_mean([float(v > 0) for v in net])),
        "mean_daily_net_bp": _r(float(wr.net.mean()), 5),
        "sharpe_daily_net": _r(
            float(wr.net.mean() / wr.net.std(ddof=1) * math.sqrt(252)) if wr.net.std() > 0 else 0.0
        ),
        **{k: _r(v) for k, v in ts.items()},
        "stress_net_bp_per_trade": _r(_mean(stress)),
        "stress_t_floored": _r(st["t_floored"]),
        "mean_daily_net_ex_best5": _r(float(best5.mean()) if len(best5) else math.nan, 5),
        "subperiods": subs,
        "sides": sides,
        "by_year": by_year,
    }


def l0_gate(dev: dict[str, Any], val_years: float, dev_years: float) -> dict[str, Any]:
    """PROCESS section 1 / batch 31 L0 gate on development statistics (ruling R5)."""
    n = dev["trades"]
    subs = dev["subperiods"]
    n_pos = sum(1 for v in subs.values() if v["positive"])
    mean_net = dev["net_bp_per_trade"]
    sd = dev["sd_net_bp_per_trade"]
    n_eff = n / dev_years * val_years if n else 0.0
    mde = 2.0 * sd / math.sqrt(n_eff) if sd is not None and n_eff > 0 else math.nan
    t = dev["t_floored"]
    ratio = dev["gross_over_round_trip"]
    gates = {
        "floored_t_ge_2": bool(t is not None and t >= T_GATE),
        "subperiods_2_of_3_positive": n_pos >= 2,
        "gross_ge_3x_round_trip": bool(ratio is not None and ratio >= GROSS_MULTIPLE),
        "validation_mde_le_dev_net": bool(
            mean_net is not None and math.isfinite(mde) and mde <= mean_net
        ),
        "dev_trades_ge_100": n >= MIN_DEV_TRADES,
    }
    return {
        "gates": gates,
        "passed": all(gates.values()),
        "subperiods_positive": n_pos,
        "validation_mde_bp_per_trade": _r(mde),
    }


def _corr(a: pd.Series, b: pd.Series, min_obs: int = 250) -> float:
    j = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner").dropna()
    if len(j) < min_obs or j["a"].std() == 0 or j["b"].std() == 0:
        return math.nan
    return float(j["a"].corr(j["b"]))


def _eom1_reference() -> tuple[pd.Series, pd.Series]:
    mtm = pd.concat([eom1_mtm("development"), eom1_mtm("validation")])
    booked = pd.concat([eom1_booked("development"), eom1_booked("validation")])
    guard("eom1_reference", list(mtm.index) + list(booked.index))
    return mtm, booked


def admission(dev: WindowResult, val: WindowResult, eom: tuple[pd.Series, pd.Series]) -> dict:
    """Batch-16 book admission on development and validation daily net (ruling R5)."""
    dn = pd.Series(dev.net, index=pd.Index(dev.days))
    vn = pd.Series(val.net, index=pd.Index(val.days))
    dev_share, _ = ledger.year_share(dn)
    val_share, _ = ledger.year_share(vn)
    pooled = pd.concat([dn, vn])
    booked = pd.Series(0.0, index=pooled.index)
    for b in [*dev.booked, *val.booked]:
        day = dev.master[b.trade.exit]
        booked.loc[day] += b.gross - b.cost
    c_mtm = _corr(pooled, eom[0])
    c_book = _corr(booked, eom[1]) if len(eom[1]) else math.nan
    finite = [c for c in (c_mtm, c_book) if math.isfinite(c)]
    corr = max(finite) if finite else math.nan
    dev_t = ledger.nw_t(dn.to_numpy(dtype=float))

    def ex5(x: pd.Series) -> float:
        v = np.sort(x.to_numpy(dtype=float))[:-5]
        return float(v.mean()) if len(v) else math.nan

    checks = {
        "dev_mean_net_gt_0": (float(dn.mean()), float(dn.mean()) > 0),
        "val_mean_net_gt_0": (float(vn.mean()), float(vn.mean()) > 0),
        "dev_nw_t_ge_1": (dev_t, bool(dev_t >= 1.0)),
        "dev_mean_ex_best5_gt_0": (ex5(dn), ex5(dn) > 0),
        "val_mean_ex_best5_gt_0": (ex5(vn), ex5(vn) > 0),
        "dev_year_share_le_40pct": (dev_share, bool(dev_share <= 0.40)),
        "val_year_share_le_60pct": (val_share, bool(val_share <= 0.60)),
        "corr_eom1_lt_0.3": (corr, bool(corr < CORR_MAX)),
    }
    return {
        "checks": {k: {"value": _r(v, 5), "passed": ok} for k, (v, ok) in checks.items()},
        "corr_eom1_mtm": _r(c_mtm),
        "corr_eom1_booked": _r(c_book),
        "book_candidate": all(ok for _, ok in checks.values()),
    }


# ------------------------------------------------------------------ OPCOVER-1


def delivery_month_start(symbol: str, session: date) -> date:
    """First day of the delivery month of a contract symbol like ``ZNU0`` seen on ``session``."""
    code, digit = symbol[-2], int(symbol[-1])
    month = MONTH_CODES.index(code) + 1
    year = session.year - session.year % 10 + digit
    if year < session.year - 1:
        year += 10
    return date(year, month, 1)


def overlap(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Length of the intersection of two intervals (0 if disjoint)."""
    return max(0.0, min(a[1], b[1]) - max(a[0], b[0]))


def gap(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Distance between two intervals (0 if they touch or overlap)."""
    return max(0.0, max(a[0], b[0]) - min(a[1], b[1]))


def roots_on(day: date) -> tuple[str, ...]:
    """Roots tradable on ``day`` in maturity order (TN from 2016-01-11)."""
    return tuple(r for r in TREASURY if r != "TN" or day >= TN_START)


def target_and_pair(rng: tuple[float, float], roots: Sequence[str]) -> tuple[str, str]:
    """Target root (largest overlap, ruling O2) and pair root (ruling O3) of a range in years."""
    win = {r: DELIVERABLE_YEARS[r] for r in roots}
    ov = {r: overlap(rng, w) for r, w in win.items()}
    best = max(ov.values())
    if best > 0:
        cands = [r for r in roots if ov[r] == best]
        target = min(cands, key=lambda r: (win[r][1] - win[r][0], roots.index(r)))
    else:
        target = min(roots, key=lambda r: (gap(rng, win[r]), roots.index(r)))
    i = roots.index(target)
    nbrs = [roots[j] for j in (i - 1, i + 1) if 0 <= j < len(roots)]
    least = min(ov[r] for r in nbrs)
    tied = [r for r in nbrs if ov[r] == least]
    if len(tied) == 1:
        return target, tied[0]
    tw = win[target]
    above = (rng[0] + rng[1]) / 2 >= (tw[0] + tw[1]) / 2
    return target, tied[0] if above else tied[-1]


@dataclass(frozen=True, slots=True, kw_only=True)
class OpEvent:
    """Operations of one day with one target root (ruling O4)."""

    day: date
    target: str
    pair: str
    c: float
    close: time
    n_ops: int


def range_years(m: Market, root: str, day: date, start: date, end: date) -> tuple[float, float]:
    """The announced maturity range in years from the root's front delivery month (O2)."""
    i = int(np.searchsorted(np.array(m.days), day, side="right")) - 1
    while i >= 0 and m.symbols[root][i] is None:
        i -= 1
    if i < 0:
        msg = f"no {root} mark on or before {day}"
        raise ValueError(msg)
    sym = m.symbols[root][i]
    if sym is None:
        msg = f"no {root} symbol"
        raise ValueError(msg)
    d0 = delivery_month_start(sym, m.days[i])
    return ((start - d0).days / 365.25, (end - d0).days / 365.25)


def op_events(m: Market, ops: pd.DataFrame, op_type: str) -> list[OpEvent]:
    """Day x target events of one operation type."""
    rows = ops.loc[ops["operationType"].eq(op_type)]
    tagged = []
    for r in rows.itertuples(index=False):
        roots = roots_on(r.day)
        rng = range_years(m, "ZN", r.day, r.start, r.end)
        target, _ = target_and_pair(rng, roots)
        tagged.append((r.day, target, r))
    out: list[OpEvent] = []
    groups: dict[tuple[date, str], list[Any]] = {}
    for day, target, r in tagged:
        groups.setdefault((day, target), []).append(r)
    for (day, target), rs in sorted(groups.items()):
        sub = sum(x.submitted for x in rs)
        acc = sum(x.accepted for x in rs)
        rng = range_years(m, "ZN", day, min(x.start for x in rs), max(x.end for x in rs))
        _, pair = target_and_pair(rng, roots_on(day))
        out.append(
            OpEvent(
                day=day,
                target=target,
                pair=pair,
                c=math.log(sub / acc),
                close=max(x.close for x in rs),
                n_ops=len(rs),
            )
        )
    return out


def op_zscores(events: Sequence[OpEvent]) -> list[float]:
    """Z of each event against the previous <= 20 events of its target (earlier dates only)."""
    out: list[float] = []
    for e in events:
        hist = [x.c for x in events if x.target == e.target and x.day < e.day][-OP_LOOKBACK:]
        if len(hist) < OP_MIN_HISTORY:
            out.append(math.nan)
            continue
        sd = float(np.std(hist, ddof=1))
        out.append((e.c - float(np.mean(hist))) / sd if sd > 0 else math.nan)
    return out


def op_entry(m: Market, e: OpEvent) -> int | None:
    """Entry session index (ruling O6): the operation day if close + 60 min <= 15:00, else D+1."""
    d = m.pos(e.day)
    if d is None:
        return None
    ready = datetime.combine(e.day, e.close) + ENTRY_LAG
    return d if ready.time() <= MARK_TIME and ready.date() == e.day else d + 1


def opcover_trades(
    m: Market,
    events: Sequence[OpEvent],
    z: Sequence[float],
    *,
    hold: int = 2,
    weight: str = "threshold",
    sign: int = 1,
) -> tuple[list[Trade], dict[str, int]]:
    """Trades of one OPCOVER arm and the reasons events were not traded."""
    skipped = {"no_z": 0, "inside_band": 0, "not_session": 0, "unmarked": 0, "stacked": 0}
    open_until: dict[frozenset[str], int] = {}
    trades: list[Trade] = []
    order = sorted(range(len(events)), key=lambda k: (events[k].day, events[k].close))
    for k in order:
        e, zk = events[k], z[k]
        if not math.isfinite(zk):
            skipped["no_z"] += 1
            continue
        if weight == "threshold":
            if zk >= OP_Z:
                w = 1.0
            elif zk <= -OP_Z:
                w = -1.0
            else:
                skipped["inside_band"] += 1
                continue
        else:
            w = float(np.clip(zk / 2.0, -1.0, 1.0))
            if w == 0:
                skipped["inside_band"] += 1
                continue
        w *= sign
        i0 = op_entry(m, e)
        d = m.pos(e.day)
        if i0 is None or d is None:
            skipped["not_session"] += 1
            continue
        i1 = d + hold
        legs = ((e.target, -w), (e.pair, w))
        if not tradable(m, legs, i0, i1):
            skipped["unmarked"] += 1
            continue
        key = frozenset((e.target, e.pair))
        if open_until.get(key, -1) > i0:
            skipped["stacked"] += 1
            continue
        open_until[key] = i1
        trades.append(Trade(legs=legs, entry=i0, exit=i1, label=e.day.isoformat()))
    return trades, skipped


# ------------------------------------------------------------------ RESDRAIN-1


def business_day_after(day: date, holidays: frozenset[date]) -> date:
    """Next weekday after ``day`` that is not a US federal holiday."""
    d = day + timedelta(days=1)
    while d.weekday() >= 5 or d in holidays:
        d += timedelta(days=1)
    return d


def us_holidays() -> frozenset[date]:
    """US federal holidays 2005-2025 (calendar arithmetic only, no data)."""
    cal = USFederalHolidayCalendar().holidays(start="2005-01-01", end="2025-12-31")
    return frozenset(cal.date)


def last_on_or_before(s: pd.Series, day: date, max_days: int | None = None) -> float:
    """Last value of a date-indexed series on or before ``day`` (NaN if none within max_days)."""
    idx = np.array(s.index)
    i = int(np.searchsorted(idx, day, side="right")) - 1
    if i < 0:
        return math.nan
    if max_days is not None and (day - idx[i]).days > max_days:
        return math.nan
    return float(s.iloc[i])


def drain_signal(tga: pd.Series, rrp: pd.Series, holidays: frozenset[date]) -> pd.DataFrame:
    """Weekly D, z and the DTS decision time (rulings D1-D4), one row per Wednesday."""
    weds = pd.date_range("2012-01-04", "2024-12-25", freq="W-WED").date
    x = []
    for w in weds:
        t = last_on_or_before(tga, w, 7)
        r = last_on_or_before(rrp, w, 7) if w >= RRP_REGULAR_FROM else math.nan
        x.append(t + r)
    xs = np.array(x)
    d = np.full(len(xs), np.nan)
    d[DRAIN_WEEKS:] = xs[DRAIN_WEEKS:] - xs[:-DRAIN_WEEKS]
    z = np.full(len(xs), np.nan)
    for i in range(len(xs)):
        prev = d[max(0, i - DRAIN_LOOKBACK) : i]
        prev = prev[np.isfinite(prev)]
        if np.isfinite(d[i]) and len(prev) >= DRAIN_MIN:
            sd = float(prev.std(ddof=1))
            z[i] = (d[i] - prev.mean()) / sd if sd > 0 else math.nan
    decision = [
        pd.Timestamp(datetime.combine(business_day_after(w, holidays), DTS_TIME), tz=NY)
        for w in weds
    ]
    return pd.DataFrame({"wed": weds, "d_bn": d, "z": z, "decision": decision})


def quarter_clock_week(wed: date) -> bool:
    """True when the 7 days ending on ``wed`` hold the 15th of Mar/Jun/Sep/Dec or a quarter end."""
    for k in range(7):
        d = wed - timedelta(days=k)
        if d.month in {3, 6, 9, 12} and (d.day == 15 or (d + timedelta(days=1)).day == 1):
            return True
    return False


def zq_key(day: date) -> str:
    """ZQ contract key of the calendar month after ``day``'s month."""
    y, mo = (day.year, day.month + 1) if day.month < 12 else (day.year + 1, 1)
    return f"ZQ|{y:04d}-{mo:02d}"


def sr3_front_keys(strip: pd.DataFrame) -> dict[date, str]:
    """SR3 quarterly with forward_position 1 per trade date."""
    q = strip.loc[strip["family"].eq("quarterly") & strip["forward_position"].eq(1)]
    return {
        pd.Timestamp(str(d)).date(): str(k)
        for d, k in zip(q["trade_date"], q["contract_key"], strict=True)
    }


def drain_trades(
    m: Market,
    sig: pd.DataFrame,
    contract: Callable[[date], str | None],
    keep: Callable[[pd.Series], bool] = lambda _r: True,
) -> tuple[list[Trade], dict[str, int]]:
    """Trades of one RESDRAIN arm (rulings D4-D6)."""
    skipped = {"no_z": 0, "inside_band": 0, "filtered": 0, "no_contract": 0, "stacked": 0}
    skipped["unmarked"] = 0
    trades: list[Trade] = []
    busy_until = -1
    for _, r in sig.iterrows():
        z = r["z"]
        if not math.isfinite(z):
            skipped["no_z"] += 1
            continue
        if abs(z) < DRAIN_Z:
            skipped["inside_band"] += 1
            continue
        if not keep(r):
            skipped["filtered"] += 1
            continue
        i0 = m.first_after(r["decision"])
        if i0 >= m.n:
            continue
        key = contract(m.days[i0])
        if key is None:
            skipped["no_contract"] += 1
            continue
        if i0 < busy_until:
            skipped["stacked"] += 1
            continue
        i1 = i0 + DRAIN_HOLD
        legs = ((key, -1.0 if z >= DRAIN_Z else 1.0),)
        try:
            ok = tradable(m, legs, i0, i1)
        except KeyError:
            ok = False
        if not ok:
            skipped["unmarked"] += 1
            continue
        busy_until = i1
        trades.append(Trade(legs=legs, entry=i0, exit=i1, label=str(r["wed"])))
    return trades, skipped


def scarce_repo_filter(ofr: pd.DataFrame, floor: pd.Series) -> Callable[[pd.Series], bool]:
    """S2 filter: latest OFR tri-party O/N rate known at the decision >= floor + 5 bp (D6)."""
    o = ofr.sort_values("available_at")

    def keep(r: pd.Series) -> bool:
        known = o.loc[o["available_at"] <= r["decision"]]
        if known.empty:
            return False
        last = known.loc[known["day"].eq(known["day"].max())].iloc[-1]
        fl = floor.get(last["day"])
        return bool(fl is not None and last["rate_pct"] - float(fl) >= SCARCE_REPO_PCT - 1e-12)

    return keep


# ------------------------------------------------------------------ DLEV-1


def dealer_series(
    d: pd.DataFrame, pre: Sequence[str], post: str, *, carry_weeks: int = 0
) -> pd.DataFrame:
    """Weekly level (USD mn), break segment and available_at of a spliced FR 2004 series (L1).

    Suppressed values (flag ``*``, value missing) stay missing unless ``carry_weeks`` > 0: then the
    last published level of the same break segment is carried forward up to that many weeks
    (diagnostic X1 only; causal, it uses earlier releases).
    """
    p = d.loc[d["keyid"].isin(list(pre)) & (d["asof"] <= PRE_LAST)]
    wide = p.pivot_table(index="asof", columns="keyid", values="value_usd_mn", aggfunc="first")
    pre_level = wide.reindex(columns=list(pre)).sum(axis=1, min_count=len(pre))
    pre_av = p.groupby("asof")["available_at"].max()
    a = pd.DataFrame({"level": pre_level, "segment": "SBP2013", "available_at": pre_av})
    q = d.loc[d["keyid"].eq(post) & (d["asof"] > PRE_LAST)].set_index("asof")
    b = pd.DataFrame(
        {
            "level": q["value_usd_mn"].astype(float),
            "segment": q["series_break"].astype(str),
            "available_at": q["available_at"],
        }
    )
    out = pd.concat([a, b]).sort_index()
    out.index = pd.Index(out.index, name="asof")
    if carry_weeks:
        out["level"] = out.groupby("segment")["level"].ffill(limit=carry_weeks)
    return out


def growth(level: pd.DataFrame, *, net_of: pd.DataFrame | None = None) -> pd.Series:
    """13-week growth within a break segment (L2, L5); NaN across breaks or gaps."""
    lag = timedelta(weeks=GROWTH_WEEKS)
    lv = level["level"]
    seg = level["segment"]
    out = {}
    for day in level.index:
        prev = day - lag
        if prev not in level.index or seg[prev] != seg[day]:
            out[day] = math.nan
            continue
        if net_of is None:
            a, b = lv[day], lv[prev]
            out[day] = math.log(a / b) if a > 0 and b > 0 else math.nan
        else:
            if prev not in net_of.index or day not in net_of.index:
                out[day] = math.nan
                continue
            nb = net_of["level"]
            if net_of["segment"][prev] != net_of["segment"][day]:
                out[day] = math.nan
                continue
            gross = lv[prev] + nb[prev]
            out[day] = (
                ((lv[day] - nb[day]) - (lv[prev] - nb[prev])) / gross if gross > 0 else math.nan
            )
    return pd.Series(out).sort_index()


def trailing_z(g: pd.Series, lookback: int, min_obs: int) -> pd.Series:
    """Z of each value against the previous ``lookback`` weekly values (>= ``min_obs`` finite)."""
    v = g.to_numpy(dtype=float)
    z = np.full(len(v), np.nan)
    for i in range(len(v)):
        prev = v[max(0, i - lookback) : i]
        prev = prev[np.isfinite(prev)]
        if np.isfinite(v[i]) and len(prev) >= min_obs:
            sd = float(prev.std(ddof=1))
            z[i] = (v[i] - prev.mean()) / sd if sd > 0 else math.nan
    return pd.Series(z, index=g.index)


def dlev_trades(
    m: Market, z: pd.Series, available: pd.Series, root: str
) -> tuple[list[Trade], dict[str, int]]:
    """Weekly tranches of -clip(z, -1, 1) / 4 units of ``root`` (rulings L3-L4)."""
    skipped = {"no_z": 0, "zero": 0, "unmarked": 0}
    trades: list[Trade] = []
    days = np.array(m.days)
    for asof, zv in z.items():
        if not math.isfinite(zv):
            skipped["no_z"] += 1
            continue
        u = -float(np.clip(zv, -1.0, 1.0)) / TRANCHES
        if u == 0:
            skipped["zero"] += 1
            continue
        i0 = m.first_after(pd.Timestamp(available[asof]))
        if i0 >= m.n:
            continue
        i1 = int(np.searchsorted(days, m.days[i0] + timedelta(days=TRANCHE_DAYS), side="left"))
        legs = ((root, u),)
        if not tradable(m, legs, i0, i1):
            skipped["unmarked"] += 1
            continue
        trades.append(Trade(legs=legs, entry=i0, exit=i1, label=str(asof)))
    return trades, skipped


# ------------------------------------------------------------------ CLOCKWF-1


def load_frozen() -> ModuleType:
    """Import the frozen CLOCKWF-1 machine after checking its hash."""
    digest = hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest()
    if digest != FROZEN_SHA256:
        msg = f"frozen machine changed: sha256 {digest}"
        raise RuntimeError(msg)
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b46l", FROZEN_PATH)
    if spec is None or spec.loader is None:
        msg = f"cannot load {FROZEN_PATH.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def clockwf1_book() -> tuple[pd.Series, dict[str, Any]]:
    """CLOCKWF-1 full book daily net 2019-2024 (frozen machine, primary training lag)."""
    f = load_frozen()
    years = list(range(2019, 2025))
    inp = f.load_inputs(f.make_config(tuple(years), post_pass=False))
    wf = f.run_machine(
        inp.clocks,
        inp.bases,
        inp.cal,
        slots=inp.slots,
        years=years,
        lag=f.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    k = np.isin(inp.cal.year, years)
    s = pd.Series(wf.net["full"][k], index=pd.Index(np.array(inp.cal.days)[k]))
    for name, v in f.LOADED.items():
        guard(f"clockwf1:{name}", [v])
    return s, {"sharpe_2019_2024": _r(f.sharpe(s.to_numpy(dtype=float))), "sessions": len(s)}


# ------------------------------------------------------------------ arms, outputs


@dataclass(frozen=True, slots=True, kw_only=True)
class Arm:
    """One evaluated variant of a card."""

    card: str
    arm: str
    trades: list[Trade]
    skipped: dict[str, int]
    windows: tuple[Window, ...]
    cost_id: str
    note: str


def evaluate(m: Market, arm: Arm, eom: tuple[pd.Series, pd.Series]) -> dict[str, Any]:
    """Window statistics, L0, admission and recent gate of one arm."""
    booked = [book(m, t) for t in arm.trades]
    wrs = {w.name: window_result(m, booked, w) for w in arm.windows}
    stats = {k: window_stats(v) for k, v in wrs.items()}
    dev_w, val_w = arm.windows[0], arm.windows[1]
    gate = l0_gate(stats["development"], val_w.years, dev_w.years)
    adm = admission(wrs["development"], wrs["validation"], eom)
    rec = stats["recent"]
    power = arm.card != "OPCOVER-1" and rec["trades"] >= RECENT_MIN_TRADES
    rec_net = rec["net_bp_per_trade"]
    recent_ok = bool(rec_net is not None and rec_net > 0) if power else None
    t = stats["development"]["t_floored"]
    p = 1.0 - NormalDist().cdf(t) if t is not None else math.nan
    return {
        "card": arm.card,
        "arm": arm.arm,
        "candidate_id": f"{arm.card}/{arm.arm}/{VARIANT}",
        "cost_id": arm.cost_id,
        "note": arm.note,
        "events_not_traded": arm.skipped,
        "windows": {w.name: [w.start.isoformat(), w.end.isoformat()] for w in arm.windows},
        "samples": stats,
        "l0": gate,
        "admission": adm,
        "recent_has_power": power,
        "recent_net_gt_0": recent_ok,
        "p_one_sided_dev": _r(p, 6),
        "_wrs": wrs,
    }


def trial_rows(res: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """``trials.jsonl`` rows: finite values only, status ok."""
    rows: list[dict[str, Any]] = []
    metrics = (
        ("trades", "count"),
        ("gross_bp_per_trade", "bp"),
        ("net_bp_per_trade", "bp"),
        ("cost_bp_per_trade", "bp"),
        ("gross_over_round_trip", "ratio"),
        ("mean_daily_net_bp", "bp"),
        ("t_floored", "t"),
        ("t_nw10", "t"),
        ("sharpe_daily_net", "ratio"),
        ("stress_net_bp_per_trade", "bp"),
    )
    for arm in res["arms"]:
        for sample, st in arm["samples"].items():
            for metric, unit in metrics:
                v = st.get(metric)
                if v is None or not math.isfinite(float(v)):
                    continue
                rows.append(
                    {
                        "candidate_id": arm["candidate_id"],
                        "run_id": RUN_ID,
                        "sample": sample,
                        "metric": metric,
                        "value": float(v),
                        "unit": unit,
                        "n_obs": int(st["trades"]),
                        "cost_id": arm["cost_id"],
                        "code": code,
                        "status": "ok",
                        "note": NOTE,
                    }
                )
        extra = (
            ("development", "holm_p", arm.get("holm_p"), "p"),
            ("validation", "corr_clockwf1_daily", arm.get("corr_clockwf1"), "ratio"),
        )
        for sample, metric, v, unit in extra:
            if v is None or not math.isfinite(float(v)):
                continue
            rows.append(
                {
                    "candidate_id": arm["candidate_id"],
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": float(v),
                    "unit": unit,
                    "n_obs": int(arm["samples"][sample]["trades"]),
                    "cost_id": arm["cost_id"],
                    "code": code,
                    "status": "ok",
                    "note": NOTE,
                }
            )
    return rows


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def build_arms(m: Market) -> tuple[list[Arm], dict[str, Any]]:
    """Every arm of the three cards and data audits."""
    audit: dict[str, Any] = {}
    # OPCOVER-1
    ops = read_ops()
    buys = op_events(m, ops, "Outright Coupon Purchase")
    sales = op_events(m, ops, "Outright Coupon Sale")
    zb, zs = op_zscores(buys), op_zscores(sales)
    audit["opcover"] = {
        "purchase_events": len(buys),
        "purchase_operations": sum(e.n_ops for e in buys),
        "sale_events": len(sales),
        "purchase_events_by_target": _count(e.target for e in buys),
        "purchase_events_by_pair": _count(f"{e.target}/{e.pair}" for e in buys),
        "purchase_events_with_z": sum(1 for v in zb if math.isfinite(v)),
        "purchase_z_ge_0.67": sum(1 for v in zb if math.isfinite(v) and v >= OP_Z),
        "purchase_z_le_-0.67": sum(1 for v in zb if math.isfinite(v) and v <= -OP_Z),
        "entry_next_session": sum(1 for e in buys if op_entry(m, e) != m.pos(e.day)),
        "events_by_year": _count(str(e.day.year) for e in buys),
    }
    arms: list[Arm] = []
    for name, evs, zz, kw, note in (
        ("H1", buys, zb, {}, "z >= 0.67 short target / long pair to D+2"),
        ("S1", buys, zb, {"hold": 5}, "hold to D+5"),
        ("S2", buys, zb, {"weight": "continuous"}, "weight clip(z/2, -1, 1)"),
        ("S3", sales, zs, {"sign": -1}, "coupon sales, sign reversed"),
    ):
        tr, sk = opcover_trades(m, evs, zz, **kw)
        arms.append(
            Arm(
                card="OPCOVER-1",
                arm=name,
                trades=tr,
                skipped=sk,
                windows=STD_WINDOWS,
                cost_id="desk-v1",
                note=note,
            )
        )
    # RESDRAIN-1
    hol = us_holidays()
    sig = drain_signal(read_tga(), read_rrp(), hol)
    zq = read_strip("ZQ", date(2013, 1, 1))
    sr3 = read_strip("SR3", date(2018, 1, 1))
    m.builders["ZQ"] = lambda key: stir_instrument(zq, m.days, key, "ZQ")
    m.builders["SR3"] = lambda key: stir_instrument(sr3, m.days, key, "SR3")
    zq_keys = set(zq["contract_key"].astype(str))
    sr3_front = sr3_front_keys(sr3)

    def zq_contract(day: date) -> str | None:
        k = zq_key(day)
        return k if k in zq_keys else None

    in_dev = sig["wed"].between(date(2014, 1, 1), date(2020, 12, 31))
    audit["resdrain"] = {
        "weeks_with_z_2014_2020": int((in_dev & sig["z"].notna()).sum()),
        "z_ge_1_2014_2020": int((in_dev & (sig["z"] >= 1)).sum()),
        "z_le_-1_2014_2020": int((in_dev & (sig["z"] <= -1)).sum()),
        "first_z_week": str(sig.loc[sig["z"].notna(), "wed"].min()),
        "z_ge_1_by_year": _count(str(w.year) for w in sig.loc[sig["z"] >= 1, "wed"]),
    }
    ofr = read_ofr_overnight()
    floor = read_target_floor()
    for name, contract, keep, note, cost in (
        ("H1", zq_contract, None, "z >= 1 short ZQ m+1 for 10 sessions", "tick-v1"),
        ("S1", sr3_front.get, None, "SR3 front quarterly instead of ZQ", "tick-v1"),
        ("S2", zq_contract, scarce_repo_filter(ofr, floor), "only scarce repo", "tick-v1"),
        (
            "S3",
            zq_contract,
            lambda r: not quarter_clock_week(r["wed"]),
            "no clock weeks",
            "tick-v1",
        ),
    ):
        tr, sk = drain_trades(m, sig, contract, keep) if keep else drain_trades(m, sig, contract)
        arms.append(
            Arm(
                card="RESDRAIN-1",
                arm=name,
                trades=tr,
                skipped=sk,
                windows=DRAIN_WINDOWS,
                cost_id=cost,
                note=note,
            )
        )
    # DLEV-1
    keys = [*LENT_PRE, LENT_POST, *BORROWED_PRE, BORROWED_POST]
    dl = read_dealer(keys)
    lent = dealer_series(dl, LENT_PRE, LENT_POST)
    borrowed = dealer_series(dl, BORROWED_PRE, BORROWED_POST)
    g_lent = growth(lent)
    g_borr = growth(borrowed)
    g_net = growth(lent, net_of=borrowed)
    z_lent = trailing_z(g_lent, DLEV_LOOKBACK, DLEV_MIN)
    audit["dlev"] = {
        "weeks": len(lent),
        "weeks_with_g": int(g_lent.notna().sum()),
        "weeks_with_z_dev": int(
            z_lent.loc[[date(2010, 6, 1) <= d <= date(2018, 12, 31) for d in z_lent.index]]
            .notna()
            .sum()
        ),
        "segments": _count(lent["segment"]),
        "missing_levels": int(lent["level"].isna().sum()),
    }
    lent_c = dealer_series(dl, LENT_PRE, LENT_POST, carry_weeks=CARRY_WEEKS)
    z_carry = trailing_z(growth(lent_c), DLEV_LOOKBACK, DLEV_MIN)
    audit["dlev"]["suppressed_share_post_2013"] = _r(
        float(lent.loc[[d > PRE_LAST for d in lent.index], "level"].isna().mean())
    )
    for name, z, av, root, note in (
        ("H1", z_lent, lent["available_at"], "ZN", "securities lent growth, ZN"),
        ("X1", z_carry, lent["available_at"], "ZN", "diagnostic: suppressed weeks carried <= 4"),
        (
            "S1",
            trailing_z(g_borr, DLEV_LOOKBACK, DLEV_MIN),
            borrowed["available_at"],
            "ZN",
            "borrowed",
        ),
        ("S2", trailing_z(g_net, DLEV_LOOKBACK, DLEV_MIN), lent["available_at"], "ZN", "net"),
        ("S3", z_lent, lent["available_at"], "ZB", "ZB instead of ZN"),
    ):
        tr, sk = dlev_trades(m, z, av, root)
        arms.append(
            Arm(
                card="DLEV-1",
                arm=name,
                trades=tr,
                skipped=sk,
                windows=STD_WINDOWS,
                cost_id="desk-v1",
                note=note,
            )
        )
    return arms, audit


def _count(xs: Iterable[Any]) -> dict[str, int]:
    out: dict[str, int] = {}
    for x in xs:
        out[str(x)] = out.get(str(x), 0) + 1
    return dict(sorted(out.items()))


def run(*, with_clockwf1: bool = True) -> dict[str, Any]:
    """Build the market, run every arm, write results.json and trials.jsonl."""
    m = build_market()
    arms, audit = build_arms(m)
    eom = _eom1_reference()
    results = [evaluate(m, a, eom) for a in arms]
    cwf: pd.Series | None = None
    cwf_info: dict[str, Any] = {}
    if with_clockwf1:
        cwf, cwf_info = clockwf1_book()
    for card in ("OPCOVER-1", "RESDRAIN-1", "DLEV-1"):
        sel = [r for r in results if r["card"] == card]
        fam = [r for r in sel if r["arm"] not in DIAGNOSTIC]
        adj = holm({r["arm"]: r["p_one_sided_dev"] or math.nan for r in fam})
        for r in sel:
            r["holm_p"] = _r(adj[r["arm"]], 6) if r["arm"] in adj else None
            r["holm_pass"] = bool(r["holm_p"] is not None and r["holm_p"] < ALPHA)
    for r in results:
        wrs = r.pop("_wrs")
        if cwf is None:
            r["corr_clockwf1"] = None
            continue
        s = pd.concat(
            [
                pd.Series(wrs["validation"].net, index=pd.Index(wrs["validation"].days)),
                pd.Series(wrs["recent"].net, index=pd.Index(wrs["recent"].days)),
            ]
        )
        s = s.loc[[date(2019, 1, 1) <= d <= LAST_DAY for d in s.index]]
        j = pd.concat([s.rename("a"), cwf.rename("b")], axis=1, join="inner")
        ok = j["a"].std() > 0
        r["corr_clockwf1"] = _r(float(j["a"].corr(j["b"])) if ok else math.nan)
        r["corr_clockwf1_sessions"] = len(j)
    if max(LOADED.values()) >= SEAL.isoformat():
        msg = "seal breached"
        raise SealError(msg)
    code = code_hash()
    for r in results:
        dev = r["samples"]["development"]
        h1 = r["arm"] == "H1"
        r["verdict"] = {
            "l0_pass": r["l0"]["passed"],
            "batch16_admission": r["admission"]["book_candidate"],
            "recent_net_gt_0": r["recent_net_gt_0"],
            "clockwf1_corr_lt_0.3": None
            if r["corr_clockwf1"] is None
            else bool(abs(r["corr_clockwf1"]) < CORR_MAX),
            "decides": h1,
            "dev_net_bp_per_trade": dev["net_bp_per_trade"],
        }
    res = {
        "batch": "b46",
        "screen": "L",
        "run_id": RUN_ID,
        "code_sha256": code,
        "rulings": list(RULINGS),
        "seal": {"latest_date_loaded": dict(sorted(LOADED.items())), "max": max(LOADED.values())},
        "calendar": {
            "sessions": m.n,
            "first": m.days[0].isoformat(),
            "last": m.days[-1].isoformat(),
        },
        "audit": audit,
        "clockwf1": cwf_info,
        "arms": results,
    }
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    rows = trial_rows(res, code)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(x) + "\n" for x in rows))
    return res


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--no-clockwf1`` skips the CLOCKWF-1 correlation (faster)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--no-clockwf1", action="store_true")
    args = ap.parse_args(argv)
    res = run(with_clockwf1=not args.no_clockwf1)
    for r in res["arms"]:
        line = {
            "id": r["candidate_id"],
            **{
                s: (
                    v["trades"],
                    v["gross_bp_per_trade"],
                    v["net_bp_per_trade"],
                    v["t_floored"],
                )
                for s, v in r["samples"].items()
            },
            "l0": r["l0"]["passed"],
            "adm": r["admission"]["book_candidate"],
            "holm": r["holm_p"],
            "cwf": r["corr_clockwf1"],
        }
        print(json.dumps(line, default=str))
    print(json.dumps({"seal_max": res["seal"]["max"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
