"""L0 batch 55, card OTRPRE-1R (build C): OTRPRE-1 with the on-the-run definition repaired.

Pre-registration: ``research/signals/L0/batch_2026-12-10_b55_repair.md`` (Card B and "Rules for
every build"). Starting code: screen C's frozen batch-33 script
``research/signals/L0/claude/b33c/run_b33c.py``, copied unchanged except for one switch on the
on-the-run definition (``OTR_DEFINITIONS``):

- ``old``: as frozen (``events.new_coupon_issues``: nominal auctions that are not reopenings,
  tenor = round(term_years)).
- ``fixed``: a new issue of tenor k is a nominal auction that is not a reopening (tenor as before),
  or a reopening whose ``security_term`` matches ``^k-Year$`` for k in 2, 3, 5, 7, 10; auctions
  with ``offering_amt_usd`` below USD 1bn are dropped. P (previous on-the-run) = the latest such new
  issue of tenor k auctioned before A.

The definition feeds the frozen R8 (current on-the-runs excluded from brackets) and R12 (OTRPRE-1
events and P) exactly where the frozen code used ``events.new_coupon_issues``. Only OTRPRE-1 H1 (the
decision variant, registered maturity bracket, SOMA fee charged) is run, on the pre-sample
2011-07-01..2017-12-29 and the batch-33 windows 2018-2024; nothing dated 2025-01-01 or later is
read. Costs are desk-v1 through ``ustalpha.eval.desk_cost`` (parameters never printed or written).

Run from the repository root::

    USTALPHA_DATA_DIR=<data> uv run --locked python research/signals/L0/claude/b55c/run_b55c.py
"""

import hashlib
import json
import math
import tempfile
from bisect import bisect_left
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from ustalpha.cashrv import cards, curve, events, financing, marks, pnl, windows
from ustalpha.data import cash
from ustalpha.eval import desk_cost
from ustalpha.screen.verdict import long_run_sd

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261210"
COST_ID: Final = "desk-v1"
SAMPLES: Final = ("presample", "development", "validation", "recent")
OTR_DEFINITIONS: Final = ("old", "fixed")
FIXED_REOPEN_TENORS: Final = (2, 3, 5, 7, 10)
MIN_OFFERING_USD: Final = 1e9  # operational test auctions (USD 25m) are not issues
TRIAL_IDS: Final = {"old": "OTRPRE-1R/old/C", "fixed": "OTRPRE-1R/fixed/C"}
SEAL: Final = date(2025, 1, 1)
NEAR_SESSIONS: Final = 10  # "auctioned within 10 sessions"
TWIN_EXIT: Final = 5  # TWINAUC-1 H1 exit: fifth session after the issue date
PAIR_HOLD: Final = 10  # TWINAUC-1 S2: I .. I+10
SIZE_LOOKBACK: Final = 12
SIZE_CAP: Final = 2.0
EOM_TARGET_YEARS: Final = 5.0
MIN_TRADES: Final = 100
NOMINAL: Final = ("note", "bond")
type FloatArray = NDArray[np.float64]
type Row = dict[str, str | int | float]


@dataclass(frozen=True, slots=True, kw_only=True)
class Spec:
    """One registered rule: card, variant and the carry version that decides it."""

    card: str
    variant: str
    candidate_id: str
    decision: str  # "gc" or "fee"


SPECS: Final = (
    Spec(card="TWINAUC-1", variant="H1", candidate_id="TWINAUC-1/H1/b33", decision="gc"),
    Spec(card="TWINAUC-1", variant="S1", candidate_id="TWINAUC-1/S1/b33", decision="fee"),
    Spec(card="TWINAUC-1", variant="S2", candidate_id="TWINAUC-1/S2/b33", decision="fee"),
    Spec(card="REOPENPRE-1", variant="H1", candidate_id="REOPENPRE-1/H1/b33", decision="fee"),
    Spec(card="REOPENPRE-1", variant="S1", candidate_id="REOPENPRE-1/S1/b33", decision="fee"),
    Spec(card="REOPENPRE-1", variant="S2", candidate_id="REOPENPRE-1/S2/b33", decision="fee"),
    Spec(card="OTRPRE-1", variant="H1", candidate_id="OTRPRE-1/H1/b33", decision="fee"),
    Spec(card="OTRPRE-1", variant="S1", candidate_id="OTRPRE-1/S1/b33", decision="fee"),
    Spec(card="OTRPRE-1", variant="S2", candidate_id="OTRPRE-1/S2/b33", decision="fee"),
)

RULINGS: Final = (
    "R1 Data and seal. Per window, through the cashrv readers only: FedInvest prices (year "
    "partitions up to the window's end year, rows filtered to the window), SOFR/EFFR "
    "(financing.read_rates; the library's standard GC source, so data/macro/sofr.csv is not "
    "needed), SOMA lending details (financing.read_seclending, only the window's year "
    "partitions), and the 11:30 futures marks used only by the library's stale-quote flag. The "
    "security master supplies static terms (type, maturity, original issue date, call date); the "
    "auction file (auction_date <= window end) supplies announcement, auction and issue dates, "
    "reopening flags, offering and accepted amounts. Nothing dated 2025-01-01 or later is read; "
    "the script asserts the latest date read per dataset and records it.",
    "R2 Windows and edges. An event belongs to the window that contains its entry session; it is "
    "traded only if its scheduled exit also lies in that window (the cash readers refuse "
    "cross-window reads); otherwise it is dropped and counted by reason.",
    "R3 Session counting on the FedInvest calendar. 'Session X+k' = k price dates after the first "
    "price date on or after X; 'X-1' = the last price date before X. An entry date that is not a "
    "price date, or is an early close (14:00 close, stale 15:30 mark), moves forward to the next "
    "full session (still after the event's public information, so causal); a scheduled exit on an "
    "early close moves to the next full session. If the entry is then on or after the due exit, "
    "the event is dropped ('zero gap'). The library exit rule then applies (first full session "
    "with EOD marks on every leg; a spike-free one within three sessions, else the third, forced).",
    "R4 Fills and the spike rule. Fills at eod_px (the 15:30 New York market by the FedInvest "
    "audit) on the entry and exit sessions; decisions at 13:00 from the 11:30 survey (buy_px). "
    "Library spike rule for every leg at entry: a buy_px released by 15:30 and |EOD - BUY yield| "
    "<= 10 bp, else no trade (counted). A missing entry mark on any leg: no trade. Missing exit "
    "marks: the library exit rule of R3.",
    "R5 Settlement and carry. ustalpha.cashrv.pnl: T+1 settlement on the bond-market calendar, "
    "coupons paid inside the hold, daily EOD mark-to-market, ACT/360 financing at SOFR (EFFR "
    "before 2018-04-02); long legs pay it and short legs earn it (general collateral). P&L in "
    "yield bp per unit of the USD 3k DV01 of the traded CUSIP; hedge legs sum to that DV01.",
    "R6 GC and SOMA fee double report. Every variant is simulated twice: GC (no specials, an "
    "upper bound for shorts) and fee-charged: every short leg (main or hedge) that appears in "
    "that night's New York Fed SOMA securities-lending results published by 13:00 on the "
    "operation date pays its weighted-average fee above the 5 bp floor (financing.soma_charges, "
    "batch 18c). Decision version: fee-charged whenever the traded CUSIP is short (TWINAUC-1 S1, "
    "REOPENPRE-1 all, OTRPRE-1 all) or a same-maturity special issue is the short hedge "
    "(TWINAUC-1 S2, N short); GC for TWINAUC-1 H1, whose short bracket excludes on-the-runs and "
    "recently auctioned issues. Both are always reported.",
    "R7 Twins. A twin of a maturity date M, as of date T, is a master nominal note or bond (not "
    "TIPS or FRN, non-callable) maturing exactly on M, other than the named CUSIP, with original "
    "issue date before T. Several twins: the largest outstanding par as of T (sum of accepted "
    "amounts of its auctions issued before T; buybacks ignored), ties to CUSIP order.",
    "R8 Current on-the-runs (bracket exclusions): for each tenor 2, 3, 5, 7, 10, 20 (from its "
    "2020-05 return) and 30 years, the latest original nominal issue with issue date on or before "
    "the entry day (events.new_coupon_issues). 'Auctioned within 10 sessions': any nominal CUSIP "
    "with an auction whose date lies within 10 bond-market business days before or after the "
    "entry day, counting only auctions already announced (or held) by the entry day, so the "
    "exclusion is causal.",
    "R9 Strict cash bracket (batch 21, library style cash_bracket_strict). Candidates are the "
    "13:00 survey universe of the entry day (curve.survey_universe without the library's "
    "on-the-run exclusion, then the card's exclusions; stale-quote flagged rows out; nominal, "
    "non-callable, 1.5-30 years). Lower leg = the nearest strictly shorter maturity, higher leg = "
    "the nearest strictly longer maturity, ties at one maturity to CUSIP order (as "
    "events._cash_pair). Weights match the traded CUSIP's DV01 and modified duration at the entry "
    "EOD. No fallback: an event with no leg on one side, an unbracketed duration, or a leg order "
    "outside desk-v1's fitted size range is not traded (counted by reason). Curve end: when no "
    "eligible issue lies on one side at all (the longest 30-year bonds have no longer issue "
    "inside 30 years), the hedge is the single nearest issue on the other side at full DV01 "
    "(the batch 18c single-bond hedge), counted as a curve-end hedge.",
    "R10 TWINAUC-1 events. Every nominal note or bond auction (new or reopening; TIPS, FRNs, bills "
    "out) of N with auction date A, maturity M, announcement D and issue I, whose maturity has a "
    "twin O as of A (R7). H1: long O, short O's bracket excluding N, every other CUSIP maturing on "
    "M, current on-the-runs and recently auctioned CUSIPs; entry eod A, exit eod of session I+5. "
    "S1: short O, long the same-rule bracket chosen on D; entry eod D, exit eod A-1. S2: long O, "
    "short N (DV01-matched single leg); entry at the first full session on or after I with 13:00 "
    "survey prices for both O and N, exit 10 sessions after that entry. O and N need a 13:00 "
    "survey price on the entry day (no stale filter on the traded CUSIP).",
    "R11 REOPENPRE-1 events. Every nominal reopening auction (reopening = true, note or bond) of R "
    "at A announced on D. H1: short R, long R's bracket excluding current on-the-runs other than R "
    "and CUSIPs auctioned within 10 sessions other than R; entry eod D, exit eod A-1. S1: H1 sized "
    "by w = clip(ratio / median ratio of the 12 previous nominal reopenings, 0, 2), ratio = "
    "offering amount / R's accepted par in auctions before A (all public at D), pooled across "
    "tenors, previous = auction date before D; w scales the trade's P&L and its costs linearly. "
    "S2: reopenings of 20-year bonds, short R, long R's twin as of D (old 30-year) instead of the "
    "bracket. Tenor = rounded term_years (2-year auctions that reopen old 7-year notes count as "
    "7y).",
    "R12 OTRPRE-1 events. Every original nominal issue N of tenor k in {2, 3, 5, 7, 10, 20, 30} "
    "(events.new_coupon_issues: no reopenings, no CMBs, 20-year from 2020-05) at A, announced D, "
    "issued I. P = the latest earlier original issue of tenor k (auction date before A); none "
    "(the first new 20-year) means no event. H1: short P, long P's bracket excluding P, N, other "
    "on-the-runs and recently auctioned CUSIPs; entry eod D, exit eod of the session before I. S1: "
    "short P, long P's twin as of D (R7). S2: H1 with the exit at A-1.",
    "R13 Costs. desk-v1 through the library: each leg's order at its own cash bucket (nearest "
    "desk bucket to its remaining maturity) and its own size (share x USD 3k), entry and exit. 2x "
    "cost stress: every order cost doubled (gross - 2 x cost).",
    "R14 Events and errors. A trade = one event; its cluster is its entry session. 'bp/event' = "
    "mean over entry dates of the equal-weighted mean of that date's trades; t = mean / (sd "
    "across dates / sqrt(dates)). Also reported: the per-trade mean with a CR1 cluster-robust t "
    "by date, and the daily ledger (sum of open trades each session, flat days zero) with the "
    "floored t (SE = max(iid, NW10, NW21)) and the NW10 t. 'Year' = the entry year.",
    "R15 L0 gates on development, decision version (batch 18 section 5 with batch 31 and PROCESS "
    "1): (1) net per event > 0, date-clustered t >= 2.0 and floored daily t >= 2.0 (the floored "
    "SE is at least the NW10 SE); (2) power line: the same t >= 2.45; (3) net per event > 0 in at "
    "least two of 2018, 2019, 2020 and no calendar year above 60% of the development daily-ledger "
    "net; (4) gross per trade >= 3x the mean realised round trip; (5) one-session delay (the "
    "library delayed plan: same legs, entry and exit one session later) keeps a positive mean "
    "net per trade; (6) validation MDE = 2 x development sd across dates / sqrt(validation dates) "
    "<= development net per event (PROCESS 1); (7) at least 100 development trades (batch 31: "
    "fewer is underpowered and cannot pass on t).",
    "R16 Book admission (batch 16) and batch 31, decision version: net per event > 0 in "
    "development and validation; development t >= 1.0 (both t's of R14); daily mean without the "
    "five best days > 0 in each window; no calendar year above 40% of development or 60% of "
    "validation daily-ledger net; daily correlation with the EOM-1 cash proxy below 0.3 (full "
    "sample, and on joint active days when there are >= 20) in development and validation; net "
    "per event > 0 in recent. Reported separately from L0. REOPENPRE-1 and OTRPRE-1 are one family "
    "(their daily correlation is reported).",
    "R17 EOM-1 cash proxy (batch 18 C0 item 3): each month, at the session three before the "
    "month's last price date, buy the eligible nominal note nearest 5.0 years to maturity (13:00 "
    "survey universe: on-the-run, first off-the-run and when-issued issues excluded, stale quotes "
    "out; ties to CUSIP), unhedged, USD 3k DV01, exit at the month's last price date (library exit "
    "rule), desk-v1 costs; its daily net ledger is the reference series.",
    "R19 Amendment written after the first complete run (results-informed; disclosed). The "
    "registered maturity bracket (R9, library cash_bracket_strict) left 30-60% of bracket events "
    "unpriced: the nearest shorter and longer maturities often do not bracket the traded "
    "CUSIP's modified duration, because near-identical maturities carry different coupons. A "
    "second run chooses the legs by the 13:00 survey modified duration instead (nearest strictly "
    "lower and higher, ties to CUSIP), weights as R9, and when a leg order falls outside the "
    "desk-v1 fitted size range or the EOD durations no longer bracket, uses the leg nearer in "
    "duration alone at full DV01 (library cash_bracket fallback, batch 18c). Candidate ids carry "
    "'-durbracket'. The registered run is the record and decides; the amended run is reported "
    "beside it as weaker, results-informed evidence. Pair variants (TWINAUC-1 S2, REOPENPRE-1 S2, "
    "OTRPRE-1 S1) have no bracket and are run once.",
    "R18 Diagnostics (no gate). TWINAUC-1: events whose hold spans a month-end E-3..E (E = the "
    "month's last price date) reported apart. By tenor; top-5 share (share of total decision net "
    "from the five best entry dates); the pure yield-change statistic -side x (dy_main - sum of "
    "share x dy_leg) in bp at the EOD marks; SOMA fee coverage (share of trades with a charged "
    "short leg, mean fee bp per trade); Holm over each card's two secondaries' one-sided "
    "development p.",
)


# ------------------------------------------------------------------------------ calendar


def first_on_or_after(sessions: Sequence[date], day: date) -> int:
    """Index of the first session on or after ``day`` (``len(sessions)`` if none)."""
    return bisect_left(sessions, day)


def offset(sessions: Sequence[date], day: date, k: int) -> date | None:
    """Session ``day + k`` (R3): k sessions after the first session on or after ``day``.

    ``k = -1`` gives the last session before ``day``. None if outside the calendar.
    """
    if not sessions or not sessions[0] <= day <= sessions[-1]:
        return None
    j = first_on_or_after(sessions, day) + k
    return sessions[j] if 0 <= j < len(sessions) else None


def entry_session(sessions: Sequence[date], full: Collection[date], day: date) -> date | None:
    """First full session on or after ``day`` inside the calendar (R3), else None."""
    if not sessions or day < sessions[0]:
        return None
    for i in range(first_on_or_after(sessions, day), len(sessions)):
        if sessions[i] in full:
            return sessions[i]
    return None


def month_end_sessions(sessions: Sequence[date], width: int = 3) -> frozenset[date]:
    """Sessions E-width..E of every month, E = the month's last price date (R18)."""
    out: set[date] = set()
    for i, day in enumerate(sessions):
        last = i == len(sessions) - 1 or sessions[i + 1].month != day.month
        if last:
            out.update(sessions[max(0, i - width) : i + 1])
    return frozenset(out)


def spans(sessions: Sequence[date], marked: Collection[date], entry: date, exit_: date) -> bool:
    """True if any marked session lies in [entry, exit_]."""
    lo, hi = first_on_or_after(sessions, entry), first_on_or_after(sessions, exit_)
    return any(day in marked for day in sessions[lo : hi + 1])


def business_shift(day: date, k: int, holidays: Collection[date]) -> date:
    """``day`` shifted by k bond-market business days (R8)."""
    shifted = np.busday_offset(
        np.datetime64(day, "D"),
        k,
        roll="backward" if k >= 0 else "forward",
        holidays=np.asarray(sorted(holidays), dtype="datetime64[D]"),
    )
    return pd.Timestamp(shifted).date()


# ------------------------------------------------------------------------------ reference data


def nominal_master(master: pd.DataFrame) -> pd.DataFrame:
    """Non-callable nominal notes and bonds with dates as ``date`` (R7)."""
    keep = master["security_type"].isin(NOMINAL) & master["call_date"].isna()
    out = master.loc[keep, ["cusip", "maturity", "issue_date"]]
    return out.assign(
        maturity=pd.DatetimeIndex(out["maturity"]).date,
        issue_date=pd.DatetimeIndex(out["issue_date"]).date,
    ).reset_index(drop=True)


def accepted_par(
    auctions: pd.DataFrame, cusips: Collection[str], *, issued_before: date
) -> pd.Series:
    """Accepted par (USD) of each CUSIP's auctions issued before a date (R7)."""
    rows = auctions.loc[
        auctions["cusip"].isin(set(cusips)) & auctions["issue_date"].lt(pd.Timestamp(issued_before))
    ]
    return rows.groupby("cusip")["total_accepted_usd"].sum()


def twin(
    master: pd.DataFrame,
    auctions: pd.DataFrame,
    *,
    maturity: date,
    exclude: str,
    asof: date,
) -> str | None:
    """Largest-outstanding same-maturity nominal twin as of ``asof`` (R7), else None."""
    pool = master.loc[
        np.asarray([m == maturity for m in master["maturity"]], dtype=bool)
        & master["cusip"].ne(exclude)
        & np.asarray([d < asof for d in master["issue_date"]], dtype=bool)
    ]
    if pool.empty:
        return None
    par = accepted_par(auctions, pool["cusip"], issued_before=asof)
    ranked = pool.assign(par=pool["cusip"].map(par).fillna(0.0)).sort_values(
        ["par", "cusip"], ascending=[False, True]
    )
    return str(ranked["cusip"].iloc[0])


def current_otrs(issues: pd.DataFrame, day: date) -> frozenset[str]:
    """Latest original issue of each tenor issued on or before ``day`` (R8)."""
    known = issues.loc[issues["issue_date"].le(pd.Timestamp(day))].sort_values(
        ["issue_date", "auction_date", "cusip"]
    )
    return frozenset(str(c) for c in known.drop_duplicates("tenor", keep="last")["cusip"])


def recently_auctioned(
    auctions: pd.DataFrame, day: date, holidays: Collection[date]
) -> frozenset[str]:
    """Nominal CUSIPs auctioned within 10 business days of ``day``, if known by ``day`` (R8)."""
    lo = pd.Timestamp(business_shift(day, -NEAR_SESSIONS, holidays))
    hi = pd.Timestamp(business_shift(day, NEAR_SESSIONS, holidays))
    stamp = pd.Timestamp(day)
    known = auctions["auction_date"].le(stamp) | auctions["announcement_date"].le(stamp)
    rows = auctions.loc[known & auctions["auction_date"].between(lo, hi)]
    return frozenset(str(c) for c in rows["cusip"])


# ------------------------------------------------------------------------------ window inputs


@dataclass(frozen=True, slots=True, kw_only=True)
class Context:
    """One window's market, survey universe, reference tables and fee schedule."""

    sample: str
    market: pnl.Market
    holidays: frozenset[date]
    survey: Mapping[date, pd.DataFrame]  # non-stale 13:00 rows by day
    quoted: frozenset[tuple[date, str]]  # every 13:00 survey (date, CUSIP), stale included
    auctions: pd.DataFrame  # nominal note and bond auctions, auction_date <= window end
    issues: pd.DataFrame  # original nominal issues with tenor
    master: pd.DataFrame
    fees: pd.DataFrame
    excluded: frozenset[tuple[date, str]]  # OTR, first off-the-run, WI (for the EOM proxy)
    full: frozenset[date]  # full (not early-close) sessions
    duration: Mapping[tuple[date, str], float]  # 13:00 survey modified duration, stale included
    last_read: dict[str, str]
    mode: str = "maturity"  # bracket leg choice: R9 "maturity" (registered) or R19 "duration"
    otr: str = "old"  # on-the-run definition (batch 55): "old" (frozen) or "fixed"

    @property
    def sessions(self) -> tuple[date, ...]:
        """FedInvest price dates of the window."""
        return self.market.sessions


def assert_sealed(days: Sequence[date] | pd.Index, what: str) -> date:
    """Return the latest date read, raising if it is on or after the 2025-01-01 seal."""
    latest = max(pd.Timestamp(d).date() for d in days)
    if latest >= SEAL:
        msg = f"{what}: a date on or after {SEAL} was read ({latest})"
        raise AssertionError(msg)
    return latest


def read_auctions(end: date) -> pd.DataFrame:
    """Nominal note and bond auctions up to ``end`` (no CMBs)."""
    table = pd.read_parquet(
        cash.SECURITIES_DIR / "auctions.parquet",
        columns=[
            "cusip",
            "auction_date",
            "issue_date",
            "announcement_date",
            "maturity",
            "security_type",
            "reopening",
            "cash_management_bill",
            "security_term",
            "term_years",
            "results_at_utc",
            "offering_amt_usd",
            "total_accepted_usd",
        ],
        filters=[("auction_date", "<=", pd.Timestamp(end))],
    )
    keep = table["security_type"].isin(NOMINAL) & ~table["cash_management_bill"].astype(bool)
    return table.loc[keep].reset_index(drop=True)


def new_issues(auctions: pd.DataFrame, otr: str = "old") -> pd.DataFrame:
    """New nominal issues with their tenor under one on-the-run definition (batch 55 Card B).

    ``old``: the frozen ``events.new_coupon_issues`` (no reopenings). ``fixed``: those, plus nominal
    reopenings whose ``security_term`` is exactly ``k-Year`` for k in 2, 3, 5, 7, 10 (tenor k), with
    auctions whose offering amount is below USD 1bn dropped.
    """
    base: pd.DataFrame = events.new_coupon_issues(auctions)
    if otr == "old":
        return base
    if otr != "fixed":
        msg = f"unknown on-the-run definition {otr!r}"
        raise ValueError(msg)
    term = auctions["security_term"].astype("string").str.extract(r"^(\d+)-Year$")[0]
    k = pd.to_numeric(term, errors="coerce")
    reopened = (
        auctions["security_type"].isin(NOMINAL)
        & auctions["reopening"].astype(bool)
        & ~auctions["cash_management_bill"].astype(bool)
        & k.isin(FIXED_REOPEN_TENORS)
    )
    added = auctions.loc[reopened].assign(tenor=k[reopened].astype(int))
    both = pd.concat([base, added])
    small = both["offering_amt_usd"].lt(MIN_OFFERING_USD)
    out: pd.DataFrame = both.loc[~small].sort_values(["auction_date", "cusip"], kind="stable")
    return out


def load(
    sample: str,
    master: pd.DataFrame,
    models: Mapping[str, desk_cost.DeskCost],
    otr: str = "old",
) -> Context:
    """Read one window and build its market, survey and fee schedule (no returns)."""
    _, hi = windows.resolve_range(sample)
    prices = windows.read_cash_prices(sample=sample)
    sessions = curve.survey_calendar(prices, sample=sample)
    holidays = windows.settlement_holidays(sessions, sample=sample)
    rates = financing.read_rates(sample=sample)
    market = pnl.prepare_market(
        prices,
        {},
        rates,
        pnl.OrderCosts(models=models),
        holidays,
        early=windows.EARLY_CLOSES,
        sample=sample,
    )
    auctions = read_auctions(hi)
    state = windows.read_auction_state(sample=sample)
    morning = marks.read_futures_marks(sample=sample, morning=True)
    moves = marks.morning_moves(morning, sessions)
    universe = curve.survey_universe(
        prices, state, moves, holidays, sample=sample, exclude_on_the_run=False
    )
    with tempfile.TemporaryDirectory() as temp:
        lending = financing.read_seclending(sample=sample, scratch=Path(temp))
    fees = financing.soma_charges(lending, market.financing.nights, cutoff_hour=13)[5]
    excluded = curve.excluded_issues(state, list(sessions))
    clean = universe.loc[~universe["stale"].astype(bool)]
    last = {
        "fedinvest_prices": str(assert_sealed(pd.DatetimeIndex(prices["date"]), "prices")),
        "sofr_effr_rates": str(assert_sealed(pd.DatetimeIndex(rates["date"]), "rates")),
        "auctions": str(assert_sealed(pd.DatetimeIndex(auctions["auction_date"]), "auctions")),
        "soma_lending": str(
            assert_sealed(pd.DatetimeIndex(lending["operation_date"]), "seclending")
        ),
        "futures_1130_marks": str(
            assert_sealed([d for f in morning.values() for d in f.index], "futures")
        ),
    }
    return Context(
        sample=sample,
        market=market,
        holidays=frozenset(holidays),
        survey=dict(iter(clean.groupby("date", sort=False))),
        quoted=frozenset(zip(universe["date"], universe["cusip"], strict=True)),
        auctions=auctions,
        issues=new_issues(auctions, otr),
        master=nominal_master(master),
        fees=fees,
        excluded=frozenset(excluded),
        full=frozenset(market.full_sessions),
        duration=dict(
            zip(
                zip(universe["date"], universe["cusip"], strict=True),
                universe["mod_duration"].astype(float),
                strict=True,
            )
        ),
        last_read=last,
        otr=otr,
    )


# ------------------------------------------------------------------------------ events


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    """One registered trade before pricing: the traded CUSIP, side, dates and hedge."""

    key: str  # "<card>/<variant>"
    tenor: int
    auction: date
    main: str
    side: int
    entry: date
    due: date
    hedge: tuple[str, ...]  # (lower, higher) bracket or (single,) same-maturity leg
    weight: float = 1.0
    curve_end: bool = False
    style: str = "cash_single"
    nearest: str = ""


def bracket(
    ctx: Context, day: date, main: str, maturity: date, exclude: Collection[str]
) -> tuple[tuple[str, ...], str] | None:
    """Bracket legs on ``day`` and the single-leg fallback name, else None.

    Mode "maturity" (R9): nearest strictly shorter and longer remaining maturity. Mode "duration"
    (R19): nearest strictly lower and higher 13:00 survey modified duration; the fallback is the
    leg nearer in duration. At a curve end (no eligible issue on one side) the single nearest issue
    on the other side.
    """
    rows = ctx.survey.get(day)
    if rows is None:
        return None
    pool = rows.loc[~rows["cusip"].isin({*exclude, main})]
    if ctx.mode == "duration":
        if (day, main) not in ctx.duration:
            return None
        column, target = "mod_duration", ctx.duration[(day, main)]
    else:
        column = "maturity_years"
        target = float(curve.remaining_years(np.asarray([maturity]), np.asarray([day]))[0])
    lower = pool.loc[pool[column].lt(target)].sort_values(
        [column, "cusip"], ascending=[False, True]
    )
    higher = pool.loc[pool[column].gt(target)].sort_values([column, "cusip"])
    if lower.empty and higher.empty:
        return None
    if lower.empty or higher.empty:
        only = str((higher if lower.empty else lower)["cusip"].iloc[0])
        return (only,), only
    lo, hi = lower.iloc[0], higher.iloc[0]
    near = lo if target - float(lo[column]) <= float(hi[column]) - target else hi
    return (str(lo["cusip"]), str(hi["cusip"])), str(near["cusip"])


def schedule(ctx: Context, start: date, due: date | None) -> tuple[date, date] | str:
    """Entry and due sessions (R2, R3), or the reason the event is dropped."""
    entry = entry_session(ctx.sessions, ctx.full, start)
    if start < ctx.sessions[0]:
        return "entry before window"
    if entry is None or due is None or due > ctx.sessions[-1]:
        return "exit after window"
    if entry >= due:
        return "zero gap"
    return entry, due


def _record(
    out: dict[str, list[Event]], drops: dict[str, Counter[str]], key: str, item: Event | str
) -> None:
    if isinstance(item, str):
        drops.setdefault(key, Counter())[item] += 1
    else:
        out.setdefault(key, []).append(item)


def _bracket_event(
    ctx: Context,
    *,
    key: str,
    tenor: int,
    auction: date,
    main: str,
    side: int,
    when: tuple[date, date] | str,
    exclude: Collection[str],
    weight: float = 1.0,
) -> Event | str:
    if isinstance(when, str):
        return when
    entry, due = when
    if (entry, main) not in ctx.quoted:
        return "traded CUSIP has no 13:00 survey price"
    maturity = (
        ctx.market.cash_marks[main]["maturity"].iloc[0] if main in ctx.market.cash_marks else None
    )
    if maturity is None:
        return "traded CUSIP has no FedInvest marks"
    got = bracket(ctx, entry, main, pd.Timestamp(maturity).date(), exclude)
    if got is None:
        return "no eligible bracket leg"
    legs, nearest = got
    style = "cash_single"
    if len(legs) == 2:
        style = "cash_bracket" if ctx.mode == "duration" else "cash_bracket_strict"
    return Event(
        key=key,
        tenor=tenor,
        auction=auction,
        main=main,
        side=side,
        entry=entry,
        due=due,
        hedge=legs,
        weight=weight,
        curve_end=len(legs) == 1,
        style=style,
        nearest=nearest,
    )


def _pair_event(
    ctx: Context,
    *,
    key: str,
    tenor: int,
    auction: date,
    main: str,
    other: str | None,
    side: int,
    when: tuple[date, date] | str,
) -> Event | str:
    if isinstance(when, str):
        return when
    if other is None:
        return "no same-maturity twin"
    entry, due = when
    if (entry, main) not in ctx.quoted or (entry, other) not in ctx.quoted:
        return "a pair leg has no 13:00 survey price"
    return Event(
        key=key,
        tenor=tenor,
        auction=auction,
        main=main,
        side=side,
        entry=entry,
        due=due,
        hedge=(other,),
    )


def _day(value: Any) -> date:
    return pd.Timestamp(value).date()


def _tenor(term_years: float) -> int:
    return round(term_years)


def _in_window(ctx: Context, day: date) -> bool:
    return ctx.sessions[0] <= day <= ctx.sessions[-1]


def twinauc_events(ctx: Context) -> tuple[dict[str, list[Event]], dict[str, Counter[str]]]:
    """TWINAUC-1 H1, S1 and S2 events of one window (R10)."""
    out: dict[str, list[Event]] = {}
    drops: dict[str, Counter[str]] = {}
    s = ctx.sessions
    rows = ctx.auctions.loc[
        ctx.auctions["auction_date"].ge(pd.Timestamp(s[0]) - pd.Timedelta(days=45))
    ].sort_values(["auction_date", "cusip"])
    for auc in rows.itertuples(index=False):
        a, d, i = _day(auc.auction_date), _day(auc.announcement_date), _day(auc.issue_date)
        n, m, tenor = str(auc.cusip), _day(auc.maturity), _tenor(float(auc.term_years))
        o = twin(ctx.master, ctx.auctions, maturity=m, exclude=n, asof=a)
        if o is None:
            continue
        same = {
            str(c)
            for c, mm in zip(ctx.master["cusip"], ctx.master["maturity"], strict=True)
            if mm == m
        }
        if _in_window(ctx, a):
            when = schedule(ctx, a, offset(s, i, TWIN_EXIT))
            excl = (
                same
                | {n}
                | current_otrs(ctx.issues, a)
                | recently_auctioned(ctx.auctions, a, ctx.holidays)
            )
            ev = _bracket_event(
                ctx,
                key="TWINAUC-1/H1",
                tenor=tenor,
                auction=a,
                main=o,
                side=1,
                when=when,
                exclude=excl - {o},
            )
            _record(out, drops, "TWINAUC-1/H1", ev)
        if _in_window(ctx, d) or _in_window(ctx, a):
            when = schedule(ctx, d, offset(s, a, -1))
            start = when[0] if isinstance(when, tuple) else d
            excl = (
                same
                | {n}
                | current_otrs(ctx.issues, start)
                | recently_auctioned(ctx.auctions, start, ctx.holidays)
            )
            ev = _bracket_event(
                ctx,
                key="TWINAUC-1/S1",
                tenor=tenor,
                auction=a,
                main=o,
                side=-1,
                when=when,
                exclude=excl - {o},
            )
            _record(out, drops, "TWINAUC-1/S1", ev)
        if _in_window(ctx, i) or (_in_window(ctx, a) and i > s[-1]):
            ev = _pair_event(
                ctx,
                key="TWINAUC-1/S2",
                tenor=tenor,
                auction=a,
                main=o,
                other=n,
                side=1,
                when=_pair_schedule(ctx, i, o, n),
            )
            _record(out, drops, "TWINAUC-1/S2", ev)
    return out, drops


def _pair_schedule(ctx: Context, issue: date, a: str, b: str) -> tuple[date, date] | str:
    """S2 entry: first full session on or after I quoting both legs; exit 10 sessions later."""
    s = ctx.sessions
    if issue > s[-1]:
        return "exit after window"
    for k in range(first_on_or_after(s, issue), len(s)):
        day = s[k]
        if day in ctx.full and (day, a) in ctx.quoted and (day, b) in ctx.quoted:
            if k + PAIR_HOLD >= len(s):
                return "exit after window"
            return day, s[k + PAIR_HOLD]
    return "exit after window"


def size_weights(auctions: pd.DataFrame) -> dict[str, float]:
    """REOPENPRE-1 S1 weights by reopening (CUSIP|auction date) key (R11)."""
    reopen = auctions.loc[auctions["reopening"].astype(bool)].sort_values(["auction_date", "cusip"])
    ratios: list[tuple[pd.Timestamp, float]] = []
    out: dict[str, float] = {}
    for row in reopen.itertuples(index=False):
        prior = auctions.loc[
            auctions["cusip"].eq(row.cusip) & auctions["auction_date"].lt(row.auction_date),
            "total_accepted_usd",
        ].sum()
        ratio = float(row.offering_amt_usd) / float(prior) if prior > 0 else math.nan
        history = [r for t, r in ratios if t < row.announcement_date and math.isfinite(r)]
        window = history[-SIZE_LOOKBACK:]
        if len(window) == SIZE_LOOKBACK and math.isfinite(ratio):
            med = float(np.median(window))
            out[f"{row.cusip}|{_day(row.auction_date)}"] = float(np.clip(ratio / med, 0, SIZE_CAP))
        ratios.append((row.auction_date, ratio))
    return out


def reopenpre_events(ctx: Context) -> tuple[dict[str, list[Event]], dict[str, Counter[str]]]:
    """REOPENPRE-1 H1, S1 and S2 events of one window (R11)."""
    out: dict[str, list[Event]] = {}
    drops: dict[str, Counter[str]] = {}
    weights = size_weights(ctx.auctions)
    rows = ctx.auctions.loc[ctx.auctions["reopening"].astype(bool)].sort_values(
        ["auction_date", "cusip"]
    )
    for auc in rows.itertuples(index=False):
        a, d = _day(auc.auction_date), _day(auc.announcement_date)
        if not (_in_window(ctx, d) or _in_window(ctx, a)):
            continue
        r, tenor = str(auc.cusip), _tenor(float(auc.term_years))
        when = schedule(ctx, d, offset(ctx.sessions, a, -1))
        start = when[0] if isinstance(when, tuple) else d
        excl = (
            current_otrs(ctx.issues, start) | recently_auctioned(ctx.auctions, start, ctx.holidays)
        ) - {r}
        h1 = _bracket_event(
            ctx,
            key="REOPENPRE-1/H1",
            tenor=tenor,
            auction=a,
            main=r,
            side=-1,
            when=when,
            exclude=excl,
        )
        _record(out, drops, "REOPENPRE-1/H1", h1)
        w = weights.get(f"{r}|{a}")
        if isinstance(h1, Event) and w is not None:
            _record(
                out,
                drops,
                "REOPENPRE-1/S1",
                Event(**{**_fields(h1), "key": "REOPENPRE-1/S1", "weight": w}),
            )
        elif isinstance(h1, Event):
            _record(out, drops, "REOPENPRE-1/S1", "fewer than 12 earlier reopenings")
        else:
            _record(out, drops, "REOPENPRE-1/S1", h1)
        if tenor == 20:
            other = twin(
                ctx.master, ctx.auctions, maturity=_day(auc.maturity), exclude=r, asof=start
            )
            ev = _pair_event(
                ctx,
                key="REOPENPRE-1/S2",
                tenor=tenor,
                auction=a,
                main=r,
                other=other,
                side=-1,
                when=when,
            )
            _record(out, drops, "REOPENPRE-1/S2", ev)
    return out, drops


def _fields(ev: Event) -> dict[str, Any]:
    return {name: getattr(ev, name) for name in Event.__slots__}


def otrpre_events(ctx: Context) -> tuple[dict[str, list[Event]], dict[str, Counter[str]]]:
    """OTRPRE-1 H1, S1 and S2 events of one window (R12)."""
    out: dict[str, list[Event]] = {}
    drops: dict[str, Counter[str]] = {}
    s = ctx.sessions
    issues = ctx.issues.sort_values(["auction_date", "cusip"])
    for new in issues.itertuples(index=False):
        a, d, i = _day(new.auction_date), _day(new.announcement_date), _day(new.issue_date)
        if not (_in_window(ctx, d) or _in_window(ctx, a)):
            continue
        tenor = int(new.tenor)
        earlier = issues.loc[
            issues["tenor"].eq(tenor) & issues["auction_date"].lt(new.auction_date)
        ]
        if earlier.empty:
            for key in ("OTRPRE-1/H1", "OTRPRE-1/S1", "OTRPRE-1/S2"):
                _record(out, drops, key, "no earlier issue of the tenor")
            continue
        p = str(earlier["cusip"].iloc[-1])
        p_maturity = _day(earlier["maturity"].iloc[-1])
        for key, due in (("OTRPRE-1/H1", offset(s, i, -1)), ("OTRPRE-1/S2", offset(s, a, -1))):
            when = schedule(ctx, d, due)
            start = when[0] if isinstance(when, tuple) else d
            excl = (
                current_otrs(ctx.issues, start)
                | recently_auctioned(ctx.auctions, start, ctx.holidays)
                | {str(new.cusip)}
            ) - {p}
            ev = _bracket_event(
                ctx, key=key, tenor=tenor, auction=a, main=p, side=-1, when=when, exclude=excl
            )
            _record(out, drops, key, ev)
        when = schedule(ctx, d, offset(s, i, -1))
        start = when[0] if isinstance(when, tuple) else d
        other = twin(ctx.master, ctx.auctions, maturity=p_maturity, exclude=p, asof=start)
        ev = _pair_event(
            ctx,
            key="OTRPRE-1/S1",
            tenor=tenor,
            auction=a,
            main=p,
            other=other,
            side=-1,
            when=when,
        )
        _record(out, drops, "OTRPRE-1/S1", ev)
    return out, drops


def all_events(ctx: Context) -> tuple[dict[str, list[Event]], dict[str, Counter[str]]]:
    """Events of every registered variant in one window."""
    out: dict[str, list[Event]] = {}
    drops: dict[str, Counter[str]] = {}
    for build in (twinauc_events, reopenpre_events, otrpre_events):
        got, dropped = build(ctx)
        out.update(got)
        drops.update(dropped)
    return out, drops


# ------------------------------------------------------------------------------ pricing


def to_entry(ev: Event) -> pnl.Entry:
    """Library instruction for one event."""
    if len(ev.hedge) == 2:
        fair = pnl.FairHedge(nearest=ev.nearest, shorter=ev.hedge[0], longer=ev.hedge[1])
    else:
        fair = pnl.FairHedge(nearest=ev.hedge[0])
    return pnl.Entry(
        cusip=ev.main,
        entry_day=ev.entry,
        due=ev.due,
        root=f"{ev.tenor}y",
        style=ev.style,
        side=ev.side,
        fair=fair,
    )


def plan(market: pnl.Market, evs: Sequence[Event]) -> tuple[cards.Plan, list[Event]]:
    """Price events one by one; return the plan and the events that filled, in order."""
    orders: list[cards.PricedTrade] = []
    filled: list[Event] = []
    skipped: Counter[str] = Counter()
    for ev in evs:
        try:
            got = cards.plan_entries(market, [to_entry(ev)])
        except pnl.UnresolvedExitError:
            skipped["exit after window"] += 1
            continue
        except pnl.SizeOutsideFitError:
            skipped["leg order outside the desk-v1 fitted size range"] += 1
            continue
        orders.extend(got.orders)
        filled.extend([ev] * len(got.orders))
        skipped.update(got.skipped)
    return cards.Plan(orders=tuple(orders), skipped=dict(skipped)), filled


# ------------------------------------------------------------------------------ statistics


def cluster_stats(values: FloatArray, clusters: Sequence[object]) -> dict[str, float]:
    """Date-level mean and t (R14) and the per-trade mean with a CR1 cluster SE."""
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


def ledger(market: pnl.Market, sim: cards.Simulation, weights: Sequence[float]) -> pd.DataFrame:
    """Weighted daily ledger of every open trade on every window session (flat days zero)."""
    cols = ["gross_bp", "cost_bp", "net_bp"]
    if not sim.fills:
        return pd.DataFrame(0.0, index=pd.Index(market.sessions), columns=cols)
    flows = pd.concat([f.daily[cols] * w for f, w in zip(sim.fills, weights, strict=True)])
    return flows.groupby(level=0).sum().reindex(market.sessions, fill_value=0.0)


def daily_stats(net: pd.Series) -> dict[str, float]:
    """Floored and NW10 t of a daily ledger, and the mean without the five best days."""
    floor = cards.se_floor(net)
    values = net.to_numpy(dtype=float)
    nw10 = long_run_sd(values, lag=10) / math.sqrt(len(values))
    best5 = net.sort_values(ascending=False).index[:5]
    return {
        "sessions": float(len(net)),
        "net_mean_bp": floor.mean_bp,
        "t_floor": floor.t,
        "t_nw10": floor.mean_bp / nw10 if nw10 > 0 else math.nan,
        "net_mean_ex_best5_days_bp": float(net.drop(best5).sum()) / len(net),
        "usd_per_year_3k": floor.mean_bp * pnl.DV01_USD * 252,
    }


def yield_change(market: pnl.Market, sim: cards.Simulation) -> FloatArray:
    """-side x (dy_main - sum share x dy_leg) in bp between entry and exit EOD (R18)."""
    out = []
    for fill in sim.fills:
        t = fill.trade
        days = (t.entry.entry_day, t.exit)

        def dy(name: str, days: tuple[date, date] = days) -> float:
            frame = market.cash_marks[name]
            return 100 * (
                float(frame.loc[days[1], "yield_pct"]) - float(frame.loc[days[0], "yield_pct"])
            )

        hedge = sum(leg.share * dy(leg.name) for leg in t.cash_legs)
        out.append(-t.entry.side * (dy(t.entry.cusip) - hedge))
    return np.asarray(out, dtype=float)


def correlation(card: pd.Series, ref: pd.Series) -> dict[str, float]:
    """Full-sample and joint-active-day daily correlations (R16)."""
    a = card.reindex(ref.index).fillna(0.0)
    out = {"full": float(np.corrcoef(a, ref)[0, 1]) if a.std() > 0 and ref.std() > 0 else math.nan}
    joint = a.ne(0) & ref.ne(0)
    out["joint_days"] = float(joint.sum())
    out["joint"] = float(np.corrcoef(a[joint], ref[joint])[0, 1]) if joint.sum() >= 20 else math.nan
    return out


def eom_proxy(ctx: Context) -> tuple[pd.Series, int]:
    """EOM-1 cash proxy daily net ledger (R17) and its trade count."""
    s = ctx.sessions
    items: list[pnl.Entry] = []
    for i, day in enumerate(s):
        last = i == len(s) - 1 or s[i + 1].month != day.month
        if not last or i < 3 or s[i - 3] not in ctx.full:
            continue
        entry = s[i - 3]
        rows = ctx.survey.get(entry)
        if rows is None:
            continue
        pool = rows.loc[[(entry, c) not in ctx.excluded for c in rows["cusip"]]]
        if pool.empty:
            continue
        pick = pool.assign(gap=(pool["maturity_years"] - EOM_TARGET_YEARS).abs()).sort_values(
            ["gap", "cusip"]
        )
        items.append(
            pnl.Entry(
                cusip=str(pick["cusip"].iloc[0]),
                entry_day=entry,
                due=day,
                root="eom",
                style="unhedged",
            )
        )
    orders: list[cards.PricedTrade] = []
    for item in items:
        try:
            orders.extend(cards.plan_entries(ctx.market, [item]).orders)
        except pnl.UnresolvedExitError:
            continue
    sim = cards.simulate(ctx.market, cards.Plan(orders=tuple(orders), skipped={}))
    return sim.daily["net_bp"], len(orders)


# ------------------------------------------------------------------------------ one variant


@dataclass(frozen=True, slots=True, kw_only=True)
class Run:
    """One variant in one window: GC, fee-charged and delayed simulations."""

    spec: Spec
    plan: cards.Plan
    filled: tuple[Event, ...]
    gc: cards.Simulation
    fee: cards.Simulation
    delayed: cards.Simulation
    delayed_weights: tuple[float, ...]


def run_variant(ctx: Context, spec: Spec, evs: Sequence[Event]) -> Run:
    """Plan and simulate one variant in one window."""
    priced, filled = plan(ctx.market, evs)
    carry = pnl.Carry(soma=ctx.fees)
    decision = carry if spec.decision == "fee" else pnl.GC
    shifted = cards.delayed_plan(ctx.market, priced)
    weight_of = {(e.main, e.entry): e.weight for e in filled}
    pos = {day: i for i, day in enumerate(ctx.sessions)}
    delayed_weights = tuple(
        weight_of[(o.trade.entry.cusip, ctx.sessions[pos[o.trade.entry.entry_day] - 1])]
        for o in shifted.orders
    )
    return Run(
        spec=spec,
        plan=priced,
        filled=tuple(filled),
        gc=cards.simulate(ctx.market, priced),
        fee=cards.simulate(ctx.market, priced, carry),
        delayed=cards.simulate(ctx.market, shifted, decision),
        delayed_weights=delayed_weights,
    )


def _by(values: FloatArray, groups: Sequence[object], labels: Sequence[object]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    frame = pd.DataFrame({"v": values, "g": list(groups), "k": list(labels)})
    for label, block in frame.groupby("k", sort=True):
        st = cluster_stats(block["v"].to_numpy(dtype=float), list(block["g"]))
        out[str(label)] = {
            "dates": st["dates"],
            "trades": st["trades"],
            "net_bp_per_event": st["mean_per_event"],
            "t_dates": st["t_dates"],
        }
    return out


def summarise(ctx: Context, run: Run, eom: pd.Series, me: frozenset[date]) -> dict[str, Any]:
    """Every reported statistic of one variant in one window."""
    n = len(run.filled)
    if n == 0:
        return {"trades": 0, "skipped": run.plan.skipped}
    w = np.asarray([e.weight for e in run.filled], dtype=float)
    gc, fee = run.gc.trades.reset_index(drop=True), run.fee.trades.reset_index(drop=True)
    gross = w * gc["gross_bp"].to_numpy(dtype=float)
    cost = w * gc["cost_bp"].to_numpy(dtype=float)
    net_gc = w * gc["net_bp"].to_numpy(dtype=float)
    net_fee = w * fee["net_bp"].to_numpy(dtype=float)
    net = net_fee if run.spec.decision == "fee" else net_gc
    groups = [e.entry for e in run.filled]
    sim = run.fee if run.spec.decision == "fee" else run.gc
    daily = ledger(ctx.market, sim, list(w))
    idx = pd.DatetimeIndex(daily.index)
    total = float(daily["net_bp"].sum())
    years: dict[str, Any] = {}
    for year, st in _by(net, groups, [g.year for g in groups]).items():
        share = (
            float(daily.loc[idx.year == int(year), "net_bp"].sum()) / total
            if total > 0
            else math.nan
        )
        years[year] = {**st, "daily_net_share_of_total": share}
    by_date = pd.Series(net).groupby(pd.Index(groups)).sum().sort_values(ascending=False)
    delayed = run.delayed.trades
    dw = np.asarray(run.delayed_weights, dtype=float)
    near = [spans(ctx.sessions, me, f.trade.entry.entry_day, f.trade.exit) for f in sim.fills]
    soma = w * fee["soma_bp"].to_numpy(dtype=float)
    charged = np.asarray([f.charged_shorts > 0 for f in run.fee.fills], dtype=bool)
    yc = yield_change(ctx.market, sim)
    return {
        "trades": n,
        "skipped": run.plan.skipped,
        "forced_exits": int(gc["forced"].sum()),
        "mean_weight": float(w.mean()),
        "gross": cluster_stats(gross, groups),
        "net_gc": cluster_stats(net_gc, groups),
        "net_fee": cluster_stats(net_fee, groups),
        "net": cluster_stats(net, groups),
        "net_cost2x": cluster_stats(gross - 2 * cost - (net_gc - net), groups),
        "round_trip_bp_per_trade": float(cost.mean()),
        "gross_over_round_trip": float(gross.mean() / cost.mean()) if cost.mean() > 0 else math.nan,
        "cash_bp_per_trade": float((w * gc["cash_bp"].to_numpy(dtype=float)).mean()),
        "hedge_bp_per_trade": float((w * gc["hedge_bp"].to_numpy(dtype=float)).mean()),
        "hit_rate_net": float((net > 0).mean()),
        "daily": daily_stats(daily["net_bp"]),
        "daily_gc": daily_stats(ledger(ctx.market, run.gc, list(w))["net_bp"]),
        "by_year": years,
        "by_tenor": _by(net, groups, [f"{e.tenor}y" for e in run.filled]),
        "near_month_end": _by(net, groups, ["spans_me" if x else "no_me" for x in near]),
        "top5_dates_share": float(by_date.iloc[:5].sum()) / float(by_date.sum())
        if by_date.sum() > 0
        else math.nan,
        "delay_net_bp_per_trade": float((dw * delayed["net_bp"].to_numpy(dtype=float)).mean())
        if len(delayed)
        else math.nan,
        "delay_gross_bp_per_trade": float((dw * delayed["gross_bp"].to_numpy(dtype=float)).mean())
        if len(delayed)
        else math.nan,
        "delay_trades": len(delayed),
        "soma_charged_share": float(charged.mean()),
        "soma_fee_bp_per_trade": float(soma.mean()),
        "yield_change_bp": cluster_stats(w * yc, groups),
        "eom1_corr": correlation(daily["net_bp"], eom),
        "fallbacks": dict(Counter(gc["fallback"].astype(str))),
    }


# ------------------------------------------------------------------------------ verdicts


def t_min(s: Mapping[str, Any]) -> float:
    """The smaller of the date-clustered and floored daily t (R15)."""
    return min(float(s["net"]["t_dates"]), float(s["daily"]["t_floor"]))


def l0_gates(dev: Mapping[str, Any], val_dates: float) -> dict[str, bool]:
    """R15 gates on development."""
    if not dev.get("trades"):
        return {"trades_at_least_100": False}
    mean = float(dev["net"]["mean_per_event"])
    years = [
        dev["by_year"].get(str(y), {}).get("net_bp_per_event", math.nan) for y in (2018, 2019, 2020)
    ]
    shares = [v["daily_net_share_of_total"] for v in dev["by_year"].values()]
    mde = 2 * float(dev["net"]["sd_dates"]) / math.sqrt(val_dates) if val_dates > 0 else math.inf
    return {
        "t_at_least_2": bool(mean > 0 and t_min(dev) >= 2.0),
        "power_t_at_least_2_45": bool(mean > 0 and t_min(dev) >= 2.45),
        "sign_and_year_share": bool(
            sum(v > 0 for v in years if math.isfinite(v)) >= 2
            and all(math.isfinite(x) and x <= 0.60 for x in shares)
        ),
        "gross_3x_round_trip": bool(dev["gross_over_round_trip"] >= 3.0),
        "delay_net_positive": bool(dev["delay_net_bp_per_trade"] > 0),
        "validation_mde": bool(mde <= mean),
        "trades_at_least_100": bool(dev["trades"] >= MIN_TRADES),
    }


def admission(res: Mapping[str, Mapping[str, Any]]) -> dict[str, bool]:
    """R16 book admission and the batch-31 recent check."""
    dev, val, rec = res["development"], res["validation"], res["recent"]
    if not (dev.get("trades") and val.get("trades")):
        return {"traded_in_development_and_validation": False}

    def year_cap(s: Mapping[str, Any], cap: float) -> bool:
        shares = [v["daily_net_share_of_total"] for v in s["by_year"].values()]
        return float(s["daily"]["net_mean_bp"]) > 0 and all(
            math.isfinite(x) and x <= cap for x in shares
        )

    def eom_ok(s: Mapping[str, Any]) -> bool:
        c = s["eom1_corr"]
        full, joint = c["full"], c["joint"]
        return bool(
            (not math.isfinite(full) or full < 0.3) and (not math.isfinite(joint) or joint < 0.3)
        )

    return {
        "net_dev_positive": bool(dev["net"]["mean_per_event"] > 0),
        "net_val_positive": bool(val["net"]["mean_per_event"] > 0),
        "dev_t_at_least_1": bool(t_min(dev) >= 1.0),
        "ex_best5_days_positive_dev": bool(dev["daily"]["net_mean_ex_best5_days_bp"] > 0),
        "ex_best5_days_positive_val": bool(val["daily"]["net_mean_ex_best5_days_bp"] > 0),
        "year_share_dev_le_40pct": year_cap(dev, 0.40),
        "year_share_val_le_60pct": year_cap(val, 0.60),
        "eom1_corr_below_0_3_dev": eom_ok(dev),
        "eom1_corr_below_0_3_val": eom_ok(val),
        "recent_net_positive": bool(rec.get("trades") and rec["net"]["mean_per_event"] > 0),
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


def write_json(path: Path, payload: Mapping[str, Any]) -> None:
    """Write a JSON file with non-finite numbers as null."""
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
    """Finite metrics of one variant and window in the trials.jsonl format (no nulls)."""
    note = "OTRPRE-1R build C (Claude), L0 batch 55 Card B; rulings in L0/claude/b55c"
    if not s.get("trades"):
        return [_row(cid, sample, code, ("trades", 0.0, "count", 0, note))]
    dates, trades = int(s["net"]["dates"]), int(s["trades"])
    days = int(s["daily"]["sessions"])
    items: list[Item] = [
        ("trades", trades, "count", trades, note),
        ("dates", dates, "count", dates, note),
        ("gross_bp_per_event", s["gross"]["mean_per_event"], "bp", dates, note),
        ("net_bp_per_event", s["net"]["mean_per_event"], "bp", dates, note),
        ("net_t_dates", s["net"]["t_dates"], "t", dates, note),
        ("net_t_cr1", s["net"]["t_cr1"], "t", trades, note),
        ("net_gc_bp_per_event", s["net_gc"]["mean_per_event"], "bp", dates, note),
        ("net_fee_bp_per_event", s["net_fee"]["mean_per_event"], "bp", dates, note),
        ("net_daily_t_floor", s["daily"]["t_floor"], "t", days, note),
        ("net_daily_t_nw10", s["daily"]["t_nw10"], "t", days, note),
        ("net_daily_bp", s["daily"]["net_mean_bp"], "bp", days, note),
        ("round_trip_bp_per_trade", s["round_trip_bp_per_trade"], "bp", trades, note),
        ("gross_over_round_trip", s["gross_over_round_trip"], "ratio", trades, note),
        ("net_cost2x_bp_per_event", s["net_cost2x"]["mean_per_event"], "bp", dates, note),
        ("top5_dates_share", s["top5_dates_share"], "ratio", dates, note),
        ("net_ex_best5_days_daily_bp", s["daily"]["net_mean_ex_best5_days_bp"], "bp", days, note),
        ("delay_net_bp_per_trade", s["delay_net_bp_per_trade"], "bp", int(s["delay_trades"]), note),
        ("eom1_cash_proxy_corr", s["eom1_corr"]["full"], "corr", days, note),
        ("yield_change_bp_per_event", s["yield_change_bp"]["mean_per_event"], "bp", dates, note),
    ]
    items.extend(
        (f"net_bp_per_event_{year}", block["net_bp_per_event"], "bp", int(block["dates"]), note)
        for year, block in s["by_year"].items()
    )
    return [_row(cid, sample, code, item) for item in items if math.isfinite(float(item[1]))]


def gate_sample(name: str) -> str:
    """Sample label of a gate row."""
    if name.startswith("recent"):
        return "recent"
    return "validation" if "_val" in name else "development"


def event_counts(
    evs: Mapping[str, list[Event]], drops: Mapping[str, Counter[str]]
) -> dict[str, Any]:
    """Events, entry dates and drop reasons per variant (no returns)."""
    keys = sorted({*evs, *drops})
    return {
        key: {
            "events": len(evs.get(key, [])),
            "dates": len({e.entry for e in evs.get(key, [])}),
            "by_tenor": dict(Counter(f"{e.tenor}y" for e in evs.get(key, []))),
            "curve_end_single_hedge": sum(e.curve_end for e in evs.get(key, [])),
            "dropped": dict(drops.get(key, Counter())),
        }
        for key in keys
    }


DURATION_KEYS: Final = (
    "TWINAUC-1/H1",
    "TWINAUC-1/S1",
    "REOPENPRE-1/H1",
    "REOPENPRE-1/S1",
    "OTRPRE-1/H1",
    "OTRPRE-1/S2",
)


def run_mode(
    ctxs: Mapping[str, Context],
    built: Mapping[str, tuple[dict[str, list[Event]], dict[str, Counter[str]]]],
    *,
    specs: Sequence[Spec],
    eom: Mapping[str, pd.Series],
    code: str,
    suffix: str,
) -> tuple[dict[str, Any], list[Row]]:
    """Every variant of one bracket mode on the three windows."""
    results: dict[str, Any] = {}
    trials: list[Row] = []
    daily_by: dict[str, dict[str, pd.Series]] = {}
    for spec in specs:
        key = f"{spec.card}/{spec.variant}"
        cid = spec.candidate_id + suffix
        per: dict[str, Any] = {}
        for sample, ctx in ctxs.items():
            run = run_variant(ctx, spec, built[sample][0].get(key, []))
            per[sample] = summarise(ctx, run, eom[sample], month_end_sessions(ctx.sessions))
            sim = run.fee if spec.decision == "fee" else run.gc
            daily_by.setdefault(key, {})[sample] = ledger(
                ctx.market, sim, [e.weight for e in run.filled]
            )["net_bp"]
            trials.extend(trial_rows(cid, sample, per[sample], code))
        val_dates = float(per["validation"].get("net", {}).get("dates", 0.0))
        gates = l0_gates(per["development"], val_dates)
        admit = admission(per)
        dev = per["development"]
        p_one = NormalDist().cdf(-t_min(dev)) if dev.get("trades") else 1.0
        results[key] = {
            "candidate_id": cid,
            "decision_version": spec.decision,
            **per,
            "l0_gates": gates,
            "passes_l0": all(gates.values()),
            "book_admission": admit,
            "book_candidate": all(admit.values()),
            "p_one_sided_dev": p_one,
        }
        n_dev = int(dev.get("trades", 0))
        for name, ok in {**gates, **admit}.items():
            kind = "L0 gate" if name in gates else "book admission check"
            trials.append(
                _row(cid, gate_sample(name), code, (f"gate_{name}", float(ok), "pass", n_dev, kind))
            )
    results["holm_secondaries_dev"] = {
        card: cards.holm_secondaries(
            {
                v: results[f"{card}/{v}"]["p_one_sided_dev"]
                for v in ("S1", "S2")
                if f"{card}/{v}" in results
            }
        )
        for card in ("TWINAUC-1", "REOPENPRE-1", "OTRPRE-1")
    }
    if "REOPENPRE-1/H1" in daily_by and "OTRPRE-1/H1" in daily_by:
        results["family_corr_reopenpre_otrpre_h1"] = {
            s: correlation(daily_by["REOPENPRE-1/H1"][s], daily_by["OTRPRE-1/H1"][s]) for s in ctxs
        }
    return results, trials


def previous_otrs(ctx: Context) -> dict[tuple[str, date], tuple[int, str | None]]:
    """(N, A) -> (tenor, P) for every R12 new issue whose D or A lies in the window (no returns)."""
    issues = ctx.issues.sort_values(["auction_date", "cusip"])
    out: dict[tuple[str, date], tuple[int, str | None]] = {}
    for cusip, auction, announced, tenor in zip(
        issues["cusip"].astype(str),
        issues["auction_date"],
        issues["announcement_date"],
        issues["tenor"].astype(int),
        strict=True,
    ):
        a, d = _day(auction), _day(announced)
        if not (_in_window(ctx, d) or _in_window(ctx, a)):
            continue
        earlier = issues.loc[issues["tenor"].eq(tenor) & issues["auction_date"].lt(auction)]
        p = None if earlier.empty else str(earlier["cusip"].iloc[-1])
        out[(cusip, a)] = (int(tenor), p)
    return out


def definition_changes(old: Context, fixed: Context) -> dict[str, list[dict[str, Any]]]:
    """New issues added or removed by the fixed definition and P values it changes (step 0)."""
    a, b = previous_otrs(old), previous_otrs(fixed)

    def item(key: tuple[str, date], tenor: int, **extra: Any) -> dict[str, Any]:
        return {"cusip": key[0], "auction_date": key[1].isoformat(), "tenor": tenor, **extra}

    return {
        "added": [item(k, b[k][0], previous_otr=b[k][1]) for k in sorted(b.keys() - a.keys())],
        "removed": [item(k, a[k][0], previous_otr=a[k][1]) for k in sorted(a.keys() - b.keys())],
        "previous_otr_changed": [
            item(k, b[k][0], previous_otr_old=a[k][1], previous_otr_fixed=b[k][1])
            for k in sorted(a.keys() & b.keys())
            if a[k] != b[k]
        ],
    }


def headline(s: Mapping[str, Any]) -> dict[str, Any]:
    """The Card B report line of one definition and window."""
    if not s.get("trades"):
        return {"trades": 0}
    years = {y: v["net_bp_per_event"] for y, v in s["by_year"].items()}
    return {
        "trades": s["trades"],
        "dates": s["net"]["dates"],
        "gross_bp_per_event": s["gross"]["mean_per_event"],
        "net_bp_per_event": s["net"]["mean_per_event"],
        "net_t_dates": s["net"]["t_dates"],
        "net_t_cr1": s["net"]["t_cr1"],
        "net_daily_t_floor": s["daily"]["t_floor"],
        "net_cost2x_bp_per_event": s["net_cost2x"]["mean_per_event"],
        "delay_net_bp_per_trade": s["delay_net_bp_per_trade"],
        "years_positive": sum(v > 0 for v in years.values() if math.isfinite(v)),
        "years": len(years),
        "net_bp_per_event_by_year": years,
        "gross_over_round_trip": s["gross_over_round_trip"],
    }


def main() -> None:
    """Run OTRPRE-1 H1 under both on-the-run definitions; write results and trials."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    master = pd.read_parquet(cash.SECURITIES_DIR / "securities.parquet")
    models = desk_cost.load()
    spec = next(x for x in SPECS if x.card == "OTRPRE-1" and x.variant == "H1")
    key = f"{spec.card}/{spec.variant}"
    olds = {sample: load(sample, master, models) for sample in SAMPLES}
    ctxs = {
        "old": olds,
        "fixed": {
            sample: replace(ctx, issues=new_issues(ctx.auctions, "fixed"), otr="fixed")
            for sample, ctx in olds.items()
        },
    }
    built = {otr: {s: otrpre_events(c) for s, c in by.items()} for otr, by in ctxs.items()}
    pre: dict[str, Any] = {
        "batch": "L0 batch 55 Card B: OTRPRE-1R (build C, from b33c)",
        "run_id": RUN_ID,
        "decision_variant": spec.candidate_id + " (registered maturity bracket, SOMA fee)",
        "rulings": list(RULINGS),
        "windows": {s: [str(d) for d in windows.resolve_range(s)] for s in SAMPLES},
        "last_date_read": {s: c.last_read for s, c in olds.items()},
        "definition_changes": {s: definition_changes(olds[s], ctxs["fixed"][s]) for s in SAMPLES},
        "events": {
            otr: {s: event_counts(*built[otr][s]).get(key, {}) for s in SAMPLES} for otr in ctxs
        },
    }
    write_json(OUT / "results.json", {**pre, "status": "definitions and event counts; no returns"})
    results: dict[str, Any] = dict(pre)
    trials: list[Row] = []
    for otr, by in ctxs.items():
        for sample, ctx in by.items():
            # The EOM-1 proxy fails on the pre-sample (PRESAMPLE.md) and decides nothing here.
            eom = pd.Series(0.0, index=pd.DatetimeIndex(ctx.sessions))
            run = run_variant(ctx, spec, built[otr][sample][0].get(key, []))
            full = summarise(ctx, run, eom, month_end_sessions(ctx.sessions))
            trials.extend(
                r
                for r in trial_rows(TRIAL_IDS[otr], sample, full, code)
                if r["metric"] != "round_trip_bp_per_trade"
            )
            full.pop("eom1_corr", None)
            # Realised cost per trade is not written (desk cost figures stay private).
            full.pop("round_trip_bp_per_trade", None)
            results.setdefault("full", {}).setdefault(otr, {})[sample] = full
            results.setdefault("headline", {}).setdefault(otr, {})[sample] = headline(full)
    fixed = results["headline"]["fixed"]["presample"]
    results["decision_inputs_presample_fixed"] = {
        "floored_t_at_least_2": bool(fixed.get("net_daily_t_floor", -math.inf) >= 2.0),
        "net_positive": bool(fixed.get("net_bp_per_event", -math.inf) > 0),
        "net_cost2x_positive": bool(fixed.get("net_cost2x_bp_per_event", -math.inf) > 0),
        "delay_net_positive": bool(fixed.get("delay_net_bp_per_trade", -math.inf) > 0),
    }
    results["status"] = "complete"
    write_json(OUT / "results.json", results)
    (OUT / "trials.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in trials), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
