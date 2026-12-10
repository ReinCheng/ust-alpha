# ruff: noqa: PLR0911, PLR0912, PLR0915, PLR0917
"""OTRPRE-1R build D: batch 33 screen D with the on-the-run definition switchable (batch 55).

Binding rules: ``research/signals/L0/batch_2026-12-10_b55_repair.md`` (Card B). This is
``claude/b33d/run_b33d.py`` (sha256 eab8f3e7...) copied, with one rule change: R6 (and R13, which
uses it) take a switch ``otr`` = 'old' (as frozen) or 'fixed' (B55 below). Everything else (rulings
R1-R16, amendment A1, costs, statistics) is unchanged; only OTRPRE-1 H1 (the decision variant) is
run, on the presample 2011-07-01..2017-12-29 and the batch 33 windows 2018-2024. Costs are desk-v1
through ``ustalpha.cashrv.pnl.OrderCosts`` (parameters never printed or written). Nothing dated
2025-01-01 or later is loaded.

Run from the worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b55d/run_b55d.py
"""

import hashlib
import json
import math
import tempfile
from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from ustalpha.cashrv import curve, financing, windows
from ustalpha.cashrv.cards import se_floor
from ustalpha.cashrv.pnl import OrderCosts, SizeOutsideFitError, bracket_weights
from ustalpha.data import cash
from ustalpha.eval import desk_cost

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r1-20261210"
COST_ID: Final = "desk-v1"
SAMPLES: Final = ("presample", "development", "validation", "recent")
OTR_MODES: Final = ("old", "fixed")
FIXED_REOPEN_TENORS: Final = (2, 3, 5, 7, 10)
MIN_OFFERING_USD: Final = 1e9
H1_ID: Final = "OTRPRE-1/H1/d_to_i1"
REF_PRESAMPLE: Final = (
    Path(__file__).resolve().parents[3] / "OTRPRE-1" / "presample" / "results_d.json"
)
REF_B33D: Final = Path(__file__).resolve().parents[1] / "b33d" / "results.json"
SEAL: Final = date(2025, 1, 1)
NOMINAL: Final = ("MARKET BASED NOTE", "MARKET BASED BOND")
TENORS: Final = (2, 3, 5, 7, 10, 20, 30)
NEW_20Y: Final = date(2020, 5, 1)
DECISION_HOUR: Final = 13
SPIKE_BP: Final = 10.0
FEE_FLOOR_BP: Final = 5.0
FEE_TOLERANCE_DAYS: Final = 3
RECENT_SESSIONS: Final = 10
MIN_BRACKET_YEARS: Final = 1.0
EXIT_STEPS: Final = 4
S2_ENTRY_STEPS: Final = 4
MIN_EVENTS: Final = 100
SIZE_MEDIAN_N: Final = 12
SIZE_CAP: Final = 2.0
EOM_TERM_YEARS: Final = 5.0
EOM_LEAD: Final = 3
MONTH_END_SPAN: Final = 3
type FloatArray = NDArray[np.float64]
type Json = dict[str, object]

RULINGS: Final = (
    "R1 Data and seal. FedInvest prices per window through windows.read_cash_prices (year "
    "partitions and dates filtered before loading); SOFR/EFFR through financing.read_rates; SOMA "
    "lending details through financing.read_seclending (only the window's year partitions are "
    "visible); the bond calendar through windows.settlement_holidays and market_closures. "
    "auctions.parquet is filtered to auction_date < 2025-01-01 and the security master to "
    "first_auction_date < 2025-01-01 (only maturity, type, coupon, call date and issue date are "
    "used). data/macro/sofr.csv is not read: the funding table carries the same SOFR with release"
    " times. The run asserts the latest price, rate and lending date loaded is before 2025-01-01.",
    "R2 Universe and marks. Nominal fixed-coupon non-callable notes and bonds (FedInvest MARKET "
    "BASED NOTE/BOND; auctions security_type note/bond, no TIPS, FRN or bills). Execution at "
    "eod_px of the session (batch 18 section 2). A mark is usable when eod_px gives a finite "
    "dirty price, DV01 and modified duration (street yield, T+1 settlement on the bond calendar),"
    " buy_px was released by 13:00 New York that day, and |eod yield - buy yield| <= 10 bp (18b "
    "spike rule).",
    "R3 Sessions and windows. Offsets count FedInvest survey sessions of the window. A trade "
    "belongs to the window that contains its entry session and must exit inside it; an event "
    "whose due exit lies beyond the window's last session is dropped as 'edge' (no trade spans "
    "two windows). An entry session that is a SIFMA early close is dropped ('early_close_entry')."
    " The event (cluster) date of a trade is its entry session; trades sharing an entry session "
    "form one event.",
    "R4 Clock. 'eod of X' is the session X itself; 'X-1' is the last session before X; 'I+k' is "
    "the last session on or before I plus k sessions. Exit: the due session or the next three "
    "that is not an early close on which every leg has a usable mark; else the first of them on "
    "which every leg has an eod price (forced, counted); else dropped ('no_exit'). Entry is never"
    " moved: every leg must have a usable mark on the entry session ('no_entry_mark' otherwise), "
    "except TWINAUC S2 (R11). An event with exit session <= entry session is dropped "
    "('zero_gap').",
    "R5 Strict cash bracket (batch 21). On the entry session, among usable nominal notes and "
    "bonds with at least 1 year to maturity, not excluded: the shorter leg is the latest maturity"
    " strictly before the traded CUSIP's (ties: CUSIP order), the longer leg the earliest "
    "maturity strictly after. DV01 shares (w_L, w_H) sum to 1 and match the traded CUSIP's "
    "modified duration (pnl.bracket_weights). If the duration is not bracketed "
    "('bracket_duration') or a hedge order of w x USD 3k DV01 is outside the desk-v1 fitted size "
    "range ('bracket_size'), the event is dropped, with no single-bond fallback. Exclusions for "
    "every bracket: the traded CUSIP; the current on-the-runs (R6); CUSIPs auctioned within 10 "
    "sessions, meaning any nominal auction dated from the 10th session before entry to the entry "
    "session, or an auction already announced by the entry session and dated after it up to the "
    "scheduled exit session; plus each card's own exclusions (TWINAUC: N and every CUSIP maturing"
    " on M; OTRPRE: P and N).",
    "R6 On-the-runs and tenors. A new issue is a nominal auction that is not a reopening with "
    "round(term_years) in {2,3,5,7,10,20,30} (20 only from 2020-05-01). The current on-the-run "
    "set on day d is, per tenor, the latest new issue auctioned on or before d and, when that "
    "issue has not yet been issued on d, also the previous new issue (still the traded on-the-run"
    " until issue). An event's tenor is round(term_years) of the auctioned security.",
    "R7 Twins and outstanding. A twin of a CUSIP with maturity M on day d is another nominal "
    "non-callable note or bond in the master with maturity exactly M and issue date before d. "
    "Outstanding par on d = sum of total_accepted_usd over the CUSIP's nominal auctions dated "
    "before d (buybacks and SOMA holdings ignored). With several twins, the largest outstanding, "
    "ties to CUSIP order. A twin without a usable mark at entry drops the event "
    "('no_entry_mark').",
    "R8 P&L. Each leg is sized at entry in DV01 (one-bp bump of the entry eod yield, fixed for "
    "the trade): the traded CUSIP at USD 3k DV01 (one unit), bracket legs at w_L and w_H units, a"
    " same-maturity pair hedge at one unit. Leg return per unit DV01 = (dirty price change + "
    "coupons with entry settle < coupon date <= mark settle - entry dirty price x ACT/360 SOFR "
    "over the nights between the T+1 settlement dates (EFFR before 2018-04-02)) / entry DV01; a "
    "short leg earns that financing (general collateral, 'GC'). Results are bp of yield per unit "
    "DV01 of the traded CUSIP (USD = bp x 3,000). Daily mark-to-market at each usable eod (an "
    "unusable mark carries the previous value) gives the daily series.",
    "R9 SOMA fee (batch 18c). Every short cash leg is also charged its SOMA securities-lending "
    "weighted-average fee above 5 bp a year (ACT/360 on its entry dirty price) for every financed"
    " night whose effective operation date (the latest operation on or before the night, at most "
    "3 calendar days earlier, published by the end of its own New York day) lists the CUSIP; "
    "nights where it is not listed cost nothing. 'fee' results include this charge; 'GC' results "
    "do not and are an upper bound. Every variant is decided on the fee version (equal to GC when"
    " no short leg is listed above 5 bp). The share of trades whose short legs were listed at all"
    " is reported.",
    "R10 Costs. desk-v1 at USD 3k DV01 per order through pnl.OrderCosts: each leg is charged one "
    "order at entry and one at exit at its own share of USD 3k DV01 and its own cash bucket "
    "(curve.cash_bucket of remaining maturity on the order date); the order cost in bp of the leg"
    " times its share. A bracket trade is six orders, a pair trade four. Stress: all costs "
    "doubled. The round trip is reported only as the ratio gross / round trip; no cost parameter "
    "is printed.",
    "R11 TWINAUC-1. Events: nominal auctions (new or reopening) dated A in the window of N with "
    "maturity M having a twin O (R7, issue before A). H1: long O, short its bracket, entry eod of"
    " A, exit eod of I+5 (I = N's issue date). S1: short O, long its bracket, entry eod of the "
    "announcement day D, exit eod of A-1 (the twin chosen with issue date before D). S2: long O, "
    "short N at one unit each, entry at the first session from I to I+3 on which N and O both "
    "have usable marks (N's first FedInvest session), exit eod of I+10. Month-end: a hold whose "
    "sessions include any of the last four sessions of a month (E-3..E) is reported apart.",
    "R12 REOPENPRE-1. Events: nominal reopening auctions A of CUSIP R announced on D. H1: short "
    "R, long its bracket (excluding on-the-runs other than R and recent auctions), entry eod of "
    "D, exit eod of A-1. S1: H1 scaled by w = clip(ratio / median of the 12 previous reopenings' "
    "ratios, 0, 2), ratio = offering_amt_usd / R's outstanding par before A; 'previous' = nominal"
    " reopenings announced before D (all public at D); gross, fee and costs all scale by w (cost "
    "at the 3k-order rate, a linear approximation). S2: the 20-year subset, short R, long R's "
    "same-maturity twin (R7, issued before D) at one unit instead of the bracket.",
    "R13 OTRPRE-1. Events: new-issue auctions (R6) of tenor k at A, announced D, issued I. P = "
    "the latest new issue of tenor k auctioned before A (no P: dropped 'no_otr'). H1: short P, "
    "long its bracket (excluding P, N, the other on-the-runs and recent auctions), entry eod of "
    "D, exit eod of the session before I. S1: the subset where P has a twin (R7, issued before "
    "D): short P, long the twin at one unit. S2: H1 with exit at eod of A-1.",
    "R14 Statistics. Per event (entry session) the equal-weight mean of its trades; 'net/gross "
    "per event' are means over events and 't (date-clustered)' is mean / (sd / sqrt(events)). "
    "Also: a CR1 cluster-by-date t over trades; the daily series (each trade weighted 1 / trades "
    "in its event, every window session, zero when flat) with batch 18b's floored t (SE = max of "
    "iid, NW10, NW21; cashrv.cards.se_floor); the card's yield statistic (position-signed yield "
    "change of the legs, positive when the trade gains on yields); by year (entry year); top-5 "
    "share (best five event nets over total net); 2x-cost stress; fee version; GC version; the "
    "one-session delay check (entry and exit one session later, legs re-selected by the same rule"
    " on the delayed entry session); by tenor; and the daily correlation with a cash EOM-1 proxy "
    "(long the usable note nearest 5 years to maturity from the eod three sessions before a "
    "month's last session to that session's eod, unhedged, carry-inclusive).",
    "R15 L0 gates (batch 18 section 5, development, fee version, H1 decides): (1) floored daily t"
    " >= 2.0; (2) power: t x sqrt(2/3) >= 2.0; (3) net positive in at least two of 2018-2020 and "
    "no calendar year above 60% of development net (daily series by calendar year; a non-positive"
    " total fails); (4) gross (fee) per event >= 3 x the mean round trip; (5) delay: the "
    "one-session delayed net per event > 0. Under 100 development events (dates) is underpowered "
    "and cannot pass L0 on t alone: 'L0 pass' needs (1)-(5) and at least 100 events. Holm across "
    "each card's H1 and two secondaries on one-sided floored-t p-values, reported only.",
    "R16 Book admission (batch 16) plus batch 31's recent rule: net > 0 in development and "
    "validation; development floored daily t >= 1.0; daily mean without the five best days > 0 in"
    " development and validation; no calendar year above 40% of development or 60% of validation "
    "net; |daily correlation with the EOM-1 proxy| < 0.3 in development; recent net > 0. OTRPRE-1"
    " and REOPENPRE-1 are one family: their H1 daily correlation is reported.",
)

B55_RULE: Final = (
    "B55 (batch 55 Card B, pre-registered 2026-12-10) On-the-run switch. 'old' is R6 as frozen. "
    "'fixed': a new issue of tenor k is a nominal auction that is not a reopening with "
    "round(term_years) = k in {2,3,5,7,10,20,30} (20 only from 2020-05-01), OR a reopening whose "
    "security_term matches ^k-Year$ for k in {2,3,5,7,10} (filed under that k, not under the "
    "original security's term); auctions with offering_amt below USD 1bn are not new issues. The "
    "on-the-run set (R6, used by every bracket exclusion), the OTRPRE-1 events (R13) and P (the "
    "latest such new issue of tenor k auctioned before A) all follow the switch. An event's tenor "
    "is its new-issue tenor k. Nothing else changes."
)

AMENDMENTS: Final = (
    "A1 (written after the first pass had been run and its returns seen; it changes no trade's "
    "entry, exit, legs or total) Daily marking. A trade is marked only on sessions on which every"
    " leg has a usable mark (its final session also with an eod price); otherwise the whole trade"
    " carries its previous mark. The first pass carried each leg separately, which left one-day "
    "unhedged artefacts: one bracket leg failing the spike rule on the 2018-05-29 rally gave a "
    "-12.5 / +11.9 bp swing in OTRPRE-1 H1's daily series. Only the daily series (floored t, year"
    " shares, best days, EOM-1 correlation) changes.",
    "A2 (written after the first pass; results-informed sensitivity, never decides) Duration "
    "bracket. The literal maturity bracket of R5 drops 37% of TWINAUC-1 H1, 52% of OTRPRE-1 H1 "
    "and 90% of REOPENPRE-1 H1 development events, mostly because neighbouring maturities with "
    "different coupons do not bracket the traded CUSIP's duration (old high-coupon 30-year bonds "
    "sit among the 10-year notes; the 30-year on-the-run has no longer neighbour). Variants "
    "marked '/dur' pick the two legs by modified duration instead: among the same eligible, "
    "non-excluded issues, and excluding every CUSIP maturing on the traded CUSIP's maturity date,"
    " the largest duration below and the smallest above the traded CUSIP's (ties: nearer "
    "maturity, then CUSIP); shares, size check and everything else as R5. They are logged as "
    "separate trials.",
    "A3 (written after the first pass; diagnostic, no gate) Special-repo break-even. The SOMA fee"
    " is a partial specials charge. For the short leg most exposed to special repo (the traded "
    "CUSIP when it is short; the new issue N in TWINAUC-1 S2) the cost of a 100 bp a year special"
    " spread over the trade's financed nights (ACT/360 on the entry dirty price, per unit DV01) "
    "is computed; the break-even special spread = mean net (fee version) / mean cost per 100 bp x"
    " 100, in bp a year, reported when net > 0.",
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One rule of a card (``bracket`` = 'maturity' is the registered rule, 'duration' is A2)."""

    card: str
    key: str
    candidate_id: str
    bracket: str = "maturity"

    @property
    def decides(self) -> bool:
        """Whether this variant is the card's registered H1."""
        return self.key == "H1" and self.bracket == "maturity"


SENSITIVITY: Final = (
    Variant(
        card="TWINAUC-1", key="H1", candidate_id="TWINAUC-1/H1/a_to_i5/dur", bracket="duration"
    ),
    Variant(
        card="TWINAUC-1", key="S1", candidate_id="TWINAUC-1/S1/d_to_a1/dur", bracket="duration"
    ),
    Variant(
        card="REOPENPRE-1", key="H1", candidate_id="REOPENPRE-1/H1/d_to_a1/dur", bracket="duration"
    ),
    Variant(
        card="REOPENPRE-1", key="S1", candidate_id="REOPENPRE-1/S1/sized/dur", bracket="duration"
    ),
    Variant(card="OTRPRE-1", key="H1", candidate_id="OTRPRE-1/H1/d_to_i1/dur", bracket="duration"),
    Variant(card="OTRPRE-1", key="S2", candidate_id="OTRPRE-1/S2/d_to_a1/dur", bracket="duration"),
)

REGISTERED: Final = (
    Variant(card="TWINAUC-1", key="H1", candidate_id="TWINAUC-1/H1/a_to_i5"),
    Variant(card="TWINAUC-1", key="S1", candidate_id="TWINAUC-1/S1/d_to_a1"),
    Variant(card="TWINAUC-1", key="S2", candidate_id="TWINAUC-1/S2/pair_i_to_i10"),
    Variant(card="REOPENPRE-1", key="H1", candidate_id="REOPENPRE-1/H1/d_to_a1"),
    Variant(card="REOPENPRE-1", key="S1", candidate_id="REOPENPRE-1/S1/sized"),
    Variant(card="REOPENPRE-1", key="S2", candidate_id="REOPENPRE-1/S2/twin20"),
    Variant(card="OTRPRE-1", key="H1", candidate_id="OTRPRE-1/H1/d_to_i1"),
    Variant(card="OTRPRE-1", key="S1", candidate_id="OTRPRE-1/S1/twin"),
    Variant(card="OTRPRE-1", key="S2", candidate_id="OTRPRE-1/S2/d_to_a1"),
)
VARIANTS: Final = REGISTERED + SENSITIVITY


@dataclass(frozen=True, slots=True, kw_only=True)
class Plan:
    """A frozen instruction: traded CUSIP, side, hedge and scheduled session indexes."""

    tenor: int
    main: str
    side: int
    entry_idx: int
    due_idx: int
    hedge: str  # "bracket" or the CUSIP of a same-maturity pair hedge
    exclude: frozenset[str] = frozenset()
    weight: float = 1.0
    s2_search: bool = False
    bracket: str = "maturity"


@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """A position leg: CUSIP, sign (+1 long, -1 short) and share of the main DV01."""

    cusip: str
    sign: int
    share: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One simulated trade (bp of yield per unit DV01 of the traded CUSIP)."""

    event: date
    tenor: int
    entry: date
    exit: date
    forced: bool
    gross_gc: float
    fee: float
    cost: float
    yield_bp: float
    listed: bool
    special_per_100bp: float
    daily_fee_net: dict[date, float]
    cost_days: tuple[float, float]

    @property
    def gross_fee(self) -> float:
        """Gross after the SOMA fee charge, before desk costs."""
        return self.gross_gc - self.fee

    @property
    def net_fee(self) -> float:
        """Net of desk costs and the SOMA fee."""
        return self.gross_gc - self.fee - self.cost

    @property
    def net_gc(self) -> float:
        """Net of desk costs at general collateral (upper bound)."""
        return self.gross_gc - self.cost


@dataclass(frozen=True, slots=True, kw_only=True)
class WindowData:
    """Marks, quotes, calendar, financing and SOMA fees of one window."""

    sample: str
    sessions: tuple[date, ...]
    settle: Mapping[date, date]
    marks: Mapping[str, pd.DataFrame]
    notes: Mapping[date, pd.DataFrame]
    cum_financing: pd.Series
    fee_cum: Mapping[str, pd.Series]
    early: frozenset[date]
    last_dates: Mapping[str, date]
    pos: Mapping[date, int] = field(default_factory=dict)


# ------------------------------------------------------------------------------- auction state


@dataclass(frozen=True, slots=True, kw_only=True)
class AuctionBook:
    """Nominal auctions and the security master, point-in-time queries."""

    nominal: pd.DataFrame
    master: pd.DataFrame
    by_cusip: Mapping[str, pd.DataFrame]
    new_issues: Mapping[int, pd.DataFrame]
    otr: str = "old"

    def outstanding(self, cusip: str, day: date) -> float:
        """Par accepted at the CUSIP's nominal auctions dated before ``day`` (USD)."""
        rows = self.by_cusip.get(cusip)
        if rows is None:
            return 0.0
        keep = rows["auction_date"].dt.date < day
        return float(rows.loc[keep, "total_accepted_usd"].fillna(0.0).sum())

    def twin(self, maturity: date, exclude: str, day: date) -> str | None:
        """Largest-outstanding other note or bond maturing on ``maturity`` issued before ``day``."""
        rows = self.master.loc[
            self.master["maturity_d"].eq(maturity)
            & self.master["cusip"].ne(exclude)
            & self.master["issue_d"].lt(day)
        ]
        if rows.empty:
            return None
        ranked = sorted((-self.outstanding(str(c), day), str(c)) for c in rows["cusip"])
        return ranked[0][1]

    def maturing_on(self, maturity: date) -> frozenset[str]:
        """Every master note or bond maturing on ``maturity``."""
        return frozenset(
            str(c) for c in self.master.loc[self.master["maturity_d"].eq(maturity), "cusip"]
        )

    def on_the_runs(self, day: date) -> frozenset[str]:
        """Current on-the-run set on ``day`` (R6)."""
        out: set[str] = set()
        for issues in self.new_issues.values():
            known = issues.loc[issues["auction_d"].le(day)]
            if known.empty:
                continue
            last = known.iloc[-1]
            out.add(str(last["cusip"]))
            if last["issue_d"] > day and len(known) > 1:
                out.add(str(known.iloc[-2]["cusip"]))
        return frozenset(out)

    def previous_new_issue(self, tenor: int, day: date) -> str | None:
        """Latest new issue of ``tenor`` auctioned strictly before ``day``."""
        issues = self.new_issues.get(tenor)
        if issues is None:
            return None
        known = issues.loc[issues["auction_d"].lt(day)]
        return None if known.empty else str(known.iloc[-1]["cusip"])

    def recently_auctioned(self, first: date, entry: date, exit_day: date) -> frozenset[str]:
        """CUSIPs auctioned in [first, entry] or announced by entry for (entry, exit_day] (R5)."""
        a = self.nominal["auction_d"]
        past = (a >= first) & (a <= entry)
        ahead = (a > entry) & (a <= exit_day) & self.nominal["announce_d"].le(entry)
        return frozenset(str(c) for c in self.nominal.loc[past | ahead, "cusip"])


def reopening_new_tenor(security_term: pd.Series) -> pd.Series:
    """Return k when ``security_term`` is exactly 'k-Year', k in {2,3,5,7,10}; else <NA> (B55)."""
    k = pd.to_numeric(
        security_term.astype("str").str.extract(r"^(\d+)-Year$", expand=False), errors="coerce"
    )
    return k.where(k.isin(FIXED_REOPEN_TENORS)).astype("Int64")


def new_issue_flags(nominal: pd.DataFrame, otr: str) -> tuple[pd.Series, pd.Series]:
    """Return (is a new issue, its on-the-run tenor) per nominal auction under R6 or B55."""
    plain = (
        ~nominal["reopening"]
        & nominal["tenor"].isin(TENORS)
        & (nominal["tenor"].ne(20) | nominal["auction_date"].ge(pd.Timestamp(NEW_20Y)))
    )
    if otr == "old":
        return plain, nominal["tenor"]
    if otr != "fixed":
        msg = f"unknown on-the-run definition {otr}"
        raise ValueError(msg)
    k = reopening_new_tenor(nominal["security_term"])
    reopen_new = nominal["reopening"] & k.notna()
    test = nominal["offering_amt_usd"].lt(MIN_OFFERING_USD)
    is_new = (plain | reopen_new) & ~test
    tenor = nominal["tenor"].where(~reopen_new, k.fillna(0).astype(int))
    return is_new, tenor


def build_book(auctions: pd.DataFrame, securities: pd.DataFrame, otr: str = "old") -> AuctionBook:
    """Return the point-in-time auction book (R1, R6 or B55, R7)."""
    nominal = auctions.loc[
        auctions["security_type"].isin(("note", "bond"))
        & ~auctions["cash_management_bill"].fillna(False).astype(bool)
        & auctions["auction_date"].lt(pd.Timestamp(SEAL))
    ].copy()
    nominal = nominal.assign(
        auction_d=pd.DatetimeIndex(nominal["auction_date"]).date,
        announce_d=pd.DatetimeIndex(nominal["announcement_date"]).date,
        issue_d=pd.DatetimeIndex(nominal["issue_date"]).date,
        maturity_d=pd.DatetimeIndex(nominal["maturity"]).date,
        tenor=nominal["term_years"].round().astype(int),
    ).sort_values(["auction_date", "cusip"], kind="stable")
    master = securities.loc[
        securities["security_type"].isin(("note", "bond"))
        & securities["first_auction_date"].lt(pd.Timestamp(SEAL))
        & securities["call_date"].isna()
        & np.isfinite(securities["coupon_pct"])
        & securities["maturity"].notna()
        & securities["issue_date"].notna()
    ]
    master = master.assign(
        maturity_d=pd.DatetimeIndex(master["maturity"]).date,
        issue_d=pd.DatetimeIndex(master["issue_date"]).date,
    )[["cusip", "maturity_d", "issue_d"]].reset_index(drop=True)
    is_new, otr_tenor = new_issue_flags(nominal, otr)
    nominal = nominal.assign(new_issue=is_new.astype(bool), otr_tenor=otr_tenor.astype(int))
    new = nominal.loc[nominal["new_issue"]]
    new_issues = {
        int(t): g.sort_values(["auction_date", "cusip"]).reset_index(drop=True)
        for t, g in new.groupby("otr_tenor")
    }
    by_cusip = {str(c): g for c, g in nominal.groupby("cusip", sort=False)}
    return AuctionBook(
        nominal=nominal, master=master, by_cusip=by_cusip, new_issues=new_issues, otr=otr
    )


# ---------------------------------------------------------------------------------------- data


def next_weekday(day: date) -> date:
    """Return the next Monday-Friday date after ``day``."""
    nxt = day + timedelta(days=1)
    while nxt.weekday() >= 5:
        nxt += timedelta(days=1)
    return nxt


def mark_table(prices: pd.DataFrame, settle: Mapping[date, date]) -> pd.DataFrame:
    """Return usable-mark flags, yields, dirty prices, DV01 and duration of notes and bonds (R2)."""
    rows = prices.loc[
        prices["type_raw"].isin(NOMINAL)
        & np.isfinite(prices["coupon_pct"])
        & prices["call_date"].isna()
    ].reset_index(drop=True)
    days = pd.DatetimeIndex(rows["date"]).date
    t1 = pd.Series(pd.DatetimeIndex([settle[d] for d in days]), index=rows.index)
    keep = (t1 < rows["maturity"]).to_numpy()
    rows, t1, days = (
        rows.loc[keep].reset_index(drop=True),
        t1.loc[keep].reset_index(drop=True),
        days[keep],
    )
    risk = curve.cash_risk(rows["eod_px"], rows["coupon_pct"], rows["maturity"], t1)
    buy_y = cash.yield_from_price(rows["buy_px"], rows["coupon_pct"], rows["maturity"], t1)
    released = pd.DatetimeIndex(rows["buy_sell_available_at"]) <= windows.ny_clock(
        days, DECISION_HOUR
    )
    yld = risk["yield_pct"].to_numpy(dtype=float)
    dirty = risk["dirty_px"].to_numpy(dtype=float)
    dv01 = risk["dv01_usd_per_100"].to_numpy(dtype=float)
    dur = risk["mod_duration"].to_numpy(dtype=float)
    has_eod = np.isfinite(dirty) & (dv01 > 0) & np.isfinite(yld) & np.isfinite(dur)
    gap_bp = 100 * (yld - np.asarray(buy_y, dtype=float))
    usable = (
        has_eod
        & np.isfinite(gap_bp)
        & np.asarray(released, dtype=bool)
        & (np.abs(gap_bp) <= SPIKE_BP + 1e-9)
    )
    out = pd.DataFrame(
        {
            "date": days,
            "cusip": rows["cusip"].astype(str),
            "maturity": pd.DatetimeIndex(rows["maturity"]).date,
            "coupon_pct": rows["coupon_pct"].to_numpy(dtype=float),
            "yield_pct": yld,
            "dirty_px": dirty,
            "dv01": dv01,
            "mod_duration": dur,
            "has_eod": has_eod,
            "usable": usable,
        }
    )
    if out.duplicated(["date", "cusip"]).any():
        msg = "FedInvest marks must be unique by date and CUSIP"
        raise ValueError(msg)
    return out


def cumulative_financing(rates: pd.DataFrame, first: date, last: date) -> pd.Series:
    """Return the cumulative ACT/360 rate fraction over nights before each calendar date (R8)."""
    before = rates["date"].lt(pd.Timestamp(financing.SOFR_START, tz="UTC"))
    keep = (rates["rate_type"].eq("EFFR") & before) | (rates["rate_type"].eq("SOFR") & ~before)
    use = rates.loc[keep]
    series = pd.Series(
        use["rate_pct"].to_numpy(dtype=float),
        index=pd.DatetimeIndex(use["date"]).tz_convert(None).normalize(),
    ).sort_index()
    grid = pd.date_range(pd.Timestamp(first), pd.Timestamp(last), freq="D")
    nightly = series.reindex(series.index.union(grid)).ffill().reindex(grid)
    if nightly.isna().any():
        msg = "No funding rate for some financed nights"
        raise ValueError(msg)
    frac = nightly.to_numpy(dtype=float) / 100 / 360
    cum = np.r_[0.0, np.cumsum(frac)]
    return pd.Series(cum, index=pd.Index([*grid.date, last + timedelta(days=1)]))


def fee_cumulative(lending: pd.DataFrame, first: date, last: date) -> dict[str, pd.Series]:
    """Cumulative SOMA fee fraction above the floor per CUSIP over calendar nights (R9).

    The fee of an operation applies to the nights whose effective operation date (the latest
    operation on or before the night, at most three days earlier) is that operation; it is used only
    if it was published by the end of its own New York day.
    """
    op = pd.DatetimeIndex(lending["operation_date"]).tz_convert(None).normalize()
    deadline = windows.ny_clock([d + timedelta(days=1) for d in op.date], 0)
    ok = (pd.DatetimeIndex(lending["available_at"]) <= deadline) & np.isfinite(
        lending["wavg_fee_bp"]
    )
    use = pd.DataFrame(
        {
            "op": op[ok],
            "cusip": lending.loc[ok, "cusip"].astype(str).to_numpy(),
            "fee": lending.loc[ok, "wavg_fee_bp"].to_numpy(dtype=float),
        }
    )
    wide = use.pivot_table(index="op", columns="cusip", values="fee", aggfunc="max").sort_index()
    grid = pd.date_range(pd.Timestamp(first), pd.Timestamp(last), freq="D")
    ops = wide.index
    idx = ops.searchsorted(grid, side="right") - 1
    valid = idx >= 0
    gap = np.full(len(grid), np.inf)
    gap[valid] = (grid[valid] - ops[idx[valid]]).days
    valid &= gap <= FEE_TOLERANCE_DAYS
    values = wide.to_numpy(dtype=float)
    out: dict[str, pd.Series] = {}
    index = pd.Index([*grid.date, last + timedelta(days=1)])
    for j, cusip in enumerate(wide.columns):
        fee = np.zeros(len(grid))
        col = values[:, j]
        fee[valid] = col[idx[valid]]
        fee = np.nan_to_num(fee, nan=0.0)
        frac = np.clip(fee - FEE_FLOOR_BP, 0.0, None) / 10_000 / 360
        listed = np.zeros(len(grid))
        listed[valid] = np.isfinite(col[idx[valid]]).astype(float)
        out[str(cusip)] = pd.Series(np.r_[0.0, np.cumsum(frac)], index=index)
        out[f"listed:{cusip}"] = pd.Series(np.r_[0.0, np.cumsum(listed)], index=index)
    return out


def load_window(sample: str) -> WindowData:
    """Read and prepare one window's marks, calendar, financing and SOMA fees."""
    prices = windows.read_cash_prices(sample=sample)
    sessions = curve.survey_calendar(prices, sample=sample)
    holidays = windows.settlement_holidays(sessions, sample=sample)
    settles = windows.settle_days(sessions, holidays)
    settle = dict(zip(sessions, settles.date, strict=True))
    marks = mark_table(prices, settle)
    rates = financing.read_rates(sample=sample)
    last_settle = max(settle.values()) + timedelta(days=7)
    cum = cumulative_financing(rates, sessions[0], last_settle)
    lending = financing.read_seclending(sample=sample, scratch=Path(tempfile.gettempdir()))
    fees = fee_cumulative(lending, sessions[0], last_settle)
    usable = marks.loc[marks["usable"]]
    notes = {d: g.reset_index(drop=True) for d, g in usable.groupby("date", sort=False)}
    per_cusip = {
        str(c): g.drop(columns="cusip").set_index("date").sort_index()
        for c, g in marks.groupby("cusip", sort=False)
    }
    last = {
        "prices": max(pd.DatetimeIndex(prices["date"]).date),
        "rates": max(pd.DatetimeIndex(rates["date"]).date),
        "lending": max(pd.DatetimeIndex(lending["operation_date"]).date),
    }
    if any(v >= SEAL for v in last.values()):
        msg = "sealed data (2025 or later) was loaded"
        raise AssertionError(msg)
    return WindowData(
        sample=sample,
        sessions=sessions,
        settle=settle,
        marks=per_cusip,
        notes=notes,
        cum_financing=cum,
        fee_cum=fees,
        early=frozenset(windows.EARLY_CLOSES),
        last_dates=last,
        pos={d: i for i, d in enumerate(sessions)},
    )


# --------------------------------------------------------------------------------- clock helpers


def session_at(sessions: Sequence[date], day: date) -> int | None:
    """Index of ``day`` if it is a session."""
    i = bisect_left(sessions, day)
    return i if i < len(sessions) and sessions[i] == day else None


def session_before(sessions: Sequence[date], day: date) -> int:
    """Index of the last session strictly before ``day`` (-1 if none)."""
    return bisect_left(sessions, day) - 1


def session_on_or_before(sessions: Sequence[date], day: date) -> int:
    """Index of the last session on or before ``day`` (-1 if none)."""
    return bisect_right(sessions, day) - 1


# ----------------------------------------------------------------------------------- hedging


def bracket_pair(
    quotes: pd.DataFrame,
    maturity: date,
    duration: float,
    exclude: frozenset[str],
    day: date,
    mode: str = "maturity",
) -> tuple[Leg, Leg] | str:
    """Strict cash bracket: nearest maturities (R5) or durations (A2), duration-matched shares."""
    years = np.asarray([(m - day).days / 365.25 for m in quotes["maturity"]], dtype=float)
    cand = quotes.loc[(years >= MIN_BRACKET_YEARS) & ~quotes["cusip"].isin(exclude)]
    if mode == "maturity":
        low = cand.loc[np.asarray([m < maturity for m in cand["maturity"]], dtype=bool)]
        high = cand.loc[np.asarray([m > maturity for m in cand["maturity"]], dtype=bool)]
        if low.empty or high.empty:
            return "no_bracket"
        lo = (
            low.assign(_m=pd.to_datetime(low["maturity"]))
            .sort_values(["_m", "cusip"], ascending=[False, True])
            .iloc[0]
        )
        hi = high.assign(_m=pd.to_datetime(high["maturity"])).sort_values(["_m", "cusip"]).iloc[0]
    elif mode == "duration":
        cand = cand.loc[np.asarray([m != maturity for m in cand["maturity"]], dtype=bool)]
        cand = cand.assign(_gap=[abs((m - maturity).days) for m in cand["maturity"]])
        low = cand.loc[cand["mod_duration"].lt(duration)]
        high = cand.loc[cand["mod_duration"].gt(duration)]
        if low.empty or high.empty:
            return "no_bracket"
        lo = low.sort_values(["mod_duration", "_gap", "cusip"], ascending=[False, True, True]).iloc[
            0
        ]
        hi = high.sort_values(["mod_duration", "_gap", "cusip"]).iloc[0]
    else:
        msg = f"unknown bracket mode {mode}"
        raise ValueError(msg)
    weights = bracket_weights(duration, float(lo["mod_duration"]), float(hi["mod_duration"]))
    if weights is None:
        return "bracket_duration"
    return (
        Leg(cusip=str(lo["cusip"]), sign=0, share=weights[0]),
        Leg(cusip=str(hi["cusip"]), sign=0, share=weights[1]),
    )


def bucket_name(maturity: date, day: date) -> str:
    """desk-v1 cash bucket of a CUSIP on an order date."""
    years = (maturity - day).days / 365.25
    return f"UST{int(curve.cash_bucket([years])[0])}YR"


# ---------------------------------------------------------------------------------------- P&L


def usable_at(data: WindowData, cusip: str, day: date) -> bool:
    """Whether the CUSIP has a usable mark on ``day``."""
    m = data.marks.get(cusip)
    return m is not None and day in m.index and bool(m.loc[day, "usable"])


def eod_at(data: WindowData, cusip: str, day: date) -> bool:
    """Whether the CUSIP has an eod price with finite risk on ``day``."""
    m = data.marks.get(cusip)
    return m is not None and day in m.index and bool(m.loc[day, "has_eod"])


def leg_paths(
    data: WindowData, cusip: str, days: Sequence[date]
) -> tuple[FloatArray, FloatArray, float, bool]:
    """Long-leg carry path and SOMA fee path per unit entry DV01, yield change and listing (R8, R9).

    Returns cumulative long P&L (GC funded), cumulative fee charge (positive, applies to a short),
    the yield change in bp from entry to the last day, and whether the CUSIP was listed in SOMA
    lending on any financed night.
    """
    m = data.marks[cusip]
    entry = days[0]
    dirty_e = float(m.loc[entry, "dirty_px"])
    dv01_e = float(m.loc[entry, "dv01"])
    coupon = float(m.loc[entry, "coupon_pct"])
    maturity = m.loc[entry, "maturity"]
    settle_e = data.settle[entry]
    _, nxt, _ = cash.coupon_period(
        np.asarray([settle_e], dtype="datetime64[D]"), np.asarray([maturity], dtype="datetime64[D]")
    )
    next_coupon = pd.Timestamp(nxt[0]).date()
    cum = data.cum_financing
    fee = data.fee_cum.get(cusip)
    listed = data.fee_cum.get(f"listed:{cusip}")
    values: list[float] = []
    fees: list[float] = []
    fresh: list[bool] = []
    last, last_fee = 0.0, 0.0
    for k, day in enumerate(days):
        final = k == len(days) - 1
        ok = day in m.index and (
            bool(m.loc[day, "usable"]) or (final and bool(m.loc[day, "has_eod"]))
        )
        fresh.append(ok)
        if ok:
            settle_d = data.settle[day]
            paid = coupon / 2 if coupon > 0 and settle_e < next_coupon <= settle_d else 0.0
            funding = dirty_e * float(cum[settle_d] - cum[settle_e])
            last = (float(m.loc[day, "dirty_px"]) - dirty_e + paid - funding) / dv01_e
            if fee is not None:
                last_fee = dirty_e * float(fee[settle_d] - fee[settle_e]) / dv01_e
        values.append(last)
        fees.append(last_fee)
    dy = 100 * (float(m.loc[days[-1], "yield_pct"]) - float(m.loc[entry, "yield_pct"]))
    settle_x = data.settle[days[-1]]
    was_listed = listed is not None and float(listed[settle_x] - listed[settle_e]) > 0
    return np.asarray(values), np.asarray(fees), np.asarray(fresh, dtype=bool), dy, was_listed


def joint_marks(path: FloatArray, marked: NDArray[np.bool_]) -> FloatArray:
    """Carry the trade's previous value on sessions where any leg is unmarked (A1).

    The entry session is zero by construction and the final session is always marked.
    """
    out = np.asarray(path, dtype=float).copy()
    for k in range(1, out.size - 1):
        if not marked[k]:
            out[k] = out[k - 1]
    return out


def pick_exit(data: WindowData, legs: Sequence[str], due: int) -> tuple[int, bool] | str:
    """Return (exit index, forced) under R4, or a drop reason."""
    span = [
        idx
        for idx in range(due, min(due + EXIT_STEPS, len(data.sessions)))
        if data.sessions[idx] not in data.early
    ]
    for idx in span:
        if all(usable_at(data, c, data.sessions[idx]) for c in legs):
            return idx, False
    for idx in span:
        if all(eod_at(data, c, data.sessions[idx]) for c in legs):
            return idx, True
    return "no_exit"


def simulate(
    data: WindowData, book: AuctionBook, plan: Plan, costs: OrderCosts, shift: int = 0
) -> Trade | str:
    """Trade one plan (optionally delayed by ``shift`` sessions), or return a drop reason."""
    sessions = data.sessions
    e_idx, due = plan.entry_idx + shift, plan.due_idx + shift
    if e_idx < 0 or e_idx >= len(sessions) or due >= len(sessions):
        return "edge"
    if plan.s2_search:
        found = None
        for idx in range(e_idx, min(e_idx + S2_ENTRY_STEPS, len(sessions))):
            day = sessions[idx]
            if day not in data.early and all(
                usable_at(data, c, day) for c in (plan.main, plan.hedge)
            ):
                found = idx
                break
        if found is None:
            return "no_entry_mark"
        e_idx = found
    if due <= e_idx:
        return "zero_gap"
    entry = sessions[e_idx]
    if entry in data.early:
        return "early_close_entry"
    if not usable_at(data, plan.main, entry):
        return "no_entry_mark"
    main_mark = data.marks[plan.main].loc[entry]
    legs = [Leg(cusip=plan.main, sign=plan.side, share=1.0)]
    if plan.hedge == "bracket":
        quotes = data.notes.get(entry)
        if quotes is None:
            return "no_bracket"
        first = sessions[max(e_idx - RECENT_SESSIONS, 0)]
        exclude = (
            plan.exclude
            | {plan.main}
            | book.on_the_runs(entry)
            | book.recently_auctioned(first, entry, sessions[due])
        )
        pair = bracket_pair(
            quotes,
            main_mark["maturity"],
            float(main_mark["mod_duration"]),
            exclude,
            entry,
            plan.bracket,
        )
        if isinstance(pair, str):
            return pair
        legs += [Leg(cusip=p.cusip, sign=-plan.side, share=p.share) for p in pair]
    else:
        if not usable_at(data, plan.hedge, entry):
            return "no_entry_mark"
        legs.append(Leg(cusip=plan.hedge, sign=-plan.side, share=1.0))
    leave = pick_exit(data, [leg.cusip for leg in legs], due)
    if isinstance(leave, str):
        return leave
    x_idx, forced = leave
    days = sessions[e_idx : x_idx + 1]
    order = [0.0, 0.0]
    try:
        for k, day in enumerate((days[0], days[-1])):
            for leg in legs:
                mat = data.marks[leg.cusip].loc[day, "maturity"]
                order[k] += leg.share * costs.per_order_bp(bucket_name(mat, day), leg.share)
    except SizeOutsideFitError:
        return "bracket_size"
    gc = np.zeros(len(days))
    fee = np.zeros(len(days))
    marked = np.ones(len(days), dtype=bool)
    yld = 0.0
    listed = False
    for leg in legs:
        path, fee_path, fresh, dy, was_listed = leg_paths(data, leg.cusip, days)
        gc += leg.sign * leg.share * path
        marked &= fresh
        yld += -leg.sign * leg.share * dy
        if leg.sign < 0:
            fee += leg.share * fee_path
            listed |= was_listed
    gc, fee = joint_marks(gc, marked), joint_marks(fee, marked)
    w = plan.weight
    special_leg = plan.main if plan.side < 0 else plan.hedge if plan.hedge != "bracket" else None
    special = 0.0
    if special_leg is not None:
        sm = data.marks[special_leg].loc[entry]
        nights = (data.settle[days[-1]] - data.settle[days[0]]).days
        special = float(sm["dirty_px"]) * nights / 360 * 0.01 / float(sm["dv01"])
    steps = np.diff(np.r_[0.0, gc - fee]) * w
    daily = {d: float(v) for d, v in zip(days, steps, strict=True)}
    daily[days[0]] -= w * order[0]
    daily[days[-1]] -= w * order[1]
    return Trade(
        event=entry,
        tenor=plan.tenor,
        entry=entry,
        exit=days[-1],
        forced=forced,
        gross_gc=float(gc[-1]) * w,
        fee=float(fee[-1]) * w,
        cost=(order[0] + order[1]) * w,
        yield_bp=yld * w,
        listed=listed,
        special_per_100bp=special * w,
        daily_fee_net=daily,
        cost_days=(w * order[0], w * order[1]),
    )


# -------------------------------------------------------------------------------------- plans


def window_auctions(book: AuctionBook, sample: str, column: str) -> pd.DataFrame:
    """Nominal auctions whose ``column`` date lies in the window."""
    b = windows.window(sample)
    d = book.nominal[column]
    return book.nominal.loc[(d >= b.start) & (d <= b.end)]


def plans_for(
    variant: Variant, data: WindowData, book: AuctionBook
) -> tuple[list[Plan], dict[str, int]]:
    """Build the frozen plans of one variant in one window (R11-R13)."""
    s = data.sessions
    plans: list[Plan] = []
    drops: dict[str, int] = defaultdict(int)
    card, key = variant.card, variant.key
    if card == "TWINAUC-1":
        column = "announce_d" if key == "S1" else "auction_d"
        for row in window_auctions(book, data.sample, column).itertuples():
            a, d, i, m = row.auction_d, row.announce_d, row.issue_d, row.maturity_d
            o = book.twin(m, str(row.cusip), d if key == "S1" else a)
            if o is None:
                drops["no_twin"] += 1
                continue
            if key == "H1":
                e, due = session_at(s, a), session_on_or_before(s, i) + 5
                plan = Plan(
                    tenor=int(row.tenor),
                    main=o,
                    side=1,
                    entry_idx=e if e is not None else -1,
                    due_idx=due,
                    hedge="bracket",
                    exclude=frozenset({str(row.cusip)}) | book.maturing_on(m),
                )
            elif key == "S1":
                e, due = session_at(s, d), session_before(s, a)
                plan = Plan(
                    tenor=int(row.tenor),
                    main=o,
                    side=-1,
                    entry_idx=e if e is not None else -1,
                    due_idx=due,
                    hedge="bracket",
                    exclude=frozenset({str(row.cusip)}) | book.maturing_on(m),
                )
            else:
                start = bisect_left(s, i)
                plan = Plan(
                    tenor=int(row.tenor),
                    main=o,
                    side=1,
                    entry_idx=start,
                    due_idx=session_on_or_before(s, i) + 10,
                    hedge=str(row.cusip),
                    s2_search=True,
                )
            if plan.entry_idx < 0 or plan.entry_idx >= len(s):
                drops["no_session"] += 1
                continue
            plans.append(plan)
    elif card == "REOPENPRE-1":
        reopen_all = book.nominal.loc[book.nominal["reopening"]]
        for row in window_auctions(book, data.sample, "announce_d").itertuples():
            if not row.reopening:
                continue
            a, d = row.auction_d, row.announce_d
            r = str(row.cusip)
            if key == "S2" and int(row.tenor) != 20:
                continue
            e = session_at(s, d)
            if e is None:
                drops["no_session"] += 1
                continue
            weight = 1.0
            hedge = "bracket"
            if key == "S1":
                prev = reopen_all.loc[reopen_all["announce_d"].lt(d)].tail(SIZE_MEDIAN_N)
                ratios = [
                    float(p.offering_amt_usd) / book.outstanding(str(p.cusip), p.auction_d)
                    for p in prev.itertuples()
                    if book.outstanding(str(p.cusip), p.auction_d) > 0
                ]
                own = book.outstanding(r, a)
                if len(ratios) < SIZE_MEDIAN_N or own <= 0:
                    drops["no_size"] += 1
                    continue
                ratio = float(row.offering_amt_usd) / own
                weight = float(np.clip(ratio / float(np.median(ratios)), 0.0, SIZE_CAP))
            if key == "S2":
                twin = book.twin(row.maturity_d, r, d)
                if twin is None:
                    drops["no_twin"] += 1
                    continue
                hedge = twin
            plans.append(
                Plan(
                    tenor=int(row.tenor),
                    main=r,
                    side=-1,
                    entry_idx=e,
                    due_idx=session_before(s, a),
                    hedge=hedge,
                    weight=weight,
                )
            )
    elif card == "OTRPRE-1":
        for row in window_auctions(book, data.sample, "announce_d").itertuples():
            if not row.new_issue:
                continue
            a, d, i = row.auction_d, row.announce_d, row.issue_d
            k = int(row.otr_tenor)
            p = book.previous_new_issue(k, a)
            if p is None:
                drops["no_otr"] += 1
                continue
            e = session_at(s, d)
            if e is None:
                drops["no_session"] += 1
                continue
            hedge = "bracket"
            if key == "S1":
                mat = book.master.loc[book.master["cusip"].eq(p), "maturity_d"]
                twin = book.twin(mat.iloc[0], p, d) if not mat.empty else None
                if twin is None:
                    drops["no_twin"] += 1
                    continue
                hedge = twin
            due = session_before(s, a) if key == "S2" else session_before(s, i)
            plans.append(
                Plan(
                    tenor=k,
                    main=p,
                    side=-1,
                    entry_idx=e,
                    due_idx=due,
                    hedge=hedge,
                    exclude=frozenset({p, str(row.cusip)}),
                )
            )
    else:
        msg = f"unknown card {card}"
        raise ValueError(msg)
    return [replace(p, bracket=variant.bracket) for p in plans], dict(drops)


# --------------------------------------------------------------------------------- statistics


def t_stat(x: FloatArray) -> float:
    """Return mean / (sd / sqrt(n)), NaN when undefined."""
    if x.size < 2:
        return math.nan
    sd = float(np.std(x, ddof=1))
    return float(np.mean(x)) / (sd / math.sqrt(x.size)) if sd > 0 else math.nan


def cluster_t(values: FloatArray, groups: Sequence[object]) -> float:
    """Return the CR1 cluster-robust t of the mean of ``values`` clustered by ``groups``."""
    n = values.size
    keys = pd.Index(list(groups))
    g = keys.nunique()
    if n < 2 or g < 2:
        return math.nan
    resid = values - values.mean()
    sums = pd.Series(resid).groupby(keys.to_numpy()).sum().to_numpy(dtype=float)
    var = g / (g - 1) * float(np.sum(sums**2)) / n**2
    return float(values.mean()) / math.sqrt(var) if var > 0 else math.nan


def event_table(trades: Sequence[Trade]) -> pd.DataFrame:
    """Equal-weight event means of each trade statistic, one row per entry session."""
    frame = pd.DataFrame(
        {
            "event": [t.event for t in trades],
            "gross_gc": [t.gross_gc for t in trades],
            "gross_fee": [t.gross_fee for t in trades],
            "fee": [t.fee for t in trades],
            "cost": [t.cost for t in trades],
            "net_gc": [t.net_gc for t in trades],
            "net_fee": [t.net_fee for t in trades],
            "yld": [t.yield_bp for t in trades],
            "special": [t.special_per_100bp for t in trades],
        }
    )
    grouped = frame.groupby("event", sort=True)
    table = grouped.mean().assign(trades=grouped.size())
    return table.assign(year=[d.year for d in table.index])


def daily_series(
    trades: Sequence[Trade], sessions: Sequence[date], extra_cost: float = 0.0
) -> pd.Series:
    """Daily fee-net P&L, each trade weighted 1 / trades in its event (R14).

    ``extra_cost`` adds that multiple of the trade's own costs on its entry and exit sessions.
    """
    counts: dict[date, int] = defaultdict(int)
    for t in trades:
        counts[t.event] += 1
    out = dict.fromkeys(sessions, 0.0)
    for t in trades:
        w = 1.0 / counts[t.event]
        for day, value in t.daily_fee_net.items():
            out[day] += w * value
        out[t.entry] -= w * extra_cost * t.cost_days[0]
        out[t.exit] -= w * extra_cost * t.cost_days[1]
    return pd.Series(out)


def year_shares(daily: pd.Series) -> dict[str, float]:
    """Each calendar year's share of the window's daily net (NaN when the total is not positive)."""
    total = float(daily.sum())
    by_year = daily.groupby([d.year for d in daily.index]).sum()
    return {str(y): float(v / total) if total > 0 else math.nan for y, v in by_year.items()}


def month_end_flags(sessions: Sequence[date], trades: Sequence[Trade]) -> list[bool]:
    """Whether each trade's hold includes any of the last four sessions of a month (R11)."""
    last_idx: dict[tuple[int, int], int] = {}
    for idx, day in enumerate(sessions):
        last_idx[day.year, day.month] = idx
    zone = {
        sessions[j] for e in last_idx.values() for j in range(max(e - MONTH_END_SPAN, 0), e + 1)
    }
    pos = {d: i for i, d in enumerate(sessions)}
    return [any(sessions[j] in zone for j in range(pos[t.entry], pos[t.exit] + 1)) for t in trades]


def eom_daily(data: WindowData) -> pd.Series:
    """Daily P&L of the cash EOM-1 proxy (R14), bp per unit DV01, on every window session."""
    sessions = data.sessions
    last_of_month: dict[tuple[int, int], int] = {}
    for idx, day in enumerate(sessions):
        last_of_month[day.year, day.month] = idx
    out = dict.fromkeys(sessions, 0.0)
    for me in last_of_month.values():
        start = me - EOM_LEAD
        if start < 0:
            continue
        day = sessions[start]
        quotes = data.notes.get(day)
        if quotes is None or quotes.empty:
            continue
        term = curve.remaining_years(list(quotes["maturity"]), [day] * len(quotes))
        cusip = str(quotes["cusip"].iloc[int(np.argmin(np.abs(term - EOM_TERM_YEARS)))])
        days = sessions[start : me + 1]
        if not eod_at(data, cusip, days[-1]):
            continue
        path, _, _, _, _ = leg_paths(data, cusip, days)
        for d, v in zip(days, np.diff(np.r_[0.0, path]), strict=True):
            out[d] += float(v)
    return pd.Series(out)


def summarize(
    trades: Sequence[Trade],
    delayed: Sequence[Trade],
    drops: Mapping[str, int],
    data: WindowData,
    eom: pd.Series,
) -> Json:
    """Every reported statistic of one variant in one window."""
    if not trades:
        return {"events": 0, "trades": 0, "drops": dict(drops)}
    table = event_table(trades)
    net = table["net_fee"].to_numpy(dtype=float)
    ranked = np.sort(net)[::-1]
    total = float(net.sum())
    daily = daily_series(trades, data.sessions)
    stress = daily_series(trades, data.sessions, extra_cost=1.0)
    inf = se_floor(daily.to_numpy(dtype=float))
    inf2 = se_floor(stress.to_numpy(dtype=float))
    best5 = daily.sort_values(ascending=False).index[:5]
    flags = np.asarray(month_end_flags(data.sessions, trades), dtype=bool)
    trade_net = np.asarray([t.net_fee for t in trades], dtype=float)
    by_year: dict[str, Json] = {}
    for year, block in table.groupby("year"):
        by_year[str(year)] = {
            "events": len(block),
            "net_bp_per_event": float(block["net_fee"].mean()),
            "gross_bp_per_event": float(block["gross_fee"].mean()),
        }
    shares = year_shares(daily)
    for year, share in shares.items():
        by_year.setdefault(year, {"events": 0})["daily_share_of_net"] = share
        by_year[year]["daily_net_sum_bp"] = float(
            daily[[d.year == int(year) for d in daily.index]].sum()
        )
    tenors: dict[str, Json] = {}
    for tenor in sorted({t.tenor for t in trades}):
        sel = np.asarray([t.net_fee for t in trades if t.tenor == tenor], dtype=float)
        tenors[f"{tenor}y"] = {"trades": int(sel.size), "net_bp_per_trade": float(sel.mean())}
    d_net = (
        event_table(delayed)["net_fee"].to_numpy(dtype=float) if delayed else np.asarray([], float)
    )
    active = daily.ne(0) & eom.ne(0)
    return {
        "events": len(table),
        "trades": len(trades),
        "first_event": str(table.index[0]),
        "last_event": str(table.index[-1]),
        "drops": dict(drops),
        "forced_exits": sum(t.forced for t in trades),
        "gross_gc_bp_per_event": float(table["gross_gc"].mean()),
        "gross_bp_per_event": float(table["gross_fee"].mean()),
        "gross_t_date_clustered": t_stat(table["gross_fee"].to_numpy(dtype=float)),
        "fee_bp_per_event": float(table["fee"].mean()),
        "short_listed_share": float(np.mean([t.listed for t in trades])),
        "special_cost_per_100bp_bp_per_event": float(table["special"].mean()),
        "breakeven_special_bp_per_year": float(100 * net.mean() / table["special"].mean())
        if net.mean() > 0 and table["special"].mean() > 0
        else math.nan,
        "net_bp_per_event": float(net.mean()),
        "net_sd_bp": float(np.std(net, ddof=1)) if net.size > 1 else math.nan,
        "net_t_date_clustered": t_stat(net),
        "net_t_trade_cr1": cluster_t(trade_net, [t.event for t in trades]),
        "net_gc_bp_per_event": float(table["net_gc"].mean()),
        "net_gc_t_date_clustered": t_stat(table["net_gc"].to_numpy(dtype=float)),
        "gross_over_round_trip": float(table["gross_fee"].mean() / table["cost"].mean()),
        "net_2x_cost_bp_per_event": float((net - table["cost"].to_numpy(dtype=float)).mean()),
        "net_2x_cost_t_date_clustered": t_stat(net - table["cost"].to_numpy(dtype=float)),
        "net_2x_cost_floored_daily_t": inf2.t,
        "yield_bp_per_event": float(table["yld"].mean()),
        "yield_t_date_clustered": t_stat(table["yld"].to_numpy(dtype=float)),
        "top5_share": float(ranked[:5].sum() / total) if total > 0 else math.nan,
        "net_ex_best5_events_bp": float(ranked[5:].mean()) if ranked.size > 5 else math.nan,
        "positive_event_share": float((net > 0).mean()),
        "daily_net_mean_bp": inf.mean_bp,
        "floored_daily_t": inf.t,
        "daily_nw10_t": inf.mean_bp / inf.nw10_se_bp if inf.nw10_se_bp > 0 else math.nan,
        "daily_mean_ex_best5_days_bp": float(daily.drop(best5).mean()),
        "max_year_share": max(shares.values()) if shares else math.nan,
        "by_year": by_year,
        "by_tenor": tenors,
        "month_end_trades": int(flags.sum()),
        "month_end_net_bp_per_trade": float(trade_net[flags].mean()) if flags.any() else math.nan,
        "other_net_bp_per_trade": float(trade_net[~flags].mean()) if (~flags).any() else math.nan,
        "delay_events": int(d_net.size),
        "delay_net_bp_per_event": float(d_net.mean()) if d_net.size else math.nan,
        "delay_net_t_date_clustered": t_stat(d_net),
        "eom_corr_all_days": float(daily.corr(eom)),
        "eom_corr_joint_days": float(daily[active].corr(eom[active]))
        if int(active.sum()) > 2
        else math.nan,
        "eom_joint_days": int(active.sum()),
    }


def l0_gates(dev: Json) -> Json:
    """Batch 18 section 5 gates on development (R15)."""
    years = dev.get("by_year", {})
    assert isinstance(years, dict)
    positive = sum(
        1
        for y in ("2018", "2019", "2020")
        if float(years.get(y, {}).get("daily_net_sum_bp", 0)) > 0
    )
    t = float(dev.get("floored_daily_t", math.nan))
    share = float(dev.get("max_year_share", math.nan))
    gates = {
        "floored_t_ge_2": t >= 2.0,
        "power_t_x_sqrt_2_3_ge_2": t * math.sqrt(2 / 3) >= 2.0,
        "sign_2_of_3_and_year_share_le_60pct": positive >= 2 and share <= 0.60,
        "gross_ge_3x_round_trip": float(dev.get("gross_over_round_trip", math.nan)) >= 3.0,
        "delay_net_gt_0": float(dev.get("delay_net_bp_per_event", math.nan)) > 0,
    }
    met = all(gates.values())
    under = int(dev.get("events", 0)) < MIN_EVENTS
    return {
        **gates,
        "years_positive": positive,
        "underpowered": under,
        "gates_met": met,
        "l0_pass": met and not under,
    }


def book_checks(dev: Json, val: Json, rec: Json) -> Json:
    """Batch 16 admission plus the recent rule (R16)."""

    def f(block: Json, key: str) -> float:
        v = block.get(key, math.nan)
        return float(v) if isinstance(v, int | float) else math.nan

    checks = {
        "dev_net_gt_0": f(dev, "net_bp_per_event") > 0,
        "val_net_gt_0": f(val, "net_bp_per_event") > 0,
        "dev_floored_t_ge_1": f(dev, "floored_daily_t") >= 1.0,
        "dev_ex_best5_days_gt_0": f(dev, "daily_mean_ex_best5_days_bp") > 0,
        "val_ex_best5_days_gt_0": f(val, "daily_mean_ex_best5_days_bp") > 0,
        "dev_year_share_le_40pct": f(dev, "max_year_share") <= 0.40,
        "val_year_share_le_60pct": f(val, "max_year_share") <= 0.60,
        "abs_eom_corr_dev_lt_0p3": abs(f(dev, "eom_corr_all_days")) < 0.3,
        "recent_net_gt_0": f(rec, "net_bp_per_event") > 0,
    }
    return {**checks, "book_candidate": all(checks.values())}


def holm(pvals: Mapping[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values."""
    out: dict[str, float] = {}
    running = 0.0
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    for i, (name, p) in enumerate(items):
        running = max(running, min(1.0, p * (len(items) - i)))
        out[name] = running
    return out


# ------------------------------------------------------------------------------------- output


def clean(value: object) -> object:
    """Replace non-finite floats with None for JSON and cast numpy scalars."""
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        value = float(value)
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [clean(v) for v in value]
    return value


TRIAL_METRICS: Final = (
    ("events", "count"),
    ("trades", "count"),
    ("gross_bp_per_event", "bp"),
    ("net_bp_per_event", "bp"),
    ("net_t_date_clustered", "t"),
    ("floored_daily_t", "t"),
    ("net_gc_bp_per_event", "bp"),
    ("net_2x_cost_bp_per_event", "bp"),
    ("delay_net_bp_per_event", "bp"),
    ("yield_bp_per_event", "bp"),
    ("top5_share", "ratio"),
    ("gross_over_round_trip", "ratio"),
    ("eom_corr_all_days", "corr"),
)


H1: Final = Variant(card="OTRPRE-1", key="H1", candidate_id=H1_ID)
STEP0_KEYS: Final = ("events", "net_bp_per_event", "floored_daily_t", "net_t_date_clustered")
STEP0_TOL: Final = 0.005


def years_positive(stats: Json) -> tuple[int, int]:
    """(calendar years with net per event > 0, calendar years with events)."""
    years = stats.get("by_year", {})
    assert isinstance(years, dict)
    nets = [float(y["net_bp_per_event"]) for y in years.values() if "net_bp_per_event" in y]
    return sum(n > 0 for n in nets), len(nets)


def repair_rule(stats: Json) -> Json:
    """Card B condition: floored daily t >= 2.0 with net > 0, at 2x cost and with the delay."""

    def f(key: str) -> float:
        v = stats.get(key, math.nan)
        return float(v) if isinstance(v, int | float) else math.nan

    checks = {
        "floored_t_ge_2": f("floored_daily_t") >= 2.0,
        "net_gt_0": f("net_bp_per_event") > 0,
        "net_2x_cost_gt_0": f("net_2x_cost_bp_per_event") > 0,
        "delay_net_gt_0": f("delay_net_bp_per_event") > 0,
    }
    return {**checks, "met": all(checks.values())}


def compare(got: Json, ref: Json, keys: Sequence[str] = STEP0_KEYS) -> Json:
    """Differences of the headline statistics against a recorded run (step 0)."""
    diffs = {k: float(got[k]) - float(ref[k]) for k in keys}  # type: ignore[arg-type]
    ok = int(got["events"]) == int(ref["events"]) and all(  # type: ignore[call-overload]
        abs(v) < STEP0_TOL for v in diffs.values()
    )
    return {"diff": diffs, "reproduced": ok}


def otr_events(book: AuctionBook, sample: str) -> dict[tuple[str, str], Json]:
    """OTRPRE-1 events (new issues announced in the window) with their tenor and P (R13)."""
    out: dict[tuple[str, str], Json] = {}
    for row in window_auctions(book, sample, "announce_d").itertuples():
        if not row.new_issue:
            continue
        k = int(row.otr_tenor)
        out[str(row.auction_d), str(row.cusip)] = {
            "announce": str(row.announce_d),
            "auction": str(row.auction_d),
            "issue": str(row.issue_d),
            "tenor": k,
            "new_issue": str(row.cusip),
            "security_term": str(row.security_term),
            "reopening": bool(row.reopening),
            "p": book.previous_new_issue(k, row.auction_d),
        }
    return out


def changes(
    books: Mapping[str, AuctionBook],
    sample: str,
    outcomes: Mapping[str, Mapping[tuple[int, str, str], object]],
) -> Json:
    """Events added or removed and P values changed by 'fixed', with each one's H1 outcome."""
    old, new = otr_events(books["old"], sample), otr_events(books["fixed"], sample)

    def outcome(mode: str, ev: Json | None) -> object:
        if ev is None or ev["p"] is None:
            return None if ev is None else "no_otr"
        return outcomes[mode].get((int(ev["tenor"]), str(ev["p"]), str(ev["announce"])), "no_plan")  # type: ignore[call-overload]

    rows: list[Json] = []
    for key in sorted(set(old) | set(new)):
        o, n = old.get(key), new.get(key)
        if o is not None and n is not None and o["p"] == n["p"] and o["tenor"] == n["tenor"]:
            continue
        kind = "added" if o is None else "removed" if n is None else "p_changed"
        base = n if n is not None else o
        assert base is not None
        rows.append(
            {
                "kind": kind,
                **{k: base[k] for k in ("announce", "auction", "issue", "tenor", "new_issue")},
                "security_term": base["security_term"],
                "p_old": None if o is None else o["p"],
                "p_fixed": None if n is None else n["p"],
                "h1_old": outcome("old", o),
                "h1_fixed": outcome("fixed", n),
            }
        )
    same = 0
    moved = 0
    for key in set(old) & set(new):
        o, n = old[key], new[key]
        if o["p"] != n["p"] or o["tenor"] != n["tenor"]:
            continue
        a, b = outcome("old", o), outcome("fixed", n)
        if a == b:
            same += 1
        else:
            moved += 1
    return {
        "rows": rows,
        "unchanged_events_same_outcome": same,
        "unchanged_events_new_outcome": moved,
    }


TRIAL_EXTRA: Final = (
    ("net_t_trade_cr1", "t"),
    ("net_2x_cost_floored_daily_t", "t"),
    ("delay_net_t_date_clustered", "t"),
)


def trial_rows(results: Mapping[str, Mapping[str, Json]], code: str) -> list[Json]:
    """trials.jsonl rows in the batch 33 schema (no nulls: non-finite values are skipped)."""
    rows: list[Json] = []
    note = (
        "L0 batch 55 Card B OTRPRE-1R build D (Claude, from b33d); OTRPRE-1 H1 fee version; "
        "on-the-run definition '{mode}'; informational repair, pre-sample already spent"
    )

    def row(cid: str, sample: str, metric: str, value: float, unit: str, n: int, mode: str) -> Json:
        return {
            "candidate_id": cid,
            "run_id": RUN_ID,
            "sample": sample,
            "metric": metric,
            "value": float(value),
            "unit": unit,
            "n_obs": int(n),
            "cost_id": COST_ID,
            "code": code,
            "status": "ok",
            "note": note.format(mode=mode),
        }

    for mode in OTR_MODES:
        cid = f"OTRPRE-1R/{mode}/D"
        for sample in SAMPLES:
            stats = results[mode][sample]
            n = int(stats["events"])  # type: ignore[call-overload]
            for metric, unit in (*TRIAL_METRICS, *TRIAL_EXTRA):
                value = stats.get(metric)
                if isinstance(value, int | float) and math.isfinite(float(value)):
                    rows.append(row(cid, sample, metric, float(value), unit, n, mode))
            pos, yrs = years_positive(stats)
            rows.append(row(cid, sample, "years_positive", pos, f"of {yrs}", n, mode))
            rule = stats["repair_rule"]
            assert isinstance(rule, dict)
            rows.append(row(cid, sample, "repair_rule_met", rule["met"], "pass", n, mode))
    return rows


def run_window(
    sample: str, data: WindowData, book: AuctionBook, costs: OrderCosts
) -> tuple[Json, dict[tuple[int, str, str], object]]:
    """Simulate OTRPRE-1 H1 in one window; return statistics and each plan's outcome."""
    eom = eom_daily(data)
    plans, drops = plans_for(H1, data, book)
    trades: list[Trade] = []
    delayed: list[Trade] = []
    outcomes: dict[tuple[int, str, str], object] = {}
    for plan in plans:
        res = simulate(data, book, plan, costs)
        key = (plan.tenor, plan.main, str(data.sessions[plan.entry_idx]))
        if isinstance(res, str):
            drops[res] = drops.get(res, 0) + 1
            outcomes[key] = res
        else:
            trades.append(res)
            outcomes[key] = f"trade net {res.net_fee:+.3f}"
        late = simulate(data, book, plan, costs, shift=1)
        if not isinstance(late, str):
            delayed.append(late)
    stats = summarize(trades, delayed, drops, data, eom)
    pos, yrs = years_positive(stats)
    stats["years_positive"] = pos
    stats["years_with_events"] = yrs
    stats["repair_rule"] = repair_rule(stats)
    print(f"{sample} {book.otr}: events {stats['events']}", flush=True)
    return stats, outcomes


def line(mode: str, sample: str, s: Json) -> str:
    """One printed summary line (no cost parameter)."""

    def g(key: str) -> float:
        v = s.get(key, math.nan)
        return float(v) if isinstance(v, int | float) else math.nan

    return (
        f"{mode:5s} {sample:11s} ev {int(g('events')):4d} net {g('net_bp_per_event'):+.3f} "
        f"ft {g('floored_daily_t'):+.2f} ct {g('net_t_date_clustered'):+.2f} "
        f"yrs+ {s.get('years_positive')}/{s.get('years_with_events')} "
        f"2x {g('net_2x_cost_bp_per_event'):+.3f} delay {g('delay_net_bp_per_event'):+.3f} "
        f"(n {s.get('delay_events')})"
    )


def main() -> None:
    """Step 0 (old on the presample), then old and fixed on every window; write outputs."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    base = OUT.parents[0] / "b33d" / "run_b33d.py"
    costs = OrderCosts(models=desk_cost.load())
    auctions, securities = cash.auctions(), cash.securities()
    books = {mode: build_book(auctions, securities, otr=mode) for mode in OTR_MODES}
    ref_pre = json.loads(REF_PRESAMPLE.read_text())["results"][H1_ID]
    ref_b33 = json.loads(REF_B33D.read_text())["results"][H1_ID]
    results: dict[str, dict[str, Json]] = {mode: {} for mode in OTR_MODES}
    provenance: dict[str, Json] = {}
    step0: dict[str, Json] = {}
    diff: dict[str, Json] = {}
    for sample in SAMPLES:
        data = load_window(sample)
        provenance[sample] = {
            "sessions": len(data.sessions),
            "first_session": str(data.sessions[0]),
            "last_session": str(data.sessions[-1]),
            **{f"last_{k}_date": str(v) for k, v in data.last_dates.items()},
        }
        outcomes: dict[str, dict[tuple[int, str, str], object]] = {}
        results["old"][sample], outcomes["old"] = run_window(sample, data, books["old"], costs)
        ref = ref_pre if sample == "presample" else ref_b33[sample]
        step0[sample] = compare(results["old"][sample], ref)
        print(sample, "old vs recorded", step0[sample], flush=True)
        if sample == "presample" and not step0[sample]["reproduced"]:
            out = {"run_id": RUN_ID, "status": "step 0 failed", "step0": step0}
            (OUT / "results.json").write_text(json.dumps(clean(out), indent=2) + "\n")
            msg = "step 0: old definition does not reproduce build D's pre-sample figures"
            raise SystemExit(msg)
        results["fixed"][sample], outcomes["fixed"] = run_window(
            sample, data, books["fixed"], costs
        )
        diff[sample] = changes(books, sample, outcomes)
    payload = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "card": "OTRPRE-1R (batch 55 Card B), build D",
        "code_sha256": code,
        "base_code": str(base.relative_to(OUT.parents[5])),
        "base_code_sha256": hashlib.sha256(base.read_bytes()).hexdigest(),
        "rule_change": B55_RULE,
        "rulings": list(RULINGS),
        "amendments_inherited": list(AMENDMENTS[:1]),
        "variant": H1_ID,
        "provenance": provenance,
        "step0_old_vs_recorded": step0,
        "changes_fixed_vs_old": diff,
        "results": results,
        "decision_presample_fixed": results["fixed"]["presample"]["repair_rule"],
    }
    (OUT / "results.json").write_text(json.dumps(clean(payload), indent=2) + "\n")
    rows = trial_rows(results, code)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(clean(r)) + "\n" for r in rows))
    for mode in OTR_MODES:
        for sample in SAMPLES:
            print(line(mode, sample, results[mode][sample]))
    for sample in SAMPLES:
        for r in diff[sample]["rows"]:  # type: ignore[attr-defined]
            print(sample, r)


if __name__ == "__main__":
    main()
