"""L0 batch 14 screen (Claude): passive and faster execution of R05 and ZN's 5-minute reversal.

Pre-registration (binding): ``research/signals/L0/batch_2026-12-07_b14_passive.md``. Run from the
worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b14/screen_b14.py

Writes ``results.json``, ``trials.jsonl`` and two figures next to this file: aggregates only (no
price level, no trade ledger, no desk-cost parameter). Nothing dated on or after 2023-01-01 is read
(every reader filters at read time and asserts it). Intermediate files: ``<worktree>/runs/b14``.

Signals (unchanged from the original screens)
- P1 R05-PAS: the TA engine (``ustalpha.ta``) rule R05 (CCI(20) fade, exit at the zero cross) on
  60-minute ZN bars, all-hours variant, built from the one-minute bars of each session's front
  contract by volume (``l0b7`` extract for 2010-06-07..2018-12-31; the same rule applied to
  ``norm/v1/ohlcv-1m`` and ``ref/v1/rolls_volume.parquet`` for 2019-2022, cached under ``runs/``).
  One engine run covers 2010-2022, so indicators carry across 2018/2019 inside a contract exactly as
  they would in one sample; development targets do not depend on later bars (causal engine).
- P2 REV5-PAS: XA-1's zero-beta contrast on the XA-1 extract: the traded contract is the front, or
  the second from the front's first notice day; trading days are XA-1's (regular sessions with a bar
  at or after 14:59). r(t) = last close of minute t-1 over last close of minute t-6, minus 1, in
  price bps / 6.3 ("yield bp" in XA-1's sign: positive = price up). z = r / sd, sd = standard
  deviation (ddof 0) of r at the non-overlapping clocks 08:35, 08:40, ..., 14:55 of the previous 20
  trading days (at least 10 days and 51 values; this pre-registration fixes the non-overlapping
  clocks, XA-1 itself used every minute). Clocks 08:35..14:55, not 13:59..14:29 on scheduled FOMC
  days; |z| >= 2 -> position -sign(r); hold 5 minutes; an entry at clock k blocks k+1..k+4.

Execution (fixed by the pre-registration)
- Decision time tau: the bar close (a minute boundary). The "decision second" is the one-second bar
  [tau - 1 s, tau); the limit is the last trade price at or before tau (close of the last one-second
  bar starting before tau in the session; forward-filled).
- Rest T: the order fills at its limit only if a one-second bar starting in [tau, tau + T) trades at
  least one tick (1/64) through it (low <= limit - tick to buy, high >= limit + tick to sell);
  a touch never fills. Unfilled, it crosses at the open of the first one-second bar starting at or
  after tau + T. Cross now (E2): the open of the first one-second bar starting at or after tau.
- E0: the TA engine's fill (close of the one-minute bar starting at tau; forced exits at the close
  of the minute ending at their time). For P2, E0 is the same one-minute delay on XA-1's grid (close
  of the minute starting at tau); XA-1's own fill (open of the minute starting at tau, exit at the
  open of the minute starting at tau + 5) is reported as a reconciliation only.
- Forced exits (14:55, the session's last bar if earlier, quiet-window starts) are exit orders whose
  decision time is the forced time.
- Costs per order at USD 3k DV01: a crossing pays ``desk-v1`` (half the round trip of
  ``desk_cost.toml``, never written out); a passive fill pays the exchange fee, USD 1.25 per
  contract, contracts = 3000 / (price x 1000 x 6.3 x 1e-4). Stress (decision reading A): every
  order pays half a tick + USD 1.25 per contract (aggressive legs: "one tick + USD 2.50" per round
  trip, the project's ``tick-v1`` convention; passive legs: the fee + half a tick); reading B
  (reported): an aggressive order pays one full tick + USD 2.50, a passive order the fee + half a
  tick.
- A session in which any order of any policy of a card cannot be filled (no one-second bar of the
  signal's contract that session, no trade before the decision, no trade after it) is skipped for
  every policy of that card and counted by reason.
"""

import hashlib
import json
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost
from ustalpha.ta import bars as tabars
from ustalpha.ta import engine as eng
from ustalpha.ta import stats as tst
from ustalpha.ta.families_a import RULES as RULES_A

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

OUT: Final = Path(__file__).resolve().parent
REPO: Final = OUT.parents[4]
SCRATCH: Final = REPO / "runs" / "b14"
NY: Final = ZoneInfo("America/New_York")
RUN_ID: Final = "claude-r0-20261207"
COST_ID: Final = "desk-v1"
ROOT: Final = "ZN"
DEV: Final = (date(2010, 6, 7), date(2018, 12, 31))
VAL: Final = (date(2019, 1, 1), date(2022, 12, 31))
HOLDOUT_START: Final = date(2023, 1, 1)
CUTOFF: Final = pd.Timestamp("2023-01-01", tz="UTC")
EPOCH: Final = date(1970, 1, 1)
K_DV01: Final = 3.0
DURATION: Final = 6.3
POINT_USD: Final = 1000.0
TICK: Final = 1 / 64
FEE_USD_SIDE: Final = 1.25
EPS: Final = 1e-9
SEC_NS: Final = 1_000_000_000
MIN_NS: Final = 60 * SEC_NS
NW_LAG: Final = 5
GROSS_MULTIPLE: Final = 3.0
ALPHA: Final = 0.05
MARKOUTS_S: Final = (10, 60, 300)
PATH_S: Final = np.arange(-120, 601, 2, dtype=np.int64)
TAPE_FROM: Final = 7 * 60  # one-second bars kept 07:00-15:30 New York on the session date
TAPE_TO: Final = 15 * 60 + 30
# P2 (XA-1 grid: minute k starts at 07:00 + k; clock k decides at its start = end of minute k-1)
N_MIN: Final = 540
K0: Final = 95  # 08:35
K1: Final = 475  # 14:55
K_AM: Final = 240  # 11:00, last clock of the 08:35-11:00 secondary
LB: Final = 5
HOLD: Final = 5
ZMIN: Final = 2.0
SD_DAYS: Final = 20
SD_MIN_DAYS: Final = 10
SD_MIN_OBS: Final = 51
FOMC_EXCL: Final = (419, 450)  # clocks 13:59..14:29 on scheduled FOMC days (as XA-1)
MONTH_CODE: Final[dict[str, int]] = {"H": 3, "M": 6, "U": 9, "Z": 12}
WAVE1_R05: Final[dict[str, float]] = {
    "trades": 1767,
    "gross_bp": 0.1506,
    "net_bp": 0.0963,
    "daily_net_t": 1.597,
    "eligible_sessions": 2202,
}
XA1_CONTRAST_DEV: Final[dict[str, float]] = {"trades": 16273, "net_bp": -0.03145, "days": 2142}

OK: Final = 0
NO_TAPE: Final = 1
NO_PRIOR: Final = 2
NO_AFTER: Final = 3
STATUS: Final = ("ok", "no_1s_bars_of_contract", "no_trade_before_decision", "no_trade_after")


# ---------------------------------------------------------------------------------------------
# Time helpers
# ---------------------------------------------------------------------------------------------


def eday(d: date) -> int:
    """Days since 1970-01-01."""
    return (d - EPOCH).days


def from_eday(k: int) -> date:
    """Inverse of ``eday``."""
    return date.fromordinal(EPOCH.toordinal() + int(k))


def ny_ns(d: date, minute: int) -> int:
    """UTC ns of New York minute-of-day ``minute`` on date ``d``."""
    ts = pd.Timestamp(datetime.combine(d, time(minute // 60, minute % 60)), tz=NY)
    return int(ts.tz_convert("UTC").value)


def to_dates(s: pd.Series) -> pd.Series:
    """A session-date column (str, date or datetime) as ``datetime.date``."""
    return pd.Series(pd.to_datetime(s).dt.date, index=s.index)


def edays_of(s: pd.Series) -> IntArray:
    """A session-date column as epoch days."""
    return np.asarray(
        pd.to_datetime(s).to_numpy().astype("datetime64[D]").astype(np.int64), dtype=np.int64
    )


def assert_before_holdout(days: Iterable[date], ts: pd.Series | None = None) -> None:
    """Fail closed if any session or timestamp lies on or after 2023-01-01."""
    ds = list(days)
    if ds and max(ds) >= HOLDOUT_START:
        msg = f"a session on or after {HOLDOUT_START} was read"
        raise AssertionError(msg)
    if ts is not None and len(ts) and ts.max() >= CUTOFF:
        msg = "a timestamp on or after 2023-01-01 was read"
        raise AssertionError(msg)


def window_of(d: date) -> str | None:
    """``development``, ``validation`` or None."""
    if DEV[0] <= d <= DEV[1]:
        return "development"
    if VAL[0] <= d <= VAL[1]:
        return "validation"
    return None


# ---------------------------------------------------------------------------------------------
# Costs
# ---------------------------------------------------------------------------------------------


def contract_dv01_usd(px: npt.ArrayLike) -> FloatArray:
    """USD per yield bp of one ZN contract at price ``px`` (duration proxy 6.3)."""
    return np.asarray(px, dtype=float) * POINT_USD * DURATION * 1e-4


def fee_bp(px: npt.ArrayLike) -> FloatArray:
    """Exchange fee of one order at USD 3k DV01 (USD 1.25 per contract), yield bp."""
    return FEE_USD_SIDE / contract_dv01_usd(px)


def half_tick_bp(px: npt.ArrayLike) -> FloatArray:
    """Half a tick at price ``px``, yield bp."""
    return 0.5 * TICK / np.asarray(px, dtype=float) * 1e4 / DURATION


def desk_round_trip_bp() -> float:
    """``desk-v1`` round trip at USD 3k DV01 (two orders) for ZN; never written out."""
    cost = desk_cost.parse((DATA_DIR / "studies" / "l0b7" / "desk_cost.toml").read_text())
    return float(cost[ROOT].round_trip_bp(K_DV01))


# ---------------------------------------------------------------------------------------------
# One-second tape and the fill rule
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Tape:
    """One-second trade bars of one contract per session, sorted by time."""

    ts: IntArray  # bar start, ns UTC
    op: FloatArray
    hi: FloatArray
    lo: FloatArray
    cl: FloatArray
    sess: IntArray  # epoch day of the session

    def corrupt_after(self, t_ns: int, rng: np.random.Generator) -> Tape:
        """A copy whose bars starting after ``t_ns`` carry random prices."""
        k = int(np.searchsorted(self.ts, t_ns, side="right"))
        n = len(self.ts) - k

        def junk(a: FloatArray) -> FloatArray:
            out = a.copy()
            out[k:] = rng.uniform(50.0, 200.0, n)
            return out

        return Tape(
            ts=self.ts,
            op=junk(self.op),
            hi=junk(self.hi),
            lo=junk(self.lo),
            cl=junk(self.cl),
            sess=self.sess,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Fills:
    """Fills of a set of orders under one rest time (aligned with the orders)."""

    price: FloatArray
    fill_ns: IntArray  # start of the filling one-second bar (-1 when unfilled)
    passive: BoolArray
    limit: FloatArray  # last trade price at the decision (NaN when none)
    status: IntArray


def fill_orders(
    tape: Tape, *, t0: IntArray, side: FloatArray, sess: IntArray, rest_s: int, tick: float = TICK
) -> Fills:
    """Apply the pre-registered fill rule to orders decided at ``t0``.

    Args:
        tape: one-second bars (one contract per session).
        t0: decision times (ns UTC), the order starts here.
        side: +1 buy, -1 sell.
        sess: epoch day of each order's session; bars of other sessions are never used.
        rest_s: T in seconds; 0 crosses at once (open of the first bar at or after ``t0``).
        tick: price increment that must be traded through.

    Returns:
        ``Fills``; ``status`` is ``NO_PRIOR`` when a resting order has no trade before ``t0`` in
        its session and ``NO_AFTER`` when it would have to cross but no bar follows.
    """
    n, m = len(t0), len(tape.ts)
    if m == 0:
        nan = np.full(n, np.nan)
        return Fills(
            price=nan,
            fill_ns=np.full(n, -1, dtype=np.int64),
            passive=np.zeros(n, dtype=bool),
            limit=nan.copy(),
            status=np.full(n, NO_TAPE, dtype=np.int64),
        )
    a = np.searchsorted(tape.ts, t0, side="left").astype(np.int64)
    b = np.searchsorted(tape.ts, t0 + rest_s * SEC_NS, side="left").astype(np.int64)
    am1 = np.maximum(a - 1, 0)
    has_prior = (a > 0) & (tape.sess[am1] == sess)
    limit = np.where(has_prior, tape.cl[am1], np.nan)
    bb = np.minimum(b, m - 1)
    has_after = (b < m) & (tape.sess[bb] == sess)
    price = np.where(has_after, tape.op[bb], np.nan)
    fill_ns = np.where(has_after, tape.ts[bb], -1).astype(np.int64)
    passive = np.zeros(n, dtype=bool)
    if rest_s > 0:
        for i in np.flatnonzero(has_prior & (b > a)).tolist():
            lo_i, hi_i = int(a[i]), int(b[i])
            if side[i] > 0:
                hit = tape.lo[lo_i:hi_i] <= limit[i] - tick + EPS
            else:
                hit = tape.hi[lo_i:hi_i] >= limit[i] + tick - EPS
            hit &= tape.sess[lo_i:hi_i] == sess[i]
            if hit.any():
                j = lo_i + int(np.argmax(hit))
                price[i] = limit[i]
                fill_ns[i] = tape.ts[j]
                passive[i] = True
    status = np.where(has_after | passive, OK, NO_AFTER).astype(np.int64)
    if rest_s > 0:
        status = np.where(has_prior, status, NO_PRIOR).astype(np.int64)
    return Fills(price=price, fill_ns=fill_ns, passive=passive, limit=limit, status=status)


def px_before(tape: Tape, t_ns: IntArray, sess: IntArray) -> FloatArray:
    """Last trade price known at ``t_ns`` (close of the last bar starting before it)."""
    if len(tape.ts) == 0:
        return np.full(len(t_ns), np.nan)
    i = np.searchsorted(tape.ts, t_ns, side="left") - 1
    j = np.maximum(i, 0)
    return np.where((i >= 0) & (tape.sess[j] == sess), tape.cl[j], np.nan)


def load_tape(year: int, need: Mapping[int, int]) -> Tape:
    """One year of ZN one-second bars: per session only ``need[session]``, 07:00-15:30 NY.

    Raises:
        AssertionError: if any row read lies on or after 2023-01-01.
    """
    if year >= HOLDOUT_START.year:
        msg = f"year {year} is in the holdout"
        raise AssertionError(msg)
    path = DATA_DIR / "norm" / "v1" / "ohlcv-1s" / f"root={ROOT}" / f"year={year}"
    df = pd.read_parquet(
        path,
        columns=["ts_event", "instrument_id", "open", "high", "low", "close", "session_date"],
        filters=[("ts_event", "<", CUTOFF)],
    )
    assert_before_holdout(to_dates(df["session_date"]).tolist(), df["ts_event"])
    sd = edays_of(df["session_date"])
    want = pd.Series(sd).map(need).fillna(-1).to_numpy(dtype=np.int64)
    ts = pd.DatetimeIndex(df["ts_event"])
    ny = ts.tz_convert(NY)
    tod = np.asarray(ny.hour * 60 + ny.minute, dtype=np.int64)
    ny_day = np.asarray(
        ny.tz_localize(None).normalize().to_numpy().astype("datetime64[D]"), dtype=np.int64
    )
    keep = (
        (df["instrument_id"].to_numpy(dtype=np.int64) == want)
        & (ny_day == sd)
        & (tod >= TAPE_FROM)
        & (tod < TAPE_TO)
    )
    t = np.asarray(ts.as_unit("ns").asi8, dtype=np.int64)[keep]
    order = np.argsort(t, kind="stable")
    sub = df.loc[keep]

    def col(c: str) -> FloatArray:
        return np.asarray(sub[c].to_numpy(dtype=float)[order], dtype=float)

    return Tape(
        ts=t[order],
        op=col("open"),
        hi=col("high"),
        lo=col("low"),
        cl=col("close"),
        sess=sd[keep][order],
    )


# ---------------------------------------------------------------------------------------------
# Orders over many years
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class OrderSet:
    """Orders: decision time, side (+1 buy) and session (epoch day)."""

    t0: IntArray
    side: FloatArray
    sess: IntArray


@dataclass(frozen=True, slots=True, kw_only=True)
class OrderResult:
    """Fills per rest time, markouts per rest time and horizon, optional decision paths."""

    fills: dict[int, Fills]
    markout: dict[int, dict[int, FloatArray]]
    path: FloatArray | None = None  # orders x PATH_S, signed by side, yield bp from the limit


def _concat_fills(parts: Sequence[tuple[IntArray, Fills]], n: int) -> Fills:
    price = np.full(n, np.nan)
    fill_ns = np.full(n, -1, dtype=np.int64)
    passive = np.zeros(n, dtype=bool)
    limit = np.full(n, np.nan)
    status = np.full(n, NO_TAPE, dtype=np.int64)
    for idx, f in parts:
        price[idx], fill_ns[idx], passive[idx] = f.price, f.fill_ns, f.passive
        limit[idx], status[idx] = f.limit, f.status
    return Fills(price=price, fill_ns=fill_ns, passive=passive, limit=limit, status=status)


@dataclass(slots=True)
class TapeCache:
    """One-second tapes by (card, year); a card's instrument map is fixed."""

    need: Mapping[int, int]
    tapes: dict[int, Tape] = field(default_factory=dict)

    def get(self, year: int) -> Tape:
        """The tape of ``year`` (loaded once)."""
        if year not in self.tapes:
            self.tapes[year] = load_tape(year, self.need)
        return self.tapes[year]


def years_of(sess: IntArray) -> IntArray:
    """Calendar year of each epoch day."""
    return np.asarray(
        sess.astype("datetime64[D]").astype("datetime64[Y]").astype(np.int64) + 1970, dtype=np.int64
    )


def run_orders(
    orders: OrderSet, *, rests: Sequence[int], cache: TapeCache, with_path: bool = False
) -> OrderResult:
    """Fills of every order under every rest time, markouts after each fill, decision paths."""
    n = len(orders.t0)
    yrs = years_of(orders.sess)
    parts: dict[int, list[tuple[IntArray, Fills]]] = {r: [] for r in rests}
    mo: dict[int, dict[int, FloatArray]] = {
        r: {h: np.full(n, np.nan) for h in MARKOUTS_S} for r in rests
    }
    path = np.full((n, len(PATH_S)), np.nan) if with_path else None
    for y in sorted(set(yrs.tolist())):
        idx = np.flatnonzero(yrs == y)
        tape = cache.get(y)
        present = np.isin(orders.sess[idx], tape.sess)
        t0, side, sess = orders.t0[idx], orders.side[idx], orders.sess[idx]
        for r in rests:
            f = fill_orders(tape, t0=t0, side=side, sess=sess, rest_s=r)
            f = Fills(
                price=f.price,
                fill_ns=f.fill_ns,
                passive=f.passive,
                limit=f.limit,
                status=np.where(present, f.status, NO_TAPE).astype(np.int64),
            )
            parts[r].append((idx, f))
            for h in MARKOUTS_S:
                p = px_before(tape, f.fill_ns + SEC_NS + h * SEC_NS, sess)
                mo[r][h][idx] = side * (p / f.price - 1.0) * 1e4 / DURATION
        if path is not None:
            base = px_before(tape, t0, sess)
            for j, s in enumerate(PATH_S.tolist()):
                p = px_before(tape, t0 + s * SEC_NS, sess)
                path[idx, j] = side * (p / base - 1.0) * 1e4 / DURATION
    return OrderResult(fills={r: _concat_fills(parts[r], n) for r in rests}, markout=mo, path=path)


# ---------------------------------------------------------------------------------------------
# Trades and policies
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Trades:
    """Trades of a rule: session, side and decision times; E0 prices (never written out)."""

    sess: IntArray
    side: FloatArray
    t_entry: IntArray
    t_exit: IntArray
    e0_entry: FloatArray
    e0_exit: FloatArray
    m1_decision: FloatArray  # one-minute close known at the entry decision (data check only)

    def take(self, m: BoolArray | IntArray) -> Trades:
        """The trades selected by a mask or index."""
        return Trades(
            sess=self.sess[m],
            side=self.side[m],
            t_entry=self.t_entry[m],
            t_exit=self.t_exit[m],
            e0_entry=self.e0_entry[m],
            e0_exit=self.e0_exit[m],
            m1_decision=self.m1_decision[m],
        )

    def entries(self) -> OrderSet:
        """Entry orders (side of the trade)."""
        return OrderSet(t0=self.t_entry, side=self.side, sess=self.sess)

    def exits(self) -> OrderSet:
        """Exit orders (opposite side)."""
        return OrderSet(t0=self.t_exit, side=-self.side, sess=self.sess)


@dataclass(frozen=True, slots=True, kw_only=True)
class Policy:
    """Rest time of the entry and exit orders (None: E0, the one-minute fill)."""

    name: str
    entry_rest: int | None
    exit_rest: int | None


POLICIES: Final[dict[str, Policy]] = {
    "E0": Policy(name="E0", entry_rest=None, exit_rest=None),
    "E1": Policy(name="E1", entry_rest=30, exit_rest=30),
    "E2": Policy(name="E2", entry_rest=0, exit_rest=0),
    "E1T10": Policy(name="E1T10", entry_rest=10, exit_rest=10),
    "E1T60": Policy(name="E1T60", entry_rest=60, exit_rest=60),
    "E1ENTRY": Policy(name="E1ENTRY", entry_rest=30, exit_rest=0),
}
RESTS: Final = (0, 10, 30, 60)


@dataclass(frozen=True, slots=True, kw_only=True)
class Evaluated:
    """Per-trade P&L of one policy (yield bp at USD 3k DV01 per order)."""

    gross: FloatArray
    paid: FloatArray
    net: FloatArray
    stress_a: FloatArray  # net at stress reading A (decides)
    stress_b: FloatArray  # net at stress reading B
    entry_passive: BoolArray
    exit_passive: BoolArray
    entry_secs: FloatArray
    exit_secs: FloatArray
    entry_markout: dict[int, FloatArray]


def evaluate(
    tr: Trades, pol: Policy, ent: OrderResult | None, ext: OrderResult | None, rt: float
) -> Evaluated:
    """P&L of each trade under ``pol``; ``ent``/``ext`` are the trades' order results."""
    desk_order = rt / 2.0
    n = len(tr.sess)
    nan = np.full(n, np.nan)
    if pol.entry_rest is None or pol.exit_rest is None:
        pe, px = tr.e0_entry, tr.e0_exit
        pas_e = pas_x = np.zeros(n, dtype=bool)
        secs_e = secs_x = nan
        mo = dict.fromkeys(MARKOUTS_S, nan)
    else:
        if ent is None or ext is None:
            msg = f"{pol.name} needs order results"
            raise ValueError(msg)
        fe, fx = ent.fills[pol.entry_rest], ext.fills[pol.exit_rest]
        pe, px = fe.price, fx.price
        pas_e, pas_x = fe.passive, fx.passive
        secs_e = (fe.fill_ns - tr.t_entry) / SEC_NS
        secs_x = (fx.fill_ns - tr.t_exit) / SEC_NS
        mo = ent.markout[pol.entry_rest]
    gross = tr.side * (px / pe - 1.0) * 1e4 / DURATION
    paid = np.where(pas_e, fee_bp(pe), desk_order) + np.where(pas_x, fee_bp(px), desk_order)
    leg_a = half_tick_bp(pe) + fee_bp(pe), half_tick_bp(px) + fee_bp(px)
    stress_a = gross - leg_a[0] - leg_a[1]
    stress_b = (
        gross - np.where(pas_e, leg_a[0], 2 * leg_a[0]) - np.where(pas_x, leg_a[1], 2 * leg_a[1])
    )
    return Evaluated(
        gross=gross,
        paid=paid,
        net=gross - paid,
        stress_a=stress_a,
        stress_b=stress_b,
        entry_passive=pas_e,
        exit_passive=pas_x,
        entry_secs=secs_e,
        exit_secs=secs_x,
        entry_markout=mo,
    )


def worst_status(results: Sequence[tuple[OrderResult, Sequence[int]]]) -> IntArray:
    """Per order, the first failing status over the given (result, rests) pairs (0 = all ok)."""
    out: IntArray | None = None
    for res, rests in results:
        for r in rests:
            s = res.fills[r].status
            out = s.copy() if out is None else np.where(out == OK, s, out).astype(np.int64)
    if out is None:
        msg = "no order results"
        raise ValueError(msg)
    return out


def skipped_sessions(sess: IntArray, status: IntArray) -> dict[int, int]:
    """Session -> first failing status (sessions where any order fails)."""
    out: dict[int, int] = {}
    for s, st in zip(sess.tolist(), status.tolist(), strict=True):
        if st != OK and s not in out:
            out[s] = st
    return out


# ---------------------------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------------------------


def nw_t(x: npt.ArrayLike) -> float:
    """Newey-West t of the mean, lag 5 (``ustalpha.ta.stats``)."""
    v = np.asarray(x, dtype=float)
    return tst.nw_t(v, NW_LAG) if len(v) > 2 else math.nan


def p_one(t: float) -> float:
    """One-sided normal p of a t statistic (1 when undefined)."""
    return 1.0 - NormalDist().cdf(t) if math.isfinite(t) else 1.0


def holm(pvals: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (k, p) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def _mean(v: FloatArray) -> float:
    return float(v.mean()) if len(v) else math.nan


def daily(sess: IntArray, values: FloatArray, days: IntArray) -> FloatArray:
    """Sum of ``values`` per day of ``days`` (sorted epoch days; 0 without a trade)."""
    pos = np.searchsorted(days, sess)
    if len(sess) and (
        np.any(pos >= len(days)) or np.any(days[np.minimum(pos, len(days) - 1)] != sess)
    ):
        msg = "a trade on a day outside the daily index"
        raise ValueError(msg)
    return np.bincount(pos, weights=values, minlength=len(days)).astype(float)


def _block(sess: IntArray, ev: Evaluated, m: BoolArray, days: IntArray) -> dict[str, float]:
    dn = daily(sess[m], ev.net[m], days)
    return {
        "days": len(days),
        "trades": int(m.sum()),
        "gross_bp": _mean(ev.gross[m]),
        "net_bp": _mean(ev.net[m]),
        "net_trade_t": nw_t(ev.net[m]),
        "daily_net_mean_bp": _mean(dn),
        "daily_net_t": nw_t(dn),
    }


SUBS: Final[dict[str, dict[str, tuple[int, int]]]] = {
    "development": dict(tst.SUBPERIODS),
    "validation": {"2019-20": (2019, 2020), "2021-22": (2021, 2022)},
}


def concentration(sess: IntArray, net: FloatArray, days: IntArray) -> dict[str, Any]:
    """PROCESS 2c: best day and trade shares, leave-one-year-out, without the best 1% of trades."""
    dn = daily(sess, net, days)
    tot = float(net.sum())
    dyrs = years_of(days)
    loyo = {str(y): nw_t(dn[dyrs != y]) for y in sorted(set(dyrs.tolist()))}
    k = max(1, math.ceil(0.01 * len(net)))
    keep = np.ones(len(net), dtype=bool)
    if len(net):
        keep[np.argsort(-net, kind="stable")[:k]] = False
    dn_wo = daily(sess[keep], net[keep], days)
    return {
        "total_net_bp": tot,
        "best_day_share_of_net": float(dn.max()) / tot if tot else math.nan,
        "best_trade_share_of_net": float(net.max()) / tot if tot and len(net) else math.nan,
        "loyo_daily_t": loyo,
        "loyo_min_t": min(loyo.values()) if loyo else math.nan,
        "without_best_1pct": {
            "dropped": k,
            "net_bp": _mean(net[keep]),
            "daily_net_t": nw_t(dn_wo),
        },
    }


def policy_stats(
    tr: Trades, ev: Evaluated, days: IntArray, *, rt: float, sample: str
) -> dict[str, Any]:
    """Every statistic the pre-registration lists for one policy in one sample."""
    n = len(tr.sess)
    dn = daily(tr.sess, ev.net, days)
    dg = daily(tr.sess, ev.gross, days)
    dsa = daily(tr.sess, ev.stress_a, days)
    dsb = daily(tr.sess, ev.stress_b, days)
    buy_e, buy_x = tr.side > 0, tr.side < 0  # entry buys; exit buys close shorts
    pas_buy = np.concatenate([ev.entry_passive[buy_e], ev.exit_passive[buy_x]])
    pas_sell = np.concatenate([ev.entry_passive[~buy_e], ev.exit_passive[~buy_x]])
    pas_secs = np.concatenate([ev.entry_secs[ev.entry_passive], ev.exit_secs[ev.exit_passive]])
    yrs = years_of(tr.sess)
    dyrs = years_of(days)
    by_year = {
        str(y): _block(tr.sess, ev, yrs == y, days[dyrs == y]) for y in sorted(set(dyrs.tolist()))
    }
    subs = {
        k: _block(tr.sess, ev, (yrs >= a) & (yrs <= b), days[(dyrs >= a) & (dyrs <= b)])
        for k, (a, b) in SUBS[sample].items()
    }
    paid = _mean(ev.paid)
    dates = [from_eday(int(d)) for d in days]
    return {
        "days": len(days),
        "trades": n,
        "trades_per_day": n / len(days) if len(days) else math.nan,
        "passive_share_entry": _mean(ev.entry_passive.astype(float)),
        "passive_share_exit": _mean(ev.exit_passive.astype(float)),
        "passive_share_buy_orders": _mean(pas_buy.astype(float)),
        "passive_share_sell_orders": _mean(pas_sell.astype(float)),
        "mean_secs_to_fill_entry": _mean(ev.entry_secs),
        "mean_secs_to_fill_exit": _mean(ev.exit_secs),
        "mean_secs_to_fill_passive": _mean(pas_secs),
        "gross_bp": _mean(ev.gross),
        "gross_trade_t": nw_t(ev.gross),
        "gross_daily_t": nw_t(dg),
        "paid_cost_bp_rt": paid,
        "paid_cost_over_e0": paid / rt,
        "gross_over_paid": _mean(ev.gross) / paid if paid else math.nan,
        "net_bp": _mean(ev.net),
        "net_trade_t": nw_t(ev.net),
        "hit_rate_net": _mean((ev.net > 0).astype(float)),
        "daily_net_mean_bp": _mean(dn),
        "daily_net_t": nw_t(dn),
        "usd_per_day": _mean(dn) * 1000.0 * K_DV01,
        "stress_a_net_bp": _mean(ev.stress_a),
        "stress_a_daily_mean_bp": _mean(dsa),
        "stress_a_daily_t": nw_t(dsa),
        "stress_b_net_bp": _mean(ev.stress_b),
        "stress_b_daily_mean_bp": _mean(dsb),
        "stress_b_daily_t": nw_t(dsb),
        "validation_mde_daily_bp": tst.validation_mde(dates, dn) if len(days) > 1 else math.nan,
        "years_positive": sum(1 for v in by_year.values() if v["daily_net_mean_bp"] > 0),
        "n_years": len(by_year),
        "subperiods_positive": sum(1 for v in subs.values() if v["daily_net_mean_bp"] > 0),
        "by_year": by_year,
        "subperiods": subs,
        "long": _block(tr.sess, ev, tr.side > 0, days),
        "short": _block(tr.sess, ev, tr.side < 0, days),
        "concentration": concentration(tr.sess, ev.net, days),
        "entry_markout_bp": {str(h): _mean(v[np.isfinite(v)]) for h, v in ev.entry_markout.items()},
    }


def adverse_selection(ev: Evaluated, e2: Evaluated) -> dict[str, Any]:
    """P&L of passively filled trades against the same trades crossed at once (E2)."""

    def grp(m: BoolArray) -> dict[str, float]:
        return {
            "trades": int(m.sum()),
            "gross_policy": _mean(ev.gross[m]),
            "gross_e2": _mean(e2.gross[m]),
            "gross_diff": _mean(ev.gross[m] - e2.gross[m]),
            "net_policy": _mean(ev.net[m]),
            "net_e2": _mean(e2.net[m]),
            "net_diff": _mean(ev.net[m] - e2.net[m]),
        }

    mo_p = {
        str(h): _mean(v[ev.entry_passive & np.isfinite(v)]) for h, v in ev.entry_markout.items()
    }
    mo_c = {
        str(h): _mean(v[~ev.entry_passive & np.isfinite(v)]) for h, v in ev.entry_markout.items()
    }
    return {
        "passive_entry": grp(ev.entry_passive),
        "passive_exit": grp(ev.exit_passive),
        "both_passive": grp(ev.entry_passive & ev.exit_passive),
        "no_passive_leg": grp(~ev.entry_passive & ~ev.exit_passive),
        "e2_gross_entry_filled": _mean(e2.gross[ev.entry_passive]),
        "e2_gross_entry_unfilled": _mean(e2.gross[~ev.entry_passive]),
        "entry_markout_passive_bp": mo_p,
        "entry_markout_crossed_bp": mo_c,
    }


# ---------------------------------------------------------------------------------------------
# P1: R05 on the TA engine
# ---------------------------------------------------------------------------------------------


def load_calendars() -> tuple[eng.Calendars, dict[str, bool]]:
    """FOMC and coupon-auction calendars 2010-2022 from ``configs/`` (checked against ``l0b7``)."""
    cal = REPO / "configs" / "calendars"
    fomc = pd.read_csv(cal / "fomc_events.csv", dtype=str)
    auc = pd.read_csv(cal / "treasury_auctions_notes_bonds.csv", dtype=str)
    fomc = fomc.loc[fomc["date"] < HOLDOUT_START.isoformat()]
    auc = auc.loc[auc["auction_date"] < HOLDOUT_START.isoformat()]
    l7 = DATA_DIR / "studies" / "l0b7" / "calendars"
    f7 = pd.read_csv(l7 / "fomc_events.csv", dtype=str)
    a7 = pd.read_csv(l7 / "coupon_auctions_to_2018.csv", dtype=str)
    dev_end = (DEV[1].isoformat(), DEV[1].isoformat())
    same = {
        "fomc_dev_equal_l0b7": sorted(fomc.loc[fomc["date"] <= dev_end[0], "date"])
        == sorted(f7.loc[f7["date"] <= dev_end[0], "date"]),
        "auctions_dev_equal_l0b7": sorted(
            set(auc.loc[auc["auction_date"] <= dev_end[1], "auction_date"])
        )
        == sorted(set(a7.loc[a7["auction_date"] <= dev_end[1], "auction_date"])),
    }
    return eng.calendars_from_frames(fomc, auc), same


def val_minutes(front: Mapping[date, int]) -> pd.DataFrame:
    """ZN one-minute bars 2019-2022 of the front contract by volume (cached under ``runs/b14``)."""
    cache = SCRATCH / "zn_1m_front_2019_2022.parquet"
    if not cache.is_file():
        parts = []
        for y in range(VAL[0].year, VAL[1].year + 1):
            p = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={ROOT}" / f"year={y}"
            parts.append(pd.read_parquet(p, filters=[("ts_event", "<", CUTOFF)]))
        raw = pd.concat(parts, ignore_index=True)
        sd = to_dates(raw["session_date"])
        assert_before_holdout(sd.tolist(), raw["ts_event"])
        want = sd.map(front).fillna(-1).to_numpy(dtype=np.int64)
        keep = ((sd >= VAL[0]) & (sd <= VAL[1])).to_numpy() & (
            raw["instrument_id"].to_numpy(dtype=np.int64) == want
        )
        out = pd.DataFrame(
            {
                "ts": raw.loc[keep, "ts_event"].to_numpy(),
                "session_date": sd[keep].to_numpy(),
                "instrument_id": raw.loc[keep, "instrument_id"].to_numpy(dtype=np.int64),
                "open": raw.loc[keep, "open"].to_numpy(dtype=float),
                "high": raw.loc[keep, "high"].to_numpy(dtype=float),
                "low": raw.loc[keep, "low"].to_numpy(dtype=float),
                "close": raw.loc[keep, "close"].to_numpy(dtype=float),
                "volume": raw.loc[keep, "volume"].to_numpy(dtype=float),
            }
        ).sort_values("ts", kind="stable")
        SCRATCH.mkdir(parents=True, exist_ok=True)
        out.to_parquet(cache, index=False)
    df = pd.read_parquet(cache)
    df = df.assign(ts=pd.to_datetime(df["ts"], utc=True), session_date=to_dates(df["session_date"]))
    assert_before_holdout(df["session_date"].tolist(), df["ts"])
    return df


def p1_market(rt: float) -> tuple[eng.Market, dict[date, int], dict[str, Any]]:
    """The TA engine market for ZN 2010-06-07..2022-12-31 (60-minute bars)."""
    l7 = DATA_DIR / "studies" / "l0b7"
    r7 = pd.read_parquet(l7 / "rolls.parquet")
    r7 = r7.loc[(r7["root"] == ROOT) & r7["front_id"].notna()]
    front = dict(zip(to_dates(r7["session_date"]), r7["front_id"].astype(np.int64), strict=True))
    rv = pd.read_parquet(
        DATA_DIR / "ref" / "v1" / "rolls_volume.parquet", filters=[("root", "==", ROOT)]
    )
    rv = rv.assign(sd=to_dates(rv["session_date"]))
    rv = rv.loc[(rv["sd"] >= VAL[0]) & (rv["sd"] <= VAL[1]) & rv["front_id"].notna()]
    front |= dict(zip(rv["sd"], rv["front_id"].astype(np.int64), strict=True))
    assert_before_holdout(front)
    dev = pd.read_parquet(
        l7 / "bars_1m" / f"root={ROOT}" / "part.parquet", columns=list(tabars.RAW_COLS)
    )
    dev = dev.assign(session_date=to_dates(dev["session_date"]))
    if max(dev["session_date"]) > DEV[1]:
        msg = "the l0b7 extract holds a session after development"
        raise AssertionError(msg)
    val = val_minutes(front)
    raw = pd.concat([dev, val.loc[:, list(tabars.RAW_COLS)]], ignore_index=True)
    raw = raw.assign(ts=pd.to_datetime(raw["ts"], utc=True)).sort_values("ts", kind="stable")
    cal, same = load_calendars()
    market = eng.build_market(ROOT, raw.reset_index(drop=True), front, cal, rt, sizes=(60,))
    info = {"minute_bars_dev": len(dev), "minute_bars_val": len(val), **same}
    return market, front, info


def p1_trades(market: eng.Market, variant: eng.Variant, target: FloatArray) -> Trades:
    """R05 trades on 60-minute bars as the engine trades them, with decision times.

    Raises:
        AssertionError: if the gross per trade differs from ``engine.simulate``.
    """
    plan = market.plans[60, variant]
    d = eng.positions(plan, target)
    pos = np.where(plan.ev_bar >= 0, d[np.maximum(plan.ev_bar, 0)], 0.0)
    prev = np.concatenate([[0.0], pos[:-1]])
    chg = np.flatnonzero(pos != prev)
    opens = chg[pos[chg] != 0]
    closes = chg[np.searchsorted(chg, opens, side="right")]
    dec_ns = np.where(plan.ev_bar >= 0, plan.ev_time - MIN_NS, plan.ev_time).astype(np.int64)
    sess_days = np.asarray([eday(s) for s in market.sessions], dtype=np.int64)
    mins = market.bars[1]
    m_time = pd.DatetimeIndex(mins.index).as_unit("ns").asi8.astype(np.int64)
    j = np.searchsorted(m_time, dec_ns[opens], side="right") - 1
    tr = Trades(
        sess=sess_days[plan.ev_sess[opens]],
        side=pos[opens],
        t_entry=dec_ns[opens],
        t_exit=dec_ns[closes],
        e0_entry=plan.ev_price[opens],
        e0_exit=plan.ev_price[closes],
        m1_decision=mins["close"].to_numpy(dtype=float)[j],
    )
    ref = eng.simulate(market, 60, variant, target).trades
    gross = tr.side * (tr.e0_exit / tr.e0_entry - 1.0) * 1e4 / DURATION
    if len(ref) != len(gross) or not np.allclose(ref["gross_bp"].to_numpy(dtype=float), gross):
        msg = "R05 trades differ from engine.simulate"
        raise AssertionError(msg)
    return tr


# ---------------------------------------------------------------------------------------------
# P2: ZN's five-minute reversal on the XA-1 grid
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class P2Data:
    """XA-1 trading days, traded contract per day, minute grids and FOMC exclusions."""

    days: list[date]
    iid: dict[date, int]
    op: FloatArray  # days x 540, open of minute k (NaN without a bar)
    ff: FloatArray  # forward-filled close of minute k
    excl: BoolArray  # days x 540


def first_notice(sym: str, root: str, ref: date) -> date:
    """Last business day of the month before the contract month (as XA-1)."""
    code = MONTH_CODE[sym[len(root)]]
    year = ref.year + ((int(sym[len(root) + 1 :][-1]) - ref.year % 10) % 10)
    return (pd.Timestamp(year, code - 1, 1) + pd.offsets.BMonthEnd(0)).date()


def dense(b: pd.DataFrame, days: Sequence[date]) -> tuple[FloatArray, FloatArray]:
    """Open and forward-filled close grids (days x 540) from bars with ``day`` and ``ts``."""
    ny = pd.to_datetime(b["ts"], utc=True).dt.tz_convert(NY)
    k = (ny.dt.hour * 60 + ny.dt.minute - 420).to_numpy()
    keep = (k >= 0) & (k < N_MIN) & (ny.dt.date == b["day"]).to_numpy()
    b, k = b.loc[keep], k[keep]
    row = {d: i for i, d in enumerate(days)}
    ri = b["day"].map(row)
    ok = ri.notna().to_numpy()
    r_i = ri[ok].astype(int).to_numpy()
    op = np.full((len(days), N_MIN), np.nan)
    cl = np.full((len(days), N_MIN), np.nan)
    op[r_i, k[ok]] = b.loc[ok, "open"].to_numpy(dtype=float)
    cl[r_i, k[ok]] = b.loc[ok, "close"].to_numpy(dtype=float)
    return op, pd.DataFrame(cl).ffill(axis=1).to_numpy(dtype=float)


def p2_data() -> P2Data:
    """Read the XA-1 extract (sessions before 2023 only)."""
    from ustalpha.studies import xa1  # noqa: PLC0415 - the study reader resolves DATA_DIR

    s = xa1.sessions()
    ok = s["regular"] & (s["last_hm_own_date"] >= "14:59")
    days = [d for d in sorted(to_dates(s.loc[ok, "session_date"])) if window_of(d)]
    assert_before_holdout(days)
    r = pd.read_parquet(xa1.study_dir() / "rolls.parquet")
    r = r.loc[r["root"] == ROOT].assign(sd=lambda x: to_dates(x["session_date"])).set_index("sd")
    iid: dict[date, int] = {}
    for d in days:
        if d not in r.index or pd.isna(r.loc[d, "front_id"]):
            continue
        sym, i = str(r.loc[d, "front_symbol"]), r.loc[d, "front_id"]
        if sym[len(ROOT)] in MONTH_CODE and first_notice(sym, ROOT, d) <= d:
            i = r.loc[d, "second_id"]
        if not pd.isna(i):
            iid[d] = int(i)
    b = xa1.bars_1m(ROOT)
    b = b.assign(day=to_dates(b["session_date"]))
    assert_before_holdout(b["day"].tolist(), b["ts"])
    b = b.loc[b["day"].map(iid) == b["instrument_id"]]
    op, ff = dense(b, days)
    fomc = pd.read_csv(REPO / "configs" / "calendars" / "fomc_events.csv")
    fd = set(to_dates(fomc.loc[fomc["scheduled"] == 1, "date"]))
    excl = np.zeros((len(days), N_MIN), dtype=bool)
    for i, d in enumerate(days):
        if d in fd:
            excl[i, FOMC_EXCL[0] : FOMC_EXCL[1]] = True
    return P2Data(days=days, iid=iid, op=op, ff=ff, excl=excl)


def p2_returns(ff: FloatArray) -> FloatArray:
    """R at clock k: last close of minute k-1 over minute k-6, minus 1, price bps / 6.3."""
    out = np.full(ff.shape, np.nan)
    out[:, LB + 1 :] = (ff[:, LB:-1] / ff[:, : -LB - 1] - 1.0) * 1e4 / DURATION
    return out


def p2_sd(r: FloatArray, *, overlapping: bool = False) -> FloatArray:
    """Per day: sd of r at the previous 20 days' clocks (non-overlapping 5-minute by default).

    ``overlapping`` uses every minute clock 08:35..14:55 (XA-1's own code), for reconciliation.
    """
    cols = np.arange(K0, K1 + 1, 1 if overlapping else LB)
    a = r[:, cols]
    out = np.full(len(r), np.nan)
    for i in range(SD_MIN_DAYS, len(r)):
        w = a[max(0, i - SD_DAYS) : i]
        w = w[np.isfinite(w)]
        if w.size >= SD_MIN_OBS:
            out[i] = w.std()
    return out


def p2_positions(r: FloatArray, sd: FloatArray, excl: BoolArray) -> FloatArray:
    """-sign(r) where |r / sd| >= 2 on decision clocks, one position at a time (hold 5)."""
    with np.errstate(invalid="ignore", divide="ignore"):
        z = r / sd[:, None]
    pos = np.where(np.abs(z) >= ZMIN, -np.sign(r), 0.0)
    pos[:, :K0] = 0.0
    pos[:, K1 + 1 :] = 0.0
    pos[excl] = 0.0
    pos = np.nan_to_num(pos)
    taken = np.zeros_like(pos)
    for i in range(pos.shape[0]):
        nxt = K0
        for k in (np.flatnonzero(pos[i, K0 : K1 + 1]) + K0).tolist():
            if k >= nxt:
                taken[i, k] = pos[i, k]
                nxt = k + HOLD
    return taken


def p2_trades(data: P2Data, taken: FloatArray, rows: BoolArray) -> tuple[Trades, IntArray]:
    """Trades of the selected days; E0 = close of the minute starting at the decision (delay)."""
    sel = taken.copy()
    sel[~rows] = 0.0
    ri, k = np.nonzero(sel)
    days = [data.days[i] for i in ri.tolist()]
    t_entry = np.asarray(
        [ny_ns(d, 420 + int(kk)) for d, kk in zip(days, k.tolist(), strict=True)], dtype=np.int64
    )
    tr = Trades(
        sess=np.asarray([eday(d) for d in days], dtype=np.int64),
        side=sel[ri, k],
        t_entry=t_entry,
        t_exit=t_entry + HOLD * MIN_NS,
        e0_entry=data.ff[ri, k],
        e0_exit=data.ff[ri, k + HOLD],
        m1_decision=data.ff[ri, k - 1],
    )
    return tr, k.astype(np.int64)


def p2_xa1_fill_gross(data: P2Data, taken: FloatArray, rows: BoolArray) -> FloatArray:
    """Gross per trade with XA-1's fill: open of minute k to open of minute k+5 (else last close).

    Reconciliation only.
    """
    sel = taken.copy()
    sel[~rows] = 0.0
    ri, k = np.nonzero(sel)
    ex = data.op[ri, k + HOLD]
    ex = np.where(np.isfinite(ex), ex, data.ff[ri, k + HOLD - 1])
    return sel[ri, k] * (ex / data.op[ri, k] - 1.0) * 1e4 / DURATION


# ---------------------------------------------------------------------------------------------
# Running a card
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class CardRun:
    """Order results and skip accounting of one card's trade sets."""

    trades: dict[str, Trades]  # set name -> trades (before skipping)
    entry: dict[str, OrderResult]
    exit: dict[str, OrderResult]
    skipped: dict[int, int]  # session -> status


def run_card(sets: Mapping[str, tuple[Trades, Sequence[int]]], cache: TapeCache) -> CardRun:
    """Fill every order of every trade set at its rest times; skip failing sessions (all sets)."""
    ent: dict[str, OrderResult] = {}
    ext: dict[str, OrderResult] = {}
    skipped: dict[int, int] = {}
    for name, (tr, rests) in sets.items():
        ent[name] = run_orders(tr.entries(), rests=rests, cache=cache, with_path=True)
        ext[name] = run_orders(tr.exits(), rests=rests, cache=cache)
        st = np.where(
            (w := worst_status([(ent[name], rests)])) == OK,
            worst_status([(ext[name], rests)]),
            w,
        ).astype(np.int64)
        for s, why in skipped_sessions(tr.sess, st).items():
            skipped.setdefault(s, why)
    return CardRun(trades={k: v[0] for k, v in sets.items()}, entry=ent, exit=ext, skipped=skipped)


def _subset(res: OrderResult, m: BoolArray) -> OrderResult:
    fills = {
        r: Fills(
            price=f.price[m],
            fill_ns=f.fill_ns[m],
            passive=f.passive[m],
            limit=f.limit[m],
            status=f.status[m],
        )
        for r, f in res.fills.items()
    }
    mo = {r: {h: v[m] for h, v in d.items()} for r, d in res.markout.items()}
    return OrderResult(fills=fills, markout=mo, path=None if res.path is None else res.path[m])


def kept(run: CardRun, name: str, mask: BoolArray) -> tuple[Trades, OrderResult, OrderResult]:
    """Trades of set ``name`` in ``mask`` whose session is not skipped, with their orders."""
    tr = run.trades[name]
    m = mask & ~np.isin(tr.sess, np.asarray(list(run.skipped), dtype=np.int64))
    return tr.take(m), _subset(run.entry[name], m), _subset(run.exit[name], m)


def skip_counts(run: CardRun, days: Iterable[int]) -> dict[str, int]:
    """Skipped sessions of a sample by reason."""
    ds = set(days)
    out = dict.fromkeys(STATUS[1:], 0)
    for s, why in run.skipped.items():
        if s in ds:
            out[STATUS[why]] += 1
    return out


def path_summary(res: OrderResult) -> dict[str, Any]:
    """Mean signed move from the decision-second price (yield bp, + = trade's favour), with sd."""
    if res.path is None:
        return {}
    p = res.path
    mean = np.nanmean(p, axis=0)
    se = np.nanstd(p, axis=0) / np.sqrt(np.maximum(np.isfinite(p).sum(axis=0), 1))
    pick = [-60, -10, 0, 1, 2, 5, 10, 20, 30, 60, 120, 300, 600]
    return {
        "seconds": PATH_S.tolist(),
        "mean_bp": mean.tolist(),
        "se_bp": se.tolist(),
        "at": {
            str(s): float(mean[int(np.flatnonzero(s == PATH_S)[0])]) for s in pick if s in PATH_S
        },
    }


def limit_vs_minute(tr: Trades, res: OrderResult) -> dict[str, float]:
    """Data check: the one-second limit against the one-minute close known at the decision."""
    lim = res.fills[30].limit
    ok = np.isfinite(lim) & np.isfinite(tr.m1_decision)
    d = np.abs(lim[ok] - tr.m1_decision[ok]) / TICK
    return {
        "n": int(ok.sum()),
        "share_equal": _mean((d < 0.5).astype(float)),
        "mean_abs_ticks": _mean(d),
    }


# ---------------------------------------------------------------------------------------------
# Causality on real data
# ---------------------------------------------------------------------------------------------


def causality_check(
    orders: OrderSet,
    cache: TapeCache,
    *,
    years: Sequence[int],
    every: int,
    rests: Sequence[int] = RESTS,
) -> dict[str, int]:
    """Re-fill orders with every one-second bar after their fill second corrupted.

    Raises:
        AssertionError: if any fill (price, time, passive flag, status) changes.
    """
    rng = np.random.default_rng(20261207)
    yrs = years_of(orders.sess)
    checked = 0
    for y in years:
        tape = cache.get(y)
        idx = np.flatnonzero(yrs == y)[::every]
        for i in idx.tolist():
            t0, sd, ss = orders.t0[i : i + 1], orders.side[i : i + 1], orders.sess[i : i + 1]
            for r in rests:
                base = fill_orders(tape, t0=t0, side=sd, sess=ss, rest_s=r)
                if base.status[0] != OK:
                    continue
                bad = tape.corrupt_after(int(base.fill_ns[0]), rng)
                new = fill_orders(bad, t0=t0, side=sd, sess=ss, rest_s=r)
                same = (
                    new.price[0] == base.price[0]
                    and new.fill_ns[0] == base.fill_ns[0]
                    and new.passive[0] == base.passive[0]
                    and new.status[0] == OK
                )
                if not same:
                    msg = f"fill of order {i} (rest {r}) changed when later bars were corrupted"
                    raise AssertionError(msg)
                checked += 1
    return {"fills_checked": checked}


# ---------------------------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------------------------


class TrialLog:
    """Rows of ``trials.jsonl``."""

    def __init__(self, code: str) -> None:
        """Empty log for the code hash ``code``."""
        self.code = code
        self.rows: list[dict[str, Any]] = []

    def add(
        self,
        cand: str,
        sample: str,
        metric: str,
        value: float,
        unit: str,
        *,
        n: int,
        note: str = "",
    ) -> None:
        """One number; a non-finite value is logged with status ``failed`` and value 0."""
        v = float(value)
        fin = math.isfinite(v)
        self.rows.append(
            {
                "candidate_id": cand,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": round(v, 6) if fin else 0.0,
                "unit": unit,
                "n_obs": int(n),
                "cost_id": COST_ID,
                "code": self.code,
                "status": "ok" if fin else "failed",
                "note": note if fin else f"undefined; {note}".rstrip("; "),
            }
        )

    def add_policy(self, cand: str, sample: str, st: Mapping[str, Any], note: str = "") -> None:
        """The standard numbers of one policy in one sample."""
        nt, nd = int(st["trades"]), int(st["days"])
        spec = (
            ("trades", "trades", "count", nt),
            ("trades_per_day", "trades_per_day", "count", nd),
            ("passive_share_entry", "passive_share_entry", "share", nt),
            ("passive_share_exit", "passive_share_exit", "share", nt),
            ("mean_secs_to_fill_entry", "mean_secs_to_fill_entry", "seconds", nt),
            ("gross_bp", "gross_bp_per_trade", "bp", nt),
            ("gross_trade_t", "gross_nw_t", "t", nt),
            ("gross_daily_t", "gross_daily_nw_t", "t", nd),
            ("paid_cost_bp_rt", "paid_cost_bp_per_round_trip", "bp", nt),
            ("gross_over_paid", "gross_over_paid_cost", "ratio", nt),
            ("net_bp", "net_bp_per_trade", "bp", nt),
            ("daily_net_mean_bp", "mean_daily_net", "bp", nd),
            ("daily_net_t", "daily_net_nw_t", "t", nd),
            ("stress_a_net_bp", "stress_net_bp_per_trade", "bp", nt),
            ("stress_a_daily_t", "stress_daily_net_nw_t", "t", nd),
            ("stress_b_net_bp", "stress_b_net_bp_per_trade", "bp", nt),
        )
        for key, metric, unit, n in spec:
            if key == "mean_secs_to_fill_entry" and not math.isfinite(st[key]):
                continue  # E0 has no one-second fill
            self.add(cand, sample, metric, st[key], unit, n=n, note=note)


def clean(obj: Any) -> Any:
    """JSON-safe copy (NaN -> null, numpy scalars -> Python, floats rounded)."""
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [clean(v) for v in obj]
    if isinstance(obj, bool | np.bool_):
        return bool(obj)
    if isinstance(obj, int | np.integer):
        return int(obj)
    if isinstance(obj, float | np.floating):
        return None if not math.isfinite(float(obj)) else round(float(obj), 6)
    return obj


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


# ---------------------------------------------------------------------------------------------
# Cards
# ---------------------------------------------------------------------------------------------

P1_ID: Final = "R05PAS-1"
P2_ID: Final = "REV5PAS-1"
P1_SEC: Final[dict[str, str]] = {"S1": "E1T10", "S2": "E1T60", "S3": "E1ENTRY", "S4": "E1QUIET"}
P2_SEC: Final[dict[str, str]] = {"S1": "E1T10", "S2": "E1T60", "S3": "E1ENTRY", "S4": "E1AM"}


def eval_set(
    trades: Trades,
    ent: OrderResult,
    ext: OrderResult,
    days: IntArray,
    *,
    rt: float,
    sample: str,
    names: Sequence[str],
) -> tuple[dict[str, Any], dict[str, Evaluated]]:
    """Statistics of the named policies on one trade set and sample."""
    evs = {k: evaluate(trades, POLICIES[k], ent, ext, rt) for k in names}
    st = {k: policy_stats(trades, ev, days, rt=rt, sample=sample) for k, ev in evs.items()}
    for k, ev in evs.items():
        if k not in {"E0", "E2"} and "E2" in evs:
            st[k]["adverse_selection"] = adverse_selection(ev, evs["E2"])
    return st, evs


def p1_rules(st: Mapping[str, Any]) -> dict[str, Any]:
    """P1 decision rules on validation under E1."""
    years = st["by_year"]
    r = {
        "daily_net_t_ge_2": st["daily_net_t"] >= 2.0,
        "years_positive_ge_3_of_4": sum(1 for v in years.values() if v["daily_net_mean_bp"] > 0)
        >= 3,
        "gross_ge_3x_paid": st["gross_bp"] >= GROSS_MULTIPLE * st["paid_cost_bp_rt"],
        "stress_a_daily_mean_gt_0": st["stress_a_daily_mean_bp"] > 0,
    }
    r["all_pass"] = all(r.values())
    r["stress_b_daily_mean_gt_0"] = st["stress_b_daily_mean_bp"] > 0
    r["stress_a_daily_t_ge_2"] = st["stress_a_daily_t"] >= 2.0
    return r


def p2_dev_rules(st: Mapping[str, Any]) -> dict[str, Any]:
    """P2 L0 rules on development under E1."""
    subs = st["subperiods"]
    r = {
        "daily_net_t_ge_2": st["daily_net_t"] >= 2.0,
        "subperiods_positive_ge_2_of_3": st["subperiods_positive"] >= 2,
        "positive_2016_18": subs["2016-18"]["daily_net_mean_bp"] > 0,
        "gross_ge_3x_paid": st["gross_bp"] >= GROSS_MULTIPLE * st["paid_cost_bp_rt"],
        "validation_mde_le_dev_mean": st["validation_mde_daily_bp"] <= st["daily_net_mean_bp"],
    }
    r["all_pass"] = all(r.values())
    r["per_trade_net_t_ge_2"] = st["net_trade_t"] >= 2.0
    return r


def card_p1(rt: float, log: TrialLog) -> dict[str, Any]:
    """P1 R05-PAS: E0 reconciliation, every policy in both samples, rules on validation E1."""
    market, front, info = p1_market(rt)
    spec = RULES_A["R05"]
    target = eng.rule_targets(spec, market, 60)
    tr_all = p1_trades(market, eng.Variant.ALL, target)
    tr_q = p1_trades(market, eng.Variant.QUIET, target)
    eligible = np.asarray(
        [eday(s) for s, e in zip(market.sessions, market.eligible, strict=True) if e],
        dtype=np.int64,
    )
    win = {"development": (eday(DEV[0]), eday(DEV[1])), "validation": (eday(VAL[0]), eday(VAL[1]))}
    # wave-1 reconciliation (development, before any one-second skip)
    a, b = win["development"]
    m = (tr_all.sess >= a) & (tr_all.sess <= b)
    dd = eligible[(eligible >= a) & (eligible <= b)]
    ev0 = evaluate(tr_all.take(m), POLICIES["E0"], None, None, rt)
    dn0 = daily(tr_all.sess[m], ev0.net, dd)
    recon = {
        "wave1": WAVE1_R05,
        "trades": int(m.sum()),
        "gross_bp": _mean(ev0.gross),
        "net_bp": _mean(ev0.net),
        "daily_net_t": nw_t(dn0),
        "eligible_sessions": len(dd),
    }
    need = {eday(d): i for d, i in front.items()}
    cache = TapeCache(need=need)
    run = run_card({"all": (tr_all, RESTS), "quiet": (tr_q, (30,))}, cache)
    out: dict[str, Any] = {"data": info, "e0_reconciliation_wave1": recon, "samples": {}}
    names = ("E0", "E1", "E2", "E1T10", "E1T60", "E1ENTRY")
    for sample, (lo, hi) in win.items():
        skip = np.asarray(list(run.skipped), dtype=np.int64)
        dsel = eligible[(eligible >= lo) & (eligible <= hi)]
        days = dsel[~np.isin(dsel, skip)]
        t, en, ex = kept(run, "all", (tr_all.sess >= lo) & (tr_all.sess <= hi))
        st, _ = eval_set(t, en, ex, days, rt=rt, sample=sample, names=names)
        tq, enq, exq = kept(run, "quiet", (tr_q.sess >= lo) & (tr_q.sess <= hi))
        stq, _ = eval_set(tq, enq, exq, days, rt=rt, sample=sample, names=("E1",))
        st["E1QUIET"] = stq["E1"]
        out["samples"][sample] = {
            "eligible_sessions": len(dsel),
            "sessions_used": len(days),
            "skipped": skip_counts(run, dsel.tolist()),
            "policies": st,
            "entry_path_e1_trades": path_summary(en),
            "limit_vs_minute_close": limit_vs_minute(t, en),
        }
        for k, v in st.items():
            hyp = "H1" if k in {"E0", "E1", "E2"} else next(s for s, p in P1_SEC.items() if p == k)
            note = {
                "E0": "baseline policy (one-minute delay), not a test",
                "E2": "baseline policy (cross at once), not a test",
            }.get(k, "")
            log.add_policy(f"{P1_ID}/{hyp}/{k}", sample, v, note)
    val = out["samples"]["validation"]["policies"]
    rules = p1_rules(val["E1"])
    out["rules_validation_e1"] = rules
    out["p_h1"] = p_one(val["E1"]["daily_net_t"])
    sec_p = {s: p_one(val[p]["daily_net_t"]) for s, p in P1_SEC.items()}
    out["secondaries_holm_validation"] = {
        s: {"policy": P1_SEC[s], "p": sec_p[s], "holm_p": h} for s, h in holm(sec_p).items()
    }
    out["causality"] = causality_check(tr_all.entries(), cache, years=(2014, 2020), every=1)
    out["_paths"] = {s: out["samples"][s]["entry_path_e1_trades"] for s in win}
    return out


def p2_reconciliation(
    data: P2Data, r: FloatArray, taken: FloatArray, dev_rows: BoolArray, rt: float
) -> dict[str, Any]:
    """XA-1 contrast with XA-1's sd (every minute) and with this card's sd, at XA-1's fill."""
    taken_x = p2_positions(r, p2_sd(r, overlapping=True), data.excl)
    gx = p2_xa1_fill_gross(data, taken_x, dev_rows)
    gb = p2_xa1_fill_gross(data, taken, dev_rows)
    return {
        "xa1_contrast_dev": XA1_CONTRAST_DEV,
        "xa1_sd_xa1_fill": {
            "trades": int(np.isfinite(gx).sum()),
            "gross_bp": _mean(gx[np.isfinite(gx)]),
            "net_bp": _mean(gx[np.isfinite(gx)]) - rt,
        },
        "b14_sd_xa1_fill": {
            "trades": int(np.isfinite(gb).sum()),
            "gross_bp": _mean(gb[np.isfinite(gb)]),
            "net_bp": _mean(gb[np.isfinite(gb)]) - rt,
        },
    }


def card_p2(rt: float, log: TrialLog) -> dict[str, Any]:
    """P2 REV5-PAS: development under E1 decides; validation only if development passes."""
    data = p2_data()
    r = p2_returns(data.ff)
    taken = p2_positions(r, p2_sd(r), data.excl)
    win_of = np.asarray([window_of(d) for d in data.days], dtype=object)
    dev_rows = win_of == "development"
    recon = p2_reconciliation(data, r, taken, dev_rows, rt)
    need = {eday(d): i for d, i in data.iid.items()}
    cache = TapeCache(need=need)
    all_days = np.asarray([eday(d) for d in data.days], dtype=np.int64)
    out: dict[str, Any] = {"e0_reconciliation_xa1": recon, "samples": {}}
    names = ("E0", "E1", "E2", "E1T10", "E1T60", "E1ENTRY")

    def run_sample(sample: str) -> dict[str, Any]:
        rows = win_of == sample
        tr, k = p2_trades(data, taken, rows)
        missing = ~np.isin(tr.sess, np.asarray(list(need), dtype=np.int64))
        if missing.any():
            msg = "a P2 trade on a day without a traded contract"
            raise AssertionError(msg)
        run = run_card({"all": (tr, RESTS)}, cache)
        skip = np.asarray(list(run.skipped), dtype=np.int64)
        dsel = all_days[rows]
        days = dsel[~np.isin(dsel, skip)]
        keep_m = ~np.isin(tr.sess, skip)
        t, en, ex = kept(run, "all", np.ones(len(tr.sess), dtype=bool))
        st, _ = eval_set(t, en, ex, days, rt=rt, sample=sample, names=names)
        am = k[keep_m] <= K_AM
        sam, _ = eval_set(
            t.take(am), _subset(en, am), _subset(ex, am), days, rt=rt, sample=sample, names=("E1",)
        )
        st["E1AM"] = sam["E1"]
        for kk, v in st.items():
            hyp = (
                "H1" if kk in {"E0", "E1", "E2"} else next(s for s, p in P2_SEC.items() if p == kk)
            )
            note = {
                "E0": "baseline policy (one-minute delay), not a test",
                "E2": "baseline policy (cross at once), not a test",
            }.get(kk, "")
            log.add_policy(f"{P2_ID}/{hyp}/{kk}", sample, v, note)
        res = {
            "trading_days": len(dsel),
            "sessions_used": len(days),
            "skipped": skip_counts(run, dsel.tolist()),
            "policies": st,
            "entry_path_e1_trades": path_summary(en),
            "limit_vs_minute_close": limit_vs_minute(t, en),
        }
        if sample == "development":
            res["causality"] = causality_check(tr.entries(), cache, years=(2014,), every=10)
        return res

    out["samples"]["development"] = run_sample("development")
    dev = out["samples"]["development"]["policies"]
    rules = p2_dev_rules(dev["E1"])
    out["rules_development_e1"] = rules
    out["p_h1"] = p_one(dev["E1"]["daily_net_t"])
    sec_p = {s: p_one(dev[p]["daily_net_t"]) for s, p in P2_SEC.items()}
    out["secondaries_holm_development"] = {
        s: {"policy": P2_SEC[s], "p": sec_p[s], "holm_p": h} for s, h in holm(sec_p).items()
    }
    if rules["all_pass"]:
        out["samples"]["validation"] = run_sample("validation")
        v = out["samples"]["validation"]["policies"]["E1"]
        out["rules_validation_e1"] = {
            "daily_net_t_ge_1_5": v["daily_net_t"] >= 1.5,
            "daily_mean_gt_0": v["daily_net_mean_bp"] > 0,
        }
    else:
        out["validation_note"] = "not read: development under E1 fails (pre-registered gate)"
    out["_paths"] = {s: out["samples"][s]["entry_path_e1_trades"] for s in out["samples"]}
    return out


# ---------------------------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------------------------

INK: Final = "#1f2328"
INK2: Final = "#59636e"
GRID: Final = "#d8dee4"
SERIES: Final = ("#2a6fdb", "#e07b39", "#3a9e5c", "#9b59b6")


def figures(p1: Mapping[str, Any], p2: Mapping[str, Any]) -> list[str]:
    """Two aggregate figures: decision paths and daily net by year per policy."""
    import matplotlib as mpl  # noqa: PLC0415 - optional plotting dependency, loaded at the end

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    plt.rcParams.update(
        {
            "font.size": 9,
            "axes.edgecolor": INK2,
            "axes.labelcolor": INK,
            "xtick.color": INK2,
            "ytick.color": INK2,
        }
    )
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), constrained_layout=True)
    panels: Sequence[tuple[str, Mapping[str, Any]]] = (
        ("P1 R05 (60m CCI fade)", p1),
        ("P2 ZN 5-minute reversal", p2),
    )
    for ax, (title, card) in zip(axes, panels, strict=True):
        for j, (sample, ps) in enumerate(card["_paths"].items()):
            x = np.asarray(ps["seconds"])
            show = x >= -20  # the pre-decision move (the signal itself) would swamp the scale
            x = x[show]
            y = np.asarray(ps["mean_bp"], dtype=float)[show]
            se = np.asarray(ps["se_bp"], dtype=float)[show]
            ax.plot(x, y, color=SERIES[j], lw=1.4, label=sample)
            ax.fill_between(x, y - 2 * se, y + 2 * se, color=SERIES[j], alpha=0.15, lw=0)
        top = ax.get_ylim()[1]
        for j, (s, lab) in enumerate(((1, "E2 fill"), (30, "E1 crosses"), (60, "E0 fill"))):
            ax.axvline(s, color=INK2, lw=0.6, ls=":")
            ax.text(s, top * (1.0 - 0.07 * j), f" {lab}", color=INK2, fontsize=7, va="top")
        ax.axhline(0, color=GRID, lw=0.8)
        ax.set_title(title, color=INK, loc="left")
        ax.set_xlabel("seconds from the decision (E1-policy trades, entry side)")
        ax.set_ylabel("mean move in the trade's favour (yield bp)")
        ax.legend(frameon=False, fontsize=8, loc="lower right")
    f1 = OUT / "fig1_decision_paths.png"
    fig.savefig(f1, dpi=150)
    plt.close(fig)
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), constrained_layout=True)
    pol = ("E0", "E1", "E2")
    for ax, (title, card) in zip(axes, panels, strict=True):
        yrs: list[str] = []
        vals: dict[str, list[float]] = {p: [] for p in pol}
        for s in card["samples"].values():
            for y in s["policies"]["E1"]["by_year"]:
                yrs.append(y)
                for p in pol:
                    vals[p].append(float(s["policies"][p]["by_year"][y]["daily_net_mean_bp"]))
        x = np.arange(len(yrs))
        if "2019" in yrs:
            ax.axvline(yrs.index("2019") - 0.5, color=INK2, lw=0.8, ls="--")
        for j, p in enumerate(pol):
            ax.bar(x + (j - 1) * 0.27, vals[p], width=0.27, color=SERIES[j], label=p)
        ax.axhline(0, color=INK2, lw=0.8)
        ax.set_xticks(x, yrs, rotation=60)
        ax.set_title(title, color=INK, loc="left")
        ax.set_ylabel("mean daily net (yield bp, USD 3k DV01)")
        ax.legend(frameon=False, fontsize=8)
    f2 = OUT / "fig2_daily_net_by_year.png"
    fig.savefig(f2, dpi=150)
    plt.close(fig)
    return [f1.name, f2.name]


# ---------------------------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------------------------


def decide(p1: dict[str, Any], p2: dict[str, Any]) -> dict[str, Any]:
    """Holm over the two H1s, then each card's verdict."""
    hp = holm({P1_ID: p1["p_h1"], P2_ID: p2["p_h1"]})
    p1_pass = bool(p1["rules_validation_e1"]["all_pass"]) and hp[P1_ID] <= ALPHA
    p2_rules = bool(p2["rules_development_e1"]["all_pass"])
    p2_val = p2.get("rules_validation_e1")
    p2_pass = p2_rules and hp[P2_ID] <= ALPHA and p2_val is not None and all(p2_val.values())
    return {
        "holm_h1": {
            P1_ID: {"p": p1["p_h1"], "holm_p": hp[P1_ID]},
            P2_ID: {"p": p2["p_h1"], "holm_p": hp[P2_ID]},
        },
        P1_ID: "pass" if p1_pass else "fail",
        P2_ID: "pass" if p2_pass else "fail",
    }


def log_decisions(
    log: TrialLog, p1: Mapping[str, Any], p2: Mapping[str, Any], dec: Mapping[str, Any]
) -> None:
    """Rule flags, p-values and Holm in ``trials.jsonl``."""
    v1 = p1["samples"]["validation"]
    n1 = int(v1["policies"]["E1"]["days"])
    for k, v in p1["rules_validation_e1"].items():
        log.add(f"{P1_ID}/H1/E1", "validation", f"rule_{k}", float(v), "pass", n=n1)
    log.add(f"{P1_ID}/H1/E1", "validation", "p_one_sided", p1["p_h1"], "probability", n=n1)
    log.add(
        f"{P1_ID}/H1/E1",
        "validation",
        "p_holm",
        dec["holm_h1"][P1_ID]["holm_p"],
        "probability",
        n=n1,
        note="Holm over the two H1s",
    )
    for s, d in p1["secondaries_holm_validation"].items():
        log.add(
            f"{P1_ID}/{s}/{d['policy']}",
            "validation",
            "p_holm",
            d["holm_p"],
            "probability",
            n=n1,
            note="Holm over the four secondaries; does not decide",
        )
    d2 = p2["samples"]["development"]
    n2 = int(d2["policies"]["E1"]["days"])
    for k, v in p2["rules_development_e1"].items():
        log.add(f"{P2_ID}/H1/E1", "development", f"rule_{k}", float(v), "pass", n=n2)
    log.add(f"{P2_ID}/H1/E1", "development", "p_one_sided", p2["p_h1"], "probability", n=n2)
    log.add(
        f"{P2_ID}/H1/E1",
        "development",
        "p_holm",
        dec["holm_h1"][P2_ID]["holm_p"],
        "probability",
        n=n2,
        note="Holm over the two H1s",
    )
    for s, d in p2["secondaries_holm_development"].items():
        log.add(
            f"{P2_ID}/{s}/{d['policy']}",
            "development",
            "p_holm",
            d["holm_p"],
            "probability",
            n=n2,
            note="Holm over the four secondaries; does not decide",
        )
    for k, v in p2.get("rules_validation_e1", {}).items():
        n = int(p2["samples"]["validation"]["policies"]["E1"]["days"])
        log.add(f"{P2_ID}/H1/E1", "validation", f"rule_{k}", float(v), "pass", n=n)


def main() -> int:
    """Run both cards and write the outputs."""
    rt = desk_round_trip_bp()
    code = code_hash()
    log = TrialLog(code)
    p1 = card_p1(rt, log)
    p2 = card_p2(rt, log)
    dec = decide(p1, p2)
    log_decisions(log, p1, p2, dec)
    figs = figures(p1, p2)
    for c in (p1, p2):
        c.pop("_paths")
    res = {
        "batch": "L0 batch 14 (b14_passive)",
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "order_size_usd_k_dv01": K_DV01,
        "code_sha256": code,
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "units": "yield bp per trade or per day at USD 3k DV01 per order; USD = 3,000 x bp",
        "conventions": {
            "tick": "1/64",
            "duration": DURATION,
            "fee_usd_per_contract_side": 1.25,
            "nw_lag": NW_LAG,
            "stress_decides": "A",
            "markouts_s": list(MARKOUTS_S),
        },
        "decision": dec,
        "P1_R05PAS": p1,
        "P2_REV5PAS": p2,
        "figures": figs,
    }
    (OUT / "results.json").write_text(json.dumps(clean(res), indent=1) + "\n")
    with (OUT / "trials.jsonl").open("w") as f:
        f.writelines(json.dumps(row) + "\n" for row in log.rows)
    sys.stdout.write(json.dumps(clean(dec), indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
