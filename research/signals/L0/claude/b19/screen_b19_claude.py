"""L0 batch 19, independent second screen (Claude): B1 LBASIS-1 H1 and C0 check 2 only.

Binding pre-registration: ``research/signals/L0/batch_2026-12-08_b19_basis.md`` (gates from
``batch_2026-12-08_b18b_cash.md``). Written blind to ``src/ustalpha/cashrv/``,
``src/ustalpha/basisrv/`` and ``research/signals/L0/codex/``. Run from the worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b19/screen_b19_claude.py

Writes ``results.json``, ``trials.jsonl`` and one aggregate figure next to this file: no price
level, no trade ledger and no desk-cost parameter.

Rulings (written before any return was computed; the conservative option where the card is silent)
---------------------------------------------------------------------------------------------------
- R1 Window and reads. Development is 2018-01-02..2020-12-31. A session is a FedInvest price date
  in that window (each is also a CME session of all six roots; asserted). Reads: basis v1
  partitions 2018-2020 filtered to sessions <= 2020-12-31; futures marks from
  ``basis.read_futures_marks(end=2020-12-31)``; FedInvest prices from ``cash.prices`` with
  ``end=2020-12-31``; NY Fed reference-rate partitions 2018-2020 filtered to dates <= 2020-12-31.
  Nothing dated 2021 or later is read (asserted; last dates printed). A trade whose scheduled exit
  lies after the last session is not entered; a trade whose deferred exit would lie after it is
  dropped and counted.
- R2 Decision (13:00 New York). On session t, per root, the only input is the basis row with
  ``snapshot == "survey"``, ``contract_position == "front"`` and ``cusip == ctd_cusip`` whose
  ``available_at`` is at or before 13:00 New York on t. It names the contract and the CTD. No such
  row: no trade that day in that root. Execution data (EOD cash and 15:30 marks) never enter the
  decision; the delay and FND checks use only the session calendar, known in advance.
- R3 Early closes. The SIFMA 14:00 cash early closes of 2018-2020 (``EARLY_CLOSES``) are not
  entry days and not mark days (open trades carry their last marks); an exit due on one moves to
  the next full session.
- R4 Execution. Entry at session t's 15:30 snapshot: the CTD's ``eod_px`` and the contract's
  15:30 mark (last one-minute close 15:00-15:30 New York, ``read_futures_marks`` ``eod``). Batch
  18b spike rule: no entry if |eod yield - buy yield| on t exceeds 10 bp; no entry without both
  prices. Yields use the street convention at the T+1 Fedwire settlement date of the basis table.
- R5 Hold and exit. One new trade per root per day; the scheduled exit is the 10th session after
  entry (moved forward past early closes). Exit at the first session on or after it with both
  prices; if the cash spike check fails there, the first of the next three sessions with both
  prices that passes, failing all, the third (forced).
- R6 First notice. FND = the last session before the first day of the contract month. An entry
  is allowed only if its scheduled exit (after R3) is at least 2 sessions before FND (exit index
  <= FND index - 2), so no position is held after the 15:30 mark of FND - 2. FND - 3 is reported
  as a sensitivity. The volume-roll front stays the held contract through every hold (asserted).
- R7 Accounting, per 100 face of the CTD. Long cash: dirty value change between the T+1 Fedwire
  settlement dates of the mark days (basis table ``cash_settle_date``), plus coupons with
  nominal coupon date in (entry settle, mark settle], minus financing of the entry dirty price,
  actual/360, each calendar night at the latest SOFR dated on or before that night (EFFR before
  SOFR's first date 2018-04-02; BGCR as a diagnostic). Short futures: CF x futures price change
  (the CF ratio hedge, fractional contracts, no variation-margin interest). Daily mark-to-market
  telescopes exactly to the trade P&L (asserted to 1e-9).
- R8 Units. P&L in yield bp per unit CTD DV01 = points / (DV01 per 100 in points per bp, a
  +-0.5 bp bump of the entry ``eod_px`` yield at entry settlement). USD = bp x 3,000.
- R9 Costs desk-v1 at USD 3k DV01 per order (the hedge's DV01 equals the cash DV01): cash order
  at the CTD's nearest cash bucket by remaining maturity at t (2, 3, 5, 7, 10, 20, 30 years; a
  tie takes the costlier bucket) and the futures order at its root; four orders per trade, each
  booked on its order day. Stress: every order doubled plus SOFR + 10 bp on the financing.
- R10 Statistics. Daily net = sum over open trades, every development session (zero when flat).
  SE = max(iid, Newey-West Bartlett lag 10, lag 21); gate t >= 2.0. Regimes are sums of daily net
  by P&L date: 2018-2019, 2020, and the window without March-April 2020. Gross gate: mean gross
  per trade >= 3 x mean round trip. Delay: the same trade list entered one session later (dropped
  if that session cannot be traded) with the scheduled exit one session later, same exit rule;
  gate: mean gross per trade > 0. Cost stress gate: daily mean net > 0.
- R11 C0 check 2. Net basis (NB) is the basis table's ``net_basis_sofr_pts`` of the trade's CTD
  and contract at the EOD snapshot. Set A: every H1 trade with an NB on its entry and exit days.
  Set B (the literal reading): per contract, one trade entered on the first session the contract
  is the front with a valid decision and entry, held to the last pre-FND exit (FND - 2). The
  literal test is |P&L points - (NB exit - NB entry)| <= 0.02 for every trade in A and in B; it
  decides. Also reported: the accounting residual after removing the flat-rate revaluation term
  (r0 H0 - r1 H1 - financing), which isolates prices, accrual, coupons and CF.
- R12 P&L split per trade: carry = (IRR0 - r0) x (H0 - H1) / 10,000 (entry implied repo minus
  entry SOFR earned on the financed exposure that ran off), net-basis change = the rest; also
  cash carry (accrual + coupons - financing) versus gross-basis change (dP - CF dF). H is the
  basis-table definition (dirty x days to last delivery less coupons x days remaining, / 360).
- R13 Z3N is a diagnostic in the card and is not run here.
"""

import hashlib
import json
import math
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, time
from pathlib import Path
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.data import basis, cash
from ustalpha.eval import desk_cost

type FloatArray = npt.NDArray[np.float64]
type BoolArray = npt.NDArray[np.bool_]

HERE: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
CANDIDATE: Final = "LBASIS-1/H1/uncond10"
C0_ID: Final = "LBASIS-1/C0/check2"
DEV_START: Final = date(2018, 1, 2)
DEV_END: Final = date(2020, 12, 31)
ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
HOLD: Final = 10
FND_GAP: Final = 2
SPIKE_BP: Final = 10.0
SPIKE_TRIES: Final = 3
DECISION_CLOCK: Final = time(13, 0)
NEW_YORK: Final = ZoneInfo("America/New_York")
SIZE_K: Final = desk_cost.DECISION_K
USD_PER_BP: Final = 1000.0 * SIZE_K
SOFR_START: Final = date(2018, 4, 2)
FUND_STRESS_BP: Final = 10.0
IDENTITY_TOL_PTS: Final = 0.02
NW_LAGS: Final = (10, 21)
# SIFMA recommended 14:00 early closes (day before Good Friday, Friday before Memorial Day, day
# before Independence Day, day after Thanksgiving, Christmas Eve, New Year's Eve), 2018-2020.
EARLY_CLOSES: Final = frozenset(
    {
        date(2018, 3, 29),
        date(2018, 5, 25),
        date(2018, 7, 3),
        date(2018, 11, 23),
        date(2018, 12, 24),
        date(2018, 12, 31),
        date(2019, 4, 18),
        date(2019, 5, 24),
        date(2019, 7, 3),
        date(2019, 11, 29),
        date(2019, 12, 24),
        date(2019, 12, 31),
        date(2020, 4, 9),
        date(2020, 5, 22),
        date(2020, 7, 2),
        date(2020, 11, 27),
        date(2020, 12, 24),
        date(2020, 12, 31),
    }
)
CASH_BUCKETS: Final = {
    2: "UST2YR",
    3: "UST3YR",
    5: "UST5YR",
    7: "UST7YR",
    10: "UST10YR",
    20: "UST20YR",
    30: "UST30YR",
}


# ------------------------------------------------------------------------------- bond arithmetic


def _d(x: date | pd.Timestamp | np.datetime64) -> np.datetime64:
    return np.datetime64(pd.Timestamp(x).date(), "D")


def accrued_pts(settle: date, coupon_pct: float, maturity: date) -> float:
    """Accrued interest per 100 at ``settle`` (actual/actual, regular semiannual coupons)."""
    prev, nxt, _ = cash.coupon_period(np.array([_d(settle)]), np.array([_d(maturity)]))
    days = float((np.datetime64(_d(settle)) - prev[0]).astype(np.int64))
    period = float((nxt[0] - prev[0]).astype(np.int64))
    return coupon_pct / 2 * days / period


def coupons_between(s0: date, s1: date, maturity: date) -> int:
    """Number of nominal coupon dates c with s0 < c <= s1 (both before or at maturity)."""
    if s1 < s0:
        msg = "coupon window must run forward"
        raise ValueError(msg)
    _, _, n = cash.coupon_period(np.array([_d(s0), _d(s1)]), np.array([_d(maturity)] * 2))
    return int(n[0] - n[1])


def coupon_dates_between(s0: date, s1: date, maturity: date) -> list[date]:
    """Nominal coupon dates c with s0 < c <= s1, ascending."""
    out: list[date] = []
    day = s0
    while True:
        _, nxt, _ = cash.coupon_period(np.array([_d(day)]), np.array([_d(maturity)]))
        c = pd.Timestamp(nxt[0]).date()
        if c > s1 or c > maturity:
            return out
        out.append(c)
        day = c


def dv01_per100(clean: float, coupon_pct: float, maturity: date, settle: date) -> float:
    """Price points per 100 per 1 bp of yield, from a +-0.5 bp bump of the street yield."""
    y = cash.yield_from_price(
        np.array([clean]), np.array([coupon_pct]), np.array([_d(maturity)]), np.array([_d(settle)])
    )
    up = cash.price_from_yield(
        y - 0.005, np.array([coupon_pct]), np.array([_d(maturity)]), np.array([_d(settle)])
    )
    dn = cash.price_from_yield(
        y + 0.005, np.array([coupon_pct]), np.array([_d(maturity)]), np.array([_d(settle)])
    )
    return float(up[0] - dn[0])


def yield_pct(clean: float, coupon_pct: float, maturity: date, settle: date) -> float:
    """Street-convention yield in percent."""
    return float(
        cash.yield_from_price(
            np.array([clean]),
            np.array([coupon_pct]),
            np.array([_d(maturity)]),
            np.array([_d(settle)]),
        )[0]
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Bond:
    """Static terms of one CTD for one contract."""

    cusip: str
    coupon_pct: float
    maturity: date
    cf: float
    delivery: date


def exposure_h(bond: Bond, clean: float, settle: date) -> float:
    """Financed exposure H (points x years-of-360): dirty x days - coupons x days left, / 360."""
    dirty = clean + accrued_pts(settle, bond.coupon_pct, bond.maturity)
    days = (bond.delivery - settle).days
    paid = sum(
        bond.coupon_pct / 2 * (bond.delivery - c).days
        for c in coupon_dates_between(settle, bond.delivery, bond.maturity)
    )
    return (dirty * days - paid) / 360


def income_pts(bond: Bond, settle: date) -> float:
    """Cash income to last delivery: accrued at delivery - accrued at settle + coupons."""
    n = coupons_between(settle, bond.delivery, bond.maturity)
    return (
        accrued_pts(bond.delivery, bond.coupon_pct, bond.maturity)
        - accrued_pts(settle, bond.coupon_pct, bond.maturity)
        + n * bond.coupon_pct / 2
    )


def implied_repo_bp(bond: Bond, clean: float, fut: float, settle: date) -> float:
    """Implied repo, annual act/360 bp: (income - gross basis) / H."""
    gross = clean - fut * bond.cf
    return 1e4 * (income_pts(bond, settle) - gross) / exposure_h(bond, clean, settle)


def net_basis_pts(bond: Bond, clean: float, fut: float, settle: date, rate_bp: float) -> float:
    """Net basis = gross basis - (income - rate x H)."""
    gross = clean - fut * bond.cf
    carry = income_pts(bond, settle) - rate_bp / 1e4 * exposure_h(bond, clean, settle)
    return gross - carry


# --------------------------------------------------------------------------------- funding curve


@dataclass(frozen=True, slots=True)
class NightRates:
    """Cumulative nightly financing rate: ``cum[k]`` = sum of rate_bp over nights before day k."""

    start: date
    cum_bp: FloatArray
    night_bp: FloatArray

    def financing_pts(self, dirty: float, s0: date, s1: date, add_bp: float = 0.0) -> float:
        """Financing of ``dirty`` from settlement s0 to s1 (nights s0..s1-1), actual/360."""
        i0, i1 = (s0 - self.start).days, (s1 - self.start).days
        if i0 < 0 or i1 >= len(self.cum_bp) or i1 < i0:
            msg = f"financing nights {s0}..{s1} outside the rate calendar"
            raise ValueError(msg)
        total = self.cum_bp[i1] - self.cum_bp[i0] + add_bp * (i1 - i0)
        return float(dirty * total / 1e4 / 360)

    def rate_bp(self, night: date) -> float:
        """Rate for one calendar night (bp)."""
        return float(self.night_bp[(night - self.start).days])


def night_rates(dated: pd.Series, start: date, end: date) -> NightRates:
    """Calendar-night rates: each night takes the latest dated fixing on or before it.

    Args:
        dated: Fixing in bp indexed by its (naive) observation date.
        start: First night.
        end: Last night (inclusive); ``cum_bp`` has one extra entry for settlement on end + 1.
    """
    days = pd.date_range(start, end, freq="D")
    s = dated.sort_index()
    if s.index.has_duplicates:
        msg = "duplicate fixing dates"
        raise ValueError(msg)
    nightly = s.reindex(s.index.union(days)).ffill().reindex(days)
    if nightly.isna().any():
        msg = "a financing night precedes the first fixing"
        raise ValueError(msg)
    arr = nightly.to_numpy(float)
    return NightRates(start, np.concatenate([[0.0], np.cumsum(arr)]), arr)


# ------------------------------------------------------------------------------- calendar rules


def decision_rows(survey: pd.DataFrame, session: date) -> pd.DataFrame:
    """Front-contract CTD survey rows usable at 13:00 New York on ``session`` (one per root).

    Args:
        survey: Basis rows with ``session_date``, ``snapshot``, ``contract_position``, ``cusip``,
            ``ctd_cusip``, ``root``, ``contract_month`` and UTC ``available_at``.
        session: Decision session.
    """
    cutoff = pd.Timestamp.combine(session, DECISION_CLOCK).tz_localize(NEW_YORK).tz_convert("UTC")
    keep = (
        survey["session_date"].eq(pd.Timestamp(session))
        & survey["snapshot"].eq("survey")
        & survey["contract_position"].eq("front")
        & survey["cusip"].eq(survey["ctd_cusip"])
        & survey["available_at"].le(cutoff)
    )
    rows = survey.loc[keep]
    if rows["root"].duplicated().any():
        msg = f"more than one decision row per root on {session}"
        raise ValueError(msg)
    return rows


def next_full(i: int, full: BoolArray) -> int:
    """First index >= i that is a full (not early-close) session; len(full) if none."""
    n = len(full)
    while i < n and not full[i]:
        i += 1
    return i


def fnd_index(contract_month: date, sessions: Sequence[date]) -> int:
    """Index of the first notice day: last session before the contract month's first day.

    If the contract month starts after the last session, the FND lies beyond the calendar and a
    large index is returned (every in-window exit is then at least two sessions before it).
    """
    pos = int(np.searchsorted(np.array(sessions, dtype="datetime64[D]"), _d(contract_month)))
    if pos >= len(sessions):
        return len(sessions) + 10_000
    if pos == 0:
        msg = "contract month starts before the calendar"
        raise ValueError(msg)
    return pos - 1


def entry_allowed(exit_idx: int, fnd_idx: int, gap: int = FND_GAP) -> bool:
    """FND rule: the scheduled exit is at least ``gap`` sessions before first notice day."""
    return exit_idx <= fnd_idx - gap


def choose_exit(sched: int, priced: BoolArray, spike_ok: BoolArray) -> int | None:
    """Batch 18b exit rule on session indices.

    The first priced session >= sched; on a cash spike there, the first of the next three priced
    sessions that passes, failing all, the third (forced). None past the calendar.
    """
    n = len(priced)
    j = sched
    while j < n and not priced[j]:
        j += 1
    if j >= n:
        return None
    if spike_ok[j]:
        return j
    tries: list[int] = []
    k = j + 1
    while k < n and len(tries) < SPIKE_TRIES:
        if priced[k]:
            tries.append(k)
            if spike_ok[k]:
                return k
        k += 1
    return tries[-1] if len(tries) == SPIKE_TRIES else None


# ---------------------------------------------------------------------------------- trade engine


@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """Market series of one (root, contract, CTD) on the session calendar (NaN = no price)."""

    bond: Bond
    root: str
    contract_month: date
    clean: FloatArray  # eod_px
    buy: FloatArray  # buy_px
    fut: FloatArray  # 15:30 mark
    full: BoolArray  # not an early close
    settle: Sequence[date]
    spike_ok: BoolArray  # |eod yield - buy yield| <= 10 bp (False if either price is missing)

    @property
    def priced(self) -> BoolArray:
        """Session has both prices and is a full session."""
        return np.isfinite(self.clean) & np.isfinite(self.fut) & self.full


def spike_flags(
    bond: Bond, clean: FloatArray, buy: FloatArray, settle: Sequence[date]
) -> BoolArray:
    """Batch 18b spike check per session: |eod yield - buy yield| <= 10 bp."""
    out = np.zeros(len(clean), dtype=bool)
    idx = np.flatnonzero(np.isfinite(clean) & np.isfinite(buy))
    if not len(idx):
        return out
    st = np.array([_d(settle[int(i)]) for i in idx])
    cpn = np.full(len(idx), bond.coupon_pct)
    mat = np.full(len(idx), _d(bond.maturity))
    ye = cash.yield_from_price(clean[idx], cpn, mat, st)
    yb = cash.yield_from_price(buy[idx], cpn, mat, st)
    out[idx] = np.abs(ye - yb) * 100 <= SPIKE_BP
    return out


@dataclass(slots=True, kw_only=True)
class Trade:
    """One long-basis trade and its daily P&L (points per 100 face of the CTD)."""

    root: str
    contract_month: date
    cusip: str
    entry: int
    exit: int
    dv01: float
    pnl_pts: float
    daily_pts: FloatArray  # P&L on sessions entry+1..exit
    cash_carry_pts: float
    gross_basis_chg_pts: float
    stress_fin_extra_pts: float
    bgcr_fin_delta_pts: float
    cost_bp: float = 0.0
    bucket: int = 0
    extras: dict[str, float] = field(default_factory=dict)

    @property
    def gross_bp(self) -> float:
        """Trade gross in bp per unit DV01."""
        return self.pnl_pts / self.dv01


def run_trade(
    leg: Leg,
    entry: int,
    exit_: int,
    rates: NightRates,
    bgcr: NightRates | None = None,
) -> Trade:
    """Long CTD (per 100 face) against CF futures from ``entry`` to ``exit_`` 15:30 marks.

    Daily marks: a session that is priced and passes the spike check marks both legs; otherwise
    the last marks carry. The cumulative P&L at the exit equals the trade P&L by construction.
    """
    b = leg.bond
    p0, f0, s0 = leg.clean[entry], leg.fut[entry], leg.settle[entry]
    a0 = accrued_pts(s0, b.coupon_pct, b.maturity)
    dirty0 = p0 + a0
    dv01 = dv01_per100(p0, b.coupon_pct, b.maturity, s0)
    ok = leg.priced & leg.spike_ok
    ok[exit_] = True  # the chosen exit always marks (forced exits included)
    cum_prev, p_m, f_m = 0.0, p0, f0
    daily = np.zeros(exit_ - entry)
    for k, i in enumerate(range(entry + 1, exit_ + 1)):
        if ok[i]:
            p_m, f_m = leg.clean[i], leg.fut[i]
        s = leg.settle[i]
        cpn = coupons_between(s0, s, b.maturity) * b.coupon_pct / 2
        fin = rates.financing_pts(dirty0, s0, s)
        cash_leg = p_m + accrued_pts(s, b.coupon_pct, b.maturity) - dirty0 + cpn - fin
        cum = cash_leg - b.cf * (f_m - f0)
        daily[k] = cum - cum_prev
        cum_prev = cum
    s1 = leg.settle[exit_]
    p1, f1 = leg.clean[exit_], leg.fut[exit_]
    cpn = coupons_between(s0, s1, b.maturity) * b.coupon_pct / 2
    fin = rates.financing_pts(dirty0, s0, s1)
    a1 = accrued_pts(s1, b.coupon_pct, b.maturity)
    pnl = (p1 + a1 - dirty0 + cpn - fin) - b.cf * (f1 - f0)
    if not math.isclose(pnl, cum_prev, rel_tol=0.0, abs_tol=1e-9):
        msg = "daily marks do not telescope to the trade P&L"
        raise AssertionError(msg)
    stress = rates.financing_pts(dirty0, s0, s1, FUND_STRESS_BP) - fin
    bg = 0.0 if bgcr is None else bgcr.financing_pts(dirty0, s0, s1) - fin
    return Trade(
        root=leg.root,
        contract_month=leg.contract_month,
        cusip=b.cusip,
        entry=entry,
        exit=exit_,
        dv01=dv01,
        pnl_pts=pnl,
        daily_pts=daily,
        cash_carry_pts=(a1 - a0) + cpn - fin,
        gross_basis_chg_pts=(p1 - p0) - b.cf * (f1 - f0),
        stress_fin_extra_pts=stress,
        bgcr_fin_delta_pts=bg,
    )


# ----------------------------------------------------------------------------------- statistics


def nw_se(x: npt.ArrayLike, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(max(s, 0.0) / n)


def floored_t(x: npt.ArrayLike) -> dict[str, float]:
    """Mean, iid / NW10 / NW21 standard errors and t with SE = their maximum."""
    v = np.asarray(x, dtype=float)
    iid = float(v.std(ddof=1)) / math.sqrt(len(v))
    ses = {"se_iid": iid, **{f"se_nw{lag}": nw_se(v, lag) for lag in NW_LAGS}}
    se = max(ses.values())
    return {"mean": float(v.mean()), **ses, "se": se, "t": float(v.mean()) / se, "n": len(v)}


# ---------------------------------------------------------------------------------------- loading


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Everything the screen reads, restricted to the development window."""

    sessions: list[date]
    full: BoolArray
    settle: list[date]
    basis_rows: pd.DataFrame
    eod_rows: pd.DataFrame
    fut: pd.DataFrame  # index session, columns (root, contract_month) -> 15:30 mark
    fut_survey_front: pd.DataFrame
    clean: pd.DataFrame  # index session, columns cusip -> eod_px
    buy: pd.DataFrame
    sofr: NightRates
    bgcr: NightRates
    sofr_dated: pd.Series
    last_read: dict[str, str]


def _year_parts(root: Path, years: Iterable[int]) -> pd.DataFrame:
    return pd.concat(
        [pd.read_parquet(root / f"year={y}" / "part.parquet") for y in years], ignore_index=True
    )


def load_market() -> Market:
    """Read every input once, filtered to development (nothing dated 2021 or later)."""
    years = range(DEV_START.year, DEV_END.year + 1)
    end_ts = pd.Timestamp(DEV_END)
    rows = _year_parts(basis.BASIS_PATH, years)
    rows = rows.loc[rows["root"].isin(ROOTS) & rows["session_date"].le(end_ts)]
    prices = cash.prices(DEV_START, DEV_END)
    sessions_ts = pd.DatetimeIndex(sorted(prices["date"].unique()))
    sessions = [d.date() for d in sessions_ts]
    for root in ROOTS:
        have = set(rows.loc[rows["root"].eq(root), "session_date"])
        if missing := set(sessions_ts) - have:
            msg = f"{root}: {len(missing)} cash sessions without basis rows"
            raise ValueError(msg)
    settle_map = (
        rows[["session_date", "cash_settle_date"]].drop_duplicates().set_index("session_date")
    )
    if settle_map.index.has_duplicates:
        msg = "settlement date is not unique per session"
        raise ValueError(msg)
    settle = [pd.Timestamp(x).date() for x in settle_map["cash_settle_date"].reindex(sessions_ts)]
    full = np.array([d not in EARLY_CLOSES for d in sessions])

    marks = basis.read_futures_marks(DEV_START, DEV_END)
    marks = marks.loc[marks["root"].isin(ROOTS) & marks["session_date"].le(end_ts)]
    eod = marks.loc[marks["snapshot"].eq("eod") & marks["futures_px"].notna()]
    fut = eod.pivot_table(
        index="session_date", columns=["root", "contract_month"], values="futures_px"
    ).reindex(sessions_ts)
    surv = marks.loc[marks["snapshot"].eq("survey") & marks["contract_position"].eq("front")]

    ctds = set(rows["ctd_cusip"].dropna())
    px = prices.loc[prices["cusip"].isin(ctds)]
    clean = px.pivot_table(index="date", columns="cusip", values="eod_px").reindex(sessions_ts)
    buy = px.pivot_table(index="date", columns="cusip", values="buy_px").reindex(sessions_ts)

    rates = _year_parts(DATA_DIR / "funding" / "nyfed_rates", years)
    rates = rates.assign(day=rates["date"].dt.tz_localize(None).dt.normalize())
    rates = rates.loc[rates["day"].le(end_ts)]

    def dated(kind: str) -> pd.Series:
        r = rates.loc[rates["rate_type"].eq(kind)].set_index("day")["rate_pct"] * 100
        return r.sort_index()

    effr = dated("EFFR")
    sofr_d = dated("SOFR")
    bgcr_d = dated("BGCR")
    pre = effr.loc[effr.index < pd.Timestamp(SOFR_START)]
    first_night = settle[0]
    last_night = DEV_END
    sofr = night_rates(pd.concat([pre, sofr_d]), first_night, last_night)
    bgcr = night_rates(pd.concat([pre, bgcr_d]), first_night, last_night)
    eod_rows = rows.loc[rows["snapshot"].eq("eod")]
    last_read = {
        "basis_v1": str(rows["session_date"].max().date()),
        "futures_marks": str(marks["session_date"].max().date()),
        "fedinvest": str(prices["date"].max().date()),
        "nyfed_rates": str(rates["day"].max().date()),
    }
    if max(last_read.values()) > str(DEV_END):
        msg = "read data dated after the development window"
        raise AssertionError(msg)
    return Market(
        sessions=sessions,
        full=full,
        settle=settle,
        basis_rows=rows,
        eod_rows=eod_rows,
        fut=fut,
        fut_survey_front=surv,
        clean=clean,
        buy=buy,
        sofr=sofr,
        bgcr=bgcr,
        sofr_dated=sofr_d,
        last_read=last_read,
    )


# ---------------------------------------------------------------------------------------- the card


@dataclass(frozen=True, slots=True, kw_only=True)
class Decision:
    """One 13:00 decision: root, contract and CTD on a session index."""

    i: int
    root: str
    contract_month: date
    cusip: str


class Engine:
    """Legs, decisions and trades on the development calendar."""

    def __init__(self, mk: Market, costs: Mapping[str, desk_cost.DeskCost]) -> None:
        self.mk = mk
        self.costs = costs
        self.n = len(mk.sessions)
        self.index = {d: i for i, d in enumerate(mk.sessions)}
        self._legs: dict[tuple[str, date, str], Leg] = {}
        terms = mk.basis_rows.drop_duplicates(["root", "contract_month", "cusip"])
        self.terms = terms.set_index(["root", "contract_month", "cusip"])
        survey = mk.basis_rows.loc[mk.basis_rows["snapshot"].eq("survey")]
        self.survey = survey.loc[survey["cusip"].eq(survey["ctd_cusip"])]
        self.front = (
            mk.basis_rows.loc[mk.basis_rows["contract_position"].eq("front")]
            .drop_duplicates(["root", "session_date"])
            .set_index(["root", "session_date"])["contract_month"]
        )

    def leg(self, root: str, contract_month: date, cusip: str) -> Leg:
        """Market series of one CTD against one contract (cached)."""
        key = (root, contract_month, cusip)
        if key not in self._legs:
            t = self.terms.loc[(root, pd.Timestamp(contract_month), cusip)]  # type: ignore[index]  # pandas-stubs reject a tuple key
            if pd.notna(t["first_coupon_date"]):
                # regular first coupon: the dated date is on the schedule and the next
                # scheduled date is the first coupon
                prev, nxt, _ = cash.coupon_period(
                    np.array([_d(t["dated_date"])]), np.array([_d(t["maturity"])])
                )
                on_schedule = pd.Timestamp(prev[0]) == pd.Timestamp(t["dated_date"])
                if not on_schedule or pd.Timestamp(nxt[0]) != pd.Timestamp(t["first_coupon_date"]):
                    msg = f"{cusip}: odd first coupon is not modelled"
                    raise NotImplementedError(msg)
            bond = Bond(
                cusip=cusip,
                coupon_pct=float(t["coupon_pct"]),
                maturity=pd.Timestamp(t["maturity"]).date(),
                cf=float(t["conversion_factor"]),
                delivery=pd.Timestamp(t["last_delivery_date"]).date(),
            )
            col = (root, pd.Timestamp(contract_month))
            fut = (
                self.mk.fut[col].to_numpy(float)
                if col in self.mk.fut.columns
                else np.full(self.n, np.nan)
            )
            clean = self.mk.clean[cusip].to_numpy(float)
            buy = self.mk.buy[cusip].to_numpy(float)
            self._legs[key] = Leg(
                bond=bond,
                root=root,
                contract_month=contract_month,
                clean=clean,
                buy=buy,
                fut=fut,
                full=self.mk.full,
                settle=self.mk.settle,
                spike_ok=spike_flags(bond, clean, buy, self.mk.settle),
            )
        return self._legs[key]

    def decisions(self) -> list[Decision]:
        """13:00 decisions for every session and root (R2)."""
        out: list[Decision] = []
        for i, day in enumerate(self.mk.sessions):
            for _, r in decision_rows(self.survey, day).iterrows():
                out.append(
                    Decision(
                        i=i,
                        root=str(r["root"]),
                        contract_month=pd.Timestamp(r["contract_month"]).date(),
                        cusip=str(r["ctd_cusip"]),
                    )
                )
        return out

    def bucket(self, maturity: date, day: date) -> int:
        """Nearest cash bucket by remaining maturity; a tie takes the costlier bucket."""
        years = (maturity - day).days / 365.25
        dist = {b: abs(years - b) for b in CASH_BUCKETS}
        best = min(dist.values())
        ties = [b for b, d in dist.items() if math.isclose(d, best, abs_tol=1e-9)]
        return max(ties, key=lambda b: self.costs[CASH_BUCKETS[b]].order_cost_bp(SIZE_K))

    def cost_bp(self, root: str, bucket: int) -> float:
        """Four orders at USD 3k DV01: cash in and out, futures in and out (bp per unit DV01)."""
        cash_order = self.costs[CASH_BUCKETS[bucket]].order_cost_bp(SIZE_K)
        fut_order = self.costs[root].order_cost_bp(SIZE_K)
        return float(2 * cash_order + 2 * fut_order)

    def check_front(self, leg: Leg, entry: int, exit_: int) -> None:
        """The held contract is the roll-table front on every session of the hold (R6)."""
        for i in range(entry, exit_ + 1):
            key = (leg.root, pd.Timestamp(self.mk.sessions[i]))
            if pd.Timestamp(self.front.loc[key]) != pd.Timestamp(leg.contract_month):
                msg = f"{leg.root} {leg.contract_month} is not the front on {self.mk.sessions[i]}"
                raise AssertionError(msg)

    def h1_trades(
        self, decisions: Sequence[Decision], *, gap: int = FND_GAP, delay: int = 0
    ) -> tuple[list[Trade], dict[str, int]]:
        """H1: every decision that can be entered, 10-session hold, FND rule (R4-R6)."""
        counts = dict.fromkeys(
            ("decisions", "early_close", "fnd", "window", "no_entry_price", "spike", "no_exit"), 0
        )
        trades: list[Trade] = []
        full = self.mk.full
        for d in decisions:
            counts["decisions"] += 1
            if not full[d.i]:
                counts["early_close"] += 1
                continue
            sched = next_full(d.i + HOLD, full)
            if sched >= self.n:
                counts["window"] += 1
                continue
            fnd = fnd_index(d.contract_month, self.mk.sessions)
            if not entry_allowed(sched, fnd, gap):
                counts["fnd"] += 1
                continue
            leg = self.leg(d.root, d.contract_month, d.cusip)
            entry = d.i + delay
            if delay:
                sched = next_full(sched + delay, full)
                if entry >= self.n or sched >= self.n:
                    counts["window"] += 1
                    continue
            if not leg.priced[entry]:
                counts["no_entry_price"] += 1
                continue
            if not leg.spike_ok[entry]:
                counts["spike"] += 1
                continue
            exit_ = choose_exit(sched, leg.priced, leg.spike_ok)
            if exit_ is None:
                counts["no_exit"] += 1
                continue
            self.check_front(leg, entry, exit_)
            tr = run_trade(leg, entry, exit_, self.mk.sofr, self.mk.bgcr)
            tr.bucket = self.bucket(leg.bond.maturity, self.mk.sessions[d.i])
            tr.cost_bp = self.cost_bp(d.root, tr.bucket)
            trades.append(tr)
        counts["trades"] = len(trades)
        return trades, counts

    def long_holds(self, decisions: Sequence[Decision]) -> list[Trade]:
        """C0 set B: per contract, first valid front decision held to the last pre-FND exit."""
        out: list[Trade] = []
        seen: set[tuple[str, date]] = set()
        for d in decisions:
            key = (d.root, d.contract_month)
            if key in seen or not self.mk.full[d.i]:
                continue
            fnd = fnd_index(d.contract_month, self.mk.sessions)
            last_exit = fnd - FND_GAP
            if last_exit >= self.n or last_exit <= d.i:
                continue
            leg = self.leg(d.root, d.contract_month, d.cusip)
            if not (leg.priced[d.i] and leg.spike_ok[d.i]):
                continue
            # last pre-FND exit: the latest priced, spike-free session at or before FND - 2
            cands = [j for j in range(d.i + 1, last_exit + 1) if leg.priced[j] and leg.spike_ok[j]]
            if not cands:
                continue
            seen.add(key)
            self.check_front(leg, d.i, cands[-1])
            out.append(run_trade(leg, d.i, cands[-1], self.mk.sofr))
        return out


# --------------------------------------------------------------------------------------- reporting


def book(
    trades: Sequence[Trade], n: int, *, cost_mult: float = 1.0, fund: bool = False
) -> dict[str, FloatArray]:
    """Daily gross, cost and net in bp per unit DV01 (sum over open trades)."""
    gross = np.zeros(n)
    cost = np.zeros(n)
    for t in trades:
        daily = t.daily_pts.copy()
        if fund:
            # spread the stress financing evenly over the hold's mark days (sum is exact)
            daily -= t.stress_fin_extra_pts / len(daily)
        gross[t.entry + 1 : t.exit + 1] += daily / t.dv01
        cost[t.entry] += cost_mult * t.cost_bp / 2
        cost[t.exit] += cost_mult * t.cost_bp / 2
    return {"gross": gross, "cost": cost, "net": gross - cost}


def trade_block(trades: Sequence[Trade]) -> dict[str, float]:
    """Per-trade gross, cost and net (bp per unit DV01) and USD at 3k."""
    if not trades:
        return {"n": 0}
    g = np.array([t.gross_bp for t in trades])
    c = np.array([t.cost_bp for t in trades])
    net = g - c
    return {
        "n": len(trades),
        "gross_bp": float(g.mean()),
        "gross_sd_bp": float(g.std(ddof=1)) if len(g) > 1 else math.nan,
        "round_trip_bp": float(c.mean()),
        "net_bp": float(net.mean()),
        "hit_rate_net": float((net > 0).mean()),
        "net_usd_per_trade": float(net.mean()) * USD_PER_BP,
        "gross_over_round_trip": float(g.mean() / c.mean()),
    }


def daily_block(series: FloatArray) -> dict[str, float]:
    """Daily mean, floored t and USD per day at 3k DV01 per tranche."""
    st = floored_t(series)
    return {**st, "usd_per_day": st["mean"] * USD_PER_BP, "sum_bp": float(series.sum())}


def regime_sums(net: FloatArray, sessions: Sequence[date]) -> dict[str, float]:
    """Sums of daily net by regime (R10)."""
    days = pd.DatetimeIndex(list(sessions))
    y = days.year
    spring = (y == 2020) & days.month.isin([3, 4])
    return {
        "net_2018_2019_bp": float(net[y <= 2019].sum()),
        "net_2020_bp": float(net[y == 2020].sum()),
        "net_ex_mar_apr_2020_bp": float(net[~spring].sum()),
        "net_mar_apr_2020_bp": float(net[spring].sum()),
        "mean_2018_2019_bp": float(net[y <= 2019].mean()),
        "mean_2020_bp": float(net[y == 2020].mean()),
        "mean_ex_mar_apr_2020_bp": float(net[~spring].mean()),
    }


def split_block(eng: Engine, trades: Sequence[Trade]) -> dict[str, float]:
    """P&L split per trade (R12), mean bp per unit DV01."""
    carry, nbchg, cc, gb = [], [], [], []
    for t in trades:
        leg = eng.leg(t.root, t.contract_month, t.cusip)
        b = leg.bond
        s0, s1 = eng.mk.settle[t.entry], eng.mk.settle[t.exit]
        p0, f0, p1 = leg.clean[t.entry], leg.fut[t.entry], leg.clean[t.exit]
        r0 = eng.mk.sofr.rate_bp(eng.mk.sessions[t.entry])
        irr0 = implied_repo_bp(b, p0, f0, s0)
        h0, h1 = exposure_h(b, p0, s0), exposure_h(b, p1, s1)
        c = (irr0 - r0) / 1e4 * (h0 - h1)
        carry.append(c / t.dv01)
        nbchg.append((t.pnl_pts - c) / t.dv01)
        cc.append(t.cash_carry_pts / t.dv01)
        gb.append(t.gross_basis_chg_pts / t.dv01)
    return {
        "carry_irr_minus_sofr_bp": float(np.mean(carry)),
        "net_basis_change_bp": float(np.mean(nbchg)),
        "cash_carry_bp": float(np.mean(cc)),
        "gross_basis_change_bp": float(np.mean(gb)),
    }


def identity_check(eng: Engine, trades: Sequence[Trade]) -> dict[str, Any]:
    """C0 check 2 (R11) on a set of trades: P&L points vs change in the table's net basis."""
    e = eng.mk.eod_rows
    nb = {
        (r, pd.Timestamp(m), c, pd.Timestamp(d)): {
            "net_basis_sofr_pts": x,
            "gross_basis_pts": g,
            "sofr_bp": f,
        }
        for r, m, c, d, x, g, f in zip(
            e["root"],
            e["contract_month"],
            e["cusip"],
            e["session_date"],
            e["net_basis_sofr_pts"],
            e["gross_basis_pts"],
            e["sofr_bp"],
            strict=True,
        )
    }
    raw, acct, gdiff, dr = [], [], [], []
    for t in trades:
        k0 = (
            t.root,
            pd.Timestamp(t.contract_month),
            t.cusip,
            pd.Timestamp(eng.mk.sessions[t.entry]),
        )
        k1 = (
            t.root,
            pd.Timestamp(t.contract_month),
            t.cusip,
            pd.Timestamp(eng.mk.sessions[t.exit]),
        )
        if k0 not in nb or k1 not in nb:
            continue
        n0, n1 = nb[k0], nb[k1]
        if not (np.isfinite(n0["net_basis_sofr_pts"]) and np.isfinite(n1["net_basis_sofr_pts"])):
            continue
        leg = eng.leg(t.root, t.contract_month, t.cusip)
        b = leg.bond
        s0, s1 = eng.mk.settle[t.entry], eng.mk.settle[t.exit]
        d_nb = float(n1["net_basis_sofr_pts"] - n0["net_basis_sofr_pts"])
        r = t.pnl_pts - d_nb
        dirty0 = leg.clean[t.entry] + accrued_pts(s0, b.coupon_pct, b.maturity)
        fin = eng.mk.sofr.financing_pts(dirty0, s0, s1)
        reval = (
            float(n0["sofr_bp"]) / 1e4 * exposure_h(b, leg.clean[t.entry], s0)
            - float(n1["sofr_bp"]) / 1e4 * exposure_h(b, leg.clean[t.exit], s1)
            - fin
        )
        raw.append(r)
        acct.append(r - reval)
        dr.append(abs(float(n1["sofr_bp"]) - float(n0["sofr_bp"])))
        for i, row in ((t.entry, n0), (t.exit, n1)):
            g_own = leg.clean[i] - b.cf * leg.fut[i]
            gdiff.append(g_own - float(row["gross_basis_pts"]))
    a_raw, a_acct, a_g = np.abs(raw), np.abs(acct), np.abs(gdiff)
    if not len(a_raw):
        return {"n": 0}
    return {
        "n": len(a_raw),
        "raw_share_within_tol": float((a_raw <= IDENTITY_TOL_PTS).mean()),
        "raw_n_outside_tol": int((a_raw > IDENTITY_TOL_PTS).sum()),
        "raw_median_abs_pts": float(np.median(a_raw)),
        "raw_p99_abs_pts": float(np.quantile(a_raw, 0.99)),
        "raw_max_abs_pts": float(a_raw.max()),
        "raw_share_within_tol_sofr_moved_le_2bp": float(
            (a_raw[np.array(dr) <= 2.0] <= IDENTITY_TOL_PTS).mean()
        ),
        "n_sofr_moved_le_2bp": int((np.array(dr) <= 2.0).sum()),
        "raw_max_abs_pts_sofr_moved_le_2bp": float(a_raw[np.array(dr) <= 2.0].max()),
        "acct_share_within_tol": float((a_acct <= IDENTITY_TOL_PTS).mean()),
        "acct_max_abs_pts": float(a_acct.max()),
        "acct_median_abs_pts": float(np.median(a_acct)),
        "gross_basis_vs_table_max_abs_pts": float(a_g.max()),
        "literal_pass": bool((a_raw <= IDENTITY_TOL_PTS).all()),
        "acct_pass": bool((a_acct <= IDENTITY_TOL_PTS).all()),
    }


def by_group(trades: Sequence[Trade], key: Callable[[Trade], str]) -> dict[str, dict[str, float]]:
    """Per-trade blocks by a grouping key."""
    groups: dict[str, list[Trade]] = {}
    for t in trades:
        groups.setdefault(key(t), []).append(t)
    return {k: trade_block(v) for k, v in sorted(groups.items())}


def daily_by_root(trades: Sequence[Trade], n: int) -> dict[str, dict[str, float]]:
    """Daily net mean and floored t per root."""
    out: dict[str, dict[str, float]] = {}
    for root in ROOTS:
        sub = [t for t in trades if t.root == root]
        out[root] = daily_block(book(sub, n)["net"]) if sub else {"n": 0.0}
    return out


def code_hash() -> str:
    """sha256 of this script."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def clean_json(obj: Any) -> Any:
    """Make results JSON-safe (numpy scalars, non-finite floats to None)."""
    if isinstance(obj, Mapping):
        return {str(k): clean_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean_json(v) for v in obj]
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        return f if math.isfinite(f) else None
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def trial_rows(res: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """Rows for trials.jsonl (finite values only)."""
    note = "b19 independent screen (Claude), dev 2018-01-02..2020-12-31"
    rows: list[dict[str, Any]] = []

    def add(
        cand: str, metric: str, value: float, unit: str, n_obs: int, *, extra: str = ""
    ) -> None:
        if value is None or not math.isfinite(float(value)):
            return
        rows.append(
            {
                "candidate_id": cand,
                "run_id": RUN_ID,
                "sample": "development",
                "metric": metric,
                "value": float(value),
                "unit": unit,
                "n_obs": int(n_obs),
                "cost_id": "desk-v1",
                "code": code,
                "status": "ok",
                "note": note + extra,
            }
        )

    h = res["h1"]
    tb, d = h["per_trade"], h["daily_net"]
    add(CANDIDATE, "gross_bp_per_trade", tb["gross_bp"], "bp", tb["n"])
    add(CANDIDATE, "net_bp_per_trade", tb["net_bp"], "bp", tb["n"])
    add(CANDIDATE, "round_trip_bp", tb["round_trip_bp"], "bp", tb["n"])
    add(CANDIDATE, "gross_over_round_trip", tb["gross_over_round_trip"], "ratio", tb["n"])
    add(CANDIDATE, "mean_daily_net", d["mean"], "bp", d["n"])
    add(CANDIDATE, "floored_t_daily_net", d["t"], "t", d["n"])
    add(CANDIDATE, "mean_daily_net_usd_3k", d["usd_per_day"], "usd", d["n"])
    add(CANDIDATE, "gross_t_daily", h["daily_gross"]["t"], "t", d["n"])
    add(CANDIDATE, "mean_daily_gross", h["daily_gross"]["mean"], "bp", d["n"])
    for k, v in h["regimes"].items():
        if k.startswith("net_"):
            add(CANDIDATE, f"regime_{k}", v, "bp", d["n"])
    add(
        CANDIDATE,
        "stress_mean_daily_net",
        h["stress"]["mean"],
        "bp",
        d["n"],
        extra="; 2x desk-v1 + SOFR+10bp",
    )
    add(CANDIDATE, "delay1_gross_bp_per_trade", h["delay"]["gross_bp"], "bp", h["delay"]["n"])
    for root, b in h["by_root"].items():
        add(CANDIDATE, f"root_{root}_net_bp_per_trade", b["net_bp"], "bp", b["n"])
        add(CANDIDATE, f"root_{root}_gross_bp_per_trade", b["gross_bp"], "bp", b["n"])
    for yr, b in h["by_year"].items():
        add(CANDIDATE, f"year_{yr}_net_bp_per_trade", b["net_bp"], "bp", b["n"])
    for k, v in h["split"].items():
        add(CANDIDATE, f"split_{k}", v, "bp", tb["n"])
    for name in ("set_a_h1", "set_b_long_hold"):
        c = res["c0_check2"][name]
        if c.get("n"):
            add(C0_ID, f"{name}_raw_share_within_0.02", c["raw_share_within_tol"], "share", c["n"])
            add(C0_ID, f"{name}_raw_max_abs", c["raw_max_abs_pts"], "pts", c["n"])
            add(C0_ID, f"{name}_acct_max_abs", c["acct_max_abs_pts"], "pts", c["n"])
    return rows


def figure(sessions: Sequence[date], gross: FloatArray, net: FloatArray, path: Path) -> None:
    """Cumulative daily gross and net (bp per unit DV01) of the H1 book."""
    import matplotlib as mpl  # noqa: PLC0415

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    x = pd.DatetimeIndex(list(sessions))
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.plot(x, np.cumsum(gross), label="gross", color="#4c72b0")
    ax.plot(x, np.cumsum(net), label="net (desk-v1, 3k)", color="#c44e52")
    ax.axhline(0, color="grey", lw=0.6)
    ax.set_title("LBASIS-1 H1 (Claude screen): cumulative daily P&L, development 2018-2020")
    ax.set_ylabel("cumulative bp per USD 3k DV01 tranche")
    ax.set_xlabel("session")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def main() -> int:
    """Run C0 check 2 and LBASIS-1 H1 on development."""
    mk = load_market()
    costs = desk_cost.load()
    eng = Engine(mk, costs)
    n = len(mk.sessions)
    decisions = eng.decisions()

    trades, counts = eng.h1_trades(decisions)
    bk = book(trades, n)
    stress = book(trades, n, cost_mult=2.0, fund=True)
    delayed, dcounts = eng.h1_trades(decisions, delay=1)
    fnd3, _ = eng.h1_trades(decisions, gap=FND_GAP + 1)
    longs = eng.long_holds(decisions)
    s1_share = float(
        np.mean([t.daily_pts[0] / t.dv01 for t in trades]) / np.mean([t.gross_bp for t in trades])
    )
    bg = np.array([(t.pnl_pts - t.bgcr_fin_delta_pts) / t.dv01 for t in trades])

    gates = {}
    dn = daily_block(bk["net"])
    reg = regime_sums(bk["net"], mk.sessions)
    tb = trade_block(trades)
    db = trade_block(delayed)
    st = daily_block(stress["net"])
    gates["t_ge_2"] = dn["t"] >= 2.0
    gates["regime_2018_19_pos"] = reg["net_2018_2019_bp"] > 0
    gates["regime_2020_pos"] = reg["net_2020_bp"] > 0
    gates["regime_ex_mar_apr_2020_pos"] = reg["net_ex_mar_apr_2020_bp"] > 0
    gates["gross_ge_3x_round_trip"] = tb["gross_bp"] >= 3 * tb["round_trip_bp"]
    gates["cost_stress_net_pos"] = st["mean"] > 0
    gates["delay_gross_pos"] = db.get("gross_bp", -1.0) > 0
    gates["all_pass"] = all(gates.values())

    res: dict[str, Any] = {
        "candidate": CANDIDATE,
        "run_id": RUN_ID,
        "window": [str(DEV_START), str(DEV_END)],
        "last_date_read": mk.last_read,
        "sessions": n,
        "c0_check2": {
            "tolerance_pts": IDENTITY_TOL_PTS,
            "set_a_h1": identity_check(eng, trades),
            "set_b_long_hold": identity_check(eng, longs),
            "set_b_n_contracts": len(longs),
        },
        "h1": {
            "counts": counts,
            "per_trade": tb,
            "daily_net": dn,
            "daily_gross": daily_block(bk["gross"]),
            "daily_cost_mean_bp": float(bk["cost"].mean()),
            "mean_open_trades": float(
                np.mean([sum(t.entry < i <= t.exit for t in trades) for i in range(n)])
            ),
            "regimes": reg,
            "stress": st,
            "delay": {**db, "counts": dcounts},
            "fnd_minus_3": {**trade_block(fnd3), "daily_net": daily_block(book(fnd3, n)["net"])},
            "session1_share_of_gross": s1_share,
            "bgcr_gross_bp_per_trade": float(bg.mean()),
            "by_root": by_group(trades, lambda t: t.root),
            "by_root_daily": daily_by_root(trades, n),
            "by_year": by_group(trades, lambda t: str(mk.sessions[t.entry].year)),
            "by_bucket": by_group(trades, lambda t: f"{t.bucket}y"),
            "split": split_block(eng, trades),
            "gates": gates,
        },
    }
    years = pd.DatetimeIndex(mk.sessions).year
    res["h1"]["daily_net_by_year"] = {
        str(y): float(bk["net"][years == y].mean()) for y in sorted(set(years))
    }
    code = code_hash()
    (HERE / "results.json").write_text(json.dumps(clean_json(res), indent=2) + "\n")
    rows = trial_rows(res, code)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    figure(mk.sessions, bk["gross"], bk["net"], HERE / "fig_cumulative.png")
    sys.stdout.write(json.dumps(clean_json({"last_read": mk.last_read, "gates": gates}), indent=2))
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
