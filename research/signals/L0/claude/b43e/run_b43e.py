"""L0 batch 43 screen E: CASHPANEL-WF-1, one walk-forward model over 15 cash characteristics.

Pre-registration: ``research/signals/L0/batch_2026-12-09_b43_breadth2.md`` and card 6 of
``research/ideas/round42_2026-12-09/SCOUT_BREADTH.md``. The data rulings (``RULINGS``, also in
``REPORT.md``) were written before any return was computed.

Run from the repository root::

    uv run --locked python research/signals/L0/claude/b43e/run_b43e.py run

Writes ``results.json``, ``trials.jsonl`` and the results section of ``REPORT.md`` next to this
file. Nothing dated 2025-01-01 or later is read (``assert_sealed`` on every reader).
"""

import hashlib
import json
import logging
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge

from ustalpha.cashrv import curve, financing, pnl, windows
from ustalpha.config import DATA_DIR
from ustalpha.data import cash, funding
from ustalpha.eval import desk_cost

log = logging.getLogger("b43e")

type FloatArray = NDArray[np.float64]
type IntArray = NDArray[np.int64]
type BoolArray = NDArray[np.bool_]
type ArrayLikeFloat = Sequence[float] | FloatArray | pd.Series

OUT: Final = Path(__file__).resolve().parent
CANDIDATE: Final = "CASHPANEL-WF-1/H1/b43e"
RUN_ID: Final = "claude-r0-20261209"
COST_ID: Final = "desk-v1"
LOAD_START: Final = date(2011, 7, 1)
TRAIN_START: Final = date(2012, 1, 1)
LAST_READABLE: Final = date(2024, 12, 31)
SEAL: Final = date(2025, 1, 1)
EXTRA_HOLIDAYS: Final = (date(2025, 1, 1),)
TEST_YEARS: Final = tuple(range(2014, 2025))
DEV_YEARS: Final = tuple(range(2014, 2019))
DECISION_YEARS: Final = tuple(range(2019, 2025))
TAU_YEARS: Final = (2012, 2013)
TUNE_TRAIN_LAST: Final = 2016
TUNE_VAL_YEARS: Final = (2017, 2018)
HOLD: Final = 10
TOP: Final = 3
TRADE_EDGES: Final = (1.5, 3.0, 5.0, 7.0, 10.0, 20.0, 30.0)
BUCKETS: Final = ("2-3", "3-5", "5-7", "7-10", "10-20", "20-30")
FEATURES: Final = (
    "resid_z5",
    "resid_z20",
    "resid_z60",
    "age_years",
    "sessions_to_auction",
    "otr_rank",
    "reopening_pending",
    "index_entry_exit",
    "coupon_minus_yield",
    "de_minimis_distance",
    "soma_share",
    "soma_lending_par",
    "stripped_share",
    "basket_ctd",
    "carry_roll_bp",
)
Z_WINDOWS: Final = ((5, 4), (20, 14), (60, 40))
AUCTION_CAP: Final = 60
SUBINDEX_EDGES: Final = (3.0, 5.0, 7.0, 10.0, 20.0)
CARRY_DAYS: Final = 14
CHECK_GAP_BP: Final = 10.0
DECISION_HOUR, DECISION_MINUTE = 15, 30
LENDING_SESSIONS: Final = 5
MSPD_SESSION: Final = 6
SOMA_LAG_DAYS: Final = 2
RIDGE_GRID: Final = (1.0, 10.0, 100.0, 1000.0, 10000.0)
HGB_PARAMS: Final = {"max_depth": 3, "max_iter": 200, "learning_rate": 0.05}
WINSOR: Final = (0.01, 0.99)
PLACEBO_RUNS: Final = 100
PLACEBO_SEED: Final = 20261209
NW_LAG: Final = 10
DAYS_PER_YEAR: Final = 252
BUYBACK_FROM: Final = date(2024, 5, 1)
BUYBACK_TYPES: Final = ("Liquidity Support", "Cash Management")
PASS_SHARPE: Final = 0.7
PASS_T: Final = 2.0
PASS_YEARS: Final = 4
PASS_PCTL: Final = 95.0
TENORS: Final = np.asarray(curve.ISSUE_TENORS, dtype=float)
# CME deliverable rules (years): (root, max original term, min remaining, max remaining)
BASKETS: Final = (
    ("ZT", 5.25, 1.75, 2.0),
    ("ZF", 5.25, 4.0 + 2 / 12, 5.25),
    ("ZN", 10.0, 6.5, 10.0),
    ("TN", 10.0, 9.0 + 5 / 12, 10.0),
    ("ZB", 30.5, 15.0, 25.0),
    ("UB", 30.5, 25.0, 99.0),
)
TN_FIRST_DELIVERY: Final = date(2016, 3, 1)
ROW_COLUMNS: Final = (
    "k",
    "date",
    "cusip",
    "bucket",
    "maturity",
    "eod_dirty_px",
    "eod_dv01_usd_per_100",
)

RULINGS: Final = (
    "R1 windows and seal: FedInvest 2011-07-01..2024-12-31 via cash.prices; every reader asserts "
    "its latest date is before 2025-01-01; training rows from 2012-01-01; test years 2014-2024; "
    "development = 2014-2018 (information), validation = 2019-2024 (decides).",
    "R2 universe: non-callable nominal notes/bonds, 1.5-30y remaining, survey BUY > 0 released by "
    "15:30, current on-the-run of the original tenor (nearest of 2,3,5,7,10,20,30) excluded; "
    "buckets [1.5,3),[3,5),[5,7),[7,10),[10,20),[20,30].",
    "R3 clock and marks: features from data available by 15:30 NY; entry/exit at the FedInvest "
    "end-of-day price; entry needs a checked mark (EOD yield within 10 bp of survey); unchecked or "
    "missing marks carried forward along the hold, exit day's own price used when present; T+1 "
    "settlement on the FedInvest calendar (+2025-01-01).",
    "R4 decision dates: last FedInvest session of each week; one tranche per decision held exactly "
    "10 sessions; tranches exiting after 2024-12-31 are not opened.",
    "R5 curve: daily frozen-tau NSS dirty-price fit (curve.fit_nss) on the universe; taus = "
    "TAU_GRID pair with the least summed squared residual bp over 2012-2013 sessions; residual = "
    "(fitted - actual dirty) / DV01, bp, positive = cheap.",
    "R6 features (15): residual z at 5/20/60 prior sessions (min 4/14/40 obs); age; sessions to "
    "the next auction of the tenor (announced, else last auction + 1 month, cap 60); off-the-run "
    "rank; pending reopening; signed index entry(+1)/sub-index exit(-1) flag when the next "
    "month-end is inside the hold; coupon minus own survey yield; price minus de minimis "
    "threshold; SOMA percentOutstanding (as-of + 2 days, absent = 0); SOMA lending par over 5 "
    "sessions (results by 15:30); MSPD stripped share (from the 6th session of month+1); "
    "basket/CTD ordinal (CME rules, front quarterly contract, CTD = shortest deliverable); carry "
    "plus roll-down over 14 days (GC = EFFR before 2018-04-02, SOFR after). Ranked within "
    "(date, bucket) to [-1, 1], missing = 0.",
    "R7 target: 10-session long P&L per entry DV01 (clean + accrued + coupons - GC on entry dirty "
    "price), bp, minus the equal-DV01 bucket-date mean; training targets winsorized at the fit's "
    "1st/99th percentiles.",
    "R8 models: ridge (penalty from 1..10000 chosen once by mean Spearman IC on 2017-2018 "
    "training on 2012-2016) and HGB (depth 3, 200 iter, lr 0.05, no early stop, seed 0), "
    "averaged; one fit per test year on decision dates from 2012-01-01 whose target ends by the "
    "last session of Y-1 (10-session embargo); weekly training rows.",
    "R9 trade: each bucket with >= 6 tradable bonds, long top 3, short bottom 3, USD 3k DV01 per "
    "leg; desk-v1 per leg order by cash bucket at entry and exit (not printed); 2x stress doubles "
    "order costs; longs pay GC, shorts earn GC minus the full SOMA lending fee.",
    "R10 OPS-1: from 2024-05-01 a bond is untradable in a tranche whose sessions contain a "
    "nominal-coupon buyback (Liquidity Support / Cash Management) covering its maturity.",
    "R11 statistics: daily book P&L of tranches entered in the period, zero days included; "
    "Sharpe x sqrt(252); NW t lag 10 (auto-lag beside); year positive if its tranches' net > 0; "
    "placebo 100 runs permuting feature rows across CUSIPs within each date, refit 2019-2024.",
    "R12 decision 2019-2024 net: Sharpe >= 0.7, NW t >= 2, >= 4 of 6 years positive, above the "
    "placebo 95th percentile.",
)


# ------------------------------------------------------------------------------ seal and readers


def assert_sealed(days: Iterable[Any], what: str) -> date:
    """Return the latest date read, raising AssertionError if it is on or after the seal."""
    stamps = [pd.Timestamp(d).date() for d in days if not pd.isna(d)]
    if not stamps:
        msg = f"{what}: nothing read"
        raise ValueError(msg)
    last = max(stamps)
    if last >= SEAL:
        msg = f"{what}: read {last}, on or after the {SEAL} seal"
        raise AssertionError(msg)
    return last


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Every source frame, already cut at 2024-12-31."""

    prices: pd.DataFrame
    master: pd.DataFrame
    auctions: pd.DataFrame
    rates: pd.DataFrame
    lending: pd.DataFrame
    soma: pd.DataFrame
    strips: pd.DataFrame
    buybacks: pd.DataFrame


def read_prices() -> pd.DataFrame:
    """Non-callable nominal FedInvest rows 2011-07-01..2024-12-31 (clean prices per 100)."""
    frame = cash.prices(LOAD_START, LAST_READABLE)
    assert_sealed(frame["date"], "fedinvest")
    keep = (
        frame["type_raw"].isin(curve.NOMINAL_TYPES)
        & frame["call_date"].isna()
        & np.isfinite(frame["coupon_pct"])
        & frame["coupon_pct"].ge(0)
    )
    return frame.loc[keep].reset_index(drop=True)


def read_inputs() -> Inputs:
    """Read every source once, each cut at 2024-12-31 and checked against the seal."""
    hi = pd.Timestamp(LAST_READABLE)
    prices = read_prices()
    master = cash.securities()
    master = master.loc[master["security_type"].isin(("note", "bond"))].reset_index(drop=True)
    auctions = cash.auctions()
    auctions = auctions.loc[
        auctions["security_type"].isin(("note", "bond"))
        & auctions["auction_date"].le(hi)
        & auctions["announcement_date"].le(hi)
        & ~auctions["cash_management_bill"]
    ].reset_index(drop=True)
    assert_sealed(auctions["auction_date"], "auctions")
    assert_sealed(master["issue_date"].loc[master["issue_date"].le(hi)], "master")
    master = master.loc[master["issue_date"].le(hi)].reset_index(drop=True)
    rates = pd.concat(
        [
            pd.read_parquet(
                funding.RATES_DIR / f"year={year}" / "part.parquet",
                columns=["date", "available_at", "rate_type", "rate_pct"],
                filters=[
                    ("rate_type", "in", ["EFFR", "SOFR"]),
                    ("date", "<=", pd.Timestamp(LAST_READABLE, tz="UTC")),
                ],
            )
            for year in range(LOAD_START.year, LAST_READABLE.year + 1)
        ],
        ignore_index=True,
    )
    assert_sealed(rates["date"].dt.tz_convert(None), "rates")
    lending = funding.seclending_details(LOAD_START, LAST_READABLE)
    lending = lending.loc[lending["operation_date"].dt.tz_convert(None).le(hi)].reset_index(
        drop=True
    )
    assert_sealed(lending["operation_date"].dt.tz_convert(None), "seclending")
    soma = pd.read_csv(DATA_DIR / "supply" / "soma_tsy_weekly.csv", comment="#", dtype=str)
    soma = soma.assign(asof=pd.to_datetime(soma["asOfDate"]))
    soma = soma.loc[soma["asof"].le(hi)].reset_index(drop=True)
    assert_sealed(soma["asof"], "soma")
    strips = pd.read_csv(DATA_DIR / "supply" / "mspd_strips.csv", comment="#", dtype=str)
    strips = strips.assign(record=pd.to_datetime(strips["record_date"]))
    strips = strips.loc[strips["record"].le(hi)].reset_index(drop=True)
    assert_sealed(strips["record"], "mspd_strips")
    buybacks = pd.read_csv(DATA_DIR / "ops" / "tsy_buybacks.csv", comment="#", dtype=str)
    buybacks = buybacks.assign(op=pd.to_datetime(buybacks["operation_date"]))
    buybacks = buybacks.loc[buybacks["op"].le(hi)].reset_index(drop=True)
    assert_sealed(buybacks["op"], "buybacks")
    return Inputs(
        prices=prices,
        master=master,
        auctions=auctions,
        rates=rates,
        lending=lending,
        soma=soma,
        strips=strips,
        buybacks=buybacks,
    )


# ------------------------------------------------------------------------------ calendar


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """FedInvest sessions, their T+1 settlement dates and the weekly decision sessions."""

    days: pd.DatetimeIndex
    settle: pd.DatetimeIndex
    holidays: tuple[date, ...]
    decisions: IntArray

    @property
    def n(self) -> int:
        """Number of sessions."""
        return len(self.days)

    def index_of(self, day: date) -> int:
        """Session index of ``day`` (must be a session)."""
        return int(self.days.get_loc(pd.Timestamp(day)))

    def last_index_of_year(self, year: int) -> int:
        """Index of the last session of ``year``."""
        return int(np.flatnonzero(self.days.year == year)[-1])


def weekly_decisions(days: pd.DatetimeIndex) -> IntArray:
    """Index of the last session of every ISO week."""
    iso = days.isocalendar()
    key = (iso["year"].to_numpy() * 100 + iso["week"].to_numpy()).astype(np.int64)
    last = np.r_[key[1:] != key[:-1], True]
    return np.flatnonzero(last).astype(np.int64)


def build_calendar(price_dates: pd.Series) -> Calendar:
    """Sessions = FedInvest price dates; closures = weekdays without prices (plus 2025-01-01)."""
    days = pd.DatetimeIndex(price_dates.unique()).sort_values()
    weekdays = pd.bdate_range(days[0], days[-1])
    holidays = tuple(sorted({*weekdays.difference(days).date, *EXTRA_HOLIDAYS}))
    settle = windows.settle_days(days.date, holidays)
    return Calendar(days=days, settle=settle, holidays=holidays, decisions=weekly_decisions(days))


# ------------------------------------------------------------------------------ marks panel


def tenor_of(term_years: ArrayLikeFloat) -> FloatArray:
    """Nearest standard issue tenor (2, 3, 5, 7, 10, 20, 30 years) to an original term."""
    terms = np.asarray(term_years, dtype=float)
    return np.asarray(TENORS[np.abs(terms[:, None] - TENORS[None, :]).argmin(axis=1)])


def otr_rank(
    tenor: FloatArray,
    issue: NDArray[np.datetime64],
    day: NDArray[np.datetime64],
    master: pd.DataFrame,
) -> IntArray:
    """Issues of the same tenor issued after this one and by ``day`` (0 = on-the-run)."""
    out = np.full(len(tenor), -1, dtype=np.int64)
    m_tenor = tenor_of(master["term_years"].to_numpy(dtype=float))
    for value in np.unique(tenor):
        dates = np.sort(master["issue_date"].to_numpy(dtype="datetime64[D]")[m_tenor == value])
        rows = tenor == value
        issued = np.searchsorted(dates, day[rows], side="right")
        own = np.searchsorted(dates, issue[rows], side="right")
        out[rows] = issued - own
    return out


def trade_bucket(years: FloatArray) -> IntArray:
    """Trading bucket 0..5 for remaining years in [1.5, 30]; -1 outside."""
    edges = np.asarray(TRADE_EDGES)
    idx = np.searchsorted(edges, years, side="right") - 1
    idx = np.where(years == edges[-1], len(BUCKETS) - 1, idx)
    return np.where((years >= edges[0]) & (years <= edges[-1]), idx, -1).astype(np.int64)


def build_panel(prices: pd.DataFrame, master: pd.DataFrame, cal: Calendar) -> pd.DataFrame:
    """One row per (session, nominal CUSIP): survey and end-of-day risk, checks, universe flags."""
    frame = prices.assign(k=cal.days.get_indexer(pd.DatetimeIndex(prices["date"])))
    if frame["k"].lt(0).any():
        msg = "price date outside the calendar"
        raise ValueError(msg)
    frame = frame.assign(settle=cal.settle[frame["k"].to_numpy()])
    frame = frame.loc[frame["settle"].lt(frame["maturity"])].reset_index(drop=True)
    years = curve.remaining_years(frame["maturity"], frame["date"])
    decision = windows.ny_clock(
        pd.DatetimeIndex(frame["date"]).date, DECISION_HOUR, DECISION_MINUTE
    )
    survey_ok = (
        np.isfinite(frame["buy_px"])
        & frame["buy_px"].gt(0)
        & (pd.DatetimeIndex(frame["buy_sell_available_at"]) <= decision)
    ).to_numpy()
    risk = curve.cash_risk(
        frame["buy_px"].where(survey_ok), frame["coupon_pct"], frame["maturity"], frame["settle"]
    )
    eod = curve.cash_risk(
        frame["eod_px"].where(frame["eod_px"].gt(0)),
        frame["coupon_pct"],
        frame["maturity"],
        frame["settle"],
    ).add_prefix("eod_")
    gap = 100 * (eod["eod_yield_pct"] - risk["yield_pct"])
    checked = (
        survey_ok
        & np.isfinite(eod["eod_dirty_px"].to_numpy(dtype=float))
        & (gap.abs() <= CHECK_GAP_BP + 1e-9).to_numpy(dtype=bool)
    )
    info = master.set_index("cusip")[["term_years", "issue_date"]]
    known = frame["cusip"].isin(info.index)
    if not known.all():
        msg = "FedInvest CUSIP missing from the security master"
        raise ValueError(msg)
    term = info["term_years"].reindex(frame["cusip"]).to_numpy(dtype=float)
    issue = info["issue_date"].reindex(frame["cusip"]).to_numpy(dtype="datetime64[D]")
    tenor = tenor_of(term)
    day = frame["date"].to_numpy(dtype="datetime64[D]")
    rank = otr_rank(tenor, issue, day, master)
    bucket = trade_bucket(years)
    panel = pd.concat([frame, risk, eod], axis=1).assign(
        maturity_years=years,
        survey_ok=survey_ok,
        checked=checked,
        original_term=term,
        tenor=tenor,
        issue_date=issue,
        otr_rank=rank,
        bucket=bucket,
        desk_bucket=curve.cash_bucket(years),
        root=np.asarray(curve.HEDGE_ROOTS)[np.searchsorted(curve.HEDGE_CUTS, years, side="right")],
    )
    universe = survey_ok & (bucket >= 0) & (rank >= 1) & np.isfinite(panel["dv01_usd_per_100"])
    return panel.assign(universe=universe)


# ------------------------------------------------------------------------------ curve


def fit_day(cross: pd.DataFrame, taus: tuple[float, float]) -> tuple[curve.NSS, FloatArray]:
    """Frozen-tau NSS fit of one session's universe; residual yield bp (positive = cheap)."""
    fit, error_bp = curve.fit_nss(cross, fixed_taus=taus)
    return fit, np.asarray(error_bp, dtype=float)


def calibrate_taus(panel: pd.DataFrame, cal: Calendar) -> tuple[tuple[float, float], FloatArray]:
    """TAU_GRID pair with the least summed squared residual (bp) over the 2012-2013 sessions."""
    rows = panel.loc[panel["universe"] & cal.days.year[panel["k"]].isin(TAU_YEARS)]
    sse = np.zeros(len(curve.TAU_GRID))
    for _, cross in rows.groupby("k", sort=True):
        frame = cross.reset_index(drop=True)
        for j, taus in enumerate(curve.TAU_GRID):
            try:
                _, err = fit_day(frame, taus)
            except ValueError:
                sse[j] = np.inf
                continue
            sse[j] += float(err @ err)
    best = int(np.argmin(sse))
    return curve.TAU_GRID[best], sse


def zero_yield_pct(fit: curve.NSS, years: FloatArray) -> FloatArray:
    """NSS continuously compounded zero yield (percent) at maturities ``years``."""
    t = np.maximum(np.asarray(years, dtype=float), 1e-3)
    a, b = t / fit.tau1, t / fit.tau2
    slope = -np.expm1(-a) / a
    load = np.stack(
        [np.ones_like(a), slope, slope - np.exp(-a), -np.expm1(-b) / b - np.exp(-b)], axis=-1
    )
    return np.asarray(load @ fit.beta_pct, dtype=float)


def residuals(panel: pd.DataFrame, taus: tuple[float, float]) -> tuple[FloatArray, FloatArray]:
    """Daily residual bp and 14-day roll-down bp for every universe row (NaN elsewhere)."""
    resid = np.full(len(panel), np.nan)
    roll = np.full(len(panel), np.nan)
    horizon = CARRY_DAYS / curve.DAYS_PER_YEAR
    uni = panel.loc[panel["universe"]]
    for _, cross in uni.groupby("k", sort=True):
        frame = cross.reset_index()
        try:
            fit, err = fit_day(frame, taus)
        except ValueError:
            log.warning("no NSS fit on session %s", int(frame["k"].iloc[0]))
            continue
        where = frame["index"].to_numpy()
        resid[where] = err
        years = frame["maturity_years"].to_numpy(dtype=float)
        roll[where] = 100 * (zero_yield_pct(fit, years) - zero_yield_pct(fit, years - horizon))
    return resid, roll


def residual_z(wide: pd.DataFrame, window: int, min_obs: int) -> pd.DataFrame:
    """Residual today minus the mean of the previous ``window`` sessions, over their SD."""
    history = wide.shift(1).rolling(window, min_periods=min_obs)
    sigma = history.std(ddof=1)
    return (wide - history.mean()) / sigma.where(sigma.gt(0))


# ------------------------------------------------------------------------------ schedule features


def sessions_to_auction(
    days: NDArray[np.datetime64],
    tenors: FloatArray,
    auctions: pd.DataFrame,
    holidays: Sequence[date],
) -> FloatArray:
    """Sessions from each decision day to the next auction of the tenor known at that day."""
    a_tenor = tenor_of(auctions["term_years"].to_numpy(dtype=float))
    a_day = auctions["auction_date"].to_numpy(dtype="datetime64[D]")
    a_ann = auctions["announcement_date"].to_numpy(dtype="datetime64[D]")
    hol = np.asarray(sorted(holidays), dtype="datetime64[D]")
    out = np.full(len(days), float(AUCTION_CAP))
    for value in np.unique(tenors):
        sel = a_tenor == value
        auc, ann = a_day[sel], a_ann[sel]
        order = np.argsort(auc)
        auc, ann = auc[order], ann[order]
        rows = np.flatnonzero(tenors == value)
        for day in np.unique(days[rows]):
            announced = auc[(ann <= day) & (auc > day)]
            if len(announced):
                nxt = announced.min()
            else:
                past = auc[auc <= day]
                if not len(past):
                    continue
                nxt = (pd.Timestamp(past.max()) + pd.DateOffset(months=1)).to_datetime64()
                nxt = np.datetime64(nxt, "D")
            if nxt <= day:
                continue
            count = float(np.busday_count(day, nxt, holidays=hol))
            out[rows[days[rows] == day]] = min(count, AUCTION_CAP)
    return out


def reopening_pending(
    days: NDArray[np.datetime64], cusips: NDArray[np.str_], auctions: pd.DataFrame
) -> FloatArray:
    """1 when a reopening of the CUSIP is announced by the day and issues after it."""
    reo = auctions.loc[auctions["reopening"], ["cusip", "announcement_date", "issue_date"]]
    out = np.zeros(len(days))
    lookup: dict[str, list[tuple[np.datetime64, np.datetime64]]] = {}
    for cusip, ann, iss in reo.itertuples(index=False):
        lookup.setdefault(str(cusip), []).append((np.datetime64(ann, "D"), np.datetime64(iss, "D")))
    for i, (day, cusip) in enumerate(zip(days, cusips, strict=True)):
        events = lookup.get(str(cusip), ())
        if any(ann <= day < iss for ann, iss in events):
            out[i] = 1.0
    return out


def month_end_sessions(cal: Calendar) -> IntArray:
    """Indices of the last session of every calendar month."""
    period = cal.days.year * 12 + cal.days.month
    last = np.r_[period[1:] != period[:-1], True]
    return np.flatnonzero(last).astype(np.int64)


def index_entry_exit(
    k: IntArray,
    cusips: NDArray[np.str_],
    maturity: NDArray[np.datetime64],
    cal: Calendar,
    auctions: pd.DataFrame,
) -> FloatArray:
    """+1 new par enters / -1 crosses below a sub-index edge at the next month-end in the hold."""
    ends = month_end_sessions(cal)
    out = np.zeros(len(k))
    pos = np.searchsorted(ends, k, side="right")
    live = (pos < len(ends)) & (pos >= 1)
    nxt = np.where(live, ends[np.minimum(pos, len(ends) - 1)], -1)
    prev = np.where(live, ends[np.maximum(pos - 1, 0)], -1)
    live &= (nxt > k) & (nxt <= k + HOLD)
    days = cal.days.to_numpy(dtype="datetime64[D]")
    me_next = days[np.maximum(nxt, 0)]
    me_prev = days[np.maximum(prev, 0)]
    rem_next = (maturity - me_next).astype(float) / curve.DAYS_PER_YEAR
    rem_prev = (maturity - me_prev).astype(float) / curve.DAYS_PER_YEAR
    crosses = np.zeros(len(k), dtype=bool)
    for edge in SUBINDEX_EDGES:
        crosses |= (rem_next < edge) & (rem_prev >= edge)
    issues = auctions[["cusip", "announcement_date", "issue_date"]]
    lookup: dict[str, list[tuple[np.datetime64, np.datetime64]]] = {}
    for cusip, ann, iss in issues.itertuples(index=False):
        lookup.setdefault(str(cusip), []).append((np.datetime64(ann, "D"), np.datetime64(iss, "D")))
    today = days[k]
    for i in np.flatnonzero(live):
        events = lookup.get(str(cusips[i]), ())
        if any(ann <= today[i] and me_prev[i] < iss <= me_next[i] for ann, iss in events):
            out[i] = 1.0
        elif crosses[i]:
            out[i] = -1.0
    return out


def front_delivery(day: date) -> date:
    """First day of the first March/June/September/December month starting after ``day``."""
    month = (day.month // 3 + 1) * 3
    return date(day.year + 1, 3, 1) if month > 12 else date(day.year, month, 1)


def basket_ctd(day: date, rows: pd.DataFrame) -> FloatArray:
    """Ordinal 0/1/2 (none, deliverable, shortest deliverable) for the front quarterly contract."""
    first = front_delivery(day)
    last = (pd.Timestamp(first) + pd.offsets.MonthEnd(0)).date()
    mat = rows["maturity"].to_numpy(dtype="datetime64[D]")
    rem_first = (mat - np.datetime64(first, "D")).astype(float) / curve.DAYS_PER_YEAR
    rem_last = (mat - np.datetime64(last, "D")).astype(float) / curve.DAYS_PER_YEAR
    term = rows["original_term"].to_numpy(dtype=float)
    out = np.zeros(len(rows))
    for root, max_term, lo, hi in BASKETS:
        if root == "TN" and first < TN_FIRST_DELIVERY:
            continue
        if root == "ZT":
            member = (term <= max_term) & (rem_first >= lo) & (rem_last <= hi)
        elif root in ("ZB", "UB"):
            member = (term > 10.5) & (rem_first >= lo) & (rem_first < hi)
        else:
            member = (term <= max_term) & (rem_first >= lo) & (rem_first <= hi)
        if not member.any():
            continue
        flag = member.astype(float)
        idx = np.flatnonzero(member)
        flag[idx[np.argmin(mat[idx])]] = 2.0
        out = np.maximum(out, flag)
    return out


def soma_share(
    days: NDArray[np.datetime64], cusips: NDArray[np.str_], soma: pd.DataFrame
) -> FloatArray:
    """SOMA ``percentOutstanding`` of the latest weekly snapshot usable at the day (absent = 0)."""
    usable = (soma["asof"] + pd.Timedelta(days=SOMA_LAG_DAYS)).to_numpy(dtype="datetime64[D]")
    snaps = np.unique(usable)
    values = soma.assign(usable=usable).set_index(["usable", "cusip"])["percentOutstanding"]
    values = pd.to_numeric(values, errors="coerce").groupby(level=[0, 1]).max()
    pos = np.searchsorted(snaps, days, side="right") - 1
    out = np.zeros(len(days))
    ok = pos >= 0
    keys = pd.MultiIndex.from_arrays(
        [pd.DatetimeIndex(snaps[np.maximum(pos, 0)]), pd.Index(cusips)]
    )
    found = values.reindex(keys).to_numpy(dtype=float)
    out[ok] = np.nan_to_num(found[ok], nan=0.0)
    return out


def session_of_availability(stamps: pd.Series, cal: Calendar) -> IntArray:
    """First session whose 15:30 New York decision clock is at or after each UTC timestamp."""
    clocks = windows.ny_clock(cal.days.date, DECISION_HOUR, DECISION_MINUTE)
    return np.searchsorted(
        clocks.as_unit("ns").asi8, pd.DatetimeIndex(stamps).as_unit("ns").asi8, side="left"
    )


def lending_par(
    k: IntArray, cusips: NDArray[np.str_], lending: pd.DataFrame, cal: Calendar
) -> FloatArray:
    """SOMA lending par accepted (USD) usable over the last five sessions to each decision."""
    avail = session_of_availability(lending["available_at"], cal)
    frame = pd.DataFrame(
        {"k": avail, "cusip": lending["cusip"].to_numpy(), "par": lending["par_accepted_usd"]}
    )
    frame = frame.loc[frame["k"] < cal.n]
    daily = frame.groupby(["cusip", "k"])["par"].sum()
    cum: dict[str, tuple[IntArray, FloatArray]] = {
        str(c): (g.index.get_level_values("k").to_numpy(), np.cumsum(g.to_numpy(dtype=float)))
        for c, g in daily.groupby(level="cusip")
    }
    out = np.zeros(len(k))
    for i, (ki, c) in enumerate(zip(k, cusips, strict=True)):
        hit = cum.get(str(c))
        if hit is None:
            continue
        ks, total = hit
        hi = np.searchsorted(ks, ki, side="right")
        lo = np.searchsorted(ks, ki - LENDING_SESSIONS, side="right")
        out[i] = (total[hi - 1] if hi else 0.0) - (total[lo - 1] if lo else 0.0)
    return out


def stripped_share(
    k: IntArray, cusips: NDArray[np.str_], strips: pd.DataFrame, cal: Calendar
) -> FloatArray:
    """MSPD stripped / outstanding of the latest month usable (6th session of month + 1)."""
    rec = strips["record"]
    nxt = (rec + pd.offsets.MonthBegin(1)).dt.normalize()
    usable_k = np.full(len(strips), cal.n, dtype=np.int64)
    period = cal.days.year * 12 + cal.days.month
    for month in nxt.unique():
        target = month.year * 12 + month.month
        idx = np.flatnonzero(period == target)
        if len(idx) >= MSPD_SESSION:
            usable_k[(nxt == month).to_numpy()] = idx[MSPD_SESSION - 1]
    out_amt = pd.to_numeric(strips["outstanding_amt"], errors="coerce")
    strip_amt = pd.to_numeric(strips["portion_stripped_amt"], errors="coerce")
    frame = pd.DataFrame(
        {
            "k": usable_k,
            "cusip": strips["security_class2_desc"].str.strip().to_numpy(),
            "share": (strip_amt / out_amt.where(out_amt.gt(0))).to_numpy(),
        }
    ).dropna()
    frame = frame.loc[frame["k"] < cal.n].sort_values("k")
    query = pd.DataFrame({"k": k, "cusip": cusips, "row": np.arange(len(k))}).sort_values("k")
    merged = pd.merge_asof(query, frame, on="k", by="cusip", direction="backward")
    out = np.full(len(k), np.nan)
    out[merged["row"].to_numpy()] = merged["share"].to_numpy(dtype=float)
    return out


def gc_at_decision(rates: pd.DataFrame, cal: Calendar) -> FloatArray:
    """Latest GC rate (EFFR before 2018-04-02, SOFR after) published by each session's 15:30."""
    sofr_from = pd.Timestamp(financing.SOFR_START, tz="UTC")
    use = rates.loc[
        (rates["rate_type"].eq("EFFR") & rates["date"].lt(sofr_from))
        | (rates["rate_type"].eq("SOFR") & rates["date"].ge(sofr_from))
    ]
    use = use.dropna(subset=["rate_pct"]).sort_values("available_at")
    clocks = windows.ny_clock(cal.days.date, DECISION_HOUR, DECISION_MINUTE)
    stamps = pd.DatetimeIndex(use["available_at"]).as_unit("ns").asi8
    pos = np.searchsorted(stamps, clocks.as_unit("ns").asi8, side="right") - 1
    values = use["rate_pct"].to_numpy(dtype=float)
    # latest by rate date among those published: published order equals rate-date order here
    return np.where(pos >= 0, values[np.maximum(pos, 0)], np.nan)


# ------------------------------------------------------------------------------ feature panel


def rank_within(values: FloatArray, groups: IntArray) -> FloatArray:
    """Average-tie rank within each group mapped to [-1, 1]; NaN and singletons -> 0."""
    frame = pd.DataFrame({"v": values, "g": groups})
    ranks = frame.groupby("g")["v"].rank(method="average")
    count = frame["v"].notna().groupby(frame["g"]).transform("sum")
    scaled = 2 * (ranks - 1) / (count - 1) - 1
    return np.nan_to_num(scaled.where(count.gt(1)).to_numpy(dtype=float), nan=0.0)


def raw_features(panel: pd.DataFrame, inputs: Inputs, cal: Calendar) -> pd.DataFrame:
    """Unranked features of every universe row on a decision session.

    ``panel`` carries ``resid_bp`` and ``roll_bp`` (``residuals``); every value uses data
    available by 15:30 New York on the row's session.
    """
    wide = (
        pd.DataFrame({"k": panel["k"], "cusip": panel["cusip"], "r": panel["resid_bp"]})
        .dropna()
        .pivot_table(index="k", columns="cusip", values="r", aggfunc="first")
        .reindex(range(cal.n))
    )
    is_decision = np.zeros(cal.n, dtype=bool)
    is_decision[cal.decisions] = True
    rows = panel.loc[panel["universe"] & is_decision[panel["k"].to_numpy()]].reset_index(drop=True)
    k = rows["k"].to_numpy(dtype=np.int64)
    cusips = rows["cusip"].to_numpy(dtype=str)
    day = rows["date"].to_numpy(dtype="datetime64[D]")
    maturity = rows["maturity"].to_numpy(dtype="datetime64[D]")
    feats: dict[str, FloatArray] = {}
    for (window, min_obs), name in zip(Z_WINDOWS, FEATURES[:3], strict=True):
        z = residual_z(wide, window, min_obs)
        rpos = z.index.get_indexer(k)
        cpos = z.columns.get_indexer(cusips)
        feats[name] = np.where(
            cpos >= 0, z.to_numpy(dtype=float)[rpos, np.maximum(cpos, 0)], np.nan
        )
    feats["age_years"] = (day - rows["issue_date"].to_numpy(dtype="datetime64[D]")).astype(
        float
    ) / curve.DAYS_PER_YEAR
    feats["sessions_to_auction"] = sessions_to_auction(
        day, rows["tenor"].to_numpy(dtype=float), inputs.auctions, cal.holidays
    )
    feats["otr_rank"] = rows["otr_rank"].to_numpy(dtype=float)
    feats["reopening_pending"] = reopening_pending(day, cusips, inputs.auctions)
    feats["index_entry_exit"] = index_entry_exit(k, cusips, maturity, cal, inputs.auctions)
    feats["coupon_minus_yield"] = (rows["coupon_pct"] - rows["yield_pct"]).to_numpy(dtype=float)
    whole_years = np.floor(rows["maturity_years"].to_numpy(dtype=float))
    feats["de_minimis_distance"] = rows["buy_px"].to_numpy(dtype=float) - (100 - 0.25 * whole_years)
    feats["soma_share"] = soma_share(day, cusips, inputs.soma)
    feats["soma_lending_par"] = lending_par(k, cusips, inputs.lending, cal)
    feats["stripped_share"] = stripped_share(k, cusips, inputs.strips, cal)
    ctd = np.zeros(len(rows))
    all_rows = panel.loc[panel["survey_ok"] & is_decision[panel["k"].to_numpy()]]
    deliverable = all_rows.groupby("k")
    for kk, group in deliverable:
        flags = pd.Series(basket_ctd(cal.days[int(kk)].date(), group), index=group["cusip"])
        sel = k == int(kk)
        ctd[sel] = flags.reindex(cusips[sel]).to_numpy(dtype=float)
    feats["basket_ctd"] = ctd
    gc = gc_at_decision(inputs.rates, cal)[k]
    dirty = rows["dirty_px"].to_numpy(dtype=float)
    carry_px = rows["coupon_pct"].to_numpy(dtype=float) * CARRY_DAYS / curve.DAYS_PER_YEAR - (
        gc / 100 * dirty * CARRY_DAYS / 360
    )
    feats["carry_roll_bp"] = carry_px / rows["dv01_usd_per_100"].to_numpy(dtype=float) + rows[
        "roll_bp"
    ].to_numpy(dtype=float)
    return rows[[*ROW_COLUMNS]].assign(**feats)


def ranked(features: pd.DataFrame) -> FloatArray:
    """Feature matrix ranked within (session, bucket) to [-1, 1]."""
    groups = (features["k"].to_numpy() * 10 + features["bucket"].to_numpy()).astype(np.int64)
    return np.column_stack(
        [rank_within(features[name].to_numpy(dtype=float), groups) for name in FEATURES]
    )


# ------------------------------------------------------------------------------ leg P&L


@dataclass(frozen=True, slots=True, kw_only=True)
class Legs:
    """Per decision row: long-leg daily P&L (bp per entry DV01), short fee, costs, validity."""

    daily: FloatArray  # (n, HOLD) price + coupon - GC, long side
    fee: FloatArray  # (n, HOLD) SOMA fee if held short, bp
    cost_in: FloatArray  # entry order bp
    cost_out: FloatArray  # exit order bp
    valid: BoolArray


def wide_marks(panel: pd.DataFrame, cal: Calendar, cusips: pd.Index) -> dict[str, FloatArray]:
    """Session x CUSIP arrays: EOD clean, checked, accrued-minus-coupons base and desk bucket."""
    shape = (cal.n, len(cusips))
    col = cusips.get_indexer(panel["cusip"])
    k = panel["k"].to_numpy()
    clean = np.full(shape, np.nan)
    clean[k, col] = panel["eod_px"].where(panel["eod_px"].gt(0)).to_numpy(dtype=float)
    checked = np.zeros(shape)
    checked[k, col] = panel["checked"].to_numpy(dtype=float)
    desk = np.zeros(shape)
    desk[k, col] = panel["desk_bucket"].to_numpy(dtype=float)
    info = panel.drop_duplicates("cusip").set_index("cusip")
    maturity = info["maturity"].reindex(cusips).to_numpy(dtype="datetime64[D]")
    coupon = info["coupon_pct"].reindex(cusips).to_numpy(dtype=float)
    settle = cal.settle.to_numpy(dtype="datetime64[D]")
    stl = np.broadcast_to(settle[:, None], shape).ravel()
    mat = np.broadcast_to(maturity[None, :], shape).ravel()
    alive = stl < mat
    base = np.full(stl.shape, np.nan)
    prev, following, left = cash.coupon_period(stl[alive], mat[alive])
    cpn = np.broadcast_to(coupon[None, :], shape).ravel()[alive] / 2
    accrued = cpn * ((stl[alive] - prev) / (following - prev))
    base[alive] = accrued - cpn * left
    return {"clean": clean, "checked": checked, "base": base.reshape(shape), "desk": desk}


def leg_paths(
    rows: pd.DataFrame,
    marks: Mapping[str, FloatArray],
    cusips: pd.Index,
    *,
    gc: FloatArray,
    fee: FloatArray,
    cost_by_bucket: Mapping[int, float],
    n_sessions: int,
) -> Legs:
    """Ten-session daily P&L of a long leg entered at each row's EOD mark (engine conventions)."""
    n = len(rows)
    k0 = rows["k"].to_numpy(dtype=np.int64)
    c = cusips.get_indexer(rows["cusip"])
    span = k0[:, None] + np.arange(HOLD + 1)[None, :]
    inside = span[:, -1] < n_sessions
    span = np.minimum(span, n_sessions - 1)
    cc = c[:, None]
    clean = marks["clean"][span, cc]
    accepted = marks["checked"][span, cc] > 0
    accepted[:, -1] = np.isfinite(clean[:, -1])
    masked = np.where(accepted, clean, np.nan)
    pos = np.where(np.isfinite(masked), np.arange(HOLD + 1)[None, :], 0)
    pos = np.maximum.accumulate(pos, axis=1)
    filled = np.take_along_axis(masked, pos, axis=1)
    total = filled + marks["base"][span, cc]
    dirty = rows["eod_dirty_px"].to_numpy(dtype=float)
    dv01 = rows["eod_dv01_usd_per_100"].to_numpy(dtype=float)
    gc_w = gc[span[:, 1:]]
    daily = (np.diff(total, axis=1) - dirty[:, None] * gc_w) / dv01[:, None]
    fee_w = fee[span[:, 1:], cc] * (dirty / dv01)[:, None]
    lookup = np.zeros(int(max(curve.CASH_BUCKETS)) + 1)
    for bucket, cost in cost_by_bucket.items():
        lookup[bucket] = cost
    desk = marks["desk"]
    cost_in = lookup[desk[k0, c].astype(np.int64)]
    cost_out = lookup[desk[span[:, -1], c].astype(np.int64)]
    valid = (
        inside
        & (marks["checked"][k0, c] > 0)
        & np.isfinite(daily).all(axis=1)
        & np.isfinite(fee_w).all(axis=1)
        & (dv01 > 0)
        & (cost_in > 0)
        & (cost_out > 0)
    )
    return Legs(
        daily=np.where(valid[:, None], daily, 0.0),
        fee=np.where(valid[:, None], fee_w, 0.0),
        cost_in=cost_in,
        cost_out=cost_out,
        valid=valid if n else np.zeros(0, dtype=bool),
    )


def bucket_target(legs: Legs, rows: pd.DataFrame) -> FloatArray:
    """Ten-session long P&L minus the equal-DV01 mean of its (session, bucket); NaN if invalid."""
    total = np.where(legs.valid, legs.daily.sum(axis=1), np.nan)
    frame = pd.DataFrame({"t": total, "k": rows["k"].to_numpy(), "b": rows["bucket"].to_numpy()})
    mean = frame.groupby(["k", "b"])["t"].transform("mean")
    return (frame["t"] - mean).to_numpy(dtype=float)


def parse_bucket_range(text: str) -> tuple[int, int] | None:
    """Buyback maturity range like ``1Mo to 2Y`` or ``7.5Y to 30Y`` as (months, months)."""
    parts = [p.strip() for p in str(text).split(" to ")]
    if len(parts) != 2:
        return None
    out: list[int] = []
    for part in parts:
        if part.endswith("Mo"):
            out.append(round(float(part[:-2])))
        elif part.endswith("Y"):
            out.append(round(12 * float(part[:-1])))
        else:
            return None
    return out[0], out[1]


def buyback_footprint(rows: pd.DataFrame, buybacks: pd.DataFrame, cal: Calendar) -> BoolArray:
    """True where a nominal-coupon buyback inside the hold covers the row's maturity (OPS-1)."""
    ops = buybacks.loc[
        buybacks["security_type"].eq("Nominal Coupons")
        & buybacks["operation_type"].isin(BUYBACK_TYPES)
        & buybacks["op"].ge(pd.Timestamp(BUYBACK_FROM))
    ]
    hit = np.zeros(len(rows), dtype=bool)
    k = rows["k"].to_numpy()
    maturity = pd.DatetimeIndex(rows["maturity"])
    for op_day, text in zip(ops["op"], ops["maturity_bucket"], strict=True):
        span = parse_bucket_range(text)
        if span is None:
            continue
        ko = int(cal.days.searchsorted(op_day))
        if ko >= cal.n or cal.days[ko] != op_day:
            continue
        lo = op_day + pd.DateOffset(months=span[0])
        hi = op_day + pd.DateOffset(months=span[1])
        hit |= (k <= ko) & (ko <= k + HOLD) & (maturity >= lo) & (maturity <= hi)
    return hit


# ------------------------------------------------------------------------------ models


def train_mask(k: IntArray, year: int, cal: Calendar) -> BoolArray:
    """Rows training test year ``year``: from 2012-01-01, target ending by the end of Y-1."""
    start = int(cal.days.searchsorted(pd.Timestamp(TRAIN_START)))
    last = cal.last_index_of_year(year - 1)
    return (k >= start) & (k + HOLD <= last)


def test_mask(k: IntArray, year: int, cal: Calendar) -> BoolArray:
    """Decision rows of test year ``year``."""
    return np.asarray(cal.days.year[k] == year)


def winsorize(y: FloatArray) -> FloatArray:
    """Clip at the 1st and 99th percentiles of ``y``."""
    lo, hi = np.quantile(y, WINSOR)
    return np.clip(y, lo, hi)


def fit_predict(x_tr: FloatArray, y_tr: FloatArray, x_te: FloatArray, alpha: float) -> FloatArray:
    """Average of the ridge and HGB forecasts fitted on (x_tr, winsorized y_tr)."""
    y = winsorize(y_tr)
    ridge = Ridge(alpha=alpha).fit(x_tr, y)
    hgb = HistGradientBoostingRegressor(early_stopping=False, random_state=0, **HGB_PARAMS).fit(
        x_tr, y
    )
    return np.asarray((ridge.predict(x_te) + hgb.predict(x_te)) / 2, dtype=float)


def mean_ic(forecast: FloatArray, target: FloatArray, groups: IntArray) -> float:
    """Mean Spearman correlation within groups with at least 6 finite pairs."""
    frame = pd.DataFrame({"f": forecast, "t": target, "g": groups}).dropna()
    values = [
        float(spearmanr(g["f"], g["t"]).statistic)
        for _, g in frame.groupby("g")
        if len(g) >= 2 * TOP and not (g["f"] == g["f"].iloc[0]).all()
    ]
    return float(np.nanmean(values)) if values else math.nan


def tune_alpha(
    x: FloatArray, y: FloatArray, k: IntArray, groups: IntArray, cal: Calendar
) -> tuple[float, dict[str, float]]:
    """Ridge penalty by mean IC on 2017-2018, training on 2012..2016 (targets inside windows)."""
    start = int(cal.days.searchsorted(pd.Timestamp(TRAIN_START)))
    tr = (k >= start) & (k + HOLD <= cal.last_index_of_year(TUNE_TRAIN_LAST)) & np.isfinite(y)
    first_val = cal.last_index_of_year(TUNE_VAL_YEARS[0] - 1) + 1
    va = (k >= first_val) & (k + HOLD <= cal.last_index_of_year(TUNE_VAL_YEARS[-1]))
    va &= np.isfinite(y)
    scores: dict[str, float] = {}
    y_tr = winsorize(y[tr])
    for alpha in RIDGE_GRID:
        pred = Ridge(alpha=alpha).fit(x[tr], y_tr).predict(x[va])
        scores[str(alpha)] = mean_ic(pred, y[va], groups[va])
    best = max(RIDGE_GRID, key=lambda a: scores[str(a)])
    return best, scores


def walk_forward(
    x: FloatArray,
    y: FloatArray,
    k: IntArray,
    *,
    years: Sequence[int],
    alpha: float,
    cal: Calendar,
) -> FloatArray:
    """Out-of-sample forecasts for the decision rows of each test year (NaN elsewhere)."""
    out = np.full(len(k), np.nan)
    for year in years:
        tr = train_mask(k, year, cal) & np.isfinite(y)
        te = test_mask(k, year, cal)
        if not te.any():
            continue
        out[te] = fit_predict(x[tr], y[tr], x[te], alpha)
    return out


# ------------------------------------------------------------------------------ book


def select(forecast: FloatArray, groups: IntArray, tradable: BoolArray) -> IntArray:
    """+1 for the top TOP, -1 for the bottom TOP forecasts of each group with >= 2*TOP names."""
    side = np.zeros(len(forecast), dtype=np.int64)
    ok = tradable & np.isfinite(forecast)
    idx = np.flatnonzero(ok)
    if not len(idx):
        return side
    order = np.lexsort((forecast[idx], groups[idx]))
    idx = idx[order]
    g = groups[idx]
    starts = np.flatnonzero(np.r_[True, g[1:] != g[:-1]])
    ends = np.r_[starts[1:], len(idx)]
    for a, b in zip(starts, ends, strict=True):
        if b - a < 2 * TOP:
            continue
        side[idx[a : a + TOP]] = -1
        side[idx[b - TOP : b]] = 1
    return side


@dataclass(frozen=True, slots=True, kw_only=True)
class Book:
    """Daily book P&L (bp per USD 3k DV01 leg) and per-leg totals for the selected rows."""

    gross: FloatArray  # by session
    fee: FloatArray
    cost: FloatArray
    leg_gross: FloatArray  # per selected row
    leg_fee: FloatArray
    leg_cost: FloatArray
    leg_k: IntArray
    leg_group: IntArray
    leg_side: IntArray


def run_book(side: IntArray, legs: Legs, k: IntArray, groups: IntArray, n_sessions: int) -> Book:
    """Scatter the selected legs' daily P&L, SOMA fees and order costs onto the session grid."""
    sel = np.flatnonzero(side != 0)
    s = side[sel].astype(float)
    days = k[sel][:, None] + np.arange(1, HOLD + 1)[None, :]
    pnl_daily = s[:, None] * legs.daily[sel]
    fee_daily = np.where(s[:, None] < 0, legs.fee[sel], 0.0)
    gross = np.zeros(n_sessions)
    fee = np.zeros(n_sessions)
    cost = np.zeros(n_sessions)
    np.add.at(gross, days.ravel(), pnl_daily.ravel())
    np.add.at(fee, days.ravel(), fee_daily.ravel())
    np.add.at(cost, k[sel], legs.cost_in[sel])
    np.add.at(cost, k[sel] + HOLD, legs.cost_out[sel])
    return Book(
        gross=gross,
        fee=fee,
        cost=cost,
        leg_gross=pnl_daily.sum(axis=1),
        leg_fee=fee_daily.sum(axis=1),
        leg_cost=legs.cost_in[sel] + legs.cost_out[sel],
        leg_k=k[sel],
        leg_group=groups[sel],
        leg_side=side[sel],
    )


def nw_t_lag(x: FloatArray, lag: int = NW_LAG) -> float:
    """Newey-West t of the mean with Bartlett weights and a fixed lag."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    if n < 2 * lag + 2:
        return math.nan
    e = v - v.mean()
    s = float(e @ e) / n
    for j in range(1, lag + 1):
        s += 2 * (1 - j / (lag + 1)) * float(e[j:] @ e[:-j]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def sharpe(x: FloatArray) -> float:
    """Annualized Sharpe of a daily series (252 sessions)."""
    sd = float(np.std(x, ddof=1)) if len(x) > 1 else math.nan
    return float(np.mean(x)) / sd * math.sqrt(DAYS_PER_YEAR) if sd > 0 else math.nan


def daily_series(
    side: IntArray, legs: Legs, k: IntArray, cal: Calendar, years: Sequence[int]
) -> tuple[FloatArray, FloatArray, FloatArray, Book]:
    """Daily gross, fee and cost of tranches entered in ``years`` over their active sessions."""
    keep = side * np.isin(cal.days.year[k], list(years)).astype(np.int64)
    book = run_book(keep, legs, k, np.zeros(len(k), dtype=np.int64), cal.n)
    if not len(book.leg_k):
        empty = np.zeros(0)
        return empty, empty, empty, book
    first, last = int(book.leg_k.min()), int(book.leg_k.max()) + HOLD
    window = slice(first, last + 1)
    return book.gross[window], book.fee[window], book.cost[window], book


def summarize(
    side: IntArray,
    legs: Legs,
    k: IntArray,
    *,
    groups: IntArray,
    cal: Calendar,
    years: Sequence[int],
) -> dict[str, float]:
    """Decision statistics of the tranches entered in ``years`` (net of desk-v1, 3k per leg)."""
    gross, fee, cost, book = daily_series(side, legs, k, cal, years)
    if not len(gross):
        return {"pairs": 0.0}
    net = gross - fee - cost
    net2 = gross - fee - 2 * cost
    pairs = len(book.leg_k) / 2
    tranches = len(np.unique(groups[side * np.isin(cal.days.year[k], list(years)) != 0]))
    return {
        "pairs": float(pairs),
        "bucket_tranches": float(tranches),
        "sessions": float(len(net)),
        "gross_bp_per_pair": float(book.leg_gross.sum() / pairs),
        "soma_fee_bp_per_pair": float(book.leg_fee.sum() / pairs),
        "round_trip_bp_per_pair": float(book.leg_cost.sum() / pairs),
        "net_bp_per_pair": float((book.leg_gross - book.leg_fee - book.leg_cost).sum() / pairs),
        "net_cost2x_bp_per_pair": float(
            (book.leg_gross - book.leg_fee - 2 * book.leg_cost).sum() / pairs
        ),
        "gross_over_round_trip": float(book.leg_gross.sum() / book.leg_cost.sum()),
        "sharpe_gross": sharpe(gross),
        "sharpe_net": sharpe(net),
        "sharpe_net_cost2x": sharpe(net2),
        "nw_t_net_lag10": nw_t_lag(net),
        "nw_t_net_auto": desk_cost.nw_t(net),
        "nw_t_net_cost2x_lag10": nw_t_lag(net2),
        "net_usd_per_day": float(net.mean() * pnl.DV01_USD),
        "net_usd_total": float(net.sum() * pnl.DV01_USD),
        "net2x_usd_total": float(net2.sum() * pnl.DV01_USD),
    }


def yearly(
    side: IntArray,
    legs: Legs,
    k: IntArray,
    *,
    groups: IntArray,
    cal: Calendar,
    years: Sequence[int],
) -> dict[str, dict[str, float]]:
    """Per test year statistics (tranches entered in the year)."""
    return {str(y): summarize(side, legs, k, groups=groups, cal=cal, years=(y,)) for y in years}


def decision_sharpe(side: IntArray, legs: Legs, k: IntArray, cal: Calendar) -> float:
    """Net Sharpe of the 2019-2024 tranches (the placebo statistic)."""
    gross, fee, cost, _ = daily_series(side, legs, k, cal, DECISION_YEARS)
    return sharpe(gross - fee - cost) if len(gross) else math.nan


def permute_within(k: IntArray, rng: np.random.Generator) -> IntArray:
    """Row permutation that shuffles rows only among rows of the same decision session."""
    order = np.argsort(k, kind="stable")
    sorted_k = k[order]
    starts = np.flatnonzero(np.r_[True, sorted_k[1:] != sorted_k[:-1]])
    ends = np.r_[starts[1:], len(k)]
    perm = np.arange(len(k))
    for a, b in zip(starts, ends, strict=True):
        block = order[a:b]
        perm[block] = rng.permutation(block)
    return perm


# ------------------------------------------------------------------------------ pipeline


@dataclass(frozen=True, slots=True, kw_only=True)
class Study:
    """Everything the decision needs, built once (no returns read until ``evaluate``)."""

    cal: Calendar
    rows: pd.DataFrame
    x: FloatArray
    y: FloatArray
    k: IntArray
    groups: IntArray
    legs: Legs
    tradable: BoolArray
    footprint: BoolArray
    taus: tuple[float, float]
    last_date: date


def build_study(inputs: Inputs) -> Study:
    """Calendar, curve, features, targets and leg paths for every decision row."""
    cal = build_calendar(inputs.prices["date"])
    last = assert_sealed(cal.days, "calendar")
    panel = build_panel(inputs.prices, inputs.master, cal)
    log.info("panel %d rows; calibrating taus", len(panel))
    taus, _ = calibrate_taus(panel, cal)
    resid, roll = residuals(panel, taus)
    panel = panel.assign(resid_bp=resid, roll_bp=roll)
    log.info("features")
    rows = raw_features(panel, inputs, cal)
    x = ranked(rows)
    cusips = pd.Index(sorted(panel["cusip"].unique()))
    marks = wide_marks(panel, cal, cusips)
    fin = financing.financing_fractions(inputs.rates, list(cal.days.date), list(cal.settle.date))
    gc = fin.fractions["gc_fraction"].to_numpy(dtype=float)
    charges = financing.soma_charges(
        inputs.lending, fin.nights, cutoff_hour=DECISION_HOUR, cutoff_minute=DECISION_MINUTE
    )[0]
    fee = charges.reindex(index=list(cal.days.date), columns=cusips).fillna(0.0).to_numpy(float)
    costs = pnl.OrderCosts(models=desk_cost.load())
    cost_by_bucket = {b: costs.per_order_bp(f"UST{b}YR", 1.0) for b in curve.CASH_BUCKETS}
    legs = leg_paths(
        rows, marks, cusips, gc=gc, fee=fee, cost_by_bucket=cost_by_bucket, n_sessions=cal.n
    )
    y = bucket_target(legs, rows)
    k = rows["k"].to_numpy(dtype=np.int64)
    groups = k * 10 + rows["bucket"].to_numpy(dtype=np.int64)
    footprint = buyback_footprint(rows, inputs.buybacks, cal)
    return Study(
        cal=cal,
        rows=rows,
        x=x,
        y=y,
        k=k,
        groups=groups,
        legs=legs,
        tradable=legs.valid & ~footprint,
        footprint=footprint,
        taus=taus,
        last_date=last,
    )


def feature_coverage(study: Study) -> dict[str, float]:
    """Share of test-year rows whose raw feature is present and non-zero."""
    test = np.isin(study.cal.days.year[study.k], TEST_YEARS)
    out: dict[str, float] = {}
    for name in FEATURES:
        v = study.rows[name].to_numpy(dtype=float)[test]
        out[name] = float((np.isfinite(v) & (v != 0)).mean())
    return out


def evaluate(study: Study, *, placebo_runs: int = PLACEBO_RUNS) -> dict[str, Any]:
    """Tune once, walk forward 2014-2024, trade, score, and run the placebo on 2019-2024."""
    cal, x, y, k, groups = study.cal, study.x, study.y, study.k, study.groups
    alpha, tune_ic = tune_alpha(x, y, k, groups, cal)
    log.info("ridge penalty %s; walk-forward", alpha)
    forecast = walk_forward(x, y, k, years=TEST_YEARS, alpha=alpha, cal=cal)
    side = select(forecast, groups, study.tradable)
    periods = {
        "development": summarize(side, study.legs, k, groups=groups, cal=cal, years=DEV_YEARS),
        "validation": summarize(side, study.legs, k, groups=groups, cal=cal, years=DECISION_YEARS),
    }
    years = yearly(side, study.legs, k, groups=groups, cal=cal, years=TEST_YEARS)
    ic = {
        str(yr): mean_ic(forecast[m], y[m], groups[m])
        for yr in TEST_YEARS
        if (m := test_mask(k, yr, cal)).any()
    }
    actual = decision_sharpe(side, study.legs, k, cal)
    rng = np.random.default_rng(PLACEBO_SEED)
    placebo: list[float] = []
    for run in range(placebo_runs):
        perm = permute_within(k, rng)
        fc = walk_forward(x[perm], y, k, years=DECISION_YEARS, alpha=alpha, cal=cal)
        placebo.append(decision_sharpe(select(fc, groups, study.tradable), study.legs, k, cal))
        log.info("placebo %d/%d", run + 1, placebo_runs)
    sims = np.asarray(placebo, dtype=float)
    p95 = float(np.percentile(sims, PASS_PCTL)) if len(sims) else math.nan
    val = periods["validation"]
    positive = sum(years[str(yr)].get("net_usd_total", 0.0) > 0 for yr in DECISION_YEARS)
    gates = {
        "gate_sharpe_at_least_0p7": val["sharpe_net"] >= PASS_SHARPE,
        "gate_nw_t_at_least_2": val["nw_t_net_lag10"] >= PASS_T,
        "gate_4_of_6_years_positive": positive >= PASS_YEARS,
        "gate_above_placebo_p95": actual > p95,
    }
    in_universe = np.isin(cal.days.year[k], TEST_YEARS)
    return {
        "ridge_penalty": alpha,
        "tune_ic_2017_2018": tune_ic,
        "taus": list(study.taus),
        "periods": periods,
        "years": years,
        "mean_ic_by_year": ic,
        "years_positive_2019_2024": positive,
        "placebo": {
            "runs": len(sims),
            "actual_sharpe_net": actual,
            "p95": p95,
            "mean": float(sims.mean()) if len(sims) else math.nan,
            "sd": float(sims.std(ddof=1)) if len(sims) > 1 else math.nan,
            "percentile_of_actual": float(100 * (sims < actual).mean()) if len(sims) else math.nan,
        },
        "gates": gates,
        "pass": all(gates.values()),
        "counts": {
            "decision_rows_test_years": int(in_universe.sum()),
            "valid_leg_rows_test_years": int((study.legs.valid & in_universe).sum()),
            "ops1_removed_candidate_legs": int((study.footprint & study.legs.valid).sum()),
            "training_rows_with_target": int(np.isfinite(y).sum()),
            "last_date_read": str(study.last_date),
        },
        "feature_coverage": feature_coverage(study),
    }


# ------------------------------------------------------------------------------ outputs


def _clean(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(a): _clean(b) for a, b in value.items()}
    if isinstance(value, list | tuple):
        return [_clean(v) for v in value]
    if isinstance(value, bool | np.bool_):
        return bool(value)
    if isinstance(value, float | np.floating):
        return None if not math.isfinite(float(value)) else round(float(value), 6)
    if isinstance(value, int | np.integer):
        return int(value)
    return value


SPANS: Final = {"development": "2014-2018", "validation": "2019-2024"}
UNITS: Final = {
    "pairs": "count",
    "bucket_tranches": "count",
    "sessions": "count",
    "gross_bp_per_pair": "bp",
    "soma_fee_bp_per_pair": "bp",
    "round_trip_bp_per_pair": "bp",
    "net_bp_per_pair": "bp",
    "net_cost2x_bp_per_pair": "bp",
    "gross_over_round_trip": "ratio",
    "sharpe_gross": "ratio",
    "sharpe_net": "ratio",
    "sharpe_net_cost2x": "ratio",
    "nw_t_net_lag10": "t",
    "nw_t_net_auto": "t",
    "nw_t_net_cost2x_lag10": "t",
    "net_usd_per_day": "usd",
    "net_usd_total": "usd",
    "net2x_usd_total": "usd",
}


def trial_rows(result: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """trials.jsonl rows: development = 2014-2018 test years, validation = 2019-2024."""
    out: list[dict[str, Any]] = []
    note = "L0 batch 43 screen E (Claude), walk-forward; rulings in L0/claude/b43e/REPORT.md"

    def add(sample: str, metric: str, value: Any, unit: str, n_obs: int) -> None:
        out.append(
            {
                "candidate_id": CANDIDATE,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": _clean(float(value)),
                "unit": unit,
                "n_obs": int(n_obs),
                "cost_id": COST_ID,
                "code": code,
                "status": "ok",
                "note": f"{note} | test years {SPANS[sample]}",
            }
        )

    for sample, years in (("development", DEV_YEARS), ("validation", DECISION_YEARS)):
        stats = result["periods"][sample]
        n = int(stats.get("pairs", 0))
        for metric, unit in UNITS.items():
            if metric in stats:
                add(sample, metric, stats[metric], unit, n)
        for yr in years:
            ys = result["years"][str(yr)]
            ny = int(ys.get("pairs", 0))
            for metric in ("sharpe_net", "net_bp_per_pair", "net_usd_total"):
                if metric in ys:
                    add(sample, f"{metric}_{yr}", ys[metric], UNITS[metric], ny)
            ic = result["mean_ic_by_year"].get(str(yr))
            if ic is not None:
                add(sample, f"mean_ic_{yr}", ic, "ratio", ny)
        positive = sum(result["years"][str(yr)].get("net_usd_total", 0.0) > 0 for yr in years)
        add(sample, "years_positive", positive, "count", len(years))
    pl = result["placebo"]
    n_val = int(result["periods"]["validation"].get("pairs", 0))
    add("validation", "placebo_p95_sharpe_net", pl["p95"], "ratio", pl["runs"])
    add("validation", "placebo_mean_sharpe_net", pl["mean"], "ratio", pl["runs"])
    add(
        "validation",
        "placebo_percentile_of_actual",
        pl["percentile_of_actual"],
        "ratio",
        pl["runs"],
    )
    for gate, ok in result["gates"].items():
        add("validation", gate, float(ok), "pass", n_val)
    add("validation", "gate_all", float(result["pass"]), "pass", n_val)
    return out


def _fmt(v: Any, digits: int = 2) -> str:
    return (
        "n/a" if v is None or (isinstance(v, float) and not math.isfinite(v)) else f"{v:.{digits}f}"
    )


def report_results(result: Mapping[str, Any]) -> str:
    """Markdown results section (aggregates only)."""
    lines = ["## Results", ""]
    lines.append(
        f"Frozen taus {result['taus']}; ridge penalty {result['ridge_penalty']} "
        f"(2017-2018 IC by penalty: "
        + ", ".join(f"{a}: {_fmt(v, 4)}" for a, v in result["tune_ic_2017_2018"].items())
        + ")."
    )
    lines += ["", "| period | pairs | gross bp/pair | RT bp/pair | net bp/pair | net 2x bp/pair |"
              " Sharpe gross | Sharpe net | Sharpe net 2x | NW t (10) | NW t (auto) |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]  # fmt: skip
    for name, label in (("development", "2014-2018 (info)"), ("validation", "2019-2024 (decides)")):
        s = result["periods"][name]
        lines.append(
            f"| {label} | {int(s['pairs'])} | {_fmt(s['gross_bp_per_pair'], 3)} | "
            f"{_fmt(s['round_trip_bp_per_pair'], 3)} | {_fmt(s['net_bp_per_pair'], 3)} | "
            f"{_fmt(s['net_cost2x_bp_per_pair'], 3)} | {_fmt(s['sharpe_gross'])} | "
            f"{_fmt(s['sharpe_net'])} | {_fmt(s['sharpe_net_cost2x'])} | "
            f"{_fmt(s['nw_t_net_lag10'])} | {_fmt(s['nw_t_net_auto'])} |"
        )
    lines += ["", "| test year | pairs | net bp/pair | Sharpe net | net USD (3k/leg) | mean IC |",
              "|---|---:|---:|---:|---:|---:|"]  # fmt: skip
    for yr in TEST_YEARS:
        s = result["years"][str(yr)]
        lines.append(
            f"| {yr} | {int(s.get('pairs', 0))} | {_fmt(s.get('net_bp_per_pair'), 3)} | "
            f"{_fmt(s.get('sharpe_net'))} | {_fmt(s.get('net_usd_total'), 0)} | "
            f"{_fmt(result['mean_ic_by_year'].get(str(yr)), 4)} |"
        )
    pl = result["placebo"]
    lines += [
        "",
        f"Placebo ({pl['runs']} runs, feature rows shuffled across CUSIPs within each date): "
        f"mean net Sharpe {_fmt(pl['mean'])}, SD {_fmt(pl['sd'])}, 95th percentile "
        f"{_fmt(pl['p95'])}; the actual {_fmt(pl['actual_sharpe_net'])} sits at the "
        f"{_fmt(pl['percentile_of_actual'], 0)}th percentile.",
        "",
        "Gates (2019-2024, net desk-v1): "
        + "; ".join(f"{g} = {'pass' if ok else 'fail'}" for g, ok in result["gates"].items())
        + f"; years positive {result['years_positive_2019_2024']} of 6.",
        "",
        f"**Verdict: {'PASS' if result['pass'] else 'FAIL'}** (screen E alone; batch rule needs "
        "screen F to agree).",
        "",
        "Counts: "
        + ", ".join(f"{a} {b}" for a, b in result["counts"].items() if a != "last_date_read")
        + f"; latest date read {result['counts']['last_date_read']}.",
        "",
        "Feature coverage (share of 2014-2024 decision rows with a present, non-zero raw value): "
        + ", ".join(f"{a} {_fmt(b)}" for a, b in result["feature_coverage"].items())
        + ".",
        "",
    ]
    return "\n".join(lines)


def write_outputs(result: dict[str, Any]) -> None:
    """results.json, trials.jsonl and the REPORT.md results section."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    payload = {
        "candidate_id": CANDIDATE,
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code,
        "rulings": list(RULINGS),
        **result,
    }
    (OUT / "results.json").write_text(json.dumps(_clean(payload), indent=1) + "\n")
    rows = trial_rows(_clean(result), code)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    report = OUT / "REPORT.md"
    text = report.read_text()
    head = text[: text.index("## Results")]
    report.write_text(head + report_results(_clean(result)))


def main(argv: Sequence[str]) -> int:
    """Entry point: ``run``."""
    if list(argv) != ["run"]:
        sys.stderr.write("usage: run_b43e.py run\n")
        return 2
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    study = build_study(read_inputs())
    write_outputs(evaluate(study))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
