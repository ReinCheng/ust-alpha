# ruff: noqa: PLR0917
"""CLOCKCASH-1 screen J: CLOCKWF-1's frozen machine on twelve cash Treasury spread instruments.

Binding text: ``research/signals/L0/batch_2026-12-09_b45_clockcash.md``. The clock calendar, the
walk-forward selection (``select_year``), the equal-risk sizing (``size_year``), the netted daily
ledger, the statistics and the placebo calendars are imported unchanged from the frozen
``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` (its sha256 is asserted before
import). The cash side is built here, independently of screen I. Run from the repo root::

    uv run --locked python research/signals/L0/claude/b45j/run_b45j.py

Every input is cut at 2024-12-31 (``guard``); test years after 2024 are refused (there is no
post-pass mode in this script). Outputs are aggregates only (no price level, no cost parameter).
"""

import argparse
import hashlib
import importlib.util
import itertools
import json
import math
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.config import DATA_DIR
from ustalpha.data import cash, funding
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series
from ustalpha.screen.marks import held_contract_returns
from ustalpha.screen.verdict import newey_west_t

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

HERE: Final = Path(__file__).resolve().parent
FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA256: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"


def load_frozen() -> ModuleType:
    """Import the frozen CLOCKWF-1 machine after checking its hash (Amendment 2 version)."""
    digest = hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest()
    if digest != FROZEN_SHA256:
        msg = f"frozen machine changed: sha256 {digest}"
        raise RuntimeError(msg)
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b45j", FROZEN_PATH)
    if spec is None or spec.loader is None:
        msg = f"cannot load {FROZEN_PATH.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


F: Final = load_frozen()

CARD: Final = "CLOCKCASH-1"
CANDIDATE: Final = "CLOCKCASH-1/H1/b45j"
RUN_ID: Final = "claude-r1-20261209"
COST_ID: Final = "desk-v1"
SEAL_END: Final = date(2024, 12, 31)
CASH_START: Final = date(2011, 7, 1)  # first FedInvest price date on disk
ISSUES_FROM: Final = pd.Timestamp("2005-01-01")  # older issues never on the run after 2011-07
TEST_YEARS: Final = tuple(range(2014, 2025))
PERIODS: Final[dict[str, tuple[int, int]]] = {"2014-2018": (2014, 2018), "2019-2024": (2019, 2024)}
SAMPLE_OF: Final = {"2014-2018": "development", "2019-2024": "validation"}
DECISION: Final = "2019-2024"
EOD_MIN: Final = 930  # FedInvest END OF DAY ~ 15:30 New York (minute of day, time codes only)
FUT_FIRST, FUT_LAST = 900, 929  # bars starting 15:00-15:29 New York; the last close is 15:30
WINDOW_OFFSETS: Final[dict[str, tuple[int, int]]] = {
    "W1": (-3, -1),
    "W2": (-1, 0),
    "W4": (0, 2),
    "W5": (2, 5),
}
TENORS: Final = (2, 5, 10, 30)
FUTURE_OF: Final = {2: "ZT", 5: "ZF", 10: "ZN", 30: "UB"}
FUT_ROOTS: Final = tuple(FUTURE_OF.values())
CASH_SLOTS: Final = tuple(f"{k}{t}" for k in ("OTR", "OFF") for t in TENORS)
INSTRUMENTS: Final[dict[str, tuple[tuple[str, float], ...]]] = {
    **{f"OTR-OFF{t}": ((f"OTR{t}", 1.0), (f"OFF{t}", -1.0)) for t in TENORS},
    **{f"BASIS{t}": ((f"OTR{t}", 1.0), (FUTURE_OF[t], -1.0)) for t in TENORS},
    "FLY2s5s10s": (("OTR2", 1.0), ("OTR5", -2.0), ("OTR10", 1.0)),
    "FLY5s10s30s": (("OTR5", 1.0), ("OTR10", -2.0), ("OTR30", 1.0)),
    "STEEP2s10s": (("OTR2", 1.0), ("OTR10", -1.0)),
    "STEEP10s30s": (("OTR10", 1.0), ("OTR30", -1.0)),
}
N_PLACEBO: Final = 200
SEED: Final = F.SEED
PASS_CORR: Final = 0.3
BP_PER_DAY_OF_PCT: Final = 1 / 36_000  # percent per annum, ACT/360, one night
BP_PER_DAY_OF_BP: Final = 1 / 3_600_000  # bp per annum, ACT/360, one night
ORIGIN: Final = np.datetime64("2010-01-01", "D")
LAST_NIGHT: Final = np.datetime64("2025-02-01", "D")  # calendar arithmetic only, no data

RULINGS: Final = (
    "1 Machine: clockwf1_frozen.py (sha256 8a0b623d..., Amendment 2) imported unchanged: its "
    "calendar (sessions = days with a ZN 15:00 mark), its 21 clocks and event sessions, "
    "select_year (training NW t automatic lag >= 2.5, same sign in both halves, n >= 30, one cell "
    "per clock by highest t, sign of the training mean gross), size_year (equal risk, one scale a "
    "year), ledger (netting of orders of one instrument at one mark), period_stats, sharpe and "
    "placebo_clocks. Only the windows, instruments and data are new.",
    "2 Windows (daily, all mark to mark): W1 eod D-3 to eod D-1; W2 eod D-1 to eod D; W4 eod D to "
    "eod D+2; W5 eod D+2 to eod D+5, in master sessions. 21 clocks x 4 windows x 12 instruments "
    "= 1008 cells. An event is traded in the test year of its entry session; training for year Y "
    "uses events whose exit session is before 1 January Y (frozen select_year).",
    "3 Cash prices: FedInvest eod_px (clean, per 100, ~15:30 New York) of nominal notes and bonds "
    "2011-07-01..2024-12-31, read only on master sessions. A session without a price for a CUSIP "
    "is skipped; the next priced session's return spans it. A FedInvest price on a non-master day "
    "is not used.",
    "4 On-the-run: per original term (2, 5, 10, 30 years; new issues only, reopenings and cash "
    "management bills excluded, notes and bonds pooled, term rounded, issued from 2005), the "
    "on-the-run issue on "
    "session t is the latest new issue with issue date <= t, and the first off-the-run is the new "
    "issue auctioned just before it. Issue date, not auction date, because FedInvest has no "
    "when-issued prices (every new issue 2011-2024 is priced from its issue date or the next "
    "day). Legs are fixed at the event's entry session and held to exit, even if a new issue "
    "settles inside the window.",
    "5 Cash leg P&L (bp per unit of DV01, long): from priced session p to i, (clean_i + accrued_i "
    "+ coupons paid - clean_p - accrued_p - dirty_p x financing) / DV01_p, with DV01 from the eod "
    "street yield at settlement (the leg is re-set to one unit of DV01 at each mark, no order). "
    "Settlement T+1 on weekdays excluding US federal holidays; accrued and coupons on that "
    "settlement date (regular coupons; odd first coupons not modelled). Financing: ACT/360 over "
    "the nights between the two settlement dates at EFFR before 2018-04-02 and SOFR after "
    "(rate of the night's date, last published rate carried). A short leg earns the financing "
    "(the P&L is the negative) and pays the SOMA securities lending weighted average fee on each "
    "night whose operation date lists that CUSIP (no floor).",
    "6 SOMA fee in the machine: the training statistic uses gross carry P&L and order costs "
    "(a cell's fee depends on its trade sign, which training chooses); the fee is charged in the "
    "book ledger on each CUSIP's net short position, every night it is listed.",
    "7 Futures legs: ZT, ZF, ZN and UB (card; UB is the 30-year contract). Mark = last close of "
    "the panel front's one-minute bars starting 15:00-15:29 New York (normally the 15:29 bar, "
    "price at 15:30), rates_1m panel front (previous session's volume leader). Roll: on the "
    "front's last marked session the position moves to the next contract at that contract's own "
    "15:00-15:29 close (norm ohlcv-1m), charged two orders; a missing next-contract mark makes the "
    "next return unknown (event invalid). Long P&L = price change x 100 / DV01 (RISK-1 synthetic "
    "CTD on the GSW curve dated before the session, cut at 2024-12-31), DV01 at the start of each "
    "daily interval. Basis = +1 unit OTR cash, -1 unit futures DV01.",
    "8 Instruments (12; scale is free because sizing is 1/sd): OTR-OFF t = +1 OTR, -1 first "
    "off-the-run (t = 2, 5, 10, 30); BASIS t = +1 OTR cash, -1 futures; FLY2s5s10s = +1 2y, -2 "
    "5y, +1 10y; FLY5s10s30s = +1 5y, -2 10y, +1 30y; STEEP2s10s = +1 2y, -1 10y; STEEP10s30s = "
    "+1 10y, -1 30y (on-the-run cash, DV01 units).",
    "9 Costs: desk-v1 per order at USD 3k DV01 (desk_cost.DECISION_K) per leg, times the leg's "
    "DV01 share (belly 2x): cash legs by the desk cash bucket of the CUSIP's remaining maturity "
    "on the order session (UST2YR..UST30YR), futures legs by root; never written. Training "
    "costs are unnetted entry + exit (+ futures rolls); the book nets orders of one CUSIP or "
    "contract at one mark (frozen ledger).",
    "10 OPS-1: the frozen footprint (buyback operations from 2024-05-01, from the 15:00 mark "
    "before the operation to its close) excludes every instrument's event whose eod-to-eod "
    "interval overlaps it (cash Treasuries are what buybacks trade).",
    "11 Book and decision: daily net on every master session (flat = 0), Sharpe x sqrt(252), NW "
    "t lag 10, years positive by summed net; ex-month-end book beside it. Decision 2019-2024; "
    "2014-2018 reported. 200 placebo calendars (frozen placebo_clocks, seed 20261209 + k).",
    "12 Cost stress: net at 2x cost = the same held cells with ledger costs doubled (gate 3); "
    "a full re-run with doubled costs in training too is reported beside it.",
    "13 CLOCKWF-1 comparison: frozen run_machine on its own inputs, test years 2019-2024, primary "
    "lag, full book (2018 entries spilling into 2019 are not in it). Both books are on the same "
    "master sessions. "
    "Daily Pearson correlation 2019-2024; equal-risk sum = each book divided by its own 2019-2024 "
    "daily sd, then added (ex-post scale; a variant scales each year by its previous year's "
    "sd, 2019 by its own: this run has no 2018 CLOCKWF-1 book).",
    "14 Seal: every input is cut at 2024-12-31 before use (cash, auctions, rates and lending by "
    "year partition and filter; futures in the query); guard() raises on a later row. The "
    "frozen loader parses its calendar CSVs and the GSW file whole and cuts them on load "
    "(its convention). No post-pass read exists in this script.",
)

LOADED: dict[str, str] = {}


class SealError(ValueError):
    """An input row is dated after 2024-12-31."""


def guard(name: str, days: Any, end: date = SEAL_END) -> None:
    """Raise ``SealError`` on any date after ``end``; record the latest date per input."""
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


def check_years(years: Sequence[int]) -> tuple[int, ...]:
    """Test years must lie in 2014-2024 (three cash training years; seal at 2024)."""
    ys = tuple(sorted(set(years)))
    if not ys or ys[0] < TEST_YEARS[0] or ys[-1] > TEST_YEARS[-1]:
        msg = f"test years must lie in {TEST_YEARS[0]}-{TEST_YEARS[-1]}; got {ys}"
        raise ValueError(msg)
    return ys


# ------------------------------------------------------------------ on-the-run schedule


def new_issues(auctions: pd.DataFrame, term: int) -> pd.DataFrame:
    """New nominal issues of one original term, in auction order (cusip, auction and issue date)."""
    keep = (
        auctions["security_type"].isin(("note", "bond"))
        & ~auctions["reopening"].astype(bool)
        & ~auctions["cash_management_bill"].astype(bool)
        & auctions["term_years"].round().eq(term)
        & auctions["issue_date"].ge(ISSUES_FROM)
    )
    out = (
        auctions.loc[keep, ["cusip", "auction_date", "issue_date"]]
        .sort_values("auction_date", kind="stable")
        .drop_duplicates("cusip")
        .reset_index(drop=True)
    )
    issue = out["issue_date"].to_numpy(dtype="datetime64[D]")
    if len(issue) > 1 and (np.diff(issue).astype(np.int64) <= 0).any():
        msg = f"{term}-year issue dates are not increasing in auction order"
        raise ValueError(msg)
    return out


def otr_schedule(issues: pd.DataFrame, days: Sequence[date]) -> tuple[list[str], list[str]]:
    """On-the-run and first off-the-run CUSIP on each day ('' when none), by issue date <= day."""
    issue = issues["issue_date"].to_numpy(dtype="datetime64[D]")
    cus = issues["cusip"].astype(str).to_list()
    k = np.searchsorted(issue, np.array(days, dtype="datetime64[D]"), side="right") - 1
    otr = [cus[j] if j >= 0 else "" for j in k]
    off = [cus[j - 1] if j >= 1 else "" for j in k]
    return otr, off


# ------------------------------------------------------------------ cash panel


@dataclass(frozen=True, slots=True, kw_only=True)
class CashPanel:
    """Daily long returns of every CUSIP used, on the master sessions (m CUSIPs x n sessions).

    ``r[c, i]``: bp per unit DV01 from c's previous priced session to i (0 if i is unpriced, NaN
    at c's first price). ``fee[c, i]``: SOMA fee of a short unit over the same interval.
    ``side[c, i]``: cost of one order of one unit. ``slot[s][i]``: CUSIP index of slot s
    (``OTR2`` ... ``OFF30``) on session i (-1 none).
    """

    cusips: tuple[str, ...]
    r: FloatArray
    has: BoolArray
    fee: FloatArray
    fee_excess5: FloatArray
    side: FloatArray
    slot: dict[str, IntArray]
    cum_r: FloatArray
    cum_nan: IntArray


def make_panel(
    cusips: Sequence[str],
    *,
    r: FloatArray,
    has: BoolArray,
    fee: FloatArray,
    side: FloatArray,
    slot: dict[str, IntArray],
    fee_excess5: FloatArray | None = None,
) -> CashPanel:
    """Panel with prefix sums along sessions."""
    return CashPanel(
        cusips=tuple(cusips),
        r=r,
        has=has,
        fee=fee,
        fee_excess5=np.zeros_like(fee) if fee_excess5 is None else fee_excess5,
        side=side,
        slot=slot,
        cum_r=np.cumsum(np.nan_to_num(r), axis=1),
        cum_nan=np.cumsum(np.isnan(r), axis=1).astype(np.int64),
    )


def settlement(days: Sequence[date]) -> npt.NDArray[np.datetime64]:
    """T+1: next weekday that is not a US federal holiday (calendar rule, no data)."""
    hol = USFederalHolidayCalendar().holidays(str(ORIGIN), str(LAST_NIGHT))
    return np.busday_offset(
        np.array(days, dtype="datetime64[D]"),
        1,
        roll="forward",
        holidays=np.asarray(hol, dtype="datetime64[D]"),
    )


def cum_nights(values: FloatArray) -> FloatArray:
    """Prefix sums over calendar nights from ORIGIN: out[k] = sum of values[:k]."""
    return np.r_[0.0, np.cumsum(values)]


def night_index(days: npt.NDArray[np.datetime64]) -> IntArray:
    """Calendar-night offset from ORIGIN."""
    return (days.astype("datetime64[D]") - ORIGIN).astype(np.int64)


def leg_returns(
    px: FloatArray,
    coupon_pct: float,
    maturity: np.datetime64,
    settle: npt.NDArray[np.datetime64],
    fin_cum: FloatArray,
    fee_cum: FloatArray,
) -> tuple[FloatArray, FloatArray, BoolArray]:
    """Long return, short fee (bp per unit DV01) and has-price of one CUSIP on n sessions.

    ``px``: clean eod price per 100 (NaN = no price). ``fin_cum`` / ``fee_cum``: prefix sums of
    the nightly financing and SOMA-fee fractions (``cum_nights``).
    """
    n = len(px)
    r = np.zeros(n)
    fee = np.zeros(n)
    has = np.zeros(n, dtype=bool)
    mat = np.full(n, maturity, dtype="datetime64[D]")
    ok = np.isfinite(px) & (settle < mat)
    idx = np.flatnonzero(ok)
    if len(idx) == 0:
        return r, fee, has
    s, m, p = settle[idx], mat[idx], px[idx]
    cpn = np.full(len(idx), float(coupon_pct))
    prev, nxt, rem = cash.coupon_period(s, m)
    accrued = cpn / 2 * ((s - prev).astype(float) / (nxt - prev).astype(float))
    y = cash.yield_from_price(p, cpn, m, s)
    dv01 = (
        cash.price_from_yield(y - 0.01, cpn, m, s) - cash.price_from_yield(y + 0.01, cpn, m, s)
    ) / 2
    good = np.isfinite(dv01) & (dv01 > 0)
    idx, s, p, accrued, rem, dv01 = (
        idx[good],
        s[good],
        p[good],
        accrued[good],
        rem[good],
        dv01[good],
    )
    if len(idx) == 0:
        return r, fee, has
    has[idx] = True
    total = p + accrued
    k = night_index(s)
    paid = float(coupon_pct) / 2 * (rem[:-1] - rem[1:])
    fin = fin_cum[k[1:]] - fin_cum[k[:-1]]
    r[idx[1:]] = (total[1:] - total[:-1] + paid - total[:-1] * fin) / dv01[:-1]
    r[idx[0]] = np.nan
    fee[idx[1:]] = total[:-1] * (fee_cum[k[1:]] - fee_cum[k[:-1]]) / dv01[:-1]
    return r, fee, has


def read_partitions(root: Path, first: int, last: int) -> pd.DataFrame:
    """Concatenate ``year=YYYY/part.parquet`` files of years first..last only."""
    parts = [pd.read_parquet(root / f"year={y}" / "part.parquet") for y in range(first, last + 1)]
    return pd.concat(parts, ignore_index=True)


def load_auctions() -> pd.DataFrame:
    """Auction rows dated through 2024-12-31 (filter applied in the parquet read)."""
    auc = pd.read_parquet(
        cash.SECURITIES_DIR / "auctions.parquet",
        filters=[("auction_date", "<=", pd.Timestamp(SEAL_END))],
    )
    guard("cash_auctions", auc["auction_date"])
    return auc


def nightly_rates() -> FloatArray:
    """Financing fraction of each calendar night from ORIGIN (EFFR before SOFR's start)."""
    rates = read_partitions(funding.RATES_DIR, 2010, SEAL_END.year)
    rates = rates.loc[rates["rate_type"].isin(("EFFR", "SOFR"))]
    day = pd.to_datetime(rates["date"]).dt.tz_localize(None).dt.normalize()
    rates = rates.assign(day=day).loc[day <= pd.Timestamp(SEAL_END)]
    guard("rates_effr_sofr", rates["day"])
    sofr_start = pd.Timestamp("2018-04-02")
    use = rates.loc[
        (rates["rate_type"].eq("EFFR") & rates["day"].lt(sofr_start))
        | (rates["rate_type"].eq("SOFR") & rates["day"].ge(sofr_start))
    ]
    if use["day"].duplicated().any():
        msg = "duplicate financing rate dates"
        raise ValueError(msg)
    grid = pd.date_range(str(ORIGIN), str(LAST_NIGHT), freq="D", inclusive="left")
    pct = use.set_index("day")["rate_pct"].sort_index().reindex(grid).ffill()
    first = pct.first_valid_index()
    if first is None or first > pd.Timestamp("2011-06-01"):
        msg = "no financing rate before the cash sample"
        raise ValueError(msg)
    # nights before the first published rate (New Year 2010) are never financed; 0 keeps the
    # prefix sums finite
    return pct.fillna(0.0).to_numpy(dtype=float) * BP_PER_DAY_OF_PCT


def nightly_fees(cusips: Sequence[str], floor_bp: float = 0.0) -> FloatArray:
    """SOMA lending fee fraction per CUSIP and calendar night (operation date = night)."""
    det = read_partitions(funding.SECLENDING_DIR / "details", 2010, SEAL_END.year)
    det = det.loc[det["operation_type"].eq("Securities Lending") & det["cusip"].isin(cusips)]
    day = pd.to_datetime(det["operation_date"]).dt.tz_localize(None).dt.normalize()
    det = det.assign(day=day).loc[day <= pd.Timestamp(SEAL_END)]
    guard("soma_lending", det["day"])
    fees = det.groupby(["cusip", "day"], as_index=False)["wavg_fee_bp"].max()
    fees = fees.loc[np.isfinite(fees["wavg_fee_bp"])]
    n_nights = int((LAST_NIGHT - ORIGIN).astype(np.int64))
    out = np.zeros((len(cusips), n_nights))
    row = {c: i for i, c in enumerate(cusips)}
    ci = fees["cusip"].map(row).to_numpy(dtype=np.int64)
    ki = night_index(fees["day"].to_numpy(dtype="datetime64[D]"))
    rate = np.maximum(fees["wavg_fee_bp"].to_numpy(dtype=float) - floor_bp, 0.0)
    np.add.at(out, (ci, ki), rate * BP_PER_DAY_OF_BP)
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class CashData:
    """Cash panel plus data audit counts."""

    panel: CashPanel
    audit: dict[str, Any]


def load_cash(cal: Any) -> CashData:
    """FedInvest prices, OTR schedule, carry and costs of every CUSIP used, on master sessions."""
    days = list(cal.days)
    auc = load_auctions()
    schedule: dict[str, list[str]] = {}
    switches: dict[str, int] = {}
    in_cash = [d >= CASH_START for d in days]
    for t in TENORS:
        otr, off = otr_schedule(new_issues(auc, t), days)
        schedule[f"OTR{t}"] = [c if ok else "" for c, ok in zip(otr, in_cash, strict=True)]
        schedule[f"OFF{t}"] = [c if ok else "" for c, ok in zip(off, in_cash, strict=True)]
        live = [c for c in schedule[f"OTR{t}"] if c]
        switches[f"{t}y"] = int(sum(a != b for a, b in itertools.pairwise(live)))
    cusips = sorted({c for s in schedule.values() for c in s if c})
    row = {c: i for i, c in enumerate(cusips)}
    prices = cash.prices(CASH_START, SEAL_END, cusips=cusips)
    guard("fedinvest_eod", prices["date"])
    prices = prices.assign(day=prices["date"].dt.date)
    prices = prices.loc[prices["day"].isin(cal.pos)]
    n, m = cal.n, len(cusips)
    px = np.full((m, n), np.nan)
    px[
        prices["cusip"].map(row).to_numpy(dtype=np.int64),
        prices["day"].map(cal.pos).to_numpy(dtype=np.int64),
    ] = prices["eod_px"].to_numpy(dtype=float)
    terms = prices.drop_duplicates("cusip").set_index("cusip")
    settle = settlement(days)
    fin_cum = cum_nights(nightly_rates())
    fee_n = nightly_fees(cusips)
    fee_x = nightly_fees(cusips, floor_bp=5.0)  # information only: excess over SOMA's minimum
    desk = desk_cost.load()
    bucket_cost = {
        b: desk[f"UST{b}YR"].order_cost_bp(desk_cost.DECISION_K) for b in (2, 3, 5, 7, 10, 20, 30)
    }
    r = np.zeros((m, n))
    fee = np.zeros((m, n))
    fee5 = np.zeros((m, n))
    has = np.zeros((m, n), dtype=bool)
    side = np.full((m, n), np.nan)
    day_arr = np.array(days, dtype="datetime64[D]")
    buckets = np.array(sorted(bucket_cost))
    for c, cus in enumerate(cusips):
        if cus not in terms.index:
            continue
        mat = np.datetime64(pd.Timestamp(terms.loc[cus, "maturity"]).date(), "D")
        r[c], fee[c], has[c] = leg_returns(
            px[c],
            float(terms.loc[cus, "coupon_pct"]),
            mat,
            settle,
            fin_cum,
            cum_nights(fee_n[c]),
        )
        _, fee5[c], _ = leg_returns(
            px[c],
            float(terms.loc[cus, "coupon_pct"]),
            mat,
            settle,
            fin_cum,
            cum_nights(fee_x[c]),
        )
        yrs = (mat - day_arr).astype(float) / 365.25
        b = buckets[np.searchsorted((buckets[1:] + buckets[:-1]) / 2, yrs, side="left")]
        side[c] = np.where(has[c], np.vectorize(bucket_cost.get)(b), np.nan)
    slot = {
        s: np.array([row[c] if c else -1 for c in v], dtype=np.int64) for s, v in schedule.items()
    }
    panel = make_panel(cusips, r=r, has=has, fee=fee, side=side, slot=slot, fee_excess5=fee5)
    years = np.array([d.year for d in days])
    sel = years >= CASH_START.year + 1
    missing = {
        s: round(float(np.mean([not has[i, j] for j, i in enumerate(v) if i >= 0 and sel[j]])), 5)
        for s, v in slot.items()
    }
    audit = {
        "cusips": m,
        "otr_switches_2011_07_2024": switches,
        "slot_share_unpriced_2012_2024": missing,
        "first_off_missing_sessions": {
            s: int(sum(1 for j, i in enumerate(v) if i < 0 and in_cash[j]))
            for s, v in slot.items()
            if s.startswith("OFF")
        },
        "soma_fee_nights_listed": int((fee_n > 0).sum()),
    }
    return CashData(panel=panel, audit=audit)


# ------------------------------------------------------------------ futures at 15:30

_FRONT_SQL: Final = """
SELECT session_date, arg_max(instrument_id, ts) AS instrument_id, arg_max(symbol, ts) AS symbol,
    arg_max(close, ts) AS mark_px, max(ts) AS mark_ts, count(DISTINCT instrument_id) AS n_contracts
FROM read_parquet($path, hive_partitioning = true)
WHERE year BETWEEN 2010 AND $y1 AND session_date BETWEEN $d0 AND $d1
    AND 60 * hour(timezone('America/New_York', ts)) + minute(timezone('America/New_York', ts))
        BETWEEN $m0 AND $m1
    AND CAST(timezone('America/New_York', ts) AS DATE) = session_date
GROUP BY session_date ORDER BY session_date
"""
_OTHERS_SQL: Final = """
SELECT CAST(session_date AS DATE) AS session_date, instrument_id, arg_max(close, ts_event) AS px
FROM read_parquet($path, hive_partitioning = true)
WHERE year BETWEEN 2010 AND $y1 AND CAST(session_date AS DATE) BETWEEN $d0 AND $d1
    AND 60 * hour(timezone('America/New_York', ts_event))
        + minute(timezone('America/New_York', ts_event)) BETWEEN $m0 AND $m1
    AND CAST(timezone('America/New_York', ts_event) AS DATE) = CAST(session_date AS DATE)
GROUP BY 1, 2
"""


def futures_marks_1530(root: str, gsw: pd.DataFrame) -> pd.DataFrame:
    """15:30 marks of one root in the frozen ``treasury_base`` input shape (through 2024)."""
    version = F.marks.store.latest_version("rates_1m", DATA_DIR)
    panel = DATA_DIR / "panels" / "rates_1m" / str(version) / f"root={root}"
    norm = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
    params = {"y1": SEAL_END.year, "d0": date(2010, 1, 1), "d1": SEAL_END}
    params |= {"m0": FUT_FIRST, "m1": FUT_LAST}
    with F._connect() as con:
        front = con.execute(_FRONT_SQL, {**params, "path": str(panel / "**" / "*.parquet")}).df()
        others = con.execute(_OTHERS_SQL, {**params, "path": str(norm / "**" / "*.parquet")}).df()
    front["session_date"] = pd.to_datetime(front["session_date"]).dt.date
    others["session_date"] = pd.to_datetime(others["session_date"]).dt.date
    guard(f"futures_1530:{root}", front["session_date"])
    guard(f"futures_1530_next:{root}", others["session_date"])
    if int(front["n_contracts"].max()) > 1:
        msg = f"{root}: two contracts in one 15:00-15:29 window of the front panel"
        raise ValueError(msg)
    next_px = pd.Series(
        others["px"].to_numpy(dtype=float),
        index=pd.MultiIndex.from_arrays([others["session_date"], others["instrument_id"]]),
    )
    out = held_contract_returns(front.drop(columns="n_contracts"), next_px)
    dv01 = futures_dv01_bp_series(root, list(out["session_date"]), curve=gsw).to_numpy(float)
    prev_dv01 = pd.Series(dv01).shift(1).to_numpy(dtype=float)
    ts = pd.DatetimeIndex(out["mark_ts"])
    ts = ts.tz_localize("UTC") if ts.tz is None else ts  # duckdb session TimeZone is UTC
    ny = ts.tz_convert("America/New_York")
    return out.assign(
        root=root,
        dv01_bp=dv01,
        long_ret_bp=(out["mark_px"].astype(float) - out["prev_px"]) * (100.0 / prev_dv01),
        last_bar=(ny.hour * 60 + ny.minute) == FUT_LAST,
    )


def futures_bases(cal: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """Frozen ``Base`` objects of ZT, ZF, ZN, UB at 15:30 (no intraday slots) and audit counts."""
    gsw = F.marks._gsw()  # the frozen loader's GSW curve, already cut at 2024-12-31
    guard("gsw", gsw["date"])
    desk = desk_cost.load()
    empty = pd.DataFrame(
        {
            "session_date": pd.Series([], dtype=object),
            "instrument_id": pd.Series([], dtype=np.int64),
            "slot": pd.Series([], dtype=np.int64),
            "pre_px": pd.Series([], dtype=float),
            "post_px": pd.Series([], dtype=float),
        }
    )
    bases: dict[str, Any] = {}
    audit: dict[str, Any] = {}
    for root in FUT_ROOTS:
        tm = futures_marks_1530(root, gsw)
        tm = tm.assign(instrument_id=tm["instrument_id"].astype(np.int64))
        on = tm["session_date"].isin(cal.pos)
        bases[root] = F.treasury_base(
            root,
            tm,
            empty,
            cal,
            cost_side=desk[root].order_cost_bp(desk_cost.DECISION_K),
            slots=F.Slots(()),
        )
        audit[root] = {
            "marks": int(on.sum()),
            "share_from_15_29_bar": round(float(tm.loc[on, "last_bar"].mean()), 4),
            "rolls": int(tm["roll_out"].sum()),
            "roll_gaps": int((tm["roll_out"] & tm["next_px"].isna()).sum()),
        }
    return bases, audit


# ------------------------------------------------------------------ cells and the book


def cash_spans(clock: Any, window: str, n: int) -> Any:
    """Mark-to-mark span of every event of ``clock`` in a daily window (frozen ``Spans``)."""
    lo, hi = WINDOW_OFFSETS[window]
    d = clock.d
    a, b = d + lo, d + hi
    return F.Spans(
        kind=F.KIND_MM,
        a=a,
        b=b,
        d=d.copy(),
        slot=clock.slot,
        ok=(a >= 0) & (b < n),
        entry_t=a * F.DAY + EOD_MIN,
        exit_t=b * F.DAY + EOD_MIN,
    )


def cash_leg(
    panel: CashPanel, slot: str, sp: Any
) -> tuple[FloatArray, FloatArray, BoolArray, IntArray]:
    """Gross, unnetted cost, validity and CUSIP index of one cash slot, legs fixed at entry."""
    n = panel.r.shape[1]
    a, b = np.clip(sp.a, 0, n - 1), np.clip(sp.b, 0, n - 1)
    c = panel.slot[slot][a]
    cc = np.maximum(c, 0)
    gross = panel.cum_r[cc, b] - panel.cum_r[cc, a]
    clean = (panel.cum_nan[cc, b] - panel.cum_nan[cc, a]) == 0
    cost = panel.side[cc, a] + panel.side[cc, b]
    valid = sp.ok & (c >= 0) & panel.has[cc, a] & panel.has[cc, b] & clean
    valid &= np.isfinite(gross) & np.isfinite(cost)
    return gross, cost, valid, c


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Cash panel and futures bases on the master calendar."""

    panel: CashPanel
    futures: dict[str, Any]

    @property
    def n_cash(self) -> int:
        """Number of CUSIPs (futures base indexes follow them)."""
        return len(self.panel.cusips)

    def base_list(self, cost_mult: float = 1.0) -> list[Any]:
        """Frozen ``Base`` list for the ledger: one per CUSIP, then ZT, ZF, ZN, UB."""
        p = self.panel
        n = p.r.shape[1]
        out = []
        for c in range(self.n_cash):
            code = np.full((n, 1), c, dtype=np.int64)
            out.append(
                F.make_base(
                    p.cusips[c],
                    r=p.r[c],
                    has_mark=p.has[c],
                    side=p.side[c] * cost_mult,
                    roll_unit=np.zeros(n),
                    into=code,
                    after=code,
                    pre=np.zeros((0, n)),
                    post=np.zeros((0, n)),
                )
            )
        for root in FUT_ROOTS:
            fb = self.futures[root]
            out.append(
                F.make_base(
                    root,
                    r=fb.r,
                    has_mark=fb.has_mark,
                    side=fb.side * cost_mult,
                    roll_unit=fb.roll_unit * cost_mult,
                    into=fb.into,
                    after=fb.after,
                    pre=fb.pre,
                    post=fb.post,
                )
            )
        return out


type LegIndex = dict[str, tuple[IntArray, ...]]


def build_cells(
    clocks: Mapping[str, Any], mkt: Market, n: int, cost_mult: float = 1.0
) -> tuple[list[Any], LegIndex]:
    """Every cell (1008 on the real calendar) and, per cell, each leg's ledger base per event."""
    cells: list[Any] = []
    legs_of: LegIndex = {}
    fut_index = {r: mkt.n_cash + j for j, r in enumerate(FUT_ROOTS)}
    for name, clock in clocks.items():
        for w in WINDOW_OFFSETS:
            sp = cash_spans(clock, w, n)
            per: dict[str, tuple[FloatArray, FloatArray, BoolArray, IntArray]] = {}
            for s in CASH_SLOTS:
                per[s] = cash_leg(mkt.panel, s, sp)
            for r in FUT_ROOTS:
                g, c, v = F.leg_stats(mkt.futures[r], sp)
                per[r] = (g, c, v, np.full(len(sp.d), fut_index[r], dtype=np.int64))
            for inst, legs in INSTRUMENTS.items():
                gross = np.zeros(len(sp.d))
                cost = np.zeros(len(sp.d))
                valid = sp.ok.copy()
                idx: list[IntArray] = []
                for s, f in legs:
                    g, c, v, i = per[s]
                    gross = gross + f * np.nan_to_num(g)
                    cost = cost + abs(f) * np.nan_to_num(c) * cost_mult
                    valid = valid & v
                    idx.append(i)
                cell = F.Cell(
                    clock=name,
                    window=w,
                    instrument=inst,
                    sp=sp,
                    gross=gross,
                    cost=cost,
                    valid=valid,
                )
                cells.append(cell)
                legs_of[cell.key] = tuple(idx)
    return cells, legs_of


def book_legs(held: Sequence[Any], legs_of: LegIndex, drop: frozenset[str] = frozenset()) -> Any:
    """Frozen ``LegEvents`` of every traded event (base = CUSIP or futures root per event)."""
    parts: dict[str, list[npt.NDArray[Any]]] = {
        k: [] for k in ("base", "kind", "a", "b", "d", "slot", "size")
    }
    for h in held:
        if h.cell.clock in drop or not h.test.any():
            continue
        sp, m = h.cell.sp, h.test
        k = int(m.sum())
        for (_, f), idx in zip(INSTRUMENTS[h.cell.instrument], legs_of[h.cell.key], strict=True):
            parts["base"].append(idx[m])
            parts["kind"].append(np.full(k, sp.kind, dtype=np.int64))
            parts["a"].append(sp.a[m])
            parts["b"].append(sp.b[m])
            parts["d"].append(sp.d[m])
            parts["slot"].append(sp.slot[m])
            parts["size"].append(np.full(k, h.sign * h.weight * f, dtype=float))
    if not parts["base"]:
        ei, ef = np.zeros(0, dtype=np.int64), np.zeros(0)
        return F.LegEvents(base=ei, kind=ei, a=ei, b=ei, d=ei, slot=ei, size=ef)
    return F.LegEvents(**{k: np.concatenate(v) for k, v in parts.items()})


def short_fees(panel: CashPanel, legs: Any, n: int, *, excess5: bool = False) -> FloatArray:
    """Daily SOMA fee of the book's net short cash positions (held into each session)."""
    m = len(panel.cusips)
    cashm = legs.base < m
    if not cashm.any():
        return np.zeros(n)
    base, a, b, s = legs.base[cashm], legs.a[cashm], legs.b[cashm], legs.size[cashm]
    pos = np.zeros((m, n))
    for off in range(1, int((b - a).max()) + 1):
        keep = a + off <= b
        np.add.at(pos, (base[keep], (a + off)[keep]), s[keep])
    rate = panel.fee_excess5 if excess5 else panel.fee
    return (np.maximum(-pos, 0.0) * rate).sum(axis=0)


@dataclass(frozen=True, slots=True, kw_only=True)
class Book:
    """One machine run: held cells per year, daily net per book, and its parts."""

    held: dict[int, list[Any]]
    net: dict[str, FloatArray]
    parts: dict[str, FloatArray]


def run_machine(
    clocks: Mapping[str, Any],
    mkt: Market,
    cal: Any,
    *,
    years: Sequence[int],
    footprints: Sequence[tuple[int, int]],
    cost_mult: float = 1.0,
    books: Mapping[str, frozenset[str]] = F.BOOKS,
    bases: Sequence[Any] | None = None,
) -> Book:
    """Cells, frozen walk-forward selection and sizing, frozen netted ledger plus SOMA fees."""
    cells, legs_of = build_cells(clocks, mkt, cal.n, cost_mult)
    held = {y: F.select_year(cells, cal, y, F.PRIMARY_LAG, footprints) for y in years}
    every = [h for hs in held.values() for h in hs]
    base_list = list(bases) if bases is not None else mkt.base_list(cost_mult)
    net: dict[str, FloatArray] = {}
    parts: dict[str, FloatArray] = {}
    for book, drop in books.items():
        legs = book_legs(every, legs_of, drop)
        gross, cost = F.ledger(base_list, legs, cal.n, F.Slots(()))
        fee = short_fees(mkt.panel, legs, cal.n)
        net[book] = gross - cost - fee
        if book == "full":
            fee5 = short_fees(mkt.panel, legs, cal.n, excess5=True)
            parts = {"gross": gross, "cost": cost, "fee": fee, "fee_excess5": fee5}
    return Book(held=held, net=net, parts=parts)


# ------------------------------------------------------------------ outputs


def period_years(years: Sequence[int]) -> dict[str, list[int]]:
    """Reported periods restricted to the run's test years."""
    out: dict[str, list[int]] = {}
    for name, (a, b) in PERIODS.items():
        ys = [y for y in years if a <= y <= b]
        if ys:
            out[name] = ys
    return out


def held_summary(book: Book, years: Sequence[int]) -> dict[str, Any]:
    """Cells held each year and the most often held cells per period."""
    out: dict[str, Any] = {"per_year": {}, "most_held": {}}
    for y in years:
        out["per_year"][str(y)] = [
            {
                "cell": h.cell.key,
                "sign": h.sign,
                "train_t": round(h.t, 3),
                "train_n": h.n_train,
                "test_events": int(h.test.sum()),
            }
            for h in book.held[y]
        ]
    for p, ys in period_years(years).items():
        cnt = Counter(h.cell.key for y in ys for h in book.held[y])
        out["most_held"][p] = [{"cell": k, "years": v} for k, v in cnt.most_common(10)]
    return out


def compare_clockwf1(inp: Any, cash_net: FloatArray, cal: Any) -> tuple[dict[str, Any], FloatArray]:
    """Correlation with CLOCKWF-1's 2019-2024 full book and the equal-risk sum's Sharpe."""
    years = list(range(2019, 2025))
    wf = F.run_machine(
        inp.clocks,
        inp.bases,
        cal,
        slots=inp.slots,
        years=years,
        lag=F.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    x = wf.net["full"]
    m = np.isin(cal.year, years)
    a, b = x[m], cash_net[m]
    corr = float(np.corrcoef(a, b)[0, 1])
    combo = a / a.std(ddof=1) + b / b.std(ddof=1)
    trail = np.zeros_like(a)
    yrs = cal.year[m]
    for y in years:
        prev = cal.year == y - 1
        if y == years[0]:  # no CLOCKWF-1 book before 2019 in this run: own-year scale
            prev = cal.year == y
        sa, sb = x[prev].std(ddof=1), cash_net[prev].std(ddof=1)
        k = yrs == y
        trail[k] = a[k] / sa + (b[k] / sb if sb > 0 else 0.0)
    by_year = {str(y): round(float(np.corrcoef(a[yrs == y], b[yrs == y])[0, 1]), 4) for y in years}
    t10 = newey_west_t(combo, F.BOOK_NW_LAG)
    out = {
        "clockwf1_sharpe_2019_2024": round(F.sharpe(a), 4),
        "clockwf1_nw_t_lag10": round(float(newey_west_t(a, F.BOOK_NW_LAG)), 4),
        "cash_sharpe_2019_2024": round(F.sharpe(b), 4),
        "daily_correlation": round(corr, 4),
        "daily_correlation_by_year": by_year,
        "equal_risk_sum_sharpe": round(F.sharpe(combo), 4),
        "equal_risk_sum_nw_t_lag10": round(float(t10), 4),
        "trailing_scale_sum_sharpe": round(F.sharpe(trail), 4),
        "sessions": int(m.sum()),
    }
    return out, x


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def finite(x: float) -> float:
    """Round a finite float; raise on NaN or infinity (results must be finite)."""
    if not math.isfinite(x):
        msg = "non-finite result"
        raise ValueError(msg)
    return round(float(x), 6)


def trial_rows(res: dict[str, Any]) -> list[dict[str, Any]]:
    """Structured trial records (PROCESS section 5): development 2014-2018, validation 2019-2024."""
    note = "L0 batch 45 screen J (Claude); rulings in L0/claude/b45j/REPORT.md"
    common = {
        "candidate_id": CANDIDATE,
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code": res["code_sha256"],
        "status": "ok",
        "note": note,
    }
    rows: list[dict[str, Any]] = []

    def add(sample: str, metric: str, value: float, unit: str, n_obs: int) -> None:
        rows.append(
            {
                **common,
                "sample": sample,
                "metric": metric,
                "value": finite(value),
                "unit": unit,
                "n_obs": int(n_obs),
            }
        )

    for p, sample in SAMPLE_OF.items():
        st = res["primary"]["periods"]["full"][p]
        n = st["sessions"]
        add(sample, "sharpe", st["sharpe"], "ratio", n)
        add(sample, "nw_t_lag10", st["nw_t_lag10"], "t", n)
        add(sample, "mean_bp_per_session", st["mean_daily_net_bp"], "bp", n)
        add(sample, "years_positive", st["years_positive"], "count", n)
        for y in st["years"]:
            add(sample, f"sharpe_{y}", res["primary"]["years"][str(y)]["sharpe_full"], "ratio", n)
        pl = res["placebo"][p]
        add(sample, "placebo_percentile", pl["percentile"], "pct", res["placebo"]["n"])
        add(sample, "placebo_p95_sharpe", pl["p95"], "ratio", res["placebo"]["n"])
        add(sample, "sharpe_2x_cost", res["cost_2x"]["same_cells"][p]["sharpe"], "ratio", n)
        add(
            sample,
            "sharpe_2x_cost_reselected",
            res["cost_2x"]["reselected"][p]["sharpe"],
            "ratio",
            n,
        )
        ex = res["primary"]["periods"]["ex_month_end"][p]
        add(sample, "sharpe_ex_month_end", ex["sharpe"], "ratio", n)
    cmp_ = res["clockwf1_comparison"]
    n = cmp_["sessions"]
    add("validation", "corr_clockwf1_daily", cmp_["daily_correlation"], "ratio", n)
    add("validation", "equal_risk_sum_sharpe", cmp_["equal_risk_sum_sharpe"], "ratio", n)
    add("validation", "clockwf1_sharpe", cmp_["clockwf1_sharpe_2019_2024"], "ratio", n)
    add("validation", "h1_pass", float(res["verdict"]["h1_pass_this_build"]), "bool", n)
    return rows


def run(years: Sequence[int] = TEST_YEARS, n_placebo: int = N_PLACEBO) -> dict[str, Any]:
    """Load, run the machine, placebo, cost stress and the CLOCKWF-1 comparison; write outputs."""
    years = check_years(years)
    inp = F.load_inputs(F.make_config(tuple(range(2019, 2025)), post_pass=False))
    cal = inp.cal
    cdata = load_cash(cal)
    fut, fut_audit = futures_bases(cal)
    mkt = Market(panel=cdata.panel, futures=fut)
    if max([*LOADED.values(), *F.LOADED.values()]) > SEAL_END.isoformat():
        msg = "seal breached"
        raise SealError(msg)
    common = {"years": years, "footprints": inp.footprints}
    bases = mkt.base_list()
    primary = run_machine(inp.clocks, mkt, cal, bases=bases, **common)
    per = period_years(years)
    stats = {
        b: {p: F.period_stats(primary.net[b], cal, ys) for p, ys in per.items()}
        for b in primary.net
    }
    by_year = {
        str(y): {
            "sharpe_full": round(F.sharpe(primary.net["full"][cal.year == y]), 4),
            "net_bp_full": round(float(primary.net["full"][cal.year == y].sum()), 3),
            "n_cells": len(primary.held[y]),
        }
        for y in years
    }
    parts = {
        p: {k: round(float(v[np.isin(cal.year, ys)].sum()), 3) for k, v in primary.parts.items()}
        for p, ys in per.items()
    }
    net2_same = primary.parts["gross"] - 2.0 * primary.parts["cost"] - primary.parts["fee"]
    pp = primary.parts
    fee_floor5 = {
        p: F.period_stats(pp["gross"] - pp["cost"] - pp["fee_excess5"], cal, ys)
        for p, ys in per.items()
    }
    resel = run_machine(inp.clocks, mkt, cal, cost_mult=2.0, books={"full": frozenset()}, **common)
    cost_2x = {
        "same_cells": {p: F.period_stats(net2_same, cal, ys) for p, ys in per.items()},
        "reselected": {p: F.period_stats(resel.net["full"], cal, ys) for p, ys in per.items()},
    }
    pl: dict[str, list[float]] = {p: [] for p in per}
    shortfall = 0
    for k in range(n_placebo):
        fake, sf = F.placebo_clocks(inp.clocks, cal, np.random.default_rng(SEED + k))
        shortfall += sf
        m = run_machine(fake, mkt, cal, bases=bases, books={"full": frozenset()}, **common)
        for p, ys in per.items():
            pl[p].append(F.sharpe(m.net["full"][np.isin(cal.year, ys)]))
        if (k + 1) % 25 == 0:
            print(f"placebo {k + 1}/{n_placebo}", file=sys.stderr)
    placebo: dict[str, Any] = {"n": n_placebo, "fake_dates_off_weekday": shortfall}
    for p, ys in per.items():
        if n_placebo:
            v = np.array(pl[p])
            real = F.sharpe(primary.net["full"][np.isin(cal.year, ys)])
            placebo[p] = {
                "percentile": F._pct(v, real),
                "p50": round(float(np.percentile(v, 50)), 4),
                "p95": round(float(np.percentile(v, 95)), 4),
                "p99": round(float(np.percentile(v, 99)), 4),
            }
    cmp_, _ = compare_clockwf1(inp, primary.net["full"], cal)
    verdict: dict[str, Any] = {}
    if DECISION in per and per[DECISION] == list(range(2019, 2025)):
        dec = stats["full"][DECISION]
        gates = {
            "1_sharpe_ge_0.7": dec["sharpe"] >= F.PASS_SHARPE,
            "1_nw_t_ge_2": dec["nw_t_lag10"] >= F.PASS_T,
            "1_years_positive_ge_4": dec["years_positive"] >= F.PASS_YEARS,
            "1_above_placebo_p95": bool(n_placebo)
            and placebo[DECISION]["percentile"] > F.PASS_PLACEBO_PCT,
            "2_corr_below_0.3": cmp_["daily_correlation"] < PASS_CORR,
            "2_sum_above_clockwf1": cmp_["equal_risk_sum_sharpe"]
            > cmp_["clockwf1_sharpe_2019_2024"],
            "3_net_gt_0_at_2x_cost": cost_2x["same_cells"][DECISION]["mean_daily_net_bp"] > 0,
        }
        verdict = {
            "gates": gates,
            "h1_pass_this_build": all(gates.values()),
            "3_builds_agree": "pending reconciliation with screen I (b45i)",
            "ex_month_end_positive": stats["ex_month_end"][DECISION]["mean_daily_net_bp"] > 0,
        }
    clocks = {
        name: {
            "events": len(c.d),
            "per_test_year": {str(y): int((cal.year[c.d] == y).sum()) for y in years},
        }
        for name, c in inp.clocks.items()
    }
    cells, _ = build_cells(inp.clocks, mkt, cal.n)
    valid_share = {
        inst: round(
            float(
                np.mean(
                    [
                        c.valid[(cal.year[np.clip(c.sp.a, 0, cal.n - 1)] >= 2012)].mean()
                        for c in cells
                        if c.instrument == inst
                    ]
                )
            ),
            4,
        )
        for inst in INSTRUMENTS
    }
    seal = {**{f"frozen:{k}": v for k, v in F.LOADED.items()}, **LOADED}
    res: dict[str, Any] = {
        "card": CARD,
        "candidate_id": CANDIDATE,
        "run_id": RUN_ID,
        "code_sha256": code_hash(),
        "frozen_machine_sha256": FROZEN_SHA256,
        "rulings": list(RULINGS),
        "config": {
            "test_years": list(years),
            "periods": per,
            "decision": DECISION,
            "training_lag": F.PRIMARY_LAG,
            "book_nw_lag": F.BOOK_NW_LAG,
            "windows": WINDOW_OFFSETS,
            "instruments": {k: [list(x) for x in v] for k, v in INSTRUMENTS.items()},
        },
        "seal": {
            "latest_date_loaded": seal,
            "max_latest": max(seal.values()),
            "last_readable": SEAL_END.isoformat(),
        },
        "data": {
            "sessions": cal.n,
            "first_session": cal.days[0].isoformat(),
            "last_session": cal.days[-1].isoformat(),
            "cells_defined": len(cells),
            "valid_event_share_from_2012": valid_share,
            "cash": cdata.audit,
            "futures_1530": fut_audit,
            "ops1_operations": inp.n_ops,
        },
        "clocks": clocks,
        "primary": {
            "periods": stats,
            "years": by_year,
            "pnl_parts_bp": parts,
            "held": held_summary(primary, years),
        },
        "cost_2x": cost_2x,
        "soma_fee_above_5bp_only": fee_floor5,
        "placebo": placebo,
        "clockwf1_comparison": cmp_,
        "verdict": verdict,
    }
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    rows = trial_rows(res)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return res


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--placebo`` (default 200)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--placebo", type=int, default=N_PLACEBO)
    args = ap.parse_args(argv)
    res = run(TEST_YEARS, args.placebo)
    show = {
        "verdict": res["verdict"],
        "full": res["primary"]["periods"]["full"],
        "placebo": res["placebo"],
        "clockwf1": res["clockwf1_comparison"],
        "max_latest": res["seal"]["max_latest"],
    }
    print(json.dumps(show, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
