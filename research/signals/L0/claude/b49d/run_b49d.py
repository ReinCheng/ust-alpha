"""L0 batch 49 screen D: CASHPANEL-GP, the batch 43 cash ranking traded by partial adjustment.

Binding pre-registration: ``research/signals/L0/batch_2026-12-10_b49_advisers.md`` (card
CASHPANEL-GP). Build D (Claude, ``claude-r1-20261210``) is batch 43 build F
(``claude/b43f/run_b43f.py``) with ONLY the trading rule changed; it was written without reading
the b49c or b43e folders.

The signal (unchanged from b43f): nominal notes and bonds 1.5-30 years, current on-the-run issues
excluded, six maturity buckets; 15 causal characteristics ranked to [-1, 1] within bucket and date;
ridge plus a depth-3 histogram gradient-boosted tree on the 10-session bucket-relative return,
refit once a year on earlier dates only (10-session embargo). The new rule (Garleanu-Pedersen):
each session t the target w*_t is long the top 3 and short the bottom 3 forecasts in each bucket
at one unit (USD 3k DV01) a leg; aim_t is the exponentially weighted average of w*_t with a
10-session half-life (known at t); the held book moves x_t = x_{t-1} + 0.10 (aim_t - x_{t-1}) at
the session's end-of-day mark. Each CUSIP's daily trade pays one desk-v1 cash order at its traded
size; shorts are financed at GC minus the SOMA lending fee as before. The old rule (b43f, weekly
two-tranche top/bottom 3) is rerun first as a reproduction. Test years 2014-2024; decision
2019-2024 against a 100-run placebo that shuffles the feature vectors across CUSIPs within each
date. Desk cost parameters are never printed or written. Nothing dated 2025-01-01 or later is read
unless the ``post-pass`` stage is run with ``--post-pass-read`` after a recorded pass.

Stages, from the worktree root::

    uv run --locked python research/signals/L0/claude/b49d/run_b49d.py rulings
    uv run --locked python research/signals/L0/claude/b49d/run_b49d.py run
    # only after both builds pass, once, by Claude:
    uv run --locked python research/signals/L0/claude/b49d/run_b49d.py post-pass --post-pass-read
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
RUN_ID: Final = "claude-r1-20261210"
CANDIDATE: Final = "CASHPANELGP-1/H1/b49d"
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
GATE_COST_MULT: Final = 2.0
# the new trading rule (pre-registered constants, not tuned)
AIM_HALF_LIFE: Final = 10  # sessions
ADJUST_RATE: Final = 0.10  # share of the gap to the aim traded each session
PLACEBO_WARMUP_YEAR: Final = 2018  # placebo books start here so 2019 is warmed up as in the run
# the post-pass read of the sealed cash window (refused unless --post-pass-read is given)
POST_END: Final = date(2026, 11, 30)
POST_SEAL: Final = date(2026, 12, 1)
POST_WARMUP_YEAR: Final = 2024
POST_YEARS: Final = (2025, 2026)
POST_FLAG: Final = "--post-pass-read"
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
    "R21 (batch 49, the only change) trading rule: R1-R15 are unchanged; the model now forecasts "
    "every eligible row of each test year (same yearly fits). Each session t, w*_t = +1 unit "
    "(USD 3k DV01) on the 3 highest and -1 on the 3 lowest forecasts of every bucket with at "
    "least 6 candidates, 0 elsewhere. aim_t = lam aim_{t-1} + (1 - lam) w*_t, lam = 0.5^(1/10) "
    "(10-session half-life, aim = 0 before the first test year), so aim_t uses w* up to t only. "
    "Held book x_t = x_{t-1} + 0.10 (aim_t - x_{t-1}), traded at the end-of-day mark of t (R2) "
    "and held to the end-of-day mark of t + 1. The book runs continuously from the first "
    "session of 2014 to 2024-12-31 with no forced unwind at the end; P&L belongs to the session "
    "on which it is earned (not to an entry year). Both constants were fixed by the "
    "pre-registration, not tuned.",
    "R22 costs and financing of the new rule: one desk-v1 order per CUSIP per session at the "
    "traded size |x_t - x_{t-1}| x USD 3k DV01, bucket UST{2,...,30}YR from the bond's "
    "remaining maturity that session (last known value if the mark is missing), cost = the "
    "bucket's desk-v1 line at that size (DeskCost.order_cost_bp: used as is below the fitted "
    "minimum size, floored at 0; refused above the fitted maximum); 2x stress doubles every "
    "order. Daily return per unit long = (dirty change + coupons - dirty x realised GC over the "
    "financed nights) / DV01 at t; shorts also pay the SOMA lending fee known at t (R17 lookup, "
    "each session) on dirty over the nights to t + 1. Parameters are never printed or written.",
    "R23 statistics of the new rule: daily net P&L on every session of the period's calendar "
    "years; Sharpe and NW t as R18; a year is positive if its calendar-year net P&L is > 0. "
    "Turnover = sum over sessions and CUSIPs of |x_t - x_{t-1}| x USD 3k DV01 per year, and that "
    "divided by the mean gross DV01 held; for the old rule two 1-unit orders per leg and each "
    "leg held 10 sessions.",
    "R24 placebo of the new rule: as R19 (100 runs, feature vectors permuted across CUSIPs "
    "within every date, frozen settings, seed fixed), but each placebo book starts at the first "
    "session of 2018 from shuffled 2018 forecasts so that 2019 opens warmed up as in the actual "
    "run; the gate compares 2019-2024 net Sharpes.",
    "R25 OPS-1 under the new rule: on Treasury nominal-coupon buyback days from 2024-05-01 the "
    "book does not trade (x_t = x_{t-1}; the aim still updates); the count is reported.",
    "R26 reproduction: the old rule (R16-R18) is rerun first from the same forecasts restricted "
    "to each week's last session; it must reproduce b43f's published 2019-2024 net Sharpe 0.48.",
    "R27 missing marks: a held position whose next end-of-day mark is missing after the 3-session "
    "fill earns 0 that day (position-days and units reported).",
    "R28 post-pass read: the post-pass stage is refused unless --post-pass-read is given and this "
    "build's results.json records a pass. It then reads cash data to 2026-11-30 (seal "
    "2026-12-01), keeps the ridge penalty of results.json, refits the walk-forward for 2024-2026 "
    "(2024 only warms the book up) and reports 2025-2026 with the same rule. Not run in the "
    "screen.",
)


class SealError(ValueError):
    """A date at or after the 2025-01-01 seal reached a computation."""


class PostPassRefusedError(PermissionError):
    """The sealed 2025-2026 cash window was asked for without the flag or a recorded pass."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Span:
    """Last price date read and the seal it must stay before."""

    end: date = END
    seal: date = SEAL


SEALED: Final = Span()


# ------------------------------------------------------------------------------------- loading


def check_seal(days: Iterable[object], what: str = "data", seal: date = SEAL) -> date:
    """Return the latest date; raise ``SealError`` if it is at or after ``seal`` (2025-01-01)."""
    stamps = pd.DatetimeIndex(pd.to_datetime(pd.Series(list(days)), utc=False))
    if stamps.tz is not None:
        stamps = stamps.tz_convert("UTC").tz_localize(None)
    if stamps.empty:
        msg = f"no {what} dates"
        raise ValueError(msg)
    last = stamps.max().date()
    if last >= seal:
        msg = f"{what} dated {last} is at or after the {seal} seal"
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
    span: Span


def read_prices(span: Span = SEALED) -> tuple[pd.DataFrame, pd.DatetimeIndex]:
    """Nominal non-callable FedInvest rows with 13:00 mid and end-of-day prices; all sessions."""
    frame = cash.prices(START, span.end)
    check_seal(frame["date"], "FedInvest", span.seal)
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


def _read_years(root: Path, span: Span, columns: Sequence[str] | None = None) -> pd.DataFrame:
    years = range(START.year, span.end.year + 1)
    parts = [root / f"year={year}" / "part.parquet" for year in years]
    return pd.concat(
        [pd.read_parquet(p, columns=columns) for p in parts if p.is_file()], ignore_index=True
    )


def read_rates(span: Span = SEALED) -> pd.DataFrame:
    """EFFR before 2018-04-02 and SOFR after, percent, by effective date (naive)."""
    raw = _read_years(funding.RATES_DIR, span, ["date", "rate_type", "rate_pct"])
    raw = raw.assign(date=pd.DatetimeIndex(raw["date"]).tz_localize(None))
    raw = raw.loc[raw["date"].le(pd.Timestamp(span.end))]
    check_seal(raw["date"], "rates", span.seal)
    before = raw["date"].lt(pd.Timestamp(SOFR_START))
    keep = (raw["rate_type"].eq("EFFR") & before) | (raw["rate_type"].eq("SOFR") & ~before)
    out = raw.loc[keep, ["date", "rate_pct"]].sort_values("date")
    if out["date"].duplicated().any():
        msg = "duplicate funding dates"
        raise ValueError(msg)
    return out.reset_index(drop=True)


def read_lending(span: Span = SEALED) -> pd.DataFrame:
    """SOMA securities lending rows 2011-2024 (year partitions only) with a usable date."""
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        for year in range(START.year, span.end.year + 1):
            source = funding.SECLENDING_DIR / "details" / f"year={year}" / "part.parquet"
            if source.is_file():
                target = root / "details" / f"year={year}"
                target.mkdir(parents=True)
                (target / "part.parquet").symlink_to(source.resolve())
        frame = funding.seclending_details(START, span.end, root=root)
    day = pd.DatetimeIndex(frame["operation_date"]).tz_localize(None).normalize()
    check_seal(day, "SOMA lending", span.seal)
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


def read_soma(span: Span = SEALED) -> pd.DataFrame:
    """Weekly SOMA notes and bonds share of outstanding, with the usable date."""
    raw = pd.read_csv(DATA_DIR / "supply" / "soma_tsy_weekly.csv", comment="#")
    raw = raw.assign(asOfDate=pd.to_datetime(raw["asOfDate"]))
    raw = raw.loc[raw["asOfDate"].lt(pd.Timestamp(span.seal))]
    check_seal(raw["asOfDate"], "SOMA weekly", span.seal)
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


def read_strips(span: Span = SEALED) -> pd.DataFrame:
    """MSPD table 5 stripped share by bond CUSIP, with the usable date."""
    raw = pd.read_csv(DATA_DIR / "supply" / "mspd_strips.csv", comment="#", dtype=str)
    record = pd.to_datetime(raw["record_date"])
    raw = raw.loc[record.lt(pd.Timestamp(span.seal))].assign(record=record)
    check_seal(raw["record"], "MSPD strips", span.seal)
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


def read_buybacks(span: Span = SEALED) -> tuple[date, ...]:
    """Treasury nominal-coupon buyback dates from 2024-05-01 to the seal (OPS-1 footprint)."""
    raw = pd.read_csv(DATA_DIR / "ops" / "tsy_buybacks.csv", comment="#", dtype=str)
    day = pd.to_datetime(raw["operation_date"])
    keep = (
        day.ge(pd.Timestamp(OPS1_FROM))
        & day.lt(pd.Timestamp(span.seal))
        & raw["security_type"].eq("Nominal Coupons")
    )
    return tuple(sorted(set(day.loc[keep].dt.date)))


def read_all(span: Span = SEALED) -> Raw:
    """Read and seal every input."""
    prices, sessions = read_prices(span)
    seal = pd.Timestamp(span.seal)
    auctions = cash.auctions()
    auctions = auctions.loc[auctions["auction_date"].lt(seal)].reset_index(drop=True)
    check_seal(auctions["auction_date"], "auctions", span.seal)
    securities = cash.securities()
    securities = securities.loc[
        securities["first_auction_date"].lt(seal)
        & securities["security_type"].isin(("note", "bond"))
    ].reset_index(drop=True)
    return Raw(
        prices=prices,
        sessions=sessions,
        securities=securities,
        auctions=auctions,
        rates=read_rates(span),
        lending=read_lending(span),
        soma=read_soma(span),
        strips=read_strips(span),
        buybacks=read_buybacks(span),
        span=span,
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


def _settle(sessions: pd.DatetimeIndex, end: date) -> NDArray[np.datetime64]:
    holidays = windows._bond_holidays(START, end + timedelta(days=10))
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


# b43f panel code kept verbatim so the signal is unchanged; hence one long function.
def build_panel(raw: Raw, log: list[str]) -> Panel:  # noqa: PLR0915
    """Universe, marks, the 15 ranked features and the target (no P&L, no model)."""
    sessions = raw.sessions
    nsess = len(sessions)
    settle = _settle(sessions, raw.span.end)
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


# ------------------------------------------------------------------ the new rule (CASHPANEL-GP)


def fee_grid(raw: Raw, panel: Panel) -> FloatArray:
    """SOMA lending fee (bp a year) known at each session for every CUSIP (R17 lookup)."""
    nsess, ncus = len(panel.sessions), len(panel.cusips)
    days = pd.Series(np.repeat(panel.sessions.to_numpy(), ncus))
    keys = pd.Series(np.tile(panel.cusips.to_numpy(dtype=str), nsess))
    fee = asof_lookup(
        raw.lending["usable"],
        raw.lending["cusip"],
        raw.lending["fee_bp"].fillna(0.0),
        days,
        keys,
        absent=0.0,
    )
    return np.nan_to_num(fee, nan=0.0).reshape(nsess, ncus)


def target_grid(nsess: int, cusips: pd.Index, legs: pd.DataFrame) -> FloatArray:
    """w*_t: +1 for each long leg and -1 for each short leg of session t, in USD 3k DV01 units."""
    w = np.zeros((nsess, len(cusips)))
    j = cusips.get_indexer(legs["cusip"])
    if np.any(j < 0):
        msg = "a leg's CUSIP is not in the panel"
        raise ValueError(msg)
    w[legs["pos"].to_numpy(dtype=np.int64), j] = legs["side"].to_numpy(dtype=float)
    return w


def partial_adjust(
    wstar: FloatArray,
    frozen: NDArray[np.bool_] | None = None,
    *,
    half_life: float = AIM_HALF_LIFE,
    rate: float = ADJUST_RATE,
) -> tuple[FloatArray, FloatArray]:
    """Garleanu-Pedersen aim and held book (R21).

    ``aim_t = lam aim_{t-1} + (1 - lam) w*_t`` with ``lam = 0.5 ** (1 / half_life)`` and
    ``aim_{-1} = 0``, so aim_t uses only w* up to t; ``x_t = x_{t-1} + rate (aim_t - x_{t-1})``
    with ``x_{-1} = 0``, except on frozen sessions where ``x_t = x_{t-1}`` (no trade; the aim
    still updates). Rows are sessions, columns CUSIPs; units USD 3k DV01.
    """
    w = np.asarray(wstar, dtype=float)
    hold = np.zeros(w.shape[0], dtype=bool) if frozen is None else np.asarray(frozen, dtype=bool)
    lam = 0.5 ** (1.0 / half_life)
    aim = np.zeros_like(w)
    held = np.zeros_like(w)
    a = np.zeros(w.shape[1:])
    x = np.zeros(w.shape[1:])
    for t in range(w.shape[0]):
        a = lam * a + (1.0 - lam) * w[t]
        if not hold[t]:
            x = x + rate * (a - x)
        aim[t] = a
        held[t] = x
    return aim, held


@dataclass(frozen=True, slots=True, kw_only=True)
class Returns:
    """Per-unit daily returns: row t is the move from end-of-day t to end-of-day t + 1."""

    move: FloatArray  # bp per unit of long DV01 held at t: price + coupon - GC financing
    short_fee: FloatArray  # bp per unit of short DV01 held at t: SOMA lending fee


def unit_returns(panel: Panel, fee: FloatArray) -> Returns:
    """Daily per-DV01 returns of every CUSIP (R13 arithmetic, rebalanced at each mark)."""
    d0, d1 = panel.dirty[:-1], panel.dirty[1:]
    dv = panel.dv01[:-1]
    dv = np.where(np.isfinite(dv) & (dv > 0), dv, np.nan)
    coupons = panel.coupon[None, :] / 2 * (panel.left[:-1] - panel.left[1:])
    finance = d0 * np.diff(panel.gc)[:, None]
    nights = np.diff(panel.settle.astype("datetime64[D]").astype(np.int64)).astype(float)
    move = (d1 - d0 + coupons - finance) / dv
    short_fee = fee[:-1] / 1e4 * d0 * nights[:, None] / 360 / dv
    return Returns(move=move, short_fee=short_fee)


def order_cost_units(
    models: Mapping[str, desk_cost.DeskCost], buckets: IntArray, units: FloatArray
) -> FloatArray:
    """Cost of one order of ``units`` x USD 3k DV01 in each cash bucket, bp x units (R22).

    The desk-v1 line of the bucket at the traded size (``DeskCost.order_cost_bp``, floored at 0;
    refused above the fitted maximum). Values are never printed.
    """
    u = np.abs(np.asarray(units, dtype=float))
    out = np.zeros_like(u)
    for b in np.unique(buckets):
        model = models[f"UST{int(b)}YR"]
        sel = (buckets == b) & (u > 0)
        k = u[sel] * desk_cost.DECISION_K
        if k.size and k.max() > model.dv01_max_k:
            msg = f"UST{int(b)}YR order above the desk-v1 fitted size range"
            raise ValueError(msg)
        out[sel] = u[sel] * np.maximum(model.c1_bp + model.c2_bp_per_k * k, 0.0)
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class GPBook:
    """Daily book of the partial-adjustment rule, bp per USD 3k DV01 unit."""

    gross: FloatArray  # P&L booked on each session (held from the previous mark)
    cost: FloatArray  # desk cost of the session's trades
    traded: FloatArray  # sum over CUSIPs of |x_t - x_{t-1}|
    held: FloatArray  # sum over CUSIPs of |x_t|
    missing: int  # position-days whose next mark is missing (P&L set to 0)
    missing_units: float  # sum of |x_t| over those position-days


def run_gp_book(
    panel: Panel,
    returns: Returns,
    wstar: FloatArray,
    frozen: NDArray[np.bool_],
    models: Mapping[str, desk_cost.DeskCost],
) -> GPBook:
    """Hold x_t from end-of-day t to t + 1; trade x_t - x_{t-1} at end-of-day t (R21, R22)."""
    _, x = partial_adjust(wstar, frozen)
    nsess = len(panel.sessions)
    held = x[:-1]
    pnl = held * returns.move - np.maximum(-held, 0.0) * returns.short_fee
    live = held != 0
    bad = live & ~np.isfinite(pnl)
    gross = np.zeros(nsess)
    gross[1:] = np.where(live & np.isfinite(pnl), pnl, 0.0).sum(axis=1)
    trade = np.diff(x, axis=0, prepend=np.zeros((1, x.shape[1])))
    yrs = pd.DataFrame(panel.years).ffill().to_numpy(dtype=float)
    buckets = curve.cash_bucket(np.where(np.isfinite(yrs), yrs, 2.0))
    cost = order_cost_units(models, buckets, trade).sum(axis=1)
    return GPBook(
        gross=gross,
        cost=cost,
        traded=np.abs(trade).sum(axis=1),
        held=np.abs(x).sum(axis=1),
        missing=int(bad.sum()),
        missing_units=float(np.abs(held[bad]).sum()),
    )


def gp_stats(
    book: GPBook, sessions: pd.DatetimeIndex, years: Sequence[int], *, cost_mult: float = 1.0
) -> dict[str, float]:
    """Daily statistics over the calendar sessions of ``years`` (R23)."""
    sel = np.isin(sessions.year.to_numpy(), list(years))
    if not sel.any():
        return {"n_days": 0}
    g = book.gross[sel]
    net = g - cost_mult * book.cost[sel]
    usd = 1000 * desk_cost.DECISION_K
    n_years = len(years)
    traded = float(book.traded[sel].sum()) * desk_cost.DECISION_K / n_years
    mean_held = float(book.held[sel].mean()) * desk_cost.DECISION_K
    return {
        "n_days": int(sel.sum()),
        "sharpe_gross": sharpe(g),
        "sharpe_net": sharpe(net),
        "nw_t_net": desk_cost.nw_t(net),
        "nw_t_gross": desk_cost.nw_t(g),
        "net_usd_per_year": float(net.mean() * DAYS_PER_YEAR * usd),
        "gross_usd_per_year": float(g.mean() * DAYS_PER_YEAR * usd),
        "cost_usd_per_year": float(cost_mult * book.cost[sel].mean() * DAYS_PER_YEAR * usd),
        "net_usd_total": float(net.sum() * usd),
        "traded_k_dv01_per_year": traded,
        "mean_gross_held_k_dv01": mean_held,
        "turnover_per_year": traded / mean_held if mean_held > 0 else math.nan,
    }


def gp_period(book: GPBook, sessions: pd.DatetimeIndex, years: Sequence[int]) -> dict[str, object]:
    """Base, 2x-cost and per-year statistics of one period."""
    table = {str(y): gp_stats(book, sessions, [y]) for y in years}
    return {
        "years_tested": [str(y) for y in years],
        "base": gp_stats(book, sessions, years),
        "cost_2x": gp_stats(book, sessions, years, cost_mult=GATE_COST_MULT),
        "years": table,
        "years_positive": sum(1 for s in table.values() if s.get("net_usd_total", 0.0) > 0),
    }


def old_turnover(book: Book, years: Sequence[int]) -> dict[str, float]:
    """Turnover of the b43f rule: two 1-unit orders a leg; each leg held HOLD sessions."""
    stats = period_stats(book, years)
    n_legs = int(stats.get("n_legs", 0))
    n_days = int(stats.get("n_days", 0))
    traded = 2 * n_legs * desk_cost.DECISION_K / len(years)
    held = n_legs * HOLD * desk_cost.DECISION_K / n_days if n_days else math.nan
    return {
        "traded_k_dv01_per_year": traded,
        "mean_gross_held_k_dv01": held,
        "turnover_per_year": traded / held if held > 0 else math.nan,
    }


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
    ("traded_k_dv01_per_year", "k_dv01"),
    ("turnover_per_year", "ratio"),
)


def trial_rows(result: Mapping[str, object]) -> list[dict[str, object]]:
    """trials.jsonl rows of the new rule; non-finite values skipped."""
    code = code_hash()
    note = "L0 batch 49 screen D (Claude); CASHPANEL-GP partial adjustment; claude/b49d/REPORT.md"
    out: list[dict[str, object]] = []

    def add(sample: str, metric: str, value: object, unit: str, n: int) -> None:
        if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            return
        out.append(
            {
                "candidate_id": CANDIDATE,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": float(value),
                "unit": unit,
                "n_obs": int(n),
                "cost_id": COST_ID,
                "code": code,
                "status": "ok",
                "note": note,
            }
        )

    new = result["new_rule"]
    assert isinstance(new, dict)
    periods = new["periods"]
    for sample in ("development", "validation"):
        stats = periods[sample]["base"]
        stress = periods[sample]["cost_2x"]
        n = int(stats.get("n_days", 0))
        for metric, unit in TRIAL_METRICS:
            add(sample, metric, stats.get(metric), unit, n)
        add(sample, "sharpe_net_2x_cost", stress.get("sharpe_net"), "ratio", n)
        add(sample, "nw_t_net_2x_cost", stress.get("nw_t_net"), "t", n)
        add(sample, "years_positive", periods[sample]["years_positive"], "count", n)
        for y, st in periods[sample]["years"].items():
            nd = int(st.get("n_days", 0))
            add(sample, f"sharpe_net_{y}", st.get("sharpe_net"), "ratio", nd)
            add(sample, f"net_usd_{y}", st.get("net_usd_total"), "usd", nd)
    placebo = new["placebo"]
    n_val = int(periods["validation"]["base"].get("n_days", 0))
    add("validation", "placebo_p95_sharpe_net", placebo["p95"], "ratio", int(placebo["runs"]))
    add("validation", "placebo_percentile", placebo["percentile"], "ratio", int(placebo["runs"]))
    decision = result["decision"]
    assert isinstance(decision, dict)
    add("validation", "screen_pass", 1.0 if decision["pass"] else 0.0, "pass", n_val)
    return out


def write_rulings() -> None:
    """Write the rulings section of REPORT.md (before any return is computed)."""
    lines = [
        "# L0 batch 49 screen D: CASHPANEL-GP (Claude, build D)",
        "",
        "Pre-registration: `research/signals/L0/batch_2026-12-10_b49_advisers.md` (card",
        "CASHPANEL-GP). Base code: batch 43 build F (`claude/b43f/run_b43f.py`); only the trading",
        "rule changes (R21-R28). Candidate `CASHPANELGP-1/H1/b49d`, run `claude-r1-20261210`.",
        "Code: `run_b49d.py`; tests: `test_run_b49d.py`.",
        "",
        "## Data rulings (written before any return was computed)",
        "",
        *[f"- {r}" for r in RULINGS],
        "",
    ]
    (OUT / "REPORT.md").write_text("\n".join(lines))


# --------------------------------------------------------------------------------------- stages


@dataclass(frozen=True, slots=True, kw_only=True)
class Setup:
    """Everything the trading rules share: panel, calendar, costs and per-unit returns."""

    raw: Raw
    panel: Panel
    max_date: date
    year_last: dict[int, int]
    first: int
    entries: IntArray
    skipped: int
    frozen: NDArray[np.bool_]
    models: dict[str, desk_cost.DeskCost]
    costs: dict[int, float]
    x: FloatArray
    returns: Returns


def prepare(span: Span, log: list[str]) -> Setup:
    """Read, seal and build the panel; desk costs loaded but never printed."""
    t0 = time.time()
    raw = read_all(span)
    max_date = check_seal(raw.sessions, "sessions", span.seal)
    panel = build_panel(raw, log)
    print(f"panel built {time.time() - t0:.0f}s; {log}", flush=True)
    sessions = panel.sessions
    pos_year = sessions.year.to_numpy()
    year_last = {int(y): int(np.flatnonzero(pos_year == y).max()) for y in np.unique(pos_year)}
    entries = entry_positions(sessions, raw.buybacks)
    buyback = {pd.Timestamp(d) for d in raw.buybacks}
    skipped = sum(1 for p in entry_positions(sessions, ()) if sessions[p] in buyback)
    models = desk_cost.load()
    order_costs = OrderCosts(models=models)
    return Setup(
        raw=raw,
        panel=panel,
        max_date=max_date,
        year_last=year_last,
        first=int(np.searchsorted(sessions, pd.Timestamp(TRAIN_START))),
        entries=entries,
        skipped=skipped,
        frozen=np.asarray([d in buyback for d in sessions], dtype=bool),
        models=models,
        costs={b: order_costs.per_order_bp(f"UST{b}YR", 1.0) for b in curve.CASH_BUCKETS},
        x=panel.rows[list(FEATURES)].to_numpy(dtype=float),
        returns=unit_returns(panel, fee_grid(raw, panel)),
    )


def forecasts(st: Setup, x: FloatArray, alpha: float, years: Sequence[int]) -> FloatArray:
    """Walk-forward forecasts on every eligible row of ``years`` (R15, R21)."""
    every = np.arange(len(st.panel.sessions), dtype=np.int64)
    return walk_forward(
        st.panel,
        x=x,
        alpha=alpha,
        years=years,
        year_last=st.year_last,
        first=st.first,
        entries=every,
    )


def gp_book(st: Setup, forecast: FloatArray) -> GPBook:
    """The new rule's book from daily forecasts."""
    legs = select_legs(st.panel.rows, forecast)
    wstar = target_grid(len(st.panel.sessions), st.panel.cusips, legs)
    return run_gp_book(st.panel, st.returns, wstar, st.frozen, st.models)


def old_rule(st: Setup, forecast: FloatArray) -> dict[str, object]:
    """R26: b43f's weekly two-tranche rule from the same forecasts (the reproduction)."""
    on_entry = np.isin(st.panel.rows["pos"].to_numpy(), st.entries)
    legs = select_legs(st.panel.rows, np.where(on_entry, forecast, np.nan))
    book = run_book(st.panel, legs, st.costs, years=TEST_YEARS)
    out: dict[str, object] = {"legs_selected": len(legs), "legs_dropped_mark_gap": book.dropped}
    for name, years in (("development", DEV_YEARS), ("validation", VAL_YEARS)):
        table = year_table(book, years)
        out[name] = {
            "base": period_stats(book, years),
            "cost_2x": period_stats(book, years, cost_mult=GATE_COST_MULT),
            "years": table,
            "years_positive": sum(1 for s in table.values() if s["net_usd_total"] > 0),
            "turnover": old_turnover(book, years),
        }
    return out


def placebo_runs(st: Setup, alpha: float, t0: float) -> FloatArray:
    """R24: 2019-2024 net Sharpe of 100 books on shuffled features (2018 warm-up)."""
    rng = np.random.default_rng(SEED)
    dates = st.panel.rows["pos"].to_numpy()
    years = tuple(range(PLACEBO_WARMUP_YEAR, VAL_YEARS[-1] + 1))
    out = np.full(PLACEBO_RUNS, np.nan)
    for run in range(PLACEBO_RUNS):
        f = forecasts(st, st.x[shuffle_within(dates, rng)], alpha, years)
        book = gp_book(st, f)
        out[run] = gp_stats(book, st.panel.sessions, VAL_YEARS)["sharpe_net"]
        if run % 10 == 9:
            print(f"placebo {run + 1} {time.time() - t0:.0f}s", flush=True)
    return out


def decide(val: Mapping[str, object], p95: float, actual: float) -> dict[str, object]:
    """The batch 49 gates on 2019-2024 (this build only; both builds must agree)."""
    base = val["base"]
    stress = val["cost_2x"]
    assert isinstance(base, dict)
    assert isinstance(stress, dict)
    gates = {
        "sharpe_net_ge_0.7": bool(base["sharpe_net"] >= GATE_SHARPE),
        "nw_t_net_ge_2": bool(base["nw_t_net"] >= GATE_T),
        "years_positive_ge_4": bool(int(str(val["years_positive"])) >= GATE_YEARS),
        "above_placebo_p95": bool(actual > p95),
        "positive_at_2x_cost": bool(stress["net_usd_per_year"] > 0),
    }
    return {"gates": gates, "pass": all(gates.values())}


def run_screen() -> None:
    """The screen: reproduce b43f, then the new rule, placebo, decision (sealed data only)."""
    t0 = time.time()
    log: list[str] = []
    st = prepare(SEALED, log)
    alpha, ic_grid = choose_alpha(st.panel, st.year_last, st.first)
    print(f"alpha {alpha}", flush=True)
    forecast = forecasts(st, st.x, alpha, TEST_YEARS)
    old = old_rule(st, forecast)
    old_val = old["validation"]
    assert isinstance(old_val, dict)
    print(f"old rule 2019-2024 net Sharpe {old_val['base']['sharpe_net']:.2f}", flush=True)
    book = gp_book(st, forecast)
    sessions = st.panel.sessions
    periods = {
        "development": gp_period(book, sessions, DEV_YEARS),
        "validation": gp_period(book, sessions, VAL_YEARS),
    }
    actual = float(periods["validation"]["base"]["sharpe_net"])  # type: ignore[index]  # dict[str, object]
    print(f"new rule 2019-2024 net Sharpe {actual:.2f} ({time.time() - t0:.0f}s)", flush=True)
    arr = placebo_runs(st, alpha, t0)
    p95 = float(np.percentile(arr, GATE_PCTL))
    result = {
        "candidate_id": CANDIDATE,
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code_hash(),
        "max_date_loaded": st.max_date.isoformat(),
        "seal": SEAL.isoformat(),
        "frozen_taus": list(st.panel.taus),
        "ridge_alpha": alpha,
        "ridge_inner_validation_ic": ic_grid,
        "constants": {"aim_half_life_sessions": AIM_HALF_LIFE, "adjust_rate": ADJUST_RATE},
        "counts": {
            **st.panel.counts,
            "cusips": len(st.panel.cusips),
            "old_entry_sessions": len(st.entries),
            "ops1_buyback_days": len(st.raw.buybacks),
            "ops1_buyback_entries_skipped_old_rule": st.skipped,
            "ops1_no_trade_sessions_new_rule": int(st.frozen.sum()),
            "new_rule_missing_mark_position_days": book.missing,
            "new_rule_missing_mark_units": book.missing_units,
        },
        "old_rule": old,
        "new_rule": {
            "periods": periods,
            "placebo": {
                "runs": PLACEBO_RUNS,
                "warmup_year": PLACEBO_WARMUP_YEAR,
                "p50": float(np.percentile(arr, 50)),
                "p95": p95,
                "max": float(arr.max()),
                "mean": float(arr.mean()),
                "percentile": float((arr < actual).mean() * 100),
            },
        },
        "decision": decide(periods["validation"], p95, actual),
        "rulings": list(RULINGS),
        "log": log,
    }
    (OUT / "results.json").write_text(json.dumps(_clean(result), indent=1) + "\n")
    rows = trial_rows(result)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"done {time.time() - t0:.0f}s pass={result['decision']['pass']}", flush=True)


def recorded_pass(path: Path) -> bool:
    """True only if this build's results.json exists and records a pass."""
    if not path.is_file():
        return False
    decision = json.loads(path.read_text()).get("decision", {})
    return bool(decision.get("pass", False))


def post_pass(*, flag: bool) -> None:
    """R28: the one read of 2025-01-01..2026-11-30; refused by default."""
    if not flag:
        msg = f"the post-pass read of the sealed cash window needs {POST_FLAG}"
        raise PostPassRefusedError(msg)
    results = OUT / "results.json"
    if not recorded_pass(results):
        msg = "results.json does not record a pass: the sealed cash window stays closed"
        raise PostPassRefusedError(msg)
    alpha = float(json.loads(results.read_text())["ridge_alpha"])
    log: list[str] = []
    st = prepare(Span(end=POST_END, seal=POST_SEAL), log)
    years = tuple(range(POST_WARMUP_YEAR, POST_END.year + 1))
    book = gp_book(st, forecasts(st, st.x, alpha, years))
    out = {
        "candidate_id": CANDIDATE,
        "code_sha256": code_hash(),
        "max_date_loaded": st.max_date.isoformat(),
        "seal": POST_SEAL.isoformat(),
        "ridge_alpha": alpha,
        "warmup_year": POST_WARMUP_YEAR,
        "post": gp_period(book, st.panel.sessions, POST_YEARS),
        "log": log,
    }
    (OUT / "post_pass.json").write_text(json.dumps(_clean(out), indent=1) + "\n")


def main(argv: Sequence[str]) -> None:
    """Run a stage: ``rulings``, ``run`` (default) or ``post-pass`` (needs the flag)."""
    flag = POST_FLAG in argv
    args = [a for a in argv if a != POST_FLAG]
    stage = args[0] if args else "run"
    if flag and stage != "post-pass":
        msg = f"{POST_FLAG} is only valid with the post-pass stage"
        raise SystemExit(msg)
    match stage:
        case "rulings":
            write_rulings()
        case "run":
            run_screen()
        case "post-pass":
            post_pass(flag=flag)
        case _:
            msg = f"unknown stage {stage!r}"
            raise SystemExit(msg)


if __name__ == "__main__":
    main(sys.argv[1:])
