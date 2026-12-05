#!/usr/bin/env python3
"""OPS-1 study (Claude, round 1): Fed coupon operations and the purchased sector, futures pair.

Usage (from the worktree root)::

    USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/OPS-1/claude/study.py

Implements ``research/signals/OPS-1/README.md`` (no amendment). Reads only ``ustalpha.studies.ops1``
and, for one diagnostic, the SUP-1 Claude study's published monthly positions. Steps:

1. Operations: ``Outright Coupon Purchase`` (+1) and ``Outright Coupon Sale`` (-1) with par
   accepted >= USD 100 million, dated inside development or validation. Every row of the operation
   table is accounted for (mapped or excluded with a reason).
2. Sector of a future on session d: first day of the delivery month of the front contract on d
   plus the CME minimum remaining term; an operation covers F when its range contains that date.
   TN is in the universe from 2016-01-11.
3. Pairs: each covered F with one direction that day, hedged with the nearest uncovered future
   (ties: the shorter); exit at the latest close time of F's covering operations.
4. Marks (``PROCESS.md`` 2b, C1): close of the last bar starting 14:00..14:59 New York on the
   session's calendar day. Entry: the last session before d on which both legs' contracts (the
   front on d) have a mark. Exit: the bar starting one minute before the close time (fallback: the
   last bar starting in the 15 minutes before it, same session).
5. Leg P&L per unit long in yield bp: 1e4 * (P_exit / P_entry - 1) / D (see REPORT.md, deviation
   1: the pre-registration's sign is read as the P&L of the long). Pair = dir * (r_F - r_G).
6. Costs: desk (``desk-v1``) four orders at USD 3k DV01 per pair (two per leg, per root); stress
   (``tick-v1``) one tick + USD 2.50 per contract per round trip, both legs, at the entry price.
7. Statistics, benchmark (b), diagnostics, the six secondary tests (Holm), deflated Sharpe, kill
   criteria, causality self-checks.

Writes ``results.json`` and ``trials.jsonl`` next to this file. No price, volume or cost parameter
is written or printed: only dates, futures, directions, positions and derived returns.
"""

import datetime as dt
import hashlib
import json
import math
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import ops1

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]
type Json = dict[str, Any]

HERE: Final = Path(__file__).resolve().parent
SUP1_RESULTS: Final = HERE.parents[1] / "SUP-1" / "claude" / "results.json"
NY: Final = ZoneInfo("America/New_York")
RUN_ID: Final = "claude-r1-20261205"
ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
MIN_TERM_MONTHS: Final = {"ZT": 21, "ZF": 50, "ZN": 78, "TN": 113, "ZB": 180, "UB": 300}
DURATION: Final = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
FACE: Final = {
    "ZT": 200_000,
    "ZF": 100_000,
    "ZN": 100_000,
    "TN": 100_000,
    "ZB": 100_000,
    "UB": 100_000,
}
TN_START: Final = dt.date(2016, 1, 11)
MIN_ACCEPTED_USD: Final = 100e6
COUPON_TYPES: Final = {"Outright Coupon Purchase": 1, "Outright Coupon Sale": -1}
MBS_TYPE: Final = "Outright TBA Purchase"
SIZE_K: Final = 3.0  # USD k DV01 per order: the only public desk size
USD_PER_BP: Final = 1000.0 * SIZE_K  # one unit = USD 3k DV01 per leg
FEE_USD: Final = 2.5  # per contract per round trip (tick-v1)
MONTH_CODES: Final = "FGHJKMNQUVXZ"
MATCH_OFFSETS: Final = (-14, -7, 7, 14)
SIZE_LOOKBACK_DAYS: Final = 60
SIZE_MIN_OPS: Final = 20
SIZE_CLIP: Final = (0.25, 2.0)
MARCH_2020: Final = (dt.date(2020, 3, 12), dt.date(2020, 4, 30))
SEED: Final = 20261205
NS_PER_MIN: Final = 60_000_000_000
SECONDARY: Final = (
    "S1/outright",
    "S2/entry0845",
    "S3/post-op",
    "S4/size",
    "S5/mbs",
    "S6/purchases-only",
)


# ----------------------------------------------------------------------------------------------
# Data structures
# ----------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Bars:
    """One contract's 1-minute bars (start in UTC ns) and its C1 marks per session."""

    ts: IntArray
    close: FloatArray
    session: npt.NDArray[np.datetime64]
    mark_session: npt.NDArray[np.datetime64]
    mark_close: FloatArray


@dataclass(frozen=True, slots=True, kw_only=True)
class Contract:
    """A dated futures contract: key, root, symbol, delivery month and tick on its listing."""

    key: str
    root: str
    symbol: str
    delivery_first_day: dt.date
    tick: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Op:
    """One Treasury operation row as used by the study (amounts in USD)."""

    op_id: str
    date: dt.date
    close: dt.time
    start: dt.date
    end: dt.date
    direction: int
    accepted: float
    kind: str


@dataclass(frozen=True, slots=True, kw_only=True)
class PairSpec:
    """A pair decided from the operation table alone: F, hedge G, direction, exit clock."""

    date: dt.date
    f: str
    g: str
    direction: int
    exit_clock: dt.time
    op_ids: tuple[str, ...]
    par_cover: float


@dataclass(frozen=True, slots=True, kw_only=True)
class LegPx:
    """Prices of one leg (contract points; internal only, never written)."""

    key: str
    entry: float
    at_0844: float
    at_0859: float
    exit: float
    mark_d: float
    tick: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Priced:
    """A priced pair: the entry session and both legs' prices."""

    entry_session: dt.date
    f: LegPx
    g: LegPx


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Every contract's bars, the front contract per root and session, and the session list."""

    bars: Mapping[str, Bars]
    contracts: Mapping[str, Contract]
    front: Mapping[tuple[str, dt.date], str]
    sessions: frozenset[dt.date]


# ----------------------------------------------------------------------------------------------
# Loading
# ----------------------------------------------------------------------------------------------


def make_bars(
    ts: IntArray, close: FloatArray, session: npt.NDArray[np.datetime64], mark_ok: BoolArray
) -> Bars:
    """Bars of one contract sorted by time, with the C1 mark (last 14:00-14:59 bar) per session."""
    idx = np.flatnonzero(mark_ok)
    sess = session[idx]
    uniq, first_rev = np.unique(sess[::-1], return_index=True)
    last = idx[len(idx) - 1 - first_rev]
    return Bars(ts=ts, close=close, session=session, mark_session=uniq, mark_close=close[last])


def load_bars(root: str) -> dict[str, Bars]:
    """All contracts of ``root``: bars keyed by ``symbol#instrument_id``."""
    raw = ops1.bars_1m(root)[["ts", "session_date", "instrument_id", "symbol", "close"]]
    ny = raw["ts"].dt.tz_convert(NY)
    sess = pd.to_datetime(raw["session_date"]).to_numpy().astype("datetime64[D]")
    ny_day = ny.dt.tz_localize(None).dt.normalize().to_numpy().astype("datetime64[D]")
    mark_ok = ((ny.dt.hour == 14).to_numpy()) & (ny_day == sess)
    keys = (raw["symbol"].astype(str) + "#" + raw["instrument_id"].astype(str)).to_numpy()
    ts_ns = pd.DatetimeIndex(raw["ts"]).as_unit("ns").asi8
    close = raw["close"].to_numpy(dtype=float)
    order = np.lexsort((ts_ns, keys))
    keys, ts_ns, close = keys[order], ts_ns[order], close[order]
    sess, mark_ok = sess[order], mark_ok[order]
    cut = np.flatnonzero(keys[1:] != keys[:-1]) + 1
    out: dict[str, Bars] = {}
    for a, b in zip(np.r_[0, cut], np.r_[cut, len(keys)], strict=True):
        if np.any(np.diff(ts_ns[a:b]) <= 0):
            msg = f"{keys[a]}: duplicate or unsorted bar times"
            raise ValueError(msg)
        out[str(keys[a])] = make_bars(ts_ns[a:b], close[a:b], sess[a:b], mark_ok[a:b])
    return out


def load_contracts(keys: Iterable[str]) -> dict[str, Contract]:
    """Delivery month (from the symbol's month code and the expiration) and tick of each contract.

    The tick is looked up by instrument id and symbol together (``PROCESS.md`` 2b); the row must
    be unique.
    """
    ins = ops1.instruments()
    ins = ins[ins["root"].isin(ROOTS) & (ins["instrument_class"] == "F")]
    out: dict[str, Contract] = {}
    for key in keys:
        sym, iid = key.split("#")
        row = ins[(ins["raw_symbol"] == sym) & (ins["instrument_id"] == int(iid))]
        if len(row) != 1:
            msg = f"{key}: {len(row)} instrument rows"
            raise ValueError(msg)
        exp = pd.Timestamp(row["expiration"].iloc[0])
        month = MONTH_CODES.index(sym[-2]) + 1
        if exp.month != month:
            msg = f"{key}: expiration month {exp.month} differs from the month code {month}"
            raise ValueError(msg)
        out[key] = Contract(
            key=key,
            root=str(row["root"].iloc[0]),
            symbol=sym,
            delivery_first_day=dt.date(exp.year, month, 1),
            tick=float(row["min_price_increment"].iloc[0]),
        )
    return out


def load_market() -> Market:
    """Bars of all six roots, contracts, the front contract per (root, session), sessions."""
    bars: dict[str, Bars] = {}
    for root in ROOTS:
        bars |= load_bars(root)
    rolls = ops1.rolls()
    rolls = rolls[rolls["root"].isin(ROOTS) & rolls["front_id"].notna()]
    front: dict[tuple[str, dt.date], str] = {}
    for root, day, iid, sym in zip(
        rolls["root"], rolls["session_date"], rolls["front_id"], rolls["front_symbol"], strict=True
    ):
        d = pd.Timestamp(day).date()
        if root == "TN" and d < TN_START:
            continue  # the TN root before 2016 is another product (TN from its 2016 launch)
        key = f"{sym}#{int(iid)}"
        if key in bars:
            front[(str(root), d)] = key
    contracts = load_contracts(sorted(set(front.values())))
    sess = frozenset(pd.Timestamp(x).date() for x in ops1.sessions()["session_date"])
    return Market(bars=bars, contracts=contracts, front=front, sessions=sess)


def parse_tsy_ops() -> tuple[list[Op], pd.DataFrame]:
    """Every Treasury operation row as an ``Op`` (direction 0 for non-coupon types) and the raw."""
    raw = ops1.fed_tsy_ops()
    out = []
    for r in raw.itertuples(index=False):
        direction = COUPON_TYPES.get(str(r.operationType), 0)
        if direction and {"P": 1, "S": -1}[str(r.operationDirection)] != direction:
            msg = f"{r.operationId}: direction field disagrees with the type"
            raise ValueError(msg)
        out.append(
            Op(
                op_id=str(r.operationId),
                date=dt.date.fromisoformat(str(r.operationDate)),
                close=dt.time.fromisoformat(str(r.closeTime)),
                start=dt.date.fromisoformat(str(r.maturityRangeStart)),
                end=dt.date.fromisoformat(str(r.maturityRangeEnd)),
                direction=direction,
                accepted=float(r.totalParAmtAccepted),
                kind=str(r.operationType),
            )
        )
    return out, raw


def parse_mbs_ops() -> list[Op]:
    """Agency MBS TBA purchases (direction +1) with par accepted >= USD 100 million."""
    raw = ops1.fed_ambs_ops()
    raw = raw[raw["operationType"] == MBS_TYPE]
    return [
        Op(
            op_id=str(r.operationId),
            date=dt.date.fromisoformat(str(r.operationDate)),
            close=dt.time.fromisoformat(str(r.closeTime)),
            start=dt.date.min,
            end=dt.date.min,
            direction=1,
            accepted=float(r.totalAmtAcceptedPar),
            kind=MBS_TYPE,
        )
        for r in raw.itertuples(index=False)
        if float(r.totalAmtAcceptedPar) >= MIN_ACCEPTED_USD
    ]


# ----------------------------------------------------------------------------------------------
# Sector map and pair specification (operation table only)
# ----------------------------------------------------------------------------------------------


def add_months(d: dt.date, months: int) -> dt.date:
    """``d`` (a first of month) plus ``months`` calendar months."""
    y, m = divmod(d.month - 1 + months, 12)
    return dt.date(d.year + y, m + 1, d.day)


def sector_dates(day: dt.date, mkt: Market) -> dict[str, dt.date]:
    """S_F(d) for each future in the universe on ``day`` (front contract's delivery month + m_F)."""
    out = {}
    for root in ROOTS:
        key = mkt.front.get((root, day))
        if key is None:
            continue
        out[root] = add_months(mkt.contracts[key].delivery_first_day, MIN_TERM_MONTHS[root])
    return out


def hedge_for(f: str, candidates: Iterable[str]) -> str | None:
    """Nearest future to ``f`` by minimum term among ``candidates`` (ties: the shorter)."""
    pool = sorted(
        candidates, key=lambda g: (abs(MIN_TERM_MONTHS[g] - MIN_TERM_MONTHS[f]), MIN_TERM_MONTHS[g])
    )
    return pool[0] if pool else None


def day_pairs(
    day: dt.date, ops_d: Sequence[Op], mkt: Market
) -> tuple[list[PairSpec], dict[str, str], dict[str, list[str]]]:
    """Pairs of one operation day from the operation table only.

    Returns:
        The pairs, the skipped futures with a reason, and each operation's covered futures.
    """
    sec = sector_dates(day, mkt)
    cover: dict[str, list[Op]] = defaultdict(list)
    op_cover: dict[str, list[str]] = {o.op_id: [] for o in ops_d}
    for o in ops_d:
        for root, s in sec.items():
            if o.start <= s <= o.end:
                cover[root].append(o)
                op_cover[o.op_id].append(root)
    uncovered = [r for r in sec if r not in cover]
    pairs: list[PairSpec] = []
    skipped: dict[str, str] = {}
    for f in (r for r in ROOTS if r in cover):
        dirs = {o.direction for o in cover[f]}
        if len(dirs) > 1:
            skipped[f] = "mixed directions"
            continue
        g = hedge_for(f, uncovered)
        if g is None:
            skipped[f] = "no unpurchased hedge future"
            continue
        pairs.append(
            PairSpec(
                date=day,
                f=f,
                g=g,
                direction=dirs.pop(),
                exit_clock=max(o.close for o in cover[f]),
                op_ids=tuple(o.op_id for o in cover[f]),
                par_cover=float(sum(o.accepted for o in cover[f])),
            )
        )
    return pairs, skipped, op_cover


# ----------------------------------------------------------------------------------------------
# Pricing
# ----------------------------------------------------------------------------------------------


def utc_ns(day: dt.date, clock: dt.time) -> int:
    """New York clock time on ``day`` as UTC nanoseconds."""
    t = dt.datetime.combine(day, clock, tzinfo=NY)
    return int(pd.Timestamp(t).tz_convert("UTC").value)


def bar_close_before(b: Bars, day: dt.date, clock: dt.time) -> float:
    """Close of the bar starting one minute before ``clock`` on session ``day``.

    Fallback: the last bar starting in the 15 minutes before ``clock``, same session; else NaN.
    """
    t = utc_ns(day, clock)
    i = int(np.searchsorted(b.ts, t - NS_PER_MIN, side="right")) - 1
    if i < 0 or b.ts[i] < t - 15 * NS_PER_MIN or b.session[i] != np.datetime64(day, "D"):
        return math.nan
    return float(b.close[i])


def mark_on(b: Bars, day: dt.date) -> float:
    """C1 mark of session ``day`` (NaN when the session has none)."""
    d = np.datetime64(day, "D")
    i = int(np.searchsorted(b.mark_session, d))
    if i < len(b.mark_session) and b.mark_session[i] == d:
        return float(b.mark_close[i])
    return math.nan


def entry_session(bf: Bars, bg: Bars, day: dt.date) -> dt.date | None:
    """The last session before ``day`` on which both contracts have a C1 mark."""
    d = np.datetime64(day, "D")
    common = np.intersect1d(
        bf.mark_session[bf.mark_session < d], bg.mark_session[bg.mark_session < d]
    )
    if len(common) == 0:
        return None
    return pd.Timestamp(common[-1]).date()


def leg_px(
    mkt: Market, key: str, bars: Bars, day: dt.date, *, entry: dt.date, exit_clock: dt.time
) -> LegPx:
    """Prices of one leg on ``day`` with the entry mark of session ``entry``."""
    return LegPx(
        key=key,
        entry=mark_on(bars, entry),
        at_0844=bar_close_before(bars, day, dt.time(8, 45)),
        at_0859=bar_close_before(bars, day, dt.time(9, 0)),
        exit=bar_close_before(bars, day, exit_clock),
        mark_d=mark_on(bars, day),
        tick=mkt.contracts[key].tick,
    )


def price_pair(mkt: Market, day: dt.date, f: str, g: str, exit_clock: dt.time) -> Priced | str:
    """Price a pair (front contracts on ``day``); a string is the reason it cannot be traded."""
    kf, kg = mkt.front.get((f, day)), mkt.front.get((g, day))
    if kf is None or kg is None:
        return "no front contract"
    bf, bg = mkt.bars[kf], mkt.bars[kg]
    s = entry_session(bf, bg, day)
    if s is None:
        return "no entry mark"
    pf = leg_px(mkt, kf, bf, day, entry=s, exit_clock=exit_clock)
    pg = leg_px(mkt, kg, bg, day, entry=s, exit_clock=exit_clock)
    if not (math.isfinite(pf.exit) and math.isfinite(pg.exit)):
        return "no exit bar"
    return Priced(entry_session=s, f=pf, g=pg)


def ret_bp(p0: float, p1: float, root: str, base: float | None = None) -> float:
    """Yield-bp P&L of one unit long from ``p0`` to ``p1`` (price bps on ``base`` / duration)."""
    return 1e4 * (p1 - p0) / (base if base is not None else p0) / DURATION[root]


def stress_leg_bp(p: float, tick: float, root: str) -> float:
    """``tick-v1`` round trip of one leg: one tick + USD 2.50 per contract, yield bp per unit."""
    return (1e4 * tick / p + 1e4 * FEE_USD / (p / 100 * FACE[root])) / DURATION[root]


def desk_bp(cost: Mapping[str, desk_cost.DeskCost], roots: Iterable[str], orders: float) -> float:
    """Desk cost of ``orders`` orders per listed root at USD 3k DV01, yield bp per unit."""
    return float(sum(orders * cost[r].order_cost_bp(SIZE_K) for r in roots))


# ----------------------------------------------------------------------------------------------
# Building the samples
# ----------------------------------------------------------------------------------------------


def window_of(day: dt.date, windows: Mapping[str, tuple[dt.date, dt.date]]) -> str | None:
    """Development or validation by operation date (None outside both)."""
    for name in ("development", "validation"):
        a, b = windows[name]
        if a <= day <= b:
            return name
    return None


def eligible_ops(
    tsy: Sequence[Op], windows: Mapping[str, tuple[dt.date, dt.date]]
) -> tuple[dict[dt.date, list[Op]], dict[str, str]]:
    """Operations of the study by day, and the first-stage exclusions by operation id."""
    by_day: dict[dt.date, list[Op]] = defaultdict(list)
    excl: dict[str, str] = {}
    for o in tsy:
        if not o.direction:
            excl[o.op_id] = f"type excluded ({o.kind})"
        elif o.accepted < MIN_ACCEPTED_USD:
            excl[o.op_id] = "par accepted below USD 100 million (small-value exercise)"
        elif window_of(o.date, windows) is None:
            excl[o.op_id] = "outside development and validation"
        else:
            by_day[o.date].append(o)
    return dict(sorted(by_day.items())), excl


def all_specs(
    by_day: Mapping[dt.date, Sequence[Op]], mkt: Market
) -> tuple[list[PairSpec], dict[tuple[dt.date, str], str], dict[str, list[str]]]:
    """Pair specifications of every day, skipped (day, future) reasons, coverage per operation."""
    specs: list[PairSpec] = []
    skipped: dict[tuple[dt.date, str], str] = {}
    op_cover: dict[str, list[str]] = {}
    for day, ops_d in by_day.items():
        p, s, c = day_pairs(day, ops_d, mkt)
        specs += p
        skipped |= {(day, f): why for f, why in s.items()}
        op_cover |= c
    return specs, skipped, op_cover


def pair_row(
    spec: PairSpec, px: Priced, window: str, cost: Mapping[str, desk_cost.DeskCost]
) -> dict[str, object]:
    """One H1 pair: positions and derived returns (gross, net, stress, parts, variants' inputs)."""
    f, g, d = spec.f, spec.g, spec.direction
    rf = ret_bp(px.f.entry, px.f.exit, f)
    rg = ret_bp(px.g.entry, px.g.exit, g)
    gross = d * (rf - rg)
    on = d * (ret_bp(px.f.entry, px.f.at_0859, f) - ret_bp(px.g.entry, px.g.at_0859, g))
    s2 = d * (ret_bp(px.f.at_0844, px.f.exit, f) - ret_bp(px.g.at_0844, px.g.exit, g))
    s3 = -d * (ret_bp(px.f.exit, px.f.mark_d, f) - ret_bp(px.g.exit, px.g.mark_d, g))
    if spec.exit_clock >= dt.time(15, 0):
        s3 = math.nan  # the window closes after the 15:00 mark: no post-operation leg
    stress_f = stress_leg_bp(px.f.entry, px.f.tick, f)
    stress_g = stress_leg_bp(px.g.entry, px.g.tick, g)
    c4 = desk_bp(cost, (f, g), 2)
    return {
        "date": spec.date,
        "window": window,
        "year": spec.date.year,
        "f": f,
        "g": g,
        "direction": d,
        "exit_clock": spec.exit_clock.strftime("%H:%M"),
        "entry_session": px.entry_session,
        "gross_bp": gross,
        "net_bp": gross - c4,
        "stress_net_bp": gross - stress_f - stress_g,
        "overnight_bp": on,
        "intraday_bp": gross - on if math.isfinite(on) else math.nan,
        "s1_gross_bp": d * rf,
        "s1_net_bp": d * rf - desk_bp(cost, (f,), 2),
        "s2_net_bp": s2 - c4,
        "s3_net_bp": s3 - c4,
        "par_cover": spec.par_cover,
        "op_ids": ",".join(spec.op_ids),
        "cost4_bp": c4,
    }


def price_all(
    specs: Sequence[PairSpec],
    mkt: Market,
    windows: Mapping[str, tuple[dt.date, dt.date]],
    cost: Mapping[str, desk_cost.DeskCost],
) -> tuple[pd.DataFrame, dict[tuple[dt.date, str], str], dict[tuple[dt.date, str], Priced]]:
    """Price every pair; returns the pair table, untraded (day, F) reasons and the priced legs."""
    rows, untraded, priced = [], {}, {}
    for sp in specs:
        px = price_pair(mkt, sp.date, sp.f, sp.g, sp.exit_clock)
        if isinstance(px, str):
            untraded[(sp.date, sp.f)] = px
            continue
        w = window_of(sp.date, windows)
        if w is None:
            msg = f"{sp.date}: pair outside the windows"
            raise ValueError(msg)
        rows.append(pair_row(sp, px, w, cost))
        priced[(sp.date, sp.f)] = px
    return pd.DataFrame(rows), untraded, priced


def size_weights(
    pairs: pd.DataFrame, by_day: Mapping[dt.date, Sequence[Op]], op_cover: Mapping[str, list[str]]
) -> FloatArray:
    """Secondary 4: w = par covering F / median par of covering operations on the previous 60
    operation days (at least 20 operations), clipped to [0.25, 2]; NaN when too few.
    """  # noqa: D205
    days = sorted(by_day)
    amounts = [[o.accepted for o in by_day[d] if op_cover.get(o.op_id)] for d in days]
    pos = {d: i for i, d in enumerate(days)}
    out = np.full(len(pairs), np.nan)
    for j, (day, par) in enumerate(zip(pairs["date"], pairs["par_cover"], strict=True)):
        i = pos[day]
        ref = [a for lst in amounts[max(0, i - SIZE_LOOKBACK_DAYS) : i] for a in lst]
        if len(ref) >= SIZE_MIN_OPS:
            out[j] = float(np.clip(par / np.median(ref), *SIZE_CLIP))
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class PairRef:
    """The positions of one traded pair (no price)."""

    date: dt.date
    f: str
    g: str
    direction: int
    clock: dt.time
    window: str


def pair_refs(pairs: pd.DataFrame) -> list[PairRef]:
    """The pair table's rows as typed records."""
    cols = [pairs[c].tolist() for c in ("date", "f", "g", "direction", "exit_clock", "window")]
    return [
        PairRef(
            date=d,
            f=str(f),
            g=str(g),
            direction=int(x),
            clock=dt.time.fromisoformat(str(c)),
            window=str(w),
        )
        for d, f, g, x, c, w in zip(*cols, strict=True)
    ]


def benchmark_b(
    pairs: pd.DataFrame, mkt: Market, any_coupon_days: frozenset[dt.date]
) -> tuple[FloatArray, IntArray]:
    """Benchmark (b): the same pair on d -/+ 7, 14 calendar days that are sessions without any
    coupon operation; mean gross over those found (NaN if none) and the number found.
    """  # noqa: D205
    mean = np.full(len(pairs), np.nan)
    found = np.zeros(len(pairs), dtype=np.int64)
    for j, r in enumerate(pair_refs(pairs)):
        vals = []
        for k in MATCH_OFFSETS:
            m = r.date + dt.timedelta(days=k)
            if m not in mkt.sessions or m in any_coupon_days:
                continue
            px = price_pair(mkt, m, r.f, r.g, r.clock)
            if isinstance(px, str):
                continue
            rf = ret_bp(px.f.entry, px.f.exit, r.f)
            vals.append(r.direction * (rf - ret_bp(px.g.entry, px.g.exit, r.g)))
        if vals:
            mean[j], found[j] = float(np.mean(vals)), len(vals)
    return mean, found


def benchmark_wide(
    pairs: pd.DataFrame, mkt: Market, any_coupon_days: frozenset[dt.date]
) -> pd.DataFrame:
    """Diagnostic (not pre-registered): each pair and its F leg alone on every session within 30
    calendar days of d with no coupon operation (same entry rule and exit clock).
    """  # noqa: D205
    rows = []
    for r in pair_refs(pairs):
        clock, f, g, d = r.clock, r.f, r.g, r.direction
        for k in range(-30, 31):
            m = r.date + dt.timedelta(days=k)
            if k == 0 or m not in mkt.sessions or m in any_coupon_days:
                continue
            px = price_pair(mkt, m, f, g, clock)
            if isinstance(px, str):
                continue
            rf = ret_bp(px.f.entry, px.f.exit, f)
            rows.append(
                {
                    "window": r.window,
                    "pair_gross_bp": d * (rf - ret_bp(px.g.entry, px.g.exit, g)),
                    "outright_gross_bp": d * rf,
                }
            )
    return pd.DataFrame(rows)


def mbs_pairs(
    mbs: Sequence[Op],
    mkt: Market,
    windows: Mapping[str, tuple[dt.date, dt.date]],
    cost: Mapping[str, desk_cost.DeskCost],
) -> tuple[pd.DataFrame, Counter[str]]:
    """Secondary 5: long ZN short ZF from the prior 15:00 mark to the day's latest MBS close."""
    by_day: dict[dt.date, list[Op]] = defaultdict(list)
    for o in mbs:
        if window_of(o.date, windows) == "development":
            by_day[o.date].append(o)
    rows, why = [], Counter[str]()
    for day in sorted(by_day):
        clock = max(o.close for o in by_day[day])
        px = price_pair(mkt, day, "ZN", "ZF", clock)
        if isinstance(px, str):
            why[px] += 1
            continue
        gross = ret_bp(px.f.entry, px.f.exit, "ZN") - ret_bp(px.g.entry, px.g.exit, "ZF")
        rows.append(
            {"date": day, "year": day.year, "net_bp": gross - desk_bp(cost, ("ZN", "ZF"), 2)}
        )
    return pd.DataFrame(rows), why


# ----------------------------------------------------------------------------------------------
# Statistics
# ----------------------------------------------------------------------------------------------


def nw_lag(n: int) -> int:
    """Pre-registered Newey-West lag: max(floor(4 (T/100)^(2/9)), 2)."""
    lag: int = math.floor(4 * (n / 100) ** (2 / 9))
    return max(lag, 2)


def nw_t(x: Sequence[float] | FloatArray) -> float:
    """Newey-West (Bartlett) t of the mean with the pre-registered lag; NaN under 10 obs."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    lag = min(nw_lag(n), n - 1)
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def daily(
    pairs: pd.DataFrame, cols: Sequence[str], weights: FloatArray | None = None
) -> pd.DataFrame:
    """Daily series of operation days: the sum over the day's pairs of each column."""
    x = pairs[["date", "year", *cols]].copy()
    if weights is not None:
        x[list(cols)] = x[list(cols)].mul(weights, axis=0)
    out = x.groupby("date", sort=True).agg(
        year=("year", "first"),
        pairs=(cols[0], "count"),
        **{c: (c, lambda s: s.sum(min_count=1)) for c in cols},
    )
    return out[out["pairs"] > 0].reset_index()


def concentration(day: pd.DataFrame, col: str) -> Json:
    """Best and worst day, mean without each, leave-one-year-out NW t range."""
    v = day[col].to_numpy(dtype=float)
    ib, iw = int(np.argmax(v)), int(np.argmin(v))
    loyo = {int(y): nw_t(v[(day["year"] != y).to_numpy()]) for y in sorted(day["year"].unique())}
    fin = [t for t in loyo.values() if math.isfinite(t)]
    return {
        "best_day": str(day["date"].iloc[ib]),
        "best_bp": float(v[ib]),
        "mean_without_best_bp": float(np.delete(v, ib).mean()),
        "worst_day": str(day["date"].iloc[iw]),
        "worst_bp": float(v[iw]),
        "mean_without_worst_bp": float(np.delete(v, iw).mean()),
        "loyo_nw_t_min": min(fin) if fin else math.nan,
        "loyo_nw_t_max": max(fin) if fin else math.nan,
        "loyo_nw_t_by_dropped_year": loyo,
    }


def series_stats(v: FloatArray, per_year: float) -> Json:
    """Mean, NW t, sd, hit rate and annualised Sharpe of one series."""
    v = v[np.isfinite(v)]
    if len(v) < 2:
        return {"n": len(v)}
    sd = float(v.std(ddof=1))
    return {
        "n": len(v),
        "mean_bp": float(v.mean()),
        "nw_t": nw_t(v),
        "nw_lag": nw_lag(len(v)),
        "sd_bp": sd,
        "hit_rate": float((v > 0).mean()),
        "sharpe_annual": float(v.mean() / sd * math.sqrt(per_year)) if sd > 0 else math.nan,
    }


def by_year(pairs: pd.DataFrame, col: str) -> dict[int, Json]:
    """Per calendar year: operation days, pairs, mean per pair and per day, NW t of the days."""
    out: dict[int, Json] = {}
    for y in sorted({int(v) for v in pairs["year"].tolist()}):
        p = pairs[pairs["year"] == y]
        dd = daily(p, [col])
        out[y] = {
            "days": len(dd),
            "pairs": int(p[col].notna().sum()),
            "mean_per_pair_bp": float(p[col].mean()),
            "mean_per_day_bp": float(dd[col].mean()),
            "nw_t_day": nw_t(dd[col].to_numpy()),
        }
    return out


def window_report(pairs: pd.DataFrame, years: float) -> Json:
    """The H1 statistics of one window (pre-registration section 3)."""
    day = daily(pairs, ["gross_bp", "net_bp", "stress_net_bp", "overnight_bp", "intraday_bp"])
    per_year = len(day) / years
    net_day = series_stats(day["net_bp"].to_numpy(dtype=float), per_year)
    rep: Json = {
        "operation_days": len(day),
        "pairs": len(pairs),
        "share_sales": float((pairs["direction"] < 0).mean()),
        "operation_days_per_year": per_year,
        "per_pair": {
            c: {
                "mean_bp": float(pairs[c].mean()),
                "nw_t": nw_t(pairs[c].to_numpy(dtype=float)),
                "n": int(pairs[c].notna().sum()),
            }
            for c in ("gross_bp", "net_bp", "stress_net_bp", "overnight_bp", "intraday_bp")
        },
        "per_day_net": net_day,
        "per_day_gross": series_stats(day["gross_bp"].to_numpy(dtype=float), per_year),
        "per_day_stress_net": series_stats(day["stress_net_bp"].to_numpy(dtype=float), per_year),
        "per_day_overnight_gross": series_stats(
            day["overnight_bp"].to_numpy(dtype=float), per_year
        ),
        "per_day_intraday_gross": series_stats(day["intraday_bp"].to_numpy(dtype=float), per_year),
        "usd_per_pair_net": float(pairs["net_bp"].mean()) * USD_PER_BP,
        "usd_per_day_net": float(day["net_bp"].mean()) * USD_PER_BP,
        "usd_per_year_net": float(day["net_bp"].mean()) * USD_PER_BP * per_year,
        "concentration_net_day": concentration(day, "net_bp"),
        "by_year_net": by_year(pairs, "net_bp"),
        "by_future_net": {
            f: {
                "pairs": len(p),
                "mean_net_per_pair_bp": float(p["net_bp"].mean()),
                "nw_t_pair": nw_t(p["net_bp"].to_numpy(dtype=float)),
                "share_sales": float((p["direction"] < 0).mean()),
                "hedges": dict(Counter(p["g"])),
            }
            for f, p in pairs.groupby("f")
        },
        "first_day": str(day["date"].min()),
        "last_day": str(day["date"].max()),
    }
    for name, sub in (
        ("purchases", pairs[pairs["direction"] > 0]),
        ("sales", pairs[pairs["direction"] < 0]),
    ):
        if len(sub):
            dd = daily(sub, ["net_bp"])
            rep[f"{name}_only"] = {
                "pairs": len(sub),
                "days": len(dd),
                "mean_net_per_pair_bp": float(sub["net_bp"].mean()),
                "mean_net_per_day_bp": float(dd["net_bp"].mean()),
                "nw_t_day": nw_t(dd["net_bp"].to_numpy()),
            }
    return rep


def holm(p: Sequence[float]) -> list[float]:
    """Holm step-down adjusted p-values, in input order."""
    order = np.argsort(p)
    m = len(p)
    adj = np.empty(m)
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * p[i]))
        adj[i] = run
    return adj.tolist()


def deflated_sharpe(x: FloatArray, trial_sr: Sequence[float]) -> Json:
    """Bailey and Lopez de Prado (2014): H1's per-day Sharpe against the trials' maximum."""
    n, trials = len(x), len(trial_sr)
    sr = float(x.mean() / x.std(ddof=1))
    sd_trials = float(np.std(trial_sr, ddof=1))
    emc = 0.5772156649
    sr0 = sd_trials * (
        (1 - emc) * stats.norm.ppf(1 - 1 / trials) + emc * stats.norm.ppf(1 - 1 / (trials * math.e))
    )
    sk, ku = float(stats.skew(x)), float(stats.kurtosis(x, fisher=False))
    den = math.sqrt(max(1 - sk * sr + (ku - 1) / 4 * sr**2, 1e-12))
    return {
        "sr_per_day": sr,
        "sr0_per_day": float(sr0),
        "trials": trials,
        "dsr": float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den)),
    }


def sec_report(day: pd.DataFrame, col: str, years: float, pairs_n: int) -> Json:
    """One secondary test on its daily series: mean, NW t, one-sided p."""
    v = day[col].to_numpy(dtype=float)
    v = v[np.isfinite(v)]
    t = nw_t(v)
    return {
        "days": len(v),
        "pairs": pairs_n,
        "mean_net_per_day_bp": float(v.mean()),
        "nw_t": t,
        "sharpe_annual": float(v.mean() / v.std(ddof=1) * math.sqrt(len(v) / years)),
        "p_one_sided": float(stats.norm.sf(t)),
    }


# ----------------------------------------------------------------------------------------------
# Accounting, checks and diagnostics
# ----------------------------------------------------------------------------------------------


def exclusion_table(
    tsy: Sequence[Op],
    *,
    first_stage: Mapping[str, str],
    op_cover: Mapping[str, list[str]],
    traded: set[tuple[dt.date, str]],
    skipped: Mapping[tuple[dt.date, str], str],
    untraded: Mapping[tuple[dt.date, str], str],
) -> tuple[Json, list[Json]]:
    """Every operation row is mapped or excluded with a reason; asserts the identity."""
    status: dict[str, str] = {}
    listed: list[Json] = []
    for o in tsy:
        if o.op_id in first_stage:
            status[o.op_id] = first_stage[o.op_id]
            continue
        cov = op_cover[o.op_id]
        if not cov:
            status[o.op_id] = "covers no future's shortest deliverable"
        elif any((o.date, f) in traded for f in cov):
            status[o.op_id] = "mapped"
            continue
        else:
            why = sorted({skipped.get((o.date, f)) or untraded[(o.date, f)] for f in cov})
            status[o.op_id] = "covered futures not traded: " + "; ".join(why)
        listed.append(
            {
                "operation_id": o.op_id,
                "date": str(o.date),
                "direction": o.direction,
                "covers": cov,
                "reason": status[o.op_id],
            }
        )
    counts = Counter(status.values())
    if sum(counts.values()) != len(tsy) or len(status) != len(tsy):
        msg = "operations != mapped + listed exclusions"
        raise AssertionError(msg)
    summary: Json = {
        "operation_rows": len(tsy),
        "mapped": counts.get("mapped", 0),
        "excluded": len(tsy) - counts.get("mapped", 0),
        "by_reason": dict(sorted(counts.items())),
    }
    return summary, listed


def future_skips(
    skipped: Mapping[tuple[dt.date, str], str],
    untraded: Mapping[tuple[dt.date, str], str],
    windows: Mapping[str, tuple[dt.date, dt.date]],
) -> Json:
    """Purchased-future days not traded, counted by window and reason."""
    out: dict[str, Counter[str]] = defaultdict(Counter)
    for (d, _), why in [*skipped.items(), *untraded.items()]:
        out[str(window_of(d, windows))][why] += 1
    return {k: dict(v) for k, v in out.items()}


def corrupt(b: Bars, lo_ns: int, hi_ns: int, cut_ns: int, rng: np.random.Generator) -> Bars:
    """Slice ``b`` to [lo, hi) and scramble every close of a bar starting at or after ``cut_ns``."""
    keep = (b.ts >= lo_ns) & (b.ts < hi_ns)
    ts, close, sess = b.ts[keep], b.close[keep].copy(), b.session[keep]
    late = ts >= cut_ns
    close[late] *= rng.uniform(0.5, 1.5, int(late.sum()))
    ny_hour = pd.DatetimeIndex(ts).tz_localize("UTC").tz_convert(NY)
    ny_day = ny_hour.tz_localize(None).normalize().to_numpy().astype("datetime64[D]")
    mark_ok = np.asarray(ny_hour.hour == 14) & (ny_day == sess)
    return make_bars(ts, close, sess, mark_ok)


def causality_prices(
    pairs: pd.DataFrame, mkt: Market, priced: Mapping[tuple[dt.date, str], Priced]
) -> Json:
    """Scramble every price at or after each pair's exit; entries, exits and positions must hold."""
    rng = np.random.default_rng(SEED)
    bad = 0
    for r in pair_refs(pairs):
        day, clock = r.date, r.clock
        ref = priced[(day, r.f)]
        cut = utc_ns(day, clock)
        lo = utc_ns(day - dt.timedelta(days=30), dt.time(0))
        hi = utc_ns(day + dt.timedelta(days=3), dt.time(0))
        alt = dict(mkt.bars)
        for k in {ref.f.key, ref.g.key}:
            alt[k] = corrupt(mkt.bars[k], lo, hi, cut, rng)
        px = price_pair(replace(mkt, bars=alt), day, r.f, r.g, clock)
        same = (
            not isinstance(px, str)
            and px.entry_session == ref.entry_session
            and all(
                getattr(getattr(px, s), a) == getattr(getattr(ref, s), a)
                for s in ("f", "g")
                for a in ("key", "entry", "exit", "at_0859")
            )
        )
        bad += not same
    if bad:
        msg = f"{bad} pairs changed when prices after their exit were scrambled"
        raise AssertionError(msg)
    return {
        "pairs_checked": len(pairs),
        "pairs_changed": 0,
        "test": "every close at or after each pair's exit (30-day slice) scrambled x U(0.5,1.5); "
        "entry session, entry, 08:59 and exit prices and contracts identical",
    }


def causality_amounts(
    tsy: Sequence[Op],
    windows: Mapping[str, tuple[dt.date, dt.date]],
    mkt: Market,
    specs: Sequence[PairSpec],
) -> Json:
    """Scramble every amount accepted (each on its side of USD 100 million); H1 pairs must hold."""
    rng = np.random.default_rng(SEED + 1)
    alt = [
        replace(
            o,
            accepted=o.accepted
            * (
                rng.uniform(1.0, 50.0) if o.accepted >= MIN_ACCEPTED_USD else rng.uniform(0.0, 0.99)
            ),
        )
        for o in tsy
    ]
    by_day, _ = eligible_ops(alt, windows)
    alt_specs, _, _ = all_specs(by_day, mkt)
    key = [(s.date, s.f, s.g, s.direction, s.exit_clock) for s in specs]
    alt_key = [(s.date, s.f, s.g, s.direction, s.exit_clock) for s in alt_specs]
    if key != alt_key:
        msg = "H1 positions changed when amounts accepted were scrambled"
        raise AssertionError(msg)
    return {
        "pairs_checked": len(specs),
        "pairs_changed": 0,
        "test": "every amount accepted scrambled (x U(1,50) at or above USD 100 million, "
        "x U(0,0.99) below); H1 pair list (date, F, G, direction, exit) identical. "
        "The USD 100 million filter itself reads the amount (see REPORT.md)",
    }


def sup1_diagnostic(pairs: pd.DataFrame) -> Json:
    """Correlation by month of the H1 net position (sum of directions) with SUP-1's position."""
    if not SUP1_RESULTS.is_file():
        return {"status": "SUP-1 results not found"}
    sup = json.loads(SUP1_RESULTS.read_text())["h1_months"]
    held = {}
    for m in sup:
        dec = pd.Timestamp(m["decision"])
        held[(dec + pd.offsets.MonthBegin(1)).strftime("%Y-%m")] = float(m["held_w"])
    pos = (
        pairs.assign(month=[d.strftime("%Y-%m") for d in pairs["date"]])
        .groupby("month")["direction"]
        .sum()
    )
    months = pd.period_range("2010-08", "2022-12", freq="M").strftime("%Y-%m")
    tab = pd.DataFrame(
        {
            "ops": [float(pos.get(m, 0.0)) for m in months],
            "sup1": [held.get(m, math.nan) for m in months],
        },
        index=months,
    ).dropna()
    active = tab[tab["ops"] != 0]
    return {
        "source": "SUP-1 Claude study results.json, h1_months: held_w for the month "
        "after each decision",
        "months": len(tab),
        "pearson_all_months": float(tab["ops"].corr(tab["sup1"])),
        "spearman_all_months": float(tab["ops"].corr(tab["sup1"], method="spearman")),
        "months_with_operations": len(active),
        "pearson_operation_months": float(active["ops"].corr(active["sup1"])),
    }


def window_years(windows: Mapping[str, tuple[dt.date, dt.date]], name: str) -> float:
    """Length of a window in years."""
    a, b = windows[name]
    return ((b - a).days + 1) / 365.25


def trial(
    cand: str, sample: str, metric: str, value: float, n: int, *, code: str, note: str = ""
) -> Json:
    """One ``trials.jsonl`` record."""
    ok = math.isfinite(value)
    return {
        "candidate_id": f"OPS-1/{cand}",
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": value if ok else None,
        "unit": "t" if metric == "nw_t" else "bp",
        "n_obs": n,
        "cost_id": "desk-v1",
        "code": code,
        "status": "ok" if ok else "failed",
        "note": note,
    }


# ----------------------------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------------------------


def secondary_family(
    pairs: pd.DataFrame, mbs: pd.DataFrame, w: FloatArray, years: float
) -> dict[str, Json]:
    """The six development tests on their daily net series; one-sided p and Holm."""
    dev = pairs["window"] == "development"
    p = pairs[dev]
    wd = w[dev.to_numpy()]
    s4 = p.assign(s4_net_bp=wd * p["gross_bp"] - np.abs(wd) * p["cost4_bp"])
    s4 = s4[np.isfinite(wd)]
    sets = {
        "S1/outright": (daily(p, ["s1_net_bp"]), "s1_net_bp", len(p)),
        "S2/entry0845": (daily(p, ["s2_net_bp"]), "s2_net_bp", int(p["s2_net_bp"].notna().sum())),
        "S3/post-op": (daily(p, ["s3_net_bp"]), "s3_net_bp", int(p["s3_net_bp"].notna().sum())),
        "S4/size": (daily(s4, ["s4_net_bp"]), "s4_net_bp", len(s4)),
        "S5/mbs": (mbs, "net_bp", len(mbs)),
        "S6/purchases-only": (
            daily(p[p["direction"] > 0], ["net_bp"]),
            "net_bp",
            int((p["direction"] > 0).sum()),
        ),
    }
    out = {k: sec_report(d, c, years, n) for k, (d, c, n) in sets.items()}
    out["S4/size"]["mean_abs_w"] = float(np.nanmean(np.abs(wd)))
    out["S4/size"]["pairs_without_reference"] = int((~np.isfinite(wd)).sum())
    out["S1/outright"]["mean_net_per_pair_bp"] = float(p["s1_net_bp"].mean())
    adj = holm([float(v["p_one_sided"]) for v in out.values()])
    for v, a in zip(out.values(), adj, strict=True):
        v["p_holm"] = a
    return out


def kill(dev: Json, val: Json, b_diff_dev: Json) -> Json:
    """Kill criteria 1-3 (section 7), judged at desk-v1 and USD 3k DV01 per order."""
    dpp = dev["per_pair"]["net_bp"]["mean_bp"]
    dt_ = dev["per_day_net"]["nw_t"]
    vpp = val["per_pair"]["net_bp"]["mean_bp"]
    k1 = dpp > 0 and dt_ >= 1.5
    k2 = vpp > 0
    k3 = bool(b_diff_dev["mean_per_pair_bp"] > 0)
    verdict = "rejected" if not (k1 and k2) else ("candidate for L2" if k3 else "watch")
    return {
        "1_development": {"mean_net_per_pair_bp": dpp, "nw_t_daily": dt_, "pass": k1},
        "2_validation": {"mean_net_per_pair_bp": vpp, "pass": k2},
        "3_benchmark_b": {
            "h1_minus_b_dev_per_pair_bp": b_diff_dev["mean_per_pair_bp"],
            "applies": k1 and k2,
            "h1_exceeds_b": k3,
        },
        "4_l1_to_l2": "not run (holdout reserved; only if 1-2 pass)",
        "verdict": verdict,
    }


def bench_report(pairs: pd.DataFrame) -> Json:
    """Benchmark (b) and H1 minus (b) per window (gross; costs are identical and cancel)."""
    out: Json = {}
    for w, p in pairs.groupby("window"):
        q = p[np.isfinite(p["b_gross_bp"])].assign(
            diff_bp=lambda x: x["gross_bp"] - x["b_gross_bp"]
        )
        dd = daily(q, ["diff_bp", "b_gross_bp", "gross_bp"])
        out[str(w)] = {
            "pairs_with_match": len(q),
            "pairs_without_match": len(p) - len(q),
            "mean_matched_days_per_pair": float(q["b_found"].mean()),
            "b_mean_gross_per_pair_bp": float(q["b_gross_bp"].mean()),
            "b_nw_t_day": nw_t(dd["b_gross_bp"].to_numpy()),
            "h1_mean_gross_per_pair_bp_same_pairs": float(q["gross_bp"].mean()),
            "mean_per_pair_bp": float(q["diff_bp"].mean()),
            "mean_per_day_bp": float(dd["diff_bp"].mean()),
            "nw_t_day": nw_t(dd["diff_bp"].to_numpy()),
            "days": len(dd),
        }
    return out


def main() -> None:
    """Run the study and write ``results.json`` and ``trials.jsonl``."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    win = {
        k: (dt.date.fromisoformat(v[0]), dt.date.fromisoformat(v[1]))
        for k, v in ops1.manifest()["windows"].items()
        if isinstance(v, list)
    }
    cost = desk_cost.load(ops1.study_dir() / "desk_cost.toml")
    mkt = load_market()
    tsy, _ = parse_tsy_ops()
    by_day, first_stage = eligible_ops(tsy, win)
    specs, skipped, op_cover = all_specs(by_day, mkt)
    pairs, untraded, priced = price_all(specs, mkt, win, cost)
    traded = set(zip(pairs["date"], pairs["f"], strict=True))
    summary, listed = exclusion_table(
        tsy,
        first_stage=first_stage,
        op_cover=op_cover,
        traded=traded,
        skipped=skipped,
        untraded=untraded,
    )
    any_coupon = frozenset(o.date for o in tsy if o.direction)
    b_mean, b_found = benchmark_b(pairs, mkt, any_coupon)
    pairs = pairs.assign(b_gross_bp=b_mean, b_found=b_found)
    wide = benchmark_wide(pairs, mkt, any_coupon)
    w = size_weights(pairs, by_day, op_cover)
    mbs, mbs_why = mbs_pairs(parse_mbs_ops(), mkt, win, cost)
    yrs = {k: window_years(win, k) for k in ("development", "validation")}

    h1 = {k: window_report(pairs[pairs["window"] == k], yrs[k]) for k in yrs}
    val = pairs[pairs["window"] == "validation"]
    no_march = val[~val["date"].between(*MARCH_2020)]
    bench = bench_report(pairs)
    sec = secondary_family(pairs, mbs, w, yrs["development"])
    dev_day = daily(pairs[pairs["window"] == "development"], ["net_bp"])["net_bp"].to_numpy()
    trial_sr = [h1["development"]["per_day_net"]["sharpe_annual"]] + [
        v["sharpe_annual"] for v in sec.values()
    ]
    per_year_dev = h1["development"]["operation_days_per_year"]
    dsr = deflated_sharpe(dev_day, [float(s) / math.sqrt(float(per_year_dev)) for s in trial_sr])
    checks = {
        "prices_after_exit": causality_prices(pairs, mkt, priced),
        "amounts_accepted": causality_amounts(tsy, win, mkt, specs),
    }
    cols = [
        "date",
        "window",
        "f",
        "g",
        "direction",
        "exit_clock",
        "entry_session",
        "gross_bp",
        "stress_net_bp",
        "overnight_bp",
        "intraday_bp",
        "b_gross_bp",
    ]
    table = (
        pairs[cols]
        .assign(
            date=pairs["date"].astype(str),
            entry_session=pairs["entry_session"].astype(str),
            size_w=w,
        )
        .round(4)
    )
    results: Json = {
        "study": "OPS-1",
        "researcher": "claude",
        "round": 1,
        "run_id": RUN_ID,
        "code_sha256": code,
        "cost_id": "desk-v1",
        "stress_id": "tick-v1",
        "decision_size": "USD 3k DV01 per order; one unit = USD 3k DV01 per leg",
        "units": "yield bp per unit; per day = sum over the day's pairs; USD = bp x 3000",
        "windows": {k: [str(a), str(b)] for k, (a, b) in win.items()},
        "h1": h1,
        "benchmark_a_zero": "see h1 (t against zero)",
        "benchmark_b_matched_days": bench,
        "diagnostics": {
            "validation_without_2020_03_12_to_04_30": window_report(
                no_march, yrs["validation"] - 50 / 365.25
            ),
            "sup1_monthly_position_correlation": sup1_diagnostic(pairs),
            "test_size_operations_2016_2017": {
                "pairs": int(
                    pairs["date"].between(dt.date(2016, 1, 1), dt.date(2017, 12, 31)).sum()
                ),
                "mean_net_per_pair_bp": float(
                    pairs.loc[
                        pairs["date"].between(dt.date(2016, 1, 1), dt.date(2017, 12, 31)), "net_bp"
                    ].mean()
                ),
            },
        },
        "benchmark_wide_non_operation_sessions": {
            "note": "diagnostic, not pre-registered: the same pairs (and F alone, signed) on every "
            "session within 30 days of each operation day with no coupon operation; overlapping",
            **{
                str(k): {
                    "obs": len(g),
                    "pair_mean_gross_bp": float(g["pair_gross_bp"].mean()),
                    "outright_mean_gross_bp": float(g["outright_gross_bp"].mean()),
                    "h1_mean_gross_per_pair_bp": float(
                        pairs.loc[pairs["window"] == k, "gross_bp"].mean()
                    ),
                    "s1_mean_gross_per_pair_bp": float(
                        pairs.loc[pairs["window"] == k, "s1_gross_bp"].mean()
                    ),
                }
                for k, g in wide.groupby("window")
            },
        },
        "secondary_development": sec,
        "secondary_mbs_untraded": dict(mbs_why),
        "deflated_sharpe_h1_development": dsr,
        "kill_criteria": kill(h1["development"], h1["validation"], bench["development"]),
        "n_variants_evaluated": 1 + len(SECONDARY),
        "n_variants_note": "H1 and six secondary rules (benchmark b, diagnostics: not variants)",
        "exclusions": {
            "operations": summary,
            "operations_not_mapped": listed,
            "purchased_future_days_not_traded": future_skips(skipped, untraded, win),
        },
        "causality_check": checks,
        "pairs_table": json.loads(table.to_json(orient="records")),
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=str) + "\n")

    recs = []
    for k in ("development", "validation"):
        r = h1[k]
        recs += [
            trial(
                "H1/base",
                k,
                "net_bp_per_pair",
                r["per_pair"]["net_bp"]["mean_bp"],
                r["pairs"],
                code=code,
            ),
            trial(
                "H1/base",
                k,
                "net_bp_per_day",
                r["per_day_net"]["mean_bp"],
                r["operation_days"],
                code=code,
            ),
            trial("H1/base", k, "nw_t", r["per_day_net"]["nw_t"], r["operation_days"], code=code),
        ]
        b = bench[k]
        note = "H1 minus benchmark (b), gross (costs cancel)"
        recs += [
            trial(
                "B/matched-days",
                k,
                "net_bp_per_pair",
                b["mean_per_pair_bp"],
                b["pairs_with_match"],
                code=code,
                note=note,
            ),
            trial(
                "B/matched-days",
                k,
                "net_bp_per_day",
                b["mean_per_day_bp"],
                b["days"],
                code=code,
                note=note,
            ),
            trial("B/matched-days", k, "nw_t", b["nw_t_day"], b["days"], code=code, note=note),
        ]
    for k, v in sec.items():
        recs += [
            trial(
                k, "development", "net_bp_per_day", v["mean_net_per_day_bp"], v["days"], code=code
            ),
            trial(
                k,
                "development",
                "nw_t",
                v["nw_t"],
                v["days"],
                code=code,
                note=f"Holm p {v['p_holm']:.3f}",
            ),
        ]
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))

    for k in ("development", "validation"):
        r = h1[k]
        print(
            k,
            r["operation_days"],
            "days",
            r["pairs"],
            "pairs",
            "net/pair",
            round(r["per_pair"]["net_bp"]["mean_bp"], 3),
            "gross/pair",
            round(r["per_pair"]["gross_bp"]["mean_bp"], 3),
            "t_day",
            round(r["per_day_net"]["nw_t"], 2),
            "b diff/pair",
            round(bench[k]["mean_per_pair_bp"], 3),
            "t",
            round(bench[k]["nw_t_day"], 2),
        )
    print(json.dumps(results["kill_criteria"], default=str))
    print(
        json.dumps(
            {
                k: (round(v["mean_net_per_day_bp"], 3), round(v["nw_t"], 2), round(v["p_holm"], 3))
                for k, v in sec.items()
            }
        )
    )
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
