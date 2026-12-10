"""L0 batch 42 screen C (Claude): TIPSEOM-1 and EOMSEAS-1, month-end cash cards.

Pre-registration: ``research/signals/L0/batch_2026-12-09_b42_breadth.md``; card texts:
``research/ideas/round42_2026-12-09/SCOUT_FLOWS.md`` cards 1 and 2 (H1 and secondaries). Run from
the repository root::

    uv run --locked python research/signals/L0/claude/b42c/run_b42c.py

Writes ``results.json`` and ``trials.jsonl`` next to this file. Aggregates only: no price level,
no trade ledger and no desk-cost parameter is written or printed.

Windows (cash lane, ``ustalpha.cashrv.windows``): development = ``presample`` 2011-07-01..2017-12-29
plus ``development`` 2018-01-02..2020-12-31 (also reported apart), validation 2021-2022, recent
2023-2024. Nothing dated 2025-01-01 or later is read (``assert_sealed`` on every input).

Rulings (written before any return was computed; the most conservative reading where a card is
silent)
---------------------------------------------------------------------------------------------------
Common
- C1 Calendar. Sessions are FedInvest price dates. E = the last FedInvest session of a calendar
  month; E-k = k sessions earlier. An event belongs to the window of its E. Entry at FedInvest
  ``eod_px`` of E-3 (about 15:30 New York); exit at ``eod_px`` of E. An E-3 on an early close
  (SIFMA 14:00; ``windows.EARLY_CLOSES`` plus the 2011-2017 list below) gets no entry. An exit on
  an early close stays on E (the futures leg uses the session's last bar before 15:30).
- C2 Marks. Nominal: street yield of the clean ``eod_px`` at T+1 (``curve.cash_risk``). TIPS: real
  clean per 100 real face; real yield by the same street convention; invoice = (real clean + real
  accrued) x index ratio at settlement. Spike rule (engine): a single-CUSIP mark is "checked" when
  BUY is public by 15:30 and |eod yield - buy yield| <= 10 bp. Single-CUSIP legs (the TIPS, the
  nominal short or hedge) need a checked entry mark; if a single-CUSIP exit mark on E fails, the
  exit moves to the first checked session of the next three, else the third (forced; counted).
  Basket members need a checked entry mark; they exit at E's ``eod_px`` (carried forward if
  missing; counted), never moving the exit.
- C3 Settlement T+1 on the bond calendar (``windows.settlement_holidays`` per sample). Financing:
  each long pays and each short earns the overnight rate on its entry invoice over the settlement
  nights (``financing.financing_fractions``: EFFR before 2018-04-02, SOFR after). Shorts of
  nominal cash also pay the full published SOMA securities-lending fee (floor 0 bp,
  ``financing.soma_charges``, fee published by 15:30 of its operation date). Futures: same-contract
  15:30 moves at fixed entry DV01 (``pnl.futures_path``), no financing.
- C3a The overnight rate of the last night of a sample is published the next business day, so the
  sample-bounded rate reader never returns it: such an interval is financed at the previous
  interval's per-night rate (count in ``results.json``).
- C4 Futures 15:30 marks: close of the last one-minute bar of the panel front contract starting
  12:00-15:29 New York (normally the 15:29 bar, closing 15:30:00), ``rates_1m`` panel; on a roll
  session the position carries into the next contract at that contract's own bar
  (``screen.marks.held_contract_returns``); DV01 in price bp per yield bp from
  ``risk.dv01.futures_dv01_bp_series`` on the published GSW curve. (The library's
  ``cashrv.marks.read_futures_marks`` refuses the 2011-2017 window at the 2014 Thanksgiving roll,
  so this script builds the same mark itself.) A hold that crosses a roll gap is not entered.
- C5 Costs: desk-v1 (``ustalpha.eval.desk_cost``), every order sized from USD 3k DV01 per leg.
  Per-bp cost of an order = max(cost at its own size, cost at 3k): a hedge or basket order is
  never charged less per bp than a decision-size order; sizes above the fitted maximum are
  charged at the maximum. Nominal cash in its remaining-maturity bucket (``curve.cash_bucket``);
  TIPS in the bucket of their real modified duration (batch file); futures by root. Entry and
  exit orders on their own day's bucket; a futures roll inside the hold pays two orders. The 3x
  stress multiplies every order. Round trip = all orders of an event.
- C6 Inference. Daily ledger over every FedInvest session of the window (flat days zero); floored
  t = mean / max(iid, NW10, NW21) SE (``cards.se_floor``). Per-event stats: one event = one
  month-end. Pass (H1 only; batch file): development floored daily t >= 2; development gross per
  event >= 3 x round trip; net per event > 0 in validation and in recent; development net > 0 at
  3x cost; TIPSEOM-1 also |daily correlation with the EOM-1 proxy| < 0.3 in development.
- C7 EOM-1 proxy: long ZN from its 15:00 New York mark on E-3 to its 15:00 mark on E
  (``screen.marks.treasury_marks``), every month, booked on the FedInvest sessions; correlation =
  Pearson over all window sessions (flat days zero) and over joint active days.

TIPSEOM-1
- T1 On-the-run 10-year TIPS as of E-3: the TIPS CUSIP of original term 10 (first auction) with
  the latest original issue date on or before E-3 that has a FedInvest price on E-3.
- T2 Index ratio (31 CFR 356 App. B): ref CPI of day d in month m = CPI(m-3) + (d-1)/D x
  (CPI(m-2) - CPI(m-3)), 5 decimals; ratio = ref CPI(settlement) / ref CPI(original dated date),
  5 decimals; CPI-U NSA (FRED CPIAUCNS); a CPI month is usable from its BLS 08:30 release
  (``configs/events/us_bls_0830_2009_2026.csv``; months before that calendar: the 15th of the next
  month). Every index ratio in a hold must use CPI released by the entry's 15:30, else no entry.
  A coupon inside the hold pays real coupon / 2 x the ratio on its coupon date.
- T3 Size: USD 3k real DV01 = index ratio x one-bp real price change per 100. P&L in bp per unit.
- T4 Beta: OLS slope (with intercept) of daily 15:30 real-yield changes on ZN yield changes over
  the 250 FedInvest sessions ending E-4. Real-yield changes are of the on-the-run 10-year TIPS of
  each day (same CUSIP on both days, both marks checked); ZN yield change = - same-contract 15:30
  price change x 100 / previous DV01, summed over futures sessions between the two FedInvest
  sessions (pairs with a roll gap or a missing mark dropped). At least 120 valid pairs are
  required (the history starts 2011-07-01, so the first month-ends have no beta and are dropped;
  no pre-2011-07 price is read). Hedge: short beta x real DV01 of ZN at 15:30 on E-3, fixed.
- T5 Secondaries (reported, never deciding): S1 the 5- and 30-year on-the-run TIPS, same ZN beta
  rule on their own chains; S2 the basket of all TIPS with >= 1 year left at E-3 (checked marks),
  market-value weighted (face proportional to cumulative accepted amount issued by E-3; DV01
  shares proportional to amount x real DV01), hedged with ZF and ZN by a two-regressor OLS of the
  basket's DV01-weighted real-yield change on ZF and ZN yield changes (T4 window); S3 H1 split by
  the TIPS issue settling on E: new issue vs reopening (months without a TIPS settlement on E are
  reported apart); S4 the E to E+3 give-back: the H1 position (same CUSIP and beta) bought at E and
  sold at E+3 (no E+3 past 2024-12-31); S5 the unhedged TIPS long; S6 the hedge is the nominal
  note or bond (non-callable, checked on E-3) whose maturity is nearest the TIPS's, sized by the
  T4 beta of the TIPS chain on that CUSIP's own daily yield changes.
- T6 Residual nominal beta: slope of the per-event H1 gross on the ZN yield change over the same
  hold (15:30 E-3 to the exit), beside the same slope of the unhedged S5 long; and the slope of
  daily hedged gross on daily ZN yield change over active days.

EOMSEAS-1
- E1 Buckets by remaining maturity at E-3: 2y [1.5, 3.5), 5y [3.5, 7), 10y [7, 12), 30y [15, 30].
- E2 Universe: non-callable nominal notes and bonds priced and checked at E-3 whose original issue
  date is more than 365 days before E-3. Excluded: the on-the-run and first off-the-run of every
  original tenor (2, 3, 5, 7, 10, 20, 30; latest and second-latest original issue on or before E-3
  with a price on E-3), every CTD of a listed contract in the 11:30 basis survey of E-3 (public by
  13:00; 2011-2017 rebuilt in memory with ``ustalpha.data.basis.build_panel``), CUSIPs with a SOMA
  lending fee above 5 bp in an E-3 operation published by 15:30. Bills, TIPS and FRNs are not in
  the universe by type. A bucket with fewer than 3 members is not traded that month.
- E3 Long leg: market-value weighted (face proportional to cumulative accepted amount issued by
  E-3), DV01 shares proportional to amount x DV01, USD 3k DV01 in all. Short leg: that bucket's
  on-the-run (2, 5, 10, 30-year; T1-style selection on nominal auctions), checked at E-3, 3k DV01.
- E4 The event of a month = the equal-weight average of its traded bucket pairs (one 3k-DV01 pair
  unit), so "bp per event" is bp of one pair; the daily ledger uses the same weights.
- E5 Secondaries (reported, never deciding): S1 each bucket alone; S2 quarter-end months against
  the others; S3 the E to E+3 give-back (same members and weights, bought at E, sold at E+3); S4
  members with a reopening issued in E's month on or before E-3 against the other members (each
  against the on-the-run); S5 the short leg is the bucket's future (ZT, ZF, ZN, ZB for 30y) at
  15:30, at equal DV01.

Citations the scout marked "confirm" (checked 2026-12-09; see ``CITATIONS``): the Bloomberg US
TIPS index month-end rebalance is confirmed; ICE's month-end rebalance is confirmed only in its
general rules; TIPS volume as a small fraction of nominal coupon volume is confirmed; "passive and
benchmarked holders own a larger share of TIPS float" could not be confirmed and is dropped.
"""

import calendar
import csv
import hashlib
import json
import math
import sys
import tempfile
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from ustalpha.cashrv import cards, dated, events, financing, pnl, windows
from ustalpha.cashrv.curve import cash_bucket, cash_risk, remaining_years
from ustalpha.cashrv.marks import _published_par_curve
from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.data import basis, cash, funding, store
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.frames import utc_frame
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series
from ustalpha.screen.marks import held_contract_returns, treasury_marks

type FloatArray = NDArray[np.float64]
type Json = dict[str, Any]

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261209"
COST_ID: Final = "desk-v1"
SEAL: Final = date(2025, 1, 1)
FIRST: Final = date(2011, 7, 1)
LAST: Final = date(2024, 12, 31)
CASH_SAMPLES: Final = ("presample", "development", "validation", "recent")
WINDOWS: Final = {
    "development": (date(2011, 7, 1), date(2020, 12, 31)),
    "validation": (date(2021, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
SUBPERIODS: Final = {
    "2011_2017": (date(2011, 7, 1), date(2017, 12, 31)),
    "2018_2020": (date(2018, 1, 1), date(2020, 12, 31)),
}
NY: Final = windows.NY
LEAD: Final = 3
GIVEBACK: Final = 3
BETA_SESSIONS: Final = 250
BETA_MIN: Final = 120
SPIKE_BP: Final = 10.0
EXIT_STEPS: Final = 4
STRESS: Final = 3.0
CORR_MAX: Final = 0.3
T_MIN: Final = 2.0
GROSS_MULT: Final = 3.0
FEE_MAX_BP: Final = 5.0
SEASONED_DAYS: Final = 365
MIN_MEMBERS: Final = 3
NOMINAL_TYPES: Final = ("MARKET BASED NOTE", "MARKET BASED BOND")
NOMINAL_TENORS: Final = (2, 3, 5, 7, 10, 20, 30)
BUCKETS: Final = {"2y": (1.5, 3.5, 2), "5y": (3.5, 7.0, 5), "10y": (7.0, 12.0, 10)}
BUCKET_30: Final = (15.0, 30.0, 30)
BUCKET_FUTURE: Final = {"2y": "ZT", "5y": "ZF", "10y": "ZN", "30y": "ZB"}
FUTURE_ROOTS: Final = ("ZT", "ZF", "ZN", "ZB")
CPI_PATH: Final = DATA_DIR / "macro" / "cpiaucns.csv"
RELEASES_CSV: Final = CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv"
# SIFMA 14:00 early closes 2011-2017 (the library list starts in 2018) and Hurricane Sandy.
PRESAMPLE_EARLY: Final = frozenset(
    date.fromisoformat(day)
    for day in (
        "2011-07-01",
        "2011-11-25",
        "2011-12-23",
        "2011-12-30",
        "2012-04-05",
        "2012-04-06",
        "2012-05-25",
        "2012-07-03",
        "2012-10-29",
        "2012-11-23",
        "2012-12-24",
        "2012-12-31",
        "2013-03-28",
        "2013-05-24",
        "2013-07-03",
        "2013-11-29",
        "2013-12-24",
        "2013-12-31",
        "2014-04-17",
        "2014-05-23",
        "2014-07-03",
        "2014-11-28",
        "2014-12-24",
        "2014-12-31",
        "2015-04-02",
        "2015-04-03",
        "2015-05-22",
        "2015-07-02",
        "2015-11-27",
        "2015-12-24",
        "2015-12-31",
        "2016-03-24",
        "2016-05-27",
        "2016-07-01",
        "2016-11-25",
        "2016-12-23",
        "2016-12-30",
        "2017-04-13",
        "2017-05-26",
        "2017-07-03",
        "2017-11-10",
        "2017-11-24",
        "2017-12-22",
        "2017-12-29",
    )
)
CITATIONS: Final = (
    {
        "claim": "Bloomberg US TIPS index rebalances on the last business day of the month "
        "(Projected universe becomes the next month's Returns universe); a new issue must be "
        "issued by month-end",
        "status": "confirmed",
        "url": "https://www.betashares.com.au/wp-content/uploads/2023/09/UTIP-methodology.pdf",
    },
    {
        "claim": "ICE bond indices rebalance on the last calendar day of the month using "
        "information up to three business days before; series-specific G0QI rules not found",
        "status": "partly confirmed (general ICE rules only)",
        "url": "https://www.ice.com/publicdocs/data/Bond_Index_Methodologies.pdf",
    },
    {
        "claim": "TIPS trade at a small fraction of nominal coupon volume (TRACE, about USD 18bn "
        "a day against about USD 700bn for notes and bonds, 2023-2025)",
        "status": "confirmed",
        "url": "https://libertystreeteconomics.newyorkfed.org/2025/10/"
        "end-of-month-activity-across-the-treasury-market",
    },
    {
        "claim": "passive and benchmarked holders own a larger share of TIPS float than of "
        "nominal float",
        "status": "not confirmed: dropped",
        "url": "",
    },
    {
        "claim": "EOMSEAS-1: month-end off-the-run interdealer volume about +80% (notes and "
        "bonds) against about +44% on-the-run (the scout's 'about doubles' overstates it)",
        "status": "confirmed with correction",
        "url": "https://libertystreeteconomics.newyorkfed.org/2025/10/"
        "end-of-month-activity-across-the-treasury-market",
    },
    {
        "claim": "EOMSEAS-1: dealers trim repo intermediation at quarter-ends (Bostrom, Bowman, "
        "Rose and Xia 2025)",
        "status": "confirmed",
        "url": "https://www.federalreserve.gov/econres/notes/feds-notes/"
        "what-happens-on-quarter-ends-in-the-repo-market-20250606.html",
    },
)


class UnpricedError(ValueError):
    """An event cannot be entered or closed under the registered rules."""


# ---------------------------------------------------------------------------------------------
# Seal and calendar helpers
# ---------------------------------------------------------------------------------------------


def assert_sealed(days: Iterable[Any], what: str) -> date:
    """Return the latest date read; raise if any is on or after the 2025-01-01 seal."""
    stamps = [pd.Timestamp(day).date() for day in days]
    if not stamps:
        msg = f"{what}: no dates read"
        raise ValueError(msg)
    latest = max(stamps)
    if latest >= SEAL:
        msg = f"{what}: a date on or after {SEAL} was read ({latest})"
        raise AssertionError(msg)
    return latest


def ny_time(day: date, hour: int, minute: int = 0) -> pd.Timestamp:
    """A New York wall-clock time on ``day`` as a UTC timestamp."""
    return pd.Timestamp(datetime.combine(day, time(hour, minute)), tz=NY).tz_convert("UTC")


@dataclass(frozen=True, slots=True, kw_only=True)
class MonthEnd:
    """One month-end clock: E, the entry session E-3 and the give-back exit E+3 (or None)."""

    end: date
    entry: date
    after: date | None


def month_ends(sessions: Sequence[date], last: date = LAST) -> list[MonthEnd]:
    """Month-end clocks on the FedInvest calendar: E = last session of each calendar month.

    Entry is LEAD sessions before E, so the entry is always strictly before E; the give-back exit
    is GIVEBACK sessions after E when that session exists on or before ``last``.
    """
    out = []
    for i, day in enumerate(sessions):
        is_last = i + 1 == len(sessions) or sessions[i + 1].month != day.month
        if not is_last or i < LEAD:
            continue
        if i + 1 == len(sessions) and day < date(day.year, day.month, 1) + timedelta(days=27):
            continue  # the calendar stops inside the month
        later = i + GIVEBACK
        after = sessions[later] if later < len(sessions) and sessions[later] <= last else None
        out.append(MonthEnd(end=day, entry=sessions[i - LEAD], after=after))
    return out


def window_of(day: date) -> str:
    """Name of the window that contains ``day``."""
    for name, (lo, hi) in WINDOWS.items():
        if lo <= day <= hi:
            return name
    msg = f"{day} is outside every window"
    raise ValueError(msg)


# ---------------------------------------------------------------------------------------------
# CPI and index ratio
# ---------------------------------------------------------------------------------------------


def month_key(day: date) -> int:
    """Months since year 0."""
    return day.year * 12 + day.month - 1


@dataclass(frozen=True, slots=True, kw_only=True)
class Cpi:
    """CPI-U NSA levels and their release times (UTC) by month key."""

    level: Mapping[int, float]
    released: Mapping[int, pd.Timestamp]


def read_cpi(cutoff: date = LAST) -> Cpi:
    """CPI months released by ``cutoff`` (BLS calendar; earlier months: the 15th of month + 1)."""
    releases: dict[int, pd.Timestamp] = {}
    with RELEASES_CSV.open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            day = date.fromisoformat(row["date"])
            if row["event"] != "cpi" or day > cutoff:
                continue
            key = month_key(day) - 1
            if key in releases:
                msg = f"two CPI releases for data month key {key}"
                raise ValueError(msg)
            hour, minute = (int(part) for part in row["time_et"].split(":"))
            releases[key] = ny_time(day, hour, minute)
    level: dict[int, float] = {}
    released: dict[int, pd.Timestamp] = {}
    first_known = min(releases)
    with CPI_PATH.open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            key = month_key(date.fromisoformat(row["observation_date"]))
            if key > max(releases):
                break
            if key < first_known:
                nxt = key + 1
                at = ny_time(date(nxt // 12, nxt % 12 + 1, 15), 8, 30)
            elif key in releases:
                at = releases[key]
            else:
                msg = f"missing BLS release for month key {key}"
                raise ValueError(msg)
            level[key], released[key] = float(row["CPIAUCNS"]), at
    return Cpi(level=level, released=released)


def reference_cpi(day: date, level: Mapping[int, float]) -> float:
    """Treasury's daily reference CPI (three-month lag, linear in the month), 5 decimals."""
    key = month_key(day)
    lo, hi = level[key - 3], level[key - 2]
    days = calendar.monthrange(day.year, day.month)[1]
    return round(lo + (day.day - 1) / days * (hi - lo), 5)


def index_ratio(day: date, base_cpi: float, level: Mapping[int, float]) -> float:
    """Reference CPI over the issue's base CPI, 5 decimals (NaN when a CPI month is not held)."""
    key = month_key(day)
    if key - 2 not in level or key - 3 not in level:
        return math.nan
    return round(reference_cpi(day, level) / base_cpi, 5)


def cpi_public(settles: Iterable[date], cpi: Cpi, at: pd.Timestamp) -> bool:
    """True when every CPI month behind the ratios of ``settles`` was released by ``at``."""
    for day in settles:
        for key in (month_key(day) - 2, month_key(day) - 3):
            if key not in cpi.released or cpi.released[key] > at:
                return False
    return True


# ---------------------------------------------------------------------------------------------
# Futures 15:30 marks
# ---------------------------------------------------------------------------------------------

_FRONT_SQL: Final = """
SELECT session_date, arg_max(instrument_id, ts) AS instrument_id, arg_max(symbol, ts) AS symbol,
    arg_max(close, ts) AS mark_px, max(ts) AS mark_ts, count(DISTINCT instrument_id) AS n
FROM read_parquet($paths, hive_partitioning = false)
WHERE session_date BETWEEN $lo AND $hi
  AND CAST(timezone('America/New_York', ts) AS DATE) = session_date
  AND CAST(timezone('America/New_York', ts) AS TIME) BETWEEN TIME '12:00:00' AND TIME '15:29:00'
GROUP BY session_date ORDER BY session_date
"""
_OTHER_SQL: Final = """
SELECT session_date, instrument_id, arg_max(close, ts_event) AS px
FROM read_parquet($paths, hive_partitioning = false)
WHERE session_date BETWEEN $lo AND $hi
  AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
  AND CAST(timezone('America/New_York', ts_event) AS TIME)
      BETWEEN TIME '12:00:00' AND TIME '15:29:00'
GROUP BY session_date, instrument_id
"""


def _parts(root: Path, lo: date, hi: date) -> list[str]:
    paths = [
        str(path)
        for year in range(lo.year, hi.year + 1)
        for path in sorted((root / f"year={year}").glob("*.parquet"))
    ]
    if not paths:
        msg = f"no parquet partitions under {root.name} for {lo}..{hi}"
        raise FileNotFoundError(msg)
    return paths


def read_1530_marks(root: str, lo: date = FIRST, hi: date = LAST) -> pd.DataFrame:
    """15:30 New York same-contract futures marks of one root (C4), indexed by session date.

    Columns: ``mark_px`` and ``prev_px`` (points), ``roll_out``, ``next_px``, ``dv01_bp`` (price bp
    per yield bp, GSW curve published by the session), ``late`` (mark bar starts before 15:00).
    """
    version = store.latest_version("rates_1m", DATA_DIR)
    if version is None:
        msg = "no rates_1m panel"
        raise FileNotFoundError(msg)
    panel = DATA_DIR / "panels" / "rates_1m" / version / f"root={root}"
    norm = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
    args = {"lo": lo, "hi": hi}
    with connect_utc() as con:
        front = utc_frame(con.execute(_FRONT_SQL, {**args, "paths": _parts(panel, lo, hi)}).df())
        other = utc_frame(con.execute(_OTHER_SQL, {**args, "paths": _parts(norm, lo, hi)}).df())
    if front.empty or int(front["n"].max()) > 1:
        msg = f"{root}: missing or ambiguous 15:30 front marks"
        raise ValueError(msg)
    front = front.assign(session_date=pd.DatetimeIndex(front["session_date"]).date)
    other = other.assign(session_date=pd.DatetimeIndex(other["session_date"]).date)
    next_px = pd.Series(
        other["px"].to_numpy(dtype=float),
        index=pd.MultiIndex.from_arrays([other["session_date"], other["instrument_id"]]),
    )
    marks = held_contract_returns(front.drop(columns="n"), next_px)
    days = pd.DatetimeIndex(marks["session_date"], tz="UTC")
    curve = _published_par_curve(lo, hi)
    dv01 = futures_dv01_bp_series(root, days + pd.Timedelta(days=1), curve=curve)
    start = pd.DatetimeIndex(marks["mark_ts"]).tz_convert(NY)
    return marks.assign(
        dv01_bp=dv01.to_numpy(dtype=float), late=np.asarray(start.hour < 15, dtype=bool)
    ).set_index("session_date")


def futures_dy_on_sessions(marks: pd.DataFrame, sessions: Sequence[date]) -> pd.Series:
    """Futures yield change (bp, + = up) from the previous FedInvest session's mark to this one's.

    NaN when the futures has no mark on the session, a roll gap, or no mark on the previous
    session's date range. Uses only marks dated on or before each session.
    """
    dv01_prev = marks["dv01_bp"].shift(1)
    dy = -100 * (marks["mark_px"] - marks["prev_px"]) / dv01_prev
    fut_days = list(marks.index)
    out = np.full(len(sessions), np.nan)
    pos = 0
    for k in range(1, len(sessions)):
        lo, hi = sessions[k - 1], sessions[k]
        a = bisect_right(fut_days, lo, lo=pos)
        b = bisect_right(fut_days, hi, lo=a)
        pos = a
        if b == a or fut_days[b - 1] != hi or a == 0 or fut_days[a - 1] != lo:
            continue
        chunk = dy.iloc[a:b].to_numpy(dtype=float)
        if np.isfinite(chunk).all():
            out[k] = chunk.sum()
    return pd.Series(out, index=pd.Index(list(sessions)))


# ---------------------------------------------------------------------------------------------
# Lane: all inputs
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Lane:
    """Every input a position needs, on one continuous 2011-07..2024-12 calendar."""

    sessions: tuple[date, ...]
    index: Mapping[date, int]
    early: frozenset[date]
    settle: pd.Series
    gc: pd.Series
    soma: pd.DataFrame
    fees: Mapping[date, Mapping[str, float]]
    nominal: Mapping[str, pd.DataFrame]
    tips: Mapping[str, pd.DataFrame]
    futures: Mapping[str, pd.DataFrame]
    fut_dy: Mapping[str, pd.Series]
    master: pd.DataFrame
    amounts: pd.DataFrame
    tips_settles: Mapping[date, list[bool]]
    ctds: Mapping[date, frozenset[str]]
    eom_proxy: pd.Series
    cpi: Cpi
    models: Mapping[str, desk_cost.DeskCost] = field(repr=False)
    census: Json


def read_prices() -> pd.DataFrame:
    """FedInvest rows of all four cash samples (each through the guarded window reader)."""
    frames = [windows.read_cash_prices(sample=sample) for sample in CASH_SAMPLES]
    prices = pd.concat(frames, ignore_index=True)
    if prices.duplicated(["date", "cusip"]).any():
        msg = "duplicate FedInvest keys"
        raise ValueError(msg)
    return prices


def calendar_inputs(
    prices: pd.DataFrame,
) -> tuple[tuple[date, ...], pd.Series, pd.Series, financing.Financing, pd.DataFrame]:
    """Sessions, T+1 settlement dates and overnight financing fractions (C3)."""
    days = pd.DatetimeIndex(prices["date"])
    sessions = tuple(sorted(set(days.date)))
    holidays: set[date] = set()
    for sample in CASH_SAMPLES:
        lo, hi = windows.resolve_range(sample)
        inside = [d for d in sessions if lo <= d <= hi]
        holidays |= windows.settlement_holidays(inside, sample=sample)
    settles = windows.settle_days(sessions, holidays)
    rates = pd.concat(
        [financing.read_rates(sample=s) for s in CASH_SAMPLES], ignore_index=True
    ).drop_duplicates(["date", "rate_type"])
    fin = financing.financing_fractions(rates, list(sessions), list(settles.date))
    settle = pd.Series(list(settles.date), index=pd.Index(sessions))
    return sessions, settle, fill_gc(fin.fractions["gc_fraction"], settles), fin, rates


def fill_gc(gc: pd.Series, settles: pd.DatetimeIndex) -> pd.Series:
    """C3a: fill a missing interval with the previous interval's per-night rate.

    The last night of a sample is published the next business day, outside the sample's reader;
    the stale rate is never a later one.
    """
    nights = np.r_[0, np.diff(settles.to_numpy(dtype="datetime64[D]")).astype(int)]
    per_night = (gc / np.where(nights > 0, nights, np.nan)).ffill()
    return gc.fillna(per_night * nights).rename("gc")


def read_master() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per-CUSIP terms from the first auction, and every auction's issued amount (to 2024)."""
    auctions = pd.read_parquet(
        cash.SECURITIES_DIR / "auctions.parquet",
        columns=[
            "cusip",
            "auction_date",
            "issue_date",
            "security_type",
            "reopening",
            "cash_management_bill",
            "term_years",
            "dated_date",
            "original_dated_date",
            "total_accepted_usd",
        ],
        filters=[("auction_date", "<=", pd.Timestamp(LAST))],
    )
    auctions = auctions.loc[
        auctions["security_type"].isin(["note", "bond", "tips"])
        & (auctions["issue_date"] <= pd.Timestamp(LAST))
    ]
    first = auctions.sort_values(["auction_date", "issue_date"]).drop_duplicates("cusip")
    dated_col = first["original_dated_date"].fillna(first["dated_date"])
    master = pd.DataFrame(
        {
            "kind": first["security_type"]
            .map({"note": "nominal", "bond": "nominal"})
            .fillna("tips")
            .to_numpy(),
            "tenor": first["term_years"].round().astype(int).to_numpy(),
            "issue": pd.DatetimeIndex(first["issue_date"]).date,
            "dated": pd.DatetimeIndex(dated_col).date,
        },
        index=pd.Index(first["cusip"].astype(str), name="cusip"),
    )
    amounts = auctions[["cusip", "issue_date", "reopening", "total_accepted_usd"]].assign(
        issue_date=lambda f: pd.DatetimeIndex(f["issue_date"]).date,
        security_type=auctions["security_type"],
    )
    return master, amounts


def nominal_marks(prices: pd.DataFrame, settle: pd.Series) -> dict[str, pd.DataFrame]:
    """Per-CUSIP nominal marks (C2): clean, accrued, coupons left, DV01, checks, bucket."""
    rows = prices.loc[
        prices["type_raw"].isin(NOMINAL_TYPES)
        & prices["call_date"].isna()
        & np.isfinite(prices["coupon_pct"])
    ]
    days = pd.DatetimeIndex(rows["date"]).date
    stl = pd.Series(settle.reindex(days).to_numpy(), index=rows.index)
    rows = rows.loc[pd.DatetimeIndex(stl) < pd.DatetimeIndex(rows["maturity"])]
    days = pd.DatetimeIndex(rows["date"]).date
    stl = pd.Series(pd.DatetimeIndex(settle.reindex(days).to_numpy()), index=rows.index)
    risk = cash_risk(rows["eod_px"], rows["coupon_pct"], rows["maturity"], stl)
    buy = cash.yield_from_price(rows["buy_px"], rows["coupon_pct"], rows["maturity"], stl)
    public = pd.DatetimeIndex(rows["buy_sell_available_at"]) <= windows.ny_clock(days, 15, 30)
    gap = 100 * (risk["yield_pct"].to_numpy(dtype=float) - buy)
    st_arr = stl.to_numpy(dtype="datetime64[D]")
    mat = rows["maturity"].to_numpy(dtype="datetime64[D]")
    _, _, left = cash.coupon_period(st_arr, mat)
    years = remaining_years(mat, np.asarray(days, dtype="datetime64[D]"))
    frame = pd.DataFrame(
        {
            "date": days,
            "cusip": rows["cusip"].astype(str).to_numpy(),
            "eod_px": rows["eod_px"].to_numpy(dtype=float),
            "coupon_pct": rows["coupon_pct"].to_numpy(dtype=float),
            "maturity": pd.DatetimeIndex(rows["maturity"]).date,
            "accrued": risk["dirty_px"].to_numpy(dtype=float)
            - rows["eod_px"].to_numpy(dtype=float),
            "left": left,
            "dirty": risk["dirty_px"].to_numpy(dtype=float),
            "dv01": risk["dv01_usd_per_100"].to_numpy(dtype=float),
            "yield_pct": risk["yield_pct"].to_numpy(dtype=float),
            "years": years,
            "bucket": cash_bucket(years),
            "checked": (
                np.isfinite(risk["dirty_px"].to_numpy(dtype=float))
                & public
                & (np.abs(gap) <= SPIKE_BP + 1e-9)
            ),
        }
    )
    return {
        str(c): block.drop(columns="cusip").set_index("date").sort_index()
        for c, block in frame.groupby("cusip", sort=False)
    }


def tips_marks(
    prices: pd.DataFrame, settle: pd.Series, master: pd.DataFrame, cpi: Cpi
) -> dict[str, pd.DataFrame]:
    """Per-CUSIP TIPS marks (C2, T2, T3): real clean, accrued, index ratios, real DV01, checks."""
    rows = prices.loc[prices["type_raw"].eq("TIPS") & np.isfinite(prices["coupon_pct"])]
    rows = rows.loc[rows["cusip"].isin(master.index)]
    out: dict[str, pd.DataFrame] = {}
    for cusip, block in rows.groupby("cusip", sort=False):
        days = pd.DatetimeIndex(block["date"]).date
        stl = pd.DatetimeIndex(settle.reindex(days).to_numpy())
        keep = stl < pd.DatetimeIndex(block["maturity"])
        rows_c, days, stl = block.loc[keep], days[keep], stl[keep]
        if rows_c.empty:
            continue
        st_arr = stl.to_numpy(dtype="datetime64[D]")
        mat = rows_c["maturity"].to_numpy(dtype="datetime64[D]")
        cpn = rows_c["coupon_pct"].to_numpy(dtype=float)
        eod = rows_c["eod_px"].to_numpy(dtype=float)
        y_eod = cash.yield_from_price(eod, cpn, mat, st_arr)
        y_buy = cash.yield_from_price(rows_c["buy_px"].to_numpy(dtype=float), cpn, mat, st_arr)
        up = cash.price_from_yield(y_eod - 0.01, cpn, mat, st_arr)
        down = cash.price_from_yield(y_eod + 0.01, cpn, mat, st_arr)
        prev, nxt, left = cash.coupon_period(st_arr, mat)
        accrued = cpn / 2 * (st_arr - prev).astype(float) / (nxt - prev).astype(float)
        base = reference_cpi(master.loc[cusip, "dated"], cpi.level)
        ratio = np.asarray([index_ratio(d, base, cpi.level) for d in stl.date])
        cpn_ratio = np.asarray(
            [index_ratio(d, base, cpi.level) for d in pd.DatetimeIndex(prev).date]
        )
        public = pd.DatetimeIndex(rows_c["buy_sell_available_at"]) <= windows.ny_clock(days, 15, 30)
        real_dv01 = (up - down) / 2
        years = remaining_years(mat, np.asarray(days, dtype="datetime64[D]"))
        mod_dur = 1e4 * real_dv01 / (eod + accrued)
        out[str(cusip)] = pd.DataFrame(
            {
                "eod_px": eod,
                "coupon_pct": cpn,
                "maturity": pd.DatetimeIndex(rows_c["maturity"]).date,
                "accrued": accrued,
                "left": left,
                "ratio": ratio,
                "cpn_ratio": cpn_ratio,
                "settle": stl.date,
                "dirty": (eod + accrued) * ratio,
                "dv01": real_dv01 * ratio,
                "yield_pct": y_eod,
                "years": years,
                "mod_dur": mod_dur,
                "bucket": cash_bucket(mod_dur),
                "checked": np.isfinite(eod)
                & np.isfinite(ratio)
                & public
                & (np.abs(100 * (y_eod - y_buy)) <= SPIKE_BP + 1e-9),
            },
            index=pd.Index(days, name="date"),
        ).sort_index()
    return out


def read_basis_ctds() -> dict[date, frozenset[str]]:
    """CTD CUSIPs of every listed contract from the 11:30 basis survey public by 13:00 (E2)."""
    frames = [presample_survey()]
    frames += [dated.read_survey_basis(sample=s) for s in CASH_SAMPLES[1:]]
    out: dict[date, set[str]] = {}
    for survey in frames:
        known = events.known_survey(survey)
        ctd = known.loc[known["cusip"].eq(known["ctd_cusip"])]
        for day, cusip in zip(
            pd.DatetimeIndex(ctd["session_date"]).date, ctd["cusip"].astype(str), strict=True
        ):
            out.setdefault(day, set()).add(cusip)
        assert_sealed(pd.DatetimeIndex(survey["session_date"]), "basis survey")
    return {day: frozenset(c) for day, c in out.items()}


def presample_survey() -> pd.DataFrame:
    """The 2011-2017 11:30 basis survey rebuilt in memory with ``basis.build_panel``."""
    lo, hi = windows.resolve_range("presample")
    with store.connect(DATA_DIR, None) as con:
        front = con.execute(
            """
            SELECT root, CAST(session_date AS DATE) AS session_date, front_symbol AS symbol,
                   CAST(front_id AS UINTEGER) AS front_id
            FROM rolls WHERE root = ANY($roots) AND session_date BETWEEN $lo AND $hi
                      AND front_id IS NOT NULL AND front_symbol IS NOT NULL
            """,
            {"roots": list(basis.ROOTS), "lo": lo, "hi": hi},
        ).df()
        quarterly = front["symbol"].str.slice(-2, -1).isin(list(basis.MONTH_CODES))
        front = front.loc[quarterly].reset_index(drop=True)
        con.register("basis_schedule", basis._dated_schedule(front))
        last = pd.Timestamp(front["session_date"].max()).date()
        raw = con.execute(
            basis._MARKS_SQL,
            {"roots": list(basis.ROOTS), "lo": lo, "hi": last, "y0": lo.year, "y1": last.year},
        ).df()
    utc = "datetime64[ns, UTC]"
    futures = raw.assign(
        session_date=raw["session_date"].astype("datetime64[ns]"),
        contract_month=raw["contract_month"].astype("datetime64[ns]"),
        futures_mark_at=pd.to_datetime(raw["futures_mark_at"], utc=True).astype(utc),
        futures_available_at=pd.to_datetime(raw["futures_available_at"], utc=True).astype(utc),
    )
    frame = basis.build_panel(
        futures,
        cash.prices(lo, hi),
        cash.securities(),
        cash.auctions(),
        funding.reference_rates(basis.FUNDING_TYPES, end=hi),
    )
    survey = frame.loc[frame["snapshot"].eq("survey")].reset_index(drop=True)
    windows.check_dates(pd.DatetimeIndex(survey["session_date"]).date, "presample")
    return survey


def read_fees(nights: pd.DataFrame) -> tuple[pd.DataFrame, dict[date, dict[str, float]], date]:
    """SOMA fee charges (floor 0) per night and the E-3 fee filter table (C3, E2)."""
    with tempfile.TemporaryDirectory() as temp:
        frames = [
            financing.read_seclending(sample=sample, scratch=Path(temp)) for sample in CASH_SAMPLES
        ]
    lending = pd.concat(frames, ignore_index=True)
    last = assert_sealed(pd.DatetimeIndex(lending["operation_date"]), "SOMA lending")
    charges = financing.soma_charges(lending, nights, cutoff_hour=15, cutoff_minute=30)[0]
    days = pd.DatetimeIndex(lending["operation_date"]).date
    timely = pd.DatetimeIndex(lending["available_at"]) <= windows.ny_clock(days, 15, 30)
    table = (
        lending.loc[timely & np.isfinite(lending["wavg_fee_bp"])]
        .assign(day=days[timely & np.isfinite(lending["wavg_fee_bp"])])
        .groupby(["day", "cusip"])["wavg_fee_bp"]
        .max()
    )
    fees: dict[date, dict[str, float]] = {}
    for (day, cusip), fee in table.items():
        fees.setdefault(day, {})[str(cusip)] = float(fee)
    return charges, fees, last


def eom_proxy_series(sessions: Sequence[date]) -> tuple[pd.Series, date]:
    """EOM-1 proxy (C7): long ZN 15:00 E-3 to 15:00 E, booked on FedInvest sessions."""
    marks = treasury_marks(("ZN",), FIRST - timedelta(days=10), LAST, sample="recent")
    last = assert_sealed(marks["session_date"], "ZN 15:00 marks")
    rets = marks.set_index("session_date")["long_ret_bp"]
    out = pd.Series(0.0, index=pd.Index(list(sessions)))
    for me in month_ends(sessions):
        inside = rets.loc[(rets.index > me.entry) & (rets.index <= me.end)].fillna(0.0)
        for day, value in inside.items():
            out.iloc[bisect_left(sessions, day)] += float(value)
    return out, last


def tips_settling_on(amounts: pd.DataFrame, ends: Iterable[date]) -> dict[date, list[bool]]:
    """Reopening flags of the TIPS auctions whose issue date is each month-end E."""
    tips = amounts.loc[amounts["security_type"].eq("tips")]
    by_day: dict[date, list[bool]] = {}
    for day, reopen in zip(tips["issue_date"], tips["reopening"].astype(bool), strict=True):
        by_day.setdefault(day, []).append(bool(reopen))
    return {e: by_day.get(e, []) for e in ends}


def load_lane() -> Lane:
    """Read every input once, assert the seal and build the per-CUSIP marks."""
    prices = read_prices()
    sessions, settle, gc, fin, rates = calendar_inputs(prices)
    gc_raw_missing = fin.fractions["gc_fraction"].isna().sum()
    master, amounts = read_master()
    cpi = read_cpi()
    futures = {root: read_1530_marks(root) for root in FUTURE_ROOTS}
    charges, fees, soma_last = read_fees(fin.nights)
    ctds = read_basis_ctds()
    proxy, zn15_last = eom_proxy_series(sessions)
    ends = [m.end for m in month_ends(sessions)]
    last = {
        "fedinvest_prices": str(assert_sealed(pd.DatetimeIndex(prices["date"]), "prices")),
        "effr_sofr": str(assert_sealed(pd.DatetimeIndex(rates["date"]), "rates")),
        "auctions": str(assert_sealed(amounts["issue_date"].dropna(), "auction issue dates")),
        "cpi_release": str(assert_sealed([t.tz_convert(NY) for t in cpi.released.values()], "cpi")),
        "soma_lending": str(soma_last),
        "zn_1500": str(zn15_last),
        **{
            f"{root}_1530": str(assert_sealed(list(f.index), f"{root} 15:30"))
            for root, f in futures.items()
        },
        "basis_survey": str(assert_sealed(list(ctds), "ctd")),
    }
    early = frozenset(windows.EARLY_CLOSES | PRESAMPLE_EARLY)
    census: Json = {
        "sessions": len(sessions),
        "first": str(sessions[0]),
        "last": str(sessions[-1]),
        "last_read": last,
        "month_ends": len(ends),
        "futures_late_marks": {r: int(f["late"].sum()) for r, f in futures.items()},
        "early_closes_used": len([d for d in early if FIRST <= d <= LAST]),
        "gc_intervals_filled_c3a": int(gc_raw_missing),
    }
    return Lane(
        sessions=sessions,
        index={d: i for i, d in enumerate(sessions)},
        early=early,
        settle=settle,
        gc=gc,
        soma=charges,
        fees=fees,
        nominal=nominal_marks(prices, settle),
        tips=tips_marks(prices, settle, master.loc[master["kind"].eq("tips")], cpi),
        futures=futures,
        fut_dy={r: futures_dy_on_sessions(f, sessions) for r, f in futures.items()},
        master=master,
        amounts=amounts,
        tips_settles=tips_settling_on(amounts, ends),
        ctds=ctds,
        eom_proxy=proxy,
        cpi=cpi,
        models=desk_cost.load(),
        census=census | {"cpi": cpi_census(cpi)},
    )


def cpi_census(cpi: Cpi) -> Json:
    """Latest CPI month held and its release date (no levels)."""
    key = max(cpi.level)
    return {
        "latest_month": f"{key // 12}-{key % 12 + 1:02d}",
        "released": str(cpi.released[key].tz_convert(NY).date()),
    }


# ---------------------------------------------------------------------------------------------
# Selection: on-the-runs, beta, baskets
# ---------------------------------------------------------------------------------------------


def on_the_runs(
    master: pd.DataFrame, marks: Mapping[str, pd.DataFrame], kind: str, tenor: int, day: date
) -> list[str]:
    """CUSIPs of one kind and original tenor issued by ``day`` and priced on ``day``, newest first.

    The first element is the on-the-run, the second the first off-the-run (T1, E2).
    """
    rows = master.loc[master["kind"].eq(kind) & master["tenor"].eq(tenor)]
    rows = rows.loc[[issue <= day for issue in rows["issue"]]].sort_values("issue", ascending=False)
    return [
        str(c)
        for c in rows.index
        if c in marks and day in marks[c].index and np.isfinite(marks[c].loc[day, "eod_px"])
    ]


def daily_changes(marks: pd.DataFrame, sessions: Sequence[date]) -> pd.Series:
    """Yield change in bp between adjacent FedInvest sessions, both marks checked (else NaN)."""
    frame = marks.reindex(list(sessions))
    good = frame["checked"].fillna(False).astype(bool)
    y = frame["yield_pct"].where(good)
    return 100 * y.diff()


def ols(y: FloatArray, x: FloatArray) -> FloatArray:
    """OLS slopes of ``y`` on the columns of ``x`` with an intercept."""
    design = np.column_stack([np.ones(len(y)), x])
    coef, *_ = np.linalg.lstsq(design, y, rcond=None)
    return np.asarray(coef[1:], dtype=np.float64)


def lookback_beta(
    y: pd.Series, xs: Sequence[pd.Series], entry_index: int, sessions: Sequence[date]
) -> FloatArray:
    """T4 slopes over the BETA_SESSIONS change days ending at session ``entry_index - 1`` (E-4).

    Only changes dated strictly before the entry session are used. Raises ``UnpricedError`` with
    fewer than BETA_MIN valid pairs.
    """
    stop = entry_index - 1
    days = list(sessions[max(0, stop - BETA_SESSIONS + 1) : stop + 1])
    frame = pd.concat([y.reindex(days), *(x.reindex(days) for x in xs)], axis=1).dropna()
    if len(frame) < BETA_MIN:
        msg = "beta history too short"
        raise UnpricedError(msg)
    values = frame.to_numpy(dtype=float)
    return ols(values[:, 0], values[:, 1:])


def chain_changes(lane: Lane, kind: str, tenor: int) -> pd.Series:
    """Daily yield changes of the on-the-run of each day (same CUSIP on both days)."""
    marks = lane.tips if kind == "tips" else lane.nominal
    rows = lane.master.loc[lane.master["kind"].eq(kind) & lane.master["tenor"].eq(tenor)]
    issues = sorted((issue, str(c)) for c, issue in rows["issue"].items() if c in marks)
    out = np.full(len(lane.sessions), np.nan)
    changes = {c: daily_changes(marks[c], lane.sessions).to_numpy() for _, c in issues}
    keys = [issue for issue, _ in issues]
    for k, day in enumerate(lane.sessions):
        j = bisect_right(keys, day) - 1
        while j >= 0:
            cusip = issues[j][1]
            if day in marks[cusip].index:
                out[k] = changes[cusip][k]
                break
            j -= 1
    return pd.Series(out, index=pd.Index(list(lane.sessions)))


def outstanding(amounts: pd.DataFrame, cusips: Sequence[str], day: date) -> pd.Series:
    """Cumulative accepted amount (USD) issued on or before ``day`` per CUSIP."""
    rows = amounts.loc[amounts["cusip"].isin(cusips) & (amounts["issue_date"] <= day)]
    return rows.groupby("cusip")["total_accepted_usd"].sum().reindex(cusips).fillna(0.0)


# ---------------------------------------------------------------------------------------------
# Positions and pricing
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """One instrument: kind nominal, tips or future; signed DV01 share of one 3k unit."""

    kind: str
    name: str
    share: float
    basket: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class Position:
    """A priced-to-be event: legs fixed at entry, the exit due date and labels."""

    end: date
    entry: date
    due: date
    legs: tuple[Leg, ...]
    tag: str = ""
    beta: tuple[float, ...] = ()
    weight: float = 1.0


@dataclass(frozen=True, slots=True, kw_only=True)
class Priced:
    """Daily gross, order cost and roll cost (bp of one 3k unit) of one position."""

    position: Position
    days: tuple[date, ...]
    gross: FloatArray
    cost: FloatArray
    forced: bool
    carried: int
    hedge_dy_bp: float


def _marks_of(lane: Lane, leg: Leg) -> pd.DataFrame:
    return (lane.tips if leg.kind == "tips" else lane.nominal)[leg.name]


def resolve_exit(lane: Lane, pos: Position) -> tuple[date, bool]:
    """Exit session (C2): the due date unless a single-CUSIP mark fails; futures marks needed."""
    singles = [leg for leg in pos.legs if leg.kind != "future" and not leg.basket]
    futs = [leg.name for leg in pos.legs if leg.kind == "future"]
    start = lane.index[pos.due]
    days = [
        d
        for d in lane.sessions[start : start + EXIT_STEPS + 3]
        if all(d in lane.futures[r].index for r in futs) and d <= LAST
    ]
    if not days:
        msg = "no exit session"
        raise UnpricedError(msg)

    def complete(d: date) -> bool:
        return all(
            d in _marks_of(lane, leg).index and np.isfinite(_marks_of(lane, leg).loc[d, "eod_px"])
            for leg in singles
        )

    def sound(d: date) -> bool:
        return all(bool(_marks_of(lane, leg).loc[d, "checked"]) for leg in singles)

    found = [i for i, d in enumerate(days) if complete(d)]
    if not found:
        msg = "no complete exit"
        raise UnpricedError(msg)
    first = found[0]
    for d in days[first : first + EXIT_STEPS]:
        if complete(d) and sound(d):
            return d, False
    forced = [days[i] for i in found if i >= first + EXIT_STEPS - 1]
    if not forced:
        msg = "no forced exit"
        raise UnpricedError(msg)
    return forced[0], True


def cash_path(lane: Lane, leg: Leg, days: Sequence[date]) -> tuple[FloatArray, int]:
    """Long daily P&L per unit of the leg's entry DV01 (bp), funded at GC; carried-mark count."""
    marks = _marks_of(lane, leg).reindex(list(days))
    first = marks.iloc[0]
    if not bool(first["checked"]):
        msg = "unchecked entry mark"
        raise UnpricedError(msg)
    clean = marks["eod_px"].ffill().to_numpy(dtype=float)
    carried = int(marks["eod_px"].isna().sum())
    left = marks["left"].ffill().to_numpy(dtype=float)
    coupon = float(first["coupon_pct"]) / 2
    if leg.kind == "tips":
        ratio = marks["ratio"].to_numpy(dtype=float)
        cpn_ratio = marks["cpn_ratio"].to_numpy(dtype=float)
        paid = np.r_[0.0, -np.diff(left)] * coupon * cpn_ratio
        value = (clean + marks["accrued"].to_numpy(dtype=float)) * ratio + np.cumsum(paid)
    else:
        value = clean + marks["accrued"].to_numpy(dtype=float) + coupon * (left[0] - left)
    if not np.isfinite(value).all():
        msg = "missing value in the hold"
        raise UnpricedError(msg)
    gc = lane.gc.reindex(list(days)).to_numpy(dtype=float, copy=True)
    gc[0] = 0.0
    dirty, dv01 = float(first["dirty"]), float(first["dv01"])
    pnl_bp = (np.r_[0.0, np.diff(value)] - dirty * gc) / dv01
    if leg.share < 0 and leg.kind == "nominal" and leg.name in lane.soma.columns:
        fee = lane.soma[leg.name].reindex(list(days)).fillna(0.0).to_numpy(dtype=float, copy=True)
        fee[0] = 0.0
        pnl_bp = pnl_bp + dirty * fee / dv01  # a long-side gain is a short-side fee after sign
    return np.asarray(pnl_bp, dtype=np.float64), carried


def order_cost(lane: Lane, name: str, share: float) -> float:
    """C5 per-bp desk-v1 cost of one order, times |share| (bp of one 3k unit)."""
    model = lane.models[name]
    size = min(abs(share) * desk_cost.DECISION_K, model.dv01_max_k)
    per_bp = max(model.order_cost_bp(size), model.order_cost_bp(desk_cost.DECISION_K))
    return abs(share) * per_bp


def leg_costs(lane: Lane, leg: Leg, days: Sequence[date]) -> FloatArray:
    """Entry, exit and roll orders of one leg on the hold's sessions."""
    cost = np.zeros(len(days))
    if leg.kind == "future":
        one = order_cost(lane, leg.name, leg.share)
        cost[[0, -1]] += one
        during = lane.futures[leg.name].loc[days[0] : days[-1]]
        for day in during.index[1:-1][during["roll_out"].iloc[1:-1].to_numpy(dtype=bool)]:
            cost[bisect_left(days, day)] += 2 * one
        return cost
    marks = _marks_of(lane, leg)
    for i in (0, -1):
        row = marks.loc[days[i]] if days[i] in marks.index else marks.loc[days[0]]
        cost[i] += order_cost(lane, f"UST{int(row['bucket'])}YR", leg.share)
    return cost


def price(lane: Lane, pos: Position) -> Priced:
    """Daily gross and cost of a position from its entry to its resolved exit."""
    if pos.entry in lane.early:
        msg = "entry on an early close"
        raise UnpricedError(msg)
    exit_day, forced = resolve_exit(lane, pos)
    days = tuple(lane.sessions[lane.index[pos.entry] : lane.index[exit_day] + 1])
    gross = np.zeros(len(days))
    cost = np.zeros(len(days))
    carried = 0
    for leg in pos.legs:
        if leg.kind == "future":
            marks = lane.futures[leg.name]
            if pos.entry not in marks.index:
                msg = "no futures entry mark"
                raise UnpricedError(msg)
            try:
                path = pnl.futures_path(marks, pd.Index(days))
            except pnl.UnpricedTradeError as exc:
                raise UnpricedError(str(exc)) from exc
        else:
            path, n = cash_path(lane, leg, days)
            carried += n
        gross += leg.share * path
        cost += leg_costs(lane, leg, days)
    zn = lane.fut_dy["ZN"].reindex(list(days[1:]))
    return Priced(
        position=pos,
        days=days,
        gross=gross,
        cost=cost,
        forced=forced,
        carried=carried,
        hedge_dy_bp=float(zn.sum()) if zn.notna().all() else math.nan,
    )


# ---------------------------------------------------------------------------------------------
# TIPSEOM-1 events
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Chains:
    """Daily yield-change series used by the betas (T4)."""

    tips: Mapping[int, pd.Series]
    zn: pd.Series
    zf: pd.Series


def tipseom_positions(
    lane: Lane, chains: Chains, tenor: int, *, hedge: str = "ZN", giveback: bool = False
) -> tuple[list[Position], Counter[str]]:
    """H1 (tenor 10, ZN), S1 (5, 30), S4 (``giveback``), S5 (``hedge='none'``), S6 (``'cash'``)."""
    out: list[Position] = []
    skipped: Counter[str] = Counter()
    for me in month_ends(lane.sessions):
        try:
            pos = _tipseom_one(lane, chains, me, tenor, hedge)
        except UnpricedError as exc:
            skipped[str(exc)] += 1
            continue
        if giveback:
            if me.after is None:
                skipped["give-back exit after the seal"] += 1
                continue
            pos = replace(pos, entry=me.end, due=me.after)
        out.append(pos)
    return out, skipped


def _tipseom_one(lane: Lane, chains: Chains, me: MonthEnd, tenor: int, hedge: str) -> Position:
    runs = on_the_runs(lane.master, lane.tips, "tips", tenor, me.entry)
    if not runs:
        msg = "no on-the-run TIPS"
        raise UnpricedError(msg)
    cusip = runs[0]
    row = lane.tips[cusip].loc[me.entry]
    if not bool(row["checked"]):
        msg = "TIPS entry mark unchecked"
        raise UnpricedError(msg)
    at = ny_time(me.entry, 15, 30)
    settles = [lane.settle[d] for d in lane.sessions[lane.index[me.entry] :][: LEAD + 8]]
    settles = [s for s in settles if s is not None]
    if not cpi_public(settles, lane.cpi, at):
        msg = "index ratio not public at entry"
        raise UnpricedError(msg)
    main = Leg(kind="tips", name=cusip, share=1.0)
    k = lane.index[me.entry]
    y = chains.tips[tenor]
    match hedge:
        case "none":
            return Position(end=me.end, entry=me.entry, due=me.end, legs=(main,), tag=cusip)
        case "ZN":
            (beta,) = lookback_beta(y, [chains.zn], k, lane.sessions)
            legs = (main, Leg(kind="future", name="ZN", share=-float(beta)))
        case "cash":
            nominal = matched_nominal(lane, cusip, me.entry)
            x = daily_changes(lane.nominal[nominal], lane.sessions)
            (beta,) = lookback_beta(y, [x], k, lane.sessions)
            legs = (main, Leg(kind="nominal", name=nominal, share=-float(beta)))
        case _:
            msg = f"unknown hedge {hedge}"
            raise ValueError(msg)
    return Position(
        end=me.end, entry=me.entry, due=me.end, legs=legs, tag=cusip, beta=(float(beta),)
    )


def matched_nominal(lane: Lane, cusip: str, day: date) -> str:
    """S6: the checked non-callable nominal whose maturity is nearest the TIPS maturity."""
    target = lane.tips[cusip].loc[day, "maturity"]
    best: tuple[int, str] | None = None
    for name, marks in lane.nominal.items():
        if day not in marks.index or not bool(marks.loc[day, "checked"]):
            continue
        gap = abs((marks.loc[day, "maturity"] - target).days)
        if best is None or (gap, name) < best:
            best = (gap, name)
    if best is None:
        msg = "no matched nominal"
        raise UnpricedError(msg)
    return best[1]


def tips_basket_positions(lane: Lane, chains: Chains) -> tuple[list[Position], Counter[str]]:
    """S2: MV-weighted basket of TIPS with >= 1 year left, hedged with ZF and ZN (T5)."""
    out: list[Position] = []
    skipped: Counter[str] = Counter()
    changes = {c: daily_changes(m, lane.sessions) for c, m in lane.tips.items()}
    for me in month_ends(lane.sessions):
        members = [
            c
            for c, m in lane.tips.items()
            if me.entry in m.index
            and bool(m.loc[me.entry, "checked"])
            and float(m.loc[me.entry, "years"]) >= 1.0
            and lane.master.loc[c, "issue"] <= me.entry
        ]
        if len(members) < MIN_MEMBERS:
            skipped["basket too small"] += 1
            continue
        shares = basket_shares(lane, lane.tips, members, me.entry)
        frame = pd.DataFrame({c: changes[c] for c in shares.index})
        weights = frame.notna().mul(shares, axis=1)
        y = frame.fillna(0.0).mul(shares, axis=1).sum(axis=1) / weights.sum(axis=1)
        y = y.where(weights.sum(axis=1) > 0)
        try:
            b_zf, b_zn = lookback_beta(
                y, [chains.zf, chains.zn], lane.index[me.entry], lane.sessions
            )
        except UnpricedError as exc:
            skipped[str(exc)] += 1
            continue
        legs = (
            *(Leg(kind="tips", name=c, share=float(s), basket=True) for c, s in shares.items()),
            Leg(kind="future", name="ZF", share=-float(b_zf)),
            Leg(kind="future", name="ZN", share=-float(b_zn)),
        )
        out.append(
            Position(
                end=me.end,
                entry=me.entry,
                due=me.end,
                legs=legs,
                beta=(float(b_zf), float(b_zn)),
            )
        )
    return out, skipped


def basket_shares(
    lane: Lane, marks: Mapping[str, pd.DataFrame], members: Sequence[str], day: date
) -> pd.Series:
    """DV01 shares (sum 1) of a market-value-weighted basket: amount x DV01 per 100 (E3, T5)."""
    amount = outstanding(lane.amounts, members, day)
    dv01 = pd.Series({c: float(marks[c].loc[day, "dv01"]) for c in members})
    risk = amount * dv01
    risk = risk.loc[risk > 0]
    if risk.empty:
        msg = "basket without outstanding amounts"
        raise UnpricedError(msg)
    return risk / risk.sum()


# ---------------------------------------------------------------------------------------------
# EOMSEAS-1 events
# ---------------------------------------------------------------------------------------------


def bucket_ranges() -> dict[str, tuple[float, float, int]]:
    """Remaining-maturity ranges and on-the-run tenors of the four buckets (E1)."""
    return {**BUCKETS, "30y": BUCKET_30}


def in_bucket(years: float, name: str) -> bool:
    """True when ``years`` lies in the bucket (30y closed at 30)."""
    lo, hi, _ = bucket_ranges()[name]
    return lo <= years <= hi if name == "30y" else lo <= years < hi


def excluded_on(lane: Lane, day: date) -> frozenset[str]:
    """On-the-runs and first off-the-runs of every tenor, CTDs and fee > 5 bp names (E2)."""
    out: set[str] = set()
    for tenor in NOMINAL_TENORS:
        out.update(on_the_runs(lane.master, lane.nominal, "nominal", tenor, day)[:2])
    out |= lane.ctds.get(day, frozenset())
    out |= {c for c, fee in lane.fees.get(day, {}).items() if fee > FEE_MAX_BP}
    return frozenset(out)


def reopened_in_month(lane: Lane, day: date) -> frozenset[str]:
    """CUSIPs with a reopening issued in ``day``'s month on or before ``day`` (S4)."""
    start = date(day.year, day.month, 1)
    rows = lane.amounts.loc[
        lane.amounts["reopening"].astype(bool)
        & (lane.amounts["issue_date"] >= start)
        & (lane.amounts["issue_date"] <= day)
    ]
    return frozenset(rows["cusip"].astype(str))


def seasoned_members(lane: Lane, day: date, name: str, excluded: frozenset[str]) -> list[str]:
    """Seasoned, checked, non-excluded nominal CUSIPs of one bucket on ``day`` (E2)."""
    cutoff = day - timedelta(days=SEASONED_DAYS)
    out = []
    for cusip, marks in lane.nominal.items():
        if cusip in excluded or day not in marks.index or cusip not in lane.master.index:
            continue
        row = marks.loc[day]
        if not bool(row["checked"]) or not in_bucket(float(row["years"]), name):
            continue
        if lane.master.loc[cusip, "issue"] < cutoff:
            out.append(cusip)
    return sorted(out)


@dataclass(frozen=True, slots=True, kw_only=True)
class SeasonsSpec:
    """One EOMSEAS-1 variant: buckets traded, member filter, short leg, give-back clock."""

    buckets: tuple[str, ...] = ("2y", "5y", "10y", "30y")
    members: str = "all"  # all | reopened | other
    short: str = "otr"  # otr | future
    giveback: bool = False


def eomseas_positions(lane: Lane, spec: SeasonsSpec) -> tuple[list[Position], Counter[str]]:
    """Bucket pairs of every month-end; weight 1 / (pairs traded that month) (E4)."""
    out: list[Position] = []
    skipped: Counter[str] = Counter()
    for me in month_ends(lane.sessions):
        if spec.giveback and me.after is None:
            skipped["give-back exit after the seal"] += 1
            continue
        excluded = excluded_on(lane, me.entry)
        reopened = reopened_in_month(lane, me.entry)
        month: list[Position] = []
        for name in spec.buckets:
            try:
                month.append(
                    _season_pair(
                        lane, me=me, name=name, excluded=excluded, reopened=reopened, spec=spec
                    )
                )
            except UnpricedError as exc:
                skipped[f"{name}: {exc}"] += 1
        out.extend(replace(p, weight=1.0 / len(month)) for p in month)
    return out, skipped


def _season_pair(
    lane: Lane,
    *,
    me: MonthEnd,
    name: str,
    excluded: frozenset[str],
    reopened: frozenset[str],
    spec: SeasonsSpec,
) -> Position:
    members = seasoned_members(lane, me.entry, name, excluded)
    if spec.members == "reopened":
        members = [c for c in members if c in reopened]
    elif spec.members == "other":
        members = [c for c in members if c not in reopened]
    if len(members) < MIN_MEMBERS:
        msg = "fewer than 3 members"
        raise UnpricedError(msg)
    shares = basket_shares(lane, lane.nominal, members, me.entry)
    legs = [Leg(kind="nominal", name=c, share=float(s), basket=True) for c, s in shares.items()]
    tenor = bucket_ranges()[name][2]
    if spec.short == "future":
        legs.append(Leg(kind="future", name=BUCKET_FUTURE[name], share=-1.0))
    else:
        runs = on_the_runs(lane.master, lane.nominal, "nominal", tenor, me.entry)
        if not runs or not bool(lane.nominal[runs[0]].loc[me.entry, "checked"]):
            msg = "on-the-run unchecked or missing"
            raise UnpricedError(msg)
        legs.append(Leg(kind="nominal", name=runs[0], share=-1.0))
    entry, due = (me.end, me.after) if spec.giveback and me.after else (me.entry, me.end)
    if spec.giveback:
        legs = regiveback(lane, legs, entry)
    return Position(end=me.end, entry=entry, due=due, legs=tuple(legs), tag=name)


def regiveback(lane: Lane, legs: Sequence[Leg], day: date) -> list[Leg]:
    """S3: keep basket members checked at E (shares rescaled to 1); single legs unchanged."""
    kept = [leg for leg in legs if leg.basket and _checked(lane, leg, day)]
    total = sum(leg.share for leg in kept)
    if len(kept) < MIN_MEMBERS or total <= 0:
        msg = "fewer than 3 members checked at E"
        raise UnpricedError(msg)
    return [replace(leg, share=leg.share / total) for leg in kept] + [
        leg for leg in legs if not leg.basket
    ]


def _checked(lane: Lane, leg: Leg, day: date) -> bool:
    marks = _marks_of(lane, leg)
    return day in marks.index and bool(marks.loc[day, "checked"])


# ---------------------------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------------------------


def run_variant(lane: Lane, positions: Sequence[Position]) -> tuple[list[Priced], Counter[str]]:
    """Price every position; unpriced ones are counted by reason."""
    done: list[Priced] = []
    skipped: Counter[str] = Counter()
    for pos in positions:
        try:
            done.append(price(lane, pos))
        except UnpricedError as exc:
            skipped[str(exc)] += 1
    return done, skipped


def ledger(lane: Lane, priced: Sequence[Priced], lo: date, hi: date, mult: float) -> pd.Series:
    """Weighted daily net ledger of events with E in [lo, hi] over the window's sessions."""
    days = [d for d in lane.sessions if lo <= d <= hi]
    out = pd.Series(0.0, index=pd.Index(days))
    for item in priced:
        if not lo <= item.position.end <= hi:
            continue
        net = item.position.weight * (item.gross - mult * item.cost)
        for day, value in zip(item.days, net, strict=True):
            out.loc[day] = out.get(day, 0.0) + float(value)
    return out.sort_index()


def gross_ledger(lane: Lane, priced: Sequence[Priced], lo: date, hi: date) -> pd.Series:
    """Weighted daily gross ledger (cost multiple 0)."""
    return ledger(lane, priced, lo, hi, 0.0)


def per_event(priced: Sequence[Priced], lo: date, hi: date) -> pd.DataFrame:
    """One row per month-end: weighted gross, cost and ZN move over the hold."""
    rows = [
        {
            "end": p.position.end,
            "gross": p.position.weight * float(p.gross.sum()),
            "cost": p.position.weight * float(p.cost.sum()),
            "zn_dy": p.hedge_dy_bp,
            "forced": p.forced,
            "carried": p.carried,
        }
        for p in priced
        if lo <= p.position.end <= hi
    ]
    if not rows:
        return pd.DataFrame(columns=["gross", "cost", "zn_dy", "forced", "carried"])
    frame = pd.DataFrame(rows)
    return frame.groupby("end").agg(
        gross=("gross", "sum"),
        cost=("cost", "sum"),
        zn_dy=("zn_dy", "mean"),
        forced=("forced", "sum"),
        carried=("carried", "sum"),
    )


def iid_t(values: FloatArray) -> float:
    """Mean over its iid standard error."""
    if len(values) < 2 or values.std(ddof=1) == 0:
        return math.nan
    return float(values.mean() / (values.std(ddof=1) / math.sqrt(len(values))))


def correlation(card: pd.Series, ref: pd.Series) -> Json:
    """Full-window and joint-active-day Pearson correlations (C7)."""
    a = card.reindex(ref.index).fillna(0.0)
    full = float(np.corrcoef(a, ref)[0, 1]) if a.std() > 0 and ref.std() > 0 else math.nan
    joint = a.ne(0) & ref.ne(0)
    j = float(np.corrcoef(a[joint], ref[joint])[0, 1]) if joint.sum() >= 20 else math.nan
    return {"full": full, "joint": j, "joint_days": int(joint.sum())}


def window_stats(lane: Lane, priced: Sequence[Priced], lo: date, hi: date) -> Json:
    """Per-event and daily statistics of one window (aggregates only)."""
    ev = per_event(priced, lo, hi)
    if ev.empty:
        return {"events": 0}
    gross = ev["gross"].to_numpy(dtype=float)
    cost = ev["cost"].to_numpy(dtype=float)
    net = gross - cost
    daily = ledger(lane, priced, lo, hi, 1.0)
    stress = ledger(lane, priced, lo, hi, STRESS)
    floor, floor3 = cards.se_floor(daily), cards.se_floor(stress)
    years: dict[int, float] = {}
    for day, value in zip(ev.index, net, strict=True):
        years[day.year] = years.get(day.year, 0.0) + float(value)
    proxy = lane.eom_proxy.reindex(daily.index).fillna(0.0)
    return {
        "events": len(ev),
        "gross_bp_per_event": float(gross.mean()),
        "cost_bp_per_event": float(cost.mean()),
        "net_bp_per_event": float(net.mean()),
        "net3x_bp_per_event": float((gross - STRESS * cost).mean()),
        "gross_over_round_trip": float(gross.mean() / cost.mean()) if cost.mean() > 0 else math.nan,
        "event_t_net": iid_t(net),
        "hit_rate": float((net > 0).mean()),
        "daily_sessions": len(daily),
        "daily_net_mean_bp": floor.mean_bp,
        "t_floor": floor.t,
        "t_floor_3x": floor3.t,
        "net_ex_best5_events_bp": float(np.sort(net)[:-5].mean()) if len(net) > 5 else math.nan,
        "usd_per_year_3k": float(net.sum() * desk_cost.DECISION_K * 1000 / _years(lo, hi)),
        "net_bp_by_year": {str(y): v for y, v in sorted(years.items())},
        "years_positive": f"{sum(v > 0 for v in years.values())}/{len(years)}",
        "eom1_corr": correlation(daily, proxy),
        "forced_exits": int(ev["forced"].sum()),
        "carried_basket_marks": int(ev["carried"].sum()),
    }


def _years(lo: date, hi: date) -> float:
    return ((hi - lo).days + 1) / 365.25


def all_windows(lane: Lane, priced: Sequence[Priced]) -> Json:
    """Statistics for development, its two halves, validation and recent."""
    out = {name: window_stats(lane, priced, lo, hi) for name, (lo, hi) in WINDOWS.items()}
    for name, (lo, hi) in SUBPERIODS.items():
        out[f"development_{name}"] = window_stats(lane, priced, lo, hi)
    return out


def hedge_diagnostics(lane: Lane, hedged: Sequence[Priced], bare: Sequence[Priced]) -> Json:
    """T6: hedge betas and residual nominal betas (per event and daily), by window."""
    out: Json = {}
    for name, (lo, hi) in WINDOWS.items():
        betas = np.asarray(
            [p.position.beta[0] for p in hedged if lo <= p.position.end <= hi], dtype=float
        )
        ev, ev0 = per_event(hedged, lo, hi), per_event(bare, lo, hi)
        g = gross_ledger(lane, hedged, lo, hi)
        dy = lane.fut_dy["ZN"].reindex(g.index)
        active = g.ne(0) & dy.notna()
        out[name] = {
            "beta_mean": float(betas.mean()) if len(betas) else math.nan,
            "beta_sd": float(betas.std(ddof=1)) if len(betas) > 1 else math.nan,
            "beta_min_max": [float(betas.min()), float(betas.max())] if len(betas) else [],
            "residual_beta_event": _slope(ev),
            "unhedged_beta_event": _slope(ev0),
            "residual_beta_daily": (
                float(ols(g[active].to_numpy(), dy[active].to_numpy()[:, None])[0])
                if active.sum() > 10
                else math.nan
            ),
        }
    return out


def accrual_bp(lane: Lane, item: Priced) -> float:
    """Index-ratio part of the TIPS leg (prior real dirty x ratio change / entry DV01), bp."""
    leg = item.position.legs[0]
    marks = lane.tips[leg.name].reindex(list(item.days))
    real_dirty = (marks["eod_px"].ffill() + marks["accrued"]).to_numpy(dtype=float)
    ratio = marks["ratio"].to_numpy(dtype=float)
    dv01 = float(marks["dv01"].iloc[0])
    return float((real_dirty[:-1] * np.diff(ratio)).sum() / dv01)


def accrual_diagnostic(lane: Lane, priced: Sequence[Priced]) -> Json:
    """Mean index-ratio accrual per H1 event by window (part of gross; never deciding)."""
    out: Json = {}
    for name, (lo, hi) in WINDOWS.items():
        values = [accrual_bp(lane, p) for p in priced if lo <= p.position.end <= hi]
        out[name] = float(np.mean(values)) if values else math.nan
    return out


def _slope(ev: pd.DataFrame) -> Json:
    ok = ev.dropna(subset=["zn_dy"])
    if len(ok) < 10:
        return {"slope": math.nan, "t": math.nan, "n": len(ok)}
    x, y = ok["zn_dy"].to_numpy(dtype=float), ok["gross"].to_numpy(dtype=float)
    slope = float(ols(y, x[:, None])[0])
    resid = y - (y.mean() + slope * (x - x.mean()))
    se = math.sqrt(float((resid**2).sum()) / (len(x) - 2) / float(((x - x.mean()) ** 2).sum()))
    return {"slope": slope, "t": slope / se if se > 0 else math.nan, "n": len(ok)}


def pass_rule(stats: Mapping[str, Json], *, corr_gate: bool) -> Json:
    """C6 gates on the H1 statistics."""
    dev, val, rec = stats["development"], stats["validation"], stats["recent"]
    gates = {
        "dev_t_floor_ge_2": bool(dev["t_floor"] >= T_MIN),
        "dev_gross_ge_3x_round_trip": bool(dev["gross_over_round_trip"] >= GROSS_MULT),
        "validation_net_pos": bool(val.get("net_bp_per_event", -1.0) > 0),
        "recent_net_pos": bool(rec.get("net_bp_per_event", -1.0) > 0),
        "dev_net_3x_cost_pos": bool(dev["net3x_bp_per_event"] > 0),
    }
    if corr_gate:
        gates["dev_abs_eom1_corr_lt_0_3"] = bool(abs(dev["eom1_corr"]["full"]) < CORR_MAX)
    return gates | {"pass": all(gates.values())}


# ---------------------------------------------------------------------------------------------
# Runs
# ---------------------------------------------------------------------------------------------


def chains_for(lane: Lane) -> Chains:
    """T4 daily change series: on-the-run TIPS of each tenor, ZN and ZF yield changes."""
    return Chains(
        tips={t: chain_changes(lane, "tips", t) for t in (5, 10, 30)},
        zn=lane.fut_dy["ZN"],
        zf=lane.fut_dy["ZF"],
    )


def tipseom(lane: Lane) -> tuple[Json, dict[str, list[Priced]]]:
    """Every TIPSEOM-1 variant, priced and summarised."""
    chains = chains_for(lane)
    built: dict[str, tuple[list[Position], Counter[str]]] = {
        "H1": tipseom_positions(lane, chains, 10),
        "S1-5y": tipseom_positions(lane, chains, 5),
        "S1-30y": tipseom_positions(lane, chains, 30),
        "S2": tips_basket_positions(lane, chains),
        "S4": tipseom_positions(lane, chains, 10, giveback=True),
        "S5": tipseom_positions(lane, chains, 10, hedge="none"),
        "S6": tipseom_positions(lane, chains, 10, hedge="cash"),
    }
    h1 = built["H1"][0]
    flags = lane.tips_settles
    built["S3-new"] = ([p for p in h1 if flags[p.end] and not any(flags[p.end])], Counter())
    built["S3-reopen"] = ([p for p in h1 if flags[p.end] and all(flags[p.end])], Counter())
    built["S3-none"] = ([p for p in h1 if not flags[p.end]], Counter())
    return summarise(lane, built)


def eomseas(lane: Lane) -> tuple[Json, dict[str, list[Priced]]]:
    """Every EOMSEAS-1 variant, priced and summarised."""
    specs = {
        "H1": SeasonsSpec(),
        **{f"S1-{b}": SeasonsSpec(buckets=(b,)) for b in ("2y", "5y", "10y", "30y")},
        "S3": SeasonsSpec(giveback=True),
        "S4-reopened": SeasonsSpec(members="reopened"),
        "S4-other": SeasonsSpec(members="other"),
        "S5": SeasonsSpec(short="future"),
    }
    built = {name: eomseas_positions(lane, spec) for name, spec in specs.items()}
    h1 = built["H1"][0]
    built["S2-quarter"] = ([p for p in h1 if p.end.month % 3 == 0], Counter())
    built["S2-other"] = ([p for p in h1 if p.end.month % 3 != 0], Counter())
    return summarise(lane, built)


def summarise(
    lane: Lane, built: Mapping[str, tuple[list[Position], Counter[str]]]
) -> tuple[Json, dict[str, list[Priced]]]:
    """Price each variant and collect its window statistics and skip reasons."""
    results: Json = {}
    priced_all: dict[str, list[Priced]] = {}
    for name, (positions, skipped) in built.items():
        priced, unpriced = run_variant(lane, positions)
        priced_all[name] = priced
        results[name] = {
            "windows": all_windows(lane, priced),
            "not_built": dict(skipped),
            "not_priced": dict(unpriced),
        }
    return results, priced_all


def data_rulings(lane: Lane) -> Json:
    """Census facts behind the data rulings (counts only)."""
    ends = month_ends(lane.sessions)
    by_window: dict[str, Counter[str]] = {}
    for me in ends:
        flags = lane.tips_settles[me.end]
        label = "none" if not flags else "new" if not any(flags) else "reopen"
        by_window.setdefault(window_of(me.end), Counter())[label] += 1
        if SUBPERIODS["2011_2017"][0] <= me.end <= SUBPERIODS["2018_2020"][1]:
            by_window.setdefault("scout_span_2011_07_2020_12", Counter())[label] += 1
    early_entries = sum(me.entry in lane.early for me in ends)
    early_exits = sum(me.end in lane.early for me in ends)
    return {
        "tips_settling_on_E": {k: dict(v) for k, v in by_window.items()},
        "entries_on_early_close": early_entries,
        "exits_on_early_close": early_exits,
        **{k: v for k, v in lane.census.items() if not k.startswith("_")},
    }


def code_hash() -> str:
    """SHA-256 of this script."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


TRIAL_METRICS: Final = (
    ("events", "events", "count"),
    ("gross_bp_per_event", "gross_bp_per_event", "bp"),
    ("cost_bp_per_event", "round_trip_bp_per_event", "bp"),
    ("net_bp_per_event", "net_bp_per_event", "bp"),
    ("net3x_bp_per_event", "net_bp_per_event_3x_cost", "bp"),
    ("gross_over_round_trip", "gross_over_round_trip", "ratio"),
    ("t_floor", "t_floor_daily", "t"),
    ("t_floor_3x", "t_floor_daily_3x_cost", "t"),
    ("event_t_net", "t_event_net", "t"),
    ("hit_rate", "hit_rate", "share"),
)


def trial_rows(card: str, results: Json, code: str) -> list[Json]:
    """trials.jsonl rows (schema of L0/claude/b40a) for every variant and window."""
    rows = []
    for variant, res in results.items():
        cid = f"{card}/{variant}/b42c"
        for sample in WINDOWS:
            stats = res["windows"][sample]
            note = (
                f"L0 batch 42 screen C (Claude); rulings in L0/claude/b42c/run_b42c.py | {sample}"
            )
            if sample == "development":
                note += " = 2011-07..2020-12 (presample + cash development)"
            for key, metric, unit in TRIAL_METRICS:
                value = stats.get(key, math.nan) if stats.get("events") else math.nan
                rows.append(
                    _row(cid, sample, metric, value, unit, stats=stats, code=code, note=note)
                )
            corr = stats.get("eom1_corr", {}).get("full", math.nan)
            rows.append(
                _row(
                    cid, sample, "eom1_corr_daily", corr, "corr", stats=stats, code=code, note=note
                )
            )
            if sample == "development":
                for half in SUBPERIODS:
                    sub = res["windows"][f"development_{half}"]
                    for key in ("net_bp_per_event", "t_floor"):
                        value = sub.get(key, math.nan) if sub.get("events") else math.nan
                        unit = "bp" if key.endswith("event") else "t"
                        rows.append(
                            _row(
                                cid,
                                sample,
                                f"{key}_{half}",
                                value,
                                unit,
                                stats=sub,
                                code=code,
                                note=note,
                            )
                        )
    return rows


def _row(
    cid: str,
    sample: str,
    metric: str,
    value: Any,
    unit: str,
    *,
    stats: Json,
    code: str,
    note: str,
) -> Json:
    number = float(value) if value is not None else math.nan
    return {
        "candidate_id": cid,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": round(number, 6) if math.isfinite(number) else None,
        "unit": unit,
        "n_obs": int(stats.get("events", 0)),
        "cost_id": COST_ID,
        "code": code,
        "status": "ok" if stats.get("events") else "empty",
        "note": note,
    }


def clean(value: Any) -> Any:
    """JSON-safe copy: NaN to None, numpy scalars to Python."""
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [clean(v) for v in value]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def main() -> None:
    """Load, price every variant once, write results.json and trials.jsonl, print aggregates."""
    lane = load_lane()
    code = code_hash()
    tips_res, tips_priced = tipseom(lane)
    seas_res, _ = eomseas(lane)
    tips_res["H1"]["hedge"] = hedge_diagnostics(lane, tips_priced["H1"], tips_priced["S5"])
    tips_res["H1"]["index_ratio_accrual_bp_per_event"] = accrual_diagnostic(lane, tips_priced["H1"])
    verdicts = {
        "TIPSEOM-1": pass_rule(tips_res["H1"]["windows"], corr_gate=True),
        "EOMSEAS-1": pass_rule(seas_res["H1"]["windows"], corr_gate=False),
    }
    payload = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code,
        "preregistration": "research/signals/L0/batch_2026-12-09_b42_breadth.md",
        "windows": {k: [str(a), str(b)] for k, (a, b) in (WINDOWS | SUBPERIODS).items()},
        "data": data_rulings(lane),
        "citations": list(CITATIONS),
        "verdicts": verdicts,
        "TIPSEOM-1": tips_res,
        "EOMSEAS-1": seas_res,
    }
    (OUT / "results.json").write_text(
        json.dumps(clean(payload), indent=1, sort_keys=False) + "\n", encoding="utf-8"
    )
    rows = trial_rows("TIPSEOM-1", tips_res, code) + trial_rows("EOMSEAS-1", seas_res, code)
    (OUT / "trials.jsonl").write_text(
        "".join(json.dumps(clean(r)) + "\n" for r in rows), encoding="utf-8"
    )
    for card, res in (("TIPSEOM-1", tips_res), ("EOMSEAS-1", seas_res)):
        for name in WINDOWS | {f"development_{h}": None for h in SUBPERIODS}:
            s = res["H1"]["windows"][name]
            sys.stdout.write(
                f"{card} H1 {name}: n={s.get('events')} net={s.get('net_bp_per_event', 0):.3f} "
                f"t={s.get('t_floor', math.nan):.2f}\n"
            )
    sys.stdout.write(json.dumps(clean(verdicts)) + "\n")


if __name__ == "__main__":
    main()
