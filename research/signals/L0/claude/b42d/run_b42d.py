# ruff: noqa: PLR0912, PLR0915, PLR0917
"""L0 batch 42 screen D: TIPSEOM-1 and EOMSEAS-1 (month-end cash cards), independent build.

Binding pre-registration: ``research/signals/L0/batch_2026-12-09_b42_breadth.md``; card texts in
``research/ideas/round42_2026-12-09/SCOUT_FLOWS.md`` (cards 1 and 2, H1 and secondaries as written).
Windows: development 2011-07-01..2020-12-31 (the cash pre-sample 2011-07..2017-12 plus cash
development 2018-2020, also reported apart), validation 2021-2022, recent 2023-2024. Nothing dated
2025-01-01 or later is read: every loader filters before use and ``check_seal`` asserts it.

Run from the worktree root (one stage)::

    uv run --locked python research/signals/L0/claude/b42d/run_b42d.py

Writes ``results.json`` and ``trials.jsonl`` next to this file: aggregates only, no price level, no
desk-cost parameter. The rulings below were written before any return was computed.
"""

import calendar
import csv
import hashlib
import json
import math
import sys
import tempfile
from bisect import bisect_right
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from functools import cache
from pathlib import Path
from typing import Final

import duckdb
import numpy as np
import pandas as pd
from numpy.typing import NDArray

from ustalpha.cashrv import financing, windows
from ustalpha.cashrv.cards import se_floor
from ustalpha.cashrv.curve import CASH_BUCKETS, cash_bucket, excluded_issues
from ustalpha.cashrv.marks import _published_par_curve
from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.data import cash
from ustalpha.data.basis import BASIS_PATH, deliverable_basket
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series
from ustalpha.screen.marks import treasury_marks

type FloatArray = NDArray[np.float64]
type Json = dict[str, object]

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r1-20261209"
TAG: Final = "b42d"
COST_ID: Final = "desk-v1"
SEAL: Final = date(2025, 1, 1)
LAST_DAY: Final = date(2024, 12, 31)
LOOKBACK_START: Final = date(2010, 6, 8)  # first futures panel session; beta lookback only
FIRST_MONTH: Final = date(2011, 7, 1)
NY: Final = windows.NY
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2011, 7, 1), date(2020, 12, 31)),
    "validation": (date(2021, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
SUBWINDOWS: Final[dict[str, tuple[date, date]]] = {
    "dev_2011_2017": (date(2011, 7, 1), date(2017, 12, 31)),
    "dev_2018_2020": (date(2018, 1, 1), date(2020, 12, 31)),
}
LEAD: Final = 3
GIVEBACK: Final = 3
BETA_SESSIONS: Final = 250
BETA_MIN_PAIRS: Final = 40  # FedInvest history starts 2011-05-02 (see T1)
MARK_FIRST: Final = time(8, 20)
MARK_LAST: Final = time(15, 29)  # bar start; its close is 15:30:00 New York
FEE_LIMIT_BP: Final = 5.0
SEASONED_DAYS: Final = 365
CTD_PROXY_K: Final = 2
CTD_LOOKBACK: Final = 4
TN_START: Final = date(2016, 1, 11)
BUYBACK_FROM: Final = date(2024, 5, 1)
STRESS: Final = 3.0
CORR_LIMIT: Final = 0.3
NOMINAL: Final = ("MARKET BASED NOTE", "MARKET BASED BOND")
FUT_ROOTS: Final = ("ZT", "ZF", "ZN", "ZB")
CTD_ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
BUCKETS: Final[dict[int, tuple[float, float]]] = {
    2: (1.5, 3.5),
    5: (3.5, 7.0),
    10: (7.0, 12.0),
    30: (15.0, 30.0),
}
BUCKET_FUTURE: Final = {2: "ZT", 5: "ZF", 10: "ZN", 30: "ZB"}
MONTH_CODES: Final = {"H": 3, "M": 6, "U": 9, "Z": 12}
CPI_PATH: Final = DATA_DIR / "macro" / "cpiaucns.csv"
CPI_RELEASES: Final = CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv"
BUYBACKS: Final = DATA_DIR / "ops" / "tsy_buybacks.csv"
ROLLS: Final = DATA_DIR / "ref" / "v1" / "rolls_volume.parquet"
NORM: Final = DATA_DIR / "norm" / "v1" / "ohlcv-1m"
DAYS_PER_YEAR: Final = 365.25

RULINGS: Final = (
    "R1 Seal and sources. FedInvest prices 2011-05-02..2024-12-31 (cash.prices, year partitions "
    "to 2024; dates before 2011-07-01 only for the beta lookback), auctions with auction_date < "
    "2025-01-01, the master with first_auction_date < 2025-01-01, CPI-U NSA months released "
    "before 2025-01-01, EFFR/SOFR and SOMA lending through cashrv.financing per cash window "
    "(presample, development, validation, recent), ZT/ZF/ZN/ZB one-minute bars and rolls_volume "
    "rows with session_date <= 2024-12-31, basis/v1 CTDs 2018-2024, buyback operations dated "
    "2024-05-01..2024-12-31. check_seal asserts every loaded date < 2025-01-01.",
    "R2 Calendar. Sessions are FedInvest price dates. E = the last session of a calendar month, "
    "E-k = k sessions earlier. Events: every month 2011-07..2024-12; an event belongs to the "
    "window of E. T+1 settlement on the bond calendar (cashrv.windows.market_closures per "
    "window; before 2011-07-01, weekdays without a FedInvest price). An event with a Treasury "
    "buyback operation on any session of its hold is dropped (batch rule: OPS-1 footprint).",
    "R3 Cash accounting. Execution at eod_px. Invoice per 100 face = (clean + accrued) x index "
    "ratio (1 for nominals). Cumulative leg P&L = invoice change + coupons with a coupon date "
    "inside the settlement interval (TIPS: real half-coupon x index ratio of the coupon date) - "
    "entry invoice x overnight rate (ACT/360; EFFR before 2018-04-02, SOFR after; the short "
    "leg earns it). A missing eod_px inside the hold carries the clean price forward (accrual "
    "and index ratio still move); a leg without an entry eod_px is not formed. P&L is in bp of "
    "yield per unit of the leg's entry DV01 (TIPS: real DV01 x index ratio).",
    "R4 TIPS index ratio (31 CFR 356 App. B): reference CPI on day d of month m = CPI(m-3) + "
    "(d-1)/D x (CPI(m-2) - CPI(m-3)), rounded to 5 decimals; ratio = ref CPI(settlement) / ref "
    "CPI(original dated date), rounded to 5 decimals. The run asserts that every CPI month "
    "used up to the exit settlement was released (BLS 08:30 calendar; before 2009-11, the 15th"
    " of the next month) before the entry session's 15:30. Amended at the first run, before any "
    "return was read: the 2013 shutdown delayed the September 2013 CPI to 2013-10-30, after the "
    "October 2013 entry; the ratio is accounting, not a signal input, so such holds are kept "
    "with the realized ratio and counted.",
    "R5 Futures. 15:30 mark of a contract on a session = close of its last outright one-minute"
    " bar starting 08:20..15:29 New York (norm/v1 ohlcv-1m; on early closes the last bar "
    "before the close). The hedge contract is rolls_volume's front on the entry session and is "
    "held to the exit (no roll inside a hold). Futures DV01 = RISK-1 synthetic CTD DV01 "
    "(risk.dv01.futures_dv01_bp_series, published GSW curve) of the entry session; contracts "
    "short = share x USD 3k / DV01, fixed. Beta inputs: front-contract same-contract changes "
    "between consecutive FedInvest sessions (contract = front of the earlier session) over "
    "that session's DV01.",
    "R6 Costs. desk-v1 (ustalpha.eval.desk_cost) per order at USD 3k x share, the size clipped "
    "into the fitted range (counted); cost in bp of the main unit = share x per-order cost. "
    "TIPS orders use the nominal cash bucket of their real modified duration (cash_bucket of "
    "the duration in years); a basket is one USD 3k ticket at the DV01-weighted per-order cost "
    "of its CUSIPs' buckets; futures use their root. Round trip = entry + exit of every leg. "
    "Stress: every order at 3x.",
    "R7 Statistics. Daily net = sum of the day's trade P&L (cumulative-mark differences, costs "
    "on entry and exit sessions) over every FedInvest session of the window (flat days "
    "included); floored t = mean / max(iid, NW10, NW21) SE (cashrv.cards.se_floor). EOM-1 "
    "proxy = long ZN at its 15:00 mark from E-3 to E (screen.marks.treasury_marks long_ret_bp,"
    " summed into FedInvest sessions); correlation over all sessions of the window.",
    "T1 TIPSEOM-1 H1. On-the-run 10-year TIPS as of E-3 = the latest new (not reopened) TIPS "
    "of 10-year original term with issue date <= E-3 and an eod_px on E-3. Long USD 3k real "
    "DV01 at eod_px E-3, exit eod_px E. Hedge: short ZN (R5) of beta x real DV01. Beta = OLS "
    "slope (with intercept) of daily on-the-run 10-year real-yield changes (each change on one "
    "CUSIP: the on-the-run of the earlier session) on ZN yield changes over the 250 FedInvest "
    "sessions ending E-4. FedInvest history starts 2011-05-02 (one stray 2010-01 week aside, "
    "before the lookback start), so events before about 2012-05 use every change since then "
    "with at least 40 valid pairs (counted as short_history). Residual nominal beta = slope of the "
    "hedged daily gross on the ZN long daily return over hold days (pooled), reported with the "
    "unhedged slope.",
    "T2 TIPSEOM-1 secondaries (reported, never deciding). S1: the 5- and 30-year on-the-run "
    "TIPS, same rule each (ZN hedge, own chain). S2: market-value-weighted basket (outstanding "
    "x invoice) of all TIPS with >= 1 year left and an eod_px on E-3, DV01 allocated by weight,"
    " hedged with ZF and ZN by a two-regressor OLS of the basket's weighted real-yield change on"
    " ZF and ZN yield changes (same window). S3: H1 split by the TIPS auction settling in E's "
    "month: new issue vs reopening. S4: the H1 position (same CUSIP and beta) held from E to "
    "E+3. S5: the unhedged TIPS leg. S6: hedge with the nominal non-callable CUSIP of nearest "
    "maturity that has >= 40 valid pairs, beta = slope of the H1 real-yield chain on that "
    "CUSIP's own yield changes; it earns GC on the short.",
    "E1 EOMSEAS-1 H1. Buckets by remaining maturity at E-3 (years = days / 365.25): 2 "
    "[1.5,3.5), 5 [3.5,7), 10 [7,12), 30 [15,30]. Long: market-value-weighted (outstanding x "
    "invoice) basket of nominal non-callable notes and bonds with an eod_px on E-3, original "
    "issue date more than 365 days before E-3; excluded: current on-the-runs, first "
    "off-the-runs and when-issued (cashrv.curve.excluded_issues), front/next CTDs (E3), CUSIPs "
    "with a SOMA lending fee > 5 bp in an operation on E-3 published by 15:30, bills, TIPS, "
    "FRNs. Short: the bucket's on-the-run (latest new 2-, 5-, 10-, 30-year issue with issue "
    "date <= E-3 and an eod_px on E-3) at equal DV01. USD 3k DV01 a leg; both legs at GC. "
    "Event P&L = mean over the formed buckets (bp per USD 3k pair); daily series likewise.",
    "E2 EOMSEAS-1 secondaries. S1: each bucket alone. S2: quarter-end months vs others. S3: the "
    "H1 positions held from E to E+3. S4: within each bucket, seasoned CUSIPs with a reopening "
    "settling in (previous E, E] vs the other seasoned CUSIPs, each against the on-the-run. S5:"
    " hedge with the bucket's future (ZT, ZF, ZN, ZB) at 15:30 at equal DV01. Diagnostic: the "
    "short on-the-run charged its E-3 SOMA lending fee over the hold (specials proxy).",
    "E3 CTDs. basis/v1 holds CTDs only from 2018. Proxy (all windows): for ZT, ZF, ZN, TN "
    "(from 2016-01-11), ZB and UB, rolls_volume's front contract on E-3 and the next quarterly "
    "contract, the two deliverables with the earliest CF term end issued by E-3 (with yields "
    "under 6% the CTD is the shortest deliverable). From 2018 the basis/v1 survey CTDs (front "
    "and next, E-3 and the four sessions before) are added. Proxy coverage of basis/v1 CTDs is "
    "reported.",
)


class SealError(ValueError):
    """A date on or after the 2025-01-01 seal was loaded."""


def check_seal(days: Iterable[date | pd.Timestamp | np.datetime64], what: str) -> None:
    """Raise when any loaded date is on or after the seal."""
    values = pd.DatetimeIndex(pd.to_datetime(pd.Index(list(days))))
    if values.tz is not None:
        values = values.tz_convert(NY).tz_localize(None)
    if len(values) and values.max() >= pd.Timestamp(SEAL):
        msg = f"{what}: a date on or after {SEAL} was loaded"
        raise SealError(msg)


# --------------------------------------------------------------------------------------------
# Calendar and events
# --------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    """One month-end: the session indices of E-3 and E."""

    month: date
    entry: int
    exit: int


def month_end_events(sessions: Sequence[date], first: date, last: date) -> list[Event]:
    """E = last session of each month in [first, last]; entry = E-3 sessions."""
    out: list[Event] = []
    by_month: dict[date, int] = {}
    for i, day in enumerate(sessions):
        by_month[day.replace(day=1)] = i
    for month, i_e in sorted(by_month.items()):
        if first <= month <= last and i_e - LEAD >= 0:
            out.append(Event(month=month, entry=i_e - LEAD, exit=i_e))
    return out


def window_of(day: date) -> str:
    """The sample window of a date."""
    for name, (lo, hi) in WINDOWS.items():
        if lo <= day <= hi:
            return name
    msg = f"{day} is outside every window"
    raise ValueError(msg)


# --------------------------------------------------------------------------------------------
# CPI and the index ratio
# --------------------------------------------------------------------------------------------


def month_key(day: date) -> int:
    """Months since year 0."""
    return day.year * 12 + day.month - 1


def ny_at(day: date, hour: int, minute: int = 0) -> pd.Timestamp:
    """New York wall time as UTC."""
    return pd.Timestamp(datetime.combine(day, time(hour, minute)), tz=NY).tz_convert("UTC")


@dataclass(frozen=True, slots=True, kw_only=True)
class Cpi:
    """CPI-U NSA levels and release times keyed by month."""

    level: Mapping[int, float]
    released: Mapping[int, pd.Timestamp]


def load_cpi() -> Cpi:
    """CPI months released before the seal (BLS calendar; 15th of next month before 2009-11)."""
    releases: dict[int, pd.Timestamp] = {}
    with CPI_RELEASES.open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            if row["event"] != "cpi":
                continue
            day = date.fromisoformat(row["date"])
            if day >= SEAL:
                continue
            hour, minute = (int(x) for x in row["time_et"].split(":"))
            releases[month_key(day) - 1] = ny_at(day, hour, minute)
    first_listed = min(releases)
    level: dict[int, float] = {}
    released: dict[int, pd.Timestamp] = {}
    with CPI_PATH.open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            key = month_key(date.fromisoformat(row["observation_date"]))
            at = releases.get(key)
            if at is None:
                if key >= first_listed:
                    break  # not released before the seal
                nxt = date(key // 12, key % 12 + 1, 1) + timedelta(days=32)
                at = ny_at(nxt.replace(day=15), 8, 30)
            level[key], released[key] = float(row["CPIAUCNS"]), at
    check_seal([t.tz_convert(NY).date() for t in released.values()], "CPI releases")
    return Cpi(level=level, released=released)


def reference_cpi(day: date, level: Mapping[int, float]) -> float:
    """Treasury's daily reference CPI with the three-month lag, rounded to 5 decimals."""
    key = month_key(day)
    lo, hi = level[key - 3], level[key - 2]
    days = calendar.monthrange(day.year, day.month)[1]
    return round(lo + (day.day - 1) / days * (hi - lo), 5)


# --------------------------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Grid:
    """Session-by-CUSIP arrays (rows = sessions, columns = CUSIPs)."""

    cusips: tuple[str, ...]
    col: Mapping[str, int]
    clean: FloatArray
    accrued: FloatArray
    ratio: FloatArray
    prev_cpn: NDArray[np.int64]
    cpn_cash: FloatArray
    yld_bp: FloatArray
    dv01: FloatArray
    duration: FloatArray
    years: FloatArray


@dataclass(frozen=True, slots=True, kw_only=True)
class Futures:
    """15:30 marks of every contract of one root, its front and its DV01 per session."""

    px: pd.DataFrame  # index session position, columns instrument_id
    early: pd.DataFrame  # mark taken before 14:59 (bool), same shape
    front: NDArray[np.int64]
    symbol: tuple[str, ...]
    dv01_bp: FloatArray


@dataclass(frozen=True, slots=True, kw_only=True)
class Lane:
    """Everything the cards need."""

    sessions: tuple[date, ...]
    pos: Mapping[date, int]
    settle: tuple[date, ...]
    cum_rate: pd.Series  # calendar day -> cumulative overnight fraction from the first night
    grid: Grid
    kind: Mapping[str, str]  # cusip -> "tips" | "nominal"
    tips: pd.DataFrame  # one row per TIPS CUSIP
    nominal: pd.DataFrame  # one row per nominal CUSIP
    auctions: pd.DataFrame
    securities: pd.DataFrame
    futures: Mapping[str, Futures]
    fees: pd.DataFrame  # date, cusip, fee_bp (published by 15:30)
    ctd_basis: pd.DataFrame  # session_date, ctd_cusip
    buyback_days: frozenset[date]
    eom_proxy: FloatArray
    zn_dy_bp: FloatArray
    costs: Mapping[str, desk_cost.DeskCost] = field(repr=False)
    cpi: Cpi = field(repr=False)


def _sessions_and_prices() -> tuple[tuple[date, ...], pd.DataFrame]:
    frame = cash.prices(LOOKBACK_START, LAST_DAY)
    check_seal(frame["date"], "FedInvest")
    keep = frame["type_raw"].eq("TIPS") | (
        frame["type_raw"].isin(NOMINAL) & frame["call_date"].isna()
    )
    sessions = tuple(pd.DatetimeIndex(frame["date"].unique()).sort_values().date)
    frame = frame.loc[keep & frame["security_type"].isin(["tips", "note", "bond"])]
    return sessions, frame.assign(date=pd.DatetimeIndex(frame["date"]).date)


def _settlement(sessions: Sequence[date]) -> tuple[date, ...]:
    holidays: set[date] = set()
    for sample in ("presample", "development", "validation", "recent"):
        holidays |= windows.market_closures(sample)
    have = set(sessions)
    day = LOOKBACK_START
    while day < FIRST_MONTH:
        if day.weekday() < 5 and day not in have:
            holidays.add(day)
        day += timedelta(days=1)
    return tuple(windows.settle_days(sessions, holidays).date)


def _cum_rate(settle: Sequence[date]) -> pd.Series:
    rates = pd.concat(
        [
            financing.read_rates(sample=s)
            for s in ("presample", "development", "validation", "recent")
        ],
        ignore_index=True,
    ).drop_duplicates(["date", "rate_type"])
    check_seal(rates["date"], "rates")
    before = rates["date"].lt(pd.Timestamp(financing.SOFR_START, tz="UTC"))
    keep = (rates["rate_type"].eq("EFFR") & before) | (rates["rate_type"].eq("SOFR") & ~before)
    use = rates.loc[keep].assign(day=lambda f: pd.DatetimeIndex(f["date"]).date)
    use = use.set_index(pd.DatetimeIndex(use["day"]))["rate_pct"].sort_index()
    grid = pd.date_range(FIRST_MONTH - timedelta(days=10), max(settle) + timedelta(days=1))
    nightly = use.reindex(grid, method="ffill", tolerance=pd.Timedelta(days=4))
    frac = (nightly / 36_000).fillna(0.0)
    if nightly.loc[pd.Timestamp(FIRST_MONTH) :].isna().any():
        msg = "Missing overnight rate inside the screen"
        raise ValueError(msg)
    # C(d) = sum of nights strictly before d, so nights [a, b) cost C(b) - C(a).
    return pd.Series(np.r_[0.0, np.cumsum(frac.to_numpy())[:-1]], index=grid.date)


def _securities() -> tuple[pd.DataFrame, pd.DataFrame]:
    auctions = cash.auctions()
    auctions = auctions.loc[auctions["auction_date"].lt(pd.Timestamp(SEAL))]
    master = cash.securities()
    master = master.loc[master["first_auction_date"].lt(pd.Timestamp(SEAL))]
    check_seal(auctions["auction_date"], "auctions")
    return auctions.reset_index(drop=True), master.reset_index(drop=True)


def _tips_table(auctions: pd.DataFrame, cpi: Cpi) -> pd.DataFrame:
    tips = auctions.loc[auctions["security_type"].eq("tips")].sort_values("auction_date")
    first = tips.drop_duplicates("cusip")
    dated = first["original_dated_date"].fillna(first["dated_date"])
    return pd.DataFrame(
        {
            "cusip": first["cusip"].to_numpy(dtype=str),
            "tenor": first["term_years"].round().astype(int).to_numpy(),
            "issue_date": pd.DatetimeIndex(first["issue_date"]).date,
            "maturity": pd.DatetimeIndex(first["maturity"]).date,
            "coupon_pct": first["coupon_pct"].to_numpy(dtype=float),
            "base_cpi": [reference_cpi(d.date(), cpi.level) for d in pd.DatetimeIndex(dated)],
        }
    ).set_index("cusip")


def _nominal_table(auctions: pd.DataFrame, master: pd.DataFrame) -> pd.DataFrame:
    new = auctions.loc[
        auctions["security_type"].isin(["note", "bond"])
        & ~auctions["reopening"].astype(bool)
        & ~auctions["cash_management_bill"].astype(bool)
    ].sort_values(["issue_date", "cusip"])
    first = new.drop_duplicates("cusip").set_index("cusip")
    frame = master.loc[master["security_type"].isin(["note", "bond"])].set_index("cusip")
    tenor = first["term_years"].round().reindex(frame.index)
    return pd.DataFrame(
        {
            "issue_date": pd.DatetimeIndex(frame["issue_date"]).date,
            "maturity": pd.DatetimeIndex(frame["maturity"]).date,
            "tenor": tenor.to_numpy(),
            "new_issue_date": pd.DatetimeIndex(first["issue_date"].reindex(frame.index)).date,
        },
        index=frame.index,
    )


def build_grid(
    prices: pd.DataFrame,
    sessions: Sequence[date],
    settle: Sequence[date],
    tips: pd.DataFrame,
    cpi: Cpi,
) -> Grid:
    """Clean prices, accrual, index ratios, coupons, yields and DV01 per session and CUSIP."""
    terms = prices.drop_duplicates("cusip").set_index("cusip")[["coupon_pct", "maturity"]]
    cusips = tuple(sorted(terms.index))
    terms = terms.loc[list(cusips)]
    col = {c: j for j, c in enumerate(cusips)}
    n, m = len(sessions), len(cusips)
    row = {d: i for i, d in enumerate(sessions)}
    clean = np.full((n, m), np.nan)
    ri = prices["date"].map(row).to_numpy(dtype=int)
    ci = prices["cusip"].map(col).to_numpy(dtype=int)
    px = prices["eod_px"].to_numpy(dtype=float)
    clean[ri, ci] = np.where(px > 0, px, np.nan)
    stl = np.repeat(np.asarray(settle, dtype="datetime64[D]")[:, None], m, axis=1).ravel()
    mat = np.tile(terms["maturity"].to_numpy(dtype="datetime64[D]"), n)
    cpn = np.tile(terms["coupon_pct"].to_numpy(dtype=float), n)
    alive = stl < mat
    prev = np.zeros(n * m, dtype="datetime64[D]")
    nxt = np.zeros(n * m, dtype="datetime64[D]")
    p, q, _ = cash.coupon_period(stl[alive], mat[alive])
    prev[alive], nxt[alive] = p, q
    accrued = np.where(
        alive, cpn / 2 * (stl - prev).astype(float) / np.maximum((nxt - prev).astype(float), 1), 0
    )
    ratio = np.ones((n, m))
    cpn_ratio = np.ones((n, m))
    ref = {d: reference_cpi(d, cpi.level) for d in set(settle)}
    tips_cols = [col[c] for c in cusips if c in tips.index]
    prev2 = prev.reshape(n, m)
    for j in tips_cols:
        base = float(tips.loc[cusips[j], "base_cpi"])
        ratio[:, j] = [round(ref[d] / base, 5) for d in settle]
        pc = pd.DatetimeIndex(prev2[:, j]).date
        cache_: dict[date, float] = {}
        cpn_ratio[:, j] = [
            cache_.setdefault(d, round(reference_cpi(d, cpi.level) / base, 5))
            if d.year > 1990
            else np.nan
            for d in pc
        ]
    flat_clean = clean.ravel()
    yld = cash.yield_from_price(flat_clean, cpn, mat, stl)
    up = cash.price_from_yield(yld - 0.01, cpn, mat, stl)
    down = cash.price_from_yield(yld + 0.01, cpn, mat, stl)
    dv01_real = ((up - down) / 2).reshape(n, m)
    acc = accrued.reshape(n, m)
    years = ((mat - stl).astype(float) / DAYS_PER_YEAR).reshape(n, m)
    return Grid(
        cusips=cusips,
        col=col,
        clean=clean,
        accrued=acc,
        ratio=ratio,
        prev_cpn=prev2.astype("datetime64[D]").astype(np.int64),
        cpn_cash=cpn.reshape(n, m) / 2 * cpn_ratio,
        yld_bp=100 * yld.reshape(n, m),
        dv01=dv01_real * ratio,
        duration=1e4 * dv01_real / (clean + acc),
        years=years,
    )


_BARS: Final = """
WITH bars AS (
  SELECT session_date, instrument_id, symbol, ts_event, close,
         CAST(timezone('America/New_York', ts_event) AS TIME) AS t_ny
  FROM read_parquet($paths, hive_partitioning = false)
  WHERE session_date BETWEEN $lo AND $hi AND strpos(symbol, '-') = 0
)
SELECT session_date, instrument_id, any_value(symbol) AS symbol,
       arg_max(close, ts_event) AS px, max(t_ny) AS t_ny
FROM bars WHERE t_ny BETWEEN $first AND $last
GROUP BY session_date, instrument_id
"""


def _futures(root: str, sessions: Sequence[date], curve: pd.DataFrame) -> Futures:
    paths = [
        str(p)
        for year in range(LOOKBACK_START.year, LAST_DAY.year + 1)
        for p in sorted((NORM / f"root={root}" / f"year={year}").glob("*.parquet"))
    ]
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    bars = con.execute(
        _BARS,
        {
            "paths": paths,
            "lo": LOOKBACK_START,
            "hi": LAST_DAY,
            "first": MARK_FIRST,
            "last": MARK_LAST,
        },
    ).df()
    con.close()
    bars = bars.assign(session_date=pd.DatetimeIndex(bars["session_date"]).date)
    check_seal(bars["session_date"], f"{root} bars")
    pos = {d: i for i, d in enumerate(sessions)}
    bars = bars.loc[bars["session_date"].isin(pos)]
    bars = bars.assign(i=bars["session_date"].map(pos))
    px = bars.pivot_table(index="i", columns="instrument_id", values="px", aggfunc="first")
    px = px.reindex(range(len(sessions)))
    early = (
        bars.assign(e=bars["t_ny"] < time(14, 59))
        .pivot_table(index="i", columns="instrument_id", values="e", aggfunc="first")
        .reindex(range(len(sessions)))
        .fillna(value=False)
        .astype(bool)
    )
    rolls = pd.read_parquet(ROLLS, filters=[("root", "==", root)])
    rolls = rolls.loc[pd.DatetimeIndex(rolls["session_date"]) <= pd.Timestamp(LAST_DAY)]
    rolls = rolls.assign(day=pd.DatetimeIndex(rolls["session_date"]).date).set_index("day")
    check_seal(rolls.index, f"{root} rolls")
    front = rolls["front_id"].reindex(list(sessions)).ffill(limit=3)
    symbol = rolls["front_symbol"].reindex(list(sessions)).ffill(limit=3)
    labels = pd.DatetimeIndex(list(sessions), tz="UTC") + pd.Timedelta(days=1)
    dv01 = futures_dv01_bp_series(root, labels, curve=curve).to_numpy(dtype=float)
    return Futures(
        px=px,
        early=early,
        front=front.fillna(-1).to_numpy(dtype=np.int64),
        symbol=tuple(str(s) for s in symbol.fillna("")),
        dv01_bp=dv01,
    )


def futures_dy_bp(fut: Futures) -> FloatArray:
    """Front yield change into each session (bp, + = yield up); NaN when unpriced."""
    n = len(fut.front)
    out = np.full(n, np.nan)
    cols = {c: k for k, c in enumerate(fut.px.columns)}
    arr = fut.px.to_numpy(dtype=float)
    for i in range(1, n):
        k = cols.get(int(fut.front[i - 1]))
        if k is None:
            continue
        out[i] = -(arr[i, k] - arr[i - 1, k]) * 100 / fut.dv01_bp[i - 1]
    return out


def _fees(sessions: Sequence[date]) -> pd.DataFrame:
    with tempfile.TemporaryDirectory() as scratch:
        frames = [
            financing.read_seclending(sample=sample, scratch=Path(scratch))
            for sample in ("presample", "development", "validation", "recent")
        ]
    fees = pd.concat(frames, ignore_index=True)
    days = pd.DatetimeIndex(fees["operation_date"]).date
    check_seal(days, "SOMA lending")
    timely = pd.DatetimeIndex(fees["available_at"]) <= windows.ny_clock(days, 15, 30)
    keep = np.asarray(timely & np.isfinite(fees["wavg_fee_bp"]))
    fees = fees.loc[keep].assign(date=days[keep])
    fees = fees.loc[fees["date"].isin(set(sessions))]
    return fees.groupby(["date", "cusip"], as_index=False)["wavg_fee_bp"].max()


def _ctd_basis() -> pd.DataFrame:
    frames = [
        pd.read_parquet(
            BASIS_PATH / f"year={year}" / "part.parquet",
            columns=["session_date", "root", "snapshot", "contract_position", "ctd_cusip"],
            filters=[("snapshot", "==", "survey")],
        )
        for year in range(2018, LAST_DAY.year + 1)
    ]
    basis = pd.concat(frames, ignore_index=True)
    basis = basis.loc[basis["contract_position"].isin(["front", "next"])]
    days = pd.DatetimeIndex(basis["session_date"])
    if days.tz is not None:
        days = days.tz_convert(NY).tz_localize(None)
    basis = basis.assign(session_date=days.date).loc[days < pd.Timestamp(SEAL)]
    check_seal(basis["session_date"], "basis/v1")
    return basis[["session_date", "ctd_cusip"]].dropna().drop_duplicates()


def _buyback_days() -> frozenset[date]:
    with BUYBACKS.open(encoding="utf-8", newline="") as source:
        rows = csv.DictReader(line for line in source if not line.startswith("#"))
        days = {date.fromisoformat(r["operation_date"]) for r in rows}
    return frozenset(d for d in days if BUYBACK_FROM <= d < SEAL)


def _eom_proxy(sessions: Sequence[date], events: Sequence[Event]) -> FloatArray:
    marks = treasury_marks(["ZN"], start=LOOKBACK_START, sample="recent")
    check_seal(marks["session_date"], "ZN 15:00 marks")
    ret = marks.set_index("session_date")["long_ret_bp"].fillna(0.0)
    idx = np.searchsorted(
        np.asarray(sessions, dtype="datetime64[D]"),
        ret.index.to_numpy(dtype="datetime64[D]"),
        side="left",
    )
    per_session = np.zeros(len(sessions))
    ok = idx < len(sessions)
    np.add.at(per_session, idx[ok], ret.to_numpy()[ok])
    out = np.zeros(len(sessions))
    for ev in events:
        out[ev.entry + 1 : ev.exit + 1] = per_session[ev.entry + 1 : ev.exit + 1]
    return out


def load_lane() -> Lane:
    """Load and seal-check every input."""
    cpi = load_cpi()
    sessions, prices = _sessions_and_prices()
    settle = _settlement(sessions)
    auctions, master = _securities()
    tips = _tips_table(auctions, cpi)
    nominal = _nominal_table(auctions, master)
    prices = prices.loc[prices["cusip"].isin(set(tips.index) | set(nominal.index))]
    grid = build_grid(prices, sessions, settle, tips, cpi)
    kind = {c: "tips" if c in tips.index else "nominal" for c in grid.cusips}
    lo = LOOKBACK_START - timedelta(days=60)
    curve = _published_par_curve(lo, LAST_DAY)
    futures = {root: _futures(root, sessions, curve) for root in FUT_ROOTS}
    events = month_end_events(sessions, FIRST_MONTH, date(2024, 12, 1))
    return Lane(
        sessions=sessions,
        pos={d: i for i, d in enumerate(sessions)},
        settle=settle,
        cum_rate=_cum_rate(settle),
        grid=grid,
        kind=kind,
        tips=tips,
        nominal=nominal,
        auctions=auctions,
        securities=master,
        futures=futures,
        fees=_fees(sessions),
        ctd_basis=_ctd_basis(),
        buyback_days=_buyback_days(),
        eom_proxy=_eom_proxy(sessions, events),
        zn_dy_bp=futures_dy_bp(futures["ZN"]),
        costs=desk_cost.load(),
        cpi=cpi,
    )


# --------------------------------------------------------------------------------------------
# Legs, trades and costs
# --------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One trade: its session span, cumulative gross path and costs, all in bp per USD 3k."""

    card: str
    event: Event
    start: int
    stop: int
    cum_gross: FloatArray  # length stop - start + 1, zero at start
    cost: float  # round trip at desk-v1
    info: Mapping[str, float | str] = field(default_factory=dict)


@dataclass(slots=True)
class Counts:
    """Ruling counters reported in results.json."""

    tally: dict[str, int] = field(default_factory=dict)

    def add(self, key: str, k: int = 1) -> None:
        """Increment a counter."""
        self.tally[key] = self.tally.get(key, 0) + k


def cash_path(lane: Lane, cusip: str, start: int, stop: int, counts: Counts) -> FloatArray | None:
    """Cumulative long P&L in bp per unit of entry DV01 at each session start..stop."""
    g = lane.grid
    j = g.col.get(cusip)
    if j is None or not np.isfinite(g.clean[start, j]) or not np.isfinite(g.dv01[start, j]):
        return None
    clean = pd.Series(g.clean[start : stop + 1, j]).ffill().to_numpy()
    if np.isnan(g.clean[start + 1 : stop + 1, j]).any():
        counts.add("stale_cash_marks")
    if lane.kind[cusip] == "tips":
        check_cpi(lane, start, stop, counts)
    span = slice(start, stop + 1)
    invoice = (clean + g.accrued[span, j]) * g.ratio[span, j]
    coupon = np.where(g.prev_cpn[span, j] > g.prev_cpn[start, j], g.cpn_cash[span, j], 0.0)
    settles = lane.settle[span]
    c = lane.cum_rate
    fin = invoice[0] * (c.loc[list(settles)].to_numpy() - c.loc[settles[0]])
    return (invoice - invoice[0] + coupon - fin) / g.dv01[start, j]


def future_path(fut: Futures, contract: int, start: int, stop: int) -> FloatArray | None:
    """Cumulative long P&L of one contract in bp per unit of its entry DV01."""
    if contract not in fut.px.columns:
        return None
    px = fut.px[contract].to_numpy(dtype=float)[start : stop + 1]
    if not (np.isfinite(px[0]) and np.isfinite(px[-1])):
        return None
    px = pd.Series(px).ffill().to_numpy()
    return (px - px[0]) * 100 / fut.dv01_bp[start]


def order_bp(lane: Lane, name: str, share: float, counts: Counts) -> float:
    """Per-order desk-v1 cost in bp of the main unit (size clipped to the fitted range)."""
    model = lane.costs[name]
    size = abs(share) * desk_cost.DECISION_K
    clipped = min(max(size, model.dv01_min_k), model.dv01_max_k)
    if clipped != size:
        counts.add(f"clipped_size_{name}")
    return abs(share) * model.order_cost_bp(clipped)


def tips_cost_name(lane: Lane, cusip: str, i: int) -> str:
    """Nominal cash bucket of the TIPS real modified duration."""
    dur = lane.grid.duration[i, lane.grid.col[cusip]]
    return f"UST{int(cash_bucket(np.asarray([dur]))[0])}YR"


def nominal_cost_name(lane: Lane, cusip: str, i: int) -> str:
    """Nominal cash bucket of the remaining maturity."""
    years = lane.grid.years[i, lane.grid.col[cusip]]
    return f"UST{int(cash_bucket(np.asarray([years]))[0])}YR"


def in_buyback(lane: Lane, start: int, stop: int) -> bool:
    """A Treasury buyback operation on any session of the span."""
    return any(lane.sessions[i] in lane.buyback_days for i in range(start, stop + 1))


# --------------------------------------------------------------------------------------------
# Betas
# --------------------------------------------------------------------------------------------


def ols(y: FloatArray, x: FloatArray) -> tuple[FloatArray, int]:
    """OLS slopes (intercept dropped from the output) on the rows where all values are finite."""
    x2 = x.reshape(len(y), -1)
    ok = np.isfinite(y) & np.isfinite(x2).all(axis=1)
    if ok.sum() < 3:
        return np.full(x2.shape[1], np.nan), int(ok.sum())
    design = np.column_stack([np.ones(int(ok.sum())), x2[ok]])
    coef, *_ = np.linalg.lstsq(design, y[ok], rcond=None)
    return np.asarray(coef[1:], dtype=float), int(ok.sum())


def beta_window(entry: int) -> slice:
    """The 250 session changes ending E-4 (the session before entry); none uses entry data."""
    return slice(max(1, entry - BETA_SESSIONS), entry)


def latest_priced(lane: Lane, issues: Sequence[tuple[date, str]], i: int) -> str | None:
    """Latest of ``issues`` (issue date, CUSIP; sorted) issued by session i and priced on i."""
    day = lane.sessions[i]
    k = bisect_right(issues, (day, "~"))
    for _, cusip in reversed(issues[:k]):
        j = lane.grid.col.get(cusip)
        if j is not None and np.isfinite(lane.grid.clean[i, j]):
            return cusip
    return None


def tips_issues(lane: Lane, tenor: int) -> list[tuple[date, str]]:
    """New TIPS of one original term, sorted by issue date."""
    t = lane.tips.loc[lane.tips["tenor"] == tenor]
    return sorted(zip(t["issue_date"], t.index.astype(str), strict=True))


def otr_tips(lane: Lane, tenor: int, i: int) -> str | None:
    """On-the-run TIPS of the tenor at session i: latest new issue issued and priced by i."""
    return latest_priced(lane, tips_issues(lane, tenor), i)


def tips_chain_dy(lane: Lane, tenor: int) -> FloatArray:
    """Daily on-the-run real-yield change (bp), each on the earlier session's on-the-run."""
    issues = tips_issues(lane, tenor)
    out = np.full(len(lane.sessions), np.nan)
    y = lane.grid.yld_bp
    for i in range(1, len(lane.sessions)):
        c = latest_priced(lane, issues, i - 1)
        if c is not None:
            j = lane.grid.col[c]
            out[i] = y[i, j] - y[i - 1, j]
    return out


# --------------------------------------------------------------------------------------------
# TIPSEOM-1
# --------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Hedged:
    """A long cash position against one or more hedge legs."""

    cum: FloatArray
    cost: float
    long_cum: FloatArray
    hedge_cum: FloatArray
    betas: tuple[float, ...]


def tips_vs_futures(
    lane: Lane,
    cusip: str,
    start: int,
    stop: int,
    hedges: Sequence[tuple[str, float]],
    counts: Counts,
) -> Hedged | None:
    """Long the TIPS (USD 3k real DV01) and short each root at share x DV01."""
    long = cash_path(lane, cusip, start, stop, counts)
    if long is None:
        counts.add("no_tips_entry")
        return None
    hedge = np.zeros(stop - start + 1)
    cost = 2 * order_bp(lane, tips_cost_name(lane, cusip, start), 1.0, counts)
    for root, share in hedges:
        fut = lane.futures[root]
        contract = int(fut.front[start])
        path = future_path(fut, contract, start, stop)
        if path is None:
            counts.add(f"no_{root}_mark")
            return None
        if bool(fut.early.get(contract, pd.Series(dtype=bool)).iloc[[start, stop]].any()):
            counts.add(f"early_{root}_mark")
        hedge -= share * path
        cost += 2 * order_bp(lane, root, share, counts)
    return Hedged(
        cum=long + hedge,
        cost=cost,
        long_cum=long,
        hedge_cum=hedge,
        betas=tuple(s for _, s in hedges),
    )


def tips_basket_weights(lane: Lane, i: int) -> dict[str, float]:
    """Market-value weights of TIPS with >= 1 year left and an eod price on session i."""
    day = lane.sessions[i]
    a = lane.auctions
    tips_auctions = a.loc[a["security_type"].eq("tips") & (a["issue_date"] <= pd.Timestamp(day))]
    out_amt = tips_auctions.groupby("cusip")["total_accepted_usd"].sum()
    g = lane.grid
    mv: dict[str, float] = {}
    for cusip, amount in out_amt.items():
        j = g.col.get(str(cusip))
        if j is None or not np.isfinite(g.clean[i, j]) or g.years[i, j] < 1.0:
            continue
        mv[str(cusip)] = float(amount) * (g.clean[i, j] + g.accrued[i, j]) * g.ratio[i, j]
    total = sum(mv.values())
    return {c: v / total for c, v in mv.items()} if total > 0 else {}


def basket_dy(lane: Lane, weights: Mapping[str, float], window: slice) -> FloatArray:
    """Weighted own-CUSIP yield changes, renormalised over the CUSIPs priced on both days."""
    g = lane.grid
    cols = [g.col[c] for c in weights]
    w = np.asarray(list(weights.values()))
    lo = window.start - 1
    y = g.yld_bp[lo : window.stop, cols]
    dy = np.diff(y, axis=0)
    ok = np.isfinite(dy)
    num = np.where(ok, dy, 0.0) @ w
    den = ok.astype(float) @ w
    return np.where(den > 0, num / np.where(den > 0, den, 1.0), np.nan)


def tips_auction_kind(lane: Lane, ev: Event) -> str:
    """New issue or reopening for the TIPS auction settling in E's month (on or before E)."""
    e_day = lane.sessions[ev.exit]
    a = lane.auctions
    rows = a.loc[
        a["security_type"].eq("tips")
        & (pd.DatetimeIndex(a["issue_date"]).to_period("M") == pd.Period(e_day, "M"))
        & (a["issue_date"] <= pd.Timestamp(e_day) + pd.Timedelta(days=3))
    ]
    if rows.empty:
        return "none"
    return "reopening" if bool(rows["reopening"].all()) else "new"


def matched_nominal(lane: Lane, tips_cusip: str, i: int, chain: FloatArray) -> tuple[str, float]:
    """Nearest-maturity nominal CUSIP with >= 200 valid pairs, and its beta."""
    g = lane.grid
    mat = lane.tips.loc[tips_cusip, "maturity"]
    nom = lane.nominal
    mats = nom["maturity"].to_dict()
    priced = [c for c in nom.index if c in g.col and np.isfinite(g.clean[i, g.col[c]])]
    gaps = sorted(priced, key=lambda c: (abs((mats[c] - mat).days), str(c)))
    win = beta_window(i)
    for c in gaps[:12]:
        j = g.col[c]
        dy = g.yld_bp[win.start - 1 : win.stop, j]
        slope, n = ols(chain[win], np.diff(dy))
        if n >= BETA_MIN_PAIRS and np.isfinite(slope[0]):
            return str(c), float(slope[0])
    msg = "no matched nominal with enough history"
    raise LookupError(msg)


def run_tipseom(lane: Lane, events: Sequence[Event], counts: Counts) -> dict[str, list[Trade]]:
    """H1 and S1-S6 trades of TIPSEOM-1."""
    out: dict[str, list[Trade]] = {
        k: []
        for k in (
            "H1",
            "S1_5y",
            "S1_30y",
            "S2_basket",
            "S3_new",
            "S3_reopening",
            "S4_giveback",
            "S5_unhedged",
            "S6_cash_hedge",
        )
    }
    chains = {t: tips_chain_dy(lane, t) for t in (5, 10, 30)}
    zf_dy = futures_dy_bp(lane.futures["ZF"])
    n = len(lane.sessions)
    for ev in events:
        if in_buyback(lane, ev.entry, ev.exit):
            counts.add("tipseom_buyback_dropped")
            continue
        for tenor, key in ((10, "H1"), (5, "S1_5y"), (30, "S1_30y")):
            cusip = otr_tips(lane, tenor, ev.entry)
            if cusip is None:
                counts.add(f"tipseom_no_otr_{tenor}")
                continue
            (beta,), pairs = ols(
                chains[tenor][beta_window(ev.entry)], lane.zn_dy_bp[beta_window(ev.entry)]
            )
            if pairs < BETA_SESSIONS - 5:
                counts.add(f"tipseom_short_history_{tenor}")
            if pairs < BETA_MIN_PAIRS or not np.isfinite(beta):
                counts.add(f"tipseom_short_beta_{tenor}")
                continue
            h = tips_vs_futures(lane, cusip, ev.entry, ev.exit, [("ZN", beta)], counts)
            if h is None:
                continue
            info: dict[str, float | str] = {"beta": beta, "cusip_tenor": tenor}
            trade = Trade(
                card=key,
                event=ev,
                start=ev.entry,
                stop=ev.exit,
                cum_gross=h.cum,
                cost=h.cost,
                info=info | {"long_cum_end": float(h.long_cum[-1])},
            )
            out[key].append(trade)
            if key != "H1":
                continue
            kind = tips_auction_kind(lane, ev)
            if kind in {"new", "reopening"}:
                out[f"S3_{kind}"].append(trade)
            long_cost = 2 * order_bp(lane, tips_cost_name(lane, cusip, ev.entry), 1.0, counts)
            out["S5_unhedged"].append(
                Trade(
                    card="S5_unhedged",
                    event=ev,
                    start=ev.entry,
                    stop=ev.exit,
                    cum_gross=h.long_cum,
                    cost=long_cost,
                )
            )
            if ev.exit + GIVEBACK < n and not in_buyback(lane, ev.exit, ev.exit + GIVEBACK):
                g = tips_vs_futures(
                    lane, cusip, ev.exit, ev.exit + GIVEBACK, [("ZN", beta)], counts
                )
                if g is not None:
                    out["S4_giveback"].append(
                        Trade(
                            card="S4_giveback",
                            event=ev,
                            start=ev.exit,
                            stop=ev.exit + GIVEBACK,
                            cum_gross=g.cum,
                            cost=g.cost,
                        )
                    )
            try:
                nom, nbeta = matched_nominal(lane, cusip, ev.entry, chains[10])
            except LookupError:
                counts.add("tipseom_s6_no_match")
            else:
                short = cash_path(lane, nom, ev.entry, ev.exit, counts)
                if short is not None:
                    cost = long_cost + 2 * order_bp(
                        lane, nominal_cost_name(lane, nom, ev.entry), nbeta, counts
                    )
                    out["S6_cash_hedge"].append(
                        Trade(
                            card="S6_cash_hedge",
                            event=ev,
                            start=ev.entry,
                            stop=ev.exit,
                            cum_gross=h.long_cum - nbeta * short,
                            cost=cost,
                            info={"beta": nbeta},
                        )
                    )
        weights = tips_basket_weights(lane, ev.entry)
        if weights:
            win = beta_window(ev.entry)
            y = basket_dy(lane, weights, win)
            x = np.column_stack([zf_dy[win], lane.zn_dy_bp[win]])
            (b_zf, b_zn), pairs = ols(y, x)
            if pairs >= BETA_MIN_PAIRS:
                basket = basket_path(lane, weights, ev.entry, ev.exit, counts)
                if basket is not None:
                    cum, cost_long = basket
                    hedge = np.zeros_like(cum)
                    cost = cost_long
                    ok = True
                    for root, share in (("ZF", b_zf), ("ZN", b_zn)):
                        fut = lane.futures[root]
                        path = future_path(fut, int(fut.front[ev.entry]), ev.entry, ev.exit)
                        if path is None:
                            ok = False
                            break
                        hedge -= share * path
                        cost += 2 * order_bp(lane, root, share, counts)
                    if ok:
                        out["S2_basket"].append(
                            Trade(
                                card="S2_basket",
                                event=ev,
                                start=ev.entry,
                                stop=ev.exit,
                                cum_gross=cum + hedge,
                                cost=cost,
                                info={"beta_zf": float(b_zf), "beta_zn": float(b_zn)},
                            )
                        )
    return out


def check_cpi(lane: Lane, start: int, stop: int, counts: Counts) -> None:
    """Count holds whose exit index ratio uses a CPI month not yet public at entry 15:30."""
    deadline = ny_at(lane.sessions[start], 15, 30)
    key = month_key(lane.settle[stop])
    if max(lane.cpi.released[key - 2], lane.cpi.released[key - 3]) > deadline:
        counts.add(f"cpi_unreleased_at_entry_{lane.sessions[start]:%Y-%m-%d}")


def basket_path(
    lane: Lane, weights: Mapping[str, float], start: int, stop: int, counts: Counts
) -> tuple[FloatArray, float] | None:
    """DV01-weighted basket cumulative P&L and its round-trip cost (one USD 3k ticket)."""
    cum = np.zeros(stop - start + 1)
    total = 0.0
    per_order = 0.0
    for cusip, w in weights.items():
        path = cash_path(lane, cusip, start, stop, counts)
        if path is None:
            continue
        cum += w * path
        total += w
        name = (
            tips_cost_name(lane, cusip, start)
            if lane.kind[cusip] == "tips"
            else nominal_cost_name(lane, cusip, start)
        )
        per_order += w * order_bp(lane, name, 1.0, counts)
    if total <= 0:
        return None
    return cum / total, 2 * per_order / total


# --------------------------------------------------------------------------------------------
# EOMSEAS-1
# --------------------------------------------------------------------------------------------


def contract_month(symbol: str, day: date) -> date | None:
    """Delivery month of an outright symbol such as ZNU0 (decade nearest after ``day``)."""
    if (
        "-" in symbol
        or len(symbol) < 3
        or symbol[-2] not in MONTH_CODES
        or not symbol[-1].isdigit()
    ):
        return None
    year = day.year - day.year % 10 + int(symbol[-1])
    if year < day.year - 1:
        year += 10
    return date(year, MONTH_CODES[symbol[-2]], 1)


_BASKETS: dict[tuple[str, date], pd.DataFrame] = {}


def _basket(lane: Lane, root: str, month: date) -> pd.DataFrame:
    key = (root, month)
    if key not in _BASKETS:
        try:
            _BASKETS[key] = deliverable_basket(root, month, lane.securities, lane.auctions)
        except ValueError:
            _BASKETS[key] = pd.DataFrame()
    return _BASKETS[key]


def _front_symbols(lane: Lane, root: str, i: int) -> str:
    if root in lane.futures:
        return lane.futures[root].symbol[i]
    return _other_fronts(root).get(lane.sessions[i], "")


@cache
def _other_fronts(root: str) -> dict[date, str]:
    rolls = pd.read_parquet(ROLLS, filters=[("root", "==", root)])
    days = pd.DatetimeIndex(rolls["session_date"])
    rolls = rolls.loc[days <= pd.Timestamp(LAST_DAY)]
    return dict(
        zip(pd.DatetimeIndex(rolls["session_date"]).date, rolls["front_symbol"], strict=True)
    )


def ctd_proxy(lane: Lane, i: int) -> set[str]:
    """Two earliest-term deliverables of the front and next contract of every root."""
    day = lane.sessions[i]
    out: set[str] = set()
    for root in CTD_ROOTS:
        if root == "TN" and day < TN_START:
            continue
        sym = _front_symbols(lane, root, i)
        month = contract_month(sym, day) if sym else None
        if month is None:
            continue
        nxt = (pd.Timestamp(month) + pd.DateOffset(months=3)).date()
        for m in (month, nxt):
            basket = _basket(lane, root, m)
            if basket.empty:
                continue
            issued = basket.loc[pd.DatetimeIndex(basket["eligible_from"]) <= pd.Timestamp(day)]
            short = issued.sort_values(["cf_term_end", "cusip"]).head(CTD_PROXY_K)
            out |= set(short["cusip"].astype(str))
    return out


def ctd_actual(lane: Lane, i: int) -> set[str]:
    """basis/v1 survey CTDs on session i and the four before (2018 on)."""
    days = set(lane.sessions[max(0, i - CTD_LOOKBACK) : i + 1])
    b = lane.ctd_basis
    return set(b.loc[b["session_date"].isin(days), "ctd_cusip"].astype(str))


def nominal_otr(lane: Lane, tenor: int, i: int) -> str | None:
    """Latest new nominal issue of the tenor issued by session i with an eod price on i."""
    nom = lane.nominal.loc[lane.nominal["tenor"] == tenor].dropna(subset=["new_issue_date"])
    issues = sorted(zip(nom["new_issue_date"], nom.index.astype(str), strict=True))
    return latest_priced(lane, issues, i)


@dataclass(frozen=True, slots=True, kw_only=True)
class Formation:
    """One bucket at one month-end: basket weights, the on-the-run and S4 split."""

    bucket: int
    weights: Mapping[str, float]
    otr: str
    reopened: frozenset[str]
    years_gap: float = 0.0


def form_buckets(lane: Lane, ev: Event, counts: Counts) -> list[Formation]:
    """EOMSEAS-1 baskets and on-the-runs at E-3."""
    i = ev.entry
    day = lane.sessions[i]
    g = lane.grid
    excluded = {c for d, c in excluded_issues(lane.auctions, [day])}
    proxy = ctd_proxy(lane, i)
    actual = ctd_actual(lane, i)
    if actual:
        counts.add("ctd_actual_total", len(actual))
        counts.add("ctd_actual_in_proxy", len(actual & proxy))
    fees = lane.fees.loc[lane.fees["date"].eq(day)]
    special = set(fees.loc[fees["wavg_fee_bp"] > FEE_LIMIT_BP, "cusip"].astype(str))
    a = lane.auctions
    upto = a.loc[a["security_type"].isin(["note", "bond"]) & (a["issue_date"] <= pd.Timestamp(day))]
    outstanding = upto.groupby("cusip")["total_accepted_usd"].sum()
    prev_e = lane.sessions[ev.exit].replace(day=1) - timedelta(days=1)
    reopen = a.loc[
        a["reopening"].astype(bool)
        & a["security_type"].isin(["note", "bond"])
        & (a["issue_date"] > pd.Timestamp(prev_e))
        & (a["issue_date"] <= pd.Timestamp(lane.sessions[ev.exit]))
    ]
    reopened = frozenset(reopen["cusip"].astype(str))
    nom = lane.nominal
    seasoned_before = day - timedelta(days=SEASONED_DAYS)
    cols = np.asarray([g.col.get(str(c), -1) for c in nom.index])
    has = cols >= 0
    names = nom.index.to_numpy(dtype=str)[has]
    cols = cols[has]
    seasoned = nom["issue_date"].to_numpy()[has] <= seasoned_before
    priced = np.isfinite(g.clean[i, cols])
    yrs = g.years[i, cols]
    out: list[Formation] = []
    for bucket, (lo, hi) in BUCKETS.items():
        otr = nominal_otr(lane, bucket, i)
        if otr is None:
            counts.add(f"eomseas_no_otr_{bucket}")
            continue
        inside = (yrs >= lo) & ((yrs < hi) if bucket != 30 else (yrs <= hi))
        mv: dict[str, float] = {}
        for c, j in zip(
            names[inside & priced & seasoned], cols[inside & priced & seasoned], strict=True
        ):
            if c in excluded or c in proxy or c in actual or c in special or c == otr:
                continue
            amount = float(outstanding.get(c, np.nan))
            if not np.isfinite(amount) or amount <= 0:
                counts.add("eomseas_no_outstanding")
                continue
            mv[c] = amount * (g.clean[i, j] + g.accrued[i, j])
        if not mv:
            counts.add(f"eomseas_empty_basket_{bucket}")
            continue
        total = sum(mv.values())
        weights = {c: v / total for c, v in mv.items()}
        gap = sum(w * g.years[i, g.col[c]] for c, w in weights.items()) - g.years[i, g.col[otr]]
        out.append(
            Formation(
                bucket=bucket,
                weights=weights,
                otr=otr,
                reopened=reopened & set(mv),
                years_gap=float(gap),
            )
        )
    return out


def pair_trade(
    lane: Lane,
    f: Formation,
    weights: Mapping[str, float],
    start: int,
    stop: int,
    counts: Counts,
    *,
    hedge: str = "otr",
) -> tuple[FloatArray, float, float] | None:
    """Long basket against the on-the-run (or the bucket's future); also the specials charge."""
    basket = basket_path(lane, weights, start, stop, counts)
    if basket is None:
        return None
    cum, cost = basket
    special = 0.0
    if hedge == "otr":
        short = cash_path(lane, f.otr, start, stop, counts)
        if short is None:
            return None
        cost += 2 * order_bp(lane, nominal_cost_name(lane, f.otr, start), 1.0, counts)
        fee = lane.fees.loc[
            lane.fees["date"].eq(lane.sessions[start]) & lane.fees["cusip"].eq(f.otr),
            "wavg_fee_bp",
        ]
        if not fee.empty:
            g = lane.grid
            j = g.col[f.otr]
            nights = (lane.settle[stop] - lane.settle[start]).days
            invoice = g.clean[start, j] + g.accrued[start, j]
            special = float(fee.iloc[0]) / 3_600_000 * nights * invoice / g.dv01[start, j]
    else:
        fut = lane.futures[hedge]
        short = future_path(fut, int(fut.front[start]), start, stop)
        if short is None:
            return None
        cost += 2 * order_bp(lane, hedge, 1.0, counts)
    return cum - short, cost, special


def run_eomseas(lane: Lane, events: Sequence[Event], counts: Counts) -> dict[str, list[Trade]]:
    """H1 and S1-S5 trades of EOMSEAS-1 (bucket trades; H1 averages the buckets)."""
    out: dict[str, list[Trade]] = {
        "H1": [],
        "S3_giveback": [],
        "S4_reopened": [],
        "S4_other": [],
        "S5_futures": [],
    }
    out |= {f"S1_{b}y": [] for b in BUCKETS}
    n = len(lane.sessions)
    for ev in events:
        if in_buyback(lane, ev.entry, ev.exit):
            counts.add("eomseas_buyback_dropped")
            continue
        forms = form_buckets(lane, ev, counts)
        legs: list[tuple[FloatArray, float, float]] = []
        gb: list[tuple[FloatArray, float]] = []
        fut: list[tuple[FloatArray, float]] = []
        for f in forms:
            res = pair_trade(lane, f, f.weights, ev.entry, ev.exit, counts)
            if res is None:
                counts.add("eomseas_unpriced_pair")
                continue
            legs.append(res)
            out[f"S1_{f.bucket}y"].append(
                Trade(
                    card=f"S1_{f.bucket}y",
                    event=ev,
                    start=ev.entry,
                    stop=ev.exit,
                    cum_gross=res[0],
                    cost=res[1],
                    info={
                        "special": res[2],
                        "years_gap": f.years_gap,
                        "n_long": float(len(f.weights)),
                    },
                )
            )
            for name, keep in (("S4_reopened", True), ("S4_other", False)):
                sub = {c: w for c, w in f.weights.items() if (c in f.reopened) == keep}
                if sub and f.reopened:
                    r = pair_trade(lane, f, sub, ev.entry, ev.exit, counts)
                    if r is not None:
                        out[name].append(
                            Trade(
                                card=name,
                                event=ev,
                                start=ev.entry,
                                stop=ev.exit,
                                cum_gross=r[0],
                                cost=r[1],
                                info={"bucket": f.bucket},
                            )
                        )
            hf = pair_trade(
                lane, f, f.weights, ev.entry, ev.exit, counts, hedge=BUCKET_FUTURE[f.bucket]
            )
            if hf is not None:
                fut.append((hf[0], hf[1]))
            if ev.exit + GIVEBACK < n and not in_buyback(lane, ev.exit, ev.exit + GIVEBACK):
                r = pair_trade(lane, f, f.weights, ev.exit, ev.exit + GIVEBACK, counts)
                if r is not None:
                    gb.append((r[0], r[1]))
        if legs:
            k = len(legs)
            out["H1"].append(
                Trade(
                    card="H1",
                    event=ev,
                    start=ev.entry,
                    stop=ev.exit,
                    cum_gross=sum(x[0] for x in legs) / k,
                    cost=sum(x[1] for x in legs) / k,
                    info={
                        "buckets": k,
                        "special": sum(x[2] for x in legs) / k,
                        "quarter_end": str(lane.sessions[ev.exit].month % 3 == 0),
                    },
                )
            )
        if fut:
            out["S5_futures"].append(
                Trade(
                    card="S5_futures",
                    event=ev,
                    start=ev.entry,
                    stop=ev.exit,
                    cum_gross=sum(x[0] for x in fut) / len(fut),
                    cost=sum(x[1] for x in fut) / len(fut),
                )
            )
        if gb:
            out["S3_giveback"].append(
                Trade(
                    card="S3_giveback",
                    event=ev,
                    start=ev.exit,
                    stop=ev.exit + GIVEBACK,
                    cum_gross=sum(x[0] for x in gb) / len(gb),
                    cost=sum(x[1] for x in gb) / len(gb),
                )
            )
    out["S2_quarter_end"] = [t for t in out["H1"] if t.info.get("quarter_end") == "True"]
    out["S2_other_months"] = [t for t in out["H1"] if t.info.get("quarter_end") == "False"]
    return out


# --------------------------------------------------------------------------------------------
# Statistics
# --------------------------------------------------------------------------------------------


def daily_series(
    n: int, trades: Sequence[Trade], *, cost_mult: float = 1.0, gross: bool = False
) -> FloatArray:
    """Daily P&L over all sessions: mark differences, costs half on entry and half on exit."""
    out = np.zeros(n)
    for t in trades:
        out[t.start + 1 : t.stop + 1] += np.diff(t.cum_gross)
        if not gross:
            out[t.start] -= cost_mult * t.cost / 2
            out[t.stop] -= cost_mult * t.cost / 2
    return out


def summarise(
    lane: Lane, trades: Sequence[Trade], lo: date, hi: date, *, corr_proxy: bool = True
) -> Json:
    """Aggregates of the trades whose month-end lies in [lo, hi]."""
    chosen = [t for t in trades if lo <= lane.sessions[t.event.exit] <= hi]
    if not chosen:
        return {"events": 0}
    n = len(lane.sessions)
    days = np.asarray(lane.sessions, dtype="datetime64[D]")
    first = int(np.searchsorted(days, np.datetime64(lo)))
    last = max(
        int(np.searchsorted(days, np.datetime64(hi), side="right")) - 1, *(t.stop for t in chosen)
    )
    span = slice(first, last + 1)
    gross = np.asarray([t.cum_gross[-1] for t in chosen])
    cost = np.asarray([t.cost for t in chosen])
    net = gross - cost
    net_daily = daily_series(n, chosen)[span]
    inf = se_floor(net_daily)
    stress = se_floor(daily_series(n, chosen, cost_mult=STRESS)[span])
    out: Json = {
        "events": len(chosen),
        "gross_bp_per_event": float(gross.mean()),
        "net_bp_per_event": float(net.mean()),
        "net_3x_cost_bp_per_event": float((gross - STRESS * cost).mean()),
        "gross_over_round_trip": float(gross.mean() / cost.mean()),
        "floored_daily_t": float(inf.t),
        "floored_daily_t_3x_cost": float(stress.t),
        "event_t_net": float(net.mean() / (net.std(ddof=1) / math.sqrt(len(net))))
        if len(net) > 2
        else math.nan,
        "hit_rate_net": float((net > 0).mean()),
        "top5_share_of_net": float(np.sort(net)[::-1][:5].sum() / net.sum())
        if net.sum() > 0
        else math.nan,
        "sessions": len(net_daily),
    }
    if corr_proxy:
        proxy = lane.eom_proxy[span]
        out["eom1_corr_all_days"] = float(np.corrcoef(net_daily, proxy)[0, 1])
    return out


def level_beta_events(lane: Lane, trades: Sequence[Trade]) -> Json:
    """Post-hoc diagnostic: per-event gross on the same-span ZN long return (front at entry)."""
    zn = lane.futures["ZN"]
    y, x = [], []
    for t in trades:
        path = future_path(zn, int(zn.front[t.start]), t.start, t.stop)
        if path is not None:
            y.append(t.cum_gross[-1])
            x.append(path[-1])
    ya, xa = np.asarray(y), np.asarray(x)
    if len(ya) < 5:
        return {"events": len(ya)}
    design = np.column_stack([np.ones(len(ya)), xa])
    coef, *_ = np.linalg.lstsq(design, ya, rcond=None)
    resid = ya - design @ coef
    cov = np.linalg.inv(design.T @ design) * float(resid @ resid) / (len(ya) - 2)
    return {
        "events": len(ya),
        "intercept_bp": float(coef[0]),
        "intercept_t": float(coef[0] / math.sqrt(cov[0, 0])),
        "slope_on_zn_long_bp": float(coef[1]),
        "slope_t": float(coef[1] / math.sqrt(cov[1, 1])),
    }


def residual_beta(lane: Lane, trades: Sequence[Trade]) -> Json:
    """Pooled hold-day slopes of hedged and unhedged daily gross on the ZN long return."""
    zn = lane.futures["ZN"]
    hedged, unhedged, x = [], [], []
    for t in trades:
        contract = int(zn.front[t.start])
        path = future_path(zn, contract, t.start, t.stop)
        if path is None:
            continue
        hedged.extend(np.diff(t.cum_gross))
        long_cum = t.cum_gross + float(t.info["beta"]) * path
        unhedged.extend(np.diff(long_cum))
        x.extend(np.diff(path))
    xa = np.asarray(x)
    (res,), n = ols(np.asarray(hedged), xa)
    (raw,), _ = ols(np.asarray(unhedged), xa)
    return {"residual_beta_hedged": float(res), "beta_unhedged": float(raw), "hold_days": n}


# --------------------------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------------------------


def code_hash() -> str:
    """SHA-256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def trial_rows(card: str, variant: str, stats: Mapping[str, Json], code: str) -> list[Json]:
    """trials.jsonl rows for one variant (three windows)."""
    units = {
        "events": "count",
        "sessions": "count",
        "floored_daily_t": "t",
        "floored_daily_t_3x_cost": "t",
        "event_t_net": "t",
        "gross_over_round_trip": "ratio",
        "hit_rate_net": "share",
        "top5_share_of_net": "share",
        "eom1_corr_all_days": "corr",
    }
    rows: list[Json] = []
    for sample in WINDOWS:
        s = stats.get(sample, {})
        n_obs = int(s.get("events", 0))  # type: ignore[call-overload]
        for metric, value in s.items():
            if not isinstance(value, int | float):
                continue
            rows.append(
                {
                    "candidate_id": f"{card}/{variant}/{TAG}",
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": float(value),
                    "unit": units.get(metric, "bp"),
                    "n_obs": n_obs,
                    "cost_id": COST_ID,
                    "code": code,
                    "status": "ok",
                    "note": "L0 batch 42 screen D (Claude); rulings in claude/b42d/results.json"
                    + (" | development = 2011-07..2020-12" if sample == "development" else ""),
                }
            )
    return rows


def verdict(stats: Mapping[str, Json], *, corr_rule: bool) -> Json:
    """Batch-31 pass rules (H1 only)."""
    dev, val, rec = (stats[k] for k in WINDOWS)

    def num(s: Json, k: str) -> float:
        v = s.get(k, math.nan)
        return float(v) if isinstance(v, int | float) else math.nan

    checks = {
        "dev_floored_t_ge_2": num(dev, "floored_daily_t") >= 2.0,
        "dev_gross_ge_3x_round_trip": num(dev, "gross_over_round_trip") >= 3.0,
        "validation_net_gt_0": num(val, "net_bp_per_event") > 0,
        "recent_net_gt_0": num(rec, "net_bp_per_event") > 0,
        "dev_net_3x_cost_gt_0": num(dev, "net_3x_cost_bp_per_event") > 0,
    }
    if corr_rule:
        checks["dev_abs_eom1_corr_lt_0.3"] = abs(num(dev, "eom1_corr_all_days")) < CORR_LIMIT
    return {"checks": checks, "pass": all(checks.values())}


def window_stats(lane: Lane, trades: Sequence[Trade]) -> dict[str, Json]:
    """Stats for the three windows and the two development halves."""
    return {
        name: summarise(lane, trades, lo, hi)
        for name, (lo, hi) in {**WINDOWS, **SUBWINDOWS}.items()
    }


def main() -> None:
    """Run both cards once and write results.json and trials.jsonl."""
    lane = load_lane()
    events = month_end_events(lane.sessions, FIRST_MONTH, date(2024, 12, 1))
    counts = Counts()
    code = code_hash()
    tips = run_tipseom(lane, events, counts)
    seas = run_eomseas(lane, events, counts)
    results: Json = {
        "run_id": RUN_ID,
        "code_sha256": code,
        "rulings": list(RULINGS),
        "windows": {k: [str(a), str(b)] for k, (a, b) in {**WINDOWS, **SUBWINDOWS}.items()},
        "events_scheduled": {
            k: sum(lo <= lane.sessions[e.exit] <= hi for e in events)
            for k, (lo, hi) in WINDOWS.items()
        },
        "counts": dict(sorted(counts.tally.items())),
        "cost_buckets_known": [f"UST{b}YR" for b in CASH_BUCKETS],
    }
    rows: list[Json] = []
    cards: Json = {}
    for card, family in (("TIPSEOM-1", tips), ("EOMSEAS-1", seas)):
        block: Json = {}
        for variant, trades in family.items():
            stats = window_stats(lane, trades)
            entry: Json = {"stats": stats}
            if variant == "H1":
                entry["verdict"] = verdict(stats, corr_rule=card == "TIPSEOM-1")
            if card == "TIPSEOM-1" and variant in {"H1", "S1_5y", "S1_30y"}:
                betas = np.asarray([float(t.info["beta"]) for t in trades])
                entry["hedge_beta"] = {
                    "mean": float(betas.mean()),
                    "median": float(np.median(betas)),
                    "p10": float(np.quantile(betas, 0.1)),
                    "p90": float(np.quantile(betas, 0.9)),
                }
                entry["residual_beta"] = {
                    name: residual_beta(
                        lane, [t for t in trades if lo <= lane.sessions[t.event.exit] <= hi]
                    )
                    for name, (lo, hi) in WINDOWS.items()
                }
            entry["post_hoc_level_beta"] = {
                name: level_beta_events(
                    lane, [t for t in trades if lo <= lane.sessions[t.event.exit] <= hi]
                )
                for name, (lo, hi) in WINDOWS.items()
            }
            if card == "EOMSEAS-1" and variant.startswith("S1_"):
                entry["basket"] = {
                    "mean_years_gap_vs_otr": float(
                        np.mean([float(t.info["years_gap"]) for t in trades])
                    ),
                    "median_cusips": float(np.median([float(t.info["n_long"]) for t in trades])),
                }
            if card == "EOMSEAS-1" and variant == "H1":
                entry["specials_proxy_bp_per_event"] = {
                    name: float(
                        np.mean(
                            [
                                float(t.info["special"])
                                for t in trades
                                if lo <= lane.sessions[t.event.exit] <= hi
                            ]
                        )
                    )
                    for name, (lo, hi) in WINDOWS.items()
                }
            block[variant] = entry
            rows.extend(trial_rows(card, variant, stats, code))
        cards[card] = block
    results["cards"] = cards
    (OUT / "results.json").write_text(json.dumps(results, indent=1, default=str) + "\n")
    with (OUT / "trials.jsonl").open("w", encoding="utf-8") as sink:
        sink.writelines(json.dumps(r) + "\n" for r in rows)
    for card, block in cards.items():
        h1 = block["H1"]  # type: ignore[index]
        print(card, json.dumps(h1["verdict"]))  # type: ignore[index]
    sys.stdout.flush()


if __name__ == "__main__":
    main()
