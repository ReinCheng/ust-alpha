"""L0 batch 20 screen (Claude agent P): cards E5 BILLSR3-1 and E6 CMB-1.

Cards and shared rules: ``research/signals/L0/batch_2026-12-08_b20_flows.md`` (binding), with the
batch-18b clocks, spike, settlement, financing and gate rules it references. Run from the worktree::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b20p/screen_b20p.py

Writes ``results.json``, ``trials.jsonl`` and two aggregate figures next to this file. No price
level, trade ledger or desk-cost parameter is written or printed.

Rulings (written before any return was computed; where the file is silent the conservative choice)
---------------------------------------------------------------------------------------------------
Common
- R1 Reads. Cash-lane development only, 2018-01-02..2020-12-31. FedInvest prices through
  ``cashrv.windows.read_cash_prices``; the auction table filtered at read time to auction dates up
  to 2020-12-31; SR3 and SR1 strip partitions 2018-2020 only (symlinked view) and trade dates before
  2021-01-01; SOFR and EFFR through ``cashrv.financing.read_rates``; ZN and ZT 15:00-15:30 marks
  through ``cashrv.marks.read_futures_marks``; the EOM-1 ledger stream filtered to sessions up to
  2020-12-31. The run asserts and reports the last date read per dataset.
- R2 Clock. Decision at 13:00 New York on day t from: that day's ``buy_px`` (11:30 survey, released
  13:00), auction results with ``results_at_utc`` <= 13:00, the SR3/SR1 settlements of the latest
  CME session before t whose strip snapshot ``available_at`` <= 13:00 t, SOFR fixings published by
  13:00 t. Execution: bills at day t's ``eod_px`` (15:30 snapshot); SR3 legs at the same CME
  session's daily settlement (about 15:00 New York). The settlement is the only complete SR3 mark in
  2018-2020 (deferred contracts often have no one-minute trade near 15:30); the 30-minute gap to the
  bill's 15:30 mark is a stated doubt.
- R3 Bill pricing. FedInvest bill prices are T+0 (data report). Money-market yield
  MMY = (100 / P - 1) x 360 / n, n = calendar days from the price date to maturity. DV01 per 100 =
  P^2 n / 36,000 x 1e-4 (derivative of P = 100 / (1 + y n / 360)), at the entry ``eod_px``.
- R4 Spike rule (18b) for bills. A bill's ``eod_px`` on day d is usable if ``buy_px`` and
  ``eod_px`` both exist and |MMY(eod) - MMY(buy)| <= 10 bp. An entry needs a usable price (else no
  trade, and the slot is not refilled). Exit at the scheduled session if usable, else the first
  usable of the next three sessions, else the third (forced). Early-close days: no entries; an exit
  due that day moves to the next full session. Daily marks between entry and exit carry the last
  usable price forward; the exit price is taken as is.
- R5 Financing. Settlement T+1 on the bond-market calendar (``cashrv.windows.settle_days``). Longs
  are financed and shorts earn general collateral on the entry price: SOFR (EFFR before 2018-04-02),
  ACT/360, over the calendar nights between settlement dates (``financing_fractions``).
- R6 Size and units. USD 3k DV01 (MMY) per cash position at entry; the SR3 strip is matched to it.
  P&L in bp = USD / 3,000. Daily P&L is mark-to-market; daily and trade sums must agree to 1e-9.
- R7 Costs. desk-v1 bucket UST2YR (the file's ruling for bills) per cash order at its own size:
  entry 3k, exit at the position's DV01 on the exit day. A size below the fitted range is charged
  the bp cost of the smallest fitted size (never extrapolated; counted). SR3: one full tick of each
  contract on the order date per order (the file: "one tick per order") plus USD 1.25 per contract
  per order (USD 2.50 per round trip); fractional contracts; a contract expiring during the hold
  cash-settles without an exit order. The ``screen.marks`` convention (half a tick per order) is a
  diagnostic only.
- R8 Gates (file + 18b). Daily net over every development session (flat = 0), SE = max(iid, NW 10,
  NW 21) (``cashrv.cards.se_floor``), t >= 2.0. Regime: net positive in at least two of 2018, 2019,
  2020 and over development without 2020-03-01..2020-04-30. Gross per trade >= 3 x mean round trip
  per trade (every order of both legs). Delay: the same trades (same instruments) entered one
  session later with the scheduled exit one session later, re-sized, R4 again: mean gross per trade
  > 0; and session-one share = mean gross of the first session after entry / mean gross per trade
  <= 0.50. Cost stress: desk-v1 x 2, SR3 at 1.5 ticks (PROCESS stress of tick-v1), longs funded at
  SOFR + 10 bp (the house engine applies it to longs only; a symmetric version, shorts earning
  SOFR - 10 bp, is a diagnostic): mean daily stressed net > 0. Fewer than 100 trades =
  underpowered. Book track as the file; EOM-1 = sleeve "EOM-1" of
  ``data/book/v1/admission_streams.parquet``, correlation of daily net on common sessions.
- R9 Window end. No entry whose latest possible exit (scheduled maximum + one early-close step +
  three spike steps) would fall after the last development session.

Amendment after the first run (2026-12-08, before any change of rule)
- R3a The first run (recomputed by this script as the ``superseded_first_run`` block) converted
  ``eod_px`` of bills with T+0 days, as R3 took from the data report. Trade-level checks showed
  that in 2018-2020 the bill ``eod_px`` is a price for settlement on the next bond-market business
  day (T+1): a bill maturing in two days has an EOD price that fits one day of accrual, and EOD is
  exactly 100 the day before maturity. Against the mean of the same day's and the next day's BUY
  yield, the EOD yield gap is +0.5 to +1.5 bp (median) in every maturity bucket and weekday with
  T+1, but -17 bp for 3-10 day bills, -8 bp for 10-30 day bills and -13 bp on Fridays with T+0.
  BUY prices stay T+0. The decision run therefore converts ``eod_px`` with n counted from the T+1
  settlement date (``settle_days``) for the spike test (R4) and the entry and exit DV01 (R3, R7).
  Price changes, financing nights and every rule are unchanged; with T+0 the spike test rejected
  most short-bill marks and the carried-forward marks piled several days of accrual into one day.

E5 BILLSR3-1
- E5-1 Universe: every FedInvest bill (CMBs included) with 90 <= n <= 185 days to maturity on t and
  a ``buy_px``. Excluded: a CUSIP first issued as a 52-week bill, on days within 28 calendar days
  (either side) of the issue date of a 26-week reopening of that CUSIP (the 52/26-week fungibility
  schedule is known in advance).
- E5-2 Forward curve from strip session s, one simple ACT/360 rate per calendar day: before the
  reference start of the first SR3 contract whose period had not started at s (the stub), the SR1
  contract of that calendar month, flat; for the SR1 month in accrual at s, the rate of its
  remaining days, (N R - sum of realized SOFR over calendar days before s) / (N - k), non-business
  days taking the previous fixing. From that start on, each SR3 contract's rate R as a flat daily
  rate f with (1 + f / 360)^D = 1 + R D / 360 over its D-day period. Forward over the bill's life
  F = (prod over d in [t, m) of (1 + f_d / 360) - 1) x 360 / n. Any uncovered day: no spread.
- E5-3 Spread_bp = 100 x (MMY(buy_px_t) - F), on every bill-day with 14 <= n <= 400 (the z history
  and the exit test may lie outside 90-185 days).
- E5-4 z = (spread - mean) / sd over the bill's own last 60 spread observations including t
  (exactly 60 needed, sd ddof 1); "6 bp above its mean" uses the same mean.
- E5-5 Net issuance: accepted amounts of bill auctions (CMBs included) issued in (t - 28 d, t] with
  results by 13:00 t, minus the amounts (every auction of the CUSIP issued before maturity) of bills
  maturing in (t - 28 d, t]. Must be > 0.
- E5-6 Entry: z >= 1.75, gap >= 6 bp, net issuance > 0, no open trade in the bill; ranked by z
  descending, at most three new entries a day; re-entry allowed the session after an exit.
- E5-7 Hedge: short every SR3 quarterly contract whose reference period overlaps [t, m): contract k
  gets 3,000 x (n_k / n) / (25 x u_k / D_k) contracts (n_k overlap days, u_k unfixed days at t, D_k
  period length), so the strip carries 3k DV01 to a parallel shift of daily forwards. Held fixed to
  exit. Each contract needs a settlement on t; marks are the last CME settlement at or before each
  session; P&L = contracts x USD 25 x rate change in bp.
- E5-8 Exit: the first session j > t whose 13:00 z (E5-4) has |z| <= 0.25, else t + 20 sessions;
  then R4.

E6 CMB-1
- E6-1 Event: every bill auction with an issue date in the window whose term is not a regular
  N-week term (4, 8, 13, 17, 26, 52) or that is flagged ``cash_management_bill``. Entry session =
  the issue date (for a new CUSIP its first FedInvest session; for a CMB reopening an outstanding
  CUSIP, the first session of the new tranche). New and reopened CUSIPs are reported apart as a
  diagnostic.
- E6-2 Entry at the issue date's ``eod_px`` (R4, no early close); at most one open trade per CUSIP.
- E6-3 Exit: min(entry + 10 sessions, the session two sessions before the maturity session); at
  least one session held; R4 fallback only on sessions before the maturity session.
- E6-4 Hedge: among bills whose first auction was a regular-term non-CMB auction, a different CUSIP
  with a ``buy_px`` on the entry day and a maturity at least two sessions after the CMB's latest
  possible exit, the one with maturity nearest the CMB's (ties: earlier maturity, then CUSIP);
  shorted at the entry ``eod_px`` at 3k DV01 against general collateral (R5); if its entry price
  fails R4 the trade is not entered. Daily marks per R4; closed on the CMB's exit session.
- E6-5 Costs: four desk-v1 orders (R7).
"""

import hashlib
import json
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from ustalpha.cashrv.cards import se_floor
from ustalpha.cashrv.financing import financing_fractions, read_rates
from ustalpha.cashrv.marks import read_futures_marks
from ustalpha.cashrv.windows import (
    EARLY_CLOSES,
    development_holidays,
    ny_clock,
    read_cash_prices,
    settle_days,
)
from ustalpha.config import DATA_DIR
from ustalpha.data import cash
from ustalpha.data.stir_strip import STRIP_PATH, read_stir_strip
from ustalpha.eval import desk_cost

type FloatArray = NDArray[np.float64]
type ArrayLikeF = float | Sequence[float] | FloatArray | pd.Series | pd.DataFrame

HERE: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
SAMPLE: Final = "development"
DEV_START: Final = date(2018, 1, 2)
DEV_END: Final = date(2020, 12, 31)
READ_END: Final = date(2021, 1, 1)  # exclusive
SPRING: Final = (date(2020, 3, 1), date(2020, 4, 30))
DV01_USD: Final = desk_cost.DECISION_K * 1_000
SR3_USD_PER_BP: Final = 25.0
FEE_PER_ORDER_USD: Final = 1.25
COST_BUCKET: Final = "UST2YR"
REGULAR_WEEKS: Final = frozenset({4, 8, 13, 17, 26, 52})
SPIKE_BP: Final = 10.0
SPIKE_STEPS: Final = 3
DECISION_HOUR: Final = 13
# E5
SPREAD_MIN_DAYS: Final = 14
SPREAD_MAX_DAYS: Final = 400
ENTRY_MIN_DAYS: Final = 90
ENTRY_MAX_DAYS: Final = 185
REOPEN_DAYS: Final = 28
ISSUANCE_DAYS: Final = 28
Z_WINDOW: Final = 60
Z_ENTRY: Final = 1.75
GAP_BP: Final = 6.0
Z_EXIT: Final = 0.25
MAX_HOLD: Final = 20
MAX_PER_DAY: Final = 3
# E6
CMB_HOLD: Final = 10
CMB_BUFFER: Final = 2
# stress
STRESS_DESK: Final = 2.0
STRESS_TICKS: Final = 1.5
STRESS_FUND_BP: Final = 10.0
BP_PER_NIGHT: Final = 1 / 3_600_000  # 1 bp a year, one ACT/360 night, as a fraction
CARD_E5: Final = "BILLSR3-1/H1/z175"
CARD_E6: Final = "CMB-1/H1/issue10"
COST_IDS: Final = {CARD_E5: "desk-v1+tick-v1", CARD_E6: "desk-v1"}
_WEEKS = re.compile(r"^(\d+)-Week$")


# ------------------------------------------------------------------ pure bill arithmetic


def mmy_pct(price: ArrayLikeF, days: ArrayLikeF) -> FloatArray:
    """Money-market (ACT/360 simple) yield in percent of a bill price per 100 with n days left."""
    p = np.asarray(price, dtype=float)
    n = np.asarray(days, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = 100.0 * (100.0 / p - 1.0) * 360.0 / n
    return np.where((n > 0) & (p > 0), out, np.nan)


def bill_dv01_per100(price: ArrayLikeF, days: ArrayLikeF) -> FloatArray:
    """Price change per 100 par for one bp of money-market yield: P^2 n / 36,000 x 1e-4."""
    p = np.asarray(price, dtype=float)
    n = np.asarray(days, dtype=float)
    return p * p * n / 36_000.0 * 1e-4


def term_daily_rate_pct(rate_pct: float, days: int) -> float:
    """Flat daily simple rate f (percent) with (1 + f / 360)^D = 1 + R D / 360."""
    return 36_000.0 * ((1.0 + rate_pct / 36_000.0 * days) ** (1.0 / days) - 1.0)


def remaining_average_pct(
    average_pct: float, month_days: int, realized_pct: Sequence[float]
) -> float:
    """Average rate of a month's unfixed days from its full-month average and realized days."""
    k = len(realized_pct)
    if k >= month_days:
        msg = "no unfixed days left in the month"
        raise ValueError(msg)
    return (average_pct * month_days - math.fsum(realized_pct)) / (month_days - k)


def daily_forward_rates(
    *,
    start: date,
    n_days: int,
    session: date,
    sr3: pd.DataFrame,
    sr1: pd.DataFrame,
    realized: pd.Series,
) -> FloatArray:
    """Daily forward SOFR (percent, simple ACT/360) for calendar days ``start + 0..n_days-1``.

    Args:
        start: first calendar day (the decision day t).
        n_days: number of days.
        session: the strip's CME session s (< t); contracts are classified as of s.
        sr3: one row per SR3 quarterly contract marked at s (``reference_start``,
            ``reference_end``, ``rate_pct``).
        sr1: one row per SR1 contract marked at s (same columns; month periods).
        realized: SOFR fixings in percent by calendar day (non-business days carry the previous
            fixing), known by the decision time; only days before ``session`` are used.

    Returns:
        Rates in percent; NaN on any day the strip does not cover (E5-2).
    """
    out = np.full(n_days, np.nan)
    fwd = sr3.loc[sr3["reference_start"] > session]
    if fwd.empty:
        return out
    first_fwd = min(fwd["reference_start"])
    for row in fwd.itertuples(index=False):
        a, b = row.reference_start, row.reference_end
        length = (b - a).days
        lo, hi = max(0, (a - start).days), min(n_days, (b - start).days)
        if hi > lo:
            out[lo:hi] = term_daily_rate_pct(float(row.rate_pct), length)
    stub_end = min(n_days, (first_fwd - start).days)
    for row in sr1.itertuples(index=False):
        a, b = row.reference_start, row.reference_end
        lo, hi = max(0, (a - start).days), min(stub_end, (b - start).days)
        if hi <= lo:
            continue
        rate = float(row.rate_pct)
        if a <= session < b:
            days = [a + timedelta(days=i) for i in range((session - a).days)]
            fixings = realized.reindex(days).to_numpy(dtype=float)
            if not np.isfinite(fixings).all():
                continue  # realized SOFR unknown: the stub stays uncovered
            rate = remaining_average_pct(rate, (b - a).days, list(fixings))
        out[lo:hi] = rate
    return out


def compounded_forward_pct(rates_pct: FloatArray, days: ArrayLikeF) -> FloatArray:
    """Compounded ACT/360 simple rate (percent) over the first n days of a daily rate path."""
    cum = np.concatenate([[0.0], np.cumsum(np.log1p(np.asarray(rates_pct) / 36_000.0))])
    n = np.asarray(days, dtype=np.int64)
    ok = (n > 0) & (n < len(cum))
    out = np.full(n.shape, np.nan)
    out[ok] = np.expm1(cum[n[ok]]) * 36_000.0 / n[ok]
    return out


def sr3_hedge_contracts(
    *, start: date, maturity: date, contracts: pd.DataFrame, dv01_usd: float = DV01_USD
) -> dict[str, float]:
    """Short SR3 contracts per key that carry ``dv01_usd`` to a parallel daily-forward shift (E5-7).

    ``contracts`` has ``contract_key``, ``reference_start``, ``reference_end``. Contract k covers
    n_k of the bill's n days; its unfixed days at ``start`` are u_k of D_k, so one contract moves
    USD 25 x u_k / D_k per bp. Raises if the contracts do not cover the bill's life.
    """
    n = (maturity - start).days
    out: dict[str, float] = {}
    covered = 0
    for row in contracts.itertuples(index=False):
        a, b = row.reference_start, row.reference_end
        overlap = (min(b, maturity) - max(a, start)).days
        if overlap <= 0:
            continue
        length = (b - a).days
        unfixed = (b - max(a, start)).days
        out[str(row.contract_key)] = dv01_usd * (overlap / n) / (SR3_USD_PER_BP * unfixed / length)
        covered += overlap
    if covered != n:
        msg = f"SR3 contracts cover {covered} of {n} days"
        raise ValueError(msg)
    return out


# ------------------------------------------------------------------ pure auction logic


def is_regular_term(term: str) -> bool:
    """A regular bill term: N-Week with N in 4, 8, 13, 17, 26, 52."""
    hit = _WEEKS.match(str(term).strip())
    return bool(hit) and int(hit.group(1)) in REGULAR_WEEKS


def cmb_events(auctions: pd.DataFrame) -> pd.DataFrame:
    """Cash-management bill auctions (E6-1); ``new_cusip`` = no earlier auction of the CUSIP."""
    bills = auctions.loc[auctions["security_type"].eq("bill")].sort_values(
        ["cusip", "auction_date"], kind="stable"
    )
    first = bills.groupby("cusip")["auction_date"].transform("min")
    flagged = bills["cash_management_bill"].fillna(False).astype(bool)
    irregular = ~bills["security_term"].map(is_regular_term).astype(bool)
    events = bills.loc[flagged | irregular]
    return events.assign(new_cusip=events["auction_date"].eq(first.loc[events.index]))


def regular_cusips(auctions: pd.DataFrame) -> frozenset[str]:
    """Bills whose first auction was a regular-term, non-CMB auction (E6-4 hedge universe)."""
    bills = auctions.loc[auctions["security_type"].eq("bill")].sort_values(
        ["cusip", "auction_date"], kind="stable"
    )
    first = bills.groupby("cusip").head(1)
    regular = first["security_term"].map(is_regular_term).astype(bool) & ~first[
        "cash_management_bill"
    ].fillna(False).astype(bool)
    return frozenset(first.loc[regular, "cusip"].astype(str))


def reopening_exclusions(auctions: pd.DataFrame) -> dict[str, list[date]]:
    """26-week reopening issue dates of CUSIPs first issued as 52-week bills (E5-1)."""
    bills = auctions.loc[auctions["security_type"].eq("bill")]
    fifty_two = set(bills.loc[bills["original_security_term"].eq("52-Week"), "cusip"])
    reopen = bills.loc[
        bills["cusip"].isin(fifty_two)
        & bills["security_term"].eq("26-Week")
        & bills["reopening"].fillna(False).astype(bool)
    ]
    out: dict[str, list[date]] = {}
    for cusip, day in zip(reopen["cusip"], reopen["issue_date"], strict=True):
        out.setdefault(str(cusip), []).append(pd.Timestamp(day).date())
    return out


def net_issuance_usd(auctions: pd.DataFrame, days: Sequence[date]) -> pd.Series:
    """Bills issued minus bills matured over (t - 28 d, t], from results known by 13:00 t (E5-5)."""
    bills = auctions.loc[auctions["security_type"].eq("bill")].copy()
    bills["issue"] = pd.to_datetime(bills["issue_date"]).dt.date
    bills["mat"] = pd.to_datetime(bills["maturity"]).dt.date
    amount = bills["total_accepted_usd"].astype(float).fillna(0.0)
    outstanding = (
        bills.assign(amount=amount)
        .loc[lambda f: f["issue"] < f["mat"]]
        .groupby(["cusip", "mat"])["amount"]
        .sum()
    )
    decisions = ny_clock(days, DECISION_HOUR)
    known_at = pd.to_datetime(bills["results_at_utc"], utc=True)
    out = []
    for day, cutoff in zip(days, decisions, strict=True):
        lo = day - timedelta(days=ISSUANCE_DAYS)
        issued = bills["issue"].gt(lo) & bills["issue"].le(day) & known_at.le(cutoff)
        mats = outstanding.loc[[lo < m <= day for m in outstanding.index.get_level_values("mat")]]
        out.append(float(amount.loc[issued].sum()) - float(mats.sum()))
    return pd.Series(out, index=pd.Index(days), dtype=float)


def rolling_z(spread: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per-bill z and mean over its own last 60 observations including today (E5-4)."""
    zs, means = {}, {}
    for cusip in spread.columns:
        s = spread[cusip].dropna()
        roll = s.rolling(Z_WINDOW, min_periods=Z_WINDOW)
        m, sd = roll.mean(), roll.std(ddof=1)
        zs[cusip] = ((s - m) / sd).where(sd > 0)
        means[cusip] = m
    z = pd.DataFrame(zs).reindex(index=spread.index, columns=spread.columns)
    mean = pd.DataFrame(means).reindex(index=spread.index, columns=spread.columns)
    return z, mean


def resolve_exit(
    scheduled: int, usable: NDArray[np.bool_], early: NDArray[np.bool_], limit: int
) -> int:
    """Exit session index per R4: early close moves on, then up to three spike steps (forced)."""
    i = min(scheduled, limit)
    while i < limit and early[i]:
        i += 1
    for k in range(i, min(i + SPIKE_STEPS, limit) + 1):
        if usable[k]:
            return k
    return min(i + SPIKE_STEPS, limit)


# ------------------------------------------------------------------ data


@dataclass(frozen=True, slots=True, kw_only=True)
class Panel:
    """Bill prices, usability, days to maturity and financing on the FedInvest calendar."""

    sessions: tuple[date, ...]
    buy: pd.DataFrame
    eod: pd.DataFrame
    days_left: pd.DataFrame
    days_eod: pd.DataFrame
    usable: pd.DataFrame
    maturity: pd.Series
    gc: FloatArray
    sofr_nights: FloatArray
    early: NDArray[np.bool_]


@dataclass(frozen=True, slots=True, kw_only=True)
class Strip:
    """SR3 and SR1 settlements (rate percent), ticks, availability and contract terms."""

    sr3_rate: pd.DataFrame
    sr3_tick: pd.DataFrame
    sr3_terms: pd.DataFrame
    sr1_rate: pd.DataFrame
    sr1_terms: pd.DataFrame
    available: pd.Series


def _read_auctions() -> pd.DataFrame:
    path = cash.SECURITIES_DIR / "auctions.parquet"
    out = pd.read_parquet(path, filters=[("auction_date", "<=", pd.Timestamp(DEV_END))])
    if pd.to_datetime(out["auction_date"]).max().date() > DEV_END:
        msg = "auction read past the development end"
        raise AssertionError(msg)
    return out


def _read_panel(*, eod_t_plus_one: bool = True) -> tuple[Panel, pd.DataFrame]:
    prices = read_cash_prices(sample=SAMPLE)
    sessions = tuple(sorted(pd.DatetimeIndex(prices["date"].unique()).date))
    bills = prices.loc[prices["security_type"].eq("bill")].assign(
        date=lambda f: pd.DatetimeIndex(f["date"]).date
    )
    decision = ny_clock(bills["date"], DECISION_HOUR)
    if (pd.DatetimeIndex(bills["buy_sell_available_at"]) > decision).any():
        msg = "a buy_px is released after the 13:00 decision"
        raise AssertionError(msg)
    idx = pd.Index(sessions)
    buy = bills.pivot_table(index="date", columns="cusip", values="buy_px", aggfunc="first")
    buy = buy.reindex(idx)
    eod = bills.pivot_table(index="date", columns="cusip", values="eod_px", aggfunc="first")
    eod = eod.reindex(index=idx, columns=buy.columns)
    maturity = bills.groupby("cusip")["maturity"].first().reindex(buy.columns)
    mat = pd.DatetimeIndex(maturity).to_numpy(dtype="datetime64[D]")
    day = np.asarray(sessions, dtype="datetime64[D]")
    days_left = pd.DataFrame(
        (mat[None, :] - day[:, None]).astype(np.int64), index=idx, columns=buy.columns
    )
    settles = settle_days(sessions, development_holidays())
    lag = (settles.to_numpy(dtype="datetime64[D]") - day).astype(np.int64)
    days_eod = days_left.sub(lag if eod_t_plus_one else 0 * lag, axis=0)
    gap = 100 * (mmy_pct(eod, days_eod) - mmy_pct(buy, days_left))
    usable = pd.DataFrame(
        np.isfinite(gap) & (np.abs(gap) <= SPIKE_BP + 1e-9), index=idx, columns=buy.columns
    )
    fin = financing_fractions(read_rates(sample=SAMPLE), list(sessions), list(settles.date))
    panel = Panel(
        sessions=sessions,
        buy=buy,
        eod=eod,
        days_left=days_left,
        days_eod=days_eod,
        usable=usable,
        maturity=pd.Series(pd.DatetimeIndex(maturity).date, index=buy.columns),
        gc=fin.fractions["gc_fraction"].to_numpy(dtype=float),
        sofr_nights=fin.fractions["sofr_per_bp_fraction"].to_numpy(dtype=float) / BP_PER_NIGHT,
        early=np.asarray([d in EARLY_CLOSES for d in sessions]),
    )
    return panel, prices


def _read_strip_root(root: str, scratch: Path) -> pd.DataFrame:
    view = scratch / f"root={root}"
    for year in (2018, 2019, 2020):
        target = view / f"year={year}"
        target.mkdir(parents=True)
        source = STRIP_PATH / f"root={root}" / f"year={year}" / "part.parquet"
        (target / "part.parquet").symlink_to(source.resolve())
    out = read_stir_strip(root, "2018-01-01", READ_END, path=scratch)
    return out.loc[out["rate_pct"].notna()]


def _read_strip() -> Strip:
    with TemporaryDirectory() as temp:
        sr3 = _read_strip_root("SR3", Path(temp))
        sr1 = _read_strip_root("SR1", Path(temp))
    sr3 = sr3.loc[sr3["family"].eq("quarterly")]
    terms_cols = ["contract_key", "reference_start", "reference_end", "last_trade_date"]

    def terms(frame: pd.DataFrame) -> pd.DataFrame:
        return frame[terms_cols].drop_duplicates("contract_key").set_index("contract_key")

    def wide(frame: pd.DataFrame, col: str) -> pd.DataFrame:
        return frame.pivot_table(
            index="trade_date", columns="contract_key", values=col, aggfunc="first"
        ).sort_index()

    avail = pd.concat([sr3, sr1]).groupby("trade_date")["available_at"].max().sort_index()
    return Strip(
        sr3_rate=wide(sr3, "rate_pct"),
        sr3_tick=wide(sr3, "tick_px"),
        sr3_terms=terms(sr3),
        sr1_rate=wide(sr1, "rate_pct"),
        sr1_terms=terms(sr1),
        available=avail,
    )


def _realized_sofr() -> pd.DataFrame:
    rates = read_rates(sample=SAMPLE)
    sofr = rates.loc[rates["rate_type"].eq("SOFR")].sort_values("date")
    days = pd.DatetimeIndex(sofr["date"]).tz_convert(None).date
    grid = pd.date_range(min(days), DEV_END, freq="D").date
    frame = pd.DataFrame(
        {
            "rate_pct": sofr["rate_pct"].to_numpy(float),
            "available_at": sofr["available_at"].to_numpy(),
        },
        index=pd.Index(days),
    )
    return frame.reindex(grid).ffill(limit=4)


# ------------------------------------------------------------------ E5 signal


@dataclass(frozen=True, slots=True, kw_only=True)
class Signal:
    """E5 spread, z, mean, net issuance and strip sessions on the panel calendar."""

    spread: pd.DataFrame
    z: pd.DataFrame
    mean: pd.DataFrame
    issuance: pd.Series
    strip_session: pd.Series


def strip_session_for(day: date, available: pd.Series) -> date | None:
    """Latest CME session before ``day`` whose snapshot is public by 13:00 New York on ``day``."""
    cutoff = ny_clock([day], DECISION_HOUR)[0]
    ok = available.loc[(available.index < day) & (available <= cutoff)]
    return None if ok.empty else ok.index[-1]


def _forward_for(day: date, s: date, strip: Strip, realized: pd.DataFrame) -> FloatArray:
    cutoff = ny_clock([day], DECISION_HOUR)[0]
    known = realized.loc[realized["available_at"] <= cutoff, "rate_pct"]

    def rows(rate: pd.DataFrame, terms: pd.DataFrame) -> pd.DataFrame:
        r = rate.loc[s].dropna()
        return terms.reindex(r.index).assign(rate_pct=r.to_numpy())

    return daily_forward_rates(
        start=day,
        n_days=SPREAD_MAX_DAYS + 1,
        session=s,
        sr3=rows(strip.sr3_rate, strip.sr3_terms),
        sr1=rows(strip.sr1_rate, strip.sr1_terms),
        realized=known,
    )


def build_signal(panel: Panel, strip: Strip, auctions: pd.DataFrame) -> Signal:
    """Spread_bp per bill-day (E5-2, E5-3), its rolling z (E5-4) and net issuance (E5-5)."""
    realized = _realized_sofr()
    spread = pd.DataFrame(np.nan, index=panel.buy.index, columns=panel.buy.columns)
    sessions: dict[date, date | None] = {}
    for i, day in enumerate(panel.sessions):
        s = strip_session_for(day, strip.available)
        sessions[day] = s
        if s is None or s not in strip.sr3_rate.index or s not in strip.sr1_rate.index:
            continue
        n = panel.days_left.iloc[i].to_numpy()
        buy = panel.buy.iloc[i].to_numpy(dtype=float)
        keep = np.isfinite(buy) & (n >= SPREAD_MIN_DAYS) & (n <= SPREAD_MAX_DAYS)
        if not keep.any():
            continue
        fwd = compounded_forward_pct(_forward_for(day, s, strip, realized), n[keep])
        row = np.full(len(n), np.nan)
        row[keep] = 100 * (mmy_pct(buy[keep], n[keep]) - fwd)
        spread.iloc[i] = row
    z, mean = rolling_z(spread)
    return Signal(
        spread=spread,
        z=z,
        mean=mean,
        issuance=net_issuance_usd(auctions, panel.sessions),
        strip_session=pd.Series(sessions),
    )


# ------------------------------------------------------------------ trade plans


@dataclass(frozen=True, slots=True, kw_only=True)
class Plan:
    """One trade: main bill, hedge (SR3 contract counts or a short bill), entry and exit indices."""

    card: str
    cusip: str
    entry: int
    exit: int
    scheduled: int
    hedge_bill: str = ""
    sr3: tuple[tuple[str, float], ...] = ()
    tag: str = ""


def _sr3_terms_at(strip: Strip, day: date, maturity: date) -> pd.DataFrame | None:
    terms = strip.sr3_terms.reset_index()
    use = terms.loc[(terms["reference_end"] > day) & (terms["reference_start"] < maturity)]
    if day not in strip.sr3_rate.index:
        return None
    marked = strip.sr3_rate.loc[day].reindex(use["contract_key"])
    return None if marked.isna().any() else use


def _e5_hedge(strip: Strip, day: date, maturity: date) -> tuple[tuple[str, float], ...] | None:
    use = _sr3_terms_at(strip, day, maturity)
    if use is None:
        return None
    try:
        legs = sr3_hedge_contracts(start=day, maturity=maturity, contracts=use)
    except ValueError:
        return None
    return tuple(legs.items())


def _e5_exit(panel: Panel, sig: Signal, cusip: str, entry: int) -> tuple[int, int, str]:
    z = sig.z[cusip].to_numpy(dtype=float)
    scheduled, tag = entry + MAX_HOLD, "time"
    for j in range(entry + 1, entry + MAX_HOLD + 1):
        if np.isfinite(z[j]) and abs(z[j]) <= Z_EXIT:
            scheduled, tag = j, "z"
            break
    usable = panel.usable[cusip].to_numpy(dtype=bool)
    last = len(panel.sessions) - 1
    return resolve_exit(scheduled, usable, panel.early, last), scheduled, tag


def plan_e5(
    panel: Panel, sig: Signal, strip: Strip, auctions: pd.DataFrame
) -> tuple[list[Plan], dict[str, int]]:
    """E5-6..E5-8 trade list, with counts of candidates and skips."""
    excl = reopening_exclusions(auctions)
    last = len(panel.sessions) - 1
    open_until: dict[str, int] = {}
    plans: list[Plan] = []
    counts = {"signal_bill_days": 0, "capped_by_three": 0, "open_already": 0, "early_close": 0,
              "spike_or_price": 0, "no_sr3": 0, "window_end": 0}  # fmt: skip
    for i, day in enumerate(panel.sessions):
        if sig.issuance.iloc[i] <= 0:
            continue
        n = panel.days_left.iloc[i]
        z, gap = sig.z.iloc[i], sig.spread.iloc[i] - sig.mean.iloc[i]
        ok = (n >= ENTRY_MIN_DAYS) & (n <= ENTRY_MAX_DAYS) & (z >= Z_ENTRY) & (gap >= GAP_BP)
        names = [
            c for c in z.index[ok.to_numpy()]
            if not any(abs((day - r).days) <= REOPEN_DAYS for r in excl.get(str(c), []))
        ]  # fmt: skip
        counts["signal_bill_days"] += len(names)
        free = []
        for c in sorted(names, key=lambda c: (-z[c], c)):
            if open_until.get(c, -1) >= i:
                counts["open_already"] += 1
            else:
                free.append(c)
        counts["capped_by_three"] += max(0, len(free) - MAX_PER_DAY)
        for c in free[:MAX_PER_DAY]:
            if panel.early[i]:
                counts["early_close"] += 1
            elif i + MAX_HOLD + 1 + SPIKE_STEPS > last:
                counts["window_end"] += 1
            elif not panel.usable[c].iloc[i]:
                counts["spike_or_price"] += 1
            elif (legs := _e5_hedge(strip, day, panel.maturity[c])) is None:
                counts["no_sr3"] += 1
            else:
                exit_i, sched, tag = _e5_exit(panel, sig, c, i)
                plans.append(Plan(card=CARD_E5, cusip=c, entry=i, exit=exit_i, scheduled=sched,
                                  sr3=legs, tag=tag))  # fmt: skip
                open_until[c] = exit_i
    return plans, counts


def _session_index(sessions: Sequence[date], day: date) -> int:
    return int(np.searchsorted(np.asarray(sessions, dtype="datetime64[D]"), np.datetime64(day)))


def _cmb_hedge(
    panel: Panel, regular: frozenset[str], cusip: str, i: int, latest: int
) -> str | None:
    buy = panel.buy.iloc[i]
    target = panel.maturity[cusip]
    floor_day = panel.sessions[min(latest + CMB_BUFFER, len(panel.sessions) - 1)]
    pool = [
        c for c in buy.index[buy.notna().to_numpy()]
        if c != cusip and c in regular and panel.maturity[c] >= floor_day
    ]  # fmt: skip
    if not pool:
        return None
    return min(pool, key=lambda c: (abs((panel.maturity[c] - target).days), panel.maturity[c], c))


def plan_e6(panel: Panel, auctions: pd.DataFrame) -> tuple[list[Plan], dict[str, int]]:
    """E6-1..E6-4 trade list, with counts of events and skips."""
    events = cmb_events(auctions)
    issue = pd.to_datetime(events["issue_date"]).dt.date
    events = events.loc[(issue >= DEV_START) & (issue <= DEV_END)].assign(issue=issue)
    events = events.sort_values(["issue", "cusip"], kind="stable")
    regular = regular_cusips(auctions)
    open_until: dict[str, int] = {}
    plans: list[Plan] = []
    counts = {"events": len(events), "new_cusip_events": int(events["new_cusip"].sum()),
              "not_a_session": 0, "open_already": 0, "early_close": 0, "too_short": 0,
              "spike_or_price": 0, "no_hedge": 0, "hedge_spike": 0}  # fmt: skip
    for ev in events.itertuples(index=False):
        c, day = str(ev.cusip), ev.issue
        i = _session_index(panel.sessions, day)
        if i >= len(panel.sessions) or panel.sessions[i] != day or c not in panel.eod.columns:
            counts["not_a_session"] += 1
            continue
        mat_i = _session_index(panel.sessions, panel.maturity[c])
        sched = min(i + CMB_HOLD, mat_i - CMB_BUFFER)
        latest = min(sched + 1 + SPIKE_STEPS, mat_i - 1)
        if open_until.get(c, -1) >= i:
            counts["open_already"] += 1
        elif panel.early[i]:
            counts["early_close"] += 1
        elif sched <= i or latest > len(panel.sessions) - 1:
            counts["too_short"] += 1
        elif not panel.usable[c].iloc[i]:
            counts["spike_or_price"] += 1
        elif (hedge := _cmb_hedge(panel, regular, c, i, latest)) is None:
            counts["no_hedge"] += 1
        elif not panel.usable[hedge].iloc[i]:
            counts["hedge_spike"] += 1
        else:
            usable = panel.usable[c].to_numpy(dtype=bool)
            exit_i = resolve_exit(sched, usable, panel.early, mat_i - 1)
            tag = "new" if ev.new_cusip else "reopened"
            plans.append(Plan(card=CARD_E6, cusip=c, entry=i, exit=exit_i, scheduled=sched,
                              hedge_bill=hedge, tag=tag))  # fmt: skip
            open_until[c] = exit_i
    return plans, counts


def delayed(panel: Panel, strip: Strip, plans: Sequence[Plan]) -> list[Plan]:
    """The same trades entered one session later, scheduled exit one later, R4 again (R8)."""
    out = []
    last = len(panel.sessions) - 1
    for p in plans:
        i = p.entry + 1
        usable = panel.usable[p.cusip].to_numpy(dtype=bool)
        if i > last or panel.early[i] or not usable[i]:
            continue
        if p.card == CARD_E6:
            mat_i = _session_index(panel.sessions, panel.maturity[p.cusip])
            sched = min(p.scheduled + 1, mat_i - CMB_BUFFER)
            if sched <= i or not panel.usable[p.hedge_bill].iloc[i]:
                continue
            out.append(Plan(card=p.card, cusip=p.cusip, entry=i, scheduled=sched,
                            exit=resolve_exit(sched, usable, panel.early, mat_i - 1),
                            hedge_bill=p.hedge_bill, tag=p.tag))  # fmt: skip
            continue
        legs = _e5_hedge(strip, panel.sessions[i], panel.maturity[p.cusip])
        if legs is None:
            continue
        sched = p.scheduled + 1
        out.append(Plan(card=p.card, cusip=p.cusip, entry=i, scheduled=sched,
                        exit=resolve_exit(sched, usable, panel.early, last),
                        sr3=legs, tag=p.tag))  # fmt: skip
    return out


# ------------------------------------------------------------------ costs and P&L


@dataclass(frozen=True, slots=True, kw_only=True)
class Costs:
    """desk-v1 cash model (private parameters, never printed) and a count of clamped orders."""

    model: desk_cost.DeskCost
    clamped: list[int]

    def order_bp(self, size_k: float, multiplier: float = 1.0) -> float:
        """USD cost of one cash order of ``size_k`` (USD k DV01) in bp of the 3k entry DV01."""
        lo, hi = self.model.dv01_min_k, self.model.dv01_max_k
        if not lo <= size_k <= hi:
            self.clamped.append(1)
        bp = self.model.order_cost_bp(min(max(size_k, lo), hi))
        return multiplier * bp * size_k / desk_cost.DECISION_K


@dataclass(frozen=True, slots=True, kw_only=True)
class Booked:
    """Daily arrays of one trade from entry to exit (bp of the entry 3k DV01)."""

    plan: Plan
    cash: FloatArray
    hedge: FloatArray
    cost: FloatArray
    stress_cost: FloatArray
    stress_fund: FloatArray
    sym_fund: FloatArray
    half_tick_cost: FloatArray
    cash_cost: float
    hedge_cost: float

    @property
    def gross(self) -> FloatArray:
        """Gross daily P&L."""
        return self.cash + self.hedge

    @property
    def net(self) -> FloatArray:
        """Net daily P&L at the decision cost."""
        return self.gross - self.cost


def _bill_path(
    panel: Panel, cusip: str, a: int, b: int, side: int
) -> tuple[FloatArray, float, float, FloatArray]:
    """Daily bp of a long (+1) or short (-1) bill at 3k entry DV01; exit size k; nights."""
    eod = panel.eod[cusip].to_numpy(dtype=float)[a : b + 1]
    ok = panel.usable[cusip].to_numpy(dtype=bool)[a : b + 1].copy()
    ok[-1] = True
    px = pd.Series(np.where(ok, eod, np.nan)).ffill().to_numpy(dtype=float)
    n = panel.days_eod[cusip].to_numpy(dtype=float)
    dv01 = float(bill_dv01_per100(px[0], n[a]))
    gc = panel.gc[a : b + 1].copy()
    gc[0] = 0.0
    nights = panel.sofr_nights[a : b + 1].copy()
    nights[0] = 0.0
    if not (np.isfinite(px).all() and np.isfinite(gc).all() and dv01 > 0):
        msg = f"unpriced bill path {cusip} {panel.sessions[a]}..{panel.sessions[b]}"
        raise ValueError(msg)
    pnl = side * (np.r_[0.0, np.diff(px)] - px[0] * gc) / dv01
    exit_k = float(bill_dv01_per100(px[-1], n[b])) / dv01 * desk_cost.DECISION_K
    extra = px[0] * nights * BP_PER_NIGHT * STRESS_FUND_BP / dv01  # +10 bp, bp of entry DV01
    return pnl, exit_k, dv01, extra


def _sr3_on_sessions(strip: Strip, sessions: Sequence[date]) -> pd.DataFrame:
    idx = pd.Index(sessions)
    union = strip.sr3_rate.index.union(idx)
    return strip.sr3_rate.reindex(union).ffill().reindex(idx)


def book(panel: Panel, strip: Strip, sr3_marks: pd.DataFrame, costs: Costs, p: Plan) -> Booked:
    """Cost each order, then the daily P&L of both legs (R5-R7, E5-7, E6-4)."""
    a, b = p.entry, p.exit
    days = b - a + 1
    cost, stress, half = np.zeros(days), np.zeros(days), np.zeros(days)
    cash, exit_k, _, extra = _bill_path(panel, p.cusip, a, b, +1)
    cash_cost = costs.order_bp(desk_cost.DECISION_K) + costs.order_bp(exit_k)
    cost[0] += costs.order_bp(desk_cost.DECISION_K)
    cost[-1] += costs.order_bp(exit_k)
    stress[0] += costs.order_bp(desk_cost.DECISION_K, STRESS_DESK)
    stress[-1] += costs.order_bp(exit_k, STRESS_DESK)
    half[[0, -1]] = cost[[0, -1]]
    sym = extra.copy()
    hedge = np.zeros(days)
    hedge_cost = 0.0
    if p.hedge_bill:
        short, h_exit_k, _, h_extra = _bill_path(panel, p.hedge_bill, a, b, -1)
        hedge = short
        sym += h_extra
        entry_c, exit_c = costs.order_bp(desk_cost.DECISION_K), costs.order_bp(h_exit_k)
        hedge_cost = entry_c + exit_c
        cost[0] += entry_c
        cost[-1] += exit_c
        stress[0] += costs.order_bp(desk_cost.DECISION_K, STRESS_DESK)
        stress[-1] += costs.order_bp(h_exit_k, STRESS_DESK)
        half[0] += entry_c
        half[-1] += exit_c
    for key, contracts in p.sr3:
        rate = sr3_marks[key].to_numpy(dtype=float)[a : b + 1]
        hedge += contracts * SR3_USD_PER_BP * 100 * np.r_[0.0, np.diff(rate)] / DV01_USD
        for k, i in ((0, a), (-1, b)):
            day = panel.sessions[i]
            if k == -1 and strip.sr3_terms.loc[key, "last_trade_date"] < day:
                continue  # expired: cash-settled, no exit order
            tick = strip.sr3_tick[key].reindex([day]).iloc[0]
            if not np.isfinite(tick):
                tick = strip.sr3_tick[key].loc[: panel.sessions[a]].dropna().iloc[-1]
            tick_usd = float(tick) / 0.01 * SR3_USD_PER_BP
            one = contracts * (tick_usd + FEE_PER_ORDER_USD) / DV01_USD
            cost[k] += one
            stress[k] += contracts * (STRESS_TICKS * tick_usd + FEE_PER_ORDER_USD) / DV01_USD
            half[k] += contracts * (0.5 * tick_usd + FEE_PER_ORDER_USD) / DV01_USD
            hedge_cost += one
    if not np.isfinite(hedge).all():
        msg = f"unpriced hedge {p}"
        raise ValueError(msg)
    return Booked(plan=p, cash=cash, hedge=hedge, cost=cost, stress_cost=stress,
                  stress_fund=extra, sym_fund=sym, half_tick_cost=half,
                  cash_cost=cash_cost, hedge_cost=hedge_cost)  # fmt: skip


def round_trip_preview(
    panel: Panel, strip: Strip, costs: Costs, plans: Sequence[Plan]
) -> dict[str, float]:
    """Mean cost per trade split by leg, computed from the trade list before any return (R8)."""
    marks = _sr3_on_sessions(strip, panel.sessions)
    booked = [book(panel, strip, marks, costs, p) for p in plans]
    if not booked:
        return {"trades": 0}
    return {
        "trades": len(booked),
        "cash_leg_bp": float(np.mean([x.cash_cost for x in booked])),
        "hedge_leg_bp": float(np.mean([x.hedge_cost for x in booked])),
        "total_bp": float(np.mean([x.cost.sum() for x in booked])),
        "nominal_cash_rt_at_3k_bp": 2 * costs.order_bp(desk_cost.DECISION_K),
    }


# ------------------------------------------------------------------ statistics


def ledger(n_sessions: int, booked: Sequence[Booked], field_: str) -> FloatArray:
    """Daily sum over trades of one array (``gross``, ``net``, ``cost``...)."""
    out = np.zeros(n_sessions)
    for x in booked:
        out[x.plan.entry : x.plan.exit + 1] += getattr(x, field_)
    return out


def _years(sessions: Sequence[date]) -> NDArray[np.int64]:
    return np.asarray([d.year for d in sessions])


def gates(panel: Panel, booked: Sequence[Booked], late: Sequence[Booked]) -> dict[str, object]:
    """R8 gates and supporting numbers on the development daily ledger."""
    n = len(panel.sessions)
    net, gross = ledger(n, booked, "net"), ledger(n, booked, "gross")
    stress = gross - ledger(n, booked, "stress_cost") - ledger(n, booked, "stress_fund")
    for name, daily in (("net", net), ("gross", gross)):
        trade_sum = math.fsum(float(getattr(x, name).sum()) for x in booked)
        if not math.isclose(math.fsum(daily), trade_sum, rel_tol=0, abs_tol=1e-9):
            msg = f"daily and trade {name} do not conserve"
            raise AssertionError(msg)
    inf = se_floor(net)
    years = _years(panel.sessions)
    by_year = {int(y): float(net[years == y].sum()) for y in (2018, 2019, 2020)}
    day = np.asarray(panel.sessions, dtype="datetime64[D]")
    spring = (day >= np.datetime64(SPRING[0])) & (day <= np.datetime64(SPRING[1]))
    trades = len(booked)
    g = np.asarray([x.gross.sum() for x in booked])
    c = np.asarray([x.cost.sum() for x in booked])
    s1 = np.asarray([x.gross[1] if len(x.gross) > 1 else np.nan for x in booked])
    lg = np.asarray([x.gross.sum() for x in late])
    gross_mean = float(g.mean()) if trades else math.nan
    share = float(np.nanmean(s1)) / gross_mean if trades and gross_mean > 0 else math.nan
    out_gates = {
        "t_ge_2": bool(inf.mean_bp > 0 and inf.t >= 2.0),
        "regime": bool(sum(v > 0 for v in by_year.values()) >= 2 and net[~spring].sum() > 0),
        "gross_ge_3x_cost": bool(trades > 0 and gross_mean >= 3 * float(c.mean())),
        "delay_and_session_one": bool(
            len(lg) > 0 and lg.mean() > 0 and math.isfinite(share) and share <= 0.5
        ),
        "cost_stress": bool(stress.mean() > 0),
    }
    metrics = {
        "trades": trades,
        "underpowered": trades < 100,
        "sessions": n,
        "trade_sessions": int(sum(x.plan.exit - x.plan.entry + 1 for x in booked)),
        "open_sessions": len({i for x in booked for i in range(x.plan.entry, x.plan.exit + 1)}),
        "gross_bp_per_trade": gross_mean,
        "round_trip_bp_per_trade": float(c.mean()) if trades else math.nan,
        "net_bp_per_trade": float((g - c).mean()) if trades else math.nan,
        "gross_over_round_trip": gross_mean / float(c.mean())
        if trades and c.mean() > 0
        else math.nan,
        "hit_rate": float(((g - c) > 0).mean()) if trades else math.nan,
        "mean_hold_sessions": float(np.mean([x.plan.exit - x.plan.entry for x in booked]))
        if trades
        else math.nan,
        "net_daily_bp": inf.mean_bp,
        "net_daily_usd": inf.mean_bp * DV01_USD,
        "net_iid_se_bp": inf.iid_se_bp,
        "net_nw10_se_bp": inf.nw10_se_bp,
        "net_nw21_se_bp": inf.nw21_se_bp,
        "net_floor_se_bp": inf.se_bp,
        "net_daily_t": inf.t,
        "gross_daily_bp": float(gross.mean()),
        "gross_daily_t": se_floor(gross).t,
        "net_by_year_bp": by_year,
        "net_ex_mar_apr_2020_bp": float(net[~spring].sum()),
        "net_total_bp": float(net.sum()),
        "delayed_trades": len(lg),
        "delayed_gross_bp_per_trade": float(lg.mean()) if len(lg) else math.nan,
        "session1_gross_bp_per_trade": float(np.nanmean(s1)) if trades else math.nan,
        "session1_share": share,
        "stress_net_daily_bp": float(stress.mean()),
        "stress_net_bp_per_trade": float(stress.sum() / trades) if trades else math.nan,
    }
    return {"gates": out_gates, "metrics": metrics, "daily_net": net, "daily_gross": gross}


def _ols(y: FloatArray, x: FloatArray) -> tuple[float, FloatArray]:
    ok = np.isfinite(y) & np.isfinite(x)
    if ok.sum() < 10:
        return math.nan, y
    xm = np.c_[np.ones(ok.sum()), x[ok]]
    beta = np.linalg.lstsq(xm, y[ok], rcond=None)[0]
    resid = y.copy()
    resid[ok] = y[ok] - beta[1] * x[ok]
    return float(beta[1]), resid


def level_changes(sessions: Sequence[date]) -> dict[str, FloatArray]:
    """Daily yield changes (bp, + = up) of ZN and ZT 15:00-15:30 marks on the cash calendar."""
    marks = read_futures_marks(sample=SAMPLE, roots=("ZN", "ZT"))
    out = {}
    for root, m in marks.items():
        dy = -100 * (m["mark_px"] - m["prev_px"]) / m["dv01_bp"].shift(1)
        level = dy.fillna(0.0).cumsum()
        idx = pd.Index(sessions)
        lv = level.reindex(level.index.union(idx)).ffill().reindex(idx).to_numpy(dtype=float)
        out[root] = np.r_[np.nan, np.diff(lv)]
    return out


def diagnostics(
    panel: Panel,
    booked: Sequence[Booked],
    daily: Mapping[str, FloatArray],
    levels: Mapping[str, FloatArray],
) -> dict[str, object]:
    """PROCESS 2c items: exposure, concentration, regime table, leg split, cost variants."""
    n = len(panel.sessions)
    net, gross = daily["daily_net"], daily["daily_gross"]
    active = ledger(n, booked, "cost") != 0
    for x in booked:
        active[x.plan.entry : x.plan.exit + 1] = True
    out: dict[str, object] = {}
    for root, dy in levels.items():
        beta, _ = _ols(np.where(active, gross, np.nan), np.where(active, dy, np.nan))
        resid = np.where(active & np.isfinite(dy), net - beta * np.nan_to_num(dy), net)
        out[f"gross_beta_bp_per_bp_{root}"] = beta
        out[f"net_daily_t_level_residual_{root}"] = se_floor(resid).t
    trade_net = np.asarray([x.net.sum() for x in booked])
    total = float(net.sum())
    years = _years(panel.sessions)
    entry_year = np.asarray([panel.sessions[x.plan.entry].year for x in booked])
    out["best_day_share"] = float(net.max() / total) if total > 0 else math.nan
    out["best_trade_share"] = (
        float(trade_net.max() / total) if total > 0 and len(trade_net) else math.nan
    )
    k = max(1, len(trade_net) // 100)
    out["net_bp_per_trade_without_best_1pct"] = (
        float(np.sort(trade_net)[:-k].mean()) if len(trade_net) > k else math.nan
    )
    out["leave_one_year_out_net_daily_bp"] = {
        int(y): float(net[years != y].mean()) for y in (2018, 2019, 2020)
    }
    trade_gross = np.asarray([x.gross.sum() for x in booked])

    def year_mean(values: FloatArray, y: int) -> float:
        hit = entry_year == y
        return float(values[hit].mean()) if hit.any() else math.nan

    out["by_entry_year"] = {
        int(y): {
            "trades": int((entry_year == y).sum()),
            "gross_bp_per_trade": year_mean(trade_gross, y),
            "net_bp_per_trade": year_mean(trade_net, y),
        }
        for y in (2018, 2019, 2020)
    }
    out["cash_leg_gross_bp_per_trade"] = (
        float(np.mean([x.cash.sum() for x in booked])) if booked else math.nan
    )
    out["hedge_leg_gross_bp_per_trade"] = (
        float(np.mean([x.hedge.sum() for x in booked])) if booked else math.nan
    )
    cash_d, hedge_d = ledger(n, booked, "cash"), ledger(n, booked, "hedge")
    out["cash_hedge_daily_corr_active"] = (
        float(np.corrcoef(cash_d[active], hedge_d[active])[0, 1]) if active.sum() > 2 else math.nan
    )
    out["half_tick_net_daily_t"] = se_floor(gross - ledger(n, booked, "half_tick_cost")).t
    out["half_tick_net_bp_per_trade"] = (
        float(np.mean([(x.gross - x.half_tick_cost).sum() for x in booked])) if booked else math.nan
    )
    sym = gross - ledger(n, booked, "stress_cost") - ledger(n, booked, "sym_fund")
    out["stress_symmetric_funding_net_daily_bp"] = float(sym.mean())
    out["desk_only_stress_net_daily_bp"] = float((gross - ledger(n, booked, "stress_cost")).mean())
    out["funding_only_stress_net_daily_bp"] = float((net - ledger(n, booked, "stress_fund")).mean())
    return out


def spread_path(panel: Panel, sig: Signal, plans: Sequence[Plan]) -> dict[str, list[float]]:
    """E5 mechanism path: spread_bp(entry + k) - spread_bp(entry), k = -10..20 sessions."""
    ks = list(range(-10, MAX_HOLD + 1))
    rows = []
    for p in plans:
        s = sig.spread[p.cusip].to_numpy(dtype=float)
        base = s[p.entry]
        rows.append([s[p.entry + k] - base if 0 <= p.entry + k < len(s) else np.nan for k in ks])
    m = np.asarray(rows, dtype=float)
    if not len(m):
        return {}
    return {
        "k": [float(k) for k in ks],
        "mean_bp": [float(v) for v in np.nanmean(m, axis=0)],
        "p25_bp": [float(v) for v in np.nanpercentile(m, 25, axis=0)],
        "p75_bp": [float(v) for v in np.nanpercentile(m, 75, axis=0)],
        "n": [float(v) for v in np.isfinite(m).sum(axis=0)],
    }


def pnl_path(booked: Sequence[Booked], horizon: int) -> dict[str, list[float]]:
    """Mean cumulative gross bp per trade k sessions after entry (trades still open at k)."""
    if not booked:
        return {}
    mean, n = [], []
    for k in range(horizon + 1):
        vals = [float(x.gross[: k + 1].sum()) for x in booked if len(x.gross) > k]
        mean.append(float(np.mean(vals)) if vals else math.nan)
        n.append(float(len(vals)))
    return {"k": [float(k) for k in range(horizon + 1)], "mean_cum_gross_bp": mean, "n": n}


def fixed_hold_path(
    panel: Panel, strip: Strip, marks: pd.DataFrame, costs: Costs, plans: Sequence[Plan]
) -> dict[str, list[float]]:
    """E5 impulse: every entry held exactly 20 sessions (no z exit), mean cumulative gross."""
    last = len(panel.sessions) - 1
    fixed = [
        Plan(card=p.card, cusip=p.cusip, entry=p.entry, exit=min(p.entry + MAX_HOLD, last),
             scheduled=p.entry + MAX_HOLD, sr3=p.sr3, hedge_bill=p.hedge_bill)
        for p in plans
    ]  # fmt: skip
    return pnl_path([book(panel, strip, marks, costs, p) for p in fixed], MAX_HOLD)


def eom_correlation(sessions: Sequence[date], net: FloatArray) -> dict[str, float]:
    """Correlation of daily net with the EOM-1 ledger stream on common sessions (R8 book track)."""
    path = DATA_DIR / "book" / "v1" / "admission_streams.parquet"
    eom = pd.read_parquet(path, columns=["session_date", "net_bp", "sleeve"])
    eom = eom.loc[eom["sleeve"].eq("EOM-1")]
    day = pd.to_datetime(eom["session_date"]).dt.date
    eom = eom.assign(day=day).loc[(day >= DEV_START) & (day <= DEV_END)]
    series = eom.groupby("day")["net_bp"].sum()
    mine = pd.Series(net, index=pd.Index(sessions))
    common = mine.index.intersection(series.index)
    a, b = mine.reindex(common).to_numpy(float), series.reindex(common).to_numpy(float)
    corr = float(np.corrcoef(a, b)[0, 1]) if a.std() > 0 and b.std() > 0 else math.nan
    return {
        "corr": corr,
        "common_sessions": float(len(common)),
        "last_session": float(max(series.index).toordinal()),
    }


def book_track(g: Mapping[str, bool], t: float, corr: float) -> bool:
    """File rule: fails only on t, t >= 1.0, every other gate passed, |corr with EOM-1| < 0.3."""
    others = all(v for k, v in g.items() if k != "t_ge_2")
    return (not g["t_ge_2"]) and t >= 1.0 and others and abs(corr) < 0.3


def _code_hash() -> str:
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def _clean(obj: object) -> object:
    match obj:
        case dict():
            return {str(k): _clean(v) for k, v in obj.items()}
        case list() | tuple():
            return [_clean(v) for v in obj]
        case bool() | str() | None:
            return obj
        case float() | int() | np.floating | np.integer:
            v = float(obj)
            return v if math.isfinite(v) else None
        case _:
            return str(obj)


def metric_unit(name: str) -> str:
    """Unit label of a trials metric from its name."""
    if name.startswith("gate_") or name in {"underpowered", "book_track_flag"}:
        unit = "flag"
    elif name.endswith(("_t", "_t_ge_2")):
        unit = "t"
    elif name.endswith("_corr"):
        unit = "corr"
    elif name.endswith("_usd"):
        unit = "usd"
    elif any(w in name for w in ("share", "over", "hit_rate")):
        unit = "ratio"
    elif name in {"trades", "sessions", "trade_sessions", "open_sessions", "delayed_trades"}:
        unit = "count"
    elif "sessions" in name:
        unit = "sessions"
    else:
        unit = "bp"
    return unit


def trial_rows(card: str, res: Mapping[str, object], code: str) -> list[dict[str, object]]:
    """Rows for trials.jsonl: finite scalar metrics only."""
    metrics = res["metrics"]
    assert isinstance(metrics, dict)
    n = int(metrics["trades"])
    rows = []
    flat: dict[str, object] = {}
    for k, v in metrics.items():
        if isinstance(v, dict):
            flat.update({f"{k}_{kk}": vv for kk, vv in v.items()})
        else:
            flat[k] = v
    flat.update({f"gate_{k}": float(v) for k, v in dict(res["gates"]).items()})
    flat["book_track_flag"] = float(bool(res["book_track"]))
    flat["eom1_corr"] = res["eom1"]["corr"]
    for k, raw in flat.items():
        value = float(raw) if isinstance(raw, (bool, int, float)) else math.nan
        if not math.isfinite(value):
            continue
        rows.append({
            "candidate_id": card, "run_id": RUN_ID, "sample": SAMPLE, "metric": k,
            "value": round(value, 6), "unit": metric_unit(k), "n_obs": n,
            "cost_id": COST_IDS[card], "code": code, "status": "ok", "note": "",
        })  # fmt: skip
    return rows


def figures(sessions: Sequence[date], results: Mapping[str, Mapping[str, object]]) -> None:
    """Two aggregate figures: cumulative daily net per card; E5 spread path and E6 P&L path."""
    import matplotlib as mpl  # noqa: PLC0415 - plotting is optional and loaded last

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    x = pd.DatetimeIndex(list(sessions))
    fig, ax = plt.subplots(figsize=(8, 4))
    for card, res in results.items():
        net = np.asarray(res["daily_net"], dtype=float)
        ax.plot(x, np.cumsum(net) * DV01_USD / 1000, label=card)
    ax.set_title("L0 batch 20 (E5, E6): cumulative development net at USD 3k DV01")
    ax.set_xlabel("session")
    ax.set_ylabel("cumulative net, USD thousands")
    ax.legend()
    fig.tight_layout()
    fig.savefig(HERE / "fig1_cumulative_net.png", dpi=130)
    plt.close(fig)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    sp = results[CARD_E5]["diagnostics"]["spread_path"]
    if sp:
        axes[0].plot(sp["k"], sp["mean_bp"], label="mean")
        axes[0].fill_between(sp["k"], sp["p25_bp"], sp["p75_bp"], alpha=0.25, label="25-75%")
        axes[0].axvline(0, color="grey", lw=0.8)
    axes[0].set_title("E5: bill-SOFR spread around entry")
    axes[0].set_xlabel("sessions from entry")
    axes[0].set_ylabel("spread change, bp")
    axes[0].legend()
    for card, res in results.items():
        pp = res["diagnostics"]["pnl_path"]
        if pp:
            axes[1].plot(pp["k"], pp["mean_cum_gross_bp"], label=card)
    axes[1].axhline(0, color="grey", lw=0.8)
    axes[1].set_title("Mean cumulative gross after entry")
    axes[1].set_xlabel("sessions from entry")
    axes[1].set_ylabel("gross, bp of entry DV01")
    axes[1].legend()
    fig.tight_layout()
    fig.savefig(HERE / "fig2_paths.png", dpi=130)
    plt.close(fig)


def _card(
    panel: Panel,
    *,
    strip: Strip,
    marks: pd.DataFrame,
    costs: Costs,
    plans: Sequence[Plan],
    levels: Mapping[str, FloatArray],
) -> dict[str, object]:
    booked = [book(panel, strip, marks, costs, p) for p in plans]
    late = [book(panel, strip, marks, costs, p) for p in delayed(panel, strip, plans)]
    res = gates(panel, booked, late)
    diag = diagnostics(panel, booked, res, levels)
    tags = sorted({p.tag for p in plans})
    diag["by_tag"] = {
        t: {"trades": sum(p.tag == t for p in plans),
            "gross_bp_per_trade": float(
                np.mean([x.gross.sum() for x in booked if x.plan.tag == t])
            ),
            "net_bp_per_trade": float(np.mean([x.net.sum() for x in booked if x.plan.tag == t]))}
        for t in tags
    }  # fmt: skip
    res["diagnostics"] = diag
    res["booked"] = booked
    eom = eom_correlation(panel.sessions, res["daily_net"])
    res["eom1"] = eom
    m = res["metrics"]
    assert isinstance(m, dict)
    res["book_track"] = book_track(res["gates"], float(m["net_daily_t"]), eom["corr"])
    return res


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Inputs shared by both runs (no returns)."""

    auctions: pd.DataFrame
    strip: Strip
    levels: Mapping[str, FloatArray]


def run(inputs: Inputs, *, eod_t_plus_one: bool) -> dict[str, object]:
    """Plan, print round trips (before any return), then book and score both cards."""
    panel, prices = _read_panel(eod_t_plus_one=eod_t_plus_one)
    strip, auctions = inputs.strip, inputs.auctions
    costs = Costs(model=desk_cost.load()[COST_BUCKET], clamped=[])
    sig = build_signal(panel, strip, auctions)
    e5, e5_counts = plan_e5(panel, sig, strip, auctions)
    e6, e6_counts = plan_e6(panel, auctions)
    label = "decision (EOD T+1)" if eod_t_plus_one else "superseded first run (EOD T+0)"
    previews = {
        CARD_E5: round_trip_preview(panel, strip, costs, e5),
        CARD_E6: round_trip_preview(panel, strip, costs, e6),
    }
    print(f"[{label}] ROUND TRIPS before returns:", json.dumps(previews, indent=1))
    marks = _sr3_on_sessions(strip, panel.sessions)
    results = {
        CARD_E5: _card(
            panel, strip=strip, marks=marks, costs=costs, plans=e5, levels=inputs.levels
        ),
        CARD_E6: _card(
            panel, strip=strip, marks=marks, costs=costs, plans=e6, levels=inputs.levels
        ),
    }
    d5, d6 = results[CARD_E5]["diagnostics"], results[CARD_E6]["diagnostics"]
    assert isinstance(d5, dict)
    assert isinstance(d6, dict)
    d5["spread_path"] = spread_path(panel, sig, e5)
    d5["pnl_path"] = fixed_hold_path(panel, strip, marks, costs, e5)
    booked6 = results[CARD_E6]["booked"]
    assert isinstance(booked6, list)
    d6["pnl_path"] = pnl_path(booked6, CMB_HOLD)
    eligible = (panel.days_left >= ENTRY_MIN_DAYS) & (panel.days_left <= ENTRY_MAX_DAYS)
    plan_info = {
        CARD_E5: {
            "counts": e5_counts,
            "exit_reasons": {t: sum(p.tag == t for p in e5) for t in ("z", "time")},
            "net_issuance_positive_share": float((sig.issuance > 0).mean()),
            "spread_bill_days": int(np.isfinite(sig.spread.to_numpy()).sum()),
            "eligible_spread_bill_days": int(
                np.isfinite(sig.spread.where(eligible).to_numpy()).sum()
            ),
            "eligible_z_bill_days": int(np.isfinite(sig.z.where(eligible).to_numpy()).sum()),
            "first_spread_day": str(sig.spread.dropna(how="all").index.min()),
            "first_entry": str(panel.sessions[e5[0].entry]) if e5 else "",
            "spread_bp_p10_p50_p90_eligible": [
                float(v)
                for v in np.nanpercentile(sig.spread.where(eligible).to_numpy(), [10, 50, 90])
            ],
        },
        CARD_E6: {"counts": e6_counts},
    }
    return {
        "panel": panel,
        "prices_last": str(pd.Timestamp(prices["date"].max()).date()),
        "results": results,
        "plan_info": plan_info,
        "previews": previews,
        "clamped": len(costs.clamped),
    }


def _card_summary(res: Mapping[str, object], plan_info: object) -> dict[str, object]:
    return {
        "gates": res["gates"],
        "all_gates_pass": all(dict(res["gates"]).values()),
        "book_track_flag": res["book_track"],
        "eom1": res["eom1"],
        "metrics": res["metrics"],
        "diagnostics": res["diagnostics"],
        "plan": plan_info,
    }


def _last_read(decision: Mapping[str, object], inputs: Inputs) -> dict[str, str]:
    results = decision["results"]
    assert isinstance(results, dict)
    eom = results[CARD_E5]["eom1"]
    out = {
        "fedinvest_prices": str(decision["prices_last"]),
        "auctions": str(pd.Timestamp(inputs.auctions["auction_date"].max()).date()),
        "sr3_strip": str(max(inputs.strip.sr3_rate.index)),
        "sr1_strip": str(max(inputs.strip.sr1_rate.index)),
        "sofr_effr": str(pd.Timestamp(read_rates(sample=SAMPLE)["date"].max()).date()),
        "eom1_stream": str(date.fromordinal(int(eom["last_session"]))),
    }
    for k, v in out.items():
        if date.fromisoformat(v) > DEV_END:
            msg = f"{k} read past the development end: {v}"
            raise AssertionError(msg)
    out["zn_zt_marks"] = "<= 2020-12-31 (cash-lane reader refuses later dates)"
    return out


def main() -> None:
    """Run the decision and the superseded configuration, then write the outputs."""
    code = _code_hash()
    auctions, strip = _read_auctions(), _read_strip()
    sessions = tuple(
        sorted(pd.DatetimeIndex(read_cash_prices(sample=SAMPLE)["date"]).unique().date)
    )
    inputs = Inputs(auctions=auctions, strip=strip, levels=level_changes(sessions))
    decision = run(inputs, eod_t_plus_one=True)
    first = run(inputs, eod_t_plus_one=False)
    last_read = _last_read(decision, inputs)
    print("LAST DATE READ:", last_read)
    results, info = decision["results"], decision["plan_info"]
    old, old_info = first["results"], first["plan_info"]
    assert isinstance(results, dict)
    assert isinstance(info, dict)
    assert isinstance(old, dict)
    assert isinstance(old_info, dict)
    out: dict[str, object] = {
        "batch": "research/signals/L0/batch_2026-12-08_b20_flows.md",
        "run_id": RUN_ID,
        "sample": SAMPLE,
        "window": [str(DEV_START), str(DEV_END)],
        "code_sha256": code,
        "eod_bill_settlement": "T+1 (amendment R3a)",
        "last_date_read": last_read,
        "round_trips_bp_per_trade": decision["previews"],
        "cost_orders_clamped_to_fitted_range": decision["clamped"],
        "cards": {card: _card_summary(res, info[card]) for card, res in results.items()},
        "superseded_first_run": {
            "eod_bill_settlement": "T+0 (bug, see R3a)",
            "round_trips_bp_per_trade": first["previews"],
            "cards": {
                card: {"gates": res["gates"], "book_track_flag": res["book_track"],
                       "metrics": res["metrics"], "plan": old_info[card]}
                for card, res in old.items()
            },
        },
    }  # fmt: skip
    rows = [r for card, res in results.items() for r in trial_rows(card, res, code)]
    for card, res in old.items():
        for r in trial_rows(card, res, code):
            r["note"] = "superseded first run: bill eod_px read as T+0 (amendment R3a)"
            rows.append(r)
    (HERE / "results.json").write_text(json.dumps(_clean(out), indent=1) + "\n")
    with (HERE / "trials.jsonl").open("w") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    panel = decision["panel"]
    assert isinstance(panel, Panel)
    figures(panel.sessions, results)
    for card, res in results.items():
        brief = {"gates": res["gates"], "metrics": res["metrics"], "book_track": res["book_track"]}
        print(card, json.dumps(_clean(brief), indent=1))


if __name__ == "__main__":
    main()
