# ruff: noqa: PLR0915
"""L0 batch 43 screen F: CASHPANEL-WF-1, a walk-forward cash panel model, long-short in buckets.

Binding pre-registration: ``research/signals/L0/batch_2026-12-09_b43_breadth2.md``; the exact rule
is card 6 of ``research/ideas/round42_2026-12-09/SCOUT_BREADTH.md``. Build F (Claude,
``claude-r1-20261209``), written without reading any other b43 folder.

The rule: nominal notes and bonds 1.5-30 years, current on-the-run issues excluded, six maturity
buckets; 15 causal characteristics ranked to [-1, 1] within bucket and date; target = the bond's
10-session return minus its bucket's equal-DV01 basket, bp of yield; ridge plus a depth-3 histogram
gradient-boosted tree, forecasts averaged; refit once a year on earlier dates only (10-session
embargo); each week's last session, long the top 3 and short the bottom 3 forecasts in each bucket
at USD 3k DV01 a leg, held 10 sessions (two overlapping tranches); desk-v1 cash costs per order;
shorts financed at GC minus the SOMA lending fee. Test years 2014-2024; the decision reads
2019-2024 against a 100-run placebo that shuffles the feature vectors across CUSIPs within each
date. Data rulings are the ``RULINGS`` constant (written to REPORT.md by ``rulings`` before any
return is computed). Desk cost parameters are never printed or written. Nothing dated 2025-01-01 or
later is read.

Stages, from the worktree root::

    uv run --locked python research/signals/L0/claude/b43f/run_b43f.py rulings
    uv run --locked python research/signals/L0/claude/b43f/run_b43f.py run
"""

import hashlib
import json
import math
import sys
import tempfile
import time
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge

from ustalpha.cashrv import curve, windows
from ustalpha.cashrv.pnl import OrderCosts
from ustalpha.config import DATA_DIR
from ustalpha.data import basis, cash, funding
from ustalpha.eval import desk_cost

type FloatArray = NDArray[np.float64]
type IntArray = NDArray[np.int64]

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r1-20261209"
CANDIDATE: Final = "CASHPANEL-WF-1/H1/b43f"
COST_ID: Final = "desk-v1"
START: Final = date(2011, 7, 1)
END: Final = date(2024, 12, 31)
SEAL: Final = date(2025, 1, 1)
TRAIN_START: Final = date(2012, 1, 1)
TEST_YEARS: Final = tuple(range(2014, 2025))
DEV_YEARS: Final = tuple(range(2014, 2019))
VAL_YEARS: Final = tuple(range(2019, 2025))
HP_TRAIN_END: Final = 2016  # ridge penalty: fit 2012-2016, inner validation 2017-2018
HP_VAL_END: Final = 2018
HOLD: Final = 10
EMBARGO: Final = 10
LEGS: Final = 3
BUCKET_EDGES: Final = (1.5, 3.0, 5.0, 7.0, 10.0, 20.0, 30.0)
BUCKET_NAMES: Final = ("2-3", "3-5", "5-7", "7-10", "10-20", "20-30")
TENORS: Final = (2, 3, 5, 7, 10, 20, 30)
NOMINAL: Final = ("MARKET BASED NOTE", "MARKET BASED BOND")
DECISION_HOUR, DECISION_MINUTE = 15, 30
GAP_BP: Final = 10.0
MARK_FILL: Final = 3
TAU_CAL_END: Final = date(2013, 12, 31)
TAU_CAL_STEP: Final = 5
ROLL_YEARS: Final = 14 / 365.25
SOFR_START: Final = date(2018, 4, 2)
TN_FIRST: Final = date(2016, 3, 1)
FRONT_ROLL_DAYS: Final = 5
SOMA_LAG_DAYS: Final = 2
MSPD_LAG_DAYS: Final = 10
AUCTION_GAPS: Final = 6
RIDGE_GRID: Final = (0.1, 1.0, 10.0, 100.0, 1_000.0, 10_000.0)
HGB: Final = {"max_depth": 3, "max_iter": 200, "learning_rate": 0.05}
SEED: Final = 20261209
PLACEBO_RUNS: Final = 100
DAYS_PER_YEAR: Final = 252
GATE_SHARPE: Final = 0.7
GATE_T: Final = 2.0
GATE_YEARS: Final = 4
GATE_PCTL: Final = 95.0
OPS1_FROM: Final = date(2024, 5, 1)
FEATURES: Final = (
    "res_z5",
    "res_z20",
    "res_z60",
    "age_years",
    "sessions_to_auction",
    "otr_rank",
    "reopened",
    "index_flag",
    "coupon_minus_yield",
    "deminimis_distance",
    "soma_share",
    "soma_lending_par",
    "stripped_share",
    "basket_ctd",
    "carry_roll_bp",
)

RULINGS: Final = (
    "R1 sample: FedInvest prices 2011-07-01..2024-12-31 (the loader asserts the latest date is "
    "before 2025-01-01). SOMA lending, reference rates and FedInvest are read by year partition "
    "2011-2024 only; the SOMA weekly, MSPD strips and buyback CSVs and the auction and security "
    "tables are filtered to dates before 2025-01-01 right after reading.",
    "R2 prices and clock: features use the 13:00 FedInvest buy/sell mid (published 13:00 New York, "
    "before the 15:30 decision). Entry and exit are marked at the FedInvest end-of-day price of "
    "the session (published the next day; a proxy for a 15:30-16:00 fill, 2.5 hours after the "
    "feature snapshot). Dirty prices, yields and DV01 use T+1 settlement on the bond-market "
    "holiday calendar (ustalpha.cashrv.windows).",
    "R3 universe: MARKET BASED NOTE/BOND, non-callable, finite coupon, remaining 1.5-30 years at "
    "the session, a 13:00 mid and an end-of-day mark that day, 13:00 and end-of-day yields within "
    "10 bp of each other (bad-quote screen of ustalpha.cashrv.pnl), and not the current "
    "on-the-run issue of its original tenor (2, 3, 5, 7, 10, 20, 30 years; on-the-run from the "
    "auction date, cash.on_the_run_panel). Buckets: [1.5, 3), [3, 5), [5, 7), [7, 10), [10, 20), "
    "[20, 30] remaining years (the card's 2-3 bucket starts at the universe floor 1.5).",
    "R4 curve: Nelson-Siegel-Svensson dirty-price fit of each session's universe "
    "(curve.fit_nss) with one tau pair frozen from curve.TAU_GRID by the smallest summed squared "
    "residual (bp) on every 5th session of 2011-07..2013-12, before the first test year. Residual "
    "= fitted minus market price over DV01, bp (positive = cheap).",
    "R5 residual z (3 features): z_w = (residual today - mean of the previous w sessions' "
    "residuals) / standard deviation of the previous 60 sessions' residuals, w = 5, 20, 60 "
    "(minimum 5, 15, 40 observations; standard deviation minimum 40).",
    "R6 age = years since original issue (security master). Sessions to the next auction of the "
    "bond's original tenor = business days to the earliest auction (new or reopening) of that "
    "tenor already announced by the session; if none is announced, the last auction of the "
    "tenor plus the median of its previous 6 gaps (causal projection). Off-the-run rank = number "
    "of newer new issues of the tenor auctioned by the session. Reopened = 1 if any reopening of "
    "the CUSIP was auctioned by the session.",
    "R7 index flag (the card's entry and exit flags as one signed feature): +1 if the bond was "
    "first issued in the current or previous calendar month (it enters the Bloomberg Treasury "
    "index at that month-end or did at the last), -1 if its remaining maturity falls below one "
    "year at the coming month-end; the exit side is structurally 0 in a 1.5-30 year universe. "
    "This keeps the card's count of 15 features.",
    "R8 coupon minus par yield = coupon minus the bond's own 13:00 yield (percent; the par "
    "yield at its maturity plus its residual). Distance to de minimis = 13:00 clean mid "
    "minus (100 - 0.25 x complete years to maturity), price points.",
    "R9 SOMA share = percentOutstanding of the weekly NY Fed SOMA holdings, usable from the "
    "as-of Wednesday + 2 calendar days (H.4.1 is released Thursday 16:30); a CUSIP absent from a "
    "listed week is 0. SOMA lending par = par accepted at the latest SOMA securities-lending "
    "operation published by 15:30 (0 if the CUSIP was not lent). Stripped share = stripped / "
    "outstanding in MSPD table 5 (keyed by the bond CUSIP), usable from the record month-end + "
    "10 calendar days.",
    "R10 basket and CTD flag: 2 if the bond is the cheapest to deliver of a front ZT, ZF, ZN, TN "
    "(contract months from 2016-03) , ZB or UB contract, 1 if only deliverable, 0 otherwise; "
    "baskets and conversion factors from ustalpha.data.basis.deliverable_basket; CTD proxy = "
    "smallest 13:00 clean mid over conversion factor among deliverables priced that session "
    "(on-the-run issues included); front = the first quarterly month whose first day is more "
    "than 5 calendar days after the session. The derived basis panel starts in 2018 and is not "
    "used.",
    "R11 carry plus roll-down over 14 calendar days, bp of yield: carry = (coupon x h - dirty x "
    "GC x h x 365.25/360) / DV01 with GC the latest published rate dated before the session "
    "(EFFR before 2018-04-02, SOFR after), roll-down = 100 x (NSS zero yield at T - "
    "zero yield at T - h).",
    "R12 ranking: every feature is ranked within bucket and date (average ties) and mapped "
    "linearly to [-1, 1]; a missing feature is 0 (the middle rank).",
    "R13 target and P&L: total return from end-of-day t to end-of-day t+10 sessions per 100 par = "
    "dirty change + coupons paid - entry dirty x GC over the financed nights (ACT/360, realised "
    "rates), divided by entry DV01 = bp of yield. Target = that return minus the bucket mean of "
    "the same session (equal DV01 basket). End-of-day marks missing for up to 3 sessions are "
    "carried forward; a position whose path still has a gap is dropped (counted).",
    "R14 models: sklearn Ridge (intercept) and HistGradientBoostingRegressor (max_depth 3, "
    "max_iter 200, learning_rate 0.05, no early stopping, fixed seed), forecasts averaged with "
    "equal weight. The ridge penalty is chosen once from {0.1 ... 1e4} by mean daily Spearman IC "
    "on inner validation 2017-2018 after fitting on 2012-2016 (embargoed); the tree's settings "
    "are the card's. Because the penalty saw 2017-2018, the 2014-2018 test years carry that "
    "small exposure; they are for information only.",
    "R15 walk-forward: for test year Y, training rows are every session from 2012-01-01 whose "
    "10-session target ends on or before the last session of Y-1 (the 10-session embargo); one "
    "fit per year, applied to every entry of Y. Test years 2014-2024; development 2014-2018, "
    "validation (decision) 2019-2024.",
    "R16 trading: entries on each calendar week's last session; per bucket with at least 6 "
    "candidates, long the 3 highest and short the 3 lowest forecasts (ties by CUSIP), each leg "
    "USD 3k DV01 at entry, exit after 10 sessions (two overlapping tranches). Entries whose exit "
    "falls after 2024-12-31 are not taken. P&L is attributed to the entry year.",
    "R17 costs: one desk-v1 order per leg at entry and at exit, at USD 3k DV01, cost bucket "
    "UST{2,3,5,7,10,20,30}YR from the bond's remaining maturity (curve.cash_bucket) on the order "
    "date; 2x cost stress doubles every order. Shorts pay the SOMA lending fee of the latest "
    "operation before entry (bp a year on entry dirty, ACT/360; 0 if not lent), i.e. are "
    "financed at GC minus the fee. Parameters are never printed or written.",
    "R18 statistics: daily book P&L (sum of live positions) over the span of each period's "
    "entries; annualised Sharpe = mean / sd x sqrt(252); NW t from ustalpha.eval.desk_cost.nw_t on "
    "the daily net series; a year is positive if the net P&L of positions entered in it is > 0.",
    "R19 placebo: 100 runs, each permuting the 15-feature vectors across CUSIPs within every "
    "date (training and test rows alike), refitting the 2019-2024 walk-forward with the frozen "
    "settings and trading it identically; the gate is the actual 2019-2024 net Sharpe above the "
    "95th percentile of the placebo net Sharpes.",
    "R20 OPS-1: no statistic is conditioned on a buyback day. Entries on Treasury nominal-coupon "
    "buyback days from 2024-05-01 are skipped (none in 2024 fall on a week's last session; the "
    "count is reported). Positions are held through buyback days like any other day.",
)


class SealError(ValueError):
    """A date at or after the 2025-01-01 seal reached a computation."""


# ------------------------------------------------------------------------------------- loading


def check_seal(days: Iterable[object], what: str = "data") -> date:
    """Return the latest date; raise ``SealError`` if it is 2025-01-01 or later."""
    stamps = pd.DatetimeIndex(pd.to_datetime(pd.Series(list(days)), utc=False))
    if stamps.tz is not None:
        stamps = stamps.tz_convert("UTC").tz_localize(None)
    if stamps.empty:
        msg = f"no {what} dates"
        raise ValueError(msg)
    last = stamps.max().date()
    if last >= SEAL:
        msg = f"{what} dated {last} is at or after the {SEAL} seal"
        raise SealError(msg)
    return last


def _ny_cut(days: pd.Series) -> pd.DatetimeIndex:
    return windows.ny_clock(pd.DatetimeIndex(days).date, DECISION_HOUR, DECISION_MINUTE)


@dataclass(frozen=True, slots=True, kw_only=True)
class Raw:
    """Every input table, sealed and filtered."""

    prices: pd.DataFrame
    sessions: pd.DatetimeIndex
    securities: pd.DataFrame
    auctions: pd.DataFrame
    rates: pd.DataFrame
    lending: pd.DataFrame
    soma: pd.DataFrame
    strips: pd.DataFrame
    buybacks: tuple[date, ...]


def read_prices() -> tuple[pd.DataFrame, pd.DatetimeIndex]:
    """Nominal non-callable FedInvest rows with 13:00 mid and end-of-day prices; all sessions."""
    frame = cash.prices(START, END)
    check_seal(frame["date"], "FedInvest")
    sessions = pd.DatetimeIndex(frame["date"].unique()).sort_values()
    nominal = frame.loc[
        frame["type_raw"].isin(NOMINAL)
        & frame["call_date"].isna()
        & np.isfinite(frame["coupon_pct"])
        & frame["coupon_pct"].ge(0)
    ]
    quoted = (
        (pd.DatetimeIndex(nominal["buy_sell_available_at"]) <= _ny_cut(nominal["date"]))
        & nominal["buy_px"].gt(0).to_numpy()
        & nominal["sell_px"].gt(0).to_numpy()
    )
    mid = np.where(quoted, (nominal["buy_px"] + nominal["sell_px"]) / 2, np.nan)
    eod = nominal["eod_px"].where(nominal["eod_px"].gt(0))
    out = nominal[["date", "cusip", "coupon_pct", "maturity"]].assign(
        mid_px=mid, eod_px=eod.to_numpy()
    )
    if out.duplicated(["date", "cusip"]).any():
        msg = "FedInvest repeats a (date, CUSIP) key"
        raise ValueError(msg)
    return out.reset_index(drop=True), sessions


def _read_years(root: Path, columns: Sequence[str] | None = None) -> pd.DataFrame:
    parts = [root / f"year={year}" / "part.parquet" for year in range(START.year, END.year + 1)]
    return pd.concat(
        [pd.read_parquet(p, columns=columns) for p in parts if p.is_file()], ignore_index=True
    )


def read_rates() -> pd.DataFrame:
    """EFFR before 2018-04-02 and SOFR after, percent, by effective date (naive)."""
    raw = _read_years(funding.RATES_DIR, ["date", "rate_type", "rate_pct"])
    raw = raw.assign(date=pd.DatetimeIndex(raw["date"]).tz_localize(None))
    raw = raw.loc[raw["date"].le(pd.Timestamp(END))]
    check_seal(raw["date"], "rates")
    before = raw["date"].lt(pd.Timestamp(SOFR_START))
    keep = (raw["rate_type"].eq("EFFR") & before) | (raw["rate_type"].eq("SOFR") & ~before)
    out = raw.loc[keep, ["date", "rate_pct"]].sort_values("date")
    if out["date"].duplicated().any():
        msg = "duplicate funding dates"
        raise ValueError(msg)
    return out.reset_index(drop=True)


def read_lending() -> pd.DataFrame:
    """SOMA securities lending rows 2011-2024 (year partitions only) with a usable date."""
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        for year in range(START.year, END.year + 1):
            source = funding.SECLENDING_DIR / "details" / f"year={year}" / "part.parquet"
            if source.is_file():
                target = root / "details" / f"year={year}"
                target.mkdir(parents=True)
                (target / "part.parquet").symlink_to(source.resolve())
        frame = funding.seclending_details(START, END, root=root)
    day = pd.DatetimeIndex(frame["operation_date"]).tz_localize(None).normalize()
    check_seal(day, "SOMA lending")
    late = pd.DatetimeIndex(frame["available_at"]) > _ny_cut(pd.Series(day))
    usable = day + pd.to_timedelta(late.astype(int), unit="D")
    return pd.DataFrame(
        {
            "usable": usable,
            "cusip": frame["cusip"].astype(str).to_numpy(),
            "par_usd": frame["par_accepted_usd"].to_numpy(dtype=float),
            "fee_bp": frame["wavg_fee_bp"].to_numpy(dtype=float),
        }
    )


def read_soma() -> pd.DataFrame:
    """Weekly SOMA notes and bonds share of outstanding, with the usable date."""
    raw = pd.read_csv(DATA_DIR / "supply" / "soma_tsy_weekly.csv", comment="#")
    raw = raw.assign(asOfDate=pd.to_datetime(raw["asOfDate"]))
    raw = raw.loc[raw["asOfDate"].lt(pd.Timestamp(SEAL))]
    check_seal(raw["asOfDate"], "SOMA weekly")
    raw = raw.loc[
        raw["securityType"].eq("NotesBonds")
        & raw["asOfDate"].ge(pd.Timestamp(START) - pd.Timedelta(days=60))
    ]
    return pd.DataFrame(
        {
            "usable": raw["asOfDate"] + pd.Timedelta(days=SOMA_LAG_DAYS),
            "cusip": raw["cusip"].astype(str),
            "share": raw["percentOutstanding"].astype(float),
        }
    ).reset_index(drop=True)


def read_strips() -> pd.DataFrame:
    """MSPD table 5 stripped share by bond CUSIP, with the usable date."""
    raw = pd.read_csv(DATA_DIR / "supply" / "mspd_strips.csv", comment="#", dtype=str)
    record = pd.to_datetime(raw["record_date"])
    raw = raw.loc[record.lt(pd.Timestamp(SEAL))].assign(record=record)
    check_seal(raw["record"], "MSPD strips")
    raw = raw.loc[
        raw["security_class1_desc"].isin(("Treasury Notes", "Treasury Bonds"))
        & raw["record"].ge(pd.Timestamp(START) - pd.Timedelta(days=70))
    ]
    outstanding = pd.to_numeric(raw["outstanding_amt"], errors="coerce")
    stripped = pd.to_numeric(raw["portion_stripped_amt"], errors="coerce")
    return (
        pd.DataFrame(
            {
                "usable": raw["record"] + pd.Timedelta(days=MSPD_LAG_DAYS),
                "cusip": raw["security_class2_desc"].astype(str),
                "share": (stripped / outstanding.where(outstanding.gt(0))).to_numpy(),
            }
        )
        .dropna(subset=["share"])
        .drop_duplicates(["usable", "cusip"], keep="last")
    )


def read_buybacks() -> tuple[date, ...]:
    """Treasury nominal-coupon buyback dates from 2024-05-01 to the seal (OPS-1 footprint)."""
    raw = pd.read_csv(DATA_DIR / "ops" / "tsy_buybacks.csv", comment="#", dtype=str)
    day = pd.to_datetime(raw["operation_date"])
    keep = (
        day.ge(pd.Timestamp(OPS1_FROM))
        & day.lt(pd.Timestamp(SEAL))
        & raw["security_type"].eq("Nominal Coupons")
    )
    return tuple(sorted(set(day.loc[keep].dt.date)))


def read_all() -> Raw:
    """Read and seal every input."""
    prices, sessions = read_prices()
    auctions = cash.auctions()
    auctions = auctions.loc[auctions["auction_date"].lt(pd.Timestamp(SEAL))].reset_index(drop=True)
    check_seal(auctions["auction_date"], "auctions")
    securities = cash.securities()
    securities = securities.loc[
        securities["first_auction_date"].lt(pd.Timestamp(SEAL))
        & securities["security_type"].isin(("note", "bond"))
    ].reset_index(drop=True)
    return Raw(
        prices=prices,
        sessions=sessions,
        securities=securities,
        auctions=auctions,
        rates=read_rates(),
        lending=read_lending(),
        soma=read_soma(),
        strips=read_strips(),
        buybacks=read_buybacks(),
    )


# ------------------------------------------------------------------------------------ helpers


def bucket_of(years: FloatArray) -> IntArray:
    """Card bucket 0..5 for remaining years in [1.5, 30]; -1 outside."""
    y = np.asarray(years, dtype=float)
    idx = np.searchsorted(np.asarray(BUCKET_EDGES), y, side="right") - 1
    idx = np.where(y == BUCKET_EDGES[-1], len(BUCKET_NAMES) - 1, idx)
    ok = (y >= BUCKET_EDGES[0]) & (y <= BUCKET_EDGES[-1])
    return np.where(ok, idx, -1).astype(np.int64)


def rank_unit(values: pd.Series, groups: Sequence[pd.Series]) -> pd.Series:
    """Rank within groups (average ties) mapped to [-1, 1]; missing values and singletons -> 0."""
    grouped = values.groupby(list(groups), sort=False)
    rank = grouped.rank(method="average")
    count = grouped.transform("count")
    out = 2 * (rank - 1) / (count - 1) - 1
    return out.where(count.gt(1)).fillna(0.0)


def asof_lookup(
    usable: pd.Series,
    cusip: pd.Series,
    value: pd.Series,
    days: pd.Series,
    keys: pd.Series,
    *,
    absent: float,
) -> FloatArray:
    """Value of the latest usable snapshot at or before each day; ``absent`` if not listed.

    Snapshots are whole cross-sections: a CUSIP missing from the latest snapshot gets
    ``absent``; a day before the first snapshot gets NaN.
    """
    wide = (
        pd.DataFrame({"usable": usable, "cusip": cusip, "v": value})
        .pivot_table(index="usable", columns="cusip", values="v", aggfunc="sum")
        .sort_index()
    )
    rows = (
        np.searchsorted(wide.index.to_numpy(), pd.DatetimeIndex(days).to_numpy(), side="right") - 1
    )
    cols = wide.columns.get_indexer(pd.Index(keys))
    grid = wide.to_numpy(dtype=float)
    out = np.full(len(rows), np.nan)
    seen = rows >= 0
    listed = seen & (cols >= 0)
    out[seen] = absent
    picked = grid[rows[listed], cols[listed]]
    out[listed] = np.where(np.isfinite(picked), picked, absent)
    return out


def residual_z(wide: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Causal residual z-scores (R5) of a session x CUSIP residual frame."""
    past = wide.shift(1)
    sd = past.rolling(60, min_periods=40).std(ddof=1)
    sd = sd.where(sd.gt(0))
    return {
        f"res_z{w}": (wide - past.rolling(w, min_periods=m).mean()) / sd
        for w, m in ((5, 5), (20, 15), (60, 40))
    }


def gc_index(rates: pd.DataFrame, first: pd.Timestamp, last: pd.Timestamp) -> pd.Series:
    """Cumulative ACT/360 GC fraction G(d) = sum of daily rates for nights before d."""
    grid = pd.date_range(first, last, freq="D")
    rate = rates.set_index("date")["rate_pct"].reindex(grid, method="ffill") / 36_000
    return pd.Series(np.r_[0.0, np.cumsum(rate.to_numpy())[:-1]], index=grid)


def nss_zero(fit: curve.NSS, years: FloatArray) -> FloatArray:
    """Continuously compounded NSS zero yield in percent."""
    t = np.maximum(np.asarray(years, dtype=float), 1e-6)
    a, b = t / fit.tau1, t / fit.tau2
    slope = -np.expm1(-a) / a
    load = np.stack(
        [np.ones_like(a), slope, slope - np.exp(-a), -np.expm1(-b) / b - np.exp(-b)], -1
    )
    return np.asarray(load @ fit.beta_pct, dtype=np.float64)


def next_auction_days(
    days: pd.DatetimeIndex, auction_dates: pd.Series, announced: pd.Series
) -> FloatArray:
    """Business days to the next auction known at each day (R6): announced, else projected."""
    auc = pd.DatetimeIndex(auction_dates).to_numpy(dtype="datetime64[D]")
    ann = pd.DatetimeIndex(announced).to_numpy(dtype="datetime64[D]")
    order = np.argsort(auc, kind="stable")
    auc, ann = auc[order], ann[order]
    out = np.full(len(days), np.nan)
    for i, day in enumerate(days.to_numpy(dtype="datetime64[D]")):
        known = (auc > day) & (ann <= day)
        if known.any():
            target = auc[known].min()
        else:
            past = np.unique(auc[auc <= day])
            if len(past) < 2:
                continue
            gaps = np.diff(past)[-AUCTION_GAPS:].astype(float)
            target = past[-1] + np.timedelta64(round(float(np.median(gaps))), "D")
            if target <= day:
                target = day + np.timedelta64(1, "D")
        out[i] = float(np.busday_count(day, target))
    return out


def front_month(day: date) -> date:
    """First quarterly contract month whose first day is more than 5 days after ``day``."""
    probe = day + timedelta(days=FRONT_ROLL_DAYS + 1)
    month = probe.month + (-probe.month) % 3
    year = probe.year
    first = date(year, month, 1)
    if first < probe:
        month += 3
        if month > 12:
            month, year = month - 12, year + 1
        first = date(year, month, 1)
    return first


def train_rows(
    pos: IntArray, year_last_pos: Mapping[int, int], test_year: int, first: int
) -> NDArray[np.bool_]:
    """Rows whose 10-session target ends by the last session of ``test_year - 1`` (R15)."""
    cutoff = year_last_pos[test_year - 1]
    return (pos >= first) & (pos + HOLD <= cutoff)


def shuffle_within(dates: IntArray, rng: np.random.Generator) -> IntArray:
    """Permutation that moves rows only within their date block (rows sorted by date)."""
    if np.any(np.diff(dates) < 0):
        msg = "rows must be sorted by date"
        raise ValueError(msg)
    return np.lexsort((rng.random(len(dates)), dates)).astype(np.int64)


# ---------------------------------------------------------------------------------- the panel


@dataclass(frozen=True, slots=True, kw_only=True)
class Panel:
    """Eligible rows with ranked features and targets; wide end-of-day marks for P&L."""

    rows: pd.DataFrame
    sessions: pd.DatetimeIndex
    settle: NDArray[np.datetime64]
    cusips: pd.Index
    dirty: FloatArray
    dv01: FloatArray
    left: FloatArray
    years: FloatArray
    coupon: FloatArray
    gc: FloatArray
    taus: tuple[float, float]
    counts: dict[str, int]


def _settle(sessions: pd.DatetimeIndex) -> NDArray[np.datetime64]:
    holidays = windows._bond_holidays(START, END + timedelta(days=10))
    return np.busday_offset(
        sessions.to_numpy(dtype="datetime64[D]"),
        1,
        roll="backward",
        holidays=np.asarray(sorted(holidays), dtype="datetime64[D]"),
    )


def _cross(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.assign(
        root=np.asarray(curve.HEDGE_ROOTS)[
            np.searchsorted(curve.HEDGE_CUTS, frame["maturity_years"], side="right")
        ]
    )


def calibrate_taus(elig: pd.DataFrame) -> tuple[float, float]:
    """R4: the tau pair with the smallest summed squared residual on early sessions."""
    days = sorted(elig.loc[elig["date"].le(pd.Timestamp(TAU_CAL_END)), "date"].unique())
    days = days[::TAU_CAL_STEP]
    loss = np.zeros(len(curve.TAU_GRID))
    groups = {d: _cross(g) for d, g in elig.loc[elig["date"].isin(days)].groupby("date")}
    for k, taus in enumerate(curve.TAU_GRID):
        total = 0.0
        for cross in groups.values():
            try:
                _, err = curve.fit_nss(cross, fixed_taus=taus)
            except ValueError:
                total = math.inf
                break
            total += float(np.nansum(err**2))
        loss[k] = total
    return curve.TAU_GRID[int(np.argmin(loss))]


def build_panel(raw: Raw, log: list[str]) -> Panel:
    """Universe, marks, the 15 ranked features and the target (no P&L, no model)."""
    sessions = raw.sessions
    nsess = len(sessions)
    settle = _settle(sessions)
    pos_of = pd.Series(np.arange(nsess), index=sessions)
    px = raw.prices.assign(pos=pos_of.reindex(raw.prices["date"]).to_numpy())
    stl = pd.Series(settle[px["pos"].to_numpy()].astype("datetime64[ns]"), index=px.index)
    years = curve.remaining_years(px["maturity"], px["date"])
    px = px.assign(settle=stl, maturity_years=years)
    px = px.loc[px["maturity"].gt(px["settle"])]
    risk_cols = ["yield_pct", "dirty_px", "dv01_usd_per_100", "mod_duration", "coupons_left"]
    has_mid = np.isfinite(px["mid_px"])
    has_eod = np.isfinite(px["eod_px"])
    mid = curve.cash_risk(
        px.loc[has_mid, "mid_px"],
        px.loc[has_mid, "coupon_pct"],
        px.loc[has_mid, "maturity"],
        px.loc[has_mid, "settle"],
    )
    eod = curve.cash_risk(
        px.loc[has_eod, "eod_px"],
        px.loc[has_eod, "coupon_pct"],
        px.loc[has_eod, "maturity"],
        px.loc[has_eod, "settle"],
    )
    px = px.join(mid[risk_cols]).join(eod[risk_cols].add_prefix("eod_"))

    # wide end-of-day marks for targets and P&L (R13)
    cusips = pd.Index(sorted(px["cusip"].unique()))
    col = cusips.get_indexer(px["cusip"])
    row = px["pos"].to_numpy()

    def wide(values: pd.Series) -> FloatArray:
        grid = np.full((nsess, len(cusips)), np.nan)
        grid[row, col] = values.to_numpy(dtype=float)
        return np.asarray(pd.DataFrame(grid).ffill(limit=MARK_FILL).to_numpy(), dtype=np.float64)

    dirty = wide(px["eod_dirty_px"])
    dv01 = wide(px["eod_dv01_usd_per_100"])
    left = wide(px["eod_coupons_left"])
    yrs_grid = wide(px["maturity_years"])
    cpn = px.groupby("cusip")["coupon_pct"].first().reindex(cusips).to_numpy(dtype=float)
    gindex = gc_index(
        raw.rates,
        sessions[0] - pd.Timedelta(days=5),
        pd.Timestamp(settle[-1]) + pd.Timedelta(days=1),
    )
    gc = gindex.reindex(pd.DatetimeIndex(settle.astype("datetime64[ns]"))).to_numpy(dtype=float)

    # universe (R3)
    otr = pd.concat(
        [
            cash.on_the_run_panel(sessions, float(t), auction_table=raw.auctions).dropna()
            for t in TENORS
        ]
    )
    otr_keys = pd.MultiIndex.from_frame(otr[["date", "cusip"]].astype({"date": "datetime64[ns]"}))
    gap = 100 * (px["yield_pct"] - px["eod_yield_pct"]).abs()
    elig_mask = (
        np.isfinite(px["yield_pct"])
        & np.isfinite(px["eod_yield_pct"])
        & gap.le(GAP_BP + 1e-9)
        & px["maturity_years"].between(BUCKET_EDGES[0], BUCKET_EDGES[-1])
        & ~pd.MultiIndex.from_frame(px[["date", "cusip"]]).isin(otr_keys)
    )
    elig = px.loc[elig_mask].copy()
    elig = elig.assign(bucket=bucket_of(elig["maturity_years"].to_numpy()))
    log.append(f"eligible rows {len(elig)}; sessions {nsess}")

    # curve and residuals (R4)
    taus = calibrate_taus(elig)
    log.append(f"frozen taus {taus}")
    residual = np.full(len(elig), np.nan)
    zero_t = np.full(len(elig), np.nan)
    zero_th = np.full(len(elig), np.nan)
    elig = elig.reset_index(drop=True)
    failed = 0
    for idx in elig.groupby("date").indices.values():
        cross = _cross(elig.iloc[idx])
        try:
            fit, err = curve.fit_nss(cross, fixed_taus=taus)
        except ValueError:
            failed += 1
            continue
        residual[idx] = err
        t = cross["maturity_years"].to_numpy(dtype=float)
        zero_t[idx] = nss_zero(fit, t)
        zero_th[idx] = nss_zero(fit, t - ROLL_YEARS)
    log.append(f"failed curve fits {failed}")
    elig = elig.assign(residual_bp=residual)
    res_wide = elig.pivot_table(index="pos", columns="cusip", values="residual_bp").reindex(
        range(nsess)
    )
    zs = residual_z(res_wide)
    rpos = elig["pos"].to_numpy()
    rcol = res_wide.columns.get_indexer(elig["cusip"])
    feats: dict[str, FloatArray] = {
        name: frame.to_numpy(dtype=float)[rpos, rcol] for name, frame in zs.items()
    }

    # security-clock features (R6, R7)
    sec = raw.securities.drop_duplicates("cusip").set_index("cusip")
    issue = pd.DatetimeIndex(sec["issue_date"].reindex(elig["cusip"]).to_numpy())
    tenor = sec["term_years"].round().reindex(elig["cusip"]).to_numpy(dtype=float)
    day = pd.DatetimeIndex(elig["date"])
    feats["age_years"] = ((day - issue).days / 365.25).to_numpy(dtype=float)
    auc = raw.auctions.loc[raw.auctions["security_type"].isin(("note", "bond"))].copy()
    auc = auc.assign(tenor=sec["term_years"].round().reindex(auc["cusip"]).to_numpy())
    to_auction = np.full(len(elig), np.nan)
    otr_rank = np.full(len(elig), np.nan)
    for t in TENORS:
        a = auc.loc[auc["tenor"].eq(t)]
        if a.empty:
            continue
        per_day = pd.Series(
            next_auction_days(sessions, a["auction_date"], a["announcement_date"]), index=sessions
        )
        hit = tenor == t
        to_auction[hit] = per_day.reindex(day[hit]).to_numpy()
        new = a.loc[~a["reopening"]].sort_values("auction_date").drop_duplicates("cusip")
        new_dates = new["auction_date"].to_numpy(dtype="datetime64[ns]")
        first = (
            new.set_index("cusip")["auction_date"]
            .reindex(elig.loc[hit, "cusip"])
            .to_numpy(dtype="datetime64[ns]")
        )
        now = day[hit].to_numpy(dtype="datetime64[ns]")
        ranks = np.searchsorted(new_dates, now, side="right") - np.searchsorted(
            new_dates, first, side="right"
        )
        otr_rank[hit] = np.where(pd.isna(first), np.nan, ranks)
    feats["sessions_to_auction"] = to_auction
    feats["otr_rank"] = otr_rank
    reopen_first = auc.loc[auc["reopening"]].groupby("cusip")["auction_date"].min()
    first_reopen = pd.DatetimeIndex(reopen_first.reindex(elig["cusip"]).to_numpy())
    feats["reopened"] = np.where(first_reopen.notna() & (first_reopen <= day), 1.0, 0.0)
    months = (day.year * 12 + day.month).to_numpy() - (issue.year * 12 + issue.month).to_numpy()
    month_end = day + pd.offsets.MonthEnd(0)
    exit_side = curve.remaining_years(elig["maturity"], month_end) < 1.0
    feats["index_flag"] = np.where(np.isin(months, (0, 1)), 1.0, 0.0) - exit_side.astype(float)

    # price features (R8)
    feats["coupon_minus_yield"] = (elig["coupon_pct"] - elig["yield_pct"]).to_numpy(dtype=float)
    clean_mid = elig["mid_px"].to_numpy(dtype=float)
    feats["deminimis_distance"] = clean_mid - (
        100 - 0.25 * np.floor(elig["maturity_years"].to_numpy())
    )

    # supply features (R9)
    feats["soma_share"] = asof_lookup(
        raw.soma["usable"],
        raw.soma["cusip"],
        raw.soma["share"],
        elig["date"],
        elig["cusip"],
        absent=0.0,
    )
    feats["soma_lending_par"] = asof_lookup(
        raw.lending["usable"],
        raw.lending["cusip"],
        raw.lending["par_usd"],
        elig["date"],
        elig["cusip"],
        absent=0.0,
    )
    feats["stripped_share"] = asof_lookup(
        raw.strips["usable"],
        raw.strips["cusip"],
        raw.strips["share"],
        elig["date"],
        elig["cusip"],
        absent=np.nan,
    )
    fee = asof_lookup(
        raw.lending["usable"],
        raw.lending["cusip"],
        raw.lending["fee_bp"].fillna(0.0),
        elig["date"],
        elig["cusip"],
        absent=0.0,
    )

    # basket and CTD (R10)
    feats["basket_ctd"] = basket_ctd(px, elig, raw, sessions)

    # carry and roll-down (R11)
    rate = raw.rates.set_index("date")["rate_pct"]
    known = rate.reindex(
        pd.date_range(rate.index.min(), sessions[-1], freq="D"), method="ffill"
    ).shift(1)
    gc_known = known.reindex(day).to_numpy(dtype=float)
    dirty_mid = elig["dirty_px"].to_numpy(dtype=float)
    carry = (
        elig["coupon_pct"].to_numpy() * ROLL_YEARS
        - dirty_mid * gc_known / 100 * ROLL_YEARS * 365.25 / 360
    ) / elig["dv01_usd_per_100"].to_numpy(dtype=float)
    feats["carry_roll_bp"] = carry + 100 * (zero_t - zero_th)

    # ranks (R12)
    keys = [elig["date"], elig["bucket"]]
    ranked = {name: rank_unit(pd.Series(feats[name], index=elig.index), keys) for name in FEATURES}

    # target (R13)
    j = cusips.get_indexer(elig["cusip"])
    p = elig["pos"].to_numpy()
    x = p + HOLD
    ok = x < nsess
    xs = np.where(ok, x, 0)
    c = cpn[j]
    d0, d1 = dirty[p, j], dirty[xs, j]
    pnl = d1 - d0 + c / 2 * (left[p, j] - left[xs, j]) - d0 * (gc[xs] - gc[p])
    ret = np.where(ok, pnl / dv01[p, j], np.nan)
    rows = elig[["date", "pos", "cusip", "bucket", "maturity_years"]].assign(
        ret_bp=ret, fee_bp=fee, **{name: ranked[name].to_numpy() for name in FEATURES}
    )
    rows = rows.assign(
        target_bp=rows["ret_bp"] - rows.groupby(["date", "bucket"])["ret_bp"].transform("mean")
    ).sort_values(["pos", "cusip"], ignore_index=True)
    counts = {
        "sessions": int(nsess),
        "eligible_rows": len(rows),
        "rows_with_target": int(np.isfinite(rows["target_bp"]).sum()),
        "curve_fit_failures": failed,
    }
    return Panel(
        rows=rows,
        sessions=sessions,
        settle=settle,
        cusips=cusips,
        dirty=dirty,
        dv01=dv01,
        left=left,
        years=yrs_grid,
        coupon=cpn,
        gc=gc,
        taus=(float(taus[0]), float(taus[1])),
        counts=counts,
    )


def basket_ctd(
    px: pd.DataFrame, elig: pd.DataFrame, raw: Raw, sessions: pd.DatetimeIndex
) -> FloatArray:
    """R10 flag per eligible row: 2 CTD of a front contract, 1 deliverable, 0 otherwise."""
    priced = px.loc[np.isfinite(px["mid_px"]), ["date", "cusip", "mid_px"]]
    fronts = pd.Series([front_month(d.date()) for d in sessions], index=sessions)
    flag = pd.Series(0.0, index=pd.MultiIndex.from_frame(elig[["date", "cusip"]]))
    sec = raw.securities.drop_duplicates("cusip").reset_index(drop=True)
    for root in ("ZT", "ZF", "ZN", "TN", "ZB", "UB"):
        for month in sorted(set(fronts)):
            if root == "TN" and month < TN_FIRST:
                continue
            days = fronts.index[fronts.eq(month)]
            basket = basis.deliverable_basket(root, month, sec, raw.auctions)
            if basket.empty:
                continue
            b = priced.loc[priced["date"].isin(days)].merge(
                basket[["cusip", "eligible_from", "conversion_factor"]], on="cusip"
            )
            b = b.loc[b["eligible_from"].le(b["date"])]
            if b.empty:
                continue
            b = b.assign(ratio=b["mid_px"] / b["conversion_factor"])
            ctd = b.loc[b.groupby("date")["ratio"].idxmin()]
            deliverable = pd.MultiIndex.from_frame(b[["date", "cusip"]])
            cheapest = pd.MultiIndex.from_frame(ctd[["date", "cusip"]])
            hit = flag.index.isin(deliverable)
            flag[hit] = np.maximum(flag[hit], 1.0)
            hit = flag.index.isin(cheapest)
            flag[hit] = 2.0
    return flag.to_numpy(dtype=float)


# ------------------------------------------------------------------------------ model & book


def fit_predict(
    x_train: FloatArray, y_train: FloatArray, x_test: FloatArray, alpha: float
) -> FloatArray:
    """Equal-weight average of ridge and the card's gradient-boosted tree."""
    ridge = Ridge(alpha=alpha).fit(x_train, y_train)
    tree = HistGradientBoostingRegressor(**HGB, early_stopping=False, random_state=SEED).fit(
        x_train, y_train
    )
    return np.asarray((ridge.predict(x_test) + tree.predict(x_test)) / 2, dtype=np.float64)


def daily_ic(pred: FloatArray, target: FloatArray, dates: IntArray) -> float:
    """Mean daily Spearman correlation of forecast and target."""
    frame = pd.DataFrame({"d": dates, "p": pred, "y": target})
    ranks = frame.groupby("d")[["p", "y"]].rank()
    ranks["d"] = frame["d"]
    ic = ranks.groupby("d").apply(lambda g: g["p"].corr(g["y"]), include_groups=False)
    return float(ic.mean())


def choose_alpha(
    panel: Panel, year_last: Mapping[int, int], first: int
) -> tuple[float, dict[str, float]]:
    """R14: one ridge penalty from inner validation 2017-2018 (fit 2012-2016, embargoed)."""
    rows = panel.rows
    pos = rows["pos"].to_numpy()
    y = rows["target_bp"].to_numpy()
    x = rows[list(FEATURES)].to_numpy(dtype=float)
    fin = np.isfinite(y)
    train = fin & train_rows(pos, year_last, HP_TRAIN_END + 1, first)
    val = fin & (pos > year_last[HP_TRAIN_END]) & (pos + HOLD <= year_last[HP_VAL_END])
    scores = {}
    for alpha in RIDGE_GRID:
        model = Ridge(alpha=alpha).fit(x[train], y[train])
        scores[str(alpha)] = daily_ic(model.predict(x[val]), y[val], pos[val])
    best = max(RIDGE_GRID, key=lambda a: scores[str(a)])
    return best, scores


@dataclass(frozen=True, slots=True, kw_only=True)
class Book:
    """Positions and daily P&L by entry year (bp per USD 3k DV01 leg)."""

    positions: pd.DataFrame
    gross: dict[int, FloatArray]
    cost: dict[int, FloatArray]
    dropped: int


def entry_positions(sessions: pd.DatetimeIndex, skip: Iterable[date]) -> IntArray:
    """Last session of each calendar week whose exit is inside the data (R16), minus skips."""
    frame = pd.DataFrame({"d": sessions, "pos": np.arange(len(sessions))})
    iso = frame["d"].dt.isocalendar()
    last = frame.groupby([iso["year"], iso["week"]])["pos"].max().to_numpy()
    last = last[last + HOLD < len(sessions)]
    blocked = {pd.Timestamp(d) for d in skip}
    return np.asarray(sorted(p for p in last if sessions[p] not in blocked), dtype=np.int64)


def select_legs(rows: pd.DataFrame, forecast: FloatArray) -> pd.DataFrame:
    """Top and bottom 3 forecasts per (date, bucket) with at least 6 candidates (R16)."""
    frame = rows[["pos", "date", "cusip", "bucket", "fee_bp"]].assign(f=forecast)
    frame = frame.loc[np.isfinite(frame["f"])].sort_values(
        ["pos", "bucket", "f", "cusip"], ascending=[True, True, False, True]
    )
    g = frame.groupby(["pos", "bucket"], sort=False)
    n = g["f"].transform("size")
    k = g.cumcount()
    frame = frame.assign(n=n, k=k).loc[n.ge(2 * LEGS)]
    longs = frame.loc[frame["k"].lt(LEGS)].assign(side=1.0)
    shorts = frame.loc[frame["k"].ge(frame["n"] - LEGS)].assign(side=-1.0)
    return pd.concat([longs, shorts], ignore_index=True)


def run_book(
    panel: Panel, legs: pd.DataFrame, costs: Mapping[int, float], *, years: Iterable[int]
) -> Book:
    """Daily marked P&L of every leg (R13, R17), by entry year."""
    nsess = len(panel.sessions)
    j = panel.cusips.get_indexer(legs["cusip"])
    p = legs["pos"].to_numpy(dtype=np.int64)
    steps = p[:, None] + np.arange(HOLD + 1)[None, :]
    dirty = panel.dirty[steps, j[:, None]]
    left = panel.left[steps, j[:, None]]
    dv0 = panel.dv01[p, j]
    gc = panel.gc[steps]
    c = panel.coupon[j][:, None]
    value = dirty + c / 2 * (left[:, :1] - left) - dirty[:, :1] * (gc - gc[:, :1])
    side = legs["side"].to_numpy()[:, None]
    move = side * np.diff(value, axis=1) / dv0[:, None]
    nights = np.diff(panel.settle[steps].astype("datetime64[D]").astype(np.int64), axis=1).astype(
        float
    )
    fee = np.where(side < 0, legs["fee_bp"].to_numpy()[:, None], 0.0)
    fee_bp = fee / 1e4 * dirty[:, :1] * nights / 360 / dv0[:, None]
    daily = move - fee_bp
    ok = np.isfinite(daily).all(axis=1) & np.isfinite(dv0) & (dv0 > 0)
    yrs = panel.years[steps[:, [0, -1]], j[:, None]]
    desk = curve.cash_bucket(np.where(np.isfinite(yrs), yrs, 2.0))
    order = np.vectorize(costs.__getitem__)(desk)
    entry_year = panel.sessions[p].year.to_numpy()
    gross = {y: np.zeros(nsess) for y in years}
    cost = {y: np.zeros(nsess) for y in years}
    for y, g in gross.items():
        sel = ok & (entry_year == y)
        np.add.at(g, steps[sel][:, 1:].ravel(), daily[sel].ravel())
        np.add.at(cost[y], steps[sel][:, 0], order[sel][:, 0])
        np.add.at(cost[y], steps[sel][:, -1], order[sel][:, 1])
    positions = legs.assign(
        entry_year=entry_year,
        gross_bp=np.where(ok, daily.sum(axis=1), np.nan),
        cost_bp=order.sum(axis=1),
        ok=ok,
    )
    return Book(
        positions=positions.loc[ok].reset_index(drop=True),
        gross=gross,
        cost=cost,
        dropped=int((~ok).sum()),
    )


def sharpe(x: FloatArray) -> float:
    """Annualised Sharpe of a daily series."""
    v = np.asarray(x, dtype=float)
    sd = float(v.std(ddof=1)) if len(v) > 1 else math.nan
    return float(v.mean() / sd * math.sqrt(DAYS_PER_YEAR)) if sd > 0 else math.nan


def period_stats(book: Book, years: Sequence[int], *, cost_mult: float = 1.0) -> dict[str, float]:
    """Daily book statistics of the positions entered in ``years`` (R18)."""
    gross = sum((book.gross[y] for y in years), start=np.zeros_like(book.gross[years[0]]))
    cost = sum((book.cost[y] for y in years), start=np.zeros_like(gross))
    live = np.flatnonzero((gross != 0) | (cost != 0))
    if live.size == 0:
        return {"n_days": 0}
    span = slice(int(live.min()), int(live.max()) + 1)
    g, net = gross[span], gross[span] - cost_mult * cost[span]
    usd = 1000 * desk_cost.DECISION_K
    pos = book.positions.loc[book.positions["entry_year"].isin(years)]
    tranche = pos.assign(net=pos["gross_bp"] - cost_mult * pos["cost_bp"]).groupby(
        ["pos", "bucket"]
    )
    pair_gross = tranche["gross_bp"].sum() / LEGS
    pair_net = tranche["net"].sum() / LEGS
    return {
        "n_days": len(g),
        "n_legs": len(pos),
        "n_bucket_tranches": len(pair_gross),
        "sharpe_gross": sharpe(g),
        "sharpe_net": sharpe(net),
        "nw_t_net": desk_cost.nw_t(net),
        "nw_t_gross": desk_cost.nw_t(g),
        "net_usd_per_year": float(net.mean() * DAYS_PER_YEAR * usd),
        "gross_usd_per_year": float(g.mean() * DAYS_PER_YEAR * usd),
        "gross_bp_per_pair": float(pair_gross.mean()),
        "net_bp_per_pair": float(pair_net.mean()),
        "pair_hit_rate_net": float((pair_net > 0).mean()),
    }


def year_table(
    book: Book, years: Sequence[int], cost_mult: float = 1.0
) -> dict[str, dict[str, float]]:
    """Per entry-year statistics."""
    out = {}
    usd = 1000 * desk_cost.DECISION_K
    for y in years:
        s = period_stats(book, [y], cost_mult=cost_mult)
        net = book.gross[y] - cost_mult * book.cost[y]
        s["net_usd_total"] = float(net.sum() * usd)
        out[str(y)] = s
    return out


def walk_forward(
    panel: Panel,
    *,
    x: FloatArray,
    alpha: float,
    years: Sequence[int],
    year_last: Mapping[int, int],
    first: int,
    entries: IntArray,
) -> FloatArray:
    """Forecasts on entry rows of each test year from a fit on earlier dates only (R15)."""
    rows = panel.rows
    pos = rows["pos"].to_numpy()
    y = rows["target_bp"].to_numpy()
    fin = np.isfinite(y)
    year = panel.sessions[pos].year.to_numpy()
    on_entry = np.isin(pos, entries)
    forecast = np.full(len(rows), np.nan)
    for test_year in years:
        train = fin & train_rows(pos, year_last, test_year, first)
        test = on_entry & (year == test_year)
        if np.any(pos[train] + HOLD > year_last[test_year - 1]):
            msg = "training target crosses into the test year"
            raise AssertionError(msg)
        forecast[test] = fit_predict(x[train], y[train], x[test], alpha)
    return forecast


# ------------------------------------------------------------------------------------- output


def code_hash() -> str:
    """sha256 of this script."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def _clean(v: object) -> object:
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    if isinstance(v, (float, np.floating)):
        return float(v) if math.isfinite(float(v)) else None
    if isinstance(v, np.integer):
        return int(v)
    return v


TRIAL_METRICS: Final = (
    ("sharpe_net", "ratio"),
    ("sharpe_gross", "ratio"),
    ("nw_t_net", "t"),
    ("nw_t_gross", "t"),
    ("net_usd_per_year", "usd"),
    ("gross_bp_per_pair", "bp"),
    ("net_bp_per_pair", "bp"),
    ("n_legs", "count"),
)


def trial_rows(result: Mapping[str, object]) -> list[dict[str, object]]:
    """trials.jsonl rows; non-finite values skipped."""
    code = code_hash()
    note = "L0 batch 43 screen F (Claude); walk-forward; rulings in claude/b43f/REPORT.md"
    out: list[dict[str, object]] = []

    def add(sample: str, metric: str, value: float | None, unit: str, n: int) -> None:
        if value is None or not math.isfinite(float(value)):
            return
        out.append({"candidate_id": CANDIDATE, "run_id": RUN_ID, "sample": sample, "metric": metric,
                    "value": float(value), "unit": unit, "n_obs": int(n), "cost_id": COST_ID,
                    "code": code, "status": "ok", "note": note})  # fmt: skip

    periods = result["periods"]
    assert isinstance(periods, dict)
    for sample in ("development", "validation"):
        stats = periods[sample]["base"]
        stress = periods[sample]["cost_2x"]
        n = int(stats.get("n_days", 0))
        for metric, unit in TRIAL_METRICS:
            add(sample, metric, stats.get(metric), unit, n)
        add(sample, "sharpe_net_2x_cost", stress.get("sharpe_net"), "ratio", n)
        add(sample, "nw_t_net_2x_cost", stress.get("nw_t_net"), "t", n)
        add(sample, "years_positive", periods[sample]["years_positive"], "count", n)
        for y, s in periods[sample]["years"].items():
            add(sample, f"sharpe_net_{y}", s.get("sharpe_net"), "ratio", int(s.get("n_days", 0)))
            add(sample, f"net_usd_{y}", s.get("net_usd_total"), "usd", int(s.get("n_days", 0)))
    placebo = result["placebo"]
    assert isinstance(placebo, dict)
    n_val = int(periods["validation"]["base"].get("n_days", 0))
    add("validation", "placebo_p95_sharpe_net", placebo["p95"], "ratio", int(placebo["runs"]))
    add("validation", "placebo_percentile", placebo["percentile"], "ratio", int(placebo["runs"]))
    add("validation", "screen_pass", 1.0 if result["decision"]["pass"] else 0.0, "pass", n_val)
    return out


def write_rulings() -> None:
    """Write the rulings section of REPORT.md (before any return is computed)."""
    lines = [
        "# L0 batch 43 screen F: CASHPANEL-WF-1 (Claude, build F)",
        "",
        "Pre-registration: `research/signals/L0/batch_2026-12-09_b43_breadth2.md`; exact rule:",
        "card 6 of `research/ideas/round42_2026-12-09/SCOUT_BREADTH.md`. Candidate",
        "`CASHPANEL-WF-1/H1/b43f`,",
        "run `claude-r1-20261209`. Code: `run_b43f.py`; tests: `test_run_b43f.py`.",
        "",
        "## Data rulings (written before any return was computed)",
        "",
        *[f"- {r}" for r in RULINGS],
        "",
    ]
    (OUT / "REPORT.md").write_text("\n".join(lines))


def main(stage: str) -> None:
    """Run a stage."""
    if stage == "rulings":
        write_rulings()
        return
    if stage != "run":
        msg = f"unknown stage {stage!r}"
        raise SystemExit(msg)
    t0 = time.time()
    log: list[str] = []
    raw = read_all()
    max_date = check_seal(raw.sessions, "sessions")
    panel = build_panel(raw, log)
    print(f"panel built {time.time() - t0:.0f}s; {log}", flush=True)
    sessions = panel.sessions
    pos_year = sessions.year.to_numpy()
    year_last = {int(y): int(np.flatnonzero(pos_year == y).max()) for y in np.unique(pos_year)}
    first = int(np.searchsorted(sessions, pd.Timestamp(TRAIN_START)))
    entries = entry_positions(sessions, raw.buybacks)
    skipped = sum(
        1 for p in entry_positions(sessions, ()) if sessions[p].date() in set(raw.buybacks)
    )
    alpha, ic_grid = choose_alpha(panel, year_last, first)
    print(f"alpha {alpha}", flush=True)
    order_costs = OrderCosts(models=desk_cost.load())
    costs = {b: order_costs.per_order_bp(f"UST{b}YR", 1.0) for b in curve.CASH_BUCKETS}
    x = panel.rows[list(FEATURES)].to_numpy(dtype=float)
    entry_rows = panel.rows.loc[np.isin(panel.rows["pos"], entries)]
    forecast = walk_forward(
        panel, x=x, alpha=alpha, years=TEST_YEARS, year_last=year_last, first=first, entries=entries
    )
    legs = select_legs(panel.rows, forecast)
    book = run_book(panel, legs, costs, years=TEST_YEARS)
    print(f"book done {time.time() - t0:.0f}s", flush=True)
    periods: dict[str, dict[str, object]] = {}
    for name, years in (("development", DEV_YEARS), ("validation", VAL_YEARS)):
        table = year_table(book, years)
        periods[name] = {
            "years_tested": [str(y) for y in years],
            "base": period_stats(book, years),
            "cost_2x": period_stats(book, years, cost_mult=2.0),
            "years": table,
            "years_2x": year_table(book, years, cost_mult=2.0),
            "years_positive": sum(1 for s in table.values() if s["net_usd_total"] > 0),
        }
    actual = float(periods["validation"]["base"]["sharpe_net"])  # type: ignore[index]
    rng = np.random.default_rng(SEED)
    dates = panel.rows["pos"].to_numpy()
    placebo: list[float] = []
    for run in range(PLACEBO_RUNS):
        xs = x[shuffle_within(dates, rng)]
        f = walk_forward(
            panel,
            x=xs,
            alpha=alpha,
            years=VAL_YEARS,
            year_last=year_last,
            first=first,
            entries=entries,
        )
        b = run_book(panel, select_legs(panel.rows, f), costs, years=VAL_YEARS)
        placebo.append(float(period_stats(b, VAL_YEARS)["sharpe_net"]))
        if run % 10 == 9:
            print(f"placebo {run + 1} {time.time() - t0:.0f}s", flush=True)
    arr = np.asarray(placebo)
    p95 = float(np.percentile(arr, GATE_PCTL))
    val = periods["validation"]
    base = val["base"]
    assert isinstance(base, dict)
    gates = {
        "sharpe_net_ge_0.7": bool(base["sharpe_net"] >= GATE_SHARPE),
        "nw_t_net_ge_2": bool(base["nw_t_net"] >= GATE_T),
        "years_positive_ge_4": bool(int(val["years_positive"]) >= GATE_YEARS),  # type: ignore[call-overload]
        "above_placebo_p95": bool(actual > p95),
    }
    result = {
        "candidate_id": CANDIDATE,
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code_hash(),
        "max_date_loaded": max_date.isoformat(),
        "seal": SEAL.isoformat(),
        "frozen_taus": list(panel.taus),
        "ridge_alpha": alpha,
        "ridge_inner_validation_ic": ic_grid,
        "counts": {
            **panel.counts,
            "entry_sessions": len(entries),
            "entry_rows": len(entry_rows),
            "legs_selected": len(legs),
            "legs_dropped_mark_gap": book.dropped,
            "ops1_buyback_entries_skipped": skipped,
            "ops1_buyback_days": len(raw.buybacks),
        },
        "periods": periods,
        "placebo": {
            "runs": PLACEBO_RUNS,
            "p50": float(np.percentile(arr, 50)),
            "p95": p95,
            "max": float(arr.max()),
            "mean": float(arr.mean()),
            "percentile": float((arr < actual).mean() * 100),
        },
        "decision": {"gates": gates, "pass": all(gates.values())},
        "rulings": list(RULINGS),
        "log": log,
    }
    (OUT / "results.json").write_text(json.dumps(_clean(result), indent=1) + "\n")
    rows = trial_rows(result)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"done {time.time() - t0:.0f}s pass={result['decision']['pass']}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "run")
