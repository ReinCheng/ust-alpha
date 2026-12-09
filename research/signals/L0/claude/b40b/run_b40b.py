# ruff: noqa: PLR0911, PLR0917
"""L0 batch 40 screen B: QEPOST-1R and STRIPNET-1 S1 read once on the 2011-2017 cash pre-sample.

Binding pre-registration: ``research/signals/L0/batch_2026-12-09_b40_presample.md``. This file is
screen B's batch 35 code (``claude/b35b/run_b35b.py``, rulings R1-R22 unchanged) with the two
changes the pre-registration allows: a ``presample`` sample (2011-07-01..2017-12-29) and a
``reverse`` switch for QEPOST-1 (both legs flipped; the SOMA fee then falls on the bought CUSIP,
the new short leg). The data-gap rulings G1-G6 (CTDs, early closes, ...) are written in
``REPORT.md`` and ``results.json`` before any 2011-2017 return is computed. Costs are desk-v1
through ``ustalpha.cashrv.pnl.OrderCosts`` (parameters are never printed or written). Nothing
dated 2025-01-01 or later enters any computation.

Stages, run from the worktree root in this order::

    uv run --locked python research/signals/L0/claude/b40b/run_b40b.py check
    uv run --locked python research/signals/L0/claude/b40b/run_b40b.py gaps
    uv run --locked python research/signals/L0/claude/b40b/run_b40b.py presample

``check`` reads only the development window (already read in batch 35): reversed gross = minus the
original gross, and the CTD proxy's coverage of the basis/v1 CTDs. ``gaps`` loads the pre-sample
and counts events and leg selections without computing any P&L. ``presample`` runs once (it
refuses to run a second time).
"""

import hashlib
import json
import math
import sys
import tempfile
from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, time, timedelta
from functools import cache
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from ustalpha.cashrv import curve, dated, financing, windows
from ustalpha.cashrv.cards import se_floor
from ustalpha.cashrv.pnl import OrderCosts, SizeOutsideFitError, bracket_weights
from ustalpha.config import DATA_DIR
from ustalpha.data import cash
from ustalpha.eval import desk_cost

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r1-20261209"
COST_ID: Final = "desk-v1"
SAMPLES: Final = ("presample",)
CHECK_SAMPLE: Final = "development"
PURCHASE: Final = "Outright Coupon Purchase"
SALE: Final = "Outright Coupon Sale"
TWIST_SALES: Final = (date(2011, 9, 1), date(2012, 12, 31))
QE_YEARS: Final = ("2011", "2012", "2013", "2014")
ALL_YEARS: Final = ("2011", "2012", "2013", "2014", "2015", "2016", "2017")
CTD_PROXY_K: Final = 2  # G1: smallest k with >= 90% development coverage
TN_FIRST_CONTRACT: Final = date(2016, 3, 1)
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
MIN_EVENTS: Final = 100
EOM_TERM_YEARS: Final = 5.0
EOM_LEAD: Final = 3
CTD_LOOKBACK: Final = 4
BIG_OP_USD: Final = 100e6
EDGE_MIN_YEARS: Final = 1.1
EDGE_DAYS: Final = 183
LATE_CLOSE: Final = time(14, 30)
HEAVY_SHARE: Final = 0.005
PAIR_DAYS: Final = 365
STRIP_THRESHOLD: Final = 0.005
STRIP_MIN_YEARS: Final = 5.0
STRIP_SESSION: Final = 6
LAST_MSPD_MONTH: Final = date(2024, 11, 30)
SPRING: Final = (date(2020, 3, 12), date(2020, 4, 30))
DAYS_PER_YEAR: Final = 365.25
OPS_DIR: Final = DATA_DIR / "ops"
SUPPLY_DIR: Final = DATA_DIR / "supply"
type FloatArray = NDArray[np.float64]
type Json = dict[str, object]

RULINGS: Final = (
    "R1 Data and seal. FedInvest prices per window through windows.read_cash_prices (year "
    "partitions and dates filtered before loading); SOFR (EFFR before 2018-04-02) through "
    "financing.read_rates, which carries the same SOFR as data/macro/sofr.csv with release times;"
    " SOMA lending details through financing.read_seclending; front and next CTDs through "
    "cashrv.dated.read_survey_basis (basis/v1, per window). auctions.parquet is filtered to "
    "auction_date < 2025-01-01 and the master to first_auction_date < 2025-01-01. The operation "
    "files (fed_tsy_ops.csv for date, range, close and size; fed_tsy_ops_details.csv for CUSIP "
    "results) are filtered to operationDate < 2025-01-01 right after reading. mspd_strips.csv is "
    "filtered to record months <= 2024-11 (the 2024-12 statement is published in 2025-01). "
    "soma_tsy_weekly.csv and mspd_market.csv are not needed by these three rules and are not "
    "read. The run asserts that the latest price, rate, lending, basis, operation and MSPD date "
    "used is before 2025-01-01.",
    "R2 Universe and marks. Nominal fixed-coupon non-callable notes and bonds (FedInvest MARKET "
    "BASED NOTE/BOND). Execution at eod_px of the session. A mark is usable when eod_px gives a "
    "finite dirty price, DV01 and modified duration (street yield, T+1 settlement on the bond "
    "calendar), buy_px was released by 13:00 New York that day, and |eod yield - buy yield| <= 10"
    " bp (batch 18b spike rule). Every leg needs a usable mark on its entry session; a CUSIP "
    "without one is not a candidate that day.",
    "R3 Sessions and windows. Offsets count FedInvest survey sessions of the window ('d-1' = the "
    "session before d, 'd+k' = k sessions after d). A trade belongs to the window of its entry "
    "session and must exit inside it ('edge' drop otherwise); an entry on a SIFMA early close is "
    "dropped. Operation day d must be a FedInvest session. Clusters: the operation date d "
    "(QEEDGE-1, QEPOST-1) and the MSPD month m (STRIPNET-1).",
    "R4 Exit. The due session or the next three that are not early closes on which every leg has"
    " a usable mark; else the first of them on which every leg has an eod price (forced, "
    "counted); else dropped ('no_exit'). Daily marking: the trade is marked only on sessions on "
    "which every leg has a usable mark (its final session with an eod price), otherwise it "
    "carries its previous mark.",
    "R5 Operations. A 'Fed coupon operation' is an Outright Coupon Purchase in fed_tsy_ops.csv "
    "with totalParAmtAccepted >= USD 100 million (the file carries no small-value label; OPS-1's"
    " rule). Range = [maturityRangeStart, maturityRangeEnd], inclusive, on maturity dates. For "
    "the outside-set rule of QEEDGE-1, 'any Fed coupon operation' is every Outright Coupon "
    "Purchase of any size. Assumptions applied as written (batch 35): the date and range are "
    "known by the eod of d-1 (2020-03-12..2020-04-30, when schedules were set day by day, is "
    "reported apart); CUSIP results are public at closeTime + 15 minutes. The file gives no "
    "announcement time, so neither assumption can be checked here; nothing found contradicts "
    "them (every coupon operation in 2019-2022 closes by 15:05).",
    "R6 On-the-runs (batch 33 D's rule). New issue = nominal auction, not a reopening, "
    "round(term_years) in {2,3,5,7,10,20,30} (20 from 2020-05-01). Current on-the-runs on day t: "
    "per tenor the latest new issue auctioned on or before t, plus the previous one while the "
    "latest is not yet issued. 'Auctioned within 10 sessions' (both QE cards, and every bracket):"
    " any nominal auction (new or reopening) dated from the 10th session before the entry "
    "session to the entry session, or announced by the entry session and dated up to the "
    "scheduled exit.",
    "R7 CTDs. Front or next CTD on entry session t = any ctd_cusip of the basis/v1 survey "
    "snapshot (all roots, contract_position front and next) on t or the four sessions before t "
    "(covers days with no basis row; conservative at CTD switches).",
    "R8 QEEDGE-1 H1. Each Fed coupon operation on d and each edge e in {lo, hi} with (e - d) >= "
    "1.1 x 365.25 days. Inside: lo <= maturity <= lo + 183 days (lower edge) or hi - 183 days <="
    " maturity <= hi (upper edge). Outside: lo - 183 days <= maturity < lo, or hi < maturity <= "
    "hi + 183 days, and maturity not in the range of any coupon purchase operation dated on the "
    "sessions d-1, d or d+1. Both sets drop current on-the-runs, CUSIPs auctioned within 10 "
    "sessions, front or next CTDs, and CUSIPs whose latest listing in an operation dated before d"
    " was 'E'. Long the inside CUSIP nearest e (|maturity - e|, ties CUSIP order) with a usable "
    "entry mark, short the outside CUSIP nearest e, both at USD 3k DV01. Entry eod of d-1, exit "
    "eod of d. Event = edge (an identical pair on the same d from a second operation is counted "
    "once); daily net = sum of the day's edges (card); cluster = d.",
    "R9 QEEDGE-1 secondaries and reports. S1: exit eod of d+3. S2: the two nearest inside CUSIPs "
    "long at 0.5 unit DV01 each against the two nearest outside short at 0.5 each (fewer than two"
    " on either side: dropped). 'Duration-matched' is read as equal DV01 per side, because both "
    "outside bonds lie on one side of both inside bonds and a four-bond duration match is not "
    "defined; the DV01-weighted duration gap is reported. Reports: path of H1 (entry d-1) to d, "
    "d+1, d+3, d+5 (gross); H1 without 2020-03-12..04-30; 20-year edges (15-25 years after d) and"
    " the rest; lower and upper edges; ex post, the share of inside legs bought on d and of "
    "outside legs listed on d. Placebo P (diagnostic): H1's rule on coupon purchases under USD "
    "100 million (the 2022-2024 small-value operations).",
    "R10 QEPOST-1 H1. Each Fed coupon operation on d; entry eod of d if closeTime <= 14:30, else "
    "eod of d+1; exit eod of d+5. Share = parAmountAccepted / outstanding, outstanding = sum of "
    "total_accepted_usd of the CUSIP's nominal auctions dated before d (includes SOMA add-ons). "
    "H = included ('I') CUSIPs with share >= 0.5% whose rank by share among the operation's "
    "included CUSIPs (descending, ties CUSIP order) is within the top ceil(n_included / 3). Z = "
    "included CUSIPs with par accepted 0. On the entry session both drop on-the-runs, CUSIPs "
    "auctioned within 10 sessions and front or next CTDs. Each h with a usable entry mark is "
    "paired with the z of nearest maturity (|gap| <= 365 days, ties CUSIP order) that has a "
    "usable entry mark, else h is dropped; a z may serve several h. Long h, short z, one unit of "
    "USD 3k DV01 each. Event = operation, its P&L the equal mean over its pairs; daily weight "
    "1 / pairs of the operation; cluster = d.",
    "R11 QEPOST-1 secondaries and reports. S1: only pairs whose z matures on h's maturity date. "
    "S2: exit eod of d+20. Reports: CRES control (R12); cumulative gross path from entry to "
    "d+1..d+20 (from S2's trades); H1 without 2020-03-12..04-30; heavy CUSIPs and pairs per "
    "operation.",
    "R12 CRES control (QEPOST-1 H1). On each entry session, a dirty-price NSS fit "
    "(cashrv.curve.fit_nss, standard tau grid, equal hedge-bucket weights) to that session's "
    "survey (buy_px released by 13:00) of nominal non-callable notes and bonds 1.5-30 years, "
    "current on-the-runs excluded; residual positive = cheap. Pair spread = r_h - r_z. OLS of "
    "pair net on the spread (pairs pooled), slope and intercept with t clustered by d. The 11:30 "
    "survey may precede the close on entries at d: a diagnostic, not a rule.",
    "R13 STRIPNET-1 H1. MSPD table V rows with security_class1_desc Treasury Notes or Treasury "
    "Bonds (TIPS rows dropped); the underlying CUSIP is security_class2_desc; month m = "
    "record_date. NS_m = (portion_stripped_m - portion_stripped_(m-1)) / outstanding_m, "
    "undefined when outstanding_m differs from outstanding_(m-1) or m-1 is missing (reopened or "
    "new in m). Assumed usable from the 6th FedInvest session of m+1 (unverified; no release "
    "calendar is held): entry eod of that session, exit eod of the 6th session of m+2. Universe "
    "on the entry session: a usable mark, maturity >= 5 x 365.25 days after entry, not a current"
    " on-the-run, not a front or next CTD. Long NS >= +0.5%, short NS <= -0.5%, each against its"
    " strict cash bracket (R16) with the opposite sign; one unit on the traded CUSIP. Event = "
    "position (CUSIP-month); cluster = month m; daily weight 1 / positions of the month (so a "
    "month's daily sum is the month's mean position P&L). t on monthly means and CR1 by month.",
    "R14 STRIPNET-1 secondaries. S1 (twins): per maturity date with at least two universe "
    "CUSIPs with NS defined, long the highest NS and short the lowest (one unit each) when the gap"
    " is >= 0.5 pp (ties CUSIP order). S2: signal NS3 = NS_m + NS_(m-1) + NS_(m-2), all three "
    "defined, same thresholds and bracket as H1. Sensitivity H1dur (declared now, before any "
    "return, because batch 33 found the maturity bracket often fails to bracket duration): H1 "
    "with the duration-chosen bracket of batch 33 D's A2 (largest duration below, smallest above,"
    " excluding CUSIPs maturing on the traded CUSIP's date); never decides. Diagnostics: the NS "
    "month-to-month cross-sectional correlation and persistence of signal CUSIPs (flow only); "
    "long and short positions apart.",
    "R15 P&L. Each leg sized at entry in DV01 (one-bp bump of the entry eod yield, fixed for the "
    "trade). Leg return per unit DV01 = (dirty price change + coupons with entry settle < coupon "
    "date <= mark settle - entry dirty price x ACT/360 SOFR over the nights between the T+1 "
    "settlement dates) / entry DV01; a short leg earns that financing (GC). Results are bp of "
    "yield per unit DV01 of the traded or long CUSIP (USD = bp x 3,000).",
    "R16 Strict cash bracket (batch 21, as batch 33 D's R5). On the entry session, among usable "
    "nominal notes and bonds with >= 1 year to maturity not excluded: the latest maturity "
    "strictly before the traded CUSIP's and the earliest strictly after (ties CUSIP order); DV01 "
    "shares summing to 1 that match the traded CUSIP's modified duration (pnl.bracket_weights). "
    "Duration not bracketed: dropped ('bracket_duration'); a hedge order outside the desk-v1 "
    "fitted size range: dropped ('size'); no single-bond fallback. Bracket exclusions: the traded"
    " CUSIP, current on-the-runs, CUSIPs auctioned within 10 sessions, front or next CTDs.",
    "R17 SOMA fee (batch 18c). Every short cash leg is charged its SOMA lending weighted-average "
    "fee above 5 bp a year (ACT/360 on its entry dirty price) for every financed night whose "
    "effective operation date (latest on or before the night, at most 3 calendar days earlier, "
    "published by the end of its own New York day) lists the CUSIP. Decisions use this 'fee' "
    "version; the GC version (no charge) is the upper bound.",
    "R18 Costs. desk-v1 at USD 3k DV01 per order through pnl.OrderCosts: each leg one order at "
    "entry and one at exit at its own share of USD 3k DV01 and its own cash bucket "
    "(curve.cash_bucket of remaining maturity on the order date). Stress: all costs doubled. "
    "Only the ratio gross / round trip is reported; no cost parameter is printed.",
    "R19 Statistics. Event P&L = mean over the event's trades. Reported per window: events, "
    "trades, dates (clusters), gross and net per event (fee and GC), t clustered by date (CR1 "
    "over events) and t over cluster means, the daily series (every window session, zero when "
    "flat) with batch 18b's floored t (SE = max of iid, NW10, NW21), by entry year, top-5 share "
    "(best five event nets / total), 2x-cost stress, the one-session delay check, and the daily "
    "correlation with a cash EOM-1 proxy (long the usable note nearest 5 years to maturity from "
    "the eod three sessions before a month's last session to that session's eod, unhedged).",
    "R20 Delay check. Entry and exit one session later; the event-defining sets (operation "
    "ranges, earlier 'E' flags, H and Z membership, NS signals) are unchanged; the legs are "
    "re-selected on the delayed entry session by the same rule (marks, on-the-runs, recent "
    "auctions, CTDs).",
    "R21 L0 gates (batch 18 section 5, development, fee version, H1 decides): (1) floored daily t"
    " >= 2.0; (2) power t x sqrt(2/3) >= 2.0; (3) net positive in at least two of 2018-2020 "
    "(daily series by calendar year) and no year above 60% of development net; (4) gross per "
    "event >= 3 x mean round trip; (5) delayed net per event > 0. Under 100 development events "
    "(edges, operations, CUSIP-months) cannot pass on t alone. Holm over H1, S1, S2 per card on "
    "one-sided floored-t p-values, reported only.",
    "R22 Book admission (batch 16): net > 0 in development and validation; development floored t"
    " >= 1.0; daily mean without the five best days > 0 in both; no year above 40% of "
    "development or 60% of validation net; |EOM-1 proxy correlation| < 0.3 in development. "
    "STRIPNET-1 also needs recent net > 0 (batch 31). QEEDGE-1 and QEPOST-1 have no recent events "
    "of size and are judged on development and validation (batch 35): passing makes them only a "
    "conditional-sleeve candidate for an L1 study on Treasury buybacks.",
)


RULINGS_B40: Final = (
    "B1 Scope (batch 40 pre-registration). Batch 35's rulings R1-R22 apply unchanged except as "
    "below. Sample presample = 2011-07-01..2017-12-29 (cashrv.windows). Decision variants: "
    "QEPOST-1R/H1/b40b (R10 with reverse = True) and STRIPNET-1/S1/b40b (R14 S1, unchanged). "
    "Reported beside, deciding nothing: QEPOST-1/H1orig/b40b (R10 as in batch 35), the R12 "
    "residual regression for both directions, the cumulative path d+1..d+20 of QEPOST-1R "
    "(exit d+20, as batch 35 drew its path from S2), and QEPOST-1R/TWIST/b40b (below).",
    "B2 Reverse switch. reverse = True flips both legs of every QEPOST-1 pair: short the heavy "
    "CUSIP, long the zero-accepted CUSIP chosen by the unchanged R10 pairing; the SOMA fee (R17)"
    " is charged on the short leg, now the heavy (bought) CUSIP; costs (R18) are unchanged. "
    "Shown on the development window before any pre-sample return: reversed gross (GC, before "
    "fee and costs) = minus the original gross trade by trade.",
    "B3 Pass rule (batch 40, one run, no retries), on the fee version at desk-v1: (1) net per "
    "event > 0; (2) floored daily t >= 2.0; (3) the daily series summed by calendar year (R21's "
    "convention) > 0 in >= 3 of 2011-2014 (QEPOST-1R) or >= 5 of 2011-2017 (STRIPNET-1 S1); "
    "(4) net per event > 0 at 2x cost and with the one-session delay (R20); (5) agreement in "
    "sign with screen A is judged by Claude after both screens. Event means by entry year are "
    "reported beside (3).",
    "B4 Twist mirror. Outright Coupon Sale operations of >= USD 100 million dated "
    "2011-09-01..2012-12-31, R10's H (sold share of outstanding in the top third and >= 0.5%) "
    "and Z (included, none sold), the same pairing, timing and costs, with the sign flipped "
    "relative to QEPOST-1R: long the heavily sold CUSIP, short the unsold one (the mirror of "
    "'the Fed's trade moves the price during the operation and it is given back afterwards').",
    "G1 CTDs (data gap: basis/v1 starts 2018-01). Front or next CTD on t is replaced by a "
    "proxy: for ZT, ZF, ZN, TN (contracts from 2016-03), ZB and UB and each of the two nearest "
    "quarterly delivery months starting after t, the CTD_PROXY_K deliverables (CME basket "
    "rules on original term and remaining maturity) with the lowest modified duration on t's "
    "eod marks (yields were far below the 6% notional coupon, so the lowest-duration "
    "deliverable is the textbook CTD); union over t and the four sessions before (R7). Z3N "
    "is not covered (basis/v1 lists it only from 2020; its 2011-2017 listing is unverified). "
    "CTD_PROXY_K is the smallest k whose same-day coverage of the basis/v1 front/next CTDs on "
    "development is >= 90% (no return involved; development_check): k = 1 covers 75.8%, k = 2 "
    "covers 92.3% (median set 19 CUSIPs with the lookback against 7 for basis/v1), so k = 2. "
    "Used only for exclusions; the proxy over-excludes rather than under-excludes.",
    "G2 Early closes (data gap: windows.EARLY_CLOSES starts 2018). 2011-2017 use SIFMA's "
    "recurring 14:00 closes by rule (weekday before Good Friday, Friday before Memorial Day, "
    "weekday before the observed Independence Day, Christmas and New Year's Day, day after "
    "Thanksgiving; the rule reproduces the 2018-2024 list exactly), plus Good Friday when it is"
    " a FedInvest session (noon close on payroll Fridays) and 2012-10-29 (Hurricane Sandy, "
    "noon close). Not checked against SIFMA's archive.",
    "G3 Financing. No SOFR before 2018-04-02: every night is financed at EFFR (the engine's "
    "rule, financing.read_rates); EFFR is present on every business day in the window and "
    "carried over weekends and holidays.",
    "G4 Other inputs present for every pre-sample year, used unchanged: SOMA lending details "
    "(R17), MSPD table V by underlying CUSIP (R13; all 80 months 2011-05..2017-12), FedInvest "
    "(1,626 sessions, buy_px released by 13:00 on every row), the operation files (every "
    "coupon operation has CUSIP rows) and the auction file from 1979 (every included purchase "
    "CUSIP has an auction record, so outstanding is defined).",
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One evaluated rule: card, key, candidate id, horizon, role and the batch-40 switches."""

    card: str
    key: str
    candidate_id: str
    role: str = "registered"  # registered | check | path | mirror
    horizon: int = 0  # sessions after the operation day / months unused
    weighting: str = "sum"  # sum | event | cluster
    reverse: bool = False  # QEPOST-1: short the heavy CUSIP, long the zero-accepted one
    op_type: str = PURCHASE  # QEPOST-1 event set: Fed purchases or (mirror) Twist sales

    @property
    def decides(self) -> bool:
        """Whether this variant is a card's registered decision variant (batch 40)."""
        return self.role == "registered"


VARIANTS: Final = (
    Variant(
        card="QEPOST-1",
        key="H1",
        candidate_id="QEPOST-1R/H1/b40b",
        horizon=5,
        weighting="event",
        reverse=True,
    ),
    Variant(
        card="STRIPNET-1",
        key="S1",
        candidate_id="STRIPNET-1/S1/b40b",
        weighting="cluster",
    ),
    Variant(
        card="QEPOST-1",
        key="H1",
        candidate_id="QEPOST-1/H1orig/b40b",
        role="check",
        horizon=5,
        weighting="event",
    ),
    Variant(
        card="QEPOST-1",
        key="PATH",
        candidate_id="QEPOST-1R/PATH/b40b",
        role="path",
        horizon=20,
        weighting="event",
        reverse=True,
    ),
    Variant(
        card="QEPOST-1",
        key="TWIST",
        candidate_id="QEPOST-1R/TWIST/b40b",
        role="mirror",
        horizon=5,
        weighting="event",
        reverse=False,
        op_type=SALE,
    ),
)
CARDS: Final = ("QEPOST-1", "STRIPNET-1")
DECIDING: Final = ("QEPOST-1R/H1/b40b", "STRIPNET-1/S1/b40b")


# --------------------------------------------------------------------------------- structures


@dataclass(frozen=True, slots=True, kw_only=True)
class Pos:
    """A position leg: CUSIP, sign (+1 long, -1 short) and share of USD 3k DV01."""

    cusip: str
    sign: int
    share: float


@dataclass(frozen=True, slots=True, kw_only=True)
class EdgeSpec:
    """QEEDGE-1 event: one edge of one operation."""

    op_day: date
    edge: date
    side: str
    blocked: tuple[tuple[date, date], ...]
    prior_e: frozenset[str]
    width: int


@dataclass(frozen=True, slots=True, kw_only=True)
class PostSpec:
    """QEPOST-1 pair intent: a heavy CUSIP and the zero-accepted candidates of its operation."""

    op_day: date
    heavy: str
    zeros: tuple[str, ...]
    twin_only: bool
    reverse: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class StripSpec:
    """STRIPNET-1 position: a signal CUSIP (H1, S2) or a maturity's twin set (S1)."""

    month: date
    cusip: str = ""
    sign: int = 0
    signal: float = 0.0
    twins: tuple[tuple[str, float], ...] = ()
    mode: str = "maturity"


type Spec = EdgeSpec | PostSpec | StripSpec


@dataclass(frozen=True, slots=True, kw_only=True)
class Intent:
    """A frozen instruction: event, cluster, scheduled session indexes and the card spec."""

    event: str
    cluster: str
    entry_idx: int
    due_idx: int
    tags: frozenset[str]
    spec: Spec


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One simulated trade (bp of yield per unit DV01 of the traded or long CUSIP)."""

    event: str
    cluster: str
    tags: frozenset[str]
    entry: date
    exit: date
    entry_idx: int
    forced: bool
    gross_gc: float
    fee: float
    cost: float
    cost_days: tuple[float, float]
    listed: bool
    daily: dict[date, float]
    path: dict[int, float]
    legs: tuple[Pos, ...]

    @property
    def gross_fee(self) -> float:
        """Gross after the SOMA fee charge, before desk costs."""
        return self.gross_gc - self.fee

    @property
    def net_fee(self) -> float:
        """Net of desk costs and the SOMA fee (decision version)."""
        return self.gross_gc - self.fee - self.cost

    @property
    def net_gc(self) -> float:
        """Net of desk costs at general collateral (upper bound)."""
        return self.gross_gc - self.cost


@dataclass(frozen=True, slots=True, kw_only=True)
class WindowData:
    """Marks, quotes, calendar, financing, SOMA fees and CTD sets of one window."""

    sample: str
    sessions: tuple[date, ...]
    settle: Mapping[date, date]
    marks: Mapping[str, pd.DataFrame]
    notes: Mapping[date, pd.DataFrame]
    survey: Mapping[date, pd.DataFrame]
    cum_financing: pd.Series
    fee_cum: Mapping[str, pd.Series]
    ctd: Mapping[date, frozenset[str]]
    early: frozenset[date]
    last_dates: Mapping[str, date]
    pos: Mapping[date, int] = field(default_factory=dict)


# ------------------------------------------------------------------------------- auction book


@dataclass(frozen=True, slots=True, kw_only=True)
class AuctionBook:
    """Nominal auctions and the security master, point-in-time queries (R6)."""

    nominal: pd.DataFrame
    maturity: Mapping[str, date]
    by_cusip: Mapping[str, tuple[tuple[date, float], ...]]
    new_issues: Mapping[int, tuple[tuple[date, date, str], ...]]

    def outstanding(self, cusip: str, day: date) -> float:
        """Par accepted at the CUSIP's nominal auctions dated before ``day`` (USD)."""
        return sum(v for d, v in self.by_cusip.get(cusip, ()) if d < day)

    def on_the_runs(self, day: date) -> frozenset[str]:
        """Current on-the-run set on ``day``."""
        out: set[str] = set()
        for issues in self.new_issues.values():
            k = bisect_right([a for a, _, _ in issues], day) - 1
            if k < 0:
                continue
            out.add(issues[k][2])
            if issues[k][1] > day and k > 0:
                out.add(issues[k - 1][2])
        return frozenset(out)

    def recently_auctioned(self, first: date, entry: date, exit_day: date) -> frozenset[str]:
        """CUSIPs auctioned in [first, entry] or announced by entry for (entry, exit_day]."""
        a = self.nominal["auction_d"]
        past = (a >= first) & (a <= entry)
        ahead = (a > entry) & (a <= exit_day) & self.nominal["announce_d"].le(entry)
        return frozenset(str(c) for c in self.nominal.loc[past | ahead, "cusip"])


def build_book(auctions: pd.DataFrame, securities: pd.DataFrame) -> AuctionBook:
    """Return the point-in-time auction book from sealed-filtered inputs (R1, R6)."""
    nominal = auctions.loc[
        auctions["security_type"].isin(("note", "bond"))
        & ~auctions["cash_management_bill"].fillna(False).astype(bool)
        & auctions["auction_date"].lt(pd.Timestamp(SEAL))
    ]
    nominal = nominal.assign(
        auction_d=pd.DatetimeIndex(nominal["auction_date"]).date,
        announce_d=pd.DatetimeIndex(nominal["announcement_date"]).date,
        issue_d=pd.DatetimeIndex(nominal["issue_date"]).date,
        tenor=nominal["term_years"].round().astype(int),
    ).sort_values(["auction_date", "cusip"], kind="stable")
    master = securities.loc[
        securities["security_type"].isin(("note", "bond"))
        & securities["first_auction_date"].lt(pd.Timestamp(SEAL))
        & securities["maturity"].notna()
    ]
    maturity = dict(
        zip(master["cusip"].astype(str), pd.DatetimeIndex(master["maturity"]).date, strict=True)
    )
    new = nominal.loc[
        ~nominal["reopening"].astype(bool)
        & nominal["tenor"].isin(TENORS)
        & (nominal["tenor"].ne(20) | nominal["auction_date"].ge(pd.Timestamp(NEW_20Y)))
    ]
    new_issues = {
        int(t): tuple(
            (a, i, str(c)) for a, i, c in zip(g["auction_d"], g["issue_d"], g["cusip"], strict=True)
        )
        for t, g in new.groupby("tenor")
    }
    by_cusip = {
        str(c): tuple(
            zip(g["auction_d"], g["total_accepted_usd"].fillna(0.0).astype(float), strict=True)
        )
        for c, g in nominal.groupby("cusip", sort=False)
    }
    return AuctionBook(nominal=nominal, maturity=maturity, by_cusip=by_cusip, new_issues=new_issues)


# ------------------------------------------------------------------------------ operation files


def read_operations() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Coupon purchases and sales (summary) and their CUSIP rows, sealed at 2025-01-01 (R1, R5).

    Batch 40 also keeps ``Outright Coupon Sale`` rows (Twist sales mirror); every query of the
    QEPOST-1 event set filters on ``operationType``.
    """
    ops = pd.read_csv(OPS_DIR / "fed_tsy_ops.csv", comment="#", dtype={"operationId": str})
    ops = ops.loc[pd.to_datetime(ops["operationDate"]).lt(pd.Timestamp(SEAL))]
    ops = ops.loc[ops["operationType"].isin((PURCHASE, SALE))]
    ops = ops.assign(
        day=pd.DatetimeIndex(pd.to_datetime(ops["operationDate"])).date,
        lo=pd.DatetimeIndex(pd.to_datetime(ops["maturityRangeStart"])).date,
        hi=pd.DatetimeIndex(pd.to_datetime(ops["maturityRangeEnd"])).date,
        close=[time.fromisoformat(str(t)) for t in ops["closeTime"]],
        size=ops["totalParAmtAccepted"].astype(float),
    ).sort_values(["day", "close", "operationId"], kind="stable")
    det = pd.read_csv(
        OPS_DIR / "fed_tsy_ops_details.csv",
        comment="#",
        dtype={"operationId": str, "cusip": str},
    )
    det = det.loc[pd.to_datetime(det["operationDate"]).lt(pd.Timestamp(SEAL))]
    det = det.loc[det["operationType"].isin((PURCHASE, SALE))]
    det = det.assign(
        day=pd.DatetimeIndex(pd.to_datetime(det["operationDate"])).date,
        par=det["parAmountAccepted"].astype(float),
    )
    if max(ops["day"]) >= SEAL or max(det["day"]) >= SEAL:
        msg = "sealed operation rows were loaded"
        raise AssertionError(msg)
    return ops.reset_index(drop=True), det.reset_index(drop=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class OpsIndex:
    """Point-in-time queries on the operation files."""

    ops: pd.DataFrame
    det: pd.DataFrame
    listings: Mapping[str, tuple[tuple[date, str], ...]]

    def prior_excluded(self, day: date) -> frozenset[str]:
        """CUSIPs whose latest listing in an operation dated before ``day`` was 'E' (R8)."""
        return _prior_excluded(self, day)

    def ranges_near(self, days: Sequence[date]) -> tuple[tuple[date, date], ...]:
        """Ranges of every coupon purchase operation dated on ``days`` (any size)."""
        sel = self.ops.loc[self.ops["day"].isin(set(days))]
        return tuple(zip(sel["lo"], sel["hi"], strict=True))

    def bought_on(self, day: date) -> frozenset[str]:
        """CUSIPs with par accepted > 0 in a coupon purchase on ``day`` (ex post, reports)."""
        sel = self.det.loc[self.det["day"].eq(day) & self.det["par"].gt(0)]
        return frozenset(sel["cusip"].astype(str))

    def listed_on(self, day: date) -> frozenset[str]:
        """CUSIPs listed 'I' by a coupon purchase on ``day`` (ex post, reports)."""
        sel = self.det.loc[self.det["day"].eq(day) & self.det["inclusionIndicator"].eq("I")]
        return frozenset(sel["cusip"].astype(str))


_PRIOR_CACHE: dict[tuple[int, date], frozenset[str]] = {}


def _prior_excluded(index: OpsIndex, day: date) -> frozenset[str]:
    key = (id(index), day)
    if key not in _PRIOR_CACHE:
        out = set()
        for cusip, rows in index.listings.items():
            k = bisect_left([d for d, _ in rows], day) - 1
            if k >= 0 and rows[k][1] == "E":
                out.add(cusip)
        _PRIOR_CACHE[key] = frozenset(out)
    return _PRIOR_CACHE[key]


def build_ops_index(ops: pd.DataFrame, det: pd.DataFrame) -> OpsIndex:
    """Index the operation files; listings sorted by date then close time (latest wins)."""
    close = dict(zip(ops["operationId"], ops["close"], strict=True))
    rows = det.assign(close=det["operationId"].map(close)).sort_values(
        ["day", "close", "operationId"], kind="stable"
    )
    listings: dict[str, list[tuple[date, str]]] = defaultdict(list)
    for c, d, flag in zip(rows["cusip"], rows["day"], rows["inclusionIndicator"], strict=True):
        listings[str(c)].append((d, str(flag)))
    return OpsIndex(ops=ops, det=det, listings={k: tuple(v) for k, v in listings.items()})


# ------------------------------------------------------------------------------------- MSPD


def read_mspd() -> pd.DataFrame:
    """MSPD table V, nominal notes and bonds, record months <= 2024-11 (R1, R13)."""
    m = pd.read_csv(
        SUPPLY_DIR / "mspd_strips.csv",
        comment="#",
        dtype={"cusip": str, "security_class2_desc": str},
    )
    m = m.loc[pd.to_datetime(m["record_date"]).le(pd.Timestamp(LAST_MSPD_MONTH))]
    m = m.loc[m["security_class1_desc"].isin(("Treasury Notes", "Treasury Bonds"))]
    out = pd.DataFrame(
        {
            "month": pd.DatetimeIndex(pd.to_datetime(m["record_date"])).to_period("M"),
            "cusip": m["security_class2_desc"].astype(str),
            "outstanding": pd.to_numeric(m["outstanding_amt"], errors="coerce"),
            "stripped": pd.to_numeric(m["portion_stripped_amt"], errors="coerce"),
        }
    )
    if out.duplicated(["month", "cusip"]).any():
        msg = "MSPD rows must be unique by month and underlying CUSIP"
        raise ValueError(msg)
    if out["month"].max().end_time.date() >= SEAL:
        msg = "sealed MSPD rows were loaded"
        raise AssertionError(msg)
    return out


def net_stripping(mspd: pd.DataFrame) -> pd.DataFrame:
    """Return NS by month (rows) and CUSIP (columns); NaN when reopened or new in the month."""
    wide = {
        col: mspd.pivot_table(
            index="month", columns="cusip", values=col, aggfunc="first", dropna=False
        ).sort_index()
        for col in ("stripped", "outstanding")
    }
    stripped, outstanding = wide["stripped"], wide["outstanding"]
    full = pd.period_range(stripped.index.min(), stripped.index.max(), freq="M")
    stripped, outstanding = stripped.reindex(full), outstanding.reindex(full)
    same = outstanding.eq(outstanding.shift(1)) & outstanding.gt(0)
    ns = (stripped - stripped.shift(1)) / outstanding
    return ns.where(same)


# ------------------------------------------------------------------------------------- data


def mark_table(prices: pd.DataFrame, settle: Mapping[date, date]) -> pd.DataFrame:
    """Usable-mark flags, eod and survey risk of nominal non-callable notes and bonds (R2)."""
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
    srisk = curve.cash_risk(rows["buy_px"], rows["coupon_pct"], rows["maturity"], t1)
    released = np.asarray(
        pd.DatetimeIndex(rows["buy_sell_available_at"]) <= windows.ny_clock(days, DECISION_HOUR),
        dtype=bool,
    )
    yld = risk["yield_pct"].to_numpy(dtype=float)
    dirty = risk["dirty_px"].to_numpy(dtype=float)
    dv01 = risk["dv01_usd_per_100"].to_numpy(dtype=float)
    dur = risk["mod_duration"].to_numpy(dtype=float)
    has_eod = np.isfinite(dirty) & (dv01 > 0) & np.isfinite(yld) & np.isfinite(dur)
    buy_y = srisk["yield_pct"].to_numpy(dtype=float)
    gap_bp = 100 * (yld - buy_y)
    usable = has_eod & np.isfinite(gap_bp) & released & (np.abs(gap_bp) <= SPIKE_BP + 1e-9)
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
            "released": released,
            "settle": t1.to_numpy(),
            "buy_yield": buy_y,
            "buy_dirty": srisk["dirty_px"].to_numpy(dtype=float),
            "buy_dv01": srisk["dv01_usd_per_100"].to_numpy(dtype=float),
            "buy_duration": srisk["mod_duration"].to_numpy(dtype=float),
        }
    )
    if out.duplicated(["date", "cusip"]).any():
        msg = "FedInvest marks must be unique by date and CUSIP"
        raise ValueError(msg)
    return out


def cumulative_financing(rates: pd.DataFrame, first: date, last: date) -> pd.Series:
    """Cumulative ACT/360 rate fraction over calendar nights before each date (R15)."""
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
    return pd.Series(
        np.r_[0.0, np.cumsum(frac)], index=pd.Index([*grid.date, last + timedelta(days=1)])
    )


def fee_cumulative(lending: pd.DataFrame, first: date, last: date) -> dict[str, pd.Series]:
    """Cumulative SOMA fee fraction above the floor and listing count per CUSIP (R17)."""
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
    index = pd.Index([*grid.date, last + timedelta(days=1)])
    out: dict[str, pd.Series] = {}
    for j, cusip in enumerate(wide.columns):
        col = values[:, j]
        fee = np.zeros(len(grid))
        fee[valid] = np.nan_to_num(col[idx[valid]], nan=0.0)
        listed = np.zeros(len(grid))
        listed[valid] = np.isfinite(col[idx[valid]]).astype(float)
        frac = np.clip(fee - FEE_FLOOR_BP, 0.0, None) / 10_000 / 360
        out[str(cusip)] = pd.Series(np.r_[0.0, np.cumsum(frac)], index=index)
        out[f"listed:{cusip}"] = pd.Series(np.r_[0.0, np.cumsum(listed)], index=index)
    return out


def ctd_sets(sample: str, sessions: Sequence[date]) -> tuple[dict[date, frozenset[str]], date]:
    """Front or next CTDs on each session and the four before it (R7)."""
    basis = dated.read_survey_basis(sample=sample)
    rows = basis.loc[
        basis["contract_position"].isin(("front", "next")) & basis["ctd_cusip"].notna(),
        ["session_date", "ctd_cusip"],
    ]
    per_day: dict[date, set[str]] = defaultdict(set)
    for d, c in zip(pd.DatetimeIndex(rows["session_date"]).date, rows["ctd_cusip"], strict=True):
        per_day[d].add(str(c))
    out: dict[date, frozenset[str]] = {}
    for i, d in enumerate(sessions):
        acc: set[str] = set()
        for j in range(max(i - CTD_LOOKBACK, 0), i + 1):
            acc |= per_day.get(sessions[j], set())
        out[d] = frozenset(acc)
    return out, max(pd.DatetimeIndex(basis["session_date"]).date)


# ------------------------------------------------------------------- batch 40 data-gap rules


def _observed(day: date) -> date:
    """Federal observance of a fixed-date holiday (Saturday -> Friday, Sunday -> Monday)."""
    match day.weekday():
        case 5:
            return day - timedelta(days=1)
        case 6:
            return day + timedelta(days=1)
    return day


def _weekday_before(day: date) -> date:
    """The weekday before ``day``."""
    out = day - timedelta(days=1)
    while out.weekday() >= 5:
        out -= timedelta(days=1)
    return out


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """The n-th given weekday of a month (n = -1: the last one)."""
    if n > 0:
        first = date(year, month, 1)
        return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))
    nxt = date(year + month // 12, month % 12 + 1, 1)
    last = nxt - timedelta(days=1)
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def _easter(year: int) -> date:
    """Gregorian Easter Sunday (anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    ell = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ell) // 451
    month, day = divmod(h + ell - 7 * m + 114, 31)
    return date(year, month, day + 1)


def rule_early_closes(year: int) -> frozenset[date]:
    """SIFMA's recurring 14:00 early closes of a year, by rule (batch 40 ruling G2).

    The weekday before Good Friday, the Friday before Memorial Day, the weekday before the
    observed Independence Day, the day after Thanksgiving, the weekday before the observed
    Christmas and the weekday before the observed New Year's Day (31 December when 1 January
    falls on a Saturday). Reproduces ``windows.EARLY_CLOSES`` for 2018-2024 (tested).
    """
    good_friday = _easter(year) - timedelta(days=2)
    new_year = date(year + 1, 1, 1)
    eve = date(year, 12, 31) if new_year.weekday() == 5 else _weekday_before(_observed(new_year))
    return frozenset(
        {
            good_friday - timedelta(days=1),
            _nth_weekday(year, 5, 0, -1) - timedelta(days=3),
            _weekday_before(_observed(date(year, 7, 4))),
            _nth_weekday(year, 11, 3, 4) + timedelta(days=1),
            _weekday_before(_observed(date(year, 12, 25))),
            eve,
        }
    )


SANDY_EARLY_CLOSE: Final = date(2012, 10, 29)


def presample_early_closes(sessions: Sequence[date]) -> frozenset[date]:
    """Early closes of 2011-2017 (G2).

    The rule dates, Good Friday when it is a FedInvest session (SIFMA's noon close on payroll
    Fridays) and 2012-10-29 (Hurricane Sandy, noon close).
    """
    years = range(sessions[0].year, sessions[-1].year + 1)
    out = set().union(*(rule_early_closes(y) for y in years))
    held = set(sessions)
    out |= {_easter(y) - timedelta(days=2) for y in years} & held
    out.add(SANDY_EARLY_CLOSE)
    return frozenset(d for d in out if sessions[0] <= d <= sessions[-1])


def _add_months(day: date, n: int) -> date:
    """First of the month ``n`` months after the month of ``day``."""
    y, m = divmod(day.month - 1 + n, 12)
    return date(day.year + y, m + 1, 1)


def delivery_months(day: date) -> tuple[date, date]:
    """First days of the two nearest quarterly delivery months that start after ``day``."""
    out = [
        date(y, m, 1)
        for y in (day.year, day.year + 1)
        for m in (3, 6, 9, 12)
        if date(y, m, 1) > day
    ]
    return out[0], out[1]


def deliverable(root: str, month: date, maturity: date, kind: str, term: float) -> bool:
    """CME deliverable-basket eligibility of a nominal note or bond (G1), month = delivery month.

    ZT: original term <= 5y3m, maturity >= 1y9m after the first and <= 2y after the last day of
    the delivery month. ZF: term <= 5y3m, >= 4y2m. ZN: note of term <= 10y, 6.5y-10y. TN: note
    of term <= 10y, 9y5m-10y (contracts from March 2016). ZB: bond, 15y to under 25y. UB: bond,
    25y or more (all from the first day of the delivery month).
    """
    match root:
        case "ZT":
            return (
                kind == "note"
                and term <= 5.25 + 1e-9
                and _add_months(month, 21) <= maturity < _add_months(month, 25)
            )
        case "ZF":
            return kind == "note" and term <= 5.25 + 1e-9 and maturity >= _add_months(month, 50)
        case "ZN":
            return (
                kind == "note"
                and term <= 10 + 1e-9
                and _add_months(month, 78) <= maturity <= _add_months(month, 120)
            )
        case "TN":
            return (
                month >= TN_FIRST_CONTRACT
                and kind == "note"
                and term <= 10 + 1e-9
                and _add_months(month, 113) <= maturity <= _add_months(month, 120)
            )
        case "ZB":
            return kind == "bond" and _add_months(month, 180) <= maturity < _add_months(month, 300)
        case "UB":
            return kind == "bond" and maturity >= _add_months(month, 300)
    msg = f"unknown root {root}"
    raise ValueError(msg)


PROXY_ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")


def ctd_proxy_day(
    quotes: pd.DataFrame, day: date, terms: Mapping[str, tuple[str, float]], k: int
) -> frozenset[str]:
    """Proxy front/next CTDs on one session (G1).

    Per root and each of the two nearest delivery months, the ``k`` deliverables of lowest
    modified duration on that session's eod marks.
    """
    out: set[str] = set()
    rows = [
        (float(dur), str(c), m, *terms[str(c)])
        for c, m, dur in zip(
            quotes["cusip"], quotes["maturity"], quotes["mod_duration"], strict=True
        )
        if str(c) in terms and np.isfinite(dur)
    ]
    for month in delivery_months(day):
        for root in PROXY_ROOTS:
            basket = sorted(
                (dur, c)
                for dur, c, m, kind, term in rows
                if deliverable(root, month, m, kind, term)
            )
            out.update(c for _, c in basket[:k])
    return frozenset(out)


def ctd_proxy_sets(
    marks: pd.DataFrame,
    sessions: Sequence[date],
    terms: Mapping[str, tuple[str, float]],
    k: int = CTD_PROXY_K,
) -> dict[date, frozenset[str]]:
    """Proxy front or next CTDs on each session and the four before it (G1 with R7's lookback).

    Uses only eod marks of the session itself (data <= t).
    """
    has = marks.loc[marks["has_eod"]]
    per_day = dict(iter(has.groupby("date", sort=False)))
    daily = {
        d: ctd_proxy_day(per_day[d], d, terms, k) if d in per_day else frozenset() for d in sessions
    }
    out: dict[date, frozenset[str]] = {}
    for i, d in enumerate(sessions):
        acc: set[str] = set()
        for j in range(max(i - CTD_LOOKBACK, 0), i + 1):
            acc |= daily[sessions[j]]
        out[d] = frozenset(acc)
    return out


def note_terms(securities: pd.DataFrame) -> dict[str, tuple[str, float]]:
    """Security type and original term (years) of nominal notes and bonds in the master."""
    master = securities.loc[
        securities["security_type"].isin(("note", "bond"))
        & securities["first_auction_date"].lt(pd.Timestamp(SEAL))
    ]
    return {
        str(c): (str(t), float(y))
        for c, t, y in zip(
            master["cusip"], master["security_type"], master["term_years"], strict=True
        )
    }


def load_window(sample: str, terms: Mapping[str, tuple[str, float]] | None = None) -> WindowData:
    """Read and prepare one window's marks, calendar, financing, SOMA fees and CTD sets.

    For ``presample`` (no basis/v1 before 2018) the CTD sets are the G1 proxy built from
    ``terms`` and the early closes add the G2 rule dates.
    """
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
    if sample == "presample":
        if terms is None:
            msg = "the presample CTD proxy needs the security master terms"
            raise ValueError(msg)
        ctd = ctd_proxy_sets(marks, sessions, terms)
        last_basis = None
        early = frozenset(windows.EARLY_CLOSES) | presample_early_closes(sessions)
    else:
        ctd, last_basis = ctd_sets(sample, sessions)
        early = frozenset(windows.EARLY_CLOSES)
    usable = marks.loc[marks["usable"]]
    notes = {d: g.reset_index(drop=True) for d, g in usable.groupby("date", sort=False)}
    survey = {
        d: g.reset_index(drop=True)
        for d, g in marks.loc[marks["released"] & np.isfinite(marks["buy_dirty"])].groupby(
            "date", sort=False
        )
    }
    per_cusip = {
        str(c): g.drop(columns="cusip").set_index("date").sort_index()
        for c, g in marks.groupby("cusip", sort=False)
    }
    last = {
        "prices": max(pd.DatetimeIndex(prices["date"]).date),
        "rates": max(pd.DatetimeIndex(rates["date"]).date),
        "lending": max(pd.DatetimeIndex(lending["operation_date"]).date),
    }
    if last_basis is not None:
        last["basis"] = last_basis
    if any(v >= SEAL for v in last.values()):
        msg = "sealed data (2025 or later) was loaded"
        raise AssertionError(msg)
    return WindowData(
        sample=sample,
        sessions=sessions,
        settle=settle,
        marks=per_cusip,
        notes=notes,
        survey=survey,
        cum_financing=cum,
        fee_cum=fees,
        ctd=ctd,
        early=early,
        last_dates=last,
        pos={d: i for i, d in enumerate(sessions)},
    )


# ------------------------------------------------------------------------------------ hedging


def nearest(
    cusips: Sequence[str], maturities: Sequence[date], target: date, k: int
) -> list[tuple[str, date]]:
    """The ``k`` CUSIPs nearest ``target`` by |maturity - target| (ties CUSIP order)."""
    ranked = sorted(
        zip(cusips, maturities, strict=True), key=lambda cm: (abs((cm[1] - target).days), cm[0])
    )
    return ranked[:k]


def bracket_pair(
    quotes: pd.DataFrame,
    maturity: date,
    duration: float,
    exclude: frozenset[str],
    day: date,
    mode: str = "maturity",
) -> tuple[Pos, Pos] | str:
    """Strict cash bracket by maturity (R16) or by duration (R14 H1dur); shares match duration."""
    years = np.asarray([(m - day).days / DAYS_PER_YEAR for m in quotes["maturity"]], dtype=float)
    cand = quotes.loc[(years >= MIN_BRACKET_YEARS) & ~quotes["cusip"].isin(exclude)]
    mats = list(cand["maturity"])
    if mode == "maturity":
        low = cand.loc[np.asarray([m < maturity for m in mats], dtype=bool)]
        high = cand.loc[np.asarray([m > maturity for m in mats], dtype=bool)]
        if low.empty or high.empty:
            return "no_bracket"
        lo = min(
            zip(low["maturity"], low["cusip"], low["mod_duration"], strict=True),
            key=lambda r: (-r[0].toordinal(), r[1]),
        )
        hi = min(
            zip(high["maturity"], high["cusip"], high["mod_duration"], strict=True),
            key=lambda r: (r[0].toordinal(), r[1]),
        )
    elif mode == "duration":
        cand = cand.loc[np.asarray([m != maturity for m in mats], dtype=bool)]
        gap = [abs((m - maturity).days) for m in cand["maturity"]]
        rows = list(zip(cand["mod_duration"], gap, cand["cusip"], cand["maturity"], strict=True))
        below = [r for r in rows if r[0] < duration]
        above = [r for r in rows if r[0] > duration]
        if not below or not above:
            return "no_bracket"
        b = min(below, key=lambda r: (-r[0], r[1], r[2]))
        a = min(above, key=lambda r: (r[0], r[1], r[2]))
        lo, hi = (b[3], b[2], b[0]), (a[3], a[2], a[0])
    else:
        msg = f"unknown bracket mode {mode}"
        raise ValueError(msg)
    weights = bracket_weights(duration, float(lo[2]), float(hi[2]))
    if weights is None:
        return "bracket_duration"
    return (
        Pos(cusip=str(lo[1]), sign=0, share=weights[0]),
        Pos(cusip=str(hi[1]), sign=0, share=weights[1]),
    )


def bucket_name(maturity: date, day: date) -> str:
    """desk-v1 cash bucket of a CUSIP on an order date."""
    years = (maturity - day).days / DAYS_PER_YEAR
    return f"UST{int(curve.cash_bucket([years])[0])}YR"


def common_exclusions(
    data: WindowData, book: AuctionBook, e_idx: int, due_idx: int
) -> frozenset[str]:
    """On-the-runs, CUSIPs auctioned within 10 sessions and front or next CTDs (R6, R7)."""
    s = data.sessions
    entry = s[e_idx]
    first = s[e_idx - RECENT_SESSIONS] if e_idx >= RECENT_SESSIONS else entry - timedelta(days=14)
    return (
        book.on_the_runs(entry)
        | book.recently_auctioned(first, entry, s[min(due_idx, len(s) - 1)])
        | data.ctd.get(entry, frozenset())
    )


# ---------------------------------------------------------------------------------- selection


def edge_legs(spec: EdgeSpec, quotes: pd.DataFrame, exclude: frozenset[str]) -> list[Pos] | str:
    """Inside (long) and outside (short) CUSIPs nearest the edge (R8, R9)."""
    e = spec.edge
    span = timedelta(days=EDGE_DAYS)
    blocked = spec.blocked
    inside_c: list[str] = []
    inside_m: list[date] = []
    outside_c: list[str] = []
    outside_m: list[date] = []
    for c, m in zip(quotes["cusip"], quotes["maturity"], strict=True):
        if c in exclude or c in spec.prior_e:
            continue
        if spec.side == "lo":
            ins, out = e <= m <= e + span, e - span <= m < e
        else:
            ins, out = e - span <= m <= e, e < m <= e + span
        if ins:
            inside_c.append(str(c))
            inside_m.append(m)
        elif out and not any(lo <= m <= hi for lo, hi in blocked):
            outside_c.append(str(c))
            outside_m.append(m)
    k = spec.width
    ins_pick = nearest(inside_c, inside_m, e, k)
    out_pick = nearest(outside_c, outside_m, e, k)
    if len(ins_pick) < k:
        return "no_inside"
    if len(out_pick) < k:
        return "no_outside"
    share = 1.0 / k
    return [Pos(cusip=c, sign=1, share=share) for c, _ in ins_pick] + [
        Pos(cusip=c, sign=-1, share=share) for c, _ in out_pick
    ]


def post_legs(spec: PostSpec, quotes: pd.DataFrame, exclude: frozenset[str]) -> list[Pos] | str:
    """Heavy CUSIP long against the nearest-maturity zero-accepted CUSIP short (R10, R11).

    With ``spec.reverse`` (batch 40, QEPOST-1R) both signs flip: the heavy CUSIP is short (and
    so carries the SOMA fee in ``simulate``) and the zero-accepted CUSIP is long. Leg selection
    is identical in both directions.
    """
    mats = dict(zip(quotes["cusip"], quotes["maturity"], strict=True))
    if spec.heavy in exclude:
        return "heavy_excluded"
    if spec.heavy not in mats:
        return "no_entry_mark"
    mh = mats[spec.heavy]
    cands = [
        (abs((mats[z] - mh).days), z)
        for z in spec.zeros
        if z in mats and z not in exclude and z != spec.heavy
    ]
    limit = 0 if spec.twin_only else PAIR_DAYS
    cands = [c for c in cands if c[0] <= limit]
    if not cands:
        return "no_zero_pair"
    z = min(cands)[1]
    sign = -1 if spec.reverse else 1
    return [Pos(cusip=spec.heavy, sign=sign, share=1.0), Pos(cusip=z, sign=-sign, share=1.0)]


def strip_legs(
    spec: StripSpec, quotes: pd.DataFrame, exclude: frozenset[str], day: date
) -> list[Pos] | str:
    """STRIPNET-1 legs on the entry session (R13, R14)."""
    rows = quotes.set_index("cusip")
    floor = day + timedelta(days=STRIP_MIN_YEARS * DAYS_PER_YEAR)

    def eligible(c: str) -> bool:
        return c in rows.index and c not in exclude and rows.loc[c, "maturity"] >= floor

    if spec.twins:
        ok = [(c, ns) for c, ns in spec.twins if eligible(c)]
        if len(ok) < 2:
            return "no_twin"
        hi = min(ok, key=lambda r: (-r[1], r[0]))
        lo = min(ok, key=lambda r: (r[1], r[0]))
        if hi[1] - lo[1] < STRIP_THRESHOLD - 1e-12:
            return "twin_gap"
        return [Pos(cusip=hi[0], sign=1, share=1.0), Pos(cusip=lo[0], sign=-1, share=1.0)]
    if not eligible(spec.cusip):
        return "universe"
    main = rows.loc[spec.cusip]
    pair = bracket_pair(
        quotes,
        main["maturity"],
        float(main["mod_duration"]),
        exclude | {spec.cusip},
        day,
        spec.mode,
    )
    if isinstance(pair, str):
        return pair
    return [Pos(cusip=spec.cusip, sign=spec.sign, share=1.0)] + [
        Pos(cusip=p.cusip, sign=-spec.sign, share=p.share) for p in pair
    ]


def select(
    intent: Intent, data: WindowData, book: AuctionBook, e_idx: int, due_idx: int
) -> list[Pos] | str:
    """Choose the legs of an intent on entry session ``e_idx``."""
    entry = data.sessions[e_idx]
    quotes = data.notes.get(entry)
    if quotes is None or quotes.empty:
        return "no_quotes"
    exclude = common_exclusions(data, book, e_idx, due_idx)
    match intent.spec:
        case EdgeSpec() as spec:
            return edge_legs(spec, quotes, exclude)
        case PostSpec() as spec:
            return post_legs(spec, quotes, exclude)
        case StripSpec() as spec:
            return strip_legs(spec, quotes, exclude, entry)
    msg = "unknown spec"
    raise TypeError(msg)


# ---------------------------------------------------------------------------------------- P&L


def usable_at(data: WindowData, cusip: str, day: date) -> bool:
    """Whether the CUSIP has a usable mark on ``day``."""
    m = data.marks.get(cusip)
    return m is not None and day in m.index and bool(m.loc[day, "usable"])


def eod_at(data: WindowData, cusip: str, day: date) -> bool:
    """Whether the CUSIP has an eod price with finite risk on ``day``."""
    m = data.marks.get(cusip)
    return m is not None and day in m.index and bool(m.loc[day, "has_eod"])


def leg_path(
    data: WindowData, cusip: str, days: Sequence[date]
) -> tuple[FloatArray, FloatArray, NDArray[np.bool_], bool]:
    """Long-leg cumulative P&L per unit entry DV01 (GC funded), fee path, marked flags, listing.

    Values on unmarked sessions carry the previous value (R4, R15, R17).
    """
    m = data.marks[cusip]
    sub = m.reindex(pd.Index(list(days)))
    e = m.loc[days[0]]
    dirty_e, dv01_e, coupon = float(e["dirty_px"]), float(e["dv01"]), float(e["coupon_pct"])
    settles = [data.settle[d] for d in days]
    settle_e = settles[0]
    _, nxt, _ = cash.coupon_period(
        np.asarray([settle_e], dtype="datetime64[D]"),
        np.asarray([e["maturity"]], dtype="datetime64[D]"),
    )
    next_coupon = pd.Timestamp(nxt[0]).date()
    paid = np.asarray(
        [coupon / 2 if coupon > 0 and settle_e < next_coupon <= s else 0.0 for s in settles]
    )
    cum = data.cum_financing.loc[settles].to_numpy(dtype=float)
    funding = dirty_e * (cum - cum[0])
    usable = sub["usable"].eq(True).to_numpy(dtype=bool)
    has = sub["has_eod"].eq(True).to_numpy(dtype=bool)
    fresh = usable.copy()
    fresh[-1] = usable[-1] or has[-1]
    raw = (sub["dirty_px"].to_numpy(dtype=float) - dirty_e + paid - funding) / dv01_e
    values = pd.Series(np.where(fresh, raw, np.nan)).ffill().fillna(0.0).to_numpy(dtype=float)
    fee_series = data.fee_cum.get(cusip)
    if fee_series is None:
        fees = np.zeros(len(days))
        listed = False
    else:
        f = fee_series.loc[settles].to_numpy(dtype=float)
        fees_raw = dirty_e * (f - f[0]) / dv01_e
        fees = pd.Series(np.where(fresh, fees_raw, np.nan)).ffill().fillna(0.0).to_numpy()
        lst = data.fee_cum[f"listed:{cusip}"].loc[[settles[0], settles[-1]]].to_numpy()
        listed = bool(lst[1] - lst[0] > 0)
    return values, np.asarray(fees, dtype=float), fresh, listed


def joint_marks(path: FloatArray, marked: NDArray[np.bool_]) -> FloatArray:
    """Carry the trade's previous value on sessions where any leg is unmarked (R4)."""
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
    data: WindowData, book: AuctionBook, intent: Intent, costs: OrderCosts, shift: int = 0
) -> Trade | str:
    """Trade one intent (optionally delayed by ``shift`` sessions), or return a drop reason."""
    sessions = data.sessions
    e_idx, due = intent.entry_idx + shift, intent.due_idx + shift
    if e_idx < 0 or e_idx >= len(sessions) or due >= len(sessions):
        return "edge"
    if due <= e_idx:
        return "zero_gap"
    entry = sessions[e_idx]
    if entry in data.early:
        return "early_close_entry"
    legs = select(intent, data, book, e_idx, due)
    if isinstance(legs, str):
        return legs
    leave = pick_exit(data, [p.cusip for p in legs], due)
    if isinstance(leave, str):
        return leave
    x_idx, forced = leave
    days = sessions[e_idx : x_idx + 1]
    order = [0.0, 0.0]
    try:
        for k, day in enumerate((days[0], days[-1])):
            for p in legs:
                mat = data.marks[p.cusip].loc[day, "maturity"]
                order[k] += p.share * costs.per_order_bp(bucket_name(mat, day), p.share)
    except SizeOutsideFitError:
        return "size"
    gc = np.zeros(len(days))
    fee = np.zeros(len(days))
    marked = np.ones(len(days), dtype=bool)
    listed = False
    for p in legs:
        path, fee_path, fresh, was_listed = leg_path(data, p.cusip, days)
        gc += p.sign * p.share * path
        marked &= fresh
        if p.sign < 0:
            fee += p.share * fee_path
            listed |= was_listed
    gc, fee = joint_marks(gc, marked), joint_marks(fee, marked)
    steps = np.diff(np.r_[0.0, gc - fee])
    daily = {d: float(v) for d, v in zip(days, steps, strict=True)}
    daily[days[0]] -= order[0]
    daily[days[-1]] -= order[1]
    return Trade(
        event=intent.event,
        cluster=intent.cluster,
        tags=intent.tags,
        entry=entry,
        exit=days[-1],
        entry_idx=e_idx,
        forced=forced,
        gross_gc=float(gc[-1]),
        fee=float(fee[-1]),
        cost=order[0] + order[1],
        cost_days=(order[0], order[1]),
        listed=listed,
        daily=daily,
        path={e_idx + k: float(v) for k, v in enumerate(gc - fee)},
        legs=tuple(legs),
    )


# ------------------------------------------------------------------------------------ intents


def session_at(sessions: Sequence[date], day: date) -> int | None:
    """Index of ``day`` if it is a session."""
    i = bisect_left(sessions, day)
    return i if i < len(sessions) and sessions[i] == day else None


def nth_session_of_month(sessions: Sequence[date], year: int, month: int, n: int) -> int | None:
    """Index of the n-th session of a calendar month (1-based), if the window holds it."""
    i = bisect_left(sessions, date(year, month, 1))
    j = i + n - 1
    if j < len(sessions) and (sessions[j].year, sessions[j].month) == (year, month):
        return j
    return None


def spring(day: date) -> bool:
    """Whether ``day`` lies in 2020-03-12..2020-04-30 (schedules set day by day)."""
    return SPRING[0] <= day <= SPRING[1]


def window_ops(index: OpsIndex, sample: str, *, big: bool, op_type: str = PURCHASE) -> pd.DataFrame:
    """Coupon operations of one type dated in the window, of size (>= USD 100m) or small-value.

    Twist sales (batch 40 mirror) are further limited to 2011-09-01..2012-12-31.
    """
    b = windows.window(sample)
    ops = index.ops
    inside = ops["day"].ge(b.start) & ops["day"].le(b.end) & ops["operationType"].eq(op_type)
    if op_type == SALE:
        inside &= ops["day"].ge(TWIST_SALES[0]) & ops["day"].le(TWIST_SALES[1])
    size = ops["size"].ge(BIG_OP_USD) if big else ops["size"].gt(0) & ops["size"].lt(BIG_OP_USD)
    return ops.loc[inside & size]


def edge_intents(
    v: Variant, data: WindowData, index: OpsIndex
) -> tuple[list[Intent], dict[str, int]]:
    """QEEDGE-1 intents (R8, R9)."""
    s = data.sessions
    drops: dict[str, int] = defaultdict(int)
    out: list[Intent] = []
    width = 2 if v.key == "S2" else 1
    for row in window_ops(index, data.sample, big=v.key != "P").itertuples():
        d = row.day
        i = session_at(s, d)
        if i is None or i == 0:
            drops["no_session" if i is None else "edge"] += 1
            continue
        near = [s[i - 1], d] + ([s[i + 1]] if i + 1 < len(s) else [d + timedelta(days=1)])
        blocked = index.ranges_near(near)
        prior = index.prior_excluded(d)
        for side, e in (("lo", row.lo), ("hi", row.hi)):
            years = (e - d).days / DAYS_PER_YEAR
            if years < EDGE_MIN_YEARS:
                drops["edge_too_short"] += 1
                continue
            tags = {side}
            if 15 <= years <= 25:
                tags.add("20y")
            if spring(d):
                tags.add("spring2020")
            out.append(
                Intent(
                    event=f"{row.operationId}|{side}",
                    cluster=d.isoformat(),
                    entry_idx=i - 1,
                    due_idx=i + v.horizon,
                    tags=frozenset(tags),
                    spec=EdgeSpec(
                        op_day=d, edge=e, side=side, blocked=blocked, prior_e=prior, width=width
                    ),
                )
            )
    return out, dict(drops)


def heavy_and_zero(rows: pd.DataFrame, book: AuctionBook, day: date) -> tuple[list[str], list[str]]:
    """H and Z sets of one operation (R10)."""
    inc = rows.loc[rows["inclusionIndicator"].eq("I")]
    cusips = [str(c) for c in inc["cusip"]]
    par = inc["par"].fillna(0.0).to_numpy(dtype=float)
    out = np.asarray([book.outstanding(c, day) for c in cusips])
    share = np.where(out > 0, par / np.where(out > 0, out, 1.0), np.nan)
    ranked = sorted(((-sh, c) for c, sh in zip(cusips, share, strict=True) if np.isfinite(sh)))
    top = math.ceil(len(cusips) / 3)
    heavy = [c for k, (neg, c) in enumerate(ranked) if k < top and -neg >= HEAVY_SHARE - 1e-12]
    zeros = [c for c, p in zip(cusips, par, strict=True) if p == 0]
    return heavy, zeros


def post_intents(
    v: Variant, data: WindowData, index: OpsIndex, book: AuctionBook
) -> tuple[list[Intent], dict[str, int]]:
    """QEPOST-1 intents, one per heavy CUSIP (R10, R11)."""
    s = data.sessions
    drops: dict[str, int] = defaultdict(int)
    out: list[Intent] = []
    by_op = {str(k): g for k, g in index.det.groupby("operationId", sort=False)}
    for row in window_ops(index, data.sample, big=True, op_type=v.op_type).itertuples():
        d = row.day
        i = session_at(s, d)
        if i is None:
            drops["no_session"] += 1
            continue
        rows = by_op.get(str(row.operationId))
        if rows is None:
            drops["no_details"] += 1
            continue
        heavy, zeros = heavy_and_zero(rows, book, d)
        if not heavy or not zeros:
            drops["no_heavy_or_zero"] += 1
            continue
        entry = i if row.close <= LATE_CLOSE else i + 1
        tags = {"spring2020"} if spring(d) else set()
        out.extend(
            Intent(
                event=str(row.operationId),
                cluster=d.isoformat(),
                entry_idx=entry,
                due_idx=i + v.horizon,
                tags=frozenset(tags | {f"heavy_n={len(heavy)}"}),
                spec=PostSpec(
                    op_day=d,
                    heavy=h,
                    zeros=tuple(zeros),
                    twin_only=v.key == "S1",
                    reverse=v.reverse,
                ),
            )
            for h in heavy
        )
    return out, dict(drops)


def strip_intents(
    v: Variant, data: WindowData, ns: pd.DataFrame
) -> tuple[list[Intent], dict[str, int]]:
    """STRIPNET-1 intents for every MSPD month whose entry and exit lie in the window (R13)."""
    s = data.sessions
    drops: dict[str, int] = defaultdict(int)
    out: list[Intent] = []
    first = pd.Period(s[0], freq="M") - 1
    last = pd.Period(s[-1], freq="M") - 1
    ns3 = ns + ns.shift(1) + ns.shift(2)
    signal = ns3 if v.key == "S2" else ns
    for month in pd.period_range(first, last, freq="M"):
        if month.end_time.date() > LAST_MSPD_MONTH or month not in signal.index:
            continue
        m1, m2 = month + 1, month + 2
        e = nth_session_of_month(s, m1.year, m1.month, STRIP_SESSION)
        x = nth_session_of_month(s, m2.year, m2.month, STRIP_SESSION)
        if e is None or x is None:
            drops["edge"] += 1
            continue
        row = signal.loc[month].dropna()
        cluster = str(month)
        mdate = month.end_time.date()
        if v.key == "S1":
            groups: dict[date, list[tuple[str, float]]] = defaultdict(list)
            for c, val in row.items():
                mat = data_maturity(data, str(c))
                if mat is not None:
                    groups[mat].append((str(c), float(val)))
            for mat, members in sorted(groups.items()):
                if len(members) < 2:
                    continue
                out.append(
                    Intent(
                        event=f"{cluster}|{mat.isoformat()}",
                        cluster=cluster,
                        entry_idx=e,
                        due_idx=x,
                        tags=frozenset({"twin"}),
                        spec=StripSpec(month=mdate, twins=tuple(sorted(members))),
                    )
                )
            continue
        for c, val in row.items():
            if abs(val) < STRIP_THRESHOLD - 1e-12:
                continue
            sign = 1 if val > 0 else -1
            out.append(
                Intent(
                    event=f"{cluster}|{c}",
                    cluster=cluster,
                    entry_idx=e,
                    due_idx=x,
                    tags=frozenset({"long" if sign > 0 else "short"}),
                    spec=StripSpec(
                        month=mdate,
                        cusip=str(c),
                        sign=sign,
                        signal=float(val),
                        mode="duration" if v.key == "H1dur" else "maturity",
                    ),
                )
            )
    return out, dict(drops)


_MATURITY: dict[str, date | None] = {}


def data_maturity(data: WindowData, cusip: str) -> date | None:
    """Maturity of a CUSIP from the window's FedInvest marks (None if never quoted)."""
    if cusip not in _MATURITY:
        m = data.marks.get(cusip)
        _MATURITY[cusip] = None if m is None or m.empty else m["maturity"].iloc[0]
    return _MATURITY[cusip]


# --------------------------------------------------------------------------------- statistics


def t_stat(x: FloatArray) -> float:
    """Return mean / (sd / sqrt(n)), NaN when undefined."""
    if x.size < 2:
        return math.nan
    sd = float(np.std(x, ddof=1))
    return float(np.mean(x)) / (sd / math.sqrt(x.size)) if sd > 0 else math.nan


def cluster_t(values: FloatArray, groups: Sequence[object]) -> float:
    """CR1 cluster-robust t of the mean of ``values`` clustered by ``groups``."""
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
    """Equal-weight event means, one row per event, with its cluster and entry year."""
    frame = pd.DataFrame(
        {
            "event": [t.event for t in trades],
            "cluster": [t.cluster for t in trades],
            "year": [t.entry.year for t in trades],
            "gross_gc": [t.gross_gc for t in trades],
            "gross_fee": [t.gross_fee for t in trades],
            "fee": [t.fee for t in trades],
            "cost": [t.cost for t in trades],
            "net_gc": [t.net_gc for t in trades],
            "net_fee": [t.net_fee for t in trades],
        }
    )
    grouped = frame.groupby("event", sort=False)
    table = grouped[["gross_gc", "gross_fee", "fee", "cost", "net_gc", "net_fee"]].mean()
    return table.assign(
        cluster=grouped["cluster"].first(),
        year=grouped["year"].min(),
        trades=grouped.size(),
    )


def weights_for(trades: Sequence[Trade], weighting: str) -> list[float]:
    """Daily-series weight of each trade (R8, R10, R13)."""
    if weighting == "sum":
        return [1.0] * len(trades)
    key: Callable[[Trade], str] = (
        (lambda t: t.event) if weighting == "event" else (lambda t: t.cluster)
    )
    counts: dict[str, int] = defaultdict(int)
    for t in trades:
        counts[key(t)] += 1
    return [1.0 / counts[key(t)] for t in trades]


def daily_series(
    trades: Sequence[Trade], sessions: Sequence[date], weighting: str, extra_cost: float = 0.0
) -> pd.Series:
    """Daily fee-net P&L on every window session (zero when flat)."""
    out = dict.fromkeys(sessions, 0.0)
    for t, w in zip(trades, weights_for(trades, weighting), strict=True):
        for day, value in t.daily.items():
            out[day] += w * value
        out[t.entry] -= w * extra_cost * t.cost_days[0]
        out[t.exit] -= w * extra_cost * t.cost_days[1]
    return pd.Series(out)


def year_shares(daily: pd.Series) -> dict[str, float]:
    """Each calendar year's share of the window's daily net (NaN when the total is not positive)."""
    total = float(daily.sum())
    by_year = daily.groupby([d.year for d in daily.index]).sum()
    return {str(y): float(v / total) if total > 0 else math.nan for y, v in by_year.items()}


def eom_daily(data: WindowData) -> pd.Series:
    """Daily P&L of the cash EOM-1 proxy (R19), bp per unit DV01."""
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
        path, _, _, _ = leg_path(data, cusip, days)
        for d, v in zip(days, np.diff(np.r_[0.0, path]), strict=True):
            out[d] += float(v)
    return pd.Series(out)


def subset_stats(trades: Sequence[Trade], keep: Callable[[Trade], bool]) -> Json:
    """Events, net per event and CR1 t of a subset of trades."""
    sel = [t for t in trades if keep(t)]
    if not sel:
        return {"events": 0}
    table = event_table(sel)
    net = table["net_fee"].to_numpy(dtype=float)
    return {
        "events": len(table),
        "dates": int(table["cluster"].nunique()),
        "gross_bp_per_event": float(table["gross_fee"].mean()),
        "net_bp_per_event": float(net.mean()),
        "net_t_date_cr1": cluster_t(net, list(table["cluster"])),
    }


def summarize(
    trades: Sequence[Trade],
    delayed: Sequence[Trade],
    drops: Mapping[str, int],
    data: WindowData,
    eom: pd.Series,
    weighting: str,
) -> Json:
    """Every reported statistic of one variant in one window (R19)."""
    if not trades:
        return {"events": 0, "trades": 0, "dates": 0, "drops": dict(drops)}
    table = event_table(trades)
    net = table["net_fee"].to_numpy(dtype=float)
    clusters = list(table["cluster"])
    cmeans = table.groupby("cluster")["net_fee"].mean().to_numpy(dtype=float)
    ranked = np.sort(net)[::-1]
    total = float(net.sum())
    daily = daily_series(trades, data.sessions, weighting)
    stress = daily_series(trades, data.sessions, weighting, extra_cost=1.0)
    inf = se_floor(daily.to_numpy(dtype=float))
    inf2 = se_floor(stress.to_numpy(dtype=float))
    best5 = daily.sort_values(ascending=False).index[:5]
    shares = year_shares(daily)
    by_year: dict[str, Json] = {}
    for year, block in table.groupby("year"):
        by_year[str(year)] = {
            "events": len(block),
            "net_bp_per_event": float(block["net_fee"].mean()),
            "gross_bp_per_event": float(block["gross_fee"].mean()),
        }
    for year, share in shares.items():
        entry = by_year.setdefault(year, {"events": 0})
        entry["daily_share_of_net"] = share
        entry["daily_net_sum_bp"] = float(daily[[d.year == int(year) for d in daily.index]].sum())
    stressed = net - table["cost"].to_numpy(dtype=float)
    d_table = event_table(delayed) if delayed else None
    d_net = (
        d_table["net_fee"].to_numpy(dtype=float) if d_table is not None else np.asarray([], float)
    )
    active = daily.ne(0) & eom.ne(0)
    return {
        "events": len(table),
        "trades": len(trades),
        "dates": len(set(clusters)),
        "first_entry": str(min(t.entry for t in trades)),
        "last_entry": str(max(t.entry for t in trades)),
        "drops": dict(drops),
        "forced_exits": sum(t.forced for t in trades),
        "gross_gc_bp_per_event": float(table["gross_gc"].mean()),
        "gross_bp_per_event": float(table["gross_fee"].mean()),
        "gross_t_date_cr1": cluster_t(table["gross_fee"].to_numpy(dtype=float), clusters),
        "fee_bp_per_event": float(table["fee"].mean()),
        "short_listed_share": float(np.mean([t.listed for t in trades])),
        "net_bp_per_event": float(net.mean()),
        "net_sd_bp": float(np.std(net, ddof=1)) if net.size > 1 else math.nan,
        "net_t_date_cr1": cluster_t(net, clusters),
        "net_t_cluster_means": t_stat(cmeans),
        "net_gc_bp_per_event": float(table["net_gc"].mean()),
        "net_gc_t_date_cr1": cluster_t(table["net_gc"].to_numpy(dtype=float), clusters),
        "gross_over_round_trip": float(table["gross_fee"].mean() / table["cost"].mean()),
        "net_2x_cost_bp_per_event": float(stressed.mean()),
        "net_2x_cost_t_date_cr1": cluster_t(stressed, clusters),
        "net_2x_cost_floored_daily_t": inf2.t,
        "top5_share": float(ranked[:5].sum() / total) if total > 0 else math.nan,
        "net_ex_best5_events_bp": float(ranked[5:].mean()) if ranked.size > 5 else math.nan,
        "positive_event_share": float((net > 0).mean()),
        "daily_net_mean_bp": inf.mean_bp,
        "floored_daily_t": inf.t,
        "daily_mean_ex_best5_days_bp": float(daily.drop(best5).mean()),
        "max_year_share": max(shares.values()) if shares else math.nan,
        "by_year": by_year,
        "delay_events": int(d_net.size),
        "delay_net_bp_per_event": float(d_net.mean()) if d_net.size else math.nan,
        "delay_net_t_date_cr1": cluster_t(d_net, list(d_table["cluster"]))
        if d_table is not None
        else math.nan,
        "eom_corr_all_days": float(daily.corr(eom)),
        "eom_corr_joint_days": float(daily[active].corr(eom[active]))
        if int(active.sum()) > 2
        else math.nan,
        "eom_joint_days": int(active.sum()),
    }


def l0_gates(dev: Json) -> Json:
    """Batch 18 section 5 gates on development (R21)."""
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
    under = int(str(dev.get("events", 0))) < MIN_EVENTS
    return {
        **gates,
        "years_positive": positive,
        "underpowered": under,
        "gates_met": met,
        "l0_pass": met and not under,
    }


def book_checks(dev: Json, val: Json, rec: Json, *, needs_recent: bool) -> Json:
    """Batch 16 admission plus batch 31's recent rule where it applies (R22)."""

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
    }
    recent = f(rec, "net_bp_per_event") > 0
    out: Json = {**checks, "recent_net_gt_0": recent}
    if needs_recent:
        out["book_candidate"] = all(checks.values()) and recent
    else:
        out["conditional_sleeve_candidate"] = all(checks.values())
        out["book_candidate"] = False
    return out


def holm(pvals: Mapping[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values."""
    out: dict[str, float] = {}
    running = 0.0
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    for i, (name, p) in enumerate(items):
        running = max(running, min(1.0, p * (len(items) - i)))
        out[name] = running
    return out


# -------------------------------------------------------------------------------- diagnostics


def event_path(trades: Sequence[Trade], data: WindowData, offsets: Sequence[int]) -> Json:
    """Mean cumulative gross (fee version) from entry to the session d+k, k in ``offsets``.

    d is the operation day (the cluster); events average their trades first.
    """
    out: Json = {}
    for k in offsets:
        per_event: dict[str, list[float]] = defaultdict(list)
        for t in trades:
            d_idx = data.pos[date.fromisoformat(t.cluster)]
            v = t.path.get(d_idx + k)
            if v is not None:
                per_event[t.event].append(v)
        vals = np.asarray([np.mean(v) for v in per_event.values()], dtype=float)
        out[f"d+{k}"] = {
            "events": int(vals.size),
            "gross_bp": float(vals.mean()) if vals.size else math.nan,
            "t": t_stat(vals),
        }
    return out


def edge_reports(trades: Sequence[Trade], index: OpsIndex) -> Json:
    """QEEDGE-1 subsets and ex-post purchase facts (R9)."""
    bought_in = listed_out = 0
    for t in trades:
        d = date.fromisoformat(t.cluster)
        bought = index.bought_on(d)
        listed = index.listed_on(d)
        bought_in += any(p.cusip in bought for p in t.legs if p.sign > 0)
        listed_out += any(p.cusip in listed for p in t.legs if p.sign < 0)
    n = len(trades)
    return {
        "without_spring2020": subset_stats(trades, lambda t: "spring2020" not in t.tags),
        "spring2020_only": subset_stats(trades, lambda t: "spring2020" in t.tags),
        "edge_20y": subset_stats(trades, lambda t: "20y" in t.tags),
        "edge_not_20y": subset_stats(trades, lambda t: "20y" not in t.tags),
        "lower_edges": subset_stats(trades, lambda t: "lo" in t.tags),
        "upper_edges": subset_stats(trades, lambda t: "hi" in t.tags),
        "share_inside_leg_bought_on_d": bought_in / n if n else math.nan,
        "share_outside_leg_listed_on_d": listed_out / n if n else math.nan,
    }


def duration_gap(trades: Sequence[Trade], data: WindowData) -> float:
    """Mean DV01-weighted duration of the long side minus the short side at entry (S2)."""
    gaps = []
    for t in trades:
        dur = {p.cusip: float(data.marks[p.cusip].loc[t.entry, "mod_duration"]) for p in t.legs}
        long = sum(p.share * dur[p.cusip] for p in t.legs if p.sign > 0)
        short = sum(p.share * dur[p.cusip] for p in t.legs if p.sign < 0)
        gaps.append(long - short)
    return float(np.mean(gaps)) if gaps else math.nan


def survey_residuals(data: WindowData, book: AuctionBook, day: date) -> dict[str, float] | None:
    """NSS residuals (bp, positive = cheap) of the survey on ``day`` (R12)."""
    q = data.survey.get(day)
    if q is None or q.empty:
        return None
    years = curve.remaining_years(list(q["maturity"]), [day] * len(q))
    otr = book.on_the_runs(day)
    keep = (years >= 1.5) & (years <= 30) & ~q["cusip"].isin(otr).to_numpy()
    keep &= np.isfinite(q["buy_duration"].to_numpy(dtype=float))
    cross = q.loc[keep]
    yrs = years[keep]
    frame = pd.DataFrame(
        {
            "maturity_years": yrs,
            "yield_pct": cross["buy_yield"].to_numpy(dtype=float),
            "dirty_px": cross["buy_dirty"].to_numpy(dtype=float),
            "mod_duration": cross["buy_duration"].to_numpy(dtype=float),
            "dv01_usd_per_100": cross["buy_dv01"].to_numpy(dtype=float),
            "root": np.asarray(curve.HEDGE_ROOTS)[
                np.searchsorted(curve.HEDGE_CUTS, yrs, side="right")
            ],
            "maturity": pd.DatetimeIndex(pd.to_datetime(cross["maturity"])).to_numpy(),
            "settle": pd.DatetimeIndex(pd.to_datetime(cross["settle"])).to_numpy(),
            "coupon_pct": cross["coupon_pct"].to_numpy(dtype=float),
        }
    )
    try:
        _, resid = curve.fit_nss(frame.reset_index(drop=True))
    except ValueError:
        return None
    return dict(zip(cross["cusip"].astype(str), np.asarray(resid, dtype=float), strict=True))


def cres_control(trades: Sequence[Trade], data: WindowData, book: AuctionBook) -> Json:
    """OLS of pair net on the entry residual spread r_h - r_z, t clustered by d (R12)."""
    fits: dict[date, dict[str, float] | None] = {}
    x: list[float] = []
    y: list[float] = []
    g: list[str] = []
    for t in trades:
        if t.entry not in fits:
            fits[t.entry] = survey_residuals(data, book, t.entry)
        res = fits[t.entry]
        h = next(p.cusip for p in t.legs if p.sign > 0)
        z = next(p.cusip for p in t.legs if p.sign < 0)
        if res is None or h not in res or z not in res:
            continue
        x.append(res[h] - res[z])
        y.append(t.net_fee)
        g.append(t.cluster)
    if len(x) < 10:
        return {"pairs": len(x)}
    xa, ya = np.asarray(x), np.asarray(y)
    design = np.column_stack([np.ones_like(xa), xa])
    beta, *_ = np.linalg.lstsq(design, ya, rcond=None)
    resid = ya - design @ beta
    bread = np.linalg.inv(design.T @ design)
    keys = pd.Index(g)
    meat = np.zeros((2, 2))
    for key in keys.unique():
        sel = np.asarray(keys == key, dtype=bool)
        s = design[sel].T @ resid[sel]
        meat += np.outer(s, s)
    n_g = keys.nunique()
    n, k = len(xa), 2
    scale = n_g / (n_g - 1) * (n - 1) / (n - k)
    cov = scale * bread @ meat @ bread
    se = np.sqrt(np.diag(cov))
    return {
        "pairs": len(x),
        "dates": int(n_g),
        "mean_spread_bp": float(xa.mean()),
        "intercept_bp": float(beta[0]),
        "intercept_t": float(beta[0] / se[0]),
        "slope_per_bp": float(beta[1]),
        "slope_t": float(beta[1] / se[1]),
        "net_bp_per_pair": float(ya.mean()),
    }


def strip_flow_diagnostics(ns: pd.DataFrame) -> Json:
    """Month-to-month persistence of NS (flow only, no price), by window (R14)."""
    out: Json = {}
    for sample in SAMPLES:
        b = windows.window(sample)
        months = [
            m
            for m in ns.index
            if b.start <= m.start_time.date() <= b.end and m.end_time.date() <= LAST_MSPD_MONTH
        ]
        corrs: list[float] = []
        persist: list[float] = []
        for m in months:
            cur, prev = ns.loc[m], ns.loc[m - 1]
            both = cur.notna() & prev.notna()
            if int(both.sum()) > 10:
                corrs.append(float(cur[both].corr(prev[both])))
            sig_prev = prev.abs() >= STRIP_THRESHOLD
            if int(sig_prev.sum()) > 0:
                same = (np.sign(cur[sig_prev]) == np.sign(prev[sig_prev])) & (
                    cur[sig_prev].abs() >= STRIP_THRESHOLD
                )
                persist.append(float(same.mean()))
        out[sample] = {
            "months": len(months),
            "mean_xs_corr_ns_m_vs_m1": float(np.nanmean(corrs)) if corrs else math.nan,
            "share_signal_repeats_same_sign": float(np.mean(persist)) if persist else math.nan,
        }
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
    ("dates", "count"),
    ("gross_bp_per_event", "bp"),
    ("net_bp_per_event", "bp"),
    ("net_t_date_cr1", "t"),
    ("floored_daily_t", "t"),
    ("net_gc_bp_per_event", "bp"),
    ("net_2x_cost_bp_per_event", "bp"),
    ("delay_net_bp_per_event", "bp"),
    ("top5_share", "ratio"),
    ("gross_over_round_trip", "ratio"),
    ("eom_corr_all_days", "corr"),
)


@cache
def code_hash() -> str:
    """sha256 of this script."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def trial_rows(results: Mapping[str, Json], paths: Mapping[str, Json]) -> list[Json]:
    """trials.jsonl rows (pre-sample); non-finite values are skipped (no nulls)."""
    rows: list[Json] = []
    note = "L0 batch 40 screen B (Claude); SOMA-fee version; rulings in claude/b40b/REPORT.md"

    def row(
        cid: str, sample: str, metric: str, value: float, unit: str, n: int, extra: str
    ) -> Json:
        return {
            "candidate_id": cid,
            "run_id": RUN_ID,
            "sample": sample,
            "metric": metric,
            "value": float(value),
            "unit": unit,
            "n_obs": int(n),
            "cost_id": COST_ID,
            "code": code_hash(),
            "status": "ok",
            "note": f"{note}{extra}",
        }

    for v in VARIANTS:
        if v.role == "path":
            continue
        extra = {
            "check": "; original direction, reported beside (gross = minus QEPOST-1R gross)",
            "mirror": "; Twist sales 2011-09..2012-12 mirror, sign flipped, reported beside",
        }.get(v.role, "")
        block = results[v.candidate_id]
        for sample in SAMPLES:
            stats = block[sample]
            assert isinstance(stats, dict)
            n = int(stats["events"])
            for metric, unit in TRIAL_METRICS:
                value = stats.get(metric)
                if isinstance(value, int | float) and math.isfinite(float(value)):
                    rows.append(row(v.candidate_id, sample, metric, float(value), unit, n, extra))
            if v.role != "registered":
                continue
            verdict = block["pass_rule"]
            assert isinstance(verdict, dict)
            rows.extend(
                row(
                    v.candidate_id,
                    sample,
                    key,
                    float(verdict[key]),
                    "count" if key == "years_positive" else "pass",
                    n,
                    "; pass rule items 1-4 of batch 40 (item 5 needs screen A)"
                    if key == "screen_pass"
                    else "; calendar years with daily net > 0",
                )
                for key in ("years_positive", "screen_pass")
            )
    for cid, block in paths.items():
        for sample, path in block.items():
            assert isinstance(path, dict)
            for k, stats in path.items():
                assert isinstance(stats, dict)
                value = stats.get("gross_bp")
                if isinstance(value, float) and math.isfinite(value):
                    rows.append(
                        row(
                            cid,
                            sample,
                            f"gross_path_{k.replace('+', 'p')}_bp",
                            value,
                            "bp",
                            int(stats["events"]),
                            "; path report (not a candidate)",
                        )
                    )
    return rows


def run_window(
    data: WindowData,
    book: AuctionBook,
    index: OpsIndex,
    ns: pd.DataFrame,
    costs: OrderCosts,
    variants: Sequence[Variant] = VARIANTS,
    eom: pd.Series | None = None,
) -> tuple[dict[str, Json], dict[str, list[Trade]], dict[str, pd.Series]]:
    """Simulate every variant in one window."""
    if eom is None:
        eom = eom_daily(data)
    stats: dict[str, Json] = {}
    kept: dict[str, list[Trade]] = {}
    series: dict[str, pd.Series] = {}
    for v in variants:
        if v.card == "QEEDGE-1":
            intents, drops = edge_intents(v, data, index)
        elif v.card == "QEPOST-1":
            intents, drops = post_intents(v, data, index, book)
        else:
            intents, drops = strip_intents(v, data, ns)
        trades: list[Trade] = []
        delayed: list[Trade] = []
        seen: set[tuple[str, tuple[Pos, ...]]] = set()
        for intent in intents:
            res = simulate(data, book, intent, costs)
            if isinstance(res, str):
                drops[res] = drops.get(res, 0) + 1
                continue
            key = (res.cluster, res.legs)
            if v.card == "QEEDGE-1" and key in seen:
                drops["duplicate_pair"] = drops.get("duplicate_pair", 0) + 1
                continue
            seen.add(key)
            trades.append(res)
            if v.role != "path":
                late = simulate(data, book, intent, costs, shift=1)
                if not isinstance(late, str):
                    delayed.append(late)
        stats[v.candidate_id] = summarize(trades, delayed, drops, data, eom, v.weighting)
        kept[v.candidate_id] = trades
        if trades:
            series[v.candidate_id] = daily_series(trades, data.sessions, v.weighting)
        block = stats[v.candidate_id]
        print(
            f"{data.sample:11s} {v.candidate_id:26s} ev {block['events']} dates {block['dates']}",
            flush=True,
        )
    return stats, kept, series


# ---------------------------------------------------------------------------- batch 40 stages


def pass_rule(stats: Json, card: str) -> Json:
    """Batch 40 pass-rule items 1-4 for one screen (item 5, sign agreement, needs screen A)."""
    years = stats.get("by_year", {})
    assert isinstance(years, dict)
    span = QE_YEARS if card == "QEPOST-1" else ALL_YEARS
    need = 3 if card == "QEPOST-1" else 5
    yearly = {y: float(years.get(y, {}).get("daily_net_sum_bp", 0.0)) for y in span}
    positive = sum(1 for v in yearly.values() if v > 0)

    def f(key: str) -> float:
        v = stats.get(key, math.nan)
        return float(v) if isinstance(v, int | float) else math.nan

    items = {
        "1_net_per_event_gt_0": f("net_bp_per_event") > 0,
        "2_floored_daily_t_ge_2": f("floored_daily_t") >= 2.0,
        f"3_years_positive_ge_{need}_of_{len(span)}": positive >= need,
        "4a_net_2x_cost_gt_0": f("net_2x_cost_bp_per_event") > 0,
        "4b_delay_net_gt_0": f("delay_net_bp_per_event") > 0,
    }
    return {
        **items,
        "years_positive": positive,
        "years_counted": list(span),
        "daily_net_sum_bp_by_year": yearly,
        "screen_pass": all(items.values()),
        "5_screens_agree_in_sign": "needs screen A (claude/b40a)",
    }


def negation_check(rev: Sequence[Trade], orig: Sequence[Trade]) -> Json:
    """Check trade by trade that the reversed gross is minus the original gross.

    Gross is the GC version before the SOMA fee and costs; legs must be identical with opposite
    signs, and costs identical.
    """
    if len(rev) != len(orig):
        return {"aligned": False, "trades_reversed": len(rev), "trades_original": len(orig)}
    same_legs = all(
        tuple((p.cusip, -p.sign, p.share) for p in a.legs)
        == tuple((p.cusip, p.sign, p.share) for p in b.legs)
        and (a.event, a.entry, a.exit) == (b.event, b.entry, b.exit)
        for a, b in zip(rev, orig, strict=True)
    )
    g_rev = np.asarray([t.gross_gc for t in rev], dtype=float)
    g_orig = np.asarray([t.gross_gc for t in orig], dtype=float)
    cost_gap = max((abs(a.cost - b.cost) for a, b in zip(rev, orig, strict=True)), default=0.0)
    rt, ot = event_table(rev), event_table(orig)
    return {
        "aligned": True,
        "trades": len(rev),
        "events": len(rt),
        "same_legs_opposite_sign": bool(same_legs),
        "max_abs_trade_gross_sum_bp": float(np.max(np.abs(g_rev + g_orig))) if g_rev.size else 0.0,
        "event_gross_gc_reversed_bp": float(rt["gross_gc"].mean()),
        "event_gross_gc_original_bp": float(ot["gross_gc"].mean()),
        "event_fee_reversed_bp": float(rt["fee"].mean()),
        "event_fee_original_bp": float(ot["fee"].mean()),
        "max_abs_cost_gap_bp": float(cost_gap),
        "passed": bool(same_legs) and bool(np.allclose(g_rev, -g_orig, rtol=0, atol=1e-9)),
    }


def long_marks(data: WindowData) -> pd.DataFrame:
    """The window's per-CUSIP marks as one long table (date, cusip, maturity, duration, has_eod)."""
    return pd.concat(
        [
            m.reset_index(names="date")
            .assign(cusip=c)
            .loc[:, ["date", "cusip", "maturity", "mod_duration", "has_eod"]]
            for c, m in data.marks.items()
        ],
        ignore_index=True,
    )


def ctd_proxy_coverage(data: WindowData, terms: Mapping[str, tuple[str, float]]) -> Json:
    """Share of basis/v1 front and next CTDs (development) that the G1 proxy contains."""
    basis = dated.read_survey_basis(sample=data.sample)
    rows = basis.loc[
        basis["contract_position"].isin(("front", "next")) & basis["ctd_cusip"].notna(),
        ["session_date", "root", "ctd_cusip"],
    ].drop_duplicates()
    out: Json = {
        "roots": list(PROXY_ROOTS),
        "z3n_rows_ignored": int(rows["root"].eq("Z3N").sum()),
    }
    rows = rows.loc[rows["root"].isin(PROXY_ROOTS)]
    by_day: dict[date, set[str]] = defaultdict(set)
    for d, c in zip(pd.DatetimeIndex(rows["session_date"]).date, rows["ctd_cusip"], strict=True):
        by_day[d].add(str(c))
    marks = long_marks(data)
    has = marks.loc[marks["has_eod"].to_numpy(dtype=bool)]
    per_day = dict(iter(has.groupby("date", sort=False)))
    for k in (1, 2):
        looked = ctd_proxy_sets(marks, data.sessions, terms, k)
        hits = hits_look = total = 0
        sizes: list[int] = []
        for d, actual in by_day.items():
            if d not in looked:
                continue
            day_set = ctd_proxy_day(per_day[d], d, terms, k) if d in per_day else frozenset()
            hits += len(actual & day_set)
            hits_look += len(actual & looked[d])
            total += len(actual)
            sizes.append(len(looked[d]))
        out[f"k{k}"] = {
            "actual_ctd_rows": total,
            "share_in_proxy_same_day": hits / total if total else math.nan,
            "share_in_proxy_with_4_session_lookback": hits_look / total if total else math.nan,
            "median_proxy_set_size_with_lookback": float(np.median(sizes)) if sizes else math.nan,
        }
    actual_look = [len(v) for v in data.ctd.values()]
    out["median_basis_set_size_with_lookback"] = float(np.median(actual_look))
    return out


B35B_RESULTS: Final = OUT.parent / "b35b" / "results.json"
REV_ID: Final = "QEPOST-1R/H1/b40b"
ORIG_ID: Final = "QEPOST-1/H1orig/b40b"
PATH_ID: Final = "QEPOST-1R/PATH/b40b"
STRIP_ID: Final = "STRIPNET-1/S1/b40b"


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Window-independent inputs: costs, auction book, operations, net stripping, master terms."""

    costs: OrderCosts
    book: AuctionBook
    index: OpsIndex
    ns: pd.DataFrame
    terms: Mapping[str, tuple[str, float]]


def common_inputs() -> Inputs:
    """Read the sealed-filtered window-independent inputs."""
    securities = cash.securities()
    ops, det = read_operations()
    return Inputs(
        costs=OrderCosts(models=desk_cost.load()),
        book=build_book(cash.auctions(), securities),
        index=build_ops_index(ops, det),
        ns=net_stripping(read_mspd()),
        terms=note_terms(securities),
    )


def read_results() -> Json:
    """The current results.json (empty when absent)."""
    path = OUT / "results.json"
    if not path.exists():
        return {}
    payload = json.loads(path.read_text())
    assert isinstance(payload, dict)
    return payload


def write_results(payload: Json) -> None:
    """Write results.json (non-finite values as null)."""
    (OUT / "results.json").write_text(json.dumps(clean(payload), indent=2) + "\n")


def diagnostics_for(kept: Mapping[str, list[Trade]], data: WindowData, book: AuctionBook) -> Json:
    """Reported-beside items of QEPOST-1R: negation check, CRES control both ways, path."""
    rev, orig = kept.get(REV_ID, []), kept.get(ORIG_ID, [])
    return {
        "negation_check": negation_check(rev, orig),
        "cres_control_reversed": cres_control(rev, data, book) if rev else {},
        "cres_control_original": cres_control(orig, data, book) if orig else {},
        "path_reversed": event_path(kept.get(PATH_ID, []), data, tuple(range(1, 21))),
    }


def stage_check() -> None:
    """Development window only (read in batch 35): negation check, reproduction, CTD proxy."""
    payload = read_results()
    if payload.get("stage") in {"gaps", "presample_started", "presample"}:
        msg = "the check stage already ran; later stages exist"
        raise SystemExit(msg)
    inp = common_inputs()
    data = load_window(CHECK_SAMPLE)
    _MATURITY.clear()
    flat = pd.Series(0.0, index=list(data.sessions))
    stats, kept, _ = run_window(data, inp.book, inp.index, inp.ns, inp.costs, VARIANTS, flat)
    b35 = json.loads(B35B_RESULTS.read_text())["results"]["QEPOST-1/H1/d_to_d5"]["development"]
    mine = stats[ORIG_ID]
    reproduce = {
        key: {"b35b": b35.get(key), "b40b_original": mine.get(key)}
        for key in ("events", "trades", "dates", "gross_bp_per_event", "net_bp_per_event")
    }
    same = all(
        isinstance(v["b35b"], int | float)
        and isinstance(v["b40b_original"], int | float)
        and math.isclose(float(v["b35b"]), float(v["b40b_original"]), abs_tol=1e-9)
        for v in reproduce.values()
    )
    diag = diagnostics_for(kept, data, inp.book)
    neg = diag["negation_check"]
    assert isinstance(neg, dict)
    check = {
        "sample": CHECK_SAMPLE,
        "reproduces_b35b_qepost_h1": same,
        "reproduction": reproduce,
        "negation_check": neg,
        "reversed_development_stats": {
            k: stats[REV_ID].get(k)
            for k in (
                "events",
                "gross_gc_bp_per_event",
                "gross_bp_per_event",
                "fee_bp_per_event",
                "net_bp_per_event",
                "floored_daily_t",
            )
        },
        "ctd_proxy_coverage": ctd_proxy_coverage(data, inp.terms),
        "dry_run_events": {cid: s.get("events") for cid, s in stats.items()},
        "dry_run_cres_pairs_reversed": diag["cres_control_reversed"],
        "passed": bool(neg.get("passed")) and same,
    }
    write_results(
        {
            "run_id": RUN_ID,
            "stage": "check",
            "rulings_b35": list(RULINGS),
            "rulings_b40": list(RULINGS_B40),
            "development_check": check,
        }
    )
    print(json.dumps(clean(check), indent=2))


def selection_counts(
    v: Variant, data: WindowData, inp: Inputs
) -> tuple[dict[str, int], dict[str, int], dict[str, int]]:
    """Intent drops, entry-leg selection outcomes and intents by year, without any P&L."""
    if v.card == "QEPOST-1":
        intents, drops = post_intents(v, data, inp.index, inp.book)
    else:
        intents, drops = strip_intents(v, data, inp.ns)
    outcome: dict[str, int] = defaultdict(int)
    by_year: dict[str, int] = defaultdict(int)
    s = data.sessions
    for intent in intents:
        by_year[intent.cluster[:4]] += 1
        e, due = intent.entry_idx, intent.due_idx
        if e >= len(s) or due >= len(s):
            outcome["edge"] += 1
        elif s[e] in data.early:
            outcome["early_close_entry"] += 1
        else:
            legs = select(intent, data, inp.book, e, due)
            outcome[legs if isinstance(legs, str) else "selected"] += 1
    return dict(drops), dict(outcome), dict(sorted(by_year.items()))


def stage_gaps() -> None:
    """Load the pre-sample and count events and selections; no P&L is computed."""
    payload = read_results()
    check = payload.get("development_check")
    if payload.get("stage") != "check" or not isinstance(check, dict) or not check.get("passed"):
        msg = "run the check stage first (and it must pass)"
        raise SystemExit(msg)
    inp = common_inputs()
    data = load_window("presample", inp.terms)
    _MATURITY.clear()
    sizes = [len(v) for v in data.ctd.values()]
    held_early = sorted(d for d in data.early if d in data.pos)
    gaps: Json = {
        "sessions": len(data.sessions),
        "first_session": str(data.sessions[0]),
        "last_session": str(data.sessions[-1]),
        "early_closes_held": [str(d) for d in held_early],
        "ctd_proxy_median_set_size": float(np.median(sizes)),
        "ctd_proxy_k": CTD_PROXY_K,
        "soma_fee_cusips": sum(1 for k in data.fee_cum if not k.startswith("listed:")),
        **{f"last_{k}_date": str(v) for k, v in data.last_dates.items()},
    }
    for v in VARIANTS:
        if v.role == "path":
            continue
        drops, outcome, by_year = selection_counts(v, data, inp)
        gaps[v.candidate_id] = {
            "intent_drops": drops,
            "entry_selection": outcome,
            "intents_by_year": by_year,
        }
    payload["stage"] = "gaps"
    payload["rulings_b40"] = list(RULINGS_B40)
    payload["presample_gaps"] = gaps
    write_results(payload)
    print(json.dumps(clean(gaps), indent=2))


def stage_presample() -> None:
    """The one pre-registered run on 2011-07-01..2017-12-29 (refuses a second run)."""
    payload = read_results()
    if payload.get("stage") != "gaps":
        msg = f"presample needs stage 'gaps' (found {payload.get('stage')!r}); no second run"
        raise SystemExit(msg)
    payload["stage"] = "presample_started"
    write_results(payload)
    inp = common_inputs()
    data = load_window("presample", inp.terms)
    _MATURITY.clear()
    eom_note = "ok"
    try:
        eom = eom_daily(data)
    except (ValueError, KeyError, IndexError) as e:
        eom = pd.Series(math.nan, index=list(data.sessions))
        eom_note = f"EOM proxy failed ({type(e).__name__}); its correlation is not reported"
    stats, kept, series = run_window(data, inp.book, inp.index, inp.ns, inp.costs, VARIANTS, eom)
    results: dict[str, Json] = {}
    for v in VARIANTS:
        block: Json = {"presample": stats[v.candidate_id], "role": v.role}
        if v.decides:
            block["pass_rule"] = pass_rule(stats[v.candidate_id], v.card)
        results[v.candidate_id] = block
    diag = diagnostics_for(kept, data, inp.book)
    paths = {REV_ID: {"presample": diag["path_reversed"]}}
    corr = (
        float(series[REV_ID].corr(series[STRIP_ID]))
        if REV_ID in series and STRIP_ID in series
        else math.nan
    )
    payload.update(
        {
            "stage": "presample",
            "cost_id": COST_ID,
            "cards": list(CARDS),
            "code_sha256": code_hash(),
            "decision_variants": list(DECIDING),
            "provenance": {
                "presample": {
                    "sessions": len(data.sessions),
                    "first_session": str(data.sessions[0]),
                    "last_session": str(data.sessions[-1]),
                    **{f"last_{k}_date": str(v) for k, v in data.last_dates.items()},
                }
            },
            "eom_proxy": eom_note,
            "strip_flow_diagnostics": strip_flow_diagnostics(inp.ns),
            "diagnostics": {"presample": {"QEPOST-1R": diag}},
            "decision_daily_correlation": corr,
            "results": {k: v for k, v in results.items() if k != PATH_ID},
        }
    )
    write_results(payload)
    rows = trial_rows(results, paths)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(clean(r)) + "\n" for r in rows))
    for cid in (*DECIDING, ORIG_ID, "QEPOST-1R/TWIST/b40b"):
        s = stats[cid]
        verdict = results[cid].get("pass_rule", {})
        assert isinstance(verdict, dict)
        print(
            f"{cid:22s} ev {s['events']} net {s.get('net_bp_per_event', math.nan):+.3f} "
            f"ft {s.get('floored_daily_t', math.nan):+.2f} "
            f"x2 {s.get('net_2x_cost_bp_per_event', math.nan):+.3f} "
            f"delay {s.get('delay_net_bp_per_event', math.nan):+.3f} "
            f"yrs+ {verdict.get('years_positive')} pass {verdict.get('screen_pass')}"
        )


def main() -> None:
    """Dispatch one stage: check | gaps | presample."""
    stages: dict[str, Callable[[], None]] = {
        "check": stage_check,
        "gaps": stage_gaps,
        "presample": stage_presample,
    }
    if len(sys.argv) != 2 or sys.argv[1] not in stages:
        msg = "usage: run_b40b.py check | gaps | presample"
        raise SystemExit(msg)
    stages[sys.argv[1]]()


if __name__ == "__main__":
    main()
