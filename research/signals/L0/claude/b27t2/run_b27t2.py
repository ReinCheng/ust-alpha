# ruff: noqa: E501, PLR0911, PLR0917, PLC0206, PERF401, FURB171
"""L0 batch 27 card T2 BILLTAX-1 (Claude agent): bills maturing just before corporate tax dates.

Binding card: ``research/signals/L0/batch_2026-12-08_b27_turns.md`` (T2), with the batch 20 cash-lane
conventions (``batch_2026-12-08_b20_flows.md``) and the 18c short-side financing. Run from the
worktree::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b27t2/run_b27t2.py

Writes ``results.json``, ``trials.jsonl`` and two aggregate figures next to this file. No price level,
bill yield level or desk-cost parameter is written or printed; spreads are yield differences.

Rulings (written before any return was computed; where the card is silent, the conservative choice)
------------------------------------------------------------------------------------------------------
R1 Windows. Development 2018-01-02..2020-12-31 first. Validation 2021-2022 and recent 2023-2024 are
   read once each, and only if development passes the card's L0 rule (R13). 2025+ is never read.
R2 Tax dates. D = 15 April, 15 June, 15 September, 15 December (calendar date, not moved when it is
   a weekend; the bill windows are calendar windows around D). Placebo dates: the 15th of every other
   month (Jan, Feb, Mar, May, Jul, Aug, Oct, Nov). An event is used only if its whole schedule lies in
   the window (H1: D-40 >= window start; S1: D+1 >= window start; exit limit <= last session).
R2a (added after the first attempt crashed in the round-trip stage, before any return was
   computed): no exit, scheduled or moved, on the window's last session, whose financing night lies
   outside the window; the exit limit is capped at the second-to-last session.
Diagnostics added after the first development results (they cannot change the verdict)
- D1 FedInvest has no survey (buy) price for bills with about six days or less to maturity, so R5
  cannot check the pre bill's mark at the scheduled exit (5 days before maturity); the registered
  run then exits at the limit (maturity minus 2 days) at an unchecked EOD. D1 exits at the
  scheduled session's EOD without the check, on tax and placebo dates.
- D2 Gross split into GC financing and the rest (price change less SOMA fee): DV01 matching puts
  more notional in the shorter bill, so the book is net long bills financed at GC.
- D3 The "exit" spread is read at the last session on or before the exit where all legs have a
  survey price (the days between are reported).
R3 Clock and prices. Decisions at 13:00 New York from that day's ``buy_px`` (11:30 survey, released
   13:00) and the auction table (first issue date of each CUSIP). Execution at the same day's
   ``eod_px`` (15:30 snapshot). Bill selection uses only bills with a ``buy_px`` on the decision day.
R4 Bill yields. Money-market yield MMY = (100/P - 1) x 360/n, the batch 20 convention (the card's
   "money-market (bond-equivalent)" is read as MMY; BEY would scale every spread by 365/360, which
   changes no sign). ``buy_px`` uses n from the price date (T+0). ``eod_px`` uses n from the T+1
   settlement date (batch 20 amendment R3a) if, in the sample, the median EOD-minus-BUY yield gap of
   3-30 day bills is smaller in absolute value under T+1 than under T+0 (checked per sample and
   reported; this is a data convention, not a rule). DV01 per 100 = P^2 n / 36,000 x 1e-4.
R5 Spike rule (batch 20 R4). A bill's 15:30 mark is usable if its BUY and EOD MMY differ by at most
   10 bp. Entry needs every leg usable and a full session; otherwise the entry moves to the next
   session, at most three steps, else the event is skipped (logged). Exit at the scheduled session if
   every leg is usable, else the first such of the next three sessions, else the third (forced);
   never beyond the exit limit (R7). Early-close days: no entry; an exit due that day moves on. Between
   entry and exit each leg carries its last usable mark forward.
R6 H1 legs. At the first session on or after D-40 (and strictly after the pre bill's first issue
   date) on which the bills exist: pre bill = the priced bill maturing in [D-7, D-1] with the latest
   maturity; post bills = the two priced bills with the earliest maturities in [D+7, D+35]. If a pre
   bill or two post bills are missing, the scan moves to the next session (no later than 5 days before
   D-1). Long the pre bill at USD 3k DV01; short each post bill at USD 1.5k DV01 ("sell the post
   bills, DV01-weighted": equal DV01 shares, total 3k; the literal extrapolation weights of the spread
   would make one post bill a long, which is not "sell the post bills"). Static sizes, no rebalance.
R7 H1 exit. Scheduled exit = the last session on or before the pre bill's maturity minus 5 calendar
   days. Exit limit = the last session on or before maturity minus 2 days. Hold must be >= 1 session.
R8 S1 legs. At the first session on or after D+1: long the nearest post bill (earliest priced
   maturity in [D+7, D+35]) at 3k DV01; short the priced bill maturing in [m+28, m+42] days (m = the
   long's maturity) nearest m+35 (ties: earlier) at 3k DV01. Scheduled exit = the last session on or
   before min(D+15, m-5) (the nearest post bill matures before D+15 in nearly every event, so H1's
   five-day near-maturity rule caps the hold); limit = maturity minus 2 days; skipped if no session
   is held. Diagnostic S1b (not registered): long the earliest priced bill maturing in [D+20, D+35]
   held to D+15, same short rule.
R9 Control. The same H1 (and S1) construction around the placebo dates of R2.
R10 Financing. Settlement T+1 on the bond-market calendar. Longs pay, shorts earn general collateral
   (SOFR; EFFR before 2018-04-02), ACT/360 on the entry price (``cashrv.financing``). Shorts also pay
   the SOMA securities-lending fee above 5 bp on every night the CUSIP appears in the New York Fed's
   lending results published by 13:00 of the operation date (``financing.soma_charges``, as 18c).
   Development holidays: ``windows.development_holidays``; later samples: the skill's bond holidays
   plus Columbus and Veterans Day, minus days with FedInvest prices (batch 19c R33).
R11 Costs. desk-v1, bucket UST2YR (batch 20 ruling for bills), one order per leg at entry and exit,
   each at its own size (exit at the leg's DV01 on the exit day). Sizes below the fitted range pay
   the bp cost of the smallest fitted size (never extrapolated; counted). Only ``desk_cost`` helpers
   are used; no parameter is written. Round trips are printed before any return.
R12 Units. P&L in bp of the 3k entry DV01 (USD / 3,000); daily mark-to-market; daily and trade sums
    must agree to 1e-9.
R13 Decision (card). H1 passes L0 only if the t across tax dates (per-event net, iid across events,
    ddof 1) >= 2.0 AND the placebo mean net per event <= 50% of the tax mean net per event. Batch 20
    gates are also required and reported: regime (net > 0 in at least two of 2018, 2019, 2020 and
    over development without 2020-03-01..2020-04-30), gross >= 3x round trip, delay (entry and
    scheduled exit one session later: gross > 0; session-one share <= 0.50), cost stress (desk-v1 x2
    and longs funded at SOFR + 10 bp: mean daily stressed net > 0). The daily floored t
    (``cards.se_floor``) is reported. Fewer than 100 trades = underpowered (always here).
R14 Book track (batch 20): fails only on t, t >= 1.0, every other gate passes and |correlation with
    EOM-1| < 0.3 -> flagged for Claude's review. EOM-1 = ``screen.reference.eom1_mtm`` (ZN, last
    three sessions), daily net, joined on common sessions (futures development + validation windows
    clipped to the cash window).
R15 Validation and recent (only after a development pass), results-informed bar: per-event t >= 1,
    net positive in both years, net without the best two events > 0, gross >= 3x round trip, cost
    stress positive.
"""

import hashlib
import json
import math
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.cashrv import financing
from ustalpha.cashrv.cards import se_floor
from ustalpha.cashrv.marks import read_futures_marks
from ustalpha.cashrv.windows import (
    EARLY_CLOSES,
    development_holidays,
    ny_clock,
    read_cash_prices,
    settle_days,
    window,
)
from ustalpha.config import REPO_ROOT
from ustalpha.data import cash
from ustalpha.eval import desk_cost
from ustalpha.screen.windows import index_dates

type FloatArray = NDArray[np.float64]

HERE: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
COST_ID: Final = "desk-v1"
COST_BUCKET: Final = "UST2YR"
DV01_K: Final = desk_cost.DECISION_K
DV01_USD: Final = DV01_K * 1_000
TAX_MONTHS: Final = (4, 6, 9, 12)
PLACEBO_MONTHS: Final = (1, 2, 3, 5, 7, 8, 10, 11)
SPIKE_BP: Final = 10.0
SPIKE_STEPS: Final = 3
DECISION_HOUR: Final = 13
STRESS_DESK: Final = 2.0
STRESS_FUND_BP: Final = 10.0
BP_PER_NIGHT: Final = 1 / 3_600_000
SOMA_FLOOR: Final = 5
SPRING: Final = (date(2020, 3, 1), date(2020, 4, 30))
H1: Final = "BILLTAX-1/H1/build"
S1: Final = "BILLTAX-1/S1/fade"
H1P: Final = "BILLTAX-1/H1/build-placebo"
S1P: Final = "BILLTAX-1/S1/fade-placebo"
S1B: Final = "BILLTAX-1/S1b/fade-d20-diagnostic"
H1X: Final = "BILLTAX-1/H1/build-exit-unchecked-diagnostic"
H1XP: Final = "BILLTAX-1/H1/build-exit-unchecked-placebo"
NOTES: Final = {
    H1: "registered H1: tax dates",
    S1: "registered S1 (reported): tax dates",
    H1P: "control: H1 construction on the 15th of non-tax months",
    S1P: "control: S1 construction on the 15th of non-tax months",
    S1B: "unregistered diagnostic: S1 long = first bill maturing D+20..D+35",
    H1X: "post-result diagnostic D1: H1 exit at the scheduled EOD without the spike test",
    H1XP: "post-result diagnostic D1 on the placebo dates",
}


# ------------------------------------------------------------------ pure bill arithmetic


def mmy_pct(price: object, days: object) -> FloatArray:
    """Money-market (ACT/360 simple) yield in percent of a bill price per 100 with n days left."""
    p = np.asarray(price, dtype=float)
    n = np.asarray(days, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = 100.0 * (100.0 / p - 1.0) * 360.0 / n
    return np.where((n > 0) & (p > 0), out, np.nan)


def bill_dv01_per100(price: object, days: object) -> FloatArray:
    """Price change per 100 par for one bp of money-market yield: P^2 n / 36,000 x 1e-4."""
    p = np.asarray(price, dtype=float)
    n = np.asarray(days, dtype=float)
    return p * p * n / 36_000.0 * 1e-4


def interp_spread_bp(y_pre: float, m_pre: int, y1: float, m1: int, y2: float, m2: int) -> float:
    """Pre-bill yield minus the post bills' yield linearly interpolated (in days) at m_pre, bp."""
    if m2 == m1:
        return math.nan
    fit = y1 + (y2 - y1) * (m_pre - m1) / (m2 - m1)
    return 100.0 * (y_pre - fit)


def event_dates(sample_start: date, sample_end: date, months: Sequence[int]) -> list[date]:
    """The 15th of the given months over the sample's years."""
    return [
        date(y, m, 15)
        for y in range(sample_start.year, sample_end.year + 1)
        for m in months
        if sample_start <= date(y, m, 15) <= sample_end
    ]


# ------------------------------------------------------------------ data


@dataclass(frozen=True, slots=True, kw_only=True)
class Panel:
    """Bill prices, usability, days to maturity, financing and SOMA fees on the FedInvest calendar."""

    sample: str
    sessions: tuple[date, ...]
    buy: pd.DataFrame
    eod: pd.DataFrame
    days_left: pd.DataFrame
    days_eod: pd.DataFrame
    usable: pd.DataFrame
    maturity: pd.Series
    first_issue: Mapping[str, date]
    gc: FloatArray
    sofr_nights: FloatArray
    soma: pd.DataFrame
    early: NDArray[np.bool_]
    eod_convention: Mapping[str, object]
    last_read: Mapping[str, str]

    @property
    def days_np(self) -> NDArray[np.datetime64]:
        """Sessions as datetime64[D]."""
        return np.asarray(self.sessions, dtype="datetime64[D]")

    def on_or_after(self, day: date) -> int:
        """Index of the first session on or after ``day`` (len if none)."""
        return int(np.searchsorted(self.days_np, np.datetime64(day), side="left"))

    def on_or_before(self, day: date) -> int:
        """Index of the last session on or before ``day`` (-1 if none)."""
        return int(np.searchsorted(self.days_np, np.datetime64(day), side="right")) - 1


def sample_holidays(sample: str, price_days: Collection[date]) -> frozenset[date]:
    """R10: development audit calendar, else the skill's bond holidays (+Columbus, Veterans)."""
    if sample == "development":
        return development_holidays()
    w = window(sample)
    script = REPO_ROOT / ".claude/skills/ust-market-microstructure/scripts/ust_micro.py"
    bond_holidays = run_path(str(script))["bond_holidays"]
    years = range(w.start.year, w.end.year + 2)
    base = {d for y in years for d in bond_holidays(y)}
    observed = {
        d.date()
        for d in USFederalHolidayCalendar().holidays(
            f"{w.start.year}-01-01", f"{w.end.year + 1}-01-31"
        )
        if d.month in (10, 11)
    }
    open_days = set(price_days)
    return frozenset(d for d in base | observed if d not in open_days)


def read_auctions(sample: str) -> pd.DataFrame:
    """Bill auctions with auction dates up to the sample end."""
    end = window(sample).end
    out = pd.read_parquet(
        cash.SECURITIES_DIR / "auctions.parquet",
        filters=[("auction_date", "<=", pd.Timestamp(end)), ("security_type", "==", "bill")],
    )
    if pd.to_datetime(out["auction_date"]).max().date() > end:
        msg = "auction read past the sample end"
        raise AssertionError(msg)
    return out


def eod_convention(
    buy: pd.DataFrame, eod: pd.DataFrame, days_left: pd.DataFrame, lag: NDArray[np.int64]
) -> dict[str, object]:
    """R4: median EOD-minus-BUY MMY gap (bp) of 3-30 day bills under T+0 and T+1 day counts."""
    short = (days_left >= 3) & (days_left <= 30)
    y_buy = mmy_pct(buy.where(short), days_left)
    g0 = 100 * (mmy_pct(eod.where(short), days_left) - y_buy)
    g1 = 100 * (mmy_pct(eod.where(short), days_left.sub(lag, axis=0)) - y_buy)
    m0, m1 = float(np.nanmedian(g0)), float(np.nanmedian(g1))
    return {"median_gap_bp_t0": m0, "median_gap_bp_t1": m1, "t_plus_one": abs(m1) < abs(m0)}


def load_panel(sample: str) -> Panel:
    """Read prices, auctions, rates and SOMA lending for one sample (R1-R5, R10)."""
    prices = read_cash_prices(sample=sample)
    sessions = tuple(sorted(pd.DatetimeIndex(prices["date"].unique()).date))
    bills = prices.loc[prices["security_type"].eq("bill")].assign(
        date=lambda f: pd.DatetimeIndex(f["date"]).date
    )
    if (
        pd.DatetimeIndex(bills["buy_sell_available_at"]) > ny_clock(bills["date"], DECISION_HOUR)
    ).any():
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
    ).astype(float)
    days_left = days_left.where(days_left > 0)
    holidays = sample_holidays(sample, sessions)
    settles = settle_days(sessions, holidays)
    lag = (settles.to_numpy(dtype="datetime64[D]") - day).astype(np.int64)
    conv = eod_convention(buy, eod, days_left, lag)
    days_eod = days_left.sub(lag if conv["t_plus_one"] else 0 * lag, axis=0)
    days_eod = days_eod.where(days_eod > 0)
    gap = 100 * (mmy_pct(eod, days_eod) - mmy_pct(buy, days_left))
    usable = pd.DataFrame(
        np.isfinite(gap) & (np.abs(gap) <= SPIKE_BP + 1e-9), index=idx, columns=buy.columns
    )
    rates = financing.read_rates(sample=sample)
    fin = financing.financing_fractions(rates, list(sessions), list(settles.date))
    with TemporaryDirectory() as temp:
        lending = financing.read_seclending(sample=sample, scratch=Path(temp))
    soma = financing.soma_charges(lending, fin.nights, cutoff_hour=DECISION_HOUR)[SOMA_FLOOR]
    auctions = read_auctions(sample)
    first_issue = {
        str(c): pd.Timestamp(d).date()
        for c, d in auctions.groupby("cusip")["issue_date"].min().items()
        if pd.notna(d)
    }
    w = window(sample)
    last_read = {
        "fedinvest_prices": str(max(sessions)),
        "auctions": str(pd.Timestamp(auctions["auction_date"].max()).date()),
        "sofr_effr": str(pd.Timestamp(rates["date"].max()).date()),
        "soma_lending": str(pd.Timestamp(lending["operation_date"].max()).date()),
    }
    for k, v in last_read.items():
        if date.fromisoformat(v) > w.end:
            msg = f"{k} read past the {sample} end: {v}"
            raise AssertionError(msg)
    return Panel(
        sample=sample,
        sessions=sessions,
        buy=buy,
        eod=eod,
        days_left=days_left,
        days_eod=days_eod,
        usable=usable,
        maturity=pd.Series(pd.DatetimeIndex(maturity).date, index=buy.columns),
        first_issue=first_issue,
        gc=fin.fractions["gc_fraction"].to_numpy(dtype=float),
        sofr_nights=fin.fractions["sofr_per_bp_fraction"].to_numpy(dtype=float) / BP_PER_NIGHT,
        soma=soma,
        early=np.asarray([d in EARLY_CLOSES for d in sessions]),
        eod_convention=conv,
        last_read=last_read,
    )


# ------------------------------------------------------------------ plans


@dataclass(frozen=True, slots=True, kw_only=True)
class Plan:
    """One trade: legs (cusip, side, DV01 share), entry, scheduled exit, limit, exit."""

    card: str
    event: date
    legs: tuple[tuple[str, int, float], ...]
    entry: int
    scheduled: int
    limit: int
    exit: int


def _priced(panel: Panel, i: int) -> pd.Series:
    """Maturities of bills with a buy_px on session i."""
    row = panel.buy.iloc[i]
    ok = row.notna().to_numpy() & panel.days_left.iloc[i].notna().to_numpy()
    return panel.maturity.loc[row.index[ok]]


def _all_usable(panel: Panel, i: int, cusips: Sequence[str]) -> bool:
    return bool(all(panel.usable[c].iloc[i] for c in cusips))


def _entry_at(panel: Panel, i: int, cusips: Sequence[str]) -> int | None:
    """R5: first full session from i (at most three steps) with every leg usable."""
    last = len(panel.sessions) - 1
    for k in range(i, min(i + SPIKE_STEPS, last) + 1):
        if not panel.early[k] and _all_usable(panel, k, cusips):
            return k
    return None


def _exit_at(
    panel: Panel, scheduled: int, limit: int, cusips: Sequence[str], *, checked: bool = True
) -> int:
    """R5: exit at the scheduled session, early closes move on, up to three spike steps.

    ``checked=False`` is the D1 diagnostic: the scheduled session's EOD is taken without the spike
    test (FedInvest has no survey price for bills with about six days or less to maturity).
    """
    i = min(scheduled, limit)
    while i < limit and panel.early[i]:
        i += 1
    if not checked:
        return i
    for k in range(i, min(i + SPIKE_STEPS, limit) + 1):
        if _all_usable(panel, k, cusips):
            return k
    return min(i + SPIKE_STEPS, limit)


def plan_h1(
    panel: Panel, d: date, card: str, counts: dict[str, int], *, checked: bool = True
) -> Plan | None:
    """R6-R7: the build trade around date d."""
    w = window(panel.sample)
    last = len(panel.sessions) - 1
    if d - timedelta(days=40) < w.start:
        counts["before_window"] = counts.get("before_window", 0) + 1
        return None
    i = panel.on_or_after(d - timedelta(days=40))
    stop = panel.on_or_before(d - timedelta(days=6))
    while i <= min(stop, last):
        day = panel.sessions[i]
        mats = _priced(panel, i)
        pre = mats.loc[[d - timedelta(days=7) <= m <= d - timedelta(days=1) for m in mats]]
        pre = pre.loc[[panel.first_issue.get(str(c), date.max) < day for c in pre.index]]
        post = mats.loc[[d + timedelta(days=7) <= m <= d + timedelta(days=35) for m in mats]]
        if len(pre) and len(post) >= 2:
            pre_c = str(max(pre.index, key=lambda c: (pre[c], c)))
            post_c = [str(c) for c in sorted(post.index, key=lambda c: (post[c], c))[:2]]
            legs = ((pre_c, +1, 1.0), (post_c[0], -1, 0.5), (post_c[1], -1, 0.5))
            names = [x[0] for x in legs]
            entry = _entry_at(panel, i, names)
            if entry is None:
                counts["entry_spike"] = counts.get("entry_spike", 0) + 1
                return None
            m_pre = panel.maturity[pre_c]
            sched = panel.on_or_before(m_pre - timedelta(days=5))
            limit = max(sched, panel.on_or_before(m_pre - timedelta(days=2)))
            limit = min(limit, len(panel.sessions) - 2)  # R2a: last night must be financed
            if limit > last or panel.sessions[-1] < m_pre - timedelta(days=2):
                counts["window_end"] = counts.get("window_end", 0) + 1
                return None
            if sched <= entry or sched > limit:
                counts["hold_too_short"] = counts.get("hold_too_short", 0) + 1
                return None
            return Plan(card=card, event=d, legs=legs, entry=entry, scheduled=sched, limit=limit,
                        exit=_exit_at(panel, sched, limit, names, checked=checked))  # fmt: skip
        i += 1
    counts["no_bills"] = counts.get("no_bills", 0) + 1
    return None


def _s1_hedge(mats: pd.Series, m: date, exclude: str) -> str | None:
    pool = mats.loc[
        [m + timedelta(days=28) <= x <= m + timedelta(days=42) and str(c) != exclude
         for c, x in mats.items()]
    ]  # fmt: skip
    if pool.empty:
        return None
    target = m + timedelta(days=35)
    return str(min(pool.index, key=lambda c: (abs((pool[c] - target).days), pool[c], c)))


def plan_s1(
    panel: Panel, d: date, card: str, counts: dict[str, int], *, lo_days: int = 7
) -> Plan | None:
    """R8: the fade trade after date d (``lo_days`` = 20 gives the S1b diagnostic)."""
    w = window(panel.sample)
    last = len(panel.sessions) - 1
    if d + timedelta(days=1) < w.start:
        counts["before_window"] = counts.get("before_window", 0) + 1
        return None
    i = panel.on_or_after(d + timedelta(days=1))
    if i > last:
        counts["window_end"] = counts.get("window_end", 0) + 1
        return None
    mats = _priced(panel, i)
    post = mats.loc[[d + timedelta(days=lo_days) <= m <= d + timedelta(days=35) for m in mats]]
    if post.empty:
        counts["no_bills"] = counts.get("no_bills", 0) + 1
        return None
    long_c = str(min(post.index, key=lambda c: (post[c], c)))
    m = panel.maturity[long_c]
    hedge = _s1_hedge(mats, m, long_c)
    if hedge is None:
        counts["no_hedge"] = counts.get("no_hedge", 0) + 1
        return None
    names = [long_c, hedge]
    entry = _entry_at(panel, i, names)
    if entry is None:
        counts["entry_spike"] = counts.get("entry_spike", 0) + 1
        return None
    end = d + timedelta(days=15)
    if lo_days == 7:
        end = min(end, m - timedelta(days=5))
    sched = panel.on_or_before(end)
    limit = max(sched, panel.on_or_before(m - timedelta(days=2)))
    limit = min(limit, len(panel.sessions) - 2)  # R2a: last night must be financed
    if limit > last or panel.sessions[-1] < min(d + timedelta(days=15), m - timedelta(days=2)):
        counts["window_end"] = counts.get("window_end", 0) + 1
        return None
    if sched <= entry or sched > limit:
        counts["hold_too_short"] = counts.get("hold_too_short", 0) + 1
        return None
    return Plan(card=card, event=d, legs=((long_c, +1, 1.0), (hedge, -1, 1.0)), entry=entry,
                scheduled=sched, limit=limit, exit=_exit_at(panel, sched, limit, names))  # fmt: skip


def delayed(panel: Panel, p: Plan) -> Plan | None:
    """R13 delay: entry and scheduled exit one session later (R5 again), same bills."""
    names = [x[0] for x in p.legs]
    i = p.entry + 1
    if i >= len(panel.sessions) or panel.early[i] or not _all_usable(panel, i, names):
        return None
    sched = min(p.scheduled + 1, p.limit)
    if sched <= i:
        return None
    return Plan(card=p.card, event=p.event, legs=p.legs, entry=i, scheduled=sched, limit=p.limit,
                exit=_exit_at(panel, sched, p.limit, names))  # fmt: skip


# ------------------------------------------------------------------ costs and P&L


@dataclass(slots=True, kw_only=True)
class Costs:
    """desk-v1 cash model (private parameters, never printed) and a count of clamped orders."""

    model: desk_cost.DeskCost
    clamped: int = 0

    def order_bp(self, size_k: float, multiplier: float = 1.0) -> float:
        """Cost of one order of ``size_k`` (USD k DV01) in bp of the 3k entry DV01 (R11)."""
        lo, hi = self.model.dv01_min_k, self.model.dv01_max_k
        if not lo <= size_k <= hi:
            self.clamped += 1
        bp = self.model.order_cost_bp(min(max(size_k, lo), hi))
        return multiplier * bp * size_k / DV01_K


@dataclass(frozen=True, slots=True, kw_only=True)
class Booked:
    """Daily arrays of one trade, entry..exit, in bp of the 3k entry DV01."""

    plan: Plan
    long: FloatArray
    short: FloatArray
    cost: FloatArray
    stress_cost: FloatArray
    stress_fund: FloatArray
    sym_fund: FloatArray
    soma: FloatArray
    fin: FloatArray
    charged_shorts: int = 0
    exit_sizes_k: tuple[float, ...] = field(default=())

    @property
    def gross(self) -> FloatArray:
        """Gross daily P&L."""
        return self.long + self.short

    @property
    def net(self) -> FloatArray:
        """Net daily P&L at desk-v1."""
        return self.gross - self.cost


def leg_path(
    panel: Panel, cusip: str, a: int, b: int, side: int, share: float
) -> tuple[FloatArray, float, FloatArray, FloatArray, FloatArray]:
    """Daily bp of one leg; exit size (k); funding-stress bp; SOMA fee bp (R5, R10, R12)."""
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
    fin = -side * share * px[0] * gc / dv01
    pnl = side * share * np.r_[0.0, np.diff(px)] / dv01 + fin
    fee = np.zeros(b - a + 1)
    if side < 0 and cusip in panel.soma.columns:
        f = (
            panel.soma[cusip]
            .reindex(list(panel.sessions[a : b + 1]))
            .fillna(0.0)
            .to_numpy(float, copy=True)
        )
        f[0] = 0.0
        fee = share * px[0] * f / dv01
    n_exit = n[b] if np.isfinite(n[b]) else 1.0
    exit_k = share * float(bill_dv01_per100(px[-1], n_exit)) / dv01 * DV01_K
    extra = share * px[0] * nights * BP_PER_NIGHT * STRESS_FUND_BP / dv01
    return pnl - fee, exit_k, extra, fee, fin


def book(panel: Panel, costs: Costs, p: Plan) -> Booked:
    """Cost each order, then the daily P&L of every leg."""
    a, b = p.entry, p.exit
    days = b - a + 1
    long_, short = np.zeros(days), np.zeros(days)
    cost, stress, stress_fund, sym, soma, fin = (np.zeros(days) for _ in range(6))
    charged = 0
    exits = []
    for cusip, side, share in p.legs:
        pnl, exit_k, extra, fee, gc_bp = leg_path(panel, cusip, a, b, side, share)
        exits.append(exit_k)
        fin += gc_bp
        if side > 0:
            long_ += pnl
            stress_fund += extra
        else:
            short += pnl
            charged += int((fee > 0).any())
        sym += extra
        soma += fee
        entry_k = share * DV01_K
        cost[0] += costs.order_bp(entry_k)
        cost[-1] += costs.order_bp(exit_k)
        stress[0] += costs.order_bp(entry_k, STRESS_DESK)
        stress[-1] += costs.order_bp(exit_k, STRESS_DESK)
    return Booked(plan=p, long=long_, short=short, cost=cost, stress_cost=stress,
                  stress_fund=stress_fund, sym_fund=sym, soma=soma, fin=fin, charged_shorts=charged,
                  exit_sizes_k=tuple(exits))  # fmt: skip


def round_trips(
    panel: Panel, costs: Costs, plans: Mapping[str, Sequence[Plan]]
) -> dict[str, object]:
    """Mean desk-v1 cost per trade, computed from the plans before any return is looked at."""
    out: dict[str, object] = {"nominal_one_bill_rt_at_3k_bp": 2 * costs.order_bp(DV01_K)}
    for card, ps in plans.items():
        bk = [book(panel, costs, p) for p in ps]
        out[card] = {
            "trades": len(bk),
            "orders_per_trade": 2 * (len(ps[0].legs) if ps else 0),
            "round_trip_bp_per_trade": float(np.mean([x.cost.sum() for x in bk])) if bk else None,
            "stress_round_trip_bp_per_trade": (
                float(np.mean([x.stress_cost.sum() for x in bk])) if bk else None
            ),
        }
    return out


# ------------------------------------------------------------------ spreads


def h1_spread(panel: Panel, p: Plan, i: int) -> float:
    """R4/card spread (bp) on session i from buy_px (T+0): pre minus interpolated post bills."""
    (pre, _, _), (p1, _, _), (p2, _, _) = p.legs
    ys, ms = [], []
    for c in (pre, p1, p2):
        px = panel.buy[c].iloc[i]
        n = panel.days_left[c].iloc[i]
        ys.append(float(mmy_pct(px, n)))
        ms.append((panel.maturity[c] - panel.sessions[i]).days)
    if not np.isfinite(ys).all():
        return math.nan
    return interp_spread_bp(ys[0], ms[0], ys[1], ms[1], ys[2], ms[2])


def pair_spread(panel: Panel, p: Plan, i: int) -> float:
    """S1 spread (bp) on session i from buy_px: long bill MMY minus short bill MMY."""
    (lc, _, _), (sc, _, _) = p.legs
    y = [float(mmy_pct(panel.buy[c].iloc[i], panel.days_left[c].iloc[i])) for c in (lc, sc)]
    return 100.0 * (y[0] - y[1]) if np.isfinite(y).all() else math.nan


def spread_path(panel: Panel, plans: Sequence[Plan]) -> dict[str, list[float]]:
    """Mean H1 spread by calendar days to D (5-day bins, D-60..D-1), bills fixed at selection."""
    bins = list(range(-60, 0, 5))
    acc: dict[int, list[float]] = {b: [] for b in bins}
    for p in plans:
        lo = panel.on_or_after(p.event - timedelta(days=60))
        hi = panel.on_or_before(p.event - timedelta(days=1))
        per_bin: dict[int, list[float]] = {}
        for i in range(lo, min(hi, len(panel.sessions) - 1) + 1):
            k = (panel.sessions[i] - p.event).days
            if panel.sessions[i] >= panel.maturity[p.legs[0][0]]:
                continue
            s = h1_spread(panel, p, i)
            if np.isfinite(s):
                per_bin.setdefault(bins[min((k + 60) // 5, len(bins) - 1)], []).append(s)
        for bkey, vals in per_bin.items():
            acc[bkey].append(float(np.mean(vals)))  # one value per event and bin
    return {
        "bin_start_days_to_D": [float(b) for b in bins],
        "mean_bp": [float(np.mean(v)) if v else math.nan for v in acc.values()],
        "events": [float(len(v)) for v in acc.values()],
    }


# ------------------------------------------------------------------ statistics


def ledger(n: int, booked: Sequence[Booked], name: str) -> FloatArray:
    """Daily sum over trades of one array."""
    out = np.zeros(n)
    for x in booked:
        out[x.plan.entry : x.plan.exit + 1] += getattr(x, name)
    return out


def event_t(values: Sequence[float]) -> float:
    """T of the mean across events (iid, ddof 1)."""
    v = np.asarray(values, dtype=float)
    if len(v) < 2 or v.std(ddof=1) == 0:
        return math.nan
    return float(v.mean() / (v.std(ddof=1) / math.sqrt(len(v))))


def level_changes(sample: str, sessions: Sequence[date]) -> dict[str, FloatArray]:
    """Daily yield changes (bp, + = up) of ZN and ZT 15:00-15:30 marks on the cash calendar."""
    marks = read_futures_marks(sample=sample, roots=("ZN", "ZT"))
    out = {}
    idx = pd.Index(sessions)
    for root, m in marks.items():
        dy = -100 * (m["mark_px"] - m["prev_px"]) / m["dv01_bp"].shift(1)
        level = dy.fillna(0.0).cumsum()
        level.index = pd.Index(pd.DatetimeIndex(level.index).date)
        lv = level.reindex(level.index.union(idx)).ffill().reindex(idx).to_numpy(dtype=float)
        out[root] = np.r_[np.nan, np.diff(lv)]
    return out


def eom1_series(sample: str) -> pd.Series:
    """R14: EOM-1 proxy daily net (``screen.reference.eom1_mtm``) clipped to the cash window."""
    from ustalpha.screen.reference import eom1_mtm  # noqa: PLC0415

    w = window(sample)
    parts = (
        ("development", "validation")
        if sample == "development"
        else (("validation",) if sample == "validation" else ("recent",))
    )
    frames = []
    for s in parts:
        ser = eom1_mtm(s)
        ser.index = index_dates(ser.index)
        frames.append(ser)
    ser = pd.concat(frames).groupby(level=0).sum()
    return ser.loc[[w.start <= d <= w.end for d in ser.index]]


def evaluate(
    panel: Panel,
    booked: Sequence[Booked],
    late: Sequence[Booked],
    levels: Mapping[str, FloatArray],
    eom: pd.Series,
) -> dict[str, object]:
    """Per-event and daily statistics, batch 20 gates and 2c diagnostics for one card."""
    n = len(panel.sessions)
    net, gross = ledger(n, booked, "net"), ledger(n, booked, "gross")
    for name, daily in (("net", net), ("gross", gross)):
        total = math.fsum(float(getattr(x, name).sum()) for x in booked)
        if not math.isclose(math.fsum(daily), total, rel_tol=0, abs_tol=1e-9):
            msg = f"daily and trade {name} do not conserve"
            raise AssertionError(msg)
    stress = gross - ledger(n, booked, "stress_cost") - ledger(n, booked, "stress_fund")
    sym = gross - ledger(n, booked, "stress_cost") - ledger(n, booked, "sym_fund")
    g = np.asarray([x.gross.sum() for x in booked])
    c = np.asarray([x.cost.sum() for x in booked])
    e = g - c
    trades = len(booked)
    years = np.asarray([d.year for d in panel.sessions])
    yrs = sorted(set(years.tolist()))
    by_year = {int(y): float(net[years == y].sum()) for y in yrs}
    day = panel.days_np
    spring = (day >= np.datetime64(SPRING[0])) & (day <= np.datetime64(SPRING[1]))
    inf = se_floor(net)
    s1 = np.asarray([x.gross[1] if len(x.gross) > 1 else np.nan for x in booked])
    lg = np.asarray([x.gross.sum() for x in late])
    gm = float(g.mean()) if trades else math.nan
    share = float(np.nanmean(s1)) / gm if trades and gm > 0 else math.nan
    order = np.argsort(e)[::-1]
    ex2 = float(e[order[2:]].mean()) if trades > 2 else math.nan
    total = float(e.sum()) if trades else math.nan
    ev_years = np.asarray([x.plan.event.year for x in booked])
    metrics: dict[str, object] = {
        "trades": trades,
        "underpowered": trades < 100,
        "gross_bp_per_trade": gm,
        "gross_event_t": event_t(g),
        "round_trip_bp_per_trade": float(c.mean()) if trades else math.nan,
        "net_bp_per_trade": float(e.mean()) if trades else math.nan,
        "net_event_t": event_t(e),
        "net_event_sd_bp": float(e.std(ddof=1)) if trades > 1 else math.nan,
        "gross_over_round_trip": gm / float(c.mean()) if trades and c.mean() > 0 else math.nan,
        "hit_rate": float((e > 0).mean()) if trades else math.nan,
        "mean_hold_sessions": float(np.mean([x.plan.exit - x.plan.entry for x in booked]))
        if trades
        else math.nan,
        "net_daily_bp": inf.mean_bp,
        "net_daily_usd": inf.mean_bp * DV01_USD,
        "net_floor_se_bp": inf.se_bp,
        "net_daily_t": inf.t,
        "gross_daily_t": se_floor(gross).t,
        "net_total_bp": float(net.sum()),
        "net_by_year_bp": by_year,
        "net_ex_mar_apr_2020_bp": float(net[~spring].sum()),
        "net_ex_best_two_events_bp_per_trade": ex2,
        "best_event_share_of_net": float(e.max() / total) if trades and total > 0 else math.nan,
        "best_day_share_of_net": float(net.max() / net.sum()) if net.sum() > 0 else math.nan,
        "leave_one_year_out_net_bp_per_trade": {
            int(y): float(e[ev_years != y].mean()) for y in yrs if (ev_years != y).any()
        },
        "delayed_trades": len(lg),
        "delayed_gross_bp_per_trade": float(lg.mean()) if len(lg) else math.nan,
        "session1_gross_bp_per_trade": float(np.nanmean(s1)) if trades else math.nan,
        "session1_share": share,
        "stress_net_daily_bp": float(stress.mean()),
        "stress_net_bp_per_trade": float(stress.sum() / trades) if trades else math.nan,
        "stress_symmetric_funding_net_bp_per_trade": float(sym.sum() / trades)
        if trades
        else math.nan,
        "long_leg_gross_bp_per_trade": float(np.mean([x.long.sum() for x in booked]))
        if trades
        else math.nan,
        "short_leg_gross_bp_per_trade": float(np.mean([x.short.sum() for x in booked]))
        if trades
        else math.nan,
        "gc_financing_bp_per_trade": float(np.mean([x.fin.sum() for x in booked]))
        if trades
        else math.nan,
        "gross_ex_gc_financing_bp_per_trade": float(
            np.mean([(x.gross - x.fin).sum() for x in booked])
        )
        if trades
        else math.nan,
        "soma_fee_bp_per_trade": float(np.mean([x.soma.sum() for x in booked]))
        if trades
        else math.nan,
        "short_legs_with_soma_fee": int(sum(x.charged_shorts for x in booked)),
    }
    active = np.zeros(n, dtype=bool)
    for x in booked:
        active[x.plan.entry : x.plan.exit + 1] = True
    for root, dy in levels.items():
        ok = active & np.isfinite(dy)
        if ok.sum() >= 10:
            xm = np.c_[np.ones(ok.sum()), dy[ok]]
            beta = float(np.linalg.lstsq(xm, gross[ok], rcond=None)[0][1])
            resid = net.copy()
            resid[ok] = net[ok] - beta * dy[ok]
            metrics[f"gross_beta_bp_per_bp_{root}"] = beta
            metrics[f"net_daily_t_level_residual_{root}"] = se_floor(resid).t
    mine = pd.Series(net, index=pd.Index(panel.sessions))
    common = mine.index.intersection(eom.index)
    a_, b_ = mine.reindex(common).to_numpy(float), eom.reindex(common).to_numpy(float)
    corr = float(np.corrcoef(a_, b_)[0, 1]) if a_.std() > 0 and b_.std() > 0 else math.nan
    metrics["eom1_corr"] = corr
    metrics["eom1_common_sessions"] = len(common)
    gates = {
        "regime": bool(sum(v > 0 for v in by_year.values()) >= 2 and net[~spring].sum() > 0),
        "gross_ge_3x_cost": bool(trades > 0 and gm >= 3 * float(c.mean())),
        "delay_and_session_one": bool(
            len(lg) > 0 and lg.mean() > 0 and math.isfinite(share) and share <= 0.5
        ),
        "cost_stress": bool(stress.mean() > 0),
    }
    return {"metrics": metrics, "gates": gates, "daily_net": net, "per_event_net": e.tolist()}


def last_survey_spread(panel: Panel, p: Plan, sp: object) -> float:
    """Spread at the last session on or before the exit where every leg has a survey price."""
    for i in range(p.exit, p.entry - 1, -1):
        v = sp(panel, p, i)  # type: ignore[operator]
        if np.isfinite(v):
            return float(v)
    return math.nan


def last_survey_gap(panel: Panel, p: Plan, sp: object) -> int:
    """Calendar days from that last survey session to the exit session (-1 if none)."""
    for i in range(p.exit, p.entry - 1, -1):
        if np.isfinite(sp(panel, p, i)):  # type: ignore[operator]
            return (panel.sessions[p.exit] - panel.sessions[i]).days
    return -1


def event_table(panel: Panel, booked: Sequence[Booked], kind: str) -> list[dict[str, object]]:
    """Per-event aggregates: spread at entry and exit (bp), hold, gross, cost, net (bp)."""
    rows = []
    for x in booked:
        p = x.plan
        sp = h1_spread if kind == "h1" else pair_spread
        rows.append({
            "event": str(p.event),
            "entry_days_to_D": (panel.sessions[p.entry] - p.event).days,
            "hold_sessions": p.exit - p.entry,
            "long_days_left_at_entry": int(panel.days_left[p.legs[0][0]].iloc[p.entry]),
            "spread_entry_bp": sp(panel, p, p.entry),
            "spread_exit_bp": last_survey_spread(panel, p, sp),
            "last_survey_days_before_exit": last_survey_gap(panel, p, sp),
            "gross_bp": float(x.gross.sum()),
            "cost_bp": float(x.cost.sum()),
            "net_bp": float(x.net.sum()),
        })  # fmt: skip
    return rows


def spread_change_stats(rows: Sequence[Mapping[str, object]]) -> dict[str, float]:
    """Mean spread at entry, exit and its change across events, with t of the change."""
    ent = np.asarray([r["spread_entry_bp"] for r in rows], dtype=float)
    ext = np.asarray([r["spread_exit_bp"] for r in rows], dtype=float)
    ok = np.isfinite(ent) & np.isfinite(ext)
    ch = ext[ok] - ent[ok]
    return {
        "mean_spread_entry_bp": float(np.nanmean(ent)) if len(ent) else math.nan,
        "mean_spread_exit_bp": float(np.nanmean(ext)) if len(ext) else math.nan,
        "mean_spread_change_bp": float(ch.mean()) if len(ch) else math.nan,
        "spread_change_t": event_t(ch),
        "events_with_both": float(ok.sum()),
    }


# ------------------------------------------------------------------ run


def plan_all(panel: Panel) -> tuple[dict[str, list[Plan]], dict[str, dict[str, int]]]:
    """Every plan of every card and control in the sample."""
    w = window(panel.sample)
    tax = event_dates(w.start, w.end, TAX_MONTHS)
    plc = event_dates(w.start, w.end, PLACEBO_MONTHS)
    plans: dict[str, list[Plan]] = {k: [] for k in (H1, H1P, S1, S1P, S1B, H1X, H1XP)}
    counts: dict[str, dict[str, int]] = {k: {} for k in plans}
    for d in tax:
        if (p := plan_h1(panel, d, H1, counts[H1])) is not None:
            plans[H1].append(p)
        if (p := plan_h1(panel, d, H1X, counts[H1X], checked=False)) is not None:
            plans[H1X].append(p)
        if (p := plan_s1(panel, d, S1, counts[S1])) is not None:
            plans[S1].append(p)
        if (p := plan_s1(panel, d, S1B, counts[S1B], lo_days=20)) is not None:
            plans[S1B].append(p)
    for d in plc:
        if (p := plan_h1(panel, d, H1P, counts[H1P])) is not None:
            plans[H1P].append(p)
        if (p := plan_h1(panel, d, H1XP, counts[H1XP], checked=False)) is not None:
            plans[H1XP].append(p)
        if (p := plan_s1(panel, d, S1P, counts[S1P])) is not None:
            plans[S1P].append(p)
    for k in plans:
        counts[k]["events"] = len(tax) if k in (H1, S1, S1B, H1X) else len(plc)
        counts[k]["trades"] = len(plans[k])
    return plans, counts


def run_sample(sample: str) -> dict[str, object]:
    """Plan, print round trips (before returns), then book and score every card in one sample."""
    panel = load_panel(sample)
    costs = Costs(model=desk_cost.load()[COST_BUCKET])
    plans, counts = plan_all(panel)
    rts = round_trips(panel, costs, plans)
    print(f"[{sample}] ROUND TRIPS before returns:", json.dumps(_clean(rts), indent=1))
    print(f"[{sample}] EOD convention:", json.dumps(_clean(panel.eod_convention)))
    levels = level_changes(sample, panel.sessions)
    eom = eom1_series(sample)
    out: dict[str, object] = {}
    for card, ps in plans.items():
        bk = [book(panel, costs, p) for p in ps]
        late = [book(panel, costs, q) for p in ps if (q := delayed(panel, p)) is not None]
        res = evaluate(panel, bk, late, levels, eom)
        kind = "h1" if card in (H1, H1P, H1X, H1XP) else "s1"
        res["events"] = event_table(panel, bk, kind)
        res["spread"] = spread_change_stats(res["events"])
        res["plan_counts"] = counts[card]
        if kind == "h1":
            res["spread_path"] = spread_path(panel, ps)
        out[card] = res
    return {
        "panel": panel,
        "cards": out,
        "round_trips": rts,
        "clamped_orders": costs.clamped,
        "eod_convention": dict(panel.eod_convention),
        "last_read": dict(panel.last_read),
        "eom1_last": str(max(eom.index)),
    }


def l0_decision(run: Mapping[str, object]) -> dict[str, object]:
    """R13 decision and R14 book-track flag for H1 in development."""
    cards = run["cards"]
    h, p = cards[H1]["metrics"], cards[H1P]["metrics"]
    tax_mean, plc_mean = float(h["net_bp_per_trade"]), float(p["net_bp_per_trade"])
    t = float(h["net_event_t"])
    t_ok = math.isfinite(t) and t >= 2.0
    placebo_ok = tax_mean > 0 and plc_mean <= 0.5 * tax_mean
    gates = dict(cards[H1]["gates"])
    others = all(gates.values())
    book = (
        (not t_ok)
        and math.isfinite(t)
        and t >= 1.0
        and placebo_ok
        and others
        and abs(float(h["eom1_corr"])) < 0.3
    )
    return {
        "event_t": t,
        "t_ge_2": t_ok,
        "tax_mean_net_bp": tax_mean,
        "placebo_mean_net_bp": plc_mean,
        "placebo_at_most_half": placebo_ok,
        "batch20_gates": gates,
        "passes_l0": bool(t_ok and placebo_ok and others),
        "book_track_flag": bool(book),
    }


def later_bar(run: Mapping[str, object]) -> dict[str, object]:
    """R15 results-informed bar for validation and recent."""
    m = run["cards"][H1]["metrics"]
    g = run["cards"][H1]["gates"]
    by_year = m["net_by_year_bp"]
    checks = {
        "event_t_ge_1": bool(float(m["net_event_t"]) >= 1.0),
        "both_years_positive": bool(all(v > 0 for v in by_year.values())),
        "ex_best_two_positive": bool(float(m["net_ex_best_two_events_bp_per_trade"]) > 0),
        "gross_ge_3x": bool(g["gross_ge_3x_cost"]),
        "cost_stress": bool(g["cost_stress"]),
    }
    return {"checks": checks, "passes": all(checks.values())}


# ------------------------------------------------------------------ outputs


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
        case np.bool_():
            return bool(obj)
        case _:
            return str(obj)


def metric_unit(name: str) -> str:
    """Unit label of a trials metric from its name."""
    if name.startswith("gate_") or name in {"underpowered", "passes_l0", "book_track_flag"}:
        return "flag"
    if name.endswith("_t") or "_t_" in name:
        return "t"
    if name.endswith("_corr"):
        return "corr"
    if name.endswith("_usd"):
        return "usd"
    if any(w in name for w in ("share", "over", "hit_rate")):
        return "ratio"
    if name in {"trades", "delayed_trades", "eom1_common_sessions", "short_legs_with_soma_fee"}:
        return "count"
    if "sessions" in name:
        return "sessions"
    return "bp"


def trial_rows(
    card: str, sample: str, res: Mapping[str, object], code: str
) -> list[dict[str, object]]:
    """trials.jsonl rows: finite scalar metrics only (gross_* register included)."""
    m = dict(res["metrics"])
    n = int(m["trades"])
    flat: dict[str, object] = {}
    for k, v in m.items():
        if isinstance(v, dict):
            flat.update({f"{k}_{kk}": vv for kk, vv in v.items()})
        else:
            flat[k] = v
    flat.update({f"gate_{k}": float(v) for k, v in dict(res["gates"]).items()})
    flat.update({f"spread_{k}" if not k.startswith(("mean_spread", "spread")) else k: v
                 for k, v in dict(res["spread"]).items()})  # fmt: skip
    rows = []
    for k, raw in flat.items():
        value = (
            float(raw) if isinstance(raw, (bool, int, float, np.floating, np.integer)) else math.nan
        )
        if not math.isfinite(value):
            continue
        rows.append({
            "candidate_id": card, "run_id": RUN_ID, "sample": sample, "cost_id": COST_ID,
            "code": code, "note": NOTES[card], "metric": k, "value": round(value, 6),
            "unit": metric_unit(k), "n_obs": n, "status": "ok",
        })  # fmt: skip
    return rows


def decision_rows(
    sample: str, dec: Mapping[str, object], code: str, n: int
) -> list[dict[str, object]]:
    """Decision flags as trials rows of H1."""
    rows = []
    for k in ("event_t", "tax_mean_net_bp", "placebo_mean_net_bp"):
        rows.append({"metric": f"decision_{k}", "value": float(dec[k])})
    for k in ("t_ge_2", "placebo_at_most_half", "passes_l0", "book_track_flag"):
        rows.append({"metric": f"decision_{k}", "value": float(bool(dec[k]))})
    out = []
    for r in rows:
        if not math.isfinite(r["value"]):
            continue
        unit = (
            "flag"
            if r["metric"].endswith(("t_ge_2", "half", "l0", "flag"))
            else ("t" if r["metric"].endswith("_t") else "bp")
        )
        out.append({"candidate_id": H1, "run_id": RUN_ID, "sample": sample, "cost_id": COST_ID,
                    "code": code, "note": "card decision (R13/R14)", "metric": r["metric"],
                    "value": round(r["value"], 6), "unit": unit, "n_obs": n, "status": "ok"})  # fmt: skip
    return out


def figures(run: Mapping[str, object]) -> None:
    """Two aggregate figures: per-event net (tax vs placebo) and the mean spread path to D."""
    import matplotlib as mpl  # noqa: PLC0415

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    cards = run["cards"]
    fig, ax = plt.subplots(figsize=(8, 4))
    for card, colour, label in ((H1, "C0", "tax dates (H1)"), (H1P, "C7", "placebo 15ths")):
        ev = cards[card]["events"]
        x = pd.to_datetime([r["event"] for r in ev])
        ax.scatter(x, [r["net_bp"] for r in ev], color=colour, label=label, s=28)
    ax.axhline(0, color="grey", lw=0.8)
    ax.set_title("BILLTAX-1 H1, development 2018-2020: net bp per event (3k DV01 long)")
    ax.set_ylabel("net, bp of entry DV01")
    ax.legend()
    fig.tight_layout()
    fig.savefig(HERE / "fig1_event_net.png", dpi=130)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(8, 4))
    for card, colour, label in ((H1, "C0", "tax dates"), (H1P, "C7", "placebo 15ths")):
        sp = cards[card]["spread_path"]
        ax.plot([b + 2.5 for b in sp["bin_start_days_to_D"]], sp["mean_bp"], marker="o",
                color=colour, label=label)  # fmt: skip
    ax.axvline(-40, color="grey", lw=0.8, ls="--")
    ax.set_title("Pre bill minus interpolated post bills (11:30 MMY), mean across events")
    ax.set_xlabel("calendar days to D (5-day bins)")
    ax.set_ylabel("spread, bp")
    ax.legend()
    fig.tight_layout()
    fig.savefig(HERE / "fig2_spread_path.png", dpi=130)
    plt.close(fig)


def summary(run: Mapping[str, object]) -> dict[str, object]:
    """JSON-able summary of one sample (no daily arrays)."""
    cards = {}
    for card, res in run["cards"].items():
        cards[card] = {k: v for k, v in res.items() if k not in {"daily_net"}}
    return {
        "round_trips": run["round_trips"],
        "clamped_orders": run["clamped_orders"],
        "eod_convention": run["eod_convention"],
        "last_date_read": run["last_read"] | {"eom1_reference": run["eom1_last"]},
        "cards": cards,
    }


def main() -> None:
    """Development first; validation and recent only after a development pass (R1, R13, R15)."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    dev = run_sample("development")
    dec = l0_decision(dev)
    print("DEVELOPMENT DECISION:", json.dumps(_clean(dec), indent=1))
    out: dict[str, object] = {
        "batch": "research/signals/L0/batch_2026-12-08_b27_turns.md",
        "card": "T2 BILLTAX-1",
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code,
        "samples": {"development": summary(dev)},
        "development_decision": dec,
    }
    rows = []
    for card, res in dev["cards"].items():
        rows += trial_rows(card, "development", res, code)
    rows += decision_rows("development", dec, code, int(dev["cards"][H1]["metrics"]["trades"]))
    if dec["passes_l0"]:
        for sample in ("validation", "recent"):
            later = run_sample(sample)
            out["samples"][sample] = summary(later)
            out[f"{sample}_bar"] = later_bar(later)
            for card, res in later["cards"].items():
                rows += trial_rows(card, sample, res, code)
    else:
        out["validation_and_recent"] = "not read: development did not pass the card's L0 rule"
    (HERE / "results.json").write_text(json.dumps(_clean(out), indent=1) + "\n")
    with (HERE / "trials.jsonl").open("w") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    figures(dev)
    for card, res in dev["cards"].items():
        print(card, json.dumps(_clean({"gates": res["gates"], "metrics": res["metrics"],
                                       "spread": res["spread"]}), indent=1))  # fmt: skip


if __name__ == "__main__":
    main()
