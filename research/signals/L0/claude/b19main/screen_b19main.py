"""L0 batch 19 main screen (Claude): C0, B1 LBASIS-1 and B2 ROLLFV-1 on cash-lane development.

Binding file: ``research/signals/L0/batch_2026-12-08_b19_basis.md`` (gates from batch 18b). Run from
the worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b19main/screen_b19main.py

Writes ``results.json``, ``trials.jsonl`` and two aggregate figures next to this file: no price
level, no trade ledger, no desk-cost parameter. Only the development window 2018-01-02..2020-12-31
is read; every source is filtered at read time and the last date read is asserted and recorded.
The rulings below were written before any return was computed (``RULINGS`` is also saved).
"""

import hashlib
import json
import math
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from ustalpha.cashrv import cards, curve, financing, marks, pnl, windows
from ustalpha.config import DATA_DIR
from ustalpha.data import basis as basis_data
from ustalpha.data import cash, funding
from ustalpha.data._duckdb import connect_utc
from ustalpha.eval import desk_cost

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"
START: Final = date(2018, 1, 2)
END: Final = date(2020, 12, 31)
ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
Z3N_START: Final = date(2020, 7, 14)
SOFR_START: Final = financing.SOFR_START
DECISION_HOUR: Final = 13
SPRING: Final = pnl.SPRING_2020
STRESS_FUNDING_BP: Final = 10.0
DV01_USD: Final = desk_cost.DECISION_K * 1_000
B2_THRESHOLD_32: Final = {"ZT": 0.75, "ZF": 0.75, "ZN": 0.75, "TN": 0.75, "ZB": 1.5, "UB": 1.5}
TFF_CODES: Final = {
    "ZT": "042601",
    "ZF": "044601",
    "ZN": "043602",
    "TN": "043607",
    "ZB": "020601",
    "UB": "020604",
}
BASIS_COLUMNS: Final = [
    "root",
    "session_date",
    "contract_month",
    "contract_position",
    "snapshot",
    "available_at",
    "sofr_bp",
    "cusip",
    "coupon_pct",
    "maturity",
    "conversion_factor",
    "last_delivery_date",
    "gross_basis_pts",
    "implied_repo_bp",
    "net_basis_sofr_pts",
    "ctd_cusip",
    "ctd_irr_bp",
    "ctd_irr_minus_sofr_bp",
    "futures_dv01_usd",
]
IDENTITY_TOLERANCE_PTS: Final = 0.02
IRR_TOLERANCE_BP: Final = 2.0

RULINGS: Final = (
    "R1 Window and reads: development 2018-01-02..2020-12-31 only. Basis table: year=2018..2020 "
    "partitions, rows with session_date <= 2020-12-31. FedInvest, SOFR/EFFR and the holiday "
    "calendar through ustalpha.cashrv.windows/financing (bounded to development). Futures marks: "
    "ustalpha.data.basis.read_futures_marks(2018-01-02, 2020-12-31, panel v2), the marks the basis "
    "table was built on (11:30 = close of the 11:29 bar, 15:30 = last close 14:59-15:29). BGCR "
    "from the NY Fed rates partitions 2018-2020. CFTC TFF partitions 2016-2020 with available_at "
    "<= 2020-12-31. EOM-1 daily from data/combo1 filtered to <= 2020-12-31. CRES-1 H1b re-run "
    "with the cashrv engine on the same development inputs.",
    "R2 Sessions are FedInvest survey dates (cashrv Market.sessions). Hold N sessions: exit due "
    "at session position + N, moved to the next full session if that day is an early close; no "
    "entries on early-close days (batch 18b).",
    "R3 First notice day (FND) = last weekday of the month before the contract month that is not "
    "a cash-lane holiday. FND-k = the k-th survey session strictly before FND. The latest exit is "
    "the 15:30 mark of FND-2 (the card's entry clause and B2's 'exit at FND-2'); the position is "
    "flat afterwards. An entry is allowed only if its scheduled exit (after the early-close move) "
    "is on or before FND-2.",
    "R4 B1 decision row: the 11:30 survey row of the volume front (contract_position = front) for "
    "the root whose cusip is the contract's CTD, with available_at <= 13:00 New York of the "
    "session (asserted). No such row: no trade (B1 names no fallback). CF = that row's factor.",
    "R5 Execution at the session's 15:30: cash eod_px with the batch 18b spike rule (cashrv "
    "'checked': buy quote released by 15:30 and |eod yield - buy yield| <= 10 bp) and the 15:30 "
    "mark of the same dated contract. An entry that fails either: no trade.",
    "R6 Exit: the first full session on or after the due date with a cash eod_px and a futures "
    "mark; if it fails the spike rule, the first of the next three such sessions that passes; "
    "failing all, the third (forced). The search never passes FND-2: if the cap binds, the last "
    "searched session on or before FND-2 is used (forced). No feasible exit: trade not booked "
    "(counted).",
    "R7 B1 P&L per 100 face of CTD: cash leg = cashrv.pnl._cash_path (dirty-price change, "
    "coupons at settlement, actual/360 financing of the entry dirty price at each night's SOFR, "
    "EFFR before 2018-04-02, T+1 on the cash-lane calendar, intermediate spike marks carried "
    "forward); futures leg = -CF x change of the 15:30 mark of the same dated contract (missing "
    "intermediate marks carried forward). Divided by the CTD's DV01 per 100 at the entry eod "
    "price (cashrv cash_risk), so P&L is yield bp per unit of CTD DV01. Fixed hedge ratio for "
    "the hold; daily marks; the book is the daily sum over open trades, each USD 3k DV01; the "
    "daily mean is over all development sessions (flat days are zero).",
    "R8 Costs (desk-v1 via cashrv OrderCosts, each order USD 3k DV01: the CF-ratio futures hedge "
    "has the CTD's DV01 by construction): cash order at UST<bucket>YR of the CTD's cashrv bucket "
    "on the order day, futures order at the root; two orders at entry and two at exit. Z3N "
    "(diagnostic, not in desk-v1): the dearer of ZT and ZF per futures order.",
    "R9 Cost stress: every desk-v1 order doubled plus 10 bp a year added to the long cash "
    "financing on every financed night (EFFR nights before 2018-04-02 included).",
    "R10 Gates (H1 decides; secondaries reported with the same gates): (1) mean daily net > 0 and "
    "t >= 2.0, SE = max(iid, NW lag 10, NW lag 21) over all development sessions; (2) net sum > 0 "
    "in 2018-2019, in 2020 and in the window without 2020-03-01..2020-04-30; (3) mean gross per "
    "trade >= 3 x mean round trip per trade; (4) delay: every booked trade shifted one session "
    "(entry and exit + 1 session, same CTD, contract and CF ratio, DV01 at the shifted entry; "
    "exit truncated at FND-2; dropped if the shifted entry is not a full session, fails R5, or "
    "is not before the exit) keeps a positive mean gross per trade; (5) mean daily net under R9 "
    "> 0. The 18b session-one share is not applied (card: item 4 as the delay check only).",
    "R11 S1: trade only if the decision row's IRR - SOFR is >= the median of the same root's "
    "front survey values over the previous 60 sessions (today excluded, at least 40 finite "
    "values). Rows without SOFR (before 2018-04-02) give no S1 trade.",
    "R12 C0.1: 'realized carry' is read as the annualized return of buying the CTD at 15:30, "
    "financing it, carrying its coupons and delivering it at the last delivery day against the "
    "futures (invoice = F x CF + accrued), computed by this script's own accrual and coupon code "
    "(cash.coupon_period, nominal coupon dates, T+1 on the cash-lane calendar) from FedInvest "
    "eod_px and the 15:30 mark, versus the table's ctd_irr_bp on the eod row. Two rows per "
    "contract expiry: the first session the contract is the volume front and FND-2. Pass if "
    "|difference| <= 2 bp for >= 90% of contract expiries at each of the two dates.",
    "R13 C0.2: one control trade per root and contract expiry whose first front session has a "
    "SOFR fixing: entry at the first front session with a decision row and R5 fills, exit at "
    "FND-2 (R6). The trade's gross P&L in price points per 100 is compared with the change of "
    "the traded cusip's net_basis_sofr_pts (table eod rows). The net basis re-prices the "
    "remaining carry at each day's fixing while the trade pays realized nightly rates; that "
    "financing term D = (r0 H0 - r1 H1)/1e4 - realized financing (H from this script) is "
    "removed. Pass if |P&L - dNB - D| <= 0.02 points for >= 95% of control trades; the raw share "
    "(without D) is reported.",
    "R14 C0.3: on the C0.2 control trades' daily gross (entry day excluded), per root pooled, "
    "|corr(daily gross bp, futures yield change bp)| <= 0.3 in every root, the futures yield "
    "change being -CF x dF / CTD DV01 per 100 (the futures price change over the futures DV01).",
    "R15 B2 signal: cheapness in 32nds = 32 x (NB_front/CF_front - NB_next/CF_next), NB = "
    "net_basis_sofr_pts of each contract's CTD row, which equals (fair - market) x CF for the "
    "card's fair price. Survey rows of both contracts with available_at <= 13:00; otherwise the "
    "previous session's eod rows of both (available_at <= 13:00 asserted), flagged; otherwise no "
    "signal. Rows need SOFR, so the March 2018 roll has no signal.",
    "R16 B2 trade: at most one trade per root and roll (the card's 'at most 72'). Entry on the "
    "first full session in FND-10..FND-4 whose |cheapness| meets the threshold and whose 15:30 "
    "marks of both contracts exist; side +1 (buy front, sell next) or -1 (mirror). Front leg USD "
    "3k DV01 at its CTD futures DV01; next contracts = front contracts x front DV01 / next DV01 "
    "(signal rows). Exit at 15:30 of the first later session on or before FND-3 whose signal has "
    "side x cheapness <= 0, else FND-2; a missing mark at exit moves it to the next session with "
    "both marks (flagged). P&L bp per 3k = side x face/100 x (dF_front/DV01_front - "
    "dF_next/DV01_next). Costs: desk-v1 at the root, four orders at 3k. Stress: orders doubled "
    "(no financing leg). Gates as R10 with the regime item replaced by: daily net sum positive in "
    "at least 2 of 2018, 2019, 2020.",
    "R17 B2 S1: H1 trades kept only if the root's latest CFTC TFF futures-only asset-manager net "
    "long (long - short contracts) released by 13:00 New York on the entry day is above the "
    "median of the root's latest 104 weekly releases including it (at least 100 releases).",
    "R18 Units: bp of yield per USD 3k DV01 unit; USD/day = mean daily bp x 3,000.",
    "R19 Diagnostics: B1 carry vs net-basis change per trade: carry = (IRR0 - SOFR0) x (H0 - "
    "H1)/1e4 from the traded cusip's entry eod row and this script's H; net-basis part = gross - "
    "carry (trades entered before 2018-04-02 excluded). IRR - SOFR deciles are pooled H1 entry "
    "deciles. Correlations with CRES-1 H1b and EOM-1 are Pearson on daily net over development "
    "sessions (flat days zero). BGCR financing replaces SOFR nightly (EFFR before 2018-04-02). "
    "Z3N: the H1 rule from 2020-07-14.",
)


# ---------------------------------------------------------------------------------------------
# Calendar and FND rule
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Survey sessions, full (non early-close) sessions and the cash-lane holidays."""

    sessions: tuple[date, ...]
    full: frozenset[date]
    holidays: frozenset[date]

    def position(self, day: date) -> int:
        """Index of ``day`` in the sessions (raises KeyError when absent)."""
        i = bisect_left(self.sessions, day)
        if i >= len(self.sessions) or self.sessions[i] != day:
            msg = f"{day} is not a survey session"
            raise KeyError(msg)
        return i

    def due(self, position: int, hold: int) -> date | None:
        """Scheduled exit ``hold`` sessions after ``position``, moved to the next full session."""
        i = position + hold
        while i < len(self.sessions) and self.sessions[i] not in self.full:
            i += 1
        return self.sessions[i] if i < len(self.sessions) else None

    def before(self, anchor: date, k: int) -> date | None:
        """The k-th session strictly before ``anchor`` (FND-k); None if outside the calendar."""
        if anchor > self.sessions[-1]:
            return None
        i = bisect_left(self.sessions, anchor) - k
        return self.sessions[i] if i >= 0 else None

    def after(self, day: date, k: int = 1) -> date | None:
        """The k-th session strictly after ``day``, or None."""
        i = bisect_right(self.sessions, day) + k - 1
        return self.sessions[i] if i < len(self.sessions) else None

    def between(self, lo: date, hi: date) -> list[date]:
        """Sessions in ``[lo, hi]``."""
        return list(self.sessions[bisect_left(self.sessions, lo) : bisect_right(self.sessions, hi)])


def first_notice_day(contract_month: date, holidays: Iterable[date]) -> date:
    """Last weekday of the month before ``contract_month`` that is not a holiday."""
    closed = frozenset(holidays)
    day = contract_month.replace(day=1) - timedelta(days=1)
    while day.weekday() >= 5 or day in closed:
        day -= timedelta(days=1)
    return day


def entry_allowed(due: date | None, fnd: date, calendar: Calendar) -> bool:
    """Card rule: an entry needs its scheduled exit on or before FND-2."""
    cap = calendar.before(fnd, 2)
    return due is not None and cap is not None and due <= cap


def resolve_exit(
    candidates: Sequence[date], check: Callable[[date], tuple[bool, bool]]
) -> tuple[date, bool] | None:
    """Batch 18b exit with a hard cap: ``candidates`` are the full sessions from due to the cap.

    ``check(day)`` returns ``(complete, sound)``: both marks exist, and the cash mark passes the
    spike rule. Returns ``(exit_day, forced)`` or None when no candidate is complete.
    """
    complete = [day for day in candidates if check(day)[0]]
    if not complete:
        return None
    for day in complete[:4]:
        if check(day)[1]:
            return day, False
    return (complete[3], True) if len(complete) > 3 else (complete[-1], True)


# ---------------------------------------------------------------------------------------------
# Own carry, fair futures and implied repo (independent of ustalpha.data.basis)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class CarryTerms:
    """Income ``I`` (points per 100) and financed amount ``H`` (points x days / 360)."""

    income_pts: float
    financed: float
    dirty_px: float


def carry_terms(
    clean_px: float, coupon_pct: float, maturity: date, settle: date, delivery: date
) -> CarryTerms:
    """Cash income and financed amount from settlement to delivery (regular semiannual coupons).

    ``I = AI(delivery) - AI(settle) + coupons paid in (settle, delivery]`` and ``H = (dirty x
    days - sum(coupon x days remaining after payment)) / 360``. Coupons are paid on their nominal
    dates (no business-day roll).
    """
    mat = np.asarray([maturity], dtype="datetime64[D]")

    def accrued(day: date) -> float:
        prev, nxt, _ = cash.coupon_period(np.asarray([day], dtype="datetime64[D]"), mat)
        return float(coupon_pct / 2 * (day - prev[0].item()).days / (nxt[0] - prev[0]).astype(int))

    _, nxt, _ = cash.coupon_period(np.asarray([settle], dtype="datetime64[D]"), mat)
    pay = nxt[0].item()
    paid, weighted = 0.0, 0.0
    while pay <= delivery:
        paid += coupon_pct / 2
        weighted += coupon_pct / 2 * (delivery - pay).days
        _, nxt, _ = cash.coupon_period(np.asarray([pay], dtype="datetime64[D]"), mat)
        pay = nxt[0].item()
    dirty = clean_px + accrued(settle)
    income = accrued(delivery) - accrued(settle) + paid
    financed = (dirty * (delivery - settle).days - weighted) / 360
    return CarryTerms(income_pts=income, financed=financed, dirty_px=dirty)


def fair_futures_price(terms: CarryTerms, clean_px: float, rate_bp: float, cf: float) -> float:
    """Card fair price: (dirty financed to delivery - coupons carried - accrued at delivery) / CF.

    Equal to ``(clean - I + r H) / CF``.
    """
    return (clean_px - terms.income_pts + rate_bp / 10_000 * terms.financed) / cf


def implied_repo_bp(terms: CarryTerms, clean_px: float, futures_px: float, cf: float) -> float:
    """Return of cash-and-carry into delivery at invoice F x CF + accrued, annualized bp."""
    gross = clean_px - futures_px * cf
    return 10_000 * (terms.income_pts - gross) / terms.financed


def cheapness_32(nb_front: float, cf_front: float, nb_next: float, cf_next: float) -> float:
    """Fair roll minus market roll in 32nds: fair - market futures = net basis / CF."""
    return 32 * (nb_front / cf_front - nb_next / cf_next)


def dv01_tail(front_contracts: float, front_dv01: float, next_dv01: float) -> float:
    """Next contracts for a DV01-neutral calendar: front contracts x front DV01 / next DV01."""
    if not (front_dv01 > 0 and next_dv01 > 0):
        msg = "futures DV01 must be positive"
        raise ValueError(msg)
    return front_contracts * front_dv01 / next_dv01


# ---------------------------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------------------------


def read_basis(root: Path = basis_data.BASIS_PATH) -> pd.DataFrame:
    """Development rows of the basis table with civil ``day`` and ``cm`` columns."""
    parts = [
        pd.read_parquet(
            root / f"year={year}" / "part.parquet",
            columns=BASIS_COLUMNS,
            filters=[("session_date", "<=", pd.Timestamp(END))],
        )
        for year in range(START.year, END.year + 1)
    ]
    frame = pd.concat(parts, ignore_index=True)
    frame = frame.loc[frame["session_date"].between(pd.Timestamp(START), pd.Timestamp(END))]
    return frame.assign(
        day=frame["session_date"].dt.date,
        cm=frame["contract_month"].dt.date,
        delivery=pd.to_datetime(frame["last_delivery_date"]).dt.date,
        maturity_day=frame["maturity"].dt.date,
    ).reset_index(drop=True)


def decision_rows(
    table: pd.DataFrame, *, snapshot: str = "survey", position: str | None = "front"
) -> pd.DataFrame:
    """CTD rows usable at the 13:00 New York decision of their own session (``available_at``)."""
    rows = table.loc[table["snapshot"].eq(snapshot) & table["cusip"].eq(table["ctd_cusip"])]
    if position is not None:
        rows = rows.loc[rows["contract_position"].eq(position)]
    cutoff = pd.Series(windows.ny_clock(rows["day"], DECISION_HOUR), index=rows.index)
    return rows.loc[rows["available_at"].le(cutoff)].copy()


def futures_series(
    marks_frame: pd.DataFrame, snapshot: str = "eod"
) -> dict[tuple[str, date], pd.Series]:
    """Dated-contract marks in points per 100, keyed by (root, contract month), indexed by day."""
    use = marks_frame.loc[marks_frame["snapshot"].eq(snapshot) & marks_frame["futures_px"].notna()]
    use = use.assign(day=use["session_date"].dt.date, cm=use["contract_month"].dt.date)
    if use.duplicated(["root", "cm", "day"]).any():
        msg = "a dated contract has two marks on one session"
        raise ValueError(msg)
    return {
        (str(root), cm): group.set_index("day")["futures_px"].sort_index()
        for (root, cm), group in use.groupby(["root", "cm"])
    }


def read_bgcr() -> pd.DataFrame:
    """BGCR (renamed SOFR) and EFFR development rates for the BGCR financing diagnostic."""
    rates = financing.read_rates(sample=SAMPLE)
    bgcr = pd.concat(
        [
            pd.read_parquet(
                funding.RATES_DIR / f"year={year}" / "part.parquet",
                columns=["date", "available_at", "rate_type", "rate_pct"],
                filters=[
                    ("rate_type", "==", "BGCR"),
                    ("date", "<=", pd.Timestamp(END, tz="UTC")),
                ],
            )
            for year in range(START.year, END.year + 1)
        ],
        ignore_index=True,
    )
    bgcr = bgcr.loc[bgcr["date"].ge(pd.Timestamp(START, tz="UTC"))].assign(rate_type="SOFR")
    return pd.concat([rates.loc[rates["rate_type"].eq("EFFR")], bgcr], ignore_index=True)


def read_tff() -> pd.DataFrame:
    """Futures-only asset-manager net long per root, released by the window end."""
    frames = [
        pd.read_parquet(
            DATA_DIR / "positioning" / "cftc_tff" / f"year={year}" / "part.parquet",
            columns=[
                "report_date",
                "report_type",
                "contract_code",
                "asset_mgr_long_contracts",
                "asset_mgr_short_contracts",
                "available_at",
            ],
        )
        for year in range(2016, END.year + 1)
    ]
    frame = pd.concat(frames, ignore_index=True)
    cutoff = windows.ny_clock([END], 16)[0]
    keep = (
        frame["report_type"].eq("futures_only")
        & frame["contract_code"].isin(TFF_CODES.values())
        & frame["available_at"].le(cutoff)
    )
    frame = frame.loc[keep]
    roots = {code: root for root, code in TFF_CODES.items()}
    return frame.assign(
        root=frame["contract_code"].map(roots),
        am_net=frame["asset_mgr_long_contracts"] - frame["asset_mgr_short_contracts"],
    ).sort_values(["root", "available_at"], ignore_index=True)


def read_eom_daily() -> pd.Series:
    """EOM-1 desk-net daily bp on development dates (combo1 daily file, filtered at read)."""
    frame = pd.read_parquet(
        DATA_DIR / "combo1" / "daily_pnl.parquet",
        columns=["session_date", "rule", "desk_net_bp"],
        filters=[("rule", "==", "EOM-1"), ("session_date", "<=", END)],
    )
    days = pd.to_datetime(frame["session_date"]).dt.date
    frame = frame.loc[days.ge(START)]
    return frame.set_index(days.loc[frame.index])["desk_net_bp"]


# ---------------------------------------------------------------------------------------------
# B1 long-basis engine
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Intent:
    """A 13:00 decision: long the CTD basis of a dated contract (before any fill check)."""

    root: str
    day: date
    contract_month: date
    cusip: str
    cf: float
    spread_bp: float


@dataclass(frozen=True, slots=True, kw_only=True)
class BasisTrade:
    """A filled long-basis trade with its fixed CF hedge and resolved exit."""

    intent: Intent
    entry: date
    exit: date
    cap: date
    forced: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class BasisVariant:
    """A registered B1 rule."""

    candidate_id: str
    hold: int = 10
    s1: bool = False
    roots: tuple[str, ...] = ROOTS


B1_VARIANTS: Final = (
    BasisVariant(candidate_id="LBASIS-1/H1/uncond10"),
    BasisVariant(candidate_id="LBASIS-1/S1/irr10", s1=True),
    BasisVariant(candidate_id="LBASIS-1/S2/uncond20", hold=20),
)


def b1_intents(rows: pd.DataFrame, calendar: Calendar, variant: BasisVariant) -> list[Intent]:
    """Per root and session, the front CTD long-basis intent (S1: spread >= trailing median)."""
    out: list[Intent] = []
    for root in variant.roots:
        mine = rows.loc[rows["root"].eq(root)].set_index("day").sort_index()
        if mine.index.duplicated().any():
            msg = f"{root}: two front decision rows on one session"
            raise ValueError(msg)
        spread = mine["ctd_irr_minus_sofr_bp"].reindex(list(calendar.sessions))
        median = spread.shift(1).rolling(60, min_periods=40).median()
        for day, row in mine.iterrows():
            value = float(row["ctd_irr_minus_sofr_bp"])
            bar = float(median.get(day, math.nan))
            if variant.s1 and not (math.isfinite(value) and value >= bar):
                continue
            out.append(
                Intent(
                    root=root,
                    day=day,
                    contract_month=row["cm"],
                    cusip=str(row["cusip"]),
                    cf=float(row["conversion_factor"]),
                    spread_bp=value,
                )
            )
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Book:
    """Market, calendar, dated futures marks and FNDs shared by the cards."""

    market: pnl.Market
    calendar: Calendar
    futures: Mapping[tuple[str, date], pd.Series]

    def fnd(self, contract_month: date) -> date:
        """First notice day of a contract month."""
        return first_notice_day(contract_month, self.calendar.holidays)

    def px(self, root: str, contract_month: date) -> pd.Series:
        """15:30 marks of a dated contract (empty when never marked)."""
        return self.futures.get((root, contract_month), pd.Series(dtype=float))

    def cash_row(self, cusip: str, day: date) -> pd.Series | None:
        """Cash eod mark row of a CUSIP on a session, or None."""
        frame = self.market.cash_marks.get(cusip)
        if frame is None or day not in frame.index:
            return None
        return frame.loc[day]

    def check(
        self, root: str, contract_month: date, cusip: str
    ) -> Callable[[date], tuple[bool, bool]]:
        """Completeness and spike soundness of a basis position's two marks on a day."""
        series = self.px(root, contract_month)

        def inner(day: date) -> tuple[bool, bool]:
            row = self.cash_row(cusip, day)
            fut = series.get(day)
            complete = (
                row is not None
                and math.isfinite(float(row["eod_px"]))
                and float(row["eod_px"]) > 0
                and fut is not None
                and math.isfinite(float(fut))
            )
            return complete, bool(complete and row is not None and bool(row["checked"]))

        return inner


def fill_b1(
    book: Book, intents: Iterable[Intent], hold: int
) -> tuple[list[BasisTrade], Counter[str]]:
    """Apply the FND entry rule, the R5 fills and the R6 exit to each intent."""
    cal = book.calendar
    trades: list[BasisTrade] = []
    skipped: Counter[str] = Counter()
    for intent in intents:
        if intent.day not in cal.full:
            skipped["early close or not a session"] += 1
            continue
        fnd = book.fnd(intent.contract_month)
        cap = cal.before(fnd, 2)
        due = cal.due(cal.position(intent.day), hold)
        if due is None:
            skipped["no in-window exit"] += 1
            continue
        if cap is None or not entry_allowed(due, fnd, cal):
            skipped["exit after FND-2"] += 1
            continue
        check = book.check(intent.root, intent.contract_month, intent.cusip)
        complete, sound = check(intent.day)
        if not (complete and sound):
            skipped["entry fill (spike or missing mark)"] += 1
            continue
        found = resolve_exit([d for d in cal.between(due, cap) if d in cal.full], check)
        if found is None:
            skipped["no feasible exit"] += 1
            continue
        trades.append(
            BasisTrade(intent=intent, entry=intent.day, exit=found[0], cap=cap, forced=found[1])
        )
    return trades, skipped


def futures_cost_name(root: str, costs: pnl.OrderCosts) -> str:
    """Desk-v1 futures model for a root (Z3N: the dearer of ZT and ZF, R8)."""
    if root != "Z3N":
        return root
    return max(("ZT", "ZF"), key=costs.per_order_bp)


def b1_orders(book: Book, trade: BasisTrade) -> tuple[float, float]:
    """Entry and exit desk-v1 costs in bp (cash order at its bucket plus the futures order)."""
    costs = book.market.costs
    fut = costs.per_order_bp(futures_cost_name(trade.intent.root, costs))
    legs = []
    for day in (trade.entry, trade.exit):
        row = book.cash_row(trade.intent.cusip, day)
        if row is None:
            msg = "missing cash row at an order"
            raise ValueError(msg)
        legs.append(costs.per_order_bp(f"UST{int(row['cash_bucket'])}YR") + fut)
    return legs[0], legs[1]


PATH_COLUMNS: Final = (
    "cash_bp",
    "hedge_bp",
    "gross_bp",
    "cost_bp",
    "net_bp",
    "stress_net_bp",
    "fin_pts",
)


def b1_path(book: Book, trade: BasisTrade, carry: pnl.Carry = pnl.GC) -> pd.DataFrame:
    """Daily long-basis P&L in bp per unit CTD DV01 (R7), costs (R8) and stress (R9)."""
    market = book.market
    days = market.settlement.loc[trade.entry : trade.exit].index
    intent = trade.intent
    cash_bp, _ = pnl._cash_path(market, intent.cusip, days, 1, carry)
    first = book.cash_row(intent.cusip, trade.entry)
    if first is None:
        msg = "missing entry cash row"
        raise ValueError(msg)
    dv01, dirty = float(first["dv01_usd_per_100"]), float(first["dirty_px"])
    fut = book.px(intent.root, intent.contract_month).reindex(days).ffill().to_numpy(dtype=float)
    if not (math.isfinite(fut[0]) and math.isfinite(fut[-1])):
        msg = "missing futures endpoint"
        raise ValueError(msg)
    hedge_bp = np.r_[0.0, -intent.cf * np.diff(fut)] / dv01
    settle = market.settlement.reindex(days).to_numpy(dtype="datetime64[D]")
    nights = np.r_[0, np.diff(settle).astype(int)].astype(float)
    stress_fund = dirty * nights * STRESS_FUNDING_BP / 10_000 / 360 / dv01
    gc = market.financing.fractions["gc_fraction"].reindex(days).to_numpy(dtype=float, copy=True)
    gc[0] = 0.0
    entry_cost, exit_cost = b1_orders(book, trade)
    cost = np.zeros(len(days))
    cost[0] += entry_cost
    cost[-1] += exit_cost
    gross = cash_bp + hedge_bp
    return pd.DataFrame(
        {
            "cash_bp": cash_bp,
            "hedge_bp": hedge_bp,
            "gross_bp": gross,
            "cost_bp": cost,
            "net_bp": gross - cost,
            "stress_net_bp": gross - stress_fund - 2 * cost,
            "fin_pts": dirty * gc,
        },
        index=days,
    )


def shift_b1(book: Book, trade: BasisTrade) -> BasisTrade | None:
    """R10 item 4: the same trade one session later (exit truncated at FND-2)."""
    cal = book.calendar
    entry, exit_day = cal.after(trade.entry), cal.after(trade.exit)
    if entry is None or exit_day is None or entry not in cal.full:
        return None
    exit_day = min(exit_day, trade.cap)
    check = book.check(trade.intent.root, trade.intent.contract_month, trade.intent.cusip)
    if entry >= exit_day or check(entry) != (True, True) or not check(exit_day)[0]:
        return None
    return replace(trade, entry=entry, exit=exit_day)


# ---------------------------------------------------------------------------------------------
# Simulation, statistics and gates
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Run:
    """Per-trade sums and the daily book of one rule (bp per USD 3k DV01 unit)."""

    trades: pd.DataFrame
    daily: pd.DataFrame
    paths: tuple[pd.DataFrame, ...] = field(repr=False)


def run_paths(
    sessions: Sequence[date], meta: Sequence[Mapping[str, Any]], paths: Sequence[pd.DataFrame]
) -> Run:
    """Aggregate trade paths into a daily book and conserve daily and trade sums to 1e-9."""
    columns = list(paths[0].columns) if paths else list(PATH_COLUMNS)
    if not paths:
        empty = pd.DataFrame(0.0, index=pd.Index(list(sessions)), columns=columns)
        return Run(trades=pd.DataFrame(columns=columns), daily=empty, paths=())
    daily = pd.concat(paths).groupby(level=0).sum().reindex(list(sessions), fill_value=0.0)
    trades = pd.DataFrame(
        [{**path.sum().to_dict(), **row} for path, row in zip(paths, meta, strict=True)]
    )
    for column in ("gross_bp", "cost_bp", "net_bp"):
        if not math.isclose(
            math.fsum(daily[column]), math.fsum(trades[column]), rel_tol=0, abs_tol=1e-9
        ):
            msg = f"daily and trade P&L do not conserve in {column}"
            raise AssertionError(msg)
    return Run(trades=trades, daily=daily, paths=tuple(paths))


def _finite(value: float) -> float | None:
    return float(value) if math.isfinite(float(value)) else None


def gates(base: Run, delayed: Run, *, two_of_three: bool) -> dict[str, Any]:
    """Registered development gates (R10, R16) and their numbers."""
    daily, trades = base.daily, base.trades
    n = len(trades)
    info = cards.se_floor(daily["net_bp"])
    idx = pd.DatetimeIndex(pd.to_datetime(list(daily.index)))
    net = daily["net_bp"].to_numpy(dtype=float)
    spring = (idx >= pd.Timestamp(SPRING[0])) & (idx <= pd.Timestamp(SPRING[1]))
    years = {str(y): float(net[idx.year == y].sum()) for y in (2018, 2019, 2020)}
    gross = float(trades["gross_bp"].mean()) if n else math.nan
    cost = float(trades["cost_bp"].mean()) if n else math.nan
    delay = float(delayed.trades["gross_bp"].mean()) if len(delayed.trades) else math.nan
    stressed = float(daily["stress_net_bp"].mean())
    first, last = float(net[idx.year < 2020].sum()), float(net[idx.year == 2020].sum())
    ex_spring = float(net[~spring].sum())
    regime = (
        sum(value > 0 for value in years.values()) >= 2
        if two_of_three
        else min(first, last, ex_spring) > 0
    )
    passed = {
        "net_and_t": bool(info.mean_bp > 0 and info.t >= 2.0),
        "regime_or_two_of_three_years": bool(regime),
        "gross_ge_3x_round_trip": bool(n > 0 and gross >= 3 * cost),
        "delay_positive_gross": bool(math.isfinite(delay) and delay > 0),
        "cost_stress_positive": bool(stressed > 0),
    }
    metrics = {
        "trades": n,
        "sessions": len(daily),
        "net_daily_bp": info.mean_bp,
        "net_daily_t": info.t,
        "iid_se_bp": info.iid_se_bp,
        "nw10_se_bp": info.nw10_se_bp,
        "nw21_se_bp": info.nw21_se_bp,
        "floor_se_bp": info.se_bp,
        "gross_daily_bp": float(daily["gross_bp"].mean()),
        "gross_daily_t": cards.se_floor(daily["gross_bp"]).t,
        "usd_per_day_net": info.mean_bp * DV01_USD,
        "gross_bp_per_trade": gross,
        "net_bp_per_trade": float(trades["net_bp"].mean()) if n else math.nan,
        "round_trip_bp_per_trade": cost,
        "gross_over_round_trip": gross / cost if cost > 0 else math.nan,
        "net_2018_2019_bp": first,
        "net_2020_bp": last,
        "net_ex_march_april_2020_bp": ex_spring,
        "net_march_april_2020_bp": float(net[spring].sum()),
        **{f"net_{y}_bp": v for y, v in years.items()},
        "delayed_trades": len(delayed.trades),
        "delayed_gross_bp_per_trade": delay,
        "stress_net_daily_bp": stressed,
        "hit_rate_net": float((trades["net_bp"] > 0).mean()) if n else math.nan,
    }
    return {"gates": passed, "passes_all": all(passed.values()), "metrics": metrics}


def group_table(trades: pd.DataFrame, keys: Sequence[str]) -> dict[str, dict[str, float]]:
    """Per-group trades, gross, cost and net bp per trade and net sum."""
    out: dict[str, dict[str, float]] = {}
    for key, group in trades.groupby(list(keys)):
        label = "/".join(str(k) for k in (key if isinstance(key, tuple) else (key,)))
        out[label] = {
            "trades": len(group),
            "gross_bp_per_trade": float(group["gross_bp"].mean()),
            "cost_bp_per_trade": float(group["cost_bp"].mean()),
            "net_bp_per_trade": float(group["net_bp"].mean()),
            "net_sum_bp": float(group["net_bp"].sum()),
        }
    return out


# ---------------------------------------------------------------------------------------------
# B1 orchestration
# ---------------------------------------------------------------------------------------------


def b1_meta(trade: BasisTrade) -> dict[str, Any]:
    """Trade descriptors kept beside its P&L sums (never written out row by row)."""
    return {
        "root": trade.intent.root,
        "entry": trade.entry,
        "exit": trade.exit,
        "year": trade.entry.year,
        "cusip": trade.intent.cusip,
        "contract_month": trade.intent.contract_month,
        "spread_bp": trade.intent.spread_bp,
        "forced": trade.forced,
        "sessions_held": 0,
    }


def simulate_b1(book: Book, trades: Sequence[BasisTrade], carry: pnl.Carry = pnl.GC) -> Run:
    """Daily book of B1 trades."""
    paths = [b1_path(book, trade, carry) for trade in trades]
    meta = [
        b1_meta(trade) | {"sessions_held": len(path) - 1}
        for trade, path in zip(trades, paths, strict=True)
    ]
    return run_paths(book.calendar.sessions, meta, paths)


def round_trips(book: Book, trades: Sequence[BasisTrade]) -> dict[str, float]:
    """Mean round trip (four desk-v1 orders) per trade by root, from the order slate only."""
    values: dict[str, list[float]] = {}
    for trade in trades:
        values.setdefault(trade.intent.root, []).append(sum(b1_orders(book, trade)))
    return {root: float(np.mean(v)) for root, v in values.items()}


# ---------------------------------------------------------------------------------------------
# B2 calendar roll
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class RollSignal:
    """13:00 cheapness of the front calendar in 32nds with both contracts' CTD futures DV01."""

    cheap_32: float
    dv01_front: float
    dv01_next: float
    fallback: bool


def b2_signals(table: pd.DataFrame, calendar: Calendar) -> dict[tuple[str, date, date], RollSignal]:
    """Survey cheapness per (root, day, front month); previous eod rows as the flagged fallback."""
    survey = decision_rows(table, snapshot="survey", position=None)
    eod = table.loc[table["snapshot"].eq("eod") & table["cusip"].eq(table["ctd_cusip"])]
    key = ["root", "day", "cm"]
    s_rows = survey.set_index(key)
    e_rows = eod.set_index(key)
    out: dict[tuple[str, date, date], RollSignal] = {}
    fronts = survey.loc[survey["contract_position"].eq("front"), ["root", "day", "cm"]]
    eod_fronts = eod.loc[eod["contract_position"].eq("front"), ["root", "day", "cm"]]
    pairs = pd.concat([fronts, eod_fronts]).drop_duplicates()
    sessions = set(calendar.sessions)
    for root, day, cm in pairs.itertuples(index=False, name=None):
        nxt = (pd.Timestamp(cm) + pd.DateOffset(months=3)).date()
        found = _pair(s_rows, (root, day, cm), (root, day, nxt))
        fallback = False
        if found is None:
            prev = calendar.before(day, 1) if day in sessions else None
            if prev is None:
                continue
            found = _pair(e_rows, (root, prev, cm), (root, prev, nxt))
            fallback = True
            if found is None:
                continue
            cutoff = windows.ny_clock([day], DECISION_HOUR)[0]
            if max(found[0]["available_at"], found[1]["available_at"]) > cutoff:
                msg = "fallback eod row released after the 13:00 decision"
                raise AssertionError(msg)
        front, back = found
        value = cheapness_32(
            float(front["net_basis_sofr_pts"]),
            float(front["conversion_factor"]),
            float(back["net_basis_sofr_pts"]),
            float(back["conversion_factor"]),
        )
        if not math.isfinite(value):
            continue
        out[(root, day, cm)] = RollSignal(
            cheap_32=value,
            dv01_front=float(front["futures_dv01_usd"]),
            dv01_next=float(back["futures_dv01_usd"]),
            fallback=fallback,
        )
    return out


def _pair(
    rows: pd.DataFrame, front: tuple[str, date, date], back: tuple[str, date, date]
) -> tuple[pd.Series, pd.Series] | None:
    if front not in rows.index or back not in rows.index:
        return None
    a, b = rows.loc[front], rows.loc[back]
    if isinstance(a, pd.DataFrame) or isinstance(b, pd.DataFrame):
        msg = "duplicate CTD rows for one contract and session"
        raise ValueError(msg)
    return a, b


@dataclass(frozen=True, slots=True, kw_only=True)
class RollTrade:
    """One calendar position: side +1 buys the front and sells the next."""

    root: str
    contract_month: date
    side: int
    entry: date
    exit: date
    cap: date
    dv01_front: float
    dv01_next: float
    cheap_32: float
    fallback_entry: bool
    late_exit: bool = False


def _next_month(cm: date) -> date:
    return (pd.Timestamp(cm) + pd.DateOffset(months=3)).date()


def plan_b2(
    book: Book, signals: Mapping[tuple[str, date, date], RollSignal]
) -> tuple[list[RollTrade], Counter[str]]:
    """R16: at most one calendar trade per root and roll."""
    cal = book.calendar
    trades: list[RollTrade] = []
    skipped: Counter[str] = Counter()
    months = sorted({(root, cm) for root, _, cm in signals})
    for root, cm in months:
        fnd = book.fnd(cm)
        lo, hi, last_check, cap = (cal.before(fnd, k) for k in (10, 4, 3, 2))
        if lo is None or hi is None or last_check is None or cap is None or cap > END:
            skipped["roll window outside development"] += 1
            continue
        front, back = book.px(root, cm), book.px(root, _next_month(cm))
        threshold = B2_THRESHOLD_32[root]
        trade: RollTrade | None = None
        for day in cal.between(lo, hi):
            sig = signals.get((root, day, cm))
            if day not in cal.full or sig is None or abs(sig.cheap_32) < threshold:
                continue
            if not (
                math.isfinite(front.get(day, math.nan)) and math.isfinite(back.get(day, math.nan))
            ):
                skipped["entry marks missing"] += 1
                continue
            side = 1 if sig.cheap_32 >= threshold else -1
            exit_day = cap
            for later in cal.between(cal.after(day) or cap, last_check):
                s = signals.get((root, later, cm))
                if later in cal.full and s is not None and side * s.cheap_32 <= 0:
                    exit_day = later
                    break
            late = False
            while not (
                math.isfinite(front.get(exit_day, math.nan))
                and math.isfinite(back.get(exit_day, math.nan))
            ):
                nxt = cal.after(exit_day)
                if nxt is None:
                    break
                exit_day, late = nxt, True
            trade = RollTrade(
                root=root,
                contract_month=cm,
                side=side,
                entry=day,
                exit=exit_day,
                cap=cap,
                dv01_front=sig.dv01_front,
                dv01_next=sig.dv01_next,
                cheap_32=sig.cheap_32,
                fallback_entry=sig.fallback,
                late_exit=late,
            )
            break
        if trade is None:
            skipped["no signal in window"] += 1
        else:
            trades.append(trade)
    return trades, skipped


def b2_path(book: Book, trade: RollTrade) -> pd.DataFrame:
    """Daily calendar P&L in bp per USD 3k DV01 of the front leg, costs and doubled costs."""
    days = book.market.settlement.loc[trade.entry : trade.exit].index
    front = book.px(trade.root, trade.contract_month).reindex(days).ffill().to_numpy(dtype=float)
    back = book.px(trade.root, _next_month(trade.contract_month)).reindex(days).ffill()
    back_px = back.to_numpy(dtype=float)
    face = basis_data.CONTRACT_FACE_USD[trade.root] / 100
    gross = (
        trade.side
        * face
        * np.r_[0.0, np.diff(front) / trade.dv01_front - np.diff(back_px) / trade.dv01_next]
    )
    if not np.isfinite(gross).all():
        msg = "missing calendar mark"
        raise ValueError(msg)
    order = book.market.costs.per_order_bp(trade.root)
    cost = np.zeros(len(days))
    cost[0] += 2 * order
    cost[-1] += 2 * order
    return pd.DataFrame(
        {
            "gross_bp": gross,
            "cost_bp": cost,
            "net_bp": gross - cost,
            "stress_net_bp": gross - 2 * cost,
        },
        index=days,
    )


def b2_meta(trade: RollTrade) -> dict[str, Any]:
    """Descriptors of a calendar trade."""
    return {
        "root": trade.root,
        "entry": trade.entry,
        "exit": trade.exit,
        "year": trade.entry.year,
        "side": "long" if trade.side > 0 else "short",
        "fallback_entry": trade.fallback_entry,
        "late_exit": trade.late_exit,
        "cheap_32": trade.cheap_32,
    }


def simulate_b2(book: Book, trades: Sequence[RollTrade]) -> Run:
    """Daily book of B2 trades."""
    paths = [b2_path(book, trade) for trade in trades]
    return run_paths(book.calendar.sessions, [b2_meta(t) for t in trades], paths)


def shift_b2(book: Book, trade: RollTrade) -> RollTrade | None:
    """The same calendar one session later (exit truncated at FND-2)."""
    cal = book.calendar
    entry, exit_day = cal.after(trade.entry), cal.after(trade.exit)
    if entry is None or exit_day is None or entry not in cal.full:
        return None
    exit_day = min(exit_day, trade.cap)
    front, back = (
        book.px(trade.root, trade.contract_month),
        book.px(trade.root, _next_month(trade.contract_month)),
    )
    for day in (entry, exit_day):
        if not (math.isfinite(front.get(day, math.nan)) and math.isfinite(back.get(day, math.nan))):
            return None
    if entry >= exit_day:
        return None
    return replace(trade, entry=entry, exit=exit_day)


def am_filter(tff: pd.DataFrame, root: str, day: date) -> bool | None:
    """R17: latest AM net long released by 13:00 above its 104-release median (None if unknown)."""
    rows = tff.loc[tff["root"].eq(root)]
    known = rows.loc[rows["available_at"].le(windows.ny_clock([day], DECISION_HOUR)[0])]
    if len(known) < 100:
        return None
    window = known["am_net"].iloc[-104:]
    return bool(float(window.iloc[-1]) > float(window.median()))


# ---------------------------------------------------------------------------------------------
# C0
# ---------------------------------------------------------------------------------------------


def front_months(rows: pd.DataFrame) -> list[tuple[str, date, date]]:
    """(root, contract month, first front session) for every volume front in development."""
    front = rows.loc[rows["contract_position"].eq("front")]
    first = front.groupby(["root", "cm"])["day"].min()
    return [(str(r), cm, day) for (r, cm), day in first.items()]


def c0_irr(book: Book, table: pd.DataFrame) -> dict[str, Any]:
    """R12: own cash-and-carry return to delivery versus the table's CTD implied repo."""
    eod = table.loc[
        table["snapshot"].eq("eod")
        & table["cusip"].eq(table["ctd_cusip"])
        & table["contract_position"].eq("front")
    ].set_index(["root", "cm", "day"])
    out: dict[str, Any] = {}
    for label in ("first_front_session", "fnd_minus_2"):
        diffs: list[float] = []
        missing = 0
        for root, cm, first in front_months(table.loc[table["root"].isin(ROOTS)]):
            day = first if label == "first_front_session" else book.calendar.before(book.fnd(cm), 2)
            key = (root, cm, day)
            if day is None or key not in eod.index or day > END:
                missing += 1
                continue
            row = eod.loc[key]
            cash_row = book.cash_row(str(row["cusip"]), day)
            fut = book.px(root, cm).get(day)
            if cash_row is None or fut is None:
                missing += 1
                continue
            clean = float(cash_row["eod_px"])
            terms = carry_terms(
                clean,
                float(row["coupon_pct"]),
                row["maturity_day"],
                book.market.settlement.loc[day].date(),
                row["delivery"],
            )
            own = implied_repo_bp(terms, clean, float(fut), float(row["conversion_factor"]))
            diffs.append(own - float(row["ctd_irr_bp"]))
        values = np.abs(np.asarray(diffs))
        share = float((values <= IRR_TOLERANCE_BP).mean()) if len(values) else math.nan
        out[label] = {
            "contract_expiries": len(diffs),
            "missing": missing,
            "share_within_2bp": share,
            "median_abs_diff_bp": float(np.median(values)) if len(values) else math.nan,
            "p95_abs_diff_bp": float(np.quantile(values, 0.95)) if len(values) else math.nan,
            "max_abs_diff_bp": float(values.max()) if len(values) else math.nan,
        }
    out["pass"] = all(
        out[k]["share_within_2bp"] >= 0.90 for k in ("first_front_session", "fnd_minus_2")
    )
    return out


def _control_trade(
    book: Book, decision: pd.DataFrame, contract: tuple[str, date, date], cap: date
) -> BasisTrade | None:
    """R13: first fillable front session with SOFR, held to FND-2."""
    cal = book.calendar
    root, cm, first = contract
    for day in cal.between(first, cap):
        if day not in cal.full or (root, day) not in decision.index:
            continue
        row = decision.loc[(root, day)]
        if not math.isfinite(float(row["sofr_bp"])) or row["cm"] != cm:
            continue
        check = book.check(root, cm, str(row["cusip"]))
        if check(day) != (True, True):
            continue
        found = resolve_exit([d for d in cal.between(cap, cap) if d in cal.full], check)
        if found is None:
            return None
        intent = Intent(
            root=root,
            day=day,
            contract_month=cm,
            cusip=str(row["cusip"]),
            cf=float(row["conversion_factor"]),
            spread_bp=float(row["ctd_irr_minus_sofr_bp"]),
        )
        return BasisTrade(intent=intent, entry=day, exit=found[0], cap=cap, forced=found[1])
    return None


def c0_identity(
    book: Book, table: pd.DataFrame, rows: pd.DataFrame
) -> tuple[dict[str, Any], list[pd.DataFrame], list[BasisTrade]]:
    """R13 control trades (entry at first front session, exit FND-2) and the identity check."""
    cal = book.calendar
    eod = table.loc[table["snapshot"].eq("eod")].set_index(["root", "cm", "cusip", "day"])
    decision = rows.set_index(["root", "day"])
    raw, adjusted = [], []
    paths: list[pd.DataFrame] = []
    controls: list[BasisTrade] = []
    skipped: Counter[str] = Counter()
    for root, cm, first in front_months(rows.loc[rows["root"].isin(ROOTS)]):
        fnd = book.fnd(cm)
        cap = cal.before(fnd, 2)
        if cap is None or cap > END:
            skipped["FND-2 outside development"] += 1
            continue
        trade = _control_trade(book, decision, (root, cm, first), cap)
        if trade is None or trade.entry < SOFR_START:
            skipped["no control trade"] += 1
            continue
        path = b1_path(book, trade)
        keys = [(root, cm, trade.intent.cusip, d) for d in (trade.entry, trade.exit)]
        if any(k not in eod.index for k in keys):
            skipped["no table row at an end"] += 1
            continue
        a, b = eod.loc[keys[0]], eod.loc[keys[1]]
        first_row = book.cash_row(trade.intent.cusip, trade.entry)
        last_row = book.cash_row(trade.intent.cusip, trade.exit)
        if first_row is None or last_row is None:
            skipped["no cash row"] += 1
            continue
        dv01 = float(first_row["dv01_usd_per_100"])
        pnl_pts = float(path["gross_bp"].sum()) * dv01
        d_nb = float(b["net_basis_sofr_pts"]) - float(a["net_basis_sofr_pts"])
        h = [
            carry_terms(
                float(cash_row["eod_px"]),
                float(a["coupon_pct"]),
                a["maturity_day"],
                book.market.settlement.loc[day].date(),
                a["delivery"],
            ).financed
            for cash_row, day in ((first_row, trade.entry), (last_row, trade.exit))
        ]
        rebase = (float(a["sofr_bp"]) * h[0] - float(b["sofr_bp"]) * h[1]) / 10_000
        realized = float(path["fin_pts"].sum())
        raw.append(pnl_pts - d_nb)
        adjusted.append(pnl_pts - d_nb - (rebase - realized))
        paths.append(path)
        controls.append(trade)
    raw_abs, adj_abs = np.abs(np.asarray(raw)), np.abs(np.asarray(adjusted))
    result = {
        "control_trades": len(raw),
        "skipped": dict(skipped),
        "raw_share_within_0_02": float((raw_abs <= IDENTITY_TOLERANCE_PTS).mean()),
        "raw_median_abs_pts": float(np.median(raw_abs)),
        "raw_max_abs_pts": float(raw_abs.max()),
        "adjusted_share_within_0_02": float((adj_abs <= IDENTITY_TOLERANCE_PTS).mean()),
        "adjusted_median_abs_pts": float(np.median(adj_abs)),
        "adjusted_p95_abs_pts": float(np.quantile(adj_abs, 0.95)),
        "adjusted_max_abs_pts": float(adj_abs.max()),
        "mean_sessions_held": float(np.mean([len(p) - 1 for p in paths])),
    }
    result["pass"] = result["adjusted_share_within_0_02"] >= 0.95
    return result, paths, controls


def c0_residual_duration(
    book: Book,
    paths: Sequence[pd.DataFrame],
    controls: Sequence[BasisTrade],
    early: Mapping[tuple[str, date], pd.Series] | None = None,
) -> dict[str, Any]:
    """R14: per-root pooled correlation of daily hedged P&L with the futures yield change.

    Diagnostics (not gates): the regression slope (residual duration as a share of DV01), the
    correlation by year, and, when 15:00 marks are given, the correlation with the futures move
    before 15:00 and in 15:00-15:30 (a stale cash clock would load on the late part only).
    """
    by_root: dict[str, list[pd.DataFrame]] = {}
    for path, trade in zip(paths, controls, strict=True):
        frame = path.iloc[1:].assign(year=[d.year for d in path.index[1:]])
        if early is not None:
            intent = trade.intent
            first = book.cash_row(intent.cusip, trade.entry)
            dv01 = float(first["dv01_usd_per_100"]) if first is not None else math.nan
            days = path.index
            late_px = book.px(intent.root, intent.contract_month).reindex(days).to_numpy(float)
            mid_px = early.get((intent.root, intent.contract_month), pd.Series(dtype=float))
            mid = mid_px.reindex(days).to_numpy(float)
            frame = frame.assign(
                late_bp=(-intent.cf * (late_px - mid) / dv01)[1:],
                early_bp=(-intent.cf * (mid[1:] - late_px[:-1]) / dv01),
            )
        by_root.setdefault(trade.intent.root, []).append(frame)
    out: dict[str, Any] = {}
    for root, frames in by_root.items():
        pooled = pd.concat(frames)
        x, y = pooled["hedge_bp"], pooled["gross_bp"]
        block: dict[str, Any] = {
            "trade_days": len(pooled),
            "corr": float(y.corr(x)),
            "slope_gross_on_futures_dy": float(np.cov(y, x)[0, 1] / np.var(x, ddof=1)),
            "corr_by_year": {
                str(k): float(g["gross_bp"].corr(g["hedge_bp"])) for k, g in pooled.groupby("year")
            },
        }
        if "late_bp" in pooled:
            ok = pooled[["late_bp", "early_bp"]].notna().all(axis=1)
            block["days_with_15_00_mark"] = int(ok.sum())
            block["corr_with_move_to_15_00"] = float(y[ok].corr(pooled.loc[ok, "early_bp"]))
            block["corr_with_move_15_00_to_15_30"] = float(y[ok].corr(pooled.loc[ok, "late_bp"]))
        out[root] = block
    everything = pd.concat([f for frames in by_root.values() for f in frames])
    out["all_roots_pooled_corr"] = float(everything["gross_bp"].corr(everything["hedge_bp"]))
    out["pass"] = all(abs(v["corr"]) <= 0.3 for v in out.values() if isinstance(v, dict))
    return out


_EARLY_SQL: Final = """
SELECT session_date, symbol, close
FROM read_parquet($paths, hive_partitioning = false)
WHERE session_date BETWEEN $lo AND $hi AND symbol = ANY($symbols)
  AND CAST(timezone('America/New_York', ts_event) AS TIME) = TIME '14:59:00'
"""


def read_marks_1500(futures_marks: pd.DataFrame) -> dict[tuple[str, date], pd.Series]:
    """Close of the 14:59 New York bar (the 15:00 mark) of each dated contract, development only."""
    symbols = futures_marks[["root", "symbol", "contract_month"]].drop_duplicates()
    out: dict[tuple[str, date], pd.Series] = {}
    with connect_utc() as con:
        for root, group in symbols.groupby("root"):
            base = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
            paths = [
                str(path)
                for year in range(START.year, END.year + 1)
                for path in sorted((base / f"year={year}").glob("*.parquet"))
            ]
            frame = con.execute(
                _EARLY_SQL,
                {"paths": paths, "lo": START, "hi": END, "symbols": list(group["symbol"])},
            ).df()
            months = dict(zip(group["symbol"], group["contract_month"].dt.date, strict=True))
            for symbol, rows in frame.groupby("symbol"):
                days = pd.to_datetime(rows["session_date"]).dt.date
                out[(str(root), months[str(symbol)])] = pd.Series(
                    rows["close"].to_numpy(float), index=days.to_numpy()
                ).sort_index()
    return out


# ---------------------------------------------------------------------------------------------
# Diagnostics
# ---------------------------------------------------------------------------------------------


def carry_split(book: Book, table: pd.DataFrame, run: Run) -> dict[str, Any]:
    """R19: carry (IRR - SOFR accrual) versus net-basis change, bp per unit DV01 per trade."""
    eod = table.loc[table["snapshot"].eq("eod")].set_index(["root", "cm", "cusip", "day"])
    rows = []
    for _, trade in run.trades.iterrows():
        if trade["entry"] < SOFR_START:
            continue
        keys = [
            (trade["root"], trade["contract_month"], trade["cusip"], d)
            for d in (trade["entry"], trade["exit"])
        ]
        if any(k not in eod.index for k in keys):
            continue
        a = eod.loc[keys[0]]
        first, last = (
            book.cash_row(trade["cusip"], trade["entry"]),
            book.cash_row(trade["cusip"], trade["exit"]),
        )
        if first is None or last is None:
            continue
        h = [
            carry_terms(
                float(row["eod_px"]),
                float(a["coupon_pct"]),
                a["maturity_day"],
                book.market.settlement.loc[day].date(),
                a["delivery"],
            ).financed
            for row, day in ((first, trade["entry"]), (last, trade["exit"]))
        ]
        spread = float(a["implied_repo_bp"]) - float(a["sofr_bp"])
        carry_bp = spread * (h[0] - h[1]) / 10_000 / float(first["dv01_usd_per_100"])
        rows.append({"root": trade["root"], "carry_bp": carry_bp, "gross_bp": trade["gross_bp"]})
    frame = pd.DataFrame(rows)
    if frame.empty:
        return {"trades": 0}
    frame = frame.assign(basis_change_bp=frame["gross_bp"] - frame["carry_bp"])
    out = {
        "trades": len(frame),
        "carry_bp_per_trade": float(frame["carry_bp"].mean()),
        "basis_change_bp_per_trade": float(frame["basis_change_bp"].mean()),
        "gross_bp_per_trade": float(frame["gross_bp"].mean()),
    }
    out["by_root"] = {
        root: {
            "trades": len(g),
            "carry_bp_per_trade": float(g["carry_bp"].mean()),
            "basis_change_bp_per_trade": float(g["basis_change_bp"].mean()),
        }
        for root, g in frame.groupby("root")
    }
    return out


def spread_deciles(run: Run) -> dict[str, dict[str, float]]:
    """Pooled IRR - SOFR entry deciles (diagnostic only): net and gross bp per trade."""
    frame = run.trades.loc[np.isfinite(run.trades["spread_bp"].astype(float))]
    bins = pd.qcut(frame["spread_bp"].astype(float), 10, labels=False, duplicates="drop")
    out = {}
    for decile, group in frame.groupby(bins):
        out[f"d{int(decile) + 1}"] = {
            "trades": len(group),
            "spread_bp_median": float(group["spread_bp"].median()),
            "gross_bp_per_trade": float(group["gross_bp"].mean()),
            "net_bp_per_trade": float(group["net_bp"].mean()),
        }
    return out


def cres_daily(prices: pd.DataFrame, market: pnl.Market) -> pd.Series:
    """CRES-1 H1b daily net from the cashrv engine (correlation diagnostic only)."""
    auctions = windows.read_auction_state(sample=SAMPLE)
    holidays = windows.development_holidays()
    morning = marks.read_futures_marks(sample=SAMPLE, morning=True)
    moves = marks.morning_moves(morning, market.sessions)
    survey = curve.survey_universe(prices, auctions, moves, holidays, sample=SAMPLE)
    fits = curve.fit_surveys(survey, market.sessions, sample=SAMPLE)
    plan = cards.plan_variant(market, fits.panel, cards.B18B[0])
    sim = cards.simulate(market, plan)
    return sim.daily["net_bp"]


# ---------------------------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True, kw_only=True)
class Output:
    """Aggregate results and trial rows."""

    code: str
    results: dict[str, Any] = field(default_factory=dict)
    trials: list[dict[str, Any]] = field(default_factory=list)

    def trial(
        self,
        candidate: str,
        metric: str,
        value: float,
        *,
        unit: str,
        n_obs: int,
        note: str = "",
    ) -> None:
        """Append a finite trial row (non-finite values are skipped and noted in results)."""
        if not math.isfinite(float(value)):
            return
        self.trials.append(
            {
                "candidate_id": candidate,
                "run_id": RUN_ID,
                "sample": SAMPLE,
                "metric": metric,
                "value": round(float(value), 6),
                "unit": unit,
                "n_obs": int(n_obs),
                "cost_id": COST_ID,
                "code": self.code,
                "status": "ok",
                "note": note,
            }
        )

    def record_card(self, candidate: str, verdict: Mapping[str, Any]) -> None:
        """Trial rows of one card's gate metrics."""
        m = verdict["metrics"]
        units = {
            "trades": ("count", m["trades"]),
            "net_daily_bp": ("bp", m["sessions"]),
            "net_daily_t": ("t", m["sessions"]),
            "gross_daily_bp": ("bp", m["sessions"]),
            "gross_daily_t": ("t", m["sessions"]),
            "usd_per_day_net": ("usd", m["sessions"]),
            "gross_bp_per_trade": ("bp", m["trades"]),
            "net_bp_per_trade": ("bp", m["trades"]),
            "round_trip_bp_per_trade": ("bp", m["trades"]),
            "gross_over_round_trip": ("ratio", m["trades"]),
            "delayed_gross_bp_per_trade": ("bp", m["delayed_trades"]),
            "stress_net_daily_bp": ("bp", m["sessions"]),
            "net_2018_bp": ("bp", m["sessions"]),
            "net_2019_bp": ("bp", m["sessions"]),
            "net_2020_bp": ("bp", m["sessions"]),
            "net_ex_march_april_2020_bp": ("bp", m["sessions"]),
        }
        for name, (unit, n) in units.items():
            self.trial(candidate, name, float(m[name]), unit=unit, n_obs=int(n))
        for gate, state in verdict["gates"].items():
            self.trial(candidate, f"gate_{gate}", int(state), unit="bool", n_obs=m["sessions"])

    def save(self) -> None:
        """Write results.json and trials.jsonl."""
        (OUT / "results.json").write_text(
            json.dumps(_clean(self.results), indent=2, sort_keys=False) + "\n", encoding="utf-8"
        )
        with (OUT / "trials.jsonl").open("w", encoding="utf-8") as handle:
            handle.writelines(json.dumps(row) + "\n" for row in self.trials)


def _clean(value: Any) -> Any:
    match value:
        case Mapping():
            out: Any = {str(k): _clean(v) for k, v in value.items()}
        case list() | tuple():
            out = [_clean(v) for v in value]
        case bool() | str() | None:
            out = value
        case int() | np.integer():
            out = int(value)
        case float() | np.floating():
            out = _finite(float(value))
        case date():
            out = value.isoformat()
        case _:
            out = str(value)
    return out


def figures(b1: Mapping[str, Run], b2: Mapping[str, Run]) -> None:
    """Second aggregate figure (the first is C0's): cumulative daily net of the B1 and B2 rules."""
    runs_all = {f"LBASIS-1 {k}": v for k, v in b1.items()} | {
        f"ROLLFV-1 {k}": v for k, v in b2.items()
    }
    for name, runs, title in (
        ("fig2_cumulative_net.png", runs_all, "Cumulative daily net, development"),
    ):
        fig = Figure(figsize=(8, 4))
        FigureCanvasAgg(fig)
        axis = fig.add_subplot()
        for label, run in runs.items():
            series = run.daily["net_bp"].cumsum()
            axis.plot(pd.to_datetime(list(series.index)), series.to_numpy(), label=label, lw=1.2)
        axis.axhline(0, color="grey", lw=0.6)
        axis.set(title=title, xlabel="Session", ylabel="Cumulative net, bp per USD 3k DV01 unit")
        axis.legend(frameon=False, fontsize=8)
        fig.savefig(OUT / name, dpi=150, bbox_inches="tight")


def last_dates(**frames: pd.Series | Sequence[date]) -> dict[str, str]:
    """The last date read per source, asserted inside the window."""
    out = {}
    for name, values in frames.items():
        last = max(pd.to_datetime(list(values))).date()
        if last > END:
            msg = f"{name} read a date after the development window: {last}"
            raise AssertionError(msg)
        out[name] = last.isoformat()
    return out


# ---------------------------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------------------------


def build_book(
    prices: pd.DataFrame,
    futures_marks: pd.DataFrame,
    rates: pd.DataFrame,
    held: Mapping[str, pd.DataFrame],
) -> Book:
    """Cash marks, financing and costs (cashrv) plus the dated 15:30 futures marks."""
    holidays = windows.development_holidays()
    market = pnl.prepare_market(
        prices,
        held,
        rates,
        pnl.OrderCosts(models=desk_cost.load()),
        holidays,
        early=windows.EARLY_CLOSES,
        sample=SAMPLE,
    )
    calendar = Calendar(
        sessions=market.sessions,
        full=frozenset(market.full_sessions),
        holidays=frozenset(holidays),
    )
    return Book(market=market, calendar=calendar, futures=futures_series(futures_marks))


type B1Plans = dict[str, tuple[BasisVariant, list[BasisTrade], Counter[str]]]


def plan_b1(output: Output, book: Book, rows: pd.DataFrame) -> B1Plans:
    """Order slates of H1, S1, S2 and their round trips per root (no return is computed)."""
    plans: B1Plans = {}
    for variant in B1_VARIANTS:
        trades, skipped = fill_b1(book, b1_intents(rows, book.calendar, variant), variant.hold)
        plans[variant.candidate_id] = (variant, trades, skipped)
    output.results["b1_round_trips_bp_by_root"] = {
        cid: round_trips(book, trades) for cid, (_, trades, _) in plans.items()
    }
    output.results["b1_trade_counts"] = {
        cid: {
            "trades": len(t),
            "by_root": dict(Counter(trade.intent.root for trade in t)),
            "skipped": dict(s),
        }
        for cid, (_, t, s) in plans.items()
    }
    output.save()
    return plans


def run_b1(
    output: Output, book: Book, table: pd.DataFrame, rows: pd.DataFrame, plans: B1Plans
) -> dict[str, Run]:
    """B1 H1, S1, S2 returns, gates and diagnostics (after ``plan_b1``)."""
    runs: dict[str, Run] = {}
    cards_out: dict[str, Any] = {}
    for cid, (_, trades, _) in plans.items():
        base = simulate_b1(book, trades)
        delayed_trades = [t for t in (shift_b1(book, t) for t in trades) if t is not None]
        delayed = simulate_b1(book, delayed_trades)
        verdict = gates(base, delayed, two_of_three=False)
        verdict["by_root"] = group_table(base.trades, ["root"])
        verdict["by_year"] = group_table(base.trades, ["year"])
        verdict["by_root_year"] = group_table(base.trades, ["root", "year"])
        verdict["forced_exits"] = int(base.trades["forced"].sum())
        verdict["usd_per_day_gross"] = verdict["metrics"]["gross_daily_bp"] * DV01_USD
        cards_out[cid] = verdict
        output.record_card(cid, verdict)
        runs[cid] = base
    h1 = runs["LBASIS-1/H1/uncond10"]
    diag: dict[str, Any] = {}
    diag["carry_split"] = carry_split(book, table, h1)
    diag["irr_minus_sofr_deciles"] = spread_deciles(h1)
    idx = pd.DatetimeIndex(pd.to_datetime(list(h1.daily.index)))
    spring = (idx >= pd.Timestamp(SPRING[0])) & (idx <= pd.Timestamp(SPRING[1]))
    diag["march_april_2020"] = {
        "sessions": int(spring.sum()),
        "net_daily_bp": float(h1.daily["net_bp"][spring].mean()),
        "net_sum_bp": float(h1.daily["net_bp"][spring].sum()),
        "trades_entered": int(h1.trades["entry"].between(SPRING[0], SPRING[1]).sum()),
        "net_bp_per_trade_entered": float(
            h1.trades.loc[h1.trades["entry"].between(SPRING[0], SPRING[1]), "net_bp"].mean()
        ),
    }
    bgcr_market = replace(
        book.market,
        financing=financing.financing_fractions(
            read_bgcr(), book.market.sessions, list(book.market.settlement.dt.date)
        ),
    )
    bgcr_book = replace(book, market=bgcr_market)
    h1_trades = plans["LBASIS-1/H1/uncond10"][1]
    bgcr = simulate_b1(bgcr_book, h1_trades)
    diag["bgcr_financing"] = {
        "net_daily_bp": float(bgcr.daily["net_bp"].mean()),
        "net_daily_t": cards.se_floor(bgcr.daily["net_bp"]).t,
        "net_bp_per_trade": float(bgcr.trades["net_bp"].mean()),
    }
    z3n_rows = rows.loc[rows["root"].eq("Z3N") & rows["day"].ge(Z3N_START)]
    z3n_variant = BasisVariant(candidate_id="LBASIS-1/D/z3n10", roots=("Z3N",))
    z3n_trades, z3n_skipped = fill_b1(book, b1_intents(z3n_rows, book.calendar, z3n_variant), 10)
    z3n_daily_sessions = book.calendar.between(Z3N_START, END)
    if z3n_trades:
        z3n = simulate_b1(book, z3n_trades)
        z = z3n.daily.loc[z3n_daily_sessions]
        diag["z3n"] = {
            "trades": len(z3n.trades),
            "skipped": dict(z3n_skipped),
            "round_trip_bp_per_trade": float(z3n.trades["cost_bp"].mean()),
            "gross_bp_per_trade": float(z3n.trades["gross_bp"].mean()),
            "net_bp_per_trade": float(z3n.trades["net_bp"].mean()),
            "net_daily_bp": float(z["net_bp"].mean()),
            "net_daily_t": cards.se_floor(z["net_bp"]).t,
        }
    output.results["b1"] = cards_out
    output.results["b1_diagnostics"] = diag
    return runs


def plan_b2_all(output: Output, book: Book, table: pd.DataFrame) -> list[RollTrade]:
    """B2 order slate and round trips per root (no return is computed)."""
    signals = b2_signals(table.loc[table["root"].isin(ROOTS)], book.calendar)
    trades, skipped = plan_b2(book, signals)
    rt = {root: 4 * book.market.costs.per_order_bp(root) for root in ROOTS}
    output.results["b2_round_trips_bp_by_root"] = rt
    output.results["b2_trade_counts"] = {
        "trades": len(trades),
        "by_root": dict(Counter(t.root for t in trades)),
        "long_short": dict(Counter("long" if t.side > 0 else "short" for t in trades)),
        "skipped": dict(skipped),
        "fallback_entries": sum(t.fallback_entry for t in trades),
        "late_exits": sum(t.late_exit for t in trades),
        "signal_days": len(signals),
        "signal_days_fallback": sum(s.fallback for s in signals.values()),
    }
    output.save()
    return trades


def run_b2(output: Output, book: Book, trades: Sequence[RollTrade]) -> dict[str, Run]:
    """B2 H1 and S1 returns and gates (after ``plan_b2_all``)."""
    tff = read_tff()
    output.results["last_dates_read"]["cftc_tff_available_at"] = (
        tff["available_at"].max().tz_convert("America/New_York").date().isoformat()
    )
    am_trades = [t for t in trades if am_filter(tff, t.root, t.entry)]
    runs: dict[str, Run] = {}
    out: dict[str, Any] = {}
    for cid, chosen in (("ROLLFV-1/H1/fnd", trades), ("ROLLFV-1/S1/am", am_trades)):
        base = simulate_b2(book, chosen)
        delayed = simulate_b2(
            book, [t for t in (shift_b2(book, t) for t in chosen) if t is not None]
        )
        verdict = gates(base, delayed, two_of_three=True)
        if len(base.trades):
            verdict["by_root"] = group_table(base.trades, ["root"])
            verdict["by_year"] = group_table(base.trades, ["year"])
            verdict["by_side"] = group_table(base.trades, ["side"])
            verdict["mean_sessions_held"] = float(np.mean([len(p) - 1 for p in base.paths]))
        out[cid] = verdict
        output.record_card(cid, verdict)
        runs[cid] = base
    output.results["b2"] = out
    return runs


def c0_figure(residual: Mapping[str, Any]) -> None:
    """Aggregate C0.3 figure: hedged-P&L correlation with the futures yield change by root/year."""
    roots = [r for r in ROOTS if r in residual]
    fig = Figure(figsize=(8, 4))
    FigureCanvasAgg(fig)
    axis = fig.add_subplot()
    width = 0.2
    for k, year in enumerate(("2018", "2019", "2020")):
        values = [residual[r]["corr_by_year"].get(year, math.nan) for r in roots]
        axis.bar(np.arange(len(roots)) + (k - 1.5) * width, values, width, label=year)
    axis.bar(
        np.arange(len(roots)) + 1.5 * width,
        [residual[r]["corr"] for r in roots],
        width,
        label="2018-2020",
        color="black",
    )
    axis.axhline(0.3, color="red", lw=0.8, ls="--", label="C0.3 limit 0.3")
    axis.set_xticks(np.arange(len(roots)), roots)
    axis.set(
        title="C0.3: daily long-basis P&L vs futures yield change (control trades)",
        xlabel="Root",
        ylabel="Pearson correlation",
    )
    axis.legend(frameon=False, fontsize=8, loc="upper left")
    fig.savefig(OUT / "fig1_c0_residual_duration.png", dpi=150, bbox_inches="tight")


def record_c0(
    output: Output, irr: Mapping[str, Any], identity: Mapping[str, Any], residual: Mapping[str, Any]
) -> None:
    """Trial rows of the C0 checks."""
    for label in ("first_front_session", "fnd_minus_2"):
        block = irr[label]
        output.trial(
            "LBASIS-1/C0/irr",
            f"share_within_2bp_{label}",
            block["share_within_2bp"],
            unit="share",
            n_obs=block["contract_expiries"],
        )
    output.trial("LBASIS-1/C0/irr", "pass", int(irr["pass"]), unit="bool", n_obs=1)
    n = identity["control_trades"]
    for metric in ("raw_share_within_0_02", "adjusted_share_within_0_02", "adjusted_max_abs_pts"):
        unit = "points" if metric.endswith("pts") else "share"
        output.trial("LBASIS-1/C0/identity", metric, identity[metric], unit=unit, n_obs=n)
    output.trial("LBASIS-1/C0/identity", "pass", int(identity["pass"]), unit="bool", n_obs=1)
    for root in ROOTS:
        if root in residual:
            block = residual[root]
            output.trial(
                "LBASIS-1/C0/residual_duration",
                f"corr_{root}",
                block["corr"],
                unit="corr",
                n_obs=block["trade_days"],
            )
    output.trial(
        "LBASIS-1/C0/residual_duration", "pass", int(residual["pass"]), unit="bool", n_obs=1
    )


def main() -> int:
    """C0 (stop on failure), then B1, then B2, on development only."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    output = Output(code=code)
    output.results = {
        "run_id": RUN_ID,
        "sample": SAMPLE,
        "window": [START.isoformat(), END.isoformat()],
        "cost_id": COST_ID,
        "code_sha256": code,
        "rulings": list(RULINGS),
    }
    table = read_basis()
    prices = windows.read_cash_prices(sample=SAMPLE)
    futures_marks = basis_data.read_futures_marks(START, END, panel_version="v2")
    rates = financing.read_rates(sample=SAMPLE)
    held = marks.read_futures_marks(sample=SAMPLE)
    book = build_book(prices, futures_marks, rates, held)
    early = read_marks_1500(futures_marks)
    rows = decision_rows(table)
    output.results["last_dates_read"] = last_dates(
        basis_table=table["day"],
        fedinvest=pd.to_datetime(prices["date"]),
        futures_marks_basis=futures_marks["session_date"],
        futures_marks_cashrv=[d for frame in held.values() for d in frame.index],
        futures_marks_15_00=[d for series in early.values() for d in series.index],
        sofr_effr=pd.to_datetime(rates["date"]).dt.tz_localize(None),
    )
    # ---- C0: no card return is computed unless all three pass
    irr = c0_irr(book, table)
    identity, paths, controls = c0_identity(book, table, rows)
    residual = c0_residual_duration(book, paths, controls, early)
    output.results["c0"] = {
        "irr_vs_realized_carry": irr,
        "identity": identity,
        "residual_duration": residual,
        "pass": bool(irr["pass"] and identity["pass"] and residual["pass"]),
    }
    record_c0(output, irr, identity, residual)
    c0_figure(residual)
    output.save()
    # ---- order slates and round trips (costs only), stated before any return
    plans = plan_b1(output, book, rows)
    b2_trades = plan_b2_all(output, book, table)
    if not output.results["c0"]["pass"]:
        failed = [
            k
            for k in ("irr_vs_realized_carry", "identity", "residual_duration")
            if not output.results["c0"][k]["pass"]
        ]
        output.results["stopped"] = f"C0 failed ({', '.join(failed)}): no card return was computed"
        output.save()
        return 1
    b1 = run_b1(output, book, table, rows, plans)
    output.save()
    b2 = run_b2(output, book, b2_trades)
    output.save()
    eom = read_eom_daily()
    output.results["last_dates_read"]["eom1_daily"] = max(eom.index).isoformat()
    h1 = b1["LBASIS-1/H1/uncond10"].daily["net_bp"]
    cres = cres_daily(prices, book.market)
    output.results["b1_diagnostics"]["correlations"] = {
        "cres1_h1b_daily_net": float(h1.corr(cres.reindex(h1.index).fillna(0.0))),
        "eom1_daily_net": float(h1.corr(eom.reindex(h1.index).fillna(0.0))),
        "eom1_days_nonzero": int(eom.reindex(h1.index).fillna(0.0).ne(0).sum()),
    }
    figures(
        {cid.split("/", 1)[1]: run for cid, run in b1.items()},
        {cid.split("/", 1)[1]: run for cid, run in b2.items()},
    )
    output.save()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
