"""L0 batch 21 screen (Claude background agent): G4 TIPSAUC-1 and G5 TIPSSEAS-1, cash lane.

Cards: ``research/signals/L0/batch_2026-12-08_b21_queue.md`` (G4, G5), with the shared cash-lane
rules of ``batch_2026-12-08_b18b_cash.md`` and ``batch_2026-12-08_b20_flows.md``. Run from the
worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b21t/screen_b21t.py

Writes ``results.json``, ``trials.jsonl`` and two aggregate figures next to this file. No price
level, no trade ledger and no desk-cost parameter is written or printed. Only the cash-lane
development window 2018-01-02..2020-12-31 is read; CPI levels are used only from their BLS
release time on.

Rulings (written before any return was computed; the most conservative reading where a card is
silent)
---------------------------------------------------------------------------------------------------
Common
- R1 Clock and prices (18b/20): decisions at 13:00 New York (auction results at their
  ``results_at_utc``, 13:02), execution at the day's FedInvest ``eod_px`` (15:30 snapshot) and the
  futures 15:30 marks (last one-minute close 15:00-15:30, ``ustalpha.cashrv.marks``). Spike rule:
  no entry when |eod real yield - buy real yield| > 10 bp or BUY is not public by 15:30; an exit
  that fails it moves to the first of the next three sessions that passes, else the third
  (forced). Early-close days (``EARLY_CLOSES``): no entry; an exit due then moves to the next full
  session. Trades whose exit would fall after 2020-12-31 are not entered.
- R2 Sessions are FedInvest survey dates. "Hold N sessions" = exit at the N-th survey session after
  entry. Settlement T+1 on the bond-market calendar (``development_holidays``).
- R3 TIPS accounting. FedInvest TIPS prices are real clean prices per 100 real face. Real yield =
  street-convention yield of the real clean price and real coupon (``cash.yield_from_price``,
  T+1). Invoice per 100 face = (real clean + real accrued) x index ratio at settlement. A coupon
  paid inside the hold is (real coupon / 2) x the index ratio on the coupon date. Daily P&L =
  change in invoice value + coupons - invoice at entry x the overnight rate over the settlement
  nights (SOFR; EFFR before 2018-04-02; ``ustalpha.cashrv.financing``). Unchecked marks are
  carried forward (the index ratio still moves with settlement), the exit mark is always used.
- R4 Index ratio (31 CFR 356 App. B): reference CPI for day d of month m = CPI(m-3) + (d-1)/D x
  (CPI(m-2) - CPI(m-3)), D = days in m, rounded to 5 decimals; index ratio = ref CPI(settlement) /
  ref CPI(original dated date) (the issue's base CPI; for reopenings the original dated date),
  rounded to 5 decimals. CPI = FRED CPIAUCNS. A CPI month is usable from its BLS release (08:30
  New York, ``configs/events/us_bls_0830_2009_2026.csv``, release in month M+1 = data for M); a
  month the calendar lacks (all before 2009-11) is assumed released on the 15th of the next month at
  08:30 New York. The run asserts that every index ratio used at a decision or mark uses only CPI
  released by that session's 15:30.
- R5 Size: USD 3k real DV01 per TIPS trade, real DV01 = index ratio x one-bp bumped real price at
  the entry eod real yield (yield-bp of real yield per unit). P&L is in bp per unit of that DV01;
  USD = bp x 3,000.
- R6 Hedge (both cards): short the nominal future nearest in duration at 1 x real DV01. Nearest =
  smallest |TIPS real modified duration (from the 11:30 BUY price) - future duration| among ZT,
  ZF, ZN, TN, ZB, UB on the entry day, future duration = CTD-based futures DV01 from the basis
  table's 11:30 survey snapshot (``ustalpha.data.basis``; public 13:00) / the 11:30 futures mark.
  The hedge DV01 is the basis table's 11:30 CTD futures DV01 of the contract held after the entry
  mark (the next contract on a roll session), fixed for the trade. Rolls inside a hold pay two
  futures orders; a futures return never spans two contracts.
- R7 Costs: desk-v1 via ``ustalpha.eval.desk_cost`` at USD 3k per order. The TIPS order uses the
  nominal cash bucket nearest its remaining maturity on that day (strategy memo default; TIPS have
  no bucket); the future its root. Round trip = TIPS entry + exit + futures entry + exit (+ rolls).
- R8 Gates (development, H1 of each card decides; 18b items 1, 3, 4, 5 and the b20 regime item):
  (1) daily net mean > 0 and floored t >= 2.0, SE = max(iid, NW lag 10, NW lag 21) over every
  survey session of the window (flat days included); (2) net positive in at least two of 2018,
  2019, 2020 (daily net summed by calendar year) and positive without March-April 2020; (3) gross
  per trade >= 3 x mean round trip; (4) the same trades shifted one session later (entry and exit,
  same hedge root) keep a positive mean gross per trade, and session-one gross is at most 50% of
  mean gross per trade (both cards hold more than one session); (5) cost stress: daily net stays
  positive with every desk-v1 order (and roll) doubled and long TIPS funded at SOFR + 10 bp. Under
  100 trades: "underpowered" (cannot pass L0 on t alone). Book track: fails only (1), t >= 1.0, all
  else passes and |corr(daily net, EOM-1 proxy)| < 0.3. EOM-1 proxy = long ZF (15:30 marks,
  CTD DV01) from the third-last to the last survey session of each month.
- R9 Diagnostics never change a verdict: the 18b half-spread stress (each TIPS order charged
  max(desk-v1 x 2 in March-April 2020 else x 1, survey half-spread in real-yield bp)), level and
  slope betas (ZN yield change; UB minus ZT), concentration, impulse paths, components (inflation
  accrual, real price, financing, hedge), stale 11:30 quotes at entry (count only; the 18b stale
  filter belongs to universe scans and is not applied to these event cards).

G4 TIPSAUC-1
- A1 Events: TIPS auctions (auction table, ``security_type`` tips) with auction date in the window
  and offering at least USD 1 billion (drops the USD 25 million 2020-07-10 record, not a regular
  auction).
- A2 New issues have no FedInvest price until their issue date (data report: lag 0 business days
  to issue, 2-8 business days after the auction), so "buy the auctioned issue at its auction-day
  15:30 price" is executable only for reopenings. H1 (decision) = reopenings only. Diagnostic D1:
  for a new issue, the previous issue of the same original term (the outgoing on-the-run) bought
  on the auction day instead, pooled with the reopenings.
- A3 H1 ``TIPSAUC-1/H1/post5``: long the reopened CUSIP at the auction day's eod (results public
  13:02, before 15:30; asserted), hedged as R6, exit at the 5th session after. An auction day that
  is an early close gets no entry.
- A4 S1 ``TIPSAUC-1/S1/pre5short`` (diagnostic only; upper bound): short the reopened CUSIP at the
  eod of the 5th session before the auction, buy back at the auction day's eod; general collateral
  (the short earns the GC rate on the invoice; no specials fee). The tentative auction schedule is
  published quarterly, so the date is known in advance. No entry on an early close.

G5 TIPSSEAS-1
- S1r Decision: 13:00 on the first survey session of each month m (no entry if it is an early
  close). Issues: the on-the-run 5- and 10-year TIPS = the latest new (not reopened) issue of that
  original term whose issue date is on or before the decision day.
- S2r Known accrual: the index ratio moves through month m from ref CPI = CPI(m-3) on the 1st to
  CPI(m-2) on the 1st of m+1, both released before the 1st of m (asserted). Known accrual =
  12 x (CPI(m-2) / CPI(m-3) - 1) in bp, simple annualisation (an annual carry rate; it is the same
  for both issues). The card's "bp of yield ... bp annualised" is read as this annualised carry
  rate, not divided by each issue's duration.
- S3r Benchmark: the mean of the same quantity for the same calendar decision month in the ten
  previous years (CPI released long before). Trade when known - benchmark >= +4 bp.
- S4r Long the TIPS against its nominal future (R6) from the decision day's eod to the next
  month's first survey session (exit rules R1). The December 2020 decision would exit in 2021 and
  is not entered. Diagnostics: every month unconditionally (D1), and the months not taken (D2).
"""

import calendar
import csv
import hashlib
import json
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time
from itertools import pairwise
from math import fsum, isclose, isfinite, nan, sqrt
from pathlib import Path
from typing import Final, cast

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from numpy.typing import NDArray

from ustalpha.cashrv.cards import se_floor
from ustalpha.cashrv.curve import HEDGE_ROOTS, cash_bucket, remaining_years, survey_calendar
from ustalpha.cashrv.financing import financing_fractions, read_rates
from ustalpha.cashrv.marks import read_futures_marks
from ustalpha.cashrv.pnl import DV01_USD, SPRING_2020, OrderCosts, futures_path
from ustalpha.cashrv.windows import (
    EARLY_CLOSES,
    NY,
    development_holidays,
    ny_clock,
    read_cash_prices,
    resolve_range,
    settle_days,
)
from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.data import cash
from ustalpha.data.basis import BASIS_PATH, CONTRACT_FACE_USD
from ustalpha.eval import desk_cost

type FloatArray = NDArray[np.float64]
type ArrayLikeF = FloatArray | pd.Series | Sequence[float]

HERE: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
SAMPLE: Final = "development"
FIRST_DAY, LAST_DAY = resolve_range(SAMPLE)
CPI_PATH: Final = DATA_DIR / "macro" / "cpiaucns.csv"
RELEASES_CSV: Final = CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv"
AUCTIONS_PATH: Final = cash.SECURITIES_DIR / "auctions.parquet"
SPIKE_BP: Final = 10.0
MIN_OFFERING_USD: Final = 1e9
SEASONAL_THRESHOLD_BP: Final = 4.0
SEASONAL_YEARS: Final = 10
POWER_TRADES: Final = 100
COLORS: Final = ("#257de0", "#f47230")


class CpiNotReleasedError(ValueError):
    """A CPI month needed at a decision or mark was not yet released."""


class UnpricedError(ValueError):
    """An order cannot be filled or closed under the registered rules."""


# ---------------------------------------------------------------------------------------------
# CPI-U NSA, release times, reference CPI and index ratio
# ---------------------------------------------------------------------------------------------


def month_number(day: date) -> int:
    """Months since year 0 (a plain integer month key)."""
    return day.year * 12 + day.month - 1


def month_start(key: int) -> date:
    """First calendar day of a month key."""
    return date(key // 12, key % 12 + 1, 1)


def ny_time(day: date, hour: int, minute: int = 0) -> pd.Timestamp:
    """A New York wall-clock time as a UTC timestamp."""
    return pd.Timestamp(datetime.combine(day, time(hour, minute)), tz=NY).tz_convert("UTC")


@dataclass(frozen=True, slots=True, kw_only=True)
class Cpi:
    """CPI-U NSA levels by month key, their release times (UTC) and assumed-release months."""

    level: Mapping[int, float]
    released: Mapping[int, pd.Timestamp]
    assumed: frozenset[int]

    def check(self, key: int, at: pd.Timestamp) -> float:
        """Return the level of a month that is public at ``at``, else raise."""
        if key not in self.level or self.released[key] > at:
            msg = f"CPI for {month_start(key)} is not released by {at}"
            raise CpiNotReleasedError(msg)
        return self.level[key]


def cpi_release_schedule(path: Path, last: date) -> dict[int, pd.Timestamp]:
    """BLS CPI release times (UTC) keyed by the data month (release month minus one)."""
    out: dict[int, pd.Timestamp] = {}
    with path.open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            if row["event"] != "cpi":
                continue
            day = date.fromisoformat(row["date"])
            if day > last:
                continue
            key = month_number(day) - 1
            if key in out:
                msg = f"Two CPI releases for data month {month_start(key)}"
                raise ValueError(msg)
            hour, minute = (int(part) for part in row["time_et"].split(":"))
            out[key] = ny_time(day, hour, minute)
    return out


def assumed_release(key: int) -> pd.Timestamp:
    """The fallback release: the 15th of the following month, 08:30 New York."""
    nxt = month_start(key + 1)
    return ny_time(nxt.replace(day=15), 8, 30)


def load_cpi(path: Path, releases: Mapping[int, pd.Timestamp], cutoff: pd.Timestamp) -> Cpi:
    """Read CPI rows in month order and stop at the first month released after ``cutoff``."""
    level: dict[int, float] = {}
    released: dict[int, pd.Timestamp] = {}
    assumed: set[int] = set()
    with path.open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            key = month_number(date.fromisoformat(row["observation_date"]))
            at = releases.get(key)
            if at is None and key > max(releases):
                break  # released after the calendar's last (in-window) release
            if at is None:
                if key >= min(releases):
                    msg = f"Missing BLS release for {month_start(key)} inside the calendar"
                    raise ValueError(msg)
                at = assumed_release(key)
                assumed.add(key)
            if at > cutoff:
                break
            level[key], released[key] = float(row["CPIAUCNS"]), at
    return Cpi(level=level, released=released, assumed=frozenset(assumed))


def reference_cpi(day: date, level: Mapping[int, float]) -> float:
    """Treasury's daily reference CPI with the three-month lag, rounded to 5 decimals."""
    key = month_number(day)
    lo, hi = level[key - 3], level[key - 2]
    days = calendar.monthrange(day.year, day.month)[1]
    return round(lo + (day.day - 1) / days * (hi - lo), 5)


def index_ratio(day: date, base_cpi: float, level: Mapping[int, float]) -> float:
    """Reference CPI on ``day`` over the issue's base CPI, rounded to 5 decimals."""
    return round(reference_cpi(day, level) / base_cpi, 5)


def needed_month(day: date) -> int:
    """The latest CPI month that the reference CPI of ``day`` uses."""
    return month_number(day) - 2


def known_accrual_bp(decision_at: pd.Timestamp, cpi: Cpi) -> float:
    """Annualised index-ratio growth over the decision month, from CPI public at the decision."""
    key = month_number(decision_at.tz_convert(NY).date())
    hi, lo = cpi.check(key - 2, decision_at), cpi.check(key - 3, decision_at)
    return 12e4 * (hi / lo - 1)


def seasonal_signal(decision_at: pd.Timestamp, cpi: Cpi) -> tuple[float, float]:
    """Known accrual and its excess over the same month's mean of the previous ten years."""
    key = month_number(decision_at.tz_convert(NY).date())
    known = known_accrual_bp(decision_at, cpi)
    past = [
        12e4
        * (cpi.check(key - 12 * k - 2, decision_at) / cpi.check(key - 12 * k - 3, decision_at) - 1)
        for k in range(1, SEASONAL_YEARS + 1)
    ]
    return known, known - float(np.mean(past))


# ---------------------------------------------------------------------------------------------
# TIPS marks
# ---------------------------------------------------------------------------------------------


def real_yield_pct(
    clean: ArrayLikeF,
    coupon_pct: ArrayLikeF,
    maturity: NDArray[np.datetime64],
    settle: NDArray[np.datetime64],
) -> FloatArray:
    """Street-convention real yield (percent) of a TIPS real clean price."""
    return cash.yield_from_price(
        np.asarray(clean, dtype=float), np.asarray(coupon_pct, dtype=float), maturity, settle
    )


def real_dv01(
    yield_pct: FloatArray,
    coupon_pct: FloatArray,
    maturity: NDArray[np.datetime64],
    settle: NDArray[np.datetime64],
) -> FloatArray:
    """Price change per 100 real face for one bp of real yield (central difference)."""
    up = cash.price_from_yield(yield_pct - 0.01, coupon_pct, maturity, settle)
    down = cash.price_from_yield(yield_pct + 0.01, coupon_pct, maturity, settle)
    return np.asarray((up - down) / 2, dtype=np.float64)


@dataclass(frozen=True, slots=True, kw_only=True)
class Issue:
    """Static TIPS terms with the base CPI of the original dated date."""

    cusip: str
    coupon_pct: float
    maturity: date
    dated: date
    tenor: int
    base_cpi: float


def tips_issues(auctions: pd.DataFrame, cpi: Cpi) -> dict[str, Issue]:
    """One record per TIPS CUSIP from its first auction."""
    first = auctions.sort_values("auction_date").drop_duplicates("cusip")
    out: dict[str, Issue] = {}
    for row in first.itertuples(index=False):
        dated = pd.Timestamp(
            row.original_dated_date if pd.notna(row.original_dated_date) else row.dated_date
        ).date()
        out[str(row.cusip)] = Issue(
            cusip=str(row.cusip),
            coupon_pct=float(row.coupon_pct),
            maturity=pd.Timestamp(row.maturity).date(),
            dated=dated,
            tenor=round(float(row.term_years)),
            base_cpi=reference_cpi(dated, cpi.level),
        )
    return out


def tips_marks(rows: pd.DataFrame, issue: Issue, settle: pd.Series, cpi: Cpi) -> pd.DataFrame:
    """Daily real marks, index ratios, real DV01 and checks of one TIPS, by survey date."""
    rows = rows.sort_values("date")
    days = pd.DatetimeIndex(rows["date"]).date
    stl = pd.DatetimeIndex(settle.reindex(days).to_numpy()).to_numpy(dtype="datetime64[D]")
    n = len(rows)
    mat = np.full(n, np.datetime64(issue.maturity), dtype="datetime64[D]")
    cpn = np.full(n, issue.coupon_pct)
    eod, buy = rows["eod_px"].to_numpy(dtype=float), rows["buy_px"].to_numpy(dtype=float)
    sell = rows["sell_px"].to_numpy(dtype=float)
    y_eod, y_buy = real_yield_pct(eod, cpn, mat, stl), real_yield_pct(buy, cpn, mat, stl)
    y_sell = real_yield_pct(sell, cpn, mat, stl)
    public = pd.DatetimeIndex(rows["buy_sell_available_at"]) <= ny_clock(days, 15, 30)
    gap = 100 * (y_eod - y_buy)
    checked = np.isfinite(eod) & (eod > 0) & public & (np.abs(gap) <= SPIKE_BP + 1e-9)
    prev, nxt, _ = cash.coupon_period(stl, mat)
    accrued = issue.coupon_pct / 2 * (stl - prev).astype(float) / (nxt - prev).astype(float)
    settle_days_ = pd.DatetimeIndex(stl).date
    ratio = np.asarray([index_ratio(d, issue.base_cpi, cpi.level) for d in settle_days_])
    coupon_ratio = np.asarray(
        [index_ratio(d, issue.base_cpi, cpi.level) for d in pd.DatetimeIndex(prev).date]
    )
    cpi_ok = np.asarray(
        [
            cpi.released[needed_month(s)] <= ny_time(d, 15, 30)
            for d, s in zip(days, settle_days_, strict=True)
        ]
    )
    dv01_eod = real_dv01(y_eod, cpn, mat, stl)
    dv01_buy = real_dv01(y_buy, cpn, mat, stl)
    years = remaining_years(mat, np.asarray(days, dtype="datetime64[D]"))
    return pd.DataFrame(
        {
            "eod_px": eod,
            "buy_px": buy,
            "settle": stl,
            "real_yield_eod_pct": y_eod,
            "checked": checked,
            "accrued_real": accrued,
            "half_coupon_real": issue.coupon_pct / 2,
            "prev_coupon": prev,
            "index_ratio": ratio,
            "coupon_index_ratio": coupon_ratio,
            "cpi_ok": cpi_ok,
            "dv01_usd_per_100": ratio * dv01_eod,
            "duration_buy": 1e4 * dv01_buy / (buy + accrued),
            "half_spread_bp": np.where(public, np.maximum(0.0, 100 * (y_sell - y_buy)), np.nan),
            "bucket": cash_bucket(years),
        },
        index=pd.Index(days, name="date"),
    )


# ---------------------------------------------------------------------------------------------
# Futures: 15:30 marks with CTD-based DV01, decision-time durations
# ---------------------------------------------------------------------------------------------


def read_basis_survey() -> pd.DataFrame:
    """CTD-based futures DV01 per contract at the 11:30 survey snapshot, window only."""
    frames = [
        pd.read_parquet(
            BASIS_PATH / f"year={year}" / "part.parquet",
            columns=[
                "root",
                "session_date",
                "symbol",
                "snapshot",
                "futures_dv01_usd",
                "available_at",
            ],
            filters=[
                ("snapshot", "==", "survey"),
                ("session_date", ">=", pd.Timestamp(FIRST_DAY)),
                ("session_date", "<=", pd.Timestamp(LAST_DAY)),
            ],
        )
        for year in range(FIRST_DAY.year, LAST_DAY.year + 1)
    ]
    basis = pd.concat(frames, ignore_index=True).drop_duplicates(["root", "session_date", "symbol"])
    late = basis["available_at"] > ny_clock(pd.DatetimeIndex(basis["session_date"]).date, 13)
    if late.any():
        msg = "Survey basis rows must be public by 13:00 New York"
        raise ValueError(msg)
    return basis.assign(session_date=pd.DatetimeIndex(basis["session_date"]).date)


def futures_with_ctd_dv01(
    marks: Mapping[str, pd.DataFrame], basis: pd.DataFrame
) -> dict[str, pd.DataFrame]:
    """Replace each session's DV01 by the survey CTD DV01 of the contract held after the mark."""
    out: dict[str, pd.DataFrame] = {}
    for root, frame in marks.items():
        table = basis.loc[basis["root"].eq(root)].set_index(["session_date", "symbol"])[
            "futures_dv01_usd"
        ]
        held = frame["next_symbol"].where(frame["roll_out"], frame["symbol"])
        keys = pd.MultiIndex.from_arrays([frame.index, held.astype(str)])
        usd = table.reindex(keys).to_numpy(dtype=float)
        out[root] = frame.assign(
            dv01_lib_bp=frame["dv01_bp"], dv01_bp=usd * 1e4 / CONTRACT_FACE_USD[root]
        )
    return out


def futures_durations(morning: Mapping[str, pd.DataFrame], basis: pd.DataFrame) -> pd.DataFrame:
    """Decision-time (11:30) futures modified duration per root and session."""
    columns = {}
    for root, frame in morning.items():
        table = basis.loc[basis["root"].eq(root)].set_index(["session_date", "symbol"])[
            "futures_dv01_usd"
        ]
        keys = pd.MultiIndex.from_arrays([frame.index, frame["symbol"].astype(str)])
        dv01_pts = table.reindex(keys).to_numpy(dtype=float) * 100 / CONTRACT_FACE_USD[root]
        columns[root] = pd.Series(
            1e4 * dv01_pts / frame["mark_px"].to_numpy(dtype=float), index=frame.index
        )
    return pd.DataFrame(columns)


# ---------------------------------------------------------------------------------------------
# The lane, orders, trades and daily P&L
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Lane:
    """Everything a trade needs: calendar, settlement, financing, marks and costs."""

    sessions: tuple[date, ...]
    full: frozenset[date]
    settle: pd.Series
    fractions: pd.DataFrame
    tips: Mapping[str, pd.DataFrame]
    futures: Mapping[str, pd.DataFrame]
    durations: pd.DataFrame
    costs: OrderCosts


@dataclass(frozen=True, slots=True, kw_only=True)
class Order:
    """A decision: which TIPS, which side, when to enter and when the exit is due."""

    candidate: str
    cusip: str
    side: int
    event: date
    entry: date
    due: date
    tenor: int
    signal_bp: float = nan


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """A filled order with its hedge root and resolved exit."""

    order: Order
    exit: date
    root: str
    forced: bool


def choose_root(lane: Lane, cusip: str, day: date) -> str:
    """The future nearest in decision-time duration to the TIPS real duration."""
    target = float(lane.tips[cusip].loc[day, "duration_buy"])
    row = lane.durations.reindex([day]).iloc[0] if day in lane.durations.index else None
    if row is None or not isfinite(target):
        msg = "no decision-time duration"
        raise UnpricedError(msg)
    gaps = (row.astype(float) - target).abs().dropna()
    if gaps.empty:
        msg = "no decision-time futures duration"
        raise UnpricedError(msg)
    return str(gaps.idxmin())


def resolve(lane: Lane, order: Order, root: str | None = None) -> Trade:
    """Fill at the entry eod and find the registered exit (R1), or raise ``UnpricedError``."""
    marks = lane.tips.get(order.cusip)
    if order.entry not in lane.full or order.entry >= order.due:
        msg = "entry not a full session before the due date"
        raise UnpricedError(msg)
    if marks is None or order.entry not in marks.index:
        msg = "no TIPS mark at entry"
        raise UnpricedError(msg)
    entry = marks.loc[order.entry]
    if not bool(entry["checked"]):
        msg = "entry spike or missing EOD/BUY"
        raise UnpricedError(msg)
    if not bool(entry["cpi_ok"]):
        msg = "index ratio not public at entry"
        raise CpiNotReleasedError(msg)
    chosen = root or choose_root(lane, order.cusip, order.entry)
    fut = lane.futures[chosen]
    if order.entry not in fut.index or not float(fut.loc[order.entry, "dv01_bp"]) > 0:
        msg = "no futures mark or CTD DV01 at entry"
        raise UnpricedError(msg)
    days = [d for d in lane.sessions if d >= order.due and d in lane.full and d in fut.index]
    complete = [d for d in days if d in marks.index and np.isfinite(marks.loc[d, "eod_px"])]
    if not complete:
        msg = "no in-window exit"
        raise UnpricedError(msg)
    start = days.index(complete[0])
    for d in days[start : start + 4]:
        if d in marks.index and bool(marks.loc[d, "checked"]):
            return Trade(order=order, exit=d, root=chosen, forced=False)
    forced = [d for d in complete if days.index(d) >= start + 3]
    if not forced:
        msg = "no in-window exit"
        raise UnpricedError(msg)
    return Trade(order=order, exit=forced[0], root=chosen, forced=True)


def tips_cash_bp(
    value: FloatArray,
    coupons: FloatArray,
    gc_fraction: FloatArray,
    dv01_usd: float,
    side: int,
) -> FloatArray:
    """Daily funded P&L of a TIPS position per unit DV01 (index 0 is the entry, P&L 0).

    ``value`` is the invoice value per 100 face (dirty real x index ratio) at each session's
    settlement, ``coupons`` the inflation-adjusted coupon cash received in each interval and
    ``gc_fraction`` the ACT/360 financing fraction of each interval.
    """
    change = np.r_[0.0, np.diff(value)]
    funding = value[0] * np.r_[0.0, gc_fraction[1:]]
    return np.asarray(
        side * (change + np.r_[0.0, coupons[1:]] - funding) / dv01_usd, dtype=np.float64
    )


def inflation_bp(
    dirty_real: FloatArray, ratio: FloatArray, dv01_usd: float, side: int
) -> FloatArray:
    """The index-ratio part of the daily value change: prior dirty real price x ratio change."""
    return np.asarray(
        side * np.r_[0.0, dirty_real[:-1] * np.diff(ratio)] / dv01_usd, dtype=np.float64
    )


def _multiplier(day: date) -> int:
    return 2 if SPRING_2020[0] <= day <= SPRING_2020[1] else 1


def order_costs(
    lane: Lane, trade: Trade, days: Sequence[date], marks: pd.DataFrame
) -> tuple[FloatArray, FloatArray, FloatArray]:
    """Desk-v1 order and roll costs per session, and the 18b half-spread stress (R7, R9)."""
    fut = lane.futures[trade.root]
    fut_cost = lane.costs.per_order_bp(trade.root, 1.0)
    orders, roll, half = (np.zeros(len(days)) for _ in range(3))
    for i in (0, -1):
        bucket = int(marks["bucket"].iloc[i])
        cash_cost = lane.costs.per_order_bp(f"UST{bucket}YR", 1.0)
        orders[i] += cash_cost + fut_cost
        spread = float(marks["half_spread_bp"].iloc[i])
        mult = _multiplier(days[i])
        half[i] += max(mult * cash_cost, spread if isfinite(spread) else 0.0) + mult * fut_cost
    during = fut.loc[days[0] : days[-1]]
    switches = during.iloc[1:-1].loc[during["roll_out"].iloc[1:-1]].index
    for day in switches:
        roll[list(days).index(day)] += 2 * fut_cost
        half[list(days).index(day)] += 2 * fut_cost * _multiplier(day)
    return orders, roll, half


def daily_pnl(lane: Lane, trade: Trade) -> pd.DataFrame:
    """Daily yield-bp P&L per unit real DV01 from entry to the actual exit (inclusive)."""
    order = trade.order
    days = [d for d in lane.sessions if order.entry <= d <= trade.exit]
    marks = lane.tips[order.cusip].reindex(days)
    if not marks["cpi_ok"].fillna(value=False).all():
        msg = "index ratio used at a mark before its CPI release"
        raise CpiNotReleasedError(msg)
    accepted = marks["checked"].fillna(value=False).to_numpy(dtype=bool, copy=True)
    accepted[-1] = True
    clean = marks["eod_px"].where(accepted).ffill().to_numpy(dtype=float)
    ratio = marks["index_ratio"].to_numpy(dtype=float)
    dirty_real = clean + marks["accrued_real"].to_numpy(dtype=float)
    value = dirty_real * ratio
    stl = marks["settle"].to_numpy(dtype="datetime64[D]")
    prev = marks["prev_coupon"].to_numpy(dtype="datetime64[D]")
    paid = np.r_[False, prev[1:] > stl[:-1]]
    coupons = np.where(paid, marks["half_coupon_real"] * marks["coupon_index_ratio"], 0.0)
    fractions = lane.fractions.reindex(days)
    gc = fractions["gc_fraction"].to_numpy(dtype=float)
    sofr = fractions["sofr_per_bp_fraction"].fillna(0.0).to_numpy(dtype=float)
    dv01 = float(marks["dv01_usd_per_100"].iloc[0])
    if not (isfinite(dv01) and dv01 > 0 and np.isfinite(value).all() and np.isfinite(gc[1:]).all()):
        msg = "missing value, DV01 or funding"
        raise UnpricedError(msg)
    side = order.side
    cash_bp = tips_cash_bp(value, np.asarray(coupons, dtype=float), gc, dv01, side)
    infl = inflation_bp(dirty_real, ratio, dv01, side)
    fund = -side * value[0] * np.r_[0.0, gc[1:]] / dv01
    index = pd.Index(days)
    fut = lane.futures[trade.root]
    try:
        hedge = -side * futures_path(fut, index)
    except ValueError as exc:
        msg = "futures path unpriced"
        raise UnpricedError(msg) from exc
    orders, roll, half = order_costs(lane, trade, days, marks)
    stress = 2 * (orders + roll)
    extra_funding = (side > 0) * 10 * value[0] * np.r_[0.0, sofr[1:]] / dv01
    gross = cash_bp + hedge
    cost = orders + roll
    return pd.DataFrame(
        {
            "cash_bp": cash_bp,
            "inflation_bp": infl,
            "funding_bp": fund,
            "hedge_bp": hedge,
            "gross_bp": gross,
            "order_bp": orders,
            "roll_bp": roll,
            "cost_bp": cost,
            "net_bp": gross - cost,
            "stress_net_bp": gross - stress - extra_funding,
            "halfspread_net_bp": gross - half,
        },
        index=index,
    )


# ---------------------------------------------------------------------------------------------
# Books, statistics and gates
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Book:
    """Filled trades, their ledgers, the daily sum over the window and skipped orders."""

    trades: tuple[Trade, ...]
    ledgers: tuple[pd.DataFrame, ...]
    daily: pd.DataFrame
    summary: pd.DataFrame
    skipped: Mapping[str, int]


def run_book(
    lane: Lane, orders: Iterable[Order], roots: Sequence[str | None] | None = None
) -> Book:
    """Fill, mark and aggregate orders; daily and per-trade sums must conserve."""
    trades: list[Trade] = []
    ledgers: list[pd.DataFrame] = []
    skipped: Counter[str] = Counter()
    listed = list(orders)
    for i, order in enumerate(listed):
        try:
            trade = resolve(lane, order, None if roots is None else roots[i])
            ledger = daily_pnl(lane, trade)
        except UnpricedError as exc:
            skipped[str(exc)] += 1
            continue
        trades.append(trade)
        ledgers.append(ledger)
    columns = [
        "cash_bp", "inflation_bp", "funding_bp", "hedge_bp", "gross_bp", "order_bp", "roll_bp",
        "cost_bp", "net_bp", "stress_net_bp", "halfspread_net_bp",
    ]  # fmt: skip
    index = pd.Index(lane.sessions)
    if ledgers:
        daily = pd.concat(ledgers).groupby(level=0).sum().reindex(index, fill_value=0.0)[columns]
    else:
        daily = pd.DataFrame(0.0, index=index, columns=columns)
    summary = pd.DataFrame(
        [
            {
                **ledger[columns].sum().to_dict(),
                "session_1_gross_bp": float(ledger["gross_bp"].iloc[1]),
                "entry": t.order.entry,
                "exit": t.exit,
                "event": t.order.event,
                "year": t.order.entry.year,
                "tenor": t.order.tenor,
                "root": t.root,
                "forced": t.forced,
                "cusip": t.order.cusip,
                "signal_bp": t.order.signal_bp,
            }
            for t, ledger in zip(trades, ledgers, strict=True)
        ]
    )
    for column in ("gross_bp", "cost_bp", "net_bp"):
        if ledgers and not isclose(
            fsum(daily[column]), fsum(summary[column]), rel_tol=0, abs_tol=1e-9
        ):
            msg = f"daily and trade P&L do not conserve in {column}"
            raise AssertionError(msg)
    return Book(
        trades=tuple(trades),
        ledgers=tuple(ledgers),
        daily=daily,
        summary=summary,
        skipped=dict(skipped),
    )


def shifted_orders(lane: Lane, book: Book) -> tuple[list[Order], list[str | None]]:
    """The same trades one session later (entry and exit), same hedge root."""
    position = {d: i for i, d in enumerate(lane.sessions)}
    orders: list[Order] = []
    roots: list[str | None] = []
    for trade in book.trades:
        i, j = position[trade.order.entry] + 1, position[trade.exit] + 1
        if j >= len(lane.sessions):
            continue
        orders.append(replace(trade.order, entry=lane.sessions[i], due=lane.sessions[j]))
        roots.append(trade.root)
    return orders, roots


type Numbers = dict[str, float | int]


def finite(values: Mapping[str, float | int | bool]) -> Numbers:
    """Keep defined numbers only (JSON and trials must be finite)."""
    return {k: (int(v) if isinstance(v, bool) else v) for k, v in values.items() if isfinite(v)}


def eom_proxy(lane: Lane) -> pd.Series:
    """Daily EOM-1 proxy: long ZF from the third-last to the last survey session of each month."""
    index = pd.Index(lane.sessions)
    out = pd.Series(0.0, index=index)
    zf = lane.futures["ZF"]
    months = pd.Series(lane.sessions, index=index).groupby(
        [d.year * 12 + d.month for d in lane.sessions]
    )
    for _, block in months:
        days = list(block)
        if len(days) < 4:
            continue
        window = pd.Index(days[-4:])
        try:
            path = futures_path(zf, window)
        except ValueError:
            continue
        out.loc[window] += path
    return out


def factor_changes(lane: Lane) -> pd.DataFrame:
    """Daily 15:30 yield changes in bp (positive = yields up): ZN level and UB minus ZT slope."""
    index = pd.Index(lane.sessions)
    previous = index.to_series().shift(1)

    def dy(root: str) -> pd.Series:
        marks = lane.futures[root]
        adjacent = marks.index.to_series().shift(1).reindex(index).eq(previous)
        move = -100 * (marks["mark_px"] - marks["prev_px"]) / marks["dv01_lib_bp"].shift()
        return move.reindex(index).where(adjacent)

    return pd.DataFrame({"level": dy("ZN"), "slope": dy("UB") - dy("ZT")}, index=index)


def exposure(book: Book, factors: pd.DataFrame) -> Numbers:
    """OLS of daily net on level and slope over sessions with an open position after entry."""
    active = pd.Series(False, index=book.daily.index)
    for trade in book.trades:
        active.loc[(active.index > trade.order.entry) & (active.index <= trade.exit)] = True
    frame = factors.assign(net=book.daily["net_bp"]).loc[active].dropna()
    if len(frame) < 20:
        return {}
    x = np.column_stack([np.ones(len(frame)), frame["level"], frame["slope"]])
    beta, *_ = np.linalg.lstsq(x, frame["net"].to_numpy(dtype=float), rcond=None)
    fitted = x[:, 1:] @ beta[1:]
    resid = frame["net"].to_numpy(dtype=float) - fitted
    total = ((frame["net"] - frame["net"].mean()) ** 2).sum()
    full = pd.Series(0.0, index=book.daily.index)
    full.loc[frame.index] = resid
    full.loc[~full.index.isin(frame.index)] = book.daily["net_bp"].loc[
        ~book.daily.index.isin(frame.index)
    ]
    info = se_floor(full.to_numpy(dtype=float))
    return finite(
        {
            "active_days": len(frame),
            "beta_level_bp_per_bp": float(beta[1]),
            "beta_slope_bp_per_bp": float(beta[2]),
            "r_squared": float(1 - (resid**2).sum() / total) if total > 0 else nan,
            "net_ex_level_slope_daily_bp": info.mean_bp,
            "net_ex_level_slope_daily_t": info.t,
        }
    )


def concentration(book: Book) -> Numbers:
    """Best day and trade shares, leave-one-year-out t, and without the best 1% of trades."""
    daily, trades = book.daily["net_bp"], book.summary
    total = float(daily.sum())
    years = np.asarray([d.year for d in daily.index])
    k = max(1, int(np.ceil(0.01 * len(trades))))
    values: dict[str, float | int] = {
        "net_total_bp": total,
        "best_day_share": float(daily.max() / total) if total > 0 else nan,
        "best_trade_share": float(trades["net_bp"].max() / total) if total > 0 else nan,
        "net_bp_per_trade_without_best_1pct": float(
            trades["net_bp"].nsmallest(len(trades) - k).mean()
        )
        if len(trades) > k
        else nan,
        "hit_rate": float(trades["net_bp"].gt(0).mean()),
        "net_without_best_5_days_bp": total - float(daily.nlargest(5).sum()),
    }
    for year in sorted(set(years)):
        info = se_floor(daily.to_numpy(dtype=float)[years != year])
        values[f"net_daily_t_without_{year}"] = info.t
    return finite(values)


def by_group(summary: pd.DataFrame, key: str) -> dict[str, Numbers]:
    """Per-trade gross, cost and net by a summary column."""
    return {
        str(name): finite(
            {
                "trades": len(rows),
                "gross_bp_per_trade": float(rows["gross_bp"].mean()),
                "cash_bp_per_trade": float(rows["cash_bp"].mean()),
                "inflation_bp_per_trade": float(rows["inflation_bp"].mean()),
                "hedge_bp_per_trade": float(rows["hedge_bp"].mean()),
                "round_trip_bp": float(rows["cost_bp"].mean()),
                "net_bp_per_trade": float(rows["net_bp"].mean()),
            }
        )
        for name, rows in summary.groupby(key)
    }


def score(book: Book, delayed: Book, eom: pd.Series) -> tuple[Numbers, dict[str, bool]]:
    """Registered development gates (R8) and supporting metrics."""
    daily, trades = book.daily, book.summary
    n = len(trades)
    info = se_floor(daily["net_bp"].to_numpy(dtype=float))
    gross_info = se_floor(daily["gross_bp"].to_numpy(dtype=float))
    idx = pd.DatetimeIndex(daily.index)
    spring = (idx >= pd.Timestamp(SPRING_2020[0])) & (idx <= pd.Timestamp(SPRING_2020[1]))
    by_year = {
        y: float(daily["net_bp"].to_numpy()[idx.year == y].sum()) for y in (2018, 2019, 2020)
    }
    ex_spring = float(daily["net_bp"].to_numpy()[~spring].sum())
    gross = float(trades["gross_bp"].mean()) if n else nan
    cost = float(trades["cost_bp"].mean()) if n else nan
    shifted = float(delayed.summary["gross_bp"].mean()) if len(delayed.summary) else nan
    first = float(trades["session_1_gross_bp"].mean()) if n else nan
    share = first / gross if gross > 0 else nan
    stress = float(daily["stress_net_bp"].mean())
    corr = float(np.corrcoef(daily["net_bp"], eom.reindex(daily.index))[0, 1]) if n else nan
    gates = {
        "net_and_t": info.mean_bp > 0 and info.t >= 2.0,
        "regime": sum(v > 0 for v in by_year.values()) >= 2 and ex_spring > 0,
        "gross_cost": n > 0 and gross >= 3 * cost,
        "delay_and_session_one": shifted > 0 and isfinite(share) and share <= 0.5,
        "cost_stress": stress > 0,
    }
    metrics: dict[str, float | int] = {
        "trades": n,
        "sessions": len(daily),
        "gross_bp_per_trade": gross,
        "round_trip_bp_per_trade": cost,
        "net_bp_per_trade": float(trades["net_bp"].mean()) if n else nan,
        "gross_over_round_trip": gross / cost if cost > 0 else nan,
        "net_daily_bp": info.mean_bp,
        "net_usd_per_day": info.mean_bp * DV01_USD,
        "net_daily_t": info.t,
        "net_iid_se_bp": info.iid_se_bp,
        "net_nw10_se_bp": info.nw10_se_bp,
        "net_nw21_se_bp": info.nw21_se_bp,
        "gross_daily_bp": gross_info.mean_bp,
        "gross_daily_t": gross_info.t,
        **{f"net_{y}_bp": v for y, v in by_year.items()},
        "net_ex_march_april_2020_bp": ex_spring,
        "shifted_gross_bp_per_trade": shifted,
        "shifted_trades": len(delayed.summary),
        "session_1_gross_bp_per_trade": first,
        "session_1_gross_share": share,
        "stress_net_daily_bp": stress,
        "halfspread_stress_net_daily_bp": float(daily["halfspread_net_bp"].mean()),
        "corr_with_eom1_proxy": corr,
        "forced_exits": int(trades["forced"].sum()) if n else 0,
        "cash_bp_per_trade": float(trades["cash_bp"].mean()) if n else nan,
        "inflation_bp_per_trade": float(trades["inflation_bp"].mean()) if n else nan,
        "funding_bp_per_trade": float(trades["funding_bp"].mean()) if n else nan,
        "hedge_bp_per_trade": float(trades["hedge_bp"].mean()) if n else nan,
    }
    return finite(metrics), gates


def verdict(metrics: Numbers, gates: Mapping[str, bool]) -> dict[str, object]:
    """L0 verdict, the underpowered mark and the book-track flag."""
    n = int(metrics.get("trades", 0))
    underpowered = n < POWER_TRADES
    t = float(metrics.get("net_daily_t", nan))
    others = all(v for k, v in gates.items() if k != "net_and_t")
    corr = float(metrics.get("corr_with_eom1_proxy", nan))
    book_track = (
        not gates["net_and_t"]
        and isfinite(t)
        and t >= 1.0
        and others
        and isfinite(corr)
        and abs(corr) < 0.3
    )
    passed = all(gates.values())
    failed = [k for k, v in gates.items() if not v]
    if passed and not underpowered:
        text = "passes L0"
    elif passed:
        text = "all gates pass but underpowered: Claude's review"
    else:
        text = "rejected at L0"
    return {
        "gates": dict(gates),
        "failed": failed,
        "underpowered": underpowered,
        "book_track": book_track,
        "verdict": text,
    }


def impulse(lane: Lane, book: Book, before: int, after: int) -> list[Numbers]:
    """Mean cumulative gross around entry (session 0) with iid 95% bands across events."""
    position = {d: i for i, d in enumerate(lane.sessions)}
    paths: list[pd.Series] = []
    for trade in book.trades:
        i = position[trade.order.entry]
        lo, hi = i - before, min(i + after, len(lane.sessions) - 1)
        if lo < 0:
            continue
        order = replace(trade.order, entry=lane.sessions[lo], due=lane.sessions[hi])
        probe = Trade(order=order, exit=lane.sessions[hi], root=trade.root, forced=False)
        try:
            ledger = daily_pnl(lane, probe)
        except UnpricedError, ValueError:
            continue
        cum = ledger["gross_bp"].cumsum().to_numpy(dtype=float)
        cum = cum - cum[before]
        paths.append(pd.Series(cum, index=range(-before, -before + len(cum))))
    if not paths:
        return []
    frame = pd.concat(paths, axis=1)
    out: list[Numbers] = []
    for k, row in frame.iterrows():
        values = row.dropna()
        n = len(values)
        sd = float(values.std(ddof=1)) if n > 1 else nan
        mean = float(values.mean())
        out.append(
            finite(
                {
                    "session": int(cast("int", k)),
                    "events": n,
                    "mean_gross_bp": mean,
                    "lower_95_bp": mean - 1.96 * sd / sqrt(n) if n > 1 else nan,
                    "upper_95_bp": mean + 1.96 * sd / sqrt(n) if n > 1 else nan,
                }
            )
        )
    return out


# ---------------------------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Lane, CPI, TIPS terms, auctions and data-read log."""

    lane: Lane
    cpi: Cpi
    issues: Mapping[str, Issue]
    auctions: pd.DataFrame
    reads: Mapping[str, str]


def read_tips_auctions() -> pd.DataFrame:
    """TIPS auctions with auction date on or before the window end (pre-window terms included)."""
    frame = pd.read_parquet(
        AUCTIONS_PATH,
        filters=[("auction_date", "<=", pd.Timestamp(LAST_DAY)), ("security_type", "==", "tips")],
    )
    return frame.sort_values("auction_date", ignore_index=True)


def build_inputs() -> Inputs:
    """Read every source once, bounded to the development window (and CPI by release)."""
    cutoff = ny_time(LAST_DAY, 23, 59)
    releases = cpi_release_schedule(RELEASES_CSV, LAST_DAY)
    cpi = load_cpi(CPI_PATH, releases, cutoff)
    auctions = read_tips_auctions()
    issues = tips_issues(auctions, cpi)
    prices = read_cash_prices(sample=SAMPLE)
    sessions = survey_calendar(prices, sample=SAMPLE)
    settles = settle_days(sessions, development_holidays())
    settle = pd.Series(settles, index=pd.Index(sessions))
    rates = read_rates(sample=SAMPLE)
    fractions = financing_fractions(rates, sessions, list(settles.date)).fractions
    tips_rows = prices.loc[prices["security_type"].eq("tips") & prices["cusip"].isin(issues)]
    tips: dict[str, pd.DataFrame] = {}
    for cusip, rows in tips_rows.groupby("cusip"):
        issue = issues[str(cusip)]
        tips[issue.cusip] = tips_marks(rows, issue, settle, cpi)
    basis = read_basis_survey()
    evening = futures_with_ctd_dv01(read_futures_marks(sample=SAMPLE), basis)
    morning = read_futures_marks(sample=SAMPLE, morning=True)
    durations = futures_durations(morning, basis)
    full = frozenset(sessions) - EARLY_CLOSES
    lane = Lane(
        sessions=sessions,
        full=full,
        settle=settle,
        fractions=fractions,
        tips=tips,
        futures=evening,
        durations=durations,
        costs=OrderCosts(models=desk_cost.load()),
    )
    reads = {
        "cpi_levels_last_observation_month": str(month_start(max(cpi.level))),
        "cpi_levels_last_release": str(max(cpi.released.values()).tz_convert(NY).date()),
        "cpi_release_calendar_last": str(max(releases.values()).tz_convert(NY).date()),
        "cpi_months_with_assumed_release": str(len(cpi.assumed)),
        "auctions_last_auction_date": str(auctions["auction_date"].max().date()),
        "fedinvest_last_date": str(max(sessions)),
        "futures_marks_last_session": str(max(max(f.index) for f in evening.values())),
        "basis_survey_last_session": str(max(basis["session_date"])),
        "funding_rates_last_date": str(pd.Timestamp(rates["date"].max()).date()),
    }
    return Inputs(lane=lane, cpi=cpi, issues=issues, auctions=auctions, reads=reads)


# ---------------------------------------------------------------------------------------------
# Card schedules
# ---------------------------------------------------------------------------------------------


def shift_full(lane: Lane, day: date) -> date | None:
    """The first full session on or after ``day``."""
    later = [d for d in lane.sessions if d >= day and d in lane.full]
    return later[0] if later else None


def auction_orders(inputs: Inputs) -> dict[str, list[Order]]:
    """G4 orders: H1 (reopenings), S1 (pre-auction short) and D1 (new issues by proxy)."""
    lane, auctions = inputs.lane, inputs.auctions
    position = {d: i for i, d in enumerate(lane.sessions)}
    events = auctions.loc[
        auctions["auction_date"].between(pd.Timestamp(FIRST_DAY), pd.Timestamp(LAST_DAY))
        & auctions["offering_amt_usd"].ge(MIN_OFFERING_USD)
    ]
    new_issues = auctions.loc[~auctions["reopening"]].sort_values("issue_date")
    out: dict[str, list[Order]] = {"H1": [], "S1": [], "D1": [], "early_close_or_no_session": []}
    for row in events.itertuples(index=False):
        day = pd.Timestamp(row.auction_date).date()
        tenor = round(float(row.term_years))
        if day not in position or day not in lane.full:
            out["early_close_or_no_session"].append(
                Order(
                    candidate="",
                    cusip=str(row.cusip),
                    side=1,
                    event=day,
                    entry=day,
                    due=day,
                    tenor=tenor,
                )
            )
            continue
        if pd.Timestamp(row.results_at_utc) > ny_time(day, 15, 30):
            msg = "auction results after the 15:30 execution"
            raise AssertionError(msg)
        i = position[day]
        due = shift_full(lane, lane.sessions[i + 5]) if i + 5 < len(lane.sessions) else None
        if row.reopening:
            cusip = str(row.cusip)
        else:
            older = new_issues.loc[
                new_issues["term_years"].round().eq(tenor)
                & new_issues["issue_date"].le(pd.Timestamp(day))
            ]
            cusip = str(older["cusip"].iloc[-1])
        if due is not None:
            long = Order(
                candidate="TIPSAUC-1/H1/post5" if row.reopening else "TIPSAUC-1/D1/newproxy5",
                cusip=cusip,
                side=1,
                event=day,
                entry=day,
                due=due,
                tenor=tenor,
            )
            out["D1"].append(long)
            if row.reopening:
                out["H1"].append(long)
        if row.reopening and i >= 5:
            out["S1"].append(
                Order(
                    candidate="TIPSAUC-1/S1/pre5short",
                    cusip=cusip,
                    side=-1,
                    event=day,
                    entry=lane.sessions[i - 5],
                    due=day,
                    tenor=tenor,
                )
            )
    return out


def otr_tips(auctions: pd.DataFrame, day: date, tenor: int) -> str:
    """The latest new issue of an original term issued on or before ``day``."""
    new = auctions.loc[
        ~auctions["reopening"]
        & auctions["term_years"].round().eq(tenor)
        & auctions["issue_date"].le(pd.Timestamp(day))
        & auctions["auction_date"].le(pd.Timestamp(day))
    ].sort_values("issue_date")
    return str(new["cusip"].iloc[-1])


def seasonal_orders(inputs: Inputs) -> tuple[dict[str, list[Order]], list[Numbers]]:
    """G5 orders for every month (signal attached) and the decision log (aggregate numbers)."""
    lane = inputs.lane
    firsts: dict[int, date] = {}
    for d in lane.sessions:
        firsts.setdefault(month_number(d), d)
    keys = sorted(firsts)
    out: dict[str, list[Order]] = {"H1": [], "all": [], "not_taken": []}
    log: list[Numbers] = []
    for key, nxt in pairwise(keys):
        day, due = firsts[key], firsts[nxt]
        decision = ny_time(day, 13)
        known, excess = seasonal_signal(decision, inputs.cpi)
        take = excess >= SEASONAL_THRESHOLD_BP
        log.append(
            {
                "month": day.month,
                "year": day.year,
                "known_accrual_bp": known,
                "excess_bp": excess,
                "take": int(take),
                "early_close": int(day not in lane.full),
            }
        )
        for tenor in (5, 10):
            order = Order(
                candidate="TIPSSEAS-1/H1/feb_may",
                cusip=otr_tips(inputs.auctions, day, tenor),
                side=1,
                event=day,
                entry=day,
                due=due,
                tenor=tenor,
                signal_bp=excess,
            )
            out["all"].append(replace(order, candidate="TIPSSEAS-1/D1/allmonths"))
            if take:
                out["H1"].append(order)
            else:
                out["not_taken"].append(replace(order, candidate="TIPSSEAS-1/D2/nottaken"))
    return out, log


# ---------------------------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------------------------


def code_hash() -> str:
    """SHA-256 of this script."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def trial_rows(candidate: str, metrics: Numbers, note: str) -> list[dict[str, object]]:
    """Trial-ledger rows for one candidate (finite values only)."""
    units = {
        "trades": "count",
        "shifted_trades": "count",
        "forced_exits": "count",
        "sessions": "count",
        "net_daily_t": "t",
        "gross_daily_t": "t",
        "gross_over_round_trip": "ratio",
        "session_1_gross_share": "ratio",
        "corr_with_eom1_proxy": "correlation",
        "net_usd_per_day": "usd",
    }
    n = int(metrics.get("trades", 0))
    sha = code_hash()
    return [
        {
            "candidate_id": candidate,
            "run_id": RUN_ID,
            "sample": SAMPLE,
            "metric": metric,
            "value": float(value),
            "unit": units.get(metric, "bp"),
            "n_obs": n,
            "cost_id": "desk-v1",
            "code": sha,
            "status": "ok",
            "note": note,
        }
        for metric, value in metrics.items()
        if isfinite(value)
    ]


def figures(
    g4_path: Sequence[Numbers], s1_path: Sequence[Numbers], books: Mapping[str, Book]
) -> None:
    """Two aggregate figures: G4 impulse path and cumulative daily net of both H1 rules."""
    fig, ax = plt.subplots(figsize=(7, 4))
    for path, label, color in ((g4_path, "TIPSAUC-1 H1 events (long, hedged)", COLORS[0]),):
        x = [int(p["session"]) for p in path]
        ax.plot(x, [float(p["mean_gross_bp"]) for p in path], color=color, lw=2, label=label)
        ax.fill_between(
            x,
            [float(p.get("lower_95_bp", nan)) for p in path],
            [float(p.get("upper_95_bp", nan)) for p in path],
            color=color,
            alpha=0.15,
            lw=0,
        )
    del s1_path
    ax.axvline(0, color="#9c9c9c", lw=1)
    ax.axvline(5, color="#9c9c9c", lw=1, ls=":")
    ax.axhline(0, color="#9c9c9c", lw=0.8)
    ax.set_xlabel("survey sessions from the reopening auction day (0 = auction-day 15:30 entry)")
    ax.set_ylabel("mean cumulative gross, bp per unit real DV01")
    ax.set_title("TIPSAUC-1: hedged TIPS around reopening auctions, 2018-2020")
    ax.grid(alpha=0.2)
    ax.legend(frameon=False, loc="best")
    fig.tight_layout()
    fig.savefig(HERE / "fig1_tipsauc_impulse.png", dpi=120)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(7, 4))
    for (label, book), color in zip(books.items(), COLORS, strict=True):
        cum = book.daily["net_bp"].cumsum() * DV01_USD / 1e3
        ax.plot(pd.DatetimeIndex(cum.index), cum.to_numpy(), color=color, lw=2, label=label)
    ax.axhline(0, color="#9c9c9c", lw=0.8)
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(1, 7)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.set_ylabel("cumulative net, USD thousands at USD 3k DV01")
    ax.set_title("Cumulative daily net at desk-v1, development 2018-2020")
    ax.grid(alpha=0.2)
    ax.legend(frameon=False, loc="best")
    fig.tight_layout()
    fig.savefig(HERE / "fig2_cumulative_net.png", dpi=120)
    plt.close(fig)


def main() -> None:
    """Run both cards and write results, trials and figures."""
    inputs = build_inputs()
    lane = inputs.lane
    eom = eom_proxy(lane)
    factors = factor_changes(lane)
    results: dict[str, object] = {
        "run_id": RUN_ID,
        "sample": SAMPLE,
        "data_reads": dict(inputs.reads),
    }
    trials: list[dict[str, object]] = []
    # Round trips stated before any return (desk-v1, bp per unit DV01, USD 3k per order).
    results["round_trips_stated_before_returns"] = {
        **{
            f"tips_bucket_{b}y": 2 * lane.costs.per_order_bp(f"UST{b}YR", 1.0)
            for b in (5, 7, 10, 20, 30)
        },
        **{f"future_{root}": 2 * lane.costs.per_order_bp(root, 1.0) for root in HEDGE_ROOTS},
    }
    g4 = auction_orders(inputs)
    g5, g5_log = seasonal_orders(inputs)

    def full_run(orders: list[Order]) -> tuple[Book, Book, Numbers, dict[str, bool]]:
        book = run_book(lane, orders)
        shifted, roots = shifted_orders(lane, book)
        delayed = run_book(lane, shifted, roots)
        metrics, gates = score(book, delayed, eom)
        return book, delayed, metrics, gates

    cards: dict[str, object] = {}
    books: dict[str, Book] = {}
    paths: dict[str, list[Numbers]] = {}
    plan = {
        "TIPSAUC-1/H1/post5": (g4["H1"], "decision", (5, 10)),
        "TIPSAUC-1/S1/pre5short": (g4["S1"], "diagnostic only (upper bound, GC)", (5, 5)),
        "TIPSAUC-1/D1/newproxy5": (
            g4["D1"],
            "diagnostic: H1 plus new issues by same-tenor proxy",
            (5, 10),
        ),
        "TIPSSEAS-1/H1/feb_may": (g5["H1"], "decision", (5, 25)),
        "TIPSSEAS-1/D1/allmonths": (g5["all"], "diagnostic: every month, unconditional", (5, 25)),
        "TIPSSEAS-1/D2/nottaken": (g5["not_taken"], "diagnostic: months not taken", (5, 25)),
    }
    for candidate, (orders, role, (before, after)) in plan.items():
        book, delayed, metrics, gates = full_run(orders)
        books[candidate] = book
        entry: dict[str, object] = {
            "role": role,
            "orders": len(orders),
            "skipped": dict(book.skipped),
            "metrics": metrics,
            "by_year": by_group(book.summary, "year") if len(book.summary) else {},
            "by_tenor": by_group(book.summary, "tenor") if len(book.summary) else {},
            "by_hedge_root": by_group(book.summary, "root") if len(book.summary) else {},
            "concentration": concentration(book) if len(book.summary) else {},
            "exposure": exposure(book, factors),
            "delayed_skipped": dict(delayed.skipped),
        }
        if role == "decision":
            entry.update(verdict(metrics, gates))
            paths[candidate] = impulse(lane, book, before, after)
            entry["impulse_path"] = paths[candidate]
        else:
            entry["gates_for_reference"] = dict(gates)
        if candidate.startswith("TIPSSEAS") and len(book.summary):
            s = book.summary
            entry["signal_vs_gross_corr"] = finite(
                {"corr": float(np.corrcoef(s["signal_bp"], s["gross_bp"])[0, 1])}
            )
        stale = sum(
            int(
                (marks := lane.tips[t.order.cusip]).index.get_loc(t.order.entry) > 0
                and marks["buy_px"].shift().loc[t.order.entry] == marks.loc[t.order.entry, "buy_px"]
            )
            for t in book.trades
        )
        entry["entries_with_unchanged_1130_quote"] = stale
        cards[candidate] = entry
        trials.extend(
            trial_rows(
                candidate, metrics, f"L0 batch 21 {candidate} ({role}; Claude background agent)"
            )
        )
    results["cards"] = cards
    results["g5_decisions"] = {
        "months": len(g5_log),
        "taken": sum(int(r["take"]) for r in g5_log),
        "taken_by_calendar_month": dict(Counter(int(r["month"]) for r in g5_log if r["take"])),
        "mean_excess_bp_taken": float(np.mean([r["excess_bp"] for r in g5_log if r["take"]])),
        "mean_excess_bp_not_taken": float(
            np.mean([r["excess_bp"] for r in g5_log if not r["take"]])
        ),
    }
    results["g4_events"] = {
        "reopenings": len(g4["H1"]),
        "all_auctions_priced_or_proxied": len(g4["D1"]),
        "skipped_early_close_or_no_session": [
            str(o.event) for o in g4["early_close_or_no_session"]
        ],
    }
    figures(
        paths["TIPSAUC-1/H1/post5"],
        [],
        {
            "TIPSAUC-1 H1 (reopenings, 5 sessions)": books["TIPSAUC-1/H1/post5"],
            "TIPSSEAS-1 H1 (known accrual >= +4 bp)": books["TIPSSEAS-1/H1/feb_may"],
        },
    )
    (HERE / "results.json").write_text(json.dumps(results, indent=2, sort_keys=False) + "\n")
    (HERE / "trials.jsonl").write_text("".join(json.dumps(row) + "\n" for row in trials))
    for candidate, entry in cards.items():
        data = cast("dict[str, object]", entry)
        m = cast("Numbers", data["metrics"])
        print(
            candidate,
            data.get("verdict", data["role"]),
            {k: round(float(v), 3) for k, v in m.items()},
        )


if __name__ == "__main__":
    main()
