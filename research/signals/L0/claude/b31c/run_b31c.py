"""L0 batch 31, card MMF397-1: notes richen as they cross 397 days to maturity (screener C).

Pre-registration: ``research/signals/L0/batch_2026-12-08_b31_clocks.md`` (common rules) and
``research/ideas/gap_scan_2026-12-08/CARDS.md`` section "Rank 3. MMF397-1" (H1, S1 bill hedge,
S2 anticipation window). Cash lane windows: development 2018-01-02..2020-12-31, validation
2021-2022, recent 2023-2024, each read through the ``ustalpha.cashrv`` readers and reported apart;
nothing dated 2025-01-01 or later is read. Costs are desk-v1 through ``ustalpha.eval.desk_cost``
(parameters never printed or written). The rulings below were written before any return was
computed and are saved to ``results.json`` before the first simulation.

Run from the repository root::

    USTALPHA_DATA_DIR=<data> uv run --locked python research/signals/L0/claude/b31c/run_b31c.py
"""

import hashlib
import json
import math
from bisect import bisect_left
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final, cast

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from ustalpha.cashrv import cards, curve, financing, marks, pnl, windows
from ustalpha.data import cash
from ustalpha.eval import desk_cost

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
COST_ID: Final = "desk-v1"
SAMPLES: Final = ("development", "validation", "recent")
SEAL: Final = date(2025, 1, 1)
ELIGIBLE_DAYS: Final = 397
NEIGHBOUR_GAP_DAYS: Final = 25
PRE: Final = 10
POST: Final = 5
SPECIALS_BP: Final = 10.0
BP_NIGHT: Final = 1 / 3_600_000  # one bp a year, ACT/360, as a fraction of price per night
MIN_TRADES: Final = 100
PATH_FROM: Final = -20
PATH_TO: Final = 10
BILL_TYPE: Final = "MARKET BASED BILL"
VARIANTS: Final = {
    "H1": "MMF397-1/H1/base",
    "S1": "MMF397-1/S1/billhedge",
    "S2": "MMF397-1/S2/anticipation",
}
type FloatArray = NDArray[np.float64]
type Row = dict[str, str | int | float]

RULINGS: Final = (
    "R1 Data and seal. Per window, through the cashrv readers only: FedInvest prices (year "
    "partitions up to the window's end year, rows filtered to the window), SOFR/EFFR "
    "(financing.read_rates, data/funding/nyfed_rates; the library's standard source, so "
    "data/macro/sofr.csv is not needed), and ZF 15:00-15:30 minute marks only for the EOM-1 "
    "reference correlation. The security master supplies terms only (type, maturity, original "
    "issue date, call date); the auction table supplies only bill CMB flags. Nothing dated "
    "2025-01-01 or later is read; the script "
    "asserts the latest date read per dataset and records it.",
    "R2 Universe. c = every master nominal note or bond (security_type note or bond; TIPS, FRNs "
    "and bills out; callable bonds out, none fall in range) with X = maturity - 397 calendar "
    "days. A crossing belongs to the window that contains X.",
    "R3 Session counting on the FedInvest calendar. s0 = the first FedInvest price date on or "
    "after X (an X on a weekend or holiday becomes the next session, the first on which the note "
    "can be bought as eligible). 'Session X-10' = the 10th price date before s0; 'X+5' = the "
    "5th price date after s0. An X-10 that is an early-close session (14:00 close, stale 15:30 "
    "mark) moves back to the previous full session. A due exit on an early close moves to the "
    "next full session; then the library exit rule (first full session with EOD marks for both "
    "legs; a spike-free one within three sessions, else the third, forced).",
    "R4 Window edges. A crossing is traded only if its entry and exit lie inside its own window "
    "(the cash readers refuse cross-window reads); otherwise it is dropped and counted by reason.",
    "R5 Marks. Execution at eod_px (the 15:30 New York market by the FedInvest audit) on the "
    "entry and exit sessions. The trade is fixed by the master years ahead, so no price enters "
    "the decision; the EOD value (released 13:00 on the next price date) serves only as the "
    "historical record of the 15:30 fill. Library spike rule for every leg at entry: a buy_px "
    "released by 15:30 and |EOD - BUY yield| <= 10 bp, else no trade. The 11:30 survey mid "
    "(buy_px, released 13:00 the same day) is a reported sensitivity on the yield-change "
    "statistic only (no costs, no carry).",
    "R6 Neighbour n (H1, S2). Master nominal fixed-coupon non-callable notes and bonds with "
    "maturity <= c's maturity - 25 days; take the latest such maturity. Ties (several CUSIPs "
    "maturing that day, e.g. old 2y, 5y and 7y notes) go to the latest original issue date (the "
    "youngest issue, normally the most liquid), then CUSIP; the first of them with a valid entry "
    "mark is used; if none has one, no trade (no stepping further back). n's own crossing is at "
    "least 25 days before X and before the entry (asserted). DV01-matched at entry (share 1.0).",
    "R7 S1 bill. Regular bills (not bills whose original auction was a cash-management bill, from "
    "the auction table read to the window end; a regular bill later reopened as a CMB stays "
    "eligible, as in batch 20b; the master's CMB flag marks any CMB reopening and is not used) "
    "with a valid entry mark and maturity "
    "after the H1 due exit; the maturity nearest X + 1 calendar year (pandas DateOffset), ties "
    "to the earlier maturity, then CUSIP. The bill's EOD yield and DV01 use T+1 settlement "
    "(fedinvest.md correction of 2026-12-08); its BUY and SELL yields are same-day. "
    "DV01-matched at entry, same entry and exit as H1.",
    "R8 S2. Same pair and entry as H1; due exit = s0 (the window X-10 to X).",
    "R9 Accounting. ustalpha.cashrv.pnl: daily EOD mark-to-market, coupons, T+1 settlement on the "
    "bond-market calendar, ACT/360 SOFR general-collateral financing (EFFR before 2018-04-02); the "
    "short leg earns GC, no specials. P&L in yield bp per unit of the USD 3k main DV01.",
    "R10 Costs. desk-v1, four orders per pair at USD 3k DV01, each leg at the cash bucket nearest "
    "its remaining maturity (the 2-year bucket for every leg here, bills included, as the card "
    "says). 2x cost stress: every order cost doubled. Specials stress: every short leg pays an "
    "extra 10 bp a year on its entry dirty price for each financed night (ACT/360), through the "
    "library's per-CUSIP short-fee hook with a flat 10 bp fee.",
    "R11 Events and errors. A trade = one crossing c. Cluster = its s0 date. Headline "
    "'bp/event' = mean over dates of the equal-weighted mean of that date's trades; its t = mean "
    "/ (sd across dates / sqrt(dates)). Also reported: the per-trade mean with a CR1 "
    "cluster-robust SE by date, and the daily ledger t (sum of open trades each session, SE = "
    "max(iid, NW lag 10, NW lag 21) over every window session, flat days zero).",
    "R12 L0 gates on development (PROCESS 1 and batch 31): (a) mean net > 0 with date-clustered "
    "t >= 2.0 and daily-ledger t >= 2.0 (both, because adjacent dates' holds overlap); (b) "
    "date-mean net > 0 in at least two of 2018, 2019, 2020 (by s0 year); (c) mean gross per "
    "trade >= 3x the mean realised round trip; (d) validation MDE = 2 x development sd across "
    "dates / sqrt(validation dates traded) <= development mean net per event; (e) at least 100 "
    "development trades (crossings), else underpowered and failed.",
    "R13 Book admission (batch 16) and batch 31: net per event > 0 in development and validation; "
    "development t >= 1.0 (both t's of R11); daily mean without the five best days > 0 in each "
    "window; no calendar year above 40% of development net or 60% of validation net (daily "
    "ledger); daily net correlation with an EOM-1 H1 replica (long the ZF front at USD 3k DV01 "
    "from ME-3 to ME at the 15:30 marks, desk-v1) below 0.3, full sample and on joint active days "
    "(>= 20), in development and in validation; and net per event > 0 in recent. Reported "
    "separately from L0, as batch 16 does.",
    "R14 Diagnostics (no gate). Events with s0 within two sessions of a month's last session "
    "reported apart (the card's EOM note); top-5 share = share of total net P&L from the five "
    "best dates; impulse path of the eod yield spread (c minus hedge) from s0-20 to s0+10, zero "
    "at entry; one-session delay (library delayed plan, same hedges); per-trade gross on the "
    "hedge's own yield change (level exposure); Holm over S1 and S2 one-sided development p.",
)


# ------------------------------------------------------------------------------ calendar


def crossing_date(maturity: date) -> date:
    """Calendar date on which remaining maturity first equals 397 days (R2)."""
    return maturity - timedelta(days=ELIGIBLE_DAYS)


@dataclass(frozen=True, slots=True, kw_only=True)
class Clock:
    """Event sessions of one crossing on the FedInvest calendar (R3)."""

    s0: date
    entry: date
    due_h1: date
    due_s2: date


def event_clock(sessions: Sequence[date], full: frozenset[date], crossing: date) -> Clock | str:
    """Return the R3 sessions, or the reason the crossing cannot be traded in this window."""
    p = bisect_left(sessions, crossing)
    if p >= len(sessions):
        return "s0 after window"
    if p - PRE < 0:
        return "entry before window"
    if p + POST >= len(sessions):
        return "exit after window"
    q = p - PRE
    while q >= 0 and sessions[q] not in full:
        q -= 1
    if q < 0:
        return "entry before window"
    return Clock(s0=sessions[p], entry=sessions[q], due_h1=sessions[p + POST], due_s2=sessions[p])


def near_month_end(sessions: Sequence[date], day: date, width: int = 2) -> bool:
    """True if ``day`` lies within ``width`` sessions of the last session of a month (R14)."""
    p = sessions.index(day)
    lo, hi = max(0, p - width), min(len(sessions) - 1, p + width)
    for i in range(lo, hi + 1):
        nxt = sessions[i + 1] if i + 1 < len(sessions) else None
        if nxt is not None and nxt.month != sessions[i].month:
            return True
    return False


# ------------------------------------------------------------------------------ selection


def nominal_master(master: pd.DataFrame) -> pd.DataFrame:
    """Non-callable nominal notes and bonds with dates as ``date`` (R2)."""
    keep = master["security_type"].isin(["note", "bond"]) & master["call_date"].isna()
    out = master.loc[keep, ["cusip", "security_type", "maturity", "issue_date"]]
    return out.assign(
        maturity=pd.DatetimeIndex(out["maturity"]).date,
        issue_date=pd.DatetimeIndex(out["issue_date"]).date,
    ).reset_index(drop=True)


def neighbour_candidates(nominal: pd.DataFrame, maturity: date) -> tuple[str, ...]:
    """CUSIPs at the latest maturity <= ``maturity`` - 25 days, in R6 tie order."""
    limit = maturity - timedelta(days=NEIGHBOUR_GAP_DAYS)
    pool = nominal.loc[[m <= limit for m in nominal["maturity"]]]
    if pool.empty:
        return ()
    latest = max(pool["maturity"])
    tied = pool.loc[[m == latest for m in pool["maturity"]]]
    ranked = tied.assign(order=[-d.toordinal() for d in tied["issue_date"]]).sort_values(
        ["order", "cusip"]
    )
    return tuple(str(c) for c in ranked["cusip"])


def nearest_bill(bills: pd.DataFrame, target: date, after: date, cmb: frozenset[str]) -> str | None:
    """R7: regular bill nearest ``target`` maturing after ``after`` (columns cusip, maturity)."""
    pool = bills.loc[
        ~bills["cusip"].isin(cmb) & np.asarray([m > after for m in bills["maturity"]], dtype=bool)
    ]
    if pool.empty:
        return None
    gap = [abs((m - target).days) for m in pool["maturity"]]
    ranked = pool.assign(gap=gap).sort_values(["gap", "maturity", "cusip"])
    return str(ranked["cusip"].iloc[0])


def valid_on(market: pnl.Market, cusip: str, day: date) -> bool:
    """True if the library's entry checks would accept ``cusip`` on ``day``."""
    frame = market.cash_marks.get(cusip)
    return frame is not None and day in frame.index and bool(frame.loc[day, "checked"])


@dataclass(frozen=True, slots=True, kw_only=True)
class Crossing:
    """One crossing with its sessions and hedge choices."""

    cusip: str
    maturity: date
    crossing: date
    clock: Clock
    neighbour: str | None
    neighbour_maturity: date | None
    bill: str | None
    bill_maturity: date | None
    near_me: bool


def build_crossings(
    market: pnl.Market,
    nominal: pd.DataFrame,
    cmb: frozenset[str],
    bounds: tuple[date, date],
) -> tuple[tuple[Crossing, ...], dict[str, int]]:
    """Every crossing whose X falls in the window, with R3-R7 choices."""
    sessions = market.sessions
    full = frozenset(market.full_sessions)
    lo, hi = bounds
    out: list[Crossing] = []
    dropped: Counter[str] = Counter()
    maturity_of = dict(zip(nominal["cusip"], nominal["maturity"], strict=True))
    bills_by_day = _bills_by_day(market)
    for row in nominal.sort_values(["maturity", "cusip"]).itertuples(index=False):
        mat = cast("date", row.maturity)
        x = crossing_date(mat)
        if not lo <= x <= hi:
            continue
        clock = event_clock(sessions, full, x)
        if isinstance(clock, str):
            dropped[clock] += 1
            continue
        neighbour = next(
            (c for c in neighbour_candidates(nominal, mat) if valid_on(market, c, clock.entry)),
            None,
        )
        if neighbour is not None and crossing_date(maturity_of[neighbour]) > clock.entry:
            msg = "neighbour is not yet eligible at entry"
            raise AssertionError(msg)
        target = (pd.Timestamp(x) + pd.DateOffset(years=1)).date()
        day_bills = bills_by_day.get(clock.entry, pd.DataFrame(columns=["cusip", "maturity"]))
        bill = nearest_bill(day_bills, target, clock.due_h1, cmb)
        out.append(
            Crossing(
                cusip=str(row.cusip),
                maturity=mat,
                crossing=x,
                clock=clock,
                neighbour=neighbour,
                neighbour_maturity=None if neighbour is None else maturity_of[neighbour],
                bill=bill,
                bill_maturity=None
                if bill is None
                else pd.Timestamp(market.cash_marks[bill]["maturity"].iloc[0]).date(),
                near_me=near_month_end(sessions, clock.s0),
            )
        )
    return tuple(out), dict(dropped)


def _bills_by_day(market: pnl.Market) -> dict[date, pd.DataFrame]:
    rows = [
        (day, cusip, pd.Timestamp(frame["maturity"].iloc[0]).date())
        for cusip, frame in market.cash_marks.items()
        if bool(frame["is_bill"].iloc[0])
        for day in frame.index[frame["checked"].to_numpy(dtype=bool)]
    ]
    table = pd.DataFrame(rows, columns=["day", "cusip", "maturity"])
    return {
        cast("date", day): block[["cusip", "maturity"]].reset_index(drop=True)
        for day, block in table.groupby("day", sort=False)
    }


def entries(crossings: Sequence[Crossing], variant: str) -> tuple[list[pnl.Entry], int]:
    """Library entries for one variant; crossings without a hedge are counted."""
    out: list[pnl.Entry] = []
    missing = 0
    for ev in crossings:
        hedge = ev.bill if variant == "S1" else ev.neighbour
        if hedge is None:
            missing += 1
            continue
        out.append(
            pnl.Entry(
                cusip=ev.cusip,
                entry_day=ev.clock.entry,
                due=ev.clock.due_s2 if variant == "S2" else ev.clock.due_h1,
                root="ZT",
                style="cash_single",
                fair=pnl.FairHedge(nearest=hedge),
            )
        )
    return out, missing


def plan(market: pnl.Market, items: Sequence[pnl.Entry]) -> cards.Plan:
    """Price entries one by one; an exit beyond the window is a counted drop (R4)."""
    orders: list[cards.PricedTrade] = []
    skipped: Counter[str] = Counter()
    for item in items:
        try:
            got = cards.plan_entries(market, [item])
        except pnl.UnresolvedExitError:
            skipped["exit after window"] += 1
            continue
        orders.extend(got.orders)
        skipped.update(got.skipped)
    return cards.Plan(orders=tuple(orders), skipped=dict(skipped))


# ------------------------------------------------------------------------------ market


def bill_marks(prices: pd.DataFrame, settlement: pd.Series) -> dict[str, pd.DataFrame]:
    """R7: bill marks in the library layout; EOD at T+1, BUY and SELL same-day."""
    known = frozenset(settlement.index)
    bills = prices.loc[prices["type_raw"].eq(BILL_TYPE)].assign(
        date=lambda f: pd.DatetimeIndex(f["date"]).date
    )
    bills = bills.loc[[d in known for d in bills["date"]]]
    settle = pd.Series(settlement.reindex(bills["date"]).to_numpy(), index=bills.index)
    bills = bills.loc[settle.lt(bills["maturity"])]
    settle = settle.loc[bills.index]
    same_day = pd.Series(pd.DatetimeIndex(bills["date"]), index=bills.index)
    zero = pd.Series(0.0, index=bills.index)
    risk = curve.cash_risk(bills["eod_px"], zero, bills["maturity"], settle)
    buy = cash.yield_from_price(bills["buy_px"], zero, bills["maturity"], same_day)
    sell = cash.yield_from_price(bills["sell_px"], zero, bills["maturity"], same_day)
    released = pd.DatetimeIndex(bills["buy_sell_available_at"]) <= windows.ny_clock(
        list(bills["date"]), 15, 30
    )
    gap = 100 * (risk["yield_pct"].to_numpy(dtype=float) - buy)
    good = risk["dirty_px"].notna().to_numpy(dtype=bool) & released & (np.abs(gap) <= 10 + 1e-9)
    term = curve.remaining_years(bills["maturity"], list(bills["date"]))
    marked = (
        bills[["date", "cusip", "maturity", "eod_px"]]
        .assign(coupon_pct=0.0)
        .join(risk)
        .assign(
            maturity_years=term,
            cash_bucket=curve.cash_bucket(term),
            checked=good,
            gap_bp=gap,
            half_spread_bp=np.where(released, np.maximum(0.0, 100 * (sell - buy)), np.nan),
            is_bill=True,
        )
    )
    return {
        str(cusip): block.drop(columns="cusip").set_index("date").sort_index()
        for cusip, block in marked.groupby("cusip", sort=False)
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """One window's market, crossings and the record of what was read."""

    sample: str
    market: pnl.Market
    crossings: tuple[Crossing, ...]
    dropped: dict[str, int]
    last_read: dict[str, str]
    buy_yields: pd.DataFrame


def cmb_set(end: date) -> frozenset[str]:
    """Bills whose original (first) auction, on or before ``end``, was a CMB (R7)."""
    table = pd.read_parquet(
        cash.SECURITIES_DIR / "auctions.parquet",
        columns=["cusip", "auction_date", "security_type", "cash_management_bill"],
        filters=[("auction_date", "<=", pd.Timestamp(end)), ("security_type", "==", "bill")],
    )
    assert_sealed(pd.DatetimeIndex(table["auction_date"]), "auctions")
    first = table.sort_values(["auction_date", "cusip"]).drop_duplicates("cusip", keep="first")
    flagged = first.loc[first["cash_management_bill"].fillna(False).astype(bool), "cusip"]
    return frozenset(str(c) for c in flagged)


def assert_sealed(days: Sequence[date] | pd.Index, what: str) -> date:
    """Return the latest date read, raising if it is on or after the 2025-01-01 seal."""
    latest = max(pd.Timestamp(d).date() for d in days)
    if latest >= SEAL:
        msg = f"{what}: a date on or after {SEAL} was read ({latest})"
        raise AssertionError(msg)
    return latest


def load(sample: str, master: pd.DataFrame, models: Mapping[str, desk_cost.DeskCost]) -> Inputs:
    """Read one window and build its market and crossings (no returns computed)."""
    lo, hi = windows.resolve_range(sample)
    prices = windows.read_cash_prices(sample=sample)
    sessions = curve.survey_calendar(prices, sample=sample)
    holidays = windows.settlement_holidays(sessions, sample=sample)
    futures = marks.read_futures_marks(sample=sample, roots=("ZF",))
    rates = financing.read_rates(sample=sample)
    market = pnl.prepare_market(
        prices,
        futures,
        rates,
        pnl.OrderCosts(models=models),
        holidays,
        early=windows.EARLY_CLOSES,
        sample=sample,
    )
    notes = {k: v.assign(is_bill=False) for k, v in market.cash_marks.items()}
    market = replace(market, cash_marks={**notes, **bill_marks(prices, market.settlement)})
    cmb = cmb_set(hi)
    crossings, dropped = build_crossings(market, nominal_master(master), cmb, (lo, hi))
    last = {
        "fedinvest_prices": str(assert_sealed(pd.DatetimeIndex(prices["date"]), "prices")),
        "futures_zf_marks": str(assert_sealed(list(futures["ZF"].index), "futures")),
        "sofr_effr_rates": str(assert_sealed(pd.DatetimeIndex(rates["date"]), "rates")),
    }
    buy_yields = survey_yields(prices, market.settlement)
    return Inputs(
        sample=sample,
        market=market,
        crossings=crossings,
        dropped=dropped,
        last_read=last,
        buy_yields=buy_yields,
    )


def survey_yields(prices: pd.DataFrame, settlement: pd.Series) -> pd.DataFrame:
    """11:30 BUY yields in percent (date x CUSIP): notes T+1, bills same-day (R5, R7)."""
    kinds = [*curve.NOMINAL_TYPES, BILL_TYPE]
    rows = prices.loc[prices["type_raw"].isin(kinds)]
    days = pd.DatetimeIndex(rows["date"])
    bill = rows["type_raw"].eq(BILL_TYPE).to_numpy(dtype=bool)
    t1 = settlement.reindex(days.date).to_numpy(dtype="datetime64[ns]")
    settle = pd.Series(np.where(bill, days.to_numpy(dtype="datetime64[ns]"), t1), index=rows.index)
    coupon = rows["coupon_pct"].where(~bill, 0.0)
    buy = cash.yield_from_price(rows["buy_px"], coupon, rows["maturity"], settle)
    frame = pd.DataFrame({"date": days.date, "cusip": rows["cusip"], "y": buy})
    return frame.pivot_table(index="date", columns="cusip", values="y")


def specials_carry(market: pnl.Market, names: Sequence[str]) -> pnl.Carry:
    """R10: flat 10 bp a year short fee per financed night on each hedge CUSIP."""
    settle = pd.DatetimeIndex(market.settlement.to_numpy())
    nights = np.r_[0, np.diff(settle.to_numpy(dtype="datetime64[D]")).astype(int)]
    fee = SPECIALS_BP * BP_NIGHT * nights.astype(float)
    frame = pd.DataFrame(dict.fromkeys(sorted(set(names)), fee), index=pd.Index(market.sessions))
    return pnl.Carry(soma=frame)


# ------------------------------------------------------------------------------ statistics


def cluster_stats(values: FloatArray, clusters: Sequence[object]) -> dict[str, float]:
    """Date-level mean and t (R11) and the per-trade mean with a CR1 cluster SE."""
    frame = pd.DataFrame({"v": values, "g": list(clusters)})
    by = frame.groupby("g", sort=True)["v"].mean()
    g = len(by)
    out = {
        "dates": float(g),
        "trades": float(len(frame)),
        "mean_per_event": float(by.mean()) if g else math.nan,
        "sd_dates": float(by.std(ddof=1)) if g > 1 else math.nan,
        "t_dates": math.nan,
        "mean_per_trade": float(frame["v"].mean()) if len(frame) else math.nan,
        "t_cr1": math.nan,
    }
    if g > 1 and out["sd_dates"] > 0:
        out["t_dates"] = out["mean_per_event"] / (out["sd_dates"] / math.sqrt(g))
        resid = frame["v"] - out["mean_per_trade"]
        sums = resid.groupby(frame["g"]).sum().to_numpy(dtype=float)
        se = math.sqrt(g / (g - 1) * float(sums @ sums)) / len(frame)
        out["t_cr1"] = out["mean_per_trade"] / se if se > 0 else math.nan
    return out


def trade_table(sim: cards.Simulation, crossings: Sequence[Crossing]) -> pd.DataFrame:
    """Per-trade P&L with its crossing's cluster date, year and month-end flag."""
    lookup = {(ev.cusip, ev.clock.entry): ev for ev in crossings}
    evs = [lookup[(f.trade.entry.cusip, f.trade.entry.entry_day)] for f in sim.fills]
    trades = sim.trades.reset_index(drop=True)
    return trades.assign(
        cusip=[ev.cusip for ev in evs],
        s0=[ev.clock.s0 for ev in evs],
        year=[ev.clock.s0.year for ev in evs],
        near_me=[ev.near_me for ev in evs],
        hedge=[f.trade.cash_legs[0].name if f.trade.cash_legs else "" for f in sim.fills],
    )


def eom1_reference(market: pnl.Market) -> pd.Series:
    """EOM-1 H1 replica: long the ZF front at 3k DV01, ME-3 to ME at 15:30 marks, desk-v1 net."""
    sessions = list(market.sessions)
    source = market.futures_marks["ZF"]
    full = [day for day in market.full_sessions if day in source.index]
    daily = pd.Series(0.0, index=pd.Index(sessions))
    cost = market.costs.per_order_bp("ZF", 1.0)
    ends = [i for i in range(len(sessions) - 1) if sessions[i + 1].month != sessions[i].month]
    for pos in ends:
        if pos - 3 < 0 or sessions[pos - 3] not in full:
            continue
        exits = [day for day in full if day >= sessions[pos]]
        if not exits:
            continue
        days = market.settlement.loc[sessions[pos - 3] : exits[0]].index
        try:
            path = pnl.futures_path(source, days)
        except pnl.UnpricedTradeError:
            continue
        path[0] -= cost
        path[-1] -= cost
        daily.loc[days] += path
    return daily


def correlations(card: pd.Series, ref: pd.Series) -> dict[str, float]:
    """Full-sample and joint-active-day daily correlations (R13)."""
    a = card.reindex(ref.index).fillna(0.0)
    out = {"full": float(np.corrcoef(a, ref)[0, 1]) if a.std() > 0 else math.nan}
    joint = a.ne(0) & ref.ne(0)
    out["joint_days"] = float(joint.sum())
    out["joint"] = float(np.corrcoef(a[joint], ref[joint])[0, 1]) if joint.sum() >= 20 else math.nan
    return out


def yield_change(
    inputs: Inputs, trades: pd.DataFrame, sim: cards.Simulation, *, survey: bool
) -> FloatArray:
    """-(dy_c - dy_hedge) in bp between entry and exit (EOD, or the 11:30 survey mid)."""
    out = []
    for fill in sim.fills:
        t = fill.trade
        legs = (t.entry.cusip, t.cash_legs[0].name)
        days = (t.entry.entry_day, t.exit)
        ys = []
        for name in legs:
            if survey:
                col = inputs.buy_yields.get(name)
                if col is None:
                    ys.append((math.nan, math.nan))
                    continue
                ys.append(tuple(float(col.get(d, math.nan)) for d in days))
            else:
                frame = inputs.market.cash_marks[name]
                ys.append(tuple(float(frame.loc[d, "yield_pct"]) for d in days))
        dc, dh = ys[0][1] - ys[0][0], ys[1][1] - ys[1][0]
        out.append(-100 * (dc - dh))
    if len(out) != len(trades):
        msg = "yield change rows do not match trades"
        raise AssertionError(msg)
    return np.asarray(out, dtype=float)


def impulse_path(inputs: Inputs, crossings: Sequence[Crossing], hedge: str) -> dict[str, Any]:
    """Mean cumulative EOD spread change (c minus hedge, bp) s0-20..s0+10, zero at entry."""
    sessions = list(inputs.market.sessions)
    offsets = list(range(PATH_FROM, PATH_TO + 1))
    rows: dict[date, list[FloatArray]] = {}
    for ev in crossings:
        other = ev.bill if hedge == "bill" else ev.neighbour
        if other is None:
            continue
        p = sessions.index(ev.clock.s0)
        if p + PATH_FROM < 0 or p + PATH_TO >= len(sessions):
            continue
        days = sessions[p + PATH_FROM : p + PATH_TO + 1]
        a = inputs.market.cash_marks[ev.cusip]["yield_pct"].reindex(days)
        b = inputs.market.cash_marks[other]["yield_pct"].reindex(days)
        spread = 100 * (a - b).to_numpy(dtype=float)
        base = spread[offsets.index(-PRE)]
        if not np.isfinite(spread).all() or not math.isfinite(base):
            continue
        rows.setdefault(ev.clock.s0, []).append(spread - base)
    if len(rows) < 2:
        return {}
    by_date = np.vstack([np.mean(v, axis=0) for v in rows.values()])
    mean = by_date.mean(axis=0)
    se = by_date.std(axis=0, ddof=1) / math.sqrt(len(by_date))
    return {
        "dates": len(by_date),
        "offsets": offsets,
        "mean_bp": [round(float(v), 4) for v in mean],
        "se_bp": [round(float(v), 4) for v in se],
    }


def level_exposure(inputs: Inputs, sim: cards.Simulation, gross: FloatArray) -> dict[str, float]:
    """OLS of per-trade gross on the hedge's own EOD yield change over the hold (bp)."""
    dy = []
    for fill in sim.fills:
        frame = inputs.market.cash_marks[fill.trade.cash_legs[0].name]
        a, b = (
            float(frame.loc[d, "yield_pct"]) for d in (fill.trade.entry.entry_day, fill.trade.exit)
        )
        dy.append(100 * (b - a))
    x = np.asarray(dy, dtype=float)
    if len(x) < 5 or x.std() == 0:
        return {}
    design = np.column_stack([np.ones(len(x)), x])
    beta, *_ = np.linalg.lstsq(design, gross, rcond=None)
    resid = gross - design @ beta
    cov = float(resid @ resid) / (len(x) - 2) * np.linalg.inv(design.T @ design)
    se = np.sqrt(np.diag(cov))
    return {
        "beta_bp_per_bp": float(beta[1]),
        "beta_t": float(beta[1] / se[1]),
        "intercept_bp": float(beta[0]),
        "intercept_t": float(beta[0] / se[0]),
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class Run:
    """One variant in one window: base, specials-stressed and delayed simulations."""

    variant: str
    sample: str
    plan: cards.Plan
    base: cards.Simulation
    specials: cards.Simulation
    delayed: cards.Simulation
    missing_hedge: int


def run_variant(inputs: Inputs, variant: str) -> Run:
    """Plan and simulate one variant in one window."""
    items, missing = entries(inputs.crossings, variant)
    priced = plan(inputs.market, items)
    hedges = [o.trade.cash_legs[0].name for o in priced.orders]
    carry = specials_carry(inputs.market, hedges) if hedges else pnl.GC
    return Run(
        variant=variant,
        sample=inputs.sample,
        plan=priced,
        base=cards.simulate(inputs.market, priced),
        specials=cards.simulate(inputs.market, priced, carry),
        delayed=cards.simulate(inputs.market, cards.delayed_plan(inputs.market, priced)),
        missing_hedge=missing,
    )


def summarise(inputs: Inputs, run: Run, eom: pd.Series) -> dict[str, Any]:
    """Every reported statistic of one variant in one window."""
    trades = trade_table(run.base, inputs.crossings)
    n = len(trades)
    if n == 0:
        return {"trades": 0, "skipped": run.plan.skipped}
    spec = run.specials.trades.reset_index(drop=True)
    gross = trades["gross_bp"].to_numpy(dtype=float)
    cost = trades["cost_bp"].to_numpy(dtype=float)
    net = trades["net_bp"].to_numpy(dtype=float)
    groups = list(trades["s0"])
    daily = run.base.daily["net_bp"]
    floor = cards.se_floor(daily)
    idx = pd.DatetimeIndex(daily.index)
    total = float(daily.sum())
    by_date_sum = trades.groupby("s0")["net_bp"].sum().sort_values(ascending=False)
    years: dict[str, Any] = {}
    for year, block in trades.groupby("year", sort=True):
        st = cluster_stats(block["net_bp"].to_numpy(dtype=float), list(block["s0"]))
        years[str(year)] = {
            "dates": st["dates"],
            "trades": st["trades"],
            "net_bp_per_event": st["mean_per_event"],
            "gross_bp_per_event": cluster_stats(
                block["gross_bp"].to_numpy(dtype=float), list(block["s0"])
            )["mean_per_event"],
            "net_sum_bp": float(block["net_bp"].sum()),
            "daily_net_share_of_total": float(daily[idx.year == year].sum()) / total
            if total > 0
            else math.nan,
        }
    best5 = daily.sort_values(ascending=False).index[:5]
    near = {
        label: cluster_stats(block["net_bp"].to_numpy(dtype=float), list(block["s0"]))
        for label, block in trades.groupby(trades["near_me"].map({True: "near_me", False: "other"}))
    }
    delayed = run.delayed.trades
    eod_dy = yield_change(inputs, trades, run.base, survey=False)
    buy_dy = yield_change(inputs, trades, run.base, survey=True)
    ok = np.isfinite(buy_dy)
    return {
        "trades": n,
        "skipped": run.plan.skipped,
        "missing_hedge_candidate": run.missing_hedge,
        "forced_exits": int(trades["forced"].sum()),
        "gross": cluster_stats(gross, groups),
        "net": cluster_stats(net, groups),
        "net_cost2x": cluster_stats(gross - 2 * cost, groups),
        "net_specials10": cluster_stats(spec["net_bp"].to_numpy(dtype=float), groups),
        "round_trip_bp_per_trade": float(cost.mean()),
        "gross_over_round_trip": float(gross.mean() / cost.mean()),
        "cash_bp_per_trade": float(trades["cash_bp"].mean()),
        "hedge_bp_per_trade": float(trades["hedge_bp"].mean()),
        "hit_rate_net": float((net > 0).mean()),
        "daily": {
            "sessions": len(daily),
            "net_mean_bp": floor.mean_bp,
            "t_floor": floor.t,
            "nw10_t": floor.mean_bp / floor.nw10_se_bp if floor.nw10_se_bp > 0 else math.nan,
            "net_mean_ex_best5_days_bp": float(daily.drop(best5).sum()) / len(daily),
            "usd_per_year_3k": floor.mean_bp * pnl.DV01_USD * 252,
        },
        "by_year": years,
        "top5_dates_share": float(by_date_sum.iloc[:5].sum()) / float(by_date_sum.sum())
        if by_date_sum.sum() > 0
        else math.nan,
        "best_date_share": float(by_date_sum.iloc[0]) / float(by_date_sum.sum())
        if by_date_sum.sum() > 0
        else math.nan,
        "near_month_end": near,
        "delay_gross_bp_per_trade": float(delayed["gross_bp"].mean()) if len(delayed) else math.nan,
        "delay_trades": len(delayed),
        "yield_change_eod_bp": cluster_stats(eod_dy, groups),
        "yield_change_survey_bp": cluster_stats(
            buy_dy[ok], [g for g, k in zip(groups, ok, strict=True) if k]
        ),
        "level_exposure": level_exposure(inputs, run.base, gross),
        "eom1_corr": correlations(daily, eom),
        "hedge_maturity_gap_days_median": float(
            np.median(
                [
                    (
                        pd.Timestamp(inputs.market.cash_marks[c]["maturity"].iloc[0])
                        - pd.Timestamp(inputs.market.cash_marks[h]["maturity"].iloc[0])
                    ).days
                    for c, h in zip(trades["cusip"], trades["hedge"], strict=True)
                ]
            )
        ),
    }


# ------------------------------------------------------------------------------ verdicts


def t_min(s: Mapping[str, Any]) -> float:
    """The smaller of the date-clustered and daily-ledger t (R12)."""
    return min(float(s["net"]["t_dates"]), float(s["daily"]["t_floor"]))


def l0_gates(dev: Mapping[str, Any], val_dates: float) -> dict[str, bool]:
    """R12 gates on development."""
    mean = float(dev["net"]["mean_per_event"])
    years = [
        dev["by_year"].get(str(y), {}).get("net_bp_per_event", math.nan) for y in (2018, 2019, 2020)
    ]
    mde = 2 * float(dev["net"]["sd_dates"]) / math.sqrt(val_dates) if val_dates > 0 else math.inf
    return {
        "t": bool(mean > 0 and t_min(dev) >= 2.0),
        "sign_2_of_3_years": bool(sum(v > 0 for v in years if math.isfinite(v)) >= 2),
        "gross_3x_round_trip": bool(dev["gross_over_round_trip"] >= 3.0),
        "validation_mde": bool(mde <= mean),
        "trades_at_least_100": bool(dev["trades"] >= MIN_TRADES),
    }


def admission(res: Mapping[str, Mapping[str, Any]]) -> dict[str, bool]:
    """R13 book admission and the batch-31 recent check."""
    dev, val, rec = res["development"], res["validation"], res["recent"]

    def year_cap(s: Mapping[str, Any], cap: float) -> bool:
        shares = [v["daily_net_share_of_total"] for v in s["by_year"].values()]
        return float(s["daily"]["net_mean_bp"]) > 0 and all(
            math.isfinite(x) and x <= cap for x in shares
        )

    def eom_ok(s: Mapping[str, Any]) -> bool:
        c = s["eom1_corr"]
        joint = c["joint"]
        return bool(c["full"] < 0.3 and (not math.isfinite(joint) or joint < 0.3))

    return {
        "net_dev_positive": bool(dev["net"]["mean_per_event"] > 0),
        "net_val_positive": bool(val.get("net", {}).get("mean_per_event", -1) > 0),
        "dev_t_at_least_1": bool(t_min(dev) >= 1.0),
        "ex_best5_days_positive_dev": bool(dev["daily"]["net_mean_ex_best5_days_bp"] > 0),
        "ex_best5_days_positive_val": bool(val["daily"]["net_mean_ex_best5_days_bp"] > 0),
        "year_share_dev_le_40pct": year_cap(dev, 0.40),
        "year_share_val_le_60pct": year_cap(val, 0.60),
        "eom1_corr_below_0_3_dev": eom_ok(dev),
        "eom1_corr_below_0_3_val": eom_ok(val),
        "recent_net_positive": bool(rec.get("net", {}).get("mean_per_event", -1) > 0),
    }


# ------------------------------------------------------------------------------ outputs


def _clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if isinstance(value, (np.floating, float)):
        return float(value) if math.isfinite(float(value)) else None
    if isinstance(value, (np.integer, np.bool_)):
        return value.item()
    if isinstance(value, date):
        return value.isoformat()
    return value


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.write_text(json.dumps(_clean(dict(payload)), indent=2) + "\n", encoding="utf-8")


type Item = tuple[str, float, str, int, str]


def _row(cid: str, sample: str, code: str, item: Item) -> Row:
    metric, value, unit, n, note = item
    return {
        "candidate_id": cid,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": round(float(value), 6),
        "unit": unit,
        "n_obs": int(n),
        "cost_id": COST_ID,
        "code": code,
        "status": "ok",
        "note": note,
    }


def trial_rows(cid: str, sample: str, s: Mapping[str, Any], code: str) -> list[Row]:
    """Finite metrics of one variant and window in the trials.jsonl format."""
    if not s.get("trades"):
        return [_row(cid, sample, code, ("trades", 0.0, "count", 0, "no priced trade"))]
    dates = int(s["net"]["dates"])
    trades = int(s["trades"])
    days = int(s["daily"]["sessions"])
    items: list[Item] = [
        ("trades", trades, "count", trades, "priced crossings"),
        ("dates", dates, "count", dates, "s0 date clusters"),
        ("gross_bp_per_event", s["gross"]["mean_per_event"], "bp", dates, "date-level mean"),
        ("gross_t_dates", s["gross"]["t_dates"], "t", dates, "t across dates"),
        ("net_bp_per_event", s["net"]["mean_per_event"], "bp", dates, "date-level mean"),
        ("net_t_dates", s["net"]["t_dates"], "t", dates, "t across dates"),
        ("net_bp_per_trade", s["net"]["mean_per_trade"], "bp", trades, "per crossing"),
        ("net_t_cr1", s["net"]["t_cr1"], "t", trades, "CR1 clustered by date"),
        ("net_daily_t_floor", s["daily"]["t_floor"], "t", days, "max(iid, NW10, NW21) SE"),
        ("net_daily_bp", s["daily"]["net_mean_bp"], "bp", days, "daily ledger, all sessions"),
        ("round_trip_bp_per_trade", s["round_trip_bp_per_trade"], "bp", trades, "desk-v1"),
        ("gross_over_round_trip", s["gross_over_round_trip"], "ratio", trades, "per trade"),
        ("net_cost2x_bp_per_event", s["net_cost2x"]["mean_per_event"], "bp", dates, "2x cost"),
        (
            "net_specials10_bp_per_event",
            s["net_specials10"]["mean_per_event"],
            "bp",
            dates,
            "short leg GC - 10 bp",
        ),
        ("top5_dates_share", s["top5_dates_share"], "ratio", dates, "of total net P&L"),
        (
            "net_ex_best5_days_daily_bp",
            s["daily"]["net_mean_ex_best5_days_bp"],
            "bp",
            days,
            "daily ledger",
        ),
        (
            "delay_gross_bp_per_trade",
            s["delay_gross_bp_per_trade"],
            "bp",
            int(s["delay_trades"]),
            "one session later",
        ),
        ("eom1_corr_full", s["eom1_corr"]["full"], "corr", days, "EOM-1 ZF replica"),
        (
            "yield_change_eod_bp_per_event",
            s["yield_change_eod_bp"]["mean_per_event"],
            "bp",
            dates,
            "-(dy_c - dy_hedge), 15:30",
        ),
        (
            "yield_change_survey_bp_per_event",
            s["yield_change_survey_bp"]["mean_per_event"],
            "bp",
            dates,
            "-(dy_c - dy_hedge), 11:30 mid",
        ),
    ]
    for year, block in s["by_year"].items():
        items.append(
            (
                f"net_bp_per_event_{year}",
                block["net_bp_per_event"],
                "bp",
                int(block["dates"]),
                "by s0 year",
            )
        )
    return [_row(cid, sample, code, item) for item in items if math.isfinite(float(item[1]))]


def gate_sample(name: str) -> str:
    """Sample label of a gate row: recent, validation (names with ``_val``) or development."""
    if name.startswith("recent"):
        return "recent"
    return "validation" if "_val" in name else "development"


def main() -> None:
    """Run H1, S1 and S2 on the three windows; write results and trials."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    master = pd.read_parquet(cash.SECURITIES_DIR / "securities.parquet")
    models = desk_cost.load()
    inputs = {sample: load(sample, master, models) for sample in SAMPLES}
    pre: dict[str, Any] = {
        "card": "MMF397-1",
        "run_id": RUN_ID,
        "rulings": list(RULINGS),
        "windows": {s: [str(d) for d in windows.resolve_range(s)] for s in SAMPLES},
        "last_date_read": {s: i.last_read for s, i in inputs.items()},
        "crossings": {
            s: {
                "in_window": len(i.crossings) + sum(i.dropped.values()),
                "with_sessions": len(i.crossings),
                "dates": len({ev.clock.s0 for ev in i.crossings}),
                "dropped": i.dropped,
                "no_neighbour": sum(ev.neighbour is None for ev in i.crossings),
                "no_bill": sum(ev.bill is None for ev in i.crossings),
                "near_month_end": sum(ev.near_me for ev in i.crossings),
            }
            for s, i in inputs.items()
        },
    }
    _write_json(OUT / "results.json", {**pre, "status": "rulings and event counts; no returns yet"})

    results: dict[str, Any] = dict(pre)
    trials: list[Row] = []
    for variant, cid in VARIANTS.items():
        per: dict[str, Any] = {}
        for sample, inp in inputs.items():
            run = run_variant(inp, variant)
            per[sample] = summarise(inp, run, eom1_reference(inp.market))
            hedge = "bill" if variant == "S1" else "neighbour"
            per[sample]["impulse_path"] = impulse_path(inp, inp.crossings, hedge)
            trials.extend(trial_rows(cid, sample, per[sample], code))
        gates = l0_gates(per["development"], per["validation"]["net"]["dates"])
        admit = admission(per)
        p_one = NormalDist().cdf(-t_min(per["development"]))
        results[variant] = {
            "candidate_id": cid,
            **per,
            "l0_gates": gates,
            "passes_l0": all(gates.values()),
            "book_admission": admit,
            "book_candidate": all(admit.values()),
            "p_one_sided_dev": p_one,
        }
        for name, ok in {**gates, **admit}.items():
            sample = gate_sample(name)
            trials.append(
                _row(
                    cid,
                    sample,
                    code,
                    (
                        f"gate_{name}",
                        float(ok),
                        "pass",
                        int(per["development"]["trades"]),
                        "L0 gate" if name in gates else "book admission check",
                    ),
                )
            )
    ps = {v: results[v]["p_one_sided_dev"] for v in ("S1", "S2")}
    results["holm_secondaries_dev"] = cards.holm_secondaries(ps)
    results["status"] = "complete"
    _write_json(OUT / "results.json", results)
    (OUT / "trials.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in trials), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
