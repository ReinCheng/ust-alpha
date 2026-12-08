"""L0 batch 35: QEEDGE-1, QEPOST-1 and STRIPNET-1 on the cash windows (screener A).

Pre-registration: ``research/signals/L0/batch_2026-12-08_b35_qe.md``; rule text in
``research/ideas/gap_scan_2026-12-08/CARDS_round3.md`` (Rank 1, Rank 2, Rank 3 and section 2) and
the common rules of ``batch_2026-12-08_b31_clocks.md`` (batch 31 wins, then section 2, then the
card). Cash lane windows: development 2018-01-02..2020-12-31, validation 2021-2022, recent
2023-2024, each read through the ``ustalpha.cashrv`` readers and reported apart. The new free files
(Fed operation results by CUSIP, MSPD STRIPS) are filtered to dates on or before 2024-12-31 as they
are read, before any other step. Costs are desk-v1 through ``ustalpha.eval.desk_cost`` (parameters
never printed or written). The rulings below were written before any return was computed and are
saved to ``results.json`` with the event counts before the first simulation.

Run from the repository root::

    USTALPHA_DATA_DIR=<data> uv run --locked python research/signals/L0/claude/b35a/run_b35a.py
"""

import hashlib
import json
import math
import tempfile
from bisect import bisect_left
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from ustalpha.cashrv import cards, curve, dated, events, financing, marks, pnl, windows
from ustalpha.config import DATA_DIR
from ustalpha.data import cash
from ustalpha.eval import desk_cost

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
COST_ID: Final = "desk-v1"
SAMPLES: Final = ("development", "validation", "recent")
SEAL: Final = date(2025, 1, 1)
LAST_READABLE: Final = date(2024, 12, 31)
OPS_SUMMARY: Final = DATA_DIR / "ops" / "fed_tsy_ops.csv"
OPS_DETAILS: Final = DATA_DIR / "ops" / "fed_tsy_ops_details.csv"
MSPD_STRIPS: Final = DATA_DIR / "supply" / "mspd_strips.csv"
COUPON_PURCHASE: Final = "Outright Coupon Purchase"
MIN_PAR_USD: Final = 100e6  # small-value operations excluded as events (R4)
EDGE_MIN_DAYS: Final = 1.1 * 365.25  # edge at least 1.1 years after d
EDGE_BAND_DAYS: Final = 183  # inside / outside sets: within 183 days of the edge
DECISION_MIN: Final = 13 * 60  # 13:00 New York decision clock
LATE_CLOSE_MIN: Final = 14 * 60 + 30  # QEPOST-1: entry at d only if closeTime <= 14:30
HEAVY_SHARE: Final = 0.005  # par accepted / outstanding >= 0.5%
PAIR_MAX_DAYS: Final = 365  # QEPOST-1: z within 1 year of h
NS_MIN: Final = 0.005  # STRIPNET-1: |net stripping| >= 0.5% of outstanding
STRIP_MIN_YEARS: Final = 5.0
MSPD_SESSION: Final = 6  # MSPD usable from the 6th business day of m+1
NEAR_SESSIONS: Final = 10  # "auctioned within 10 sessions"
SPRING: Final = (date(2020, 3, 12), date(2020, 4, 30))
EOM_TARGET_YEARS: Final = 5.0
MIN_TRADES: Final = 100
NOMINAL: Final = ("note", "bond")
PATH_EDGE: Final = (0, 1, 3, 5)
PATH_POST: Final = (1, 2, 3, 5, 10, 15, 20)
type FloatArray = NDArray[np.float64]
type Row = dict[str, str | int | float]


@dataclass(frozen=True, slots=True, kw_only=True)
class Spec:
    """One registered rule: card, variant, candidate id and bracket mode."""

    card: str
    variant: str
    candidate_id: str
    mode: str = "maturity"
    decided: bool = True  # False: reported sensitivity or placebo, never decides

    @property
    def key(self) -> str:
        """Event key ``card/variant``."""
        return f"{self.card}/{self.variant}"


SPECS: Final = (
    Spec(card="QEEDGE-1", variant="H1", candidate_id="QEEDGE-1/H1/b35"),
    Spec(card="QEEDGE-1", variant="S1", candidate_id="QEEDGE-1/S1/b35"),
    Spec(card="QEEDGE-1", variant="S2", candidate_id="QEEDGE-1/S2/b35"),
    Spec(card="QEEDGE-1", variant="P0", candidate_id="QEEDGE-1/P0/b35-smallvalue", decided=False),
    Spec(card="QEPOST-1", variant="H1", candidate_id="QEPOST-1/H1/b35"),
    Spec(card="QEPOST-1", variant="S1", candidate_id="QEPOST-1/S1/b35"),
    Spec(card="QEPOST-1", variant="S2", candidate_id="QEPOST-1/S2/b35"),
    Spec(card="STRIPNET-1", variant="H1", candidate_id="STRIPNET-1/H1/b35"),
    Spec(card="STRIPNET-1", variant="S1", candidate_id="STRIPNET-1/S1/b35"),
    Spec(card="STRIPNET-1", variant="S2", candidate_id="STRIPNET-1/S2/b35"),
    Spec(
        card="STRIPNET-1",
        variant="H1D",
        candidate_id="STRIPNET-1/H1/b35-durbracket",
        mode="duration",
        decided=False,
    ),
)
QE_CARDS: Final = ("QEEDGE-1", "QEPOST-1")

RULINGS: Final = (
    "R1 Data and seal. Each window is read separately: FedInvest prices (cashrv readers, year "
    "partitions to the window end), SOFR/EFFR (financing.read_rates), SOMA lending details "
    "(financing.read_seclending, window years), 11:30 futures marks (only for the library's "
    "stale-quote flag), the 11:30 basis survey (dated.read_survey_basis, only to name front and "
    "next CTDs), the security master (static terms) and the auction file (auction_date <= window "
    "end). The new files are filtered on their own date column immediately after the CSV is "
    "parsed and before any other step: Fed coupon operations to operationDate <= min(window end + "
    "10 days, 2024-12-31) (the extra days only supply the schedule of the operation after the "
    "window's last session, for R6's d+1 rule), their CUSIP results to the window end, MSPD STRIPS "
    "to record_date <= window end. Nothing dated 2025-01-01 or later enters any computation; the "
    "script asserts the latest date of every table and records it; a test checks the readers.",
    "R2 Windows and edges. An event belongs to the window holding its entry session and is traded "
    "only if its scheduled exit lies in the same window (else dropped, counted). Session "
    "arithmetic is on the FedInvest price calendar: 'X+k' = k price dates after the first price "
    "date on or after X; 'X-1' = the last price date before X. An entry that falls on an early "
    "close moves to the next full session where that keeps it causal and before the exit "
    "(QEPOST-1, STRIPNET-1); QEEDGE-1's entry must be the full session d-1 itself, else no trade "
    "(moving it to d would enter after the operation). Library exit rule: the first full session "
    "on or after the due date with EOD marks on every leg, spike-free within three sessions, else "
    "forced on the third.",
    "R3 Fills, carry, costs. Decisions at 13:00 New York from the 11:30 survey; fills at eod_px "
    "(about 15:30) on entry and exit sessions; library spike rule on every leg at entry. "
    "ustalpha.cashrv.pnl: T+1 settlement, coupons inside the hold, daily mark-to-market, ACT/360 "
    "financing at SOFR (EFFR before 2018-04-02), long legs pay it, short legs earn it. desk-v1 "
    "per order at each leg's own cash bucket and size (share x USD 3k DV01), entry and exit; the "
    "2x stress doubles every order. P&L in yield bp per unit of the traded CUSIP's USD 3k DV01; "
    "hedge legs sum to that DV01.",
    "R4 Which operations count. 'Fed coupon operation' = operationType 'Outright Coupon Purchase' "
    "in fed_tsy_ops.csv (nominal coupons; TIPS, bills, FRNs, agency debt and sales are not "
    "coupon purchases). Events of QEEDGE-1 and QEPOST-1: coupon purchases with "
    "totalParAmtAccepted >= USD 100 million. The file carries no 'small-value' label; the USD 100 "
    "million line is the proxy, as in OPS-1 (whose Amendment 1 notes the Desk labelled small-value "
    "operations in the schedule, so the filter is known before d). Small operations still count "
    "(any size) for the outside-set rule ('not inside the range of any Fed coupon operation on "
    "d-1..d+1') and for the previous-operation exclusion (R7), because they are Fed coupon "
    "operations. Several operations on one day are separate events (their own range and edges).",
    "R5 Public times (assumptions applied as written, batch 35). The schedule (date and range) is "
    "known at the 13:00 decision of d-1, including 2020-03-12..2020-04-30, which is reported apart "
    "(the Desk then announced day by day; the assumption is weakest there). Inclusion lists "
    "(I/E by CUSIP) are public at releaseTime on the operation date. Par accepted by CUSIP is "
    "public at closeTime + 15 minutes; QEPOST-1 enters at eod of d only if closeTime <= 14:30, "
    "else at the next session. MSPD for month m is usable from the 6th FedInvest price date of "
    "m+1. Coverage check (no prices): the share of the master's outstanding nominal CUSIPs "
    "maturing inside an event operation's range that appear in its results (I or E) is reported; "
    "a low share would contradict the assumption that the results list every eligible CUSIP.",
    "R6 QEEDGE-1 legs. Range [lo, hi] = maturityRangeStart..maturityRangeEnd, inclusive. An edge e "
    "qualifies if e - d >= 1.1 x 365.25 days. Inside set: lo edge, lo <= maturity <= min(lo + 183 "
    "days, hi); hi edge, max(hi - 183 days, lo) <= maturity <= hi. Outside set: lo edge, lo - 183 "
    "days <= maturity < lo; hi edge, hi < maturity <= hi + 183 days; and the maturity is not "
    "inside [lo', hi'] of any coupon operation (any size) dated on the session d-1, d or the next "
    "price date after d (the next business day if d is the window's last session). Candidates for "
    "both sets: the 13:00 survey universe of the entry day d-1 (library survey_universe: nominal, "
    "non-callable, 1.5-30 years remaining, stale quotes removed; so legs under 1.5 years are not "
    "tradable), less current on-the-runs, CUSIPs auctioned within 10 sessions, front or next CTDs "
    "and previous-operation E CUSIPs (R7). Nearest = smallest |maturity - e| in days, ties to "
    "CUSIP order. H1: long the nearest inside, short the nearest outside (DV01-matched single "
    "leg), entry eod d-1, exit eod d. S1: exit eod d+3. S2: two pairs (nearest inside vs nearest "
    "outside, second vs second), each half of the edge (weight 1/2), needing two CUSIPs on each "
    "side; 'duration-matched' is read as each pair DV01-matched with equal DV01 on the two inside "
    "legs and on the two outside legs. An edge with an empty set is dropped (counted). Edge "
    "classes for reporting: 20-year edge = edge 15-25 years after d (old 30-year vs 20-year "
    "bonds).",
    "R7 Previous-operation exclusion. For each CUSIP, its latest listing in the results of any "
    "coupon purchase (any size) public before the 13:00 decision of the entry day (operation date "
    "before the entry day, or the entry day with releaseTime <= 13:00). If that listing is E the "
    "CUSIP is excluded from both QEEDGE-1 sets. A CUSIP never listed is not excluded. A listing "
    "means the operation's range covered it, so this is 'E in the previous operation covering it'.",
    "R8 Common exclusions. Current on-the-runs: the latest original nominal issue of each tenor "
    "2, 3, 5, 7, 10, 20 (from 2020-05) and 30 with issue date <= the entry day. Auctioned within "
    "10 sessions: an auction (new or reopening) within 10 bond-market business days before or "
    "after the entry day, counted only once announced or held by the entry day. Front or next "
    "CTD: a CUSIP that is the CTD of any root's front or next contract in the 11:30 basis survey "
    "published by 13:00 on the entry day (ZT, Z3N, ZF, ZN, TN, ZB, UB).",
    "R9 QEPOST-1 sets. Operation results of d (accepted par, I/E). Outstanding of a CUSIP at d = "
    "sum of total_accepted_usd of its auctions issued on or before d (auction file, as section 2; "
    "a cross-check against MSPD outstanding is reported). Share = par accepted / outstanding. H "
    "(long): included CUSIPs with accepted > 0, share >= 0.5%, and share >= the share ranked "
    "ceil(n/3) among the operation's n included CUSIPs (descending; ties at the line are in). Z "
    "(short): included CUSIPs with zero accepted. Both: in the 13:00 survey universe of the entry "
    "day (stale removed), not current on-the-run, not auctioned within 10 sessions, not front or "
    "next CTD. Each h (in share order) is paired with the z of nearest maturity, |difference| <= "
    "365 days, ties to CUSIP; a z may serve several h; an h with no z is dropped. Entry eod d if "
    "closeTime <= 14:30, else the next session (moved to the next full session if an early close); "
    "exit eod d+5 (S2: d+20). S1: within one operation, for each maturity date with two or more "
    "eligible included CUSIPs, long the highest share and short the lowest (ties CUSIP) if the gap "
    "is >= 0.5 percentage points, no H/Z condition, same dates as H1.",
    "R10 STRIPNET-1 signal. MSPD table V: security_class2_desc is the underlying CUSIP; nominal "
    "non-callable notes and bonds of the master only. NS(m) = (portion_stripped(m) - "
    "portion_stripped(m-1)) / outstanding(m), both months present. Reopened in m = outstanding(m) "
    "!= outstanding(m-1) (dropped). Remaining maturity >= 5 years at the entry. Dropped: current "
    "on-the-runs and front or next CTDs at the entry. Long NS >= +0.5%, short NS <= -0.5%. Entry "
    "eod of the 6th price date of m+1 (next full session if an early close), exit eod of the 6th "
    "price date of m+2. The traded CUSIP needs a 13:00 survey quote on the entry day. S1: same "
    "maturity twins with valid NS and the same filters; long the highest NS, short the lowest "
    "(ties CUSIP) when the gap is >= 0.5 pp (single DV01-matched leg). S2: NS3 = NS(m) + NS(m-1) + "
    "NS(m-2), each month valid (not reopened), same thresholds and bracket as H1.",
    "R11 Strict cash bracket for STRIPNET-1 H1 and S2 (batch 21, library cash_bracket_strict). "
    "Candidates: the 13:00 survey universe of the entry day (stale removed) less current "
    "on-the-runs, front or next CTDs and every CUSIP that is itself a signal that month (|NS| >= "
    "0.5%), other than the traded one. Legs: the nearest strictly shorter and strictly longer "
    "remaining maturity (ties to CUSIP), weights matching the traded CUSIP's DV01 and modified "
    "duration at the entry EOD. No fallback: unbracketed duration or a leg order outside desk-v1's "
    "fitted size range means no trade (counted). Curve end (no eligible issue on one side at "
    "all): the single nearest issue on the other side at full DV01. Pre-declared sensitivity "
    "(reported, never decides): STRIPNET-1/H1/b35-durbracket chooses the legs by 13:00 survey "
    "modified duration with the library's single-leg fallback (batch 33 screen C R19 style).",
    "R12 Statistic units. QEEDGE-1: one unit = one edge (S2: the edge's two pairs at weight 1/2); "
    "cluster = operation date d. QEPOST-1: one unit = one operation; its P&L = the mean over its "
    "filled pairs (weight 1/n per pair); cluster = d. STRIPNET-1: one unit = one month; its P&L = "
    "the mean over its filled positions (weight 1/n); cluster = the month. 'bp per event' = mean "
    "over units; t = cluster-robust (CR1) by cluster. Daily ledger = the weighted sum of open "
    "trades each session (flat days zero), floored daily t = mean / max(iid, NW10, NW21) SE. The "
    "binding t is the smaller of the cluster t and the floored daily t. Year = the cluster's year.",
    "R13 SOMA fee. Every variant runs twice: GC (no specials, an upper bound for shorts) and "
    "fee-charged (every short leg that appears in that night's New York Fed SOMA lending results "
    "published by 13:00 pays the weighted-average fee above 5 bp, batch 18c). The fee-charged "
    "version decides every card (section 2: SOMA fee charged where listed, decision version).",
    "R14 L0 gates on development, decision version (batch 18 section 5, batch 31, PROCESS 1): (1) "
    "net > 0, binding t >= 2.0; (2) power line binding t >= 2.45; (3) net > 0 in at least two of "
    "2018, 2019, 2020 (years without units do not count as positive) and no calendar year above "
    "60% of development daily-ledger net; (4) gross per trade >= 3x the mean round trip; (5) "
    "one-session delay (library delayed plan: same legs, entry and exit one session later) keeps "
    "a positive mean net per unit; (6) validation MDE = 2 x development SE x sqrt(development "
    "clusters / validation clusters) <= development net; (7) at least 100 development trades "
    "(edges, pairs or positions).",
    "R15 Book admission (batch 16) and the recent rule. Net per unit > 0 in development and "
    "validation; development binding t >= 1.0; daily mean without the five best days > 0 in each "
    "window; no calendar year above 40% of development or 60% of validation daily-ledger net; "
    "daily correlation with the EOM-1 cash proxy below 0.3 (full sample, and joint active days "
    "when >= 20) in development and validation. STRIPNET-1 also needs recent net > 0 (batch 31). "
    "QEEDGE-1 and QEPOST-1 are exempt from the recent check by batch 35 (no purchases of size in "
    "2023-2024); a pass would make them a conditional sleeve for an L1 on Treasury buybacks. "
    "QEEDGE-1 and QEPOST-1 are one family for admission (their daily correlation is reported).",
    "R16 EOM-1 cash proxy (batch 18 C0 item 3): each month, three sessions before the month's last "
    "price date, buy the eligible nominal note nearest 5.0 years to maturity (13:00 survey "
    "universe; on-the-run, first off-the-run and when-issued excluded; stale out; ties to CUSIP), "
    "unhedged, USD 3k DV01, exit at the month's last price date, desk-v1 costs; its daily net "
    "ledger is the reference series.",
    "R17 Diagnostics (no gate). QEEDGE-1: 2020-03-12..2020-04-30 apart and without it; 20-year "
    "edges apart and without them; edge classes; the pure yield-spread path -(dy_in - dy_out) from "
    "entry to d, d+1, d+3, d+5; share of inside legs listed I and bought on d. QEPOST-1: spring "
    "2020 apart; path d+1..d+20; the CRES-1 control = OLS of pair net on the entry fitted-curve "
    "residual spread (r_h - r_z, NSS fit of the entry day's 13:00 survey without on-the-run, first "
    "off-the-run and when-issued issues; positive = h cheap), CR1 by date. STRIPNET-1: the monthly "
    "autocorrelation of NS (a flow statistic, no price) and sign persistence; long and short sides "
    "apart. QEEDGE-1/P0: the H1 rule on 2023-2024 coupon purchases of any size (all small-value), "
    "a placebo, never decides. Holm over each card's two secondaries' one-sided development p.",
)


# ------------------------------------------------------------------------------ calendar


def first_on_or_after(sessions: Sequence[date], day: date) -> int:
    """Index of the first session on or after ``day`` (``len(sessions)`` if none)."""
    return bisect_left(sessions, day)


def offset(sessions: Sequence[date], day: date, k: int) -> date | None:
    """Session ``day + k`` (R2); ``k = -1`` is the last session before ``day``; None outside."""
    if not sessions or not sessions[0] <= day <= sessions[-1]:
        return None
    j = first_on_or_after(sessions, day) + k
    return sessions[j] if 0 <= j < len(sessions) else None


def entry_session(sessions: Sequence[date], full: Collection[date], day: date) -> date | None:
    """First full session on or after ``day`` inside the calendar (R2), else None."""
    if not sessions or day < sessions[0]:
        return None
    for i in range(first_on_or_after(sessions, day), len(sessions)):
        if sessions[i] in full:
            return sessions[i]
    return None


def nth_session_of_month(sessions: Sequence[date], year: int, month: int, n: int) -> date | None:
    """The n-th price date of a calendar month (R10), None if the calendar lacks it."""
    start = date(year, month, 1)
    if not sessions or (sessions[0] - start).days > 4:
        return None  # the calendar starts after the month's first business days
    j = first_on_or_after(sessions, start) + n - 1
    if j >= len(sessions) or (sessions[j].year, sessions[j].month) != (year, month):
        return None
    return sessions[j]


def business_shift(day: date, k: int, holidays: Collection[date]) -> date:
    """``day`` shifted by k bond-market business days (R8)."""
    shifted = np.busday_offset(
        np.datetime64(day, "D"),
        k,
        roll="backward" if k >= 0 else "forward",
        holidays=np.asarray(sorted(holidays), dtype="datetime64[D]"),
    )
    return pd.Timestamp(shifted).date()


def in_spring(day: date) -> bool:
    """True inside 2020-03-12..2020-04-30 (schedules announced day by day)."""
    return SPRING[0] <= day <= SPRING[1]


# ------------------------------------------------------------------------------ new files


def assert_sealed(days: Iterable[Any], what: str) -> date:
    """Return the latest date read, raising if it is on or after the 2025-01-01 seal."""
    stamps = [pd.Timestamp(d).date() for d in days]
    if not stamps:
        msg = f"{what}: no dates read"
        raise ValueError(msg)
    latest = max(stamps)
    if latest >= SEAL:
        msg = f"{what}: a date on or after {SEAL} was read ({latest})"
        raise AssertionError(msg)
    return latest


def _minutes(clock: pd.Series) -> NDArray[np.int64]:
    parts = clock.astype(str).str.strip().str.split(":", expand=True).astype(int)
    return np.asarray(parts[0] * 60 + parts[1], dtype=np.int64)


def _dates(values: pd.Series) -> NDArray[np.object_]:
    return np.asarray(pd.DatetimeIndex(pd.to_datetime(values)).date, dtype=object)


def read_operations(end: date, path: Path = OPS_SUMMARY) -> pd.DataFrame:
    """Fed coupon purchase operations dated on or before ``end`` (R1, R4); filter first."""
    raw = pd.read_csv(path, comment="#", dtype=str, keep_default_na=False)
    stamp = pd.to_datetime(raw["operationDate"])
    raw = raw.loc[stamp.le(pd.Timestamp(min(end, LAST_READABLE)))]
    raw = raw.loc[raw["operationType"].eq(COUPON_PURCHASE)]
    out = pd.DataFrame(
        {
            "op_id": raw["operationId"].str.strip().to_numpy(),
            "day": _dates(raw["operationDate"]),
            "release_min": _minutes(raw["releaseTime"]),
            "close_min": _minutes(raw["closeTime"]),
            "lo": _dates(raw["maturityRangeStart"]),
            "hi": _dates(raw["maturityRangeEnd"]),
            "accepted_usd": pd.to_numeric(raw["totalParAmtAccepted"]).to_numpy(dtype=float),
        }
    )
    assert_sealed(out["day"], "coupon operations")
    return out.sort_values(["day", "close_min", "op_id"], ignore_index=True)


def read_results(end: date, path: Path = OPS_DETAILS) -> pd.DataFrame:
    """CUSIP results of coupon purchases dated on or before ``end`` (R1); filter first."""
    raw = pd.read_csv(path, comment="#", dtype=str, keep_default_na=False)
    stamp = pd.to_datetime(raw["operationDate"])
    raw = raw.loc[stamp.le(pd.Timestamp(min(end, LAST_READABLE)))]
    raw = raw.loc[raw["operationType"].eq(COUPON_PURCHASE)]
    out = pd.DataFrame(
        {
            "op_id": raw["operationId"].str.strip().to_numpy(),
            "day": _dates(raw["operationDate"]),
            "release_min": _minutes(raw["releaseTime"]),
            "cusip": raw["cusip"].str.strip().to_numpy(),
            "included": raw["inclusionIndicator"].str.strip().eq("I").to_numpy(),
            "accepted_usd": pd.to_numeric(raw["parAmountAccepted"], errors="coerce")
            .fillna(0.0)
            .to_numpy(dtype=float),
        }
    )
    assert_sealed(out["day"], "operation results")
    return out


def read_strips(end: date, path: Path = MSPD_STRIPS) -> pd.DataFrame:
    """MSPD table V by underlying CUSIP and month, USD, record_date <= ``end`` (R1, R10)."""
    raw = pd.read_csv(path, comment="#", dtype={"security_class2_desc": str, "cusip": str})
    stamp = pd.to_datetime(raw["record_date"])
    raw = raw.loc[stamp.le(pd.Timestamp(min(end, LAST_READABLE)))]
    month = pd.DatetimeIndex(pd.to_datetime(raw["record_date"])).to_period("M")
    out = pd.DataFrame(
        {
            "month": month,
            "record_date": _dates(raw["record_date"]),
            "cusip": raw["security_class2_desc"].str.strip().to_numpy(),
            "stripped_usd": 1e3 * raw["portion_stripped_amt"].to_numpy(dtype=float),
            "outstanding_usd": 1e3 * raw["outstanding_amt"].to_numpy(dtype=float),
        }
    )
    assert_sealed(out["record_date"], "MSPD STRIPS")
    if out.duplicated(["month", "cusip"]).any():
        msg = "MSPD STRIPS repeats a (month, CUSIP) row"
        raise ValueError(msg)
    return out


def net_stripping(strips: pd.DataFrame, nominal: Collection[str]) -> pd.DataFrame:
    """NS by (month, CUSIP) for nominal CUSIPs (R10): NaN where reopened or a month is missing.

    Returns columns ``month``, ``cusip``, ``ns``, ``ns3`` (sum of three valid months, else NaN).
    """
    rows = strips.loc[strips["cusip"].isin(set(nominal))].sort_values(["cusip", "month"])
    prev_month = rows.groupby("cusip")["month"].shift()
    consecutive = prev_month.notna() & (rows["month"] == prev_month + 1)
    d_strip = rows.groupby("cusip")["stripped_usd"].diff()
    same_out = rows["outstanding_usd"].eq(rows.groupby("cusip")["outstanding_usd"].shift())
    valid = consecutive & same_out & rows["outstanding_usd"].gt(0)
    ns = (d_strip / rows["outstanding_usd"]).where(valid)
    out = rows[["month", "cusip"]].assign(ns=ns.to_numpy(dtype=float))
    lag1 = out.groupby("cusip")["ns"].shift(1)
    lag2 = out.groupby("cusip")["ns"].shift(2)
    m1 = out.groupby("cusip")["month"].shift(1)
    m2 = out.groupby("cusip")["month"].shift(2)
    chain = (m1.notna() & m2.notna()) & (out["month"] == m1 + 1) & (out["month"] == m2 + 2)
    return out.assign(ns3=(out["ns"] + lag1 + lag2).where(chain))


# ------------------------------------------------------------------------------ reference data


def nominal_master(master: pd.DataFrame) -> pd.DataFrame:
    """Non-callable nominal notes and bonds with ``maturity`` and ``issue_date`` as dates."""
    keep = master["security_type"].isin(NOMINAL) & master["call_date"].isna()
    out = master.loc[keep, ["cusip", "maturity", "issue_date"]]
    return out.assign(
        maturity=pd.DatetimeIndex(out["maturity"]).date,
        issue_date=pd.DatetimeIndex(out["issue_date"]).date,
    ).reset_index(drop=True)


def current_otrs(issues: pd.DataFrame, day: date) -> frozenset[str]:
    """Latest original issue of each tenor issued on or before ``day`` (R8)."""
    known = issues.loc[issues["issue_date"].le(pd.Timestamp(day))].sort_values(
        ["issue_date", "auction_date", "cusip"]
    )
    return frozenset(str(c) for c in known.drop_duplicates("tenor", keep="last")["cusip"])


def recently_auctioned(
    auctions: pd.DataFrame, day: date, holidays: Collection[date]
) -> frozenset[str]:
    """CUSIPs auctioned within 10 business days of ``day``, if known by ``day`` (R8)."""
    lo = pd.Timestamp(business_shift(day, -NEAR_SESSIONS, holidays))
    hi = pd.Timestamp(business_shift(day, NEAR_SESSIONS, holidays))
    stamp = pd.Timestamp(day)
    known = auctions["auction_date"].le(stamp) | auctions["announcement_date"].le(stamp)
    rows = auctions.loc[known & auctions["auction_date"].between(lo, hi)]
    return frozenset(str(c) for c in rows["cusip"])


def previous_excluded(results: pd.DataFrame, day: date) -> frozenset[str]:
    """CUSIPs whose latest listing public by 13:00 of ``day`` is E (R7)."""
    days = results["day"].to_numpy()
    public = (days < day) | ((days == day) & (results["release_min"].to_numpy() <= DECISION_MIN))
    known = results.loc[public].sort_values(["day", "release_min", "op_id"])
    last = known.drop_duplicates("cusip", keep="last")
    return frozenset(str(c) for c in last.loc[~last["included"].astype(bool), "cusip"])


def outstanding_on(auctions: pd.DataFrame, cusips: Collection[str], day: date) -> pd.Series:
    """Accepted par (USD) of each CUSIP's auctions issued on or before ``day`` (R9)."""
    rows = auctions.loc[
        auctions["cusip"].isin(set(cusips)) & auctions["issue_date"].le(pd.Timestamp(day))
    ]
    return rows.groupby("cusip")["total_accepted_usd"].sum()


def heavy_and_zero(included: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split an operation's included rows (columns cusip, accepted_usd, share) into H and Z (R9)."""
    n = len(included)
    if n == 0:
        return included, included
    ranked = included.sort_values(["share", "cusip"], ascending=[False, True])
    line = float(ranked["share"].iloc[math.ceil(n / 3) - 1])
    heavy = ranked.loc[
        ranked["accepted_usd"].gt(0) & ranked["share"].ge(HEAVY_SHARE) & ranked["share"].ge(line)
    ]
    zero = included.loc[included["accepted_usd"].eq(0)]
    return heavy, zero


def nearest_by_maturity(
    pool: pd.DataFrame, target: date, *, max_days: float = math.inf
) -> str | None:
    """CUSIP in ``pool`` (columns cusip, maturity as date) nearest ``target``; ties to CUSIP."""
    if pool.empty:
        return None
    gap = np.abs([(m - target).days for m in pool["maturity"]])
    ranked = pool.assign(gap=gap).loc[lambda f: f["gap"].le(max_days)]
    if ranked.empty:
        return None
    return str(ranked.sort_values(["gap", "cusip"])["cusip"].iloc[0])


def edge_sets(
    pool: pd.DataFrame,
    *,
    edge: date,
    side: str,
    lo: date,
    hi: date,
    covered: Sequence[tuple[date, date]],
) -> tuple[list[str], list[str]]:
    """Inside and outside CUSIPs of one edge, nearest first (R6).

    Args:
        pool: candidate rows with ``cusip`` and ``maturity`` (date).
        edge: the edge date e.
        side: "lo" or "hi".
        lo: the operation's range start.
        hi: the operation's range end.
        covered: ranges of every coupon operation on d-1..d+1 (outside legs must avoid them).
    """
    band = timedelta(days=EDGE_BAND_DAYS)
    mats = list(pool["maturity"])
    if side == "lo":
        inside = [lo <= m <= min(edge + band, hi) for m in mats]
        outside = [edge - band <= m < edge for m in mats]
    else:
        inside = [max(edge - band, lo) <= m <= hi for m in mats]
        outside = [edge < m <= edge + band for m in mats]
    free = [not any(a <= m <= b for a, b in covered) for m in mats]
    gap = [abs((m - edge).days) for m in mats]
    frame = pool.assign(gap=gap)
    ins = frame.loc[np.asarray(inside, dtype=bool)].sort_values(["gap", "cusip"])
    outs = frame.loc[np.asarray(outside, dtype=bool) & np.asarray(free, dtype=bool)].sort_values(
        ["gap", "cusip"]
    )
    return [str(c) for c in ins["cusip"]], [str(c) for c in outs["cusip"]]


# ------------------------------------------------------------------------------ window inputs


@dataclass(frozen=True, slots=True, kw_only=True)
class Context:
    """One window's market, survey universe, reference tables, new files and fee schedule."""

    sample: str
    market: pnl.Market
    holidays: frozenset[date]
    survey: Mapping[date, pd.DataFrame]  # non-stale 13:00 rows by day, maturity as date
    quoted: frozenset[tuple[date, str]]  # every 13:00 survey (date, CUSIP), stale included
    auctions: pd.DataFrame
    issues: pd.DataFrame
    master: pd.DataFrame
    fees: pd.DataFrame
    excluded: frozenset[tuple[date, str]]  # OTR, first off-the-run, WI (EOM proxy, NSS fit)
    full: frozenset[date]
    duration: Mapping[tuple[date, str], float]
    ctds: Mapping[date, frozenset[str]]
    operations: pd.DataFrame
    results: pd.DataFrame
    strips: pd.DataFrame
    last_read: dict[str, str]
    mode: str = "maturity"

    @property
    def sessions(self) -> tuple[date, ...]:
        """FedInvest price dates of the window."""
        return self.market.sessions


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
            "term_years",
            "results_at_utc",
            "total_accepted_usd",
        ],
        filters=[("auction_date", "<=", pd.Timestamp(end))],
    )
    keep = table["security_type"].isin(NOMINAL) & ~table["cash_management_bill"].astype(bool)
    return table.loc[keep].reset_index(drop=True)


def ctd_sets(basis: pd.DataFrame) -> dict[date, frozenset[str]]:
    """Front and next CTDs by session from the 11:30 basis survey public by 13:00 (R8)."""
    known = events.known_survey(basis)
    ctd = known.loc[known["cusip"].eq(known["ctd_cusip"])]
    days = pd.DatetimeIndex(ctd["session_date"]).date
    out: dict[date, set[str]] = {}
    for day, cusip in zip(days, ctd["cusip"], strict=True):
        out.setdefault(day, set()).add(str(cusip))
    return {k: frozenset(v) for k, v in out.items()}


def load(sample: str, master: pd.DataFrame, models: Mapping[str, desk_cost.DeskCost]) -> Context:
    """Read one window and build its market, survey, fee schedule and new files (no returns)."""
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
    clean = clean.assign(maturity=pd.DatetimeIndex(clean["maturity"]).date)
    basis = dated.read_survey_basis(sample=sample)
    operations = read_operations(min(hi + timedelta(days=10), LAST_READABLE))
    results = read_results(hi)
    strips = read_strips(hi)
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
        "basis_survey": str(assert_sealed(pd.DatetimeIndex(basis["session_date"]), "basis")),
        "fed_coupon_operations": str(assert_sealed(operations["day"], "operations")),
        "fed_operation_results": str(assert_sealed(results["day"], "results")),
        "mspd_strips": str(assert_sealed(strips["record_date"], "strips")),
    }
    return Context(
        sample=sample,
        market=market,
        holidays=frozenset(holidays),
        survey=dict(iter(clean.groupby("date", sort=False))),
        quoted=frozenset(zip(universe["date"], universe["cusip"], strict=True)),
        auctions=auctions,
        issues=events.new_coupon_issues(auctions),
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
        ctds=ctd_sets(basis),
        operations=operations,
        results=results,
        strips=strips,
        last_read=last,
    )


# ------------------------------------------------------------------------------ events


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    """One registered trade before pricing."""

    key: str  # "<card>/<variant>"
    unit: str  # statistic unit: edge, operation or month (R12)
    cluster: date  # operation date d or the month's entry session
    main: str
    side: int
    entry: date
    due: date
    hedge: tuple[str, ...]
    style: str = "cash_single"
    nearest: str = ""
    curve_end: bool = False
    tag: str = ""
    spring: bool = False
    signal: float = math.nan


type Built = tuple[dict[str, list[Event]], dict[str, Counter[str]]]


def _record(built: Built, key: str, item: Event | str) -> None:
    out, drops = built
    if isinstance(item, str):
        drops.setdefault(key, Counter())[item] += 1
    else:
        out.setdefault(key, []).append(item)


def _pool(ctx: Context, day: date, exclude: Collection[str]) -> pd.DataFrame:
    rows = ctx.survey.get(day)
    if rows is None:
        return pd.DataFrame(columns=["cusip", "maturity"])
    return rows.loc[~rows["cusip"].isin(set(exclude)), ["cusip", "maturity"]]


def common_exclusions(ctx: Context, day: date, *, auctions: bool = True) -> frozenset[str]:
    """On-the-runs, recent auctions (optional) and front or next CTDs on ``day`` (R8)."""
    out = set(current_otrs(ctx.issues, day)) | set(ctx.ctds.get(day, frozenset()))
    if auctions:
        out |= recently_auctioned(ctx.auctions, day, ctx.holidays)
    return frozenset(out)


def edge_shortfall(inside: int, outside_raw: int, outside: int, need: int) -> str:
    """Why an edge cannot be paired ('' if it can): the first set that is too small (R6)."""
    if inside < need:
        return "inside set too small"
    if outside_raw < need:
        return "outside set too small (no candidate within 183 days)"
    if outside < need:
        return "outside set emptied by the d-1..d+1 operation rule"
    return ""


def _edge_class(years: float) -> str:
    if years < 3:
        return "1-3y"
    if years < 6:
        return "3-6y"
    if years < 15:
        return "6-15y"
    if years <= 25:
        return "20y edge (15-25y)"
    return "25y+"


def _next_session(ctx: Context, day: date) -> date:
    nxt = offset(ctx.sessions, day, 1)
    return nxt if nxt is not None else business_shift(day, 1, ctx.holidays)


def qeedge_events(ctx: Context, *, placebo: bool = False) -> Built:
    """QEEDGE-1 H1, S1, S2 (or the P0 placebo on small-value operations) of one window (R6)."""
    built: Built = ({}, {})
    s = ctx.sessions
    ops = ctx.operations
    chosen = ops.loc[
        ops["accepted_usd"].lt(MIN_PAR_USD) if placebo else ops["accepted_usd"].ge(MIN_PAR_USD)
    ]
    keys = ("QEEDGE-1/P0",) if placebo else ("QEEDGE-1/H1", "QEEDGE-1/S1", "QEEDGE-1/S2")
    for op in chosen.itertuples(index=False):
        d: date = op.day
        if not s[0] < d <= s[-1]:
            continue
        entry = offset(s, d, -1)
        if d not in s or entry is None or entry not in ctx.full:
            for key in keys:
                _record(built, key, "entry session d-1 missing or early close")
            continue
        nxt = _next_session(ctx, d)
        near = ops.loc[[entry <= x <= nxt for x in ops["day"]]]
        covered = list(zip(near["lo"], near["hi"], strict=True))
        excl = common_exclusions(ctx, entry) | previous_excluded(ctx.results, entry)
        pool = _pool(ctx, entry, excl)
        dues = {
            "QEEDGE-1/H1": d,
            "QEEDGE-1/S1": offset(s, d, 3),
            "QEEDGE-1/S2": d,
            "QEEDGE-1/P0": d,
        }
        for side, edge in (("lo", op.lo), ("hi", op.hi)):
            if (edge - d).days < EDGE_MIN_DAYS:
                continue
            ins, outs = edge_sets(pool, edge=edge, side=side, lo=op.lo, hi=op.hi, covered=covered)
            raw = len(edge_sets(pool, edge=edge, side=side, lo=op.lo, hi=op.hi, covered=())[1])
            years = (edge - d).days / curve.DAYS_PER_YEAR
            for key in keys:
                due = dues[key]
                if due is None:
                    _record(built, key, "exit after window")
                    continue
                need = 2 if key.endswith("S2") else 1
                short = edge_shortfall(len(ins), raw, len(outs), need)
                if short:
                    _record(built, key, short)
                    continue
                for k in range(need):
                    _record(
                        built,
                        key,
                        Event(
                            key=key,
                            unit=f"{op.op_id}|{side}",
                            cluster=d,
                            main=ins[k],
                            side=1,
                            entry=entry,
                            due=due,
                            hedge=(outs[k],),
                            tag=_edge_class(years),
                            spring=in_spring(d),
                        ),
                    )
    return built


def _shares(ctx: Context, rows: pd.DataFrame, day: date) -> pd.DataFrame:
    out = outstanding_on(ctx.auctions, rows["cusip"], day)
    par = rows["cusip"].map(out).astype(float)
    return rows.assign(
        outstanding_usd=par, share=(rows["accepted_usd"] / par).where(par.gt(0)).fillna(0.0)
    )


def _pair_events(
    built: Built,
    key: str,
    heavy: pd.DataFrame,
    zero: pd.DataFrame,
    *,
    op_id: str,
    d: date,
    entry: date,
    due: date,
) -> int:
    """QEPOST-1 H1/S2: pair each h with the nearest-maturity z within one year (R9)."""
    pairs = 0
    for h in heavy.itertuples(index=False):
        z = nearest_by_maturity(zero, h.maturity, max_days=PAIR_MAX_DAYS)
        if z is None:
            built[1].setdefault(f"{key}:pairs", Counter())["h without a z within one year"] += 1
            continue
        pairs += 1
        _record(
            built,
            key,
            Event(
                key=key,
                unit=op_id,
                cluster=d,
                main=str(h.cusip),
                side=1,
                entry=entry,
                due=due,
                hedge=(z,),
                spring=in_spring(d),
                signal=float(h.share),
            ),
        )
    return pairs


def _twin_events(
    built: Built, twins: pd.DataFrame, *, op_id: str, d: date, entry: date, due: date
) -> int:
    """QEPOST-1 S1: per maturity, long the highest share and short the lowest (R9)."""
    found = 0
    for _, grp in twins.groupby("maturity", sort=True):
        if len(grp) < 2:
            continue
        top = grp.sort_values(["share", "cusip"], ascending=[False, True]).iloc[0]
        low = grp.sort_values(["share", "cusip"]).iloc[0]
        gap = float(top["share"]) - float(low["share"])
        if gap < HEAVY_SHARE or top["cusip"] == low["cusip"]:
            continue
        found += 1
        _record(
            built,
            "QEPOST-1/S1",
            Event(
                key="QEPOST-1/S1",
                unit=op_id,
                cluster=d,
                main=str(top["cusip"]),
                side=1,
                entry=entry,
                due=due,
                hedge=(str(low["cusip"]),),
                spring=in_spring(d),
                signal=gap,
            ),
        )
    return found


def qepost_events(ctx: Context) -> Built:
    """QEPOST-1 H1, S1 and S2 events of one window (R9)."""
    built: Built = ({}, {})
    s = ctx.sessions
    ops = ctx.operations.loc[ctx.operations["accepted_usd"].ge(MIN_PAR_USD)]
    master = ctx.master.set_index("cusip")["maturity"]
    by_op = dict(iter(ctx.results.groupby("op_id", sort=False)))
    keys = ("QEPOST-1/H1", "QEPOST-1/S1", "QEPOST-1/S2")
    for op in ops.itertuples(index=False):
        d: date = op.day
        if not s[0] <= d <= s[-1]:
            continue
        start = d if op.close_min <= LATE_CLOSE_MIN else _next_session(ctx, d)
        entry = entry_session(s, ctx.full, start)
        rows = by_op.get(op.op_id)
        if entry is None or rows is None:
            for key in keys:
                _record(built, key, "no entry session or no results")
            continue
        included = rows.loc[rows["included"].astype(bool) & rows["cusip"].isin(master.index)]
        included = _shares(ctx, included, d).assign(
            maturity=lambda f: f["cusip"].map(master).to_numpy()
        )
        heavy, zero = heavy_and_zero(included)
        excl = common_exclusions(ctx, entry)
        ok = set(_pool(ctx, entry, excl)["cusip"])
        heavy = heavy.loc[heavy["cusip"].isin(ok)]
        zero = zero.loc[zero["cusip"].isin(ok)]
        for key, hold in (("QEPOST-1/H1", 5), ("QEPOST-1/S2", 20)):
            due = offset(s, d, hold)
            if due is None:
                _record(built, key, "exit after window")
                continue
            if entry >= due:
                _record(built, key, "zero gap")
                continue
            pairs = _pair_events(built, key, heavy, zero, op_id=op.op_id, d=d, entry=entry, due=due)
            if pairs == 0:
                _record(built, key, "no heavy-zero pair")
        due = offset(s, d, 5)
        if due is None or entry >= due:
            _record(built, "QEPOST-1/S1", "exit after window or zero gap")
            continue
        twins = included.loc[included["cusip"].isin(ok)]
        found = _twin_events(built, twins, op_id=op.op_id, d=d, entry=entry, due=due)
        if found == 0:
            _record(built, "QEPOST-1/S1", "no same-maturity pair with a 0.5 pp gap")
    return built


def bracket(
    ctx: Context, day: date, main: str, maturity: date, exclude: Collection[str]
) -> tuple[tuple[str, ...], str] | None:
    """Bracket legs on ``day`` and the single-leg fallback name (R11), else None."""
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


def stripnet_events(ctx: Context, ns: pd.DataFrame) -> Built:
    """STRIPNET-1 H1, S1 and S2 events of one window (R10, R11)."""
    built: Built = ({}, {})
    s = ctx.sessions
    master = ctx.master.set_index("cusip")["maturity"]
    style = "cash_bracket" if ctx.mode == "duration" else "cash_bracket_strict"
    h1_key = "STRIPNET-1/H1D" if ctx.mode == "duration" else "STRIPNET-1/H1"
    for month, block in ns.groupby("month", sort=True):
        nxt, after = month + 1, month + 2
        sixth = nth_session_of_month(s, nxt.year, nxt.month, MSPD_SESSION)
        if sixth is None:
            continue
        entry = entry_session(s, ctx.full, sixth)
        due = nth_session_of_month(s, after.year, after.month, MSPD_SESSION)
        if entry is None or due is None or entry >= due:
            for key in (h1_key, "STRIPNET-1/S1", "STRIPNET-1/S2"):
                _record(built, key, "exit after window")
            continue
        excl = common_exclusions(ctx, entry, auctions=False)
        rows = block.loc[block["cusip"].isin(master.index) & ~block["cusip"].isin(excl)]
        rows = rows.assign(maturity=rows["cusip"].map(master).to_numpy())
        years = curve.remaining_years(np.asarray(list(rows["maturity"])), np.asarray([entry]))
        rows = rows.loc[years >= STRIP_MIN_YEARS]
        quoted = np.asarray([(entry, c) in ctx.quoted for c in rows["cusip"]], dtype=bool)
        unit = str(month)
        variants = (
            [(h1_key, "ns")]
            if ctx.mode == "duration"
            else [(h1_key, "ns"), ("STRIPNET-1/S2", "ns3")]
        )
        for key, column in variants:
            signals = rows.loc[rows[column].abs().ge(NS_MIN)]
            names = set(signals["cusip"])
            for row in signals.loc[quoted[rows.index.get_indexer(signals.index)]].itertuples(
                index=False
            ):
                main = str(row.cusip)
                got = bracket(ctx, entry, main, row.maturity, (names | excl) - {main})
                if got is None:
                    _record(built, key, "no eligible bracket leg")
                    continue
                legs, nearest = got
                _record(
                    built,
                    key,
                    Event(
                        key=key,
                        unit=unit,
                        cluster=entry,
                        main=main,
                        side=1 if getattr(row, column) > 0 else -1,
                        entry=entry,
                        due=due,
                        hedge=legs,
                        style=style if len(legs) == 2 else "cash_single",
                        nearest=nearest,
                        curve_end=len(legs) == 1,
                        tag="long" if getattr(row, column) > 0 else "short",
                        signal=float(getattr(row, column)),
                    ),
                )
            missing = int((~quoted[rows.index.get_indexer(signals.index)]).sum())
            if missing:
                built[1].setdefault(key, Counter())["traded CUSIP has no 13:00 survey quote"] += (
                    missing
                )
        if ctx.mode == "duration":
            continue
        twins = rows.loc[quoted & rows["ns"].notna().to_numpy()]
        for _, grp in twins.groupby("maturity", sort=True):
            if len(grp) < 2:
                continue
            top = grp.sort_values(["ns", "cusip"], ascending=[False, True]).iloc[0]
            low = grp.sort_values(["ns", "cusip"]).iloc[0]
            if float(top["ns"]) - float(low["ns"]) < NS_MIN:
                continue
            _record(
                built,
                "STRIPNET-1/S1",
                Event(
                    key="STRIPNET-1/S1",
                    unit=unit,
                    cluster=entry,
                    main=str(top["cusip"]),
                    side=1,
                    entry=entry,
                    due=due,
                    hedge=(str(low["cusip"]),),
                    signal=float(top["ns"]) - float(low["ns"]),
                ),
            )
    return built


def months_for(ctx: Context, ns: pd.DataFrame) -> pd.DataFrame:
    """NS rows whose month m has its m+1 entry inside the window (R2, R10)."""
    lo = pd.Period(ctx.sessions[0], "M") - 1
    hi = pd.Period(ctx.sessions[-1], "M") - 1
    return ns.loc[ns["month"].between(lo, hi)]


def all_events(ctx: Context, ns: pd.DataFrame) -> Built:
    """Events of every registered variant in one window."""
    out: dict[str, list[Event]] = {}
    drops: dict[str, Counter[str]] = {}
    sources = [qeedge_events(ctx), qeedge_events(ctx, placebo=True), qepost_events(ctx)]
    sources.append(stripnet_events(ctx, months_for(ctx, ns)))
    sources.append(stripnet_events(replace(ctx, mode="duration"), months_for(ctx, ns)))
    for got, dropped in sources:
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
        root=ev.key,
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


def unit_weights(filled: Sequence[Event]) -> FloatArray:
    """Weight 1/n of each filled trade inside its unit (R12)."""
    counts = Counter(e.unit for e in filled)
    return np.asarray([1.0 / counts[e.unit] for e in filled], dtype=float)


# ------------------------------------------------------------------------------ statistics


def unit_stats(values: Sequence[float], clusters: Sequence[object]) -> dict[str, float]:
    """Mean per unit with a CR1 cluster t, and the date-mean t (R12)."""
    frame = pd.DataFrame({"v": np.asarray(values, dtype=float), "g": list(clusters)})
    n = len(frame)
    by = frame.groupby("g", sort=True)["v"].mean()
    g = len(by)
    out = {
        "units": float(n),
        "clusters": float(g),
        "mean": float(frame["v"].mean()) if n else math.nan,
        "se_cr1": math.nan,
        "t_cr1": math.nan,
        "mean_of_cluster_means": float(by.mean()) if g else math.nan,
        "t_cluster_means": math.nan,
    }
    if g > 1:
        resid = frame["v"] - out["mean"]
        sums = resid.groupby(frame["g"]).sum().to_numpy(dtype=float)
        se = math.sqrt(g / (g - 1) * float(sums @ sums)) / n
        out["se_cr1"] = se
        out["t_cr1"] = out["mean"] / se if se > 0 else math.nan
        sd = float(by.std(ddof=1))
        out["t_cluster_means"] = float(by.mean()) / (sd / math.sqrt(g)) if sd > 0 else math.nan
    return out


def ledger(market: pnl.Market, sim: cards.Simulation, weights: Sequence[float]) -> pd.DataFrame:
    """Weighted daily ledger of every open trade on every window session (flat days zero)."""
    cols = ["gross_bp", "cost_bp", "net_bp"]
    if not sim.fills:
        return pd.DataFrame(0.0, index=pd.Index(market.sessions), columns=cols)
    flows = pd.concat([f.daily[cols] * w for f, w in zip(sim.fills, weights, strict=True)])
    return flows.groupby(level=0).sum().reindex(market.sessions, fill_value=0.0)


def daily_stats(net: pd.Series) -> dict[str, float]:
    """Floored, iid, NW10 and NW21 t of a daily ledger, and the mean without the five best days."""
    floor = cards.se_floor(net)
    best5 = net.sort_values(ascending=False).index[:5]

    def t(se: float) -> float:
        return floor.mean_bp / se if se > 0 else math.nan

    return {
        "sessions": float(len(net)),
        "net_mean_bp": floor.mean_bp,
        "t_floor": floor.t,
        "t_iid": t(floor.iid_se_bp),
        "t_nw10": t(floor.nw10_se_bp),
        "t_nw21": t(floor.nw21_se_bp),
        "net_mean_ex_best5_days_bp": float(net.drop(best5).sum()) / len(net),
        "usd_per_year_3k": floor.mean_bp * pnl.DV01_USD * 252,
    }


def _dy(market: pnl.Market, name: str, a: date, b: date) -> float:
    frame = market.cash_marks[name]
    if a not in frame.index or b not in frame.index:
        return math.nan
    return 100 * (float(frame.loc[b, "yield_pct"]) - float(frame.loc[a, "yield_pct"]))


def spread_change(market: pnl.Market, trade: pnl.Trade, target: date) -> float:
    """-side x (dy_main - sum share x dy_leg) in bp from the entry EOD to ``target`` EOD."""
    a = trade.entry.entry_day
    hedge = sum(leg.share * _dy(market, leg.name, a, target) for leg in trade.cash_legs)
    return -trade.entry.side * (_dy(market, trade.entry.cusip, a, target) - hedge)


def correlation(card: pd.Series, ref: pd.Series) -> dict[str, float]:
    """Full-sample and joint-active-day daily correlations (R15)."""
    a = card.reindex(ref.index).fillna(0.0)
    out = {"full": float(np.corrcoef(a, ref)[0, 1]) if a.std() > 0 and ref.std() > 0 else math.nan}
    joint = a.ne(0) & ref.ne(0)
    out["joint_days"] = float(joint.sum())
    out["joint"] = float(np.corrcoef(a[joint], ref[joint])[0, 1]) if joint.sum() >= 20 else math.nan
    return out


def eom_proxy(ctx: Context) -> tuple[pd.Series, int]:
    """EOM-1 cash proxy daily net ledger (R16) and its trade count."""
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
    """One variant in one window: GC, fee-charged and per-trade delayed simulations."""

    spec: Spec
    plan: cards.Plan
    filled: tuple[Event, ...]
    gc: cards.Simulation
    fee: cards.Simulation
    delayed_net: tuple[float, ...]  # fee-charged, NaN where the delayed trade does not price


def run_variant(ctx: Context, spec: Spec, evs: Sequence[Event]) -> Run:
    """Plan and simulate one variant in one window."""
    priced, filled = plan(ctx.market, evs)
    carry = pnl.Carry(soma=ctx.fees)
    delayed: list[float] = []
    for order in priced.orders:
        shifted = cards.delayed_plan(ctx.market, cards.Plan(orders=(order,), skipped={}))
        if not shifted.orders:
            delayed.append(math.nan)
            continue
        sim = cards.simulate(ctx.market, shifted, carry)
        delayed.append(float(sim.trades["net_bp"].iloc[0]))
    return Run(
        spec=spec,
        plan=priced,
        filled=tuple(filled),
        gc=cards.simulate(ctx.market, priced),
        fee=cards.simulate(ctx.market, priced, carry),
        delayed_net=tuple(delayed),
    )


def _per_unit(values: FloatArray, filled: Sequence[Event]) -> tuple[list[float], list[date]]:
    """Sum of weighted trade values per unit, in first-appearance order, and unit clusters."""
    sums: dict[str, float] = {}
    clusters: dict[str, date] = {}
    for v, e in zip(values, filled, strict=True):
        sums[e.unit] = sums.get(e.unit, 0.0) + float(v)
        clusters.setdefault(e.unit, e.cluster)
    return list(sums.values()), [clusters[u] for u in sums]


def _subset(values: FloatArray, filled: Sequence[Event], keep: Sequence[bool]) -> dict[str, float]:
    chosen = [i for i, k in enumerate(keep) if k]
    if not chosen:
        return {"units": 0.0}
    vals, cl = _per_unit(values[chosen], [filled[i] for i in chosen])
    st = unit_stats(vals, cl)
    return {
        "units": st["units"],
        "clusters": st["clusters"],
        "net_bp": st["mean"],
        "t_cr1": st["t_cr1"],
    }


def summarise(ctx: Context, run: Run, eom: pd.Series) -> dict[str, Any]:
    """Every reported statistic of one variant in one window."""
    n = len(run.filled)
    if n == 0:
        return {"trades": 0, "skipped": run.plan.skipped}
    filled = run.filled
    w = unit_weights(filled)
    gc, fee = run.gc.trades.reset_index(drop=True), run.fee.trades.reset_index(drop=True)
    gross = w * gc["gross_bp"].to_numpy(dtype=float)
    cost = w * gc["cost_bp"].to_numpy(dtype=float)
    net_gc = w * gc["net_bp"].to_numpy(dtype=float)
    net = w * fee["net_bp"].to_numpy(dtype=float)
    stats = {}
    for name, values in (
        ("gross", gross),
        ("net_gc", net_gc),
        ("net", net),
        ("net_cost2x", net - cost),
    ):
        vals, cl = _per_unit(values, filled)
        stats[name] = unit_stats(vals, cl)
    daily = ledger(ctx.market, run.fee, list(w))
    idx = pd.DatetimeIndex(daily.index)
    total = float(daily["net_bp"].sum())
    unit_vals, unit_cl = _per_unit(net, filled)
    frame = pd.DataFrame({"v": unit_vals, "g": unit_cl, "y": [c.year for c in unit_cl]})
    years: dict[str, Any] = {}
    for year, block in frame.groupby("y", sort=True):
        st = unit_stats(list(block["v"]), list(block["g"]))
        years[str(year)] = {
            "units": st["units"],
            "net_bp_per_event": st["mean"],
            "t_cr1": st["t_cr1"],
            "daily_net_share_of_total": float(daily.loc[idx.year == int(year), "net_bp"].sum())
            / total
            if total > 0
            else math.nan,
        }
    by_cluster = frame.groupby("g")["v"].sum().sort_values(ascending=False)
    dw = np.asarray(run.delayed_net, dtype=float)
    ok = np.isfinite(dw)
    delay = _subset(w * np.where(ok, dw, 0.0), filled, list(ok))
    soma = w * fee["soma_bp"].to_numpy(dtype=float)
    charged = np.asarray([f.charged_shorts > 0 for f in run.fee.fills], dtype=bool)
    tags = sorted({e.tag for e in filled if e.tag})
    spring = [e.spring for e in filled]
    return {
        "trades": n,
        "units": int(stats["net"]["units"]),
        "clusters": int(stats["net"]["clusters"]),
        "skipped": run.plan.skipped,
        "forced_exits": int(gc["forced"].sum()),
        "first_date": str(min(e.cluster for e in filled)),
        "last_date": str(max(e.cluster for e in filled)),
        **stats,
        "round_trip_bp_per_trade": float(gc["cost_bp"].mean()),
        "gross_over_round_trip": float(gc["gross_bp"].mean() / gc["cost_bp"].mean())
        if gc["cost_bp"].mean() > 0
        else math.nan,
        "gross_bp_per_trade": float(gc["gross_bp"].mean()),
        "hit_rate_units": float(np.mean(np.asarray(unit_vals) > 0)),
        "daily": daily_stats(daily["net_bp"]),
        "daily_gc": daily_stats(ledger(ctx.market, run.gc, list(w))["net_bp"]),
        "by_year": years,
        "by_tag": {t: _subset(net, filled, [e.tag == t for e in filled]) for t in tags},
        "spring_2020": _subset(net, filled, spring),
        "ex_spring_2020": _subset(net, filled, [not x for x in spring]),
        "top5_dates_share": float(by_cluster.iloc[:5].sum()) / float(by_cluster.sum())
        if by_cluster.sum() > 0
        else math.nan,
        "delay": delay,
        "delay_trades_priced": int(ok.sum()),
        "soma_charged_share": float(charged.mean()),
        "soma_fee_bp_per_unit": float(np.mean(_per_unit(soma, filled)[0])),
        "eom1_corr": correlation(daily["net_bp"], eom),
        "fallbacks": dict(Counter(gc["fallback"].astype(str))),
        "curve_end_trades": int(sum(e.curve_end for e in filled)),
    }


# ------------------------------------------------------------------------------ diagnostics


def path_diag(ctx: Context, run: Run, ks: Sequence[int]) -> dict[str, Any]:
    """Mean pure yield-spread change per unit from entry to d+k (R17)."""
    out: dict[str, Any] = {}
    w = unit_weights(run.filled)
    for k in ks:
        vals, evs = [], []
        for fill, ev, wi in zip(run.gc.fills, run.filled, w, strict=True):
            target = offset(ctx.sessions, ev.cluster, k) if k else ev.cluster
            if target is None or target <= ev.entry:
                continue
            v = spread_change(ctx.market, fill.trade, target)
            if math.isfinite(v):
                vals.append(wi * v)
                evs.append(ev)
        if not vals:
            continue
        units, cl = _per_unit(np.asarray(vals, dtype=float), evs)
        st = unit_stats(units, cl)
        out[f"d+{k}"] = {"units": st["units"], "bp": st["mean"], "t_cr1": st["t_cr1"]}
    return out


def inclusion_diag(ctx: Context, run: Run) -> dict[str, float]:
    """Share of QEEDGE-1 inside legs listed I on d and bought on d (results, after the fact)."""
    res = ctx.results
    listed = bought = 0
    for ev in run.filled:
        rows = res.loc[(res["day"] == ev.cluster) & res["cusip"].eq(ev.main)]
        listed += int(rows["included"].any())
        bought += int(rows["accepted_usd"].gt(0).any())
    n = max(len(run.filled), 1)
    return {"inside_listed_I_share": listed / n, "inside_bought_share": bought / n}


def coverage_check(ctx: Context) -> dict[str, float]:
    """Share of outstanding nominal CUSIPs in an event range that the results list (R5)."""
    ops = ctx.operations.loc[
        ctx.operations["accepted_usd"].ge(MIN_PAR_USD)
        & np.asarray(
            [ctx.sessions[0] <= d <= ctx.sessions[-1] for d in ctx.operations["day"]], dtype=bool
        )
    ]
    if ops.empty:
        return {"operations": 0.0}
    master = ctx.master
    by_op = dict(iter(ctx.results.groupby("op_id", sort=False)))
    shares = []
    for op in ops.itertuples(index=False):
        live = master.loc[
            [
                (i < op.day) and (op.lo <= m <= op.hi)
                for i, m in zip(master["issue_date"], master["maturity"], strict=True)
            ]
        ]
        listed = set(by_op.get(op.op_id, pd.DataFrame(columns=["cusip"]))["cusip"])
        if len(live):
            shares.append(float(live["cusip"].isin(listed).mean()))
    arr = np.asarray(shares, dtype=float)
    return {
        "operations": float(len(arr)),
        "median_share_listed": float(np.median(arr)),
        "min_share_listed": float(arr.min()),
        "share_of_operations_listing_all": float(np.mean(arr >= 0.999)),
    }


def outstanding_check(ctx: Context, run: Run) -> dict[str, float]:
    """Median auction-based / MSPD outstanding for QEPOST-1 long legs (R9 cross-check)."""
    strips = ctx.strips.set_index(["month", "cusip"])["outstanding_usd"]
    ratios = []
    for ev in run.filled:
        month = pd.Period(ev.cluster, "M") - 1
        ref = strips.get((month, ev.main))
        par = outstanding_on(ctx.auctions, [ev.main], ev.cluster).get(ev.main)
        if ref is not None and par is not None and ref > 0:
            ratios.append(float(par) / float(ref))
    if not ratios:
        return {"pairs": 0.0}
    return {"pairs": float(len(ratios)), "median_ratio": float(np.median(ratios))}


def cres_control(ctx: Context, run: Run) -> dict[str, float]:
    """OLS of pair net on the entry residual spread r_h - r_z, CR1 by date (R17)."""
    fits: dict[date, dict[str, float]] = {}
    xs, ys, gs = [], [], []
    fee = run.fee.trades.reset_index(drop=True)
    for i, ev in enumerate(run.filled):
        day = ev.entry
        if day not in fits:
            rows = ctx.survey.get(day)
            if rows is None:
                fits[day] = {}
            else:
                cross = rows.loc[[(day, c) not in ctx.excluded for c in rows["cusip"]]]
                try:
                    _, resid = curve.fit_nss(
                        cross.assign(maturity=pd.to_datetime(cross["maturity"]))
                    )
                    fits[day] = dict(zip(cross["cusip"], resid, strict=True))
                except ValueError:
                    fits[day] = {}
        res = fits[day]
        if ev.main in res and ev.hedge[0] in res:
            xs.append(res[ev.main] - res[ev.hedge[0]])
            ys.append(float(fee.loc[i, "net_bp"]))
            gs.append(ev.cluster)
    if len(xs) < 10:
        return {"pairs": float(len(xs))}
    x = np.column_stack([np.ones(len(xs)), np.asarray(xs, dtype=float)])
    y = np.asarray(ys, dtype=float)
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    e = y - x @ beta
    groups = pd.Series(range(len(gs))).groupby(pd.Index(gs)).indices
    meat = np.zeros((2, 2))
    for pos in groups.values():
        u = x[pos].T @ e[pos]
        meat += np.outer(u, u)
    g = len(groups)
    bread = np.linalg.inv(x.T @ x)
    cov = g / (g - 1) * bread @ meat @ bread
    se = np.sqrt(np.diag(cov))
    return {
        "pairs": float(len(xs)),
        "mean_residual_spread_bp": float(np.mean(xs)),
        "intercept_bp": float(beta[0]),
        "intercept_t": float(beta[0] / se[0]),
        "slope_bp_per_bp": float(beta[1]),
        "slope_t": float(beta[1] / se[1]),
    }


def ns_persistence(ns: pd.DataFrame) -> dict[str, float]:
    """Monthly autocorrelation of NS and sign persistence of |NS| >= 0.5% (R17; no prices)."""
    rows = ns.sort_values(["cusip", "month"])
    lag = rows.groupby("cusip")["ns"].shift()
    gap = rows.groupby("cusip")["month"].shift()
    ok = rows["ns"].notna() & lag.notna() & (rows["month"] == gap + 1)
    a, b = rows.loc[ok, "ns"].to_numpy(dtype=float), lag[ok].to_numpy(dtype=float)
    big = np.abs(b) >= NS_MIN
    return {
        "pairs": float(ok.sum()),
        "autocorr": float(np.corrcoef(a, b)[0, 1]) if len(a) > 2 else math.nan,
        "signal_months_prev": float(big.sum()),
        "same_sign_share_given_prev_signal": float(np.mean(np.sign(a[big]) == np.sign(b[big])))
        if big.any()
        else math.nan,
        "still_signal_share_given_prev_signal": float(
            np.mean((np.abs(a[big]) >= NS_MIN) & (np.sign(a[big]) == np.sign(b[big])))
        )
        if big.any()
        else math.nan,
    }


# ------------------------------------------------------------------------------ verdicts


def t_bind(s: Mapping[str, Any]) -> float:
    """The smaller of the cluster t and the floored daily t (R12)."""
    return min(float(s["net"]["t_cr1"]), float(s["daily"]["t_floor"]))


def l0_gates(dev: Mapping[str, Any], val: Mapping[str, Any]) -> dict[str, bool]:
    """R14 gates on development."""
    if not dev.get("trades"):
        return {"trades_at_least_100": False}
    mean = float(dev["net"]["mean"])
    years = [
        dev["by_year"].get(str(y), {}).get("net_bp_per_event", math.nan) for y in (2018, 2019, 2020)
    ]
    shares = [v["daily_net_share_of_total"] for v in dev["by_year"].values()]
    g_val = float(val.get("clusters", 0) or 0)
    se = float(dev["net"]["se_cr1"])
    mde = 2 * se * math.sqrt(float(dev["net"]["clusters"]) / g_val) if g_val > 0 else math.inf
    tb = t_bind(dev)
    return {
        "t_at_least_2": bool(mean > 0 and tb >= 2.0),
        "power_t_at_least_2_45": bool(mean > 0 and tb >= 2.45),
        "sign_and_year_share": bool(
            sum(v > 0 for v in years if math.isfinite(v)) >= 2
            and all(math.isfinite(x) and x <= 0.60 for x in shares)
        ),
        "gross_3x_round_trip": bool(dev["gross_over_round_trip"] >= 3.0),
        "delay_net_positive": bool(dev["delay"].get("net_bp", -1.0) > 0),
        "validation_mde": bool(mde <= mean),
        "trades_at_least_100": bool(dev["trades"] >= MIN_TRADES),
    }


def admission(res: Mapping[str, Mapping[str, Any]], card: str) -> dict[str, bool]:
    """R15 book admission and the batch-31 recent check (QE cards exempt by batch 35)."""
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

    out = {
        "net_dev_positive": bool(dev["net"]["mean"] > 0),
        "net_val_positive": bool(val["net"]["mean"] > 0),
        "dev_t_at_least_1": bool(t_bind(dev) >= 1.0),
        "ex_best5_days_positive_dev": bool(dev["daily"]["net_mean_ex_best5_days_bp"] > 0),
        "ex_best5_days_positive_val": bool(val["daily"]["net_mean_ex_best5_days_bp"] > 0),
        "year_share_dev_le_40pct": year_cap(dev, 0.40),
        "year_share_val_le_60pct": year_cap(val, 0.60),
        "eom1_corr_below_0_3_dev": eom_ok(dev),
        "eom1_corr_below_0_3_val": eom_ok(val),
    }
    if card not in QE_CARDS:
        out["recent_net_positive"] = bool(rec.get("trades") and rec["net"]["mean"] > 0)
    return out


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


type Item = tuple[str, float, str, int]
NOTE: Final = "L0 batch 35 screen A (Claude); rulings in L0/claude/b35a/REPORT.md"


def _row(cid: str, sample: str, code: str, item: Item, note: str = NOTE) -> Row:
    metric, value, unit, n = item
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
    if not s.get("trades"):
        return [_row(cid, sample, code, ("trades", 0.0, "count", 0))]
    units, trades = int(s["units"]), int(s["trades"])
    clusters, days = int(s["clusters"]), int(s["daily"]["sessions"])
    items: list[Item] = [
        ("trades", trades, "count", trades),
        ("events", units, "count", units),
        ("dates", clusters, "count", clusters),
        ("gross_bp_per_event", s["gross"]["mean"], "bp", units),
        ("net_bp_per_event", s["net"]["mean"], "bp", units),
        ("net_t_cluster", s["net"]["t_cr1"], "t", clusters),
        ("net_gc_bp_per_event", s["net_gc"]["mean"], "bp", units),
        ("net_daily_t_floor", s["daily"]["t_floor"], "t", days),
        ("net_daily_t_nw10", s["daily"]["t_nw10"], "t", days),
        ("net_daily_bp", s["daily"]["net_mean_bp"], "bp", days),
        ("round_trip_bp_per_trade", s["round_trip_bp_per_trade"], "bp", trades),
        ("gross_over_round_trip", s["gross_over_round_trip"], "ratio", trades),
        ("net_cost2x_bp_per_event", s["net_cost2x"]["mean"], "bp", units),
        ("top5_dates_share", s["top5_dates_share"], "ratio", clusters),
        ("net_ex_best5_days_daily_bp", s["daily"]["net_mean_ex_best5_days_bp"], "bp", days),
        (
            "delay_net_bp_per_event",
            s["delay"].get("net_bp", math.nan),
            "bp",
            int(s["delay_trades_priced"]),
        ),
        ("eom1_cash_proxy_corr", s["eom1_corr"]["full"], "corr", days),
        ("soma_fee_bp_per_event", s["soma_fee_bp_per_unit"], "bp", units),
    ]
    items.extend(
        (f"net_bp_per_event_{year}", block["net_bp_per_event"], "bp", int(block["units"]))
        for year, block in s["by_year"].items()
    )
    return [_row(cid, sample, code, item) for item in items if math.isfinite(float(item[1]))]


def gate_sample(name: str) -> str:
    """Sample label of a gate row."""
    if name.startswith("recent"):
        return "recent"
    return "validation" if "_val" in name else "development"


def event_counts(built: Built) -> dict[str, Any]:
    """Events, units, dates and drop reasons per variant (no returns)."""
    evs, drops = built
    keys = sorted({*evs, *(k for k in drops if ":" not in k)})
    return {
        key: {
            "trades": len(evs.get(key, [])),
            "units": len({e.unit for e in evs.get(key, [])}),
            "dates": len({e.cluster for e in evs.get(key, [])}),
            "first": str(min((e.cluster for e in evs.get(key, [])), default="")),
            "last": str(max((e.cluster for e in evs.get(key, [])), default="")),
            "by_tag": dict(Counter(e.tag for e in evs.get(key, []) if e.tag)),
            "spring_2020_trades": sum(e.spring for e in evs.get(key, [])),
            "curve_end_single_hedge": sum(e.curve_end for e in evs.get(key, [])),
            "dropped": dict(drops.get(key, Counter())),
            "dropped_pairs": dict(drops.get(f"{key}:pairs", Counter())),
        }
        for key in keys
    }


def run_all(
    ctxs: Mapping[str, Context],
    built: Mapping[str, Built],
    eom: Mapping[str, pd.Series],
    code: str,
) -> tuple[dict[str, Any], list[Row]]:
    """Every variant on the three windows, with gates and diagnostics."""
    results: dict[str, Any] = {}
    trials: list[Row] = []
    daily_by: dict[str, dict[str, pd.Series]] = {}
    for spec in SPECS:
        per: dict[str, Any] = {}
        for sample, ctx in ctxs.items():
            cctx = replace(ctx, mode=spec.mode)
            run = run_variant(cctx, spec, built[sample][0].get(spec.key, []))
            per[sample] = summarise(cctx, run, eom[sample])
            daily_by.setdefault(spec.key, {})[sample] = ledger(
                ctx.market, run.fee, list(unit_weights(run.filled))
            )["net_bp"]
            if run.filled and spec.key in ("QEEDGE-1/H1", "QEEDGE-1/P0"):
                per[sample]["path"] = path_diag(ctx, run, PATH_EDGE)
                per[sample]["inclusion"] = inclusion_diag(ctx, run)
            if run.filled and spec.key in ("QEPOST-1/H1", "QEPOST-1/S1"):
                per[sample]["path"] = path_diag(ctx, run, PATH_POST)
            if run.filled and spec.key == "QEPOST-1/H1":
                per[sample]["cres_control"] = cres_control(ctx, run)
                per[sample]["outstanding_check"] = outstanding_check(ctx, run)
            trials.extend(trial_rows(spec.candidate_id, sample, per[sample], code))
        dev = per["development"]
        entry: dict[str, Any] = {"candidate_id": spec.candidate_id, "decided": spec.decided, **per}
        if spec.decided:
            gates = l0_gates(dev, per["validation"])
            admit = admission(per, spec.card)
            entry |= {
                "l0_gates": gates,
                "passes_l0": all(gates.values()),
                "book_admission": admit,
                "book_candidate": all(admit.values()),
                "p_one_sided_dev": NormalDist().cdf(-t_bind(dev)) if dev.get("trades") else 1.0,
            }
            n_dev = int(dev.get("trades", 0))
            for name, ok in {**gates, **admit}.items():
                kind = "L0 gate" if name in gates else "book admission check"
                trials.append(
                    _row(
                        spec.candidate_id,
                        gate_sample(name),
                        code,
                        (f"gate_{name}", float(ok), "pass", n_dev),
                        f"{kind}; {NOTE}",
                    )
                )
        results[spec.key] = entry
    results["holm_secondaries_dev"] = {
        card: cards.holm_secondaries(
            {
                v: results[f"{card}/{v}"]["p_one_sided_dev"]
                for v in ("S1", "S2")
                if f"{card}/{v}" in results
            }
        )
        for card in ("QEEDGE-1", "QEPOST-1", "STRIPNET-1")
    }
    results["family_corr_qeedge_qepost_h1"] = {
        s: correlation(daily_by["QEEDGE-1/H1"][s], daily_by["QEPOST-1/H1"][s]) for s in ctxs
    }
    return results, trials


def main() -> None:
    """Run every variant on the three windows; write results and trials."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    master = pd.read_parquet(cash.SECURITIES_DIR / "securities.parquet")
    models = desk_cost.load()
    ctxs = {sample: load(sample, master, models) for sample in SAMPLES}
    nominal = set(ctxs["development"].master["cusip"])
    ns = {s: net_stripping(c.strips, nominal) for s, c in ctxs.items()}
    built = {s: all_events(ctx, ns[s]) for s, ctx in ctxs.items()}
    pre: dict[str, Any] = {
        "batch": "L0 batch 35: QEEDGE-1, QEPOST-1, STRIPNET-1 (screen A)",
        "run_id": RUN_ID,
        "rulings": list(RULINGS),
        "windows": {s: [str(d) for d in windows.resolve_range(s)] for s in SAMPLES},
        "last_date_read": {s: c.last_read for s, c in ctxs.items()},
        "events": {s: event_counts(built[s]) for s in SAMPLES},
        "inclusion_list_coverage": {s: coverage_check(c) for s, c in ctxs.items()},
        "ns_persistence": {s: ns_persistence(months_for(c, ns[s])) for s, c in ctxs.items()},
    }
    write_json(OUT / "results.json", {**pre, "status": "rulings and event counts; no returns yet"})

    results: dict[str, Any] = dict(pre)
    eom: dict[str, pd.Series] = {}
    for sample, ctx in ctxs.items():
        series, n_eom = eom_proxy(ctx)
        eom[sample] = series
        results.setdefault("eom1_cash_proxy", {})[sample] = {"trades": n_eom, **daily_stats(series)}
    variants, trials = run_all(ctxs, built, eom, code)
    results["variants"] = variants
    results["status"] = "complete"
    write_json(OUT / "results.json", results)
    (OUT / "trials.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in trials), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
