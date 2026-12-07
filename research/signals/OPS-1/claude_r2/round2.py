#!/usr/bin/env python3
"""OPS-1 round 2 (Claude): the eight declared variants R1-R8, scored on development.

Usage (from the worktree root)::

    USTALPHA_DATA_DIR=<extract> uv run --locked python research/signals/OPS-1/claude_r2/round2.py

Implements README Amendment 4 and ``review_l2.md`` ("Round 2 under Amendment 3: what to
declare"). The variants are chosen on development (2010-08-01..2018-12-31) only; validation
(2019-01-01..2022-12-31) is read for the veto (mean ``desk-v1`` net per pair <= 0 -> out). H1 is
rebuilt with the round-1 code (``../claude/study.py``, imported unchanged) and reconciled.

Variants (one unit = USD 3k DV01 per leg; ``desk-v1`` four orders a pair, eight with a reversal):

- R1 long end: H1 pairs whose purchased future is UB.
- R2 R1 with each leg's duration from a semi-annual par bond at the leg's sector maturity
  ``S_F(d)`` (term from the entry session), par yield from the last GSW row before the entry
  session, instead of the fixed 18.5 / 13.5.
- R3 R1, then at the operation close reverse to short the pair until day d's 15:00 mark.
- R4 H1 sized by inverse trailing volatility of the pair's 15:00-to-15:00 return (60 sessions
  ending at the entry mark, at least 40 returns, else one unit), divided by the expanding median
  of earlier and same-day pairs' inverse volatility, clipped to [0.25, 2]; costs scale with w.
- R5 R4 plus R3's reversal on every pair.
- R6 H1 without pairs that have a ZT leg.
- R7 H1 with the entry conventions repaired: the session before is the previous exchange session
  (the extract's weekday sessions plus the vendor gap 2014-10-03); if either contract has no C1
  mark on it there is no entry; both the sector map and the traded contracts are the fronts of
  that session, held to the exit.
- R8 clean hedge: a hedge whose deliverable basket has >= 25% of its span inside the day's
  operation ranges is replaced by the nearest future with < 10% inside (pairs with none keep
  H1's hedge). Baskets are those of the front contracts on the H1 entry session.

Writes ``results.json`` (aggregates only) and ``trials.jsonl`` next to this file. No price, yield
level or desk-cost parameter is written or printed.
"""

import bisect
import datetime as dt
import hashlib
import importlib.util
import itertools
import json
import math
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.eval import desk_cost
from ustalpha.studies import ops1

type FloatArray = npt.NDArray[np.float64]
type Json = dict[str, Any]
type Row = dict[str, Any]

HERE: Final = Path(__file__).resolve().parent
R1_STUDY: Final = HERE.parent / "claude" / "study.py"
R1_RESULTS: Final = HERE.parent / "claude" / "results.json"


def _load_round1() -> ModuleType:
    """Import the round-1 study unchanged (H1 conventions, pricing, statistics)."""
    spec = importlib.util.spec_from_file_location("ops1_claude_r1_study", R1_STUDY)
    if spec is None or spec.loader is None:
        msg = f"cannot import {R1_STUDY}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


B: Final = _load_round1()

RUN_ID: Final = "claude-r2-20261206"
ROOTS: Final = B.ROOTS
DURATION: Final[Mapping[str, float]] = B.DURATION
MIN_TERM_MONTHS: Final[Mapping[str, int]] = B.MIN_TERM_MONTHS
# Deliverable basket ends in months of remaining term (red team, grok_redteam/checks.py; ZN's
# upper end is 10 years throughout this sample; UB's 30 years is the usual original-term cap).
BASKET_END_MONTHS: Final = {"ZT": 24, "ZF": 63, "ZN": 120, "TN": 120, "ZB": 300, "UB": 360}
OVERLAP_DIRTY: Final = 0.25
OVERLAP_CLEAN: Final = 0.10
VOL_LOOKBACK: Final = 60
VOL_MIN_OBS: Final = 40
W_CLIP: Final = (0.25, 2.0)
# A CME session with no bars in the extract (Antigravity's L2 data finding 4): an exchange
# session, so R7 treats it as "the session before" and does not enter across it.
VENDOR_GAP_SESSIONS: Final = frozenset({dt.date(2014, 10, 3)})
# Scheduled early closes (CME holiday schedules; 11:59 is the 2012-10-29 storm close): a session
# whose last bar starts at one of these New York clocks has no 15:00 mark by schedule and is
# skipped as in C1. Any other session without a mark is a vendor gap or a degraded session.
EARLY_CLOSE_LAST_BARS: Final = frozenset(
    {dt.time(11, 14), dt.time(11, 59), dt.time(12, 59), dt.time(13, 14)}
)
CLOSE_1500: Final = dt.time(15, 0)
USD_PER_BP: Final = B.USD_PER_BP
MIN_GROUP_FOR_TICK: Final = 5  # tick-v1 per pair is not written for groups this small (privacy)
VARIANTS: Final = {
    "R1": "long end: H1 restricted to purchased F = UB",
    "R2": "long end, duration hedge: R1 with par-bond durations at S_F(d) from GSW before entry",
    "R3": "long end with the give-back: R1, then short the pair from the close to day d's 15:00",
    "R4": "risk-weighted H1: inverse trailing 60-session pair volatility, median one, [0.25, 2]",
    "R5": "risk-weighted with the give-back: R4 plus R3's reversal on every pair",
    "R6": "low tick cost: H1 without pairs that have a ZT leg",
    "R7": "H1, entry conventions repaired: fronts of the previous exchange session, no gap entry",
    "R8": "clean hedge: hedge basket >= 25% inside the ranges -> nearest future < 10% inside",
}


# ----------------------------------------------------------------------------------------------
# Small pure helpers (tested in test_round2.py)
# ----------------------------------------------------------------------------------------------


def leg_bp(p0: float, p1: float, duration: float) -> float:
    """Yield-bp P&L of one unit long from ``p0`` to ``p1`` (price bps over ``duration``)."""
    return 1e4 * (p1 - p0) / p0 / duration


def tick_leg_bp(p: float, tick: float, root: str, duration: float) -> float:
    """``tick-v1`` round trip of one leg (one tick + USD 2.50 per contract), yield bp per unit."""
    return (1e4 * tick / p + 1e4 * B.FEE_USD / (p / 100 * B.FACE[root])) / duration


def mod_duration(par_yield: float, years: float) -> float:
    """Modified duration (years) of a semi-annual par bond: (1/y) (1 - (1 + y/2)^(-2T)).

    ``par_yield`` in decimals. NaN for a non-positive yield or term.
    """
    if not (math.isfinite(par_yield) and par_yield > 0 and years > 0):
        return math.nan
    return (1.0 - (1.0 + par_yield / 2) ** (-2 * years)) / par_yield


def par_yield_at(row: Mapping[str, float], years: float) -> float:
    """GSW par yield (decimal) at ``years``, linear between the integer-year columns 1..30."""
    t = min(max(years, 1.0), 30.0)
    lo, hi = math.floor(t), math.ceil(t)
    y_lo, y_hi = float(row[f"SVENPY{lo:02d}"]), float(row[f"SVENPY{hi:02d}"])
    if lo == hi:
        return y_lo / 100
    return (y_lo + (t - lo) * (y_hi - y_lo)) / 100


def basket_share(
    basket: tuple[dt.date, dt.date], ranges: Iterable[tuple[dt.date, dt.date]]
) -> float:
    """Share of the inclusive basket span (days) inside the union of the inclusive ranges."""
    a, b = basket[0].toordinal(), basket[1].toordinal()
    if b <= a:
        return math.nan
    parts = sorted(
        (max(lo.toordinal(), a), min(hi.toordinal(), b))
        for lo, hi in ranges
        if max(lo.toordinal(), a) <= min(hi.toordinal(), b)
    )
    covered, cur = 0, None
    for lo, hi in parts:
        if cur is not None and lo <= cur[1] + 1:
            cur = (cur[0], max(cur[1], hi))
            continue
        if cur is not None:
            covered += cur[1] - cur[0] + 1
        cur = (lo, hi)
    if cur is not None:
        covered += cur[1] - cur[0] + 1
    return covered / (b - a + 1)


def clean_hedge(f: str, g: str, shares: Mapping[str, float]) -> str:
    """R8's hedge: ``g`` unless its basket share >= 25%; then the nearest future (by minimum
    term, ties the shorter) other than ``f`` with share < 10%; ``g`` when there is none.
    """  # noqa: D205
    if not shares.get(g, math.nan) >= OVERLAP_DIRTY:
        return g
    clean = [r for r, s in shares.items() if r != f and math.isfinite(s) and s < OVERLAP_CLEAN]
    out: str | None = B.hedge_for(f, clean)
    return g if out is None else out


def early_closes(sessions: pd.DataFrame) -> frozenset[dt.date]:
    """Sessions that end before 15:00 New York on a holiday schedule (``EARLY_CLOSE_LAST_BARS``)."""
    last = pd.to_datetime(sessions["last_bar_ny"])
    keep = [t.time() in EARLY_CLOSE_LAST_BARS and t.hour < 14 for t in last]
    return frozenset(pd.Timestamp(d).date() for d in sessions.loc[keep, "session_date"])


def exchange_calendar(sessions: Iterable[dt.date], early: Iterable[dt.date] = ()) -> list[dt.date]:
    """R7's calendar of regular sessions: the extract's weekday sessions without the scheduled
    early closes, plus the known vendor-gap sessions, sorted.
    """  # noqa: D205
    regular = {d for d in sessions if d.weekday() < 5} - set(early)
    return sorted(regular | VENDOR_GAP_SESSIONS)


def prev_session(cal: Sequence[dt.date], day: dt.date) -> dt.date | None:
    """The last calendar session strictly before ``day``."""
    i = bisect.bisect_left(cal, day)
    return cal[i - 1] if i > 0 else None


def expanding_weights(dates: Sequence[dt.date], w_raw: FloatArray) -> FloatArray:
    """R4 sizes: w_raw over the median of finite w_raw on dates <= own date, clipped; NaN -> 1."""
    order = np.argsort(np.asarray(dates, dtype="datetime64[D]"), kind="stable")
    out = np.ones(len(w_raw))
    pool: list[float] = []
    i = 0
    while i < len(order):
        j = i
        while j < len(order) and dates[order[j]] == dates[order[i]]:
            j += 1
        same = [int(k) for k in order[i:j]]
        pool += [float(w_raw[k]) for k in same if math.isfinite(w_raw[k])]
        med = float(np.median(pool)) if pool else math.nan
        for k in same:
            if math.isfinite(w_raw[k]) and math.isfinite(med):
                out[k] = float(np.clip(w_raw[k] / med, *W_CLIP))
        i = j
    return out


def pair_vol(
    rf: Mapping[dt.date, float],
    rg: Mapping[dt.date, float],
    cal: Sequence[dt.date],
    entry: dt.date,
) -> float:
    """SD of the pair's 15:00-to-15:00 return over the ``VOL_LOOKBACK`` sessions ending at the
    entry session (returns ending after the entry mark are never read); NaN under ``VOL_MIN_OBS``.
    """  # noqa: D205
    i = bisect.bisect_right(cal, entry)
    window = cal[max(0, i - VOL_LOOKBACK) : i]
    v = np.array([rf.get(s, math.nan) - rg.get(s, math.nan) for s in window])
    v = v[np.isfinite(v)]
    return float(v.std(ddof=1)) if len(v) >= VOL_MIN_OBS else math.nan


def score_pair(
    px: Any,
    *,
    f: str,
    g: str,
    direction: int,
    dur_f: float,
    dur_g: float,
    cost4: float,
    exit_clock: dt.time,
    reverse: bool = False,
    w: float = 1.0,
) -> Row:
    """Gross, costs and slices of one pair (yield bp per unit of ``w``).

    ``px`` is a round-1 ``Priced``. Hold = entry mark to the exit bar. With ``reverse`` (R3, R5)
    the pair is reversed at the exit until day d's 15:00 mark when the window closes before 15:00
    and both marks exist (eight orders); otherwise four. Overnight = entry to the 08:59 bar close;
    intraday = the rest of the hold (and the reversal).
    """
    a, b = px.f, px.g
    hold = direction * (leg_bp(a.entry, a.exit, dur_f) - leg_bp(b.entry, b.exit, dur_g))
    on = direction * (leg_bp(a.entry, a.at_0859, dur_f) - leg_bp(b.entry, b.at_0859, dur_g))
    tick = tick_leg_bp(a.entry, a.tick, f, dur_f) + tick_leg_bp(b.entry, b.tick, g, dur_g)
    gross, desk, rev_done = hold, cost4, False
    if reverse and exit_clock < CLOSE_1500 and math.isfinite(a.mark_d + b.mark_d):
        rev = -direction * (leg_bp(a.exit, a.mark_d, dur_f) - leg_bp(b.exit, b.mark_d, dur_g))
        gross += rev
        desk += cost4
        tick += tick_leg_bp(a.exit, a.tick, f, dur_f) + tick_leg_bp(b.exit, b.tick, g, dur_g)
        rev_done = True
    return {
        "w": w,
        "gross_bp": w * gross,
        "desk_cost_bp": w * desk,
        "tick_cost_bp": w * tick,
        "overnight_bp": w * on,
        "intraday_bp": w * (gross - on),
        "reversed": rev_done,
    }


# ----------------------------------------------------------------------------------------------
# Market-dependent pieces
# ----------------------------------------------------------------------------------------------


def baskets(mkt: Any, session: dt.date) -> dict[str, tuple[dt.date, dt.date]]:
    """Deliverable basket span of each root's front contract on ``session`` (known at its 15:00)."""
    out = {}
    for root in ROOTS:
        key = mkt.front.get((root, session))
        if key is None:
            continue
        first = mkt.contracts[key].delivery_first_day
        out[root] = (
            B.add_months(first, MIN_TERM_MONTHS[root]),
            B.add_months(first, BASKET_END_MONTHS[root]),
        )
    return out


def day_shares(mkt: Any, session: dt.date, ops_d: Sequence[Any]) -> dict[str, float]:
    """Each root's basket share inside the day's operation ranges, baskets as of ``session``."""
    ranges = [(o.start, o.end) for o in ops_d]
    return {r: basket_share(bk, ranges) for r, bk in baskets(mkt, session).items()}


def r7_market(mkt: Any, cal: Sequence[dt.date], days: Iterable[dt.date]) -> Any:
    """The market with each operation day's front replaced by the front of the session before."""
    front: dict[tuple[str, dt.date], str] = {}
    for d in days:
        s = prev_session(cal, d)
        for root in ROOTS:
            key = mkt.front.get((root, s)) if s is not None else None
            if key is not None:
                front[(root, d)] = key
    return replace(mkt, front=front)


def price_r7(
    mkt7: Any, cal: Sequence[dt.date], day: dt.date, *, f: str, g: str, clock: dt.time
) -> Any:
    """R7 pricing: contracts = fronts of the previous exchange session, entry = its C1 mark."""
    s = prev_session(cal, day)
    kf, kg = mkt7.front.get((f, day)), mkt7.front.get((g, day))
    if s is None or kf is None or kg is None:
        return "no front contract on the session before"
    legs = []
    for key in (kf, kg):
        bars = mkt7.bars[key]
        legs.append(
            B.LegPx(
                key=key,
                entry=B.mark_on(bars, s),
                at_0844=B.bar_close_before(bars, day, dt.time(8, 45)),
                at_0859=B.bar_close_before(bars, day, dt.time(9, 0)),
                exit=B.bar_close_before(bars, day, clock),
                mark_d=B.mark_on(bars, day),
                tick=mkt7.contracts[key].tick,
            )
        )
    if not all(math.isfinite(x.entry) for x in legs):
        return "no C1 mark on the previous exchange session (vendor gap or degraded)"
    if not all(math.isfinite(x.exit) for x in legs):
        return "no exit bar"
    return B.Priced(entry_session=s, f=legs[0], g=legs[1])


def root_daily_returns(mkt: Any, cal: Sequence[dt.date]) -> dict[str, dict[dt.date, float]]:
    """Each root's 15:00-to-15:00 yield-bp return ending on each session, front of that session,
    never across a roll or an unmarked session (NaN then).
    """  # noqa: D205
    out: dict[str, dict[dt.date, float]] = {r: {} for r in ROOTS}
    for prev, s in itertools.pairwise(cal):
        for root in ROOTS:
            key = mkt.front.get((root, s))
            if key is None:
                continue
            p0, p1 = B.mark_on(mkt.bars[key], prev), B.mark_on(mkt.bars[key], s)
            out[root][s] = leg_bp(p0, p1, DURATION[root]) if math.isfinite(p0 + p1) else math.nan
    return out


def gsw_rows() -> tuple[list[dt.date], list[dict[str, float]]]:
    """GSW par-yield rows by observation date (sorted), rows with all 30 par yields only.

    Holiday rows in the file carry no yields; the curve used for an entry is then the last
    complete row before it (still known at entry).
    """
    cols = [f"SVENPY{i:02d}" for i in range(1, 31)]
    g = ops1.gsw()
    g = g[g[cols].notna().all(axis=1)]
    days = [pd.Timestamp(x).date() for x in g["date"]]
    rows = g[cols].to_dict("records")
    order = sorted(range(len(days)), key=days.__getitem__)
    return [days[i] for i in order], [rows[i] for i in order]


def par_duration(
    gdays: Sequence[dt.date], grows: Sequence[Mapping[str, float]], entry: dt.date, sector: dt.date
) -> float:
    """Par-bond modified duration at ``sector`` (term from ``entry``), curve before ``entry``."""
    i = bisect.bisect_left(gdays, entry) - 1
    if i < 0:
        return math.nan
    years = (sector - entry).days / 365.25
    return mod_duration(par_yield_at(grows[i], years), years)


# ----------------------------------------------------------------------------------------------
# Statistics
# ----------------------------------------------------------------------------------------------


def daily_on(frame: pd.DataFrame, col: str, days: Sequence[dt.date]) -> FloatArray:
    """Sum of ``col`` per date on every eligible day (flat days zero)."""
    s = frame.groupby("date")[col].sum() if len(frame) else pd.Series(dtype=float)
    return np.array([float(s.get(d, 0.0)) for d in days])


def nw(v: FloatArray) -> float:
    """Round-1 Newey-West t (pre-registered lag)."""
    return float(B.nw_t(v))


def window_stats(frame: pd.DataFrame, days: Sequence[dt.date], years: float) -> Json:
    """Decision statistics of one window: pairs, gross, desk and tick net, daily NW t."""
    net = frame["gross_bp"] - frame["desk_cost_bp"]
    tnet = frame["gross_bp"] - frame["tick_cost_bp"]
    f = frame.assign(net=net, tnet=tnet)
    dnet, dtick = daily_on(f, "net", days), daily_on(f, "tnet", days)
    sd = float(dnet.std(ddof=1))
    per_year = len(days) / years
    return {
        "pairs": len(f),
        "operation_days_with_pair": int(f["date"].nunique()) if len(f) else 0,
        "eligible_days": len(days),
        "mean_w": float(f["w"].mean()) if len(f) else math.nan,
        "gross_bp_per_pair": float(f["gross_bp"].mean()) if len(f) else math.nan,
        "net_bp_per_pair_desk": float(net.mean()) if len(f) else math.nan,
        "net_bp_per_pair_tick": float(tnet.mean()) if len(f) else math.nan,
        "net_bp_per_day_desk": float(dnet.mean()),
        "nw_t_daily_desk": nw(dnet),
        "nw_t_daily_tick": nw(dtick),
        "nw_lag": int(B.nw_lag(len(days))),
        "sharpe_annual_desk": float(dnet.mean() / sd * math.sqrt(per_year)) if sd > 0 else math.nan,
        "usd_per_day_desk": float(dnet.mean()) * USD_PER_BP,
        "hit_rate_pair_desk": float((net > 0).mean()) if len(f) else math.nan,
        "share_sales": float((f["direction"] < 0).mean()) if len(f) else math.nan,
    }


def by_future(frame: pd.DataFrame, days: Sequence[dt.date]) -> Json:
    """Split by purchased future: pairs, gross, desk and tick net per pair, daily t of desk net."""
    out: Json = {}
    for fut, p in frame.groupby("f"):
        net = p["gross_bp"] - p["desk_cost_bp"]
        rec: Json = {
            "pairs": len(p),
            "hedges": dict(Counter(p["g"])),
            "gross_bp_per_pair": float(p["gross_bp"].mean()),
            "net_bp_per_pair_desk": float(net.mean()),
            "nw_t_daily_desk": nw(daily_on(p.assign(net=net), "net", days)),
        }
        if len(p) >= MIN_GROUP_FOR_TICK:
            rec["net_bp_per_pair_tick"] = float((p["gross_bp"] - p["tick_cost_bp"]).mean())
        out[str(fut)] = rec
    return out


def diagnostics(frame: pd.DataFrame, days: Sequence[dt.date]) -> Json:
    """Amendment 4 diagnostics: five best days out, leave-one-year-out, overnight and intraday."""
    f = frame.assign(net=frame["gross_bp"] - frame["desk_cost_bp"])
    dnet = daily_on(f, "net", days)
    top5 = set(np.argsort(dnet)[-5:].tolist())
    keep = np.array([i not in top5 for i in range(len(days))])
    best_days = {days[i] for i in top5}
    years = sorted({d.year for d in days})
    loyo = {y: nw(dnet[np.array([d.year != y for d in days])]) for y in years}
    fin = {y: t for y, t in loyo.items() if math.isfinite(t)}
    sl = f[np.isfinite(f["overnight_bp"])]
    intra_net = sl["intraday_bp"] - sl["desk_cost_bp"]
    return {
        "without_best5_days": {
            "nw_t_daily_desk": nw(dnet[keep]),
            "net_bp_per_day_desk": float(dnet[keep].mean()),
            "net_bp_per_pair_desk": float(f.loc[~f["date"].isin(best_days), "net"].mean()),
            "share_of_net_on_best5": float(dnet[~keep].sum() / dnet.sum())
            if dnet.sum() != 0
            else math.nan,
        },
        "leave_one_year_out": {
            "nw_t_min": min(fin.values()),
            "year_at_min": min(fin, key=fin.__getitem__),
            "nw_t_max": max(fin.values()),
            "year_at_max": max(fin, key=fin.__getitem__),
            "nw_t_by_dropped_year": {str(y): t for y, t in loyo.items()},
        },
        "slices": {
            "pairs_with_0859_mark": len(sl),
            "overnight_gross_bp_per_pair": float(sl["overnight_bp"].mean()),
            "intraday_gross_bp_per_pair": float(sl["intraday_bp"].mean()),
            "intraday_net_bp_per_pair_full_cost": float(intra_net.mean()),
            "nw_t_daily_overnight_gross": nw(daily_on(sl, "overnight_bp", days)),
            "nw_t_daily_intraday_gross": nw(daily_on(sl, "intraday_bp", days)),
            "nw_t_daily_intraday_net_full_cost": nw(daily_on(sl.assign(x=intra_net), "x", days)),
        },
    }


# ----------------------------------------------------------------------------------------------
# Variant construction
# ----------------------------------------------------------------------------------------------


def frame_of(rows: Sequence[Row]) -> pd.DataFrame:
    """Rows to a frame with the window and year attached."""
    return pd.DataFrame(list(rows)).assign(year=lambda x: [d.year for d in x["date"]])


def base_row(spec_key: Row, px: Any, scored: Row) -> Row:
    """One pair row: identity fields plus the scored numbers."""
    return {**spec_key, "entry_session": px.entry_session, **scored}


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Everything the variants are built from (round-1 objects, read-only)."""

    mkt: Any
    by_day: Mapping[dt.date, Sequence[Any]]
    pairs: pd.DataFrame
    priced: Mapping[tuple[dt.date, str], Any]
    cost: Mapping[str, Any]
    win: Mapping[str, tuple[dt.date, dt.date]]
    cal: Sequence[dt.date]

    def c4(self, f: str, g: str) -> float:
        """Desk cost of a pair: four orders at USD 3k DV01 (yield bp per unit)."""
        return float(B.desk_bp(self.cost, (f, g), 2))

    def refs(self) -> list[Any]:
        """H1's pairs as typed records, in the pair table's order."""
        return list(B.pair_refs(self.pairs))

    def net_h1(self, day: dt.date, f: str) -> float:
        """H1's desk net of the pair (day, F) from the round-1 table."""
        p = self.pairs
        return float(p.loc[(p["date"] == day) & (p["f"] == f), "net_bp"].iloc[0])


def h1_like(
    inp: Inputs,
    sel: Callable[[Any], bool],
    *,
    reverse: bool = False,
    weights: Mapping[tuple[dt.date, str], float] | None = None,
    durations: Mapping[tuple[dt.date, str], tuple[float, float]] | None = None,
) -> pd.DataFrame:
    """H1's pairs (selected by ``sel``) scored with optional reversal, sizes or durations."""
    rows = []
    for r in inp.refs():
        if not sel(r):
            continue
        px = inp.priced[(r.date, r.f)]
        df_, dg_ = (durations or {}).get((r.date, r.f), (DURATION[r.f], DURATION[r.g]))
        s = score_pair(
            px,
            f=r.f,
            g=r.g,
            direction=r.direction,
            dur_f=df_,
            dur_g=dg_,
            cost4=inp.c4(r.f, r.g),
            exit_clock=r.clock,
            reverse=reverse,
            w=(weights or {}).get((r.date, r.f), 1.0),
        )
        key = {"date": r.date, "window": r.window, "f": r.f, "g": r.g, "direction": r.direction}
        rows.append(base_row(key, px, s))
    return frame_of(rows)


def reconcile_h1(h1: pd.DataFrame, pairs: pd.DataFrame) -> Json:
    """H1 rebuilt here must equal the round-1 pair table (gross, desk net, tick-v1 net)."""
    gaps = {
        "gross": h1["gross_bp"].to_numpy() - pairs["gross_bp"].to_numpy(),
        "net_desk": (h1["gross_bp"] - h1["desk_cost_bp"]).to_numpy() - pairs["net_bp"].to_numpy(),
        "net_tick": (h1["gross_bp"] - h1["tick_cost_bp"]).to_numpy()
        - pairs["stress_net_bp"].to_numpy(),
    }
    out = {k: float(np.max(np.abs(v))) for k, v in gaps.items()}
    if max(out.values()) > 1e-9:
        msg = f"H1 rebuild differs from round 1: {out}"
        raise AssertionError(msg)
    return out


def is_ub(r: Any) -> bool:
    """The purchased future is UB (R1-R3)."""
    return bool(r.f == "UB")


def r2_durations(inp: Inputs) -> tuple[dict[tuple[dt.date, str], tuple[float, float]], Json]:
    """R2: par-bond durations at each UB pair leg's sector maturity, curve before the entry."""
    gdays, grows = gsw_rows()
    durs: dict[tuple[dt.date, str], tuple[float, float]] = {}
    ratios: dict[str, list[float]] = {"UB": [], "ZB": [], "other": []}
    for r in filter(is_ub, inp.refs()):
        entry = inp.priced[(r.date, r.f)].entry_session
        sec = B.sector_dates(r.date, inp.mkt)
        d_f = par_duration(gdays, grows, entry, sec[r.f])
        d_g = par_duration(gdays, grows, entry, sec[r.g])
        if not math.isfinite(d_f + d_g):
            msg = f"R2: no par duration for {r.date} {r.f}/{r.g}"
            raise ValueError(msg)
        durs[(r.date, r.f)] = (d_f, d_g)
        ratios["UB"].append(d_f / DURATION["UB"])
        ratios["ZB" if r.g == "ZB" else "other"].append(d_g / DURATION[r.g])
    return durs, {
        "mean_par_over_fixed_duration": {k: float(np.mean(v)) for k, v in ratios.items() if v},
        "curve_row": "last complete GSW observation strictly before the entry session",
    }


def r4_weights(inp: Inputs) -> tuple[dict[tuple[dt.date, str], float], Json]:
    """R4 sizes: inverse trailing volatility, expanding median, clipped."""
    refs = inp.refs()
    rets = root_daily_returns(inp.mkt, inp.cal)
    vols = [
        pair_vol(rets[r.f], rets[r.g], inp.cal, inp.priced[(r.date, r.f)].entry_session)
        for r in refs
    ]
    w_raw = np.array([1.0 / v if math.isfinite(v) and v > 0 else math.nan for v in vols])
    w = expanding_weights([r.date for r in refs], w_raw)
    return {(r.date, r.f): float(x) for r, x in zip(refs, w, strict=True)}, {
        "pairs_unit_size_short_history": int((~np.isfinite(w_raw)).sum()),
        "share_clipped_low": float(np.mean(w <= W_CLIP[0])),
        "share_clipped_high": float(np.mean(w >= W_CLIP[1])),
        "mean_w_by_future": {
            str(k): float(v) for k, v in pd.Series(w).groupby([r.f for r in refs]).mean().items()
        },
        "normaliser": "median of finite inverse vols of all H1 pairs dated on or before the pair",
    }


def build_r7(inp: Inputs) -> tuple[pd.DataFrame, Json]:
    """R7: fronts of the previous exchange session for the map and the trade; no gap entry."""
    mkt7 = r7_market(inp.mkt, inp.cal, inp.by_day)
    specs7, skipped7, _ = B.all_specs(inp.by_day, mkt7)
    rows, why = [], Counter[str]()
    for sp in specs7:
        px = price_r7(mkt7, inp.cal, sp.date, f=sp.f, g=sp.g, clock=sp.exit_clock)
        if isinstance(px, str):
            why[px] += 1
            continue
        s = score_pair(
            px,
            f=sp.f,
            g=sp.g,
            direction=sp.direction,
            dur_f=DURATION[sp.f],
            dur_g=DURATION[sp.g],
            cost4=inp.c4(sp.f, sp.g),
            exit_clock=sp.exit_clock,
        )
        key = {
            "date": sp.date,
            "window": B.window_of(sp.date, inp.win),
            "f": sp.f,
            "g": sp.g,
            "direction": sp.direction,
        }
        rows.append(base_row(key, px, s))
    refs = inp.refs()
    h1_keys = {(r.date, r.f, r.g, r.direction, r.clock) for r in refs}
    r7_keys = {(s.date, s.f, s.g, s.direction, s.exit_clock) for s in specs7}
    other_contract = sum(
        (r.date, r.f, r.g, r.direction, r.clock) in r7_keys
        and (
            mkt7.front.get((r.f, r.date)) != inp.priced[(r.date, r.f)].f.key
            or mkt7.front.get((r.g, r.date)) != inp.priced[(r.date, r.f)].g.key
        )
        for r in refs
    )
    return frame_of(rows), {
        "specs": len(specs7),
        "specs_not_in_h1": len(r7_keys - h1_keys),
        "h1_specs_not_in_r7": len(h1_keys - r7_keys),
        "same_spec_other_contract": int(other_contract),
        "untraded": dict(why),
        "skipped_futures": dict(Counter(skipped7.values())),
        "note": "no exit bar = the entry session's front has no bars on day d in the extract "
        "(front-switch days: the extract keeps only the session's front and second contract)",
    }


def r8_red_team_net(inp: Inputs, r: Any) -> float:
    """Red-team convention (baskets of day d's fronts; unpriceable -> H1's net), for reconciling."""
    g_rt = clean_hedge(r.f, r.g, day_shares(inp.mkt, r.date, inp.by_day[r.date]))
    if g_rt == r.g:
        return inp.net_h1(r.date, r.f)
    pr = B.price_pair(inp.mkt, r.date, r.f, g_rt, r.clock)
    if isinstance(pr, str):
        return inp.net_h1(r.date, r.f)
    sc = score_pair(
        pr,
        f=r.f,
        g=g_rt,
        direction=r.direction,
        dur_f=DURATION[r.f],
        dur_g=DURATION[g_rt],
        cost4=inp.c4(r.f, g_rt),
        exit_clock=r.clock,
    )
    return float(sc["gross_bp"] - sc["desk_cost_bp"])


def build_r8(inp: Inputs) -> tuple[pd.DataFrame, Json]:
    """R8: clean hedge, baskets of the fronts on the H1 entry session."""
    rows, n_rep, n_dirty_kept, why = [], Counter[str](), Counter[str](), Counter[str]()
    covered = 0
    rt_conv: dict[str, list[float]] = {"development": [], "validation": []}
    for r in inp.refs():
        px = inp.priced[(r.date, r.f)]
        shares = day_shares(inp.mkt, px.entry_session, inp.by_day[r.date])
        g8 = clean_hedge(r.f, r.g, shares)
        if shares.get(r.g, math.nan) >= OVERLAP_DIRTY and g8 == r.g:
            n_dirty_kept[r.window] += 1
        rt_conv[r.window].append(r8_red_team_net(inp, r))
        if g8 != r.g:
            sec = B.sector_dates(r.date, inp.mkt)
            covered += any(o.start <= sec[g8] <= o.end for o in inp.by_day[r.date])
            px = B.price_pair(inp.mkt, r.date, r.f, g8, r.clock)
            if isinstance(px, str):
                why[px] += 1
                continue
            n_rep[r.window] += 1
        s = score_pair(
            px,
            f=r.f,
            g=g8,
            direction=r.direction,
            dur_f=DURATION[r.f],
            dur_g=DURATION[g8],
            cost4=inp.c4(r.f, g8),
            exit_clock=r.clock,
        )
        key = {"date": r.date, "window": r.window, "f": r.f, "g": g8, "direction": r.direction}
        rows.append(base_row(key, px, s))
    return frame_of(rows), {
        "replaced": dict(n_rep),
        "dirty_hedge_kept_no_clean_future": dict(n_dirty_kept),
        "replacement_untraded": dict(why),
        "replacement_hedge_itself_covered_by_definition_2": int(covered),
        "red_team_convention_mean_net_bp_per_pair": {
            k: float(np.mean(v)) for k, v in rt_conv.items()
        },
        "basket": "front contract on the H1 entry session; spans in months of remaining term "
        f"{BASKET_END_MONTHS} from the minimum terms {dict(MIN_TERM_MONTHS)}",
    }


def build(inp: Inputs) -> tuple[dict[str, pd.DataFrame], Json]:
    """Every variant's pair table (H1 included) and construction notes."""
    out: dict[str, pd.DataFrame] = {"H1": h1_like(inp, lambda r: True)}
    notes: Json = {"H1_rebuild_max_abs_diff_bp": reconcile_h1(out["H1"], inp.pairs)}
    out["R1"] = h1_like(inp, is_ub)
    durs, notes["R2"] = r2_durations(inp)
    out["R2"] = h1_like(inp, is_ub, durations=durs)
    out["R3"] = h1_like(inp, is_ub, reverse=True)
    notes["R3"] = {"pairs_without_reversal": int((~out["R3"]["reversed"]).sum())}
    weights, notes["R4"] = r4_weights(inp)
    out["R4"] = h1_like(inp, lambda r: True, weights=weights)
    out["R5"] = h1_like(inp, lambda r: True, weights=weights, reverse=True)
    notes["R5"] = {"pairs_without_reversal": int((~out["R5"]["reversed"]).sum())}
    out["R6"] = h1_like(inp, lambda r: "ZT" not in {r.f, r.g})
    out["R7"], notes["R7"] = build_r7(inp)
    out["R8"], notes["R8"] = build_r8(inp)
    return out, notes


# ----------------------------------------------------------------------------------------------
# Causality checks on the real data
# ----------------------------------------------------------------------------------------------


def causality_checks(inp: Inputs) -> Json:
    """Decisions must not change when information after the entry is removed.

    1. R7: the fronts of every session on or after each operation day are deleted from the roll
       table; R7's pair list and contracts are unchanged.
    2. R8: the same deletion; every pair's basket shares (as of the H1 entry session) unchanged.
    3. R4: every daily return ending after each pair's entry session is set to NaN; the pair's
       trailing volatility is unchanged.
    """
    mkt, by_day, cal, priced = inp.mkt, inp.by_day, inp.cal, inp.priced
    op_days = sorted(by_day)
    bad7 = bad8 = bad4 = 0
    mkt7 = r7_market(mkt, cal, op_days)
    specs7, _, _ = B.all_specs(by_day, mkt7)
    base7 = [(s.date, s.f, s.g, s.direction, s.exit_clock) for s in specs7]
    for d in op_days:
        trimmed = replace(mkt, front={k: v for k, v in mkt.front.items() if k[1] < d})
        m7 = r7_market(trimmed, cal, [d])
        sp, _, _ = B.day_pairs(d, by_day[d], m7)
        got = [(s.date, s.f, s.g, s.direction, s.exit_clock) for s in sp]
        want = [k for k in base7 if k[0] == d]
        same_contracts = all(m7.front.get((r, d)) == mkt7.front.get((r, d)) for r in ROOTS)
        bad7 += got != want or not same_contracts
    rets = root_daily_returns(mkt, cal)
    for r in inp.refs():
        px = priced[(r.date, r.f)]
        trimmed = replace(mkt, front={k: v for k, v in mkt.front.items() if k[1] < r.date})
        full = day_shares(mkt, px.entry_session, by_day[r.date])
        cut = day_shares(trimmed, px.entry_session, by_day[r.date])
        bad8 += full != cut
        e = px.entry_session
        cut_f = {s: (v if s <= e else math.nan) for s, v in rets[r.f].items()}
        cut_g = {s: (v if s <= e else math.nan) for s, v in rets[r.g].items()}
        a, b = pair_vol(rets[r.f], rets[r.g], cal, e), pair_vol(cut_f, cut_g, cal, e)
        bad4 += not (a == b or (math.isnan(a) and math.isnan(b)))
    if bad7 or bad8 or bad4:
        msg = f"causality: R7 {bad7}, R8 {bad8}, R4 {bad4} decisions changed"
        raise AssertionError(msg)
    return {
        "r7_days_checked": len(op_days),
        "r8_r4_pairs_checked": len(inp.pairs),
        "changed": 0,
        "test": "roll rows on or after each operation day deleted (R7 contracts and pairs, R8 "
        "basket shares unchanged); daily returns after each entry session removed (R4 vol "
        "unchanged)",
    }


# ----------------------------------------------------------------------------------------------
# Selection, trials, main
# ----------------------------------------------------------------------------------------------


def select(report: Mapping[str, Json]) -> Json:
    """review_l2 selection rule: highest development daily NW t of desk net among variants with
    development tick-v1 net per pair > 0, after the validation veto (net per pair <= 0 -> out);
    if none clears the stress, the highest t, labelled desk-cost-only.
    """  # noqa: D205
    alive = {k: v for k, v in report.items() if not v["validation_veto"]}
    stress_ok = {k: v for k, v in alive.items() if v["development"]["net_bp_per_pair_tick"] > 0}
    pool, label = (stress_ok, "clears tick-v1") if stress_ok else (alive, "desk-cost-only")
    if not pool:
        return {"chosen": None, "label": "none qualifies"}
    ranked = sorted(pool, key=lambda k: -pool[k]["development"]["nw_t_daily_desk"])
    return {
        "chosen": ranked[0],
        "label": label,
        "ranking_by_dev_t": [(k, pool[k]["development"]["nw_t_daily_desk"]) for k in ranked],
        "vetoed": sorted(set(report) - set(alive)),
        "failing_dev_tick": sorted(set(alive) - set(stress_ok)),
    }


def trial(
    cand: str, sample: str, metric: str, *, value: float, n: int, cost_id: str, code: str, note: str
) -> Json:
    """One ``trials.jsonl`` record."""
    ok = math.isfinite(value)
    unit = "t" if metric.startswith("nw_t") or "_t_" in metric else "bp"
    if metric == "n_pairs":
        unit = "pairs"
    return {
        "candidate_id": cand,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": value if ok else None,
        "unit": unit,
        "n_obs": n,
        "cost_id": cost_id,
        "code": code,
        "status": "ok" if ok else "failed",
        "note": note,
    }


def trial_records(report: Mapping[str, Json], code: str) -> list[Json]:
    """One row per variant x sample x metric."""
    recs: list[Json] = []
    for k, v in report.items():
        cand = "OPS-1/H1/base" if k == "H1" else f"OPS-1/{k}/r2"
        note = "H1 reconciliation (unchanged rule)" if k == "H1" else VARIANTS[k]
        for sample in ("development", "validation"):
            s = v[sample]
            n, days = s["pairs"], s["eligible_days"]
            for metric, val, nn, cid in (
                ("n_pairs", float(n), n, "desk-v1"),
                ("gross_bp_per_pair", s["gross_bp_per_pair"], n, "desk-v1"),
                ("net_bp_per_pair", s["net_bp_per_pair_desk"], n, "desk-v1"),
                ("net_bp_per_pair", s["net_bp_per_pair_tick"], n, "tick-v1"),
                ("net_bp_per_day", s["net_bp_per_day_desk"], days, "desk-v1"),
                ("nw_t_daily", s["nw_t_daily_desk"], days, "desk-v1"),
                ("nw_t_daily", s["nw_t_daily_tick"], days, "tick-v1"),
            ):
                recs.append(
                    trial(cand, sample, metric, value=val, n=nn, cost_id=cid, code=code, note=note)
                )
        d = v["diagnostics_development"]
        days = v["development"]["eligible_days"]
        sl = d["slices"]
        for metric, val, nn in (
            ("nw_t_daily_without_best5_days", d["without_best5_days"]["nw_t_daily_desk"], days - 5),
            ("loyo_nw_t_min", d["leave_one_year_out"]["nw_t_min"], days),
            ("loyo_nw_t_max", d["leave_one_year_out"]["nw_t_max"], days),
            (
                "overnight_gross_bp_per_pair",
                sl["overnight_gross_bp_per_pair"],
                sl["pairs_with_0859_mark"],
            ),
            (
                "intraday_gross_bp_per_pair",
                sl["intraday_gross_bp_per_pair"],
                sl["pairs_with_0859_mark"],
            ),
            (
                "intraday_net_bp_per_pair_full_cost",
                sl["intraday_net_bp_per_pair_full_cost"],
                sl["pairs_with_0859_mark"],
            ),
        ):
            recs.append(
                trial(
                    cand,
                    "development",
                    metric,
                    value=val,
                    n=nn,
                    cost_id="desk-v1",
                    code=code,
                    note="diagnostic",
                )
            )
    return recs


def deflated(series: Mapping[str, FloatArray], *, chosen: str, years: float) -> Json:
    """Deflated Sharpe of the chosen variant against 15 trials: round-1's seven rules (H1 on the
    eligible-day calendar; the six secondaries' per-day Sharpe from round 1) and R1-R8.
    """  # noqa: D205
    r1 = json.loads(R1_RESULTS.read_text())
    sec = r1["secondary_development"]
    trial_sr = [float(series["H1"].mean() / series["H1"].std(ddof=1))]
    trial_sr += [float(v["sharpe_annual"]) / math.sqrt(v["days"] / years) for v in sec.values()]
    trial_sr += [float(series[k].mean() / series[k].std(ddof=1)) for k in VARIANTS]
    out: Json = dict(B.deflated_sharpe(series[chosen], trial_sr))
    out["note"] = (
        "per-day Sharpe; R1-R8 and H1 on the 764 eligible days, round-1 secondaries on their own "
        "day series (approximate: mixed calendars)"
    )
    return out


def main() -> None:
    """Run round 2 and write ``results.json`` and ``trials.jsonl``."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    win = {
        k: (dt.date.fromisoformat(v[0]), dt.date.fromisoformat(v[1]))
        for k, v in ops1.manifest()["windows"].items()
        if k in {"development", "validation"}
    }
    cost = desk_cost.load(ops1.study_dir() / "desk_cost.toml")
    mkt = B.load_market()
    tsy, _ = B.parse_tsy_ops()
    by_day, _ = B.eligible_ops(tsy, win)
    specs, _, _ = B.all_specs(by_day, mkt)
    pairs, _, priced = B.price_all(specs, mkt, win, cost)
    inp = Inputs(
        mkt=mkt,
        by_day=by_day,
        pairs=pairs,
        priced=priced,
        cost=cost,
        win=win,
        cal=exchange_calendar(mkt.sessions, early_closes(ops1.sessions())),
    )
    frames, notes = build(inp)
    days = {k: [d for d in by_day if B.window_of(d, win) == k] for k in win}
    yrs = {k: B.window_years(win, k) for k in win}

    report: dict[str, Json] = {}
    dev_series: dict[str, FloatArray] = {}
    for name, fr in frames.items():
        rec: Json = {"description": VARIANTS.get(name, "registered H1 (reconciliation)")}
        for k in ("development", "validation"):
            sub = fr[fr["window"] == k]
            rec[k] = window_stats(sub, days[k], yrs[k])
            rec[f"by_future_{k}"] = by_future(sub, days[k])
        dev = fr[fr["window"] == "development"]
        rec["diagnostics_development"] = diagnostics(dev, days["development"])
        rec["diagnostics_validation_report_only"] = diagnostics(
            fr[fr["window"] == "validation"], days["validation"]
        )
        rec["validation_veto"] = bool(not rec["validation"]["net_bp_per_pair_desk"] > 0)
        report[name] = rec
        dev_series[name] = daily_on(
            dev.assign(net=dev["gross_bp"] - dev["desk_cost_bp"]), "net", days["development"]
        )
    choice = select({k: v for k, v in report.items() if k in VARIANTS})
    if choice["chosen"]:
        choice["deflated_sharpe_development"] = deflated(
            dev_series, chosen=choice["chosen"], years=yrs["development"]
        )
    r1 = json.loads(R1_RESULTS.read_text())["h1"]
    recon = {
        k: {
            "round1_pairs": r1[k]["pairs"],
            "round2_pairs": report["H1"][k]["pairs"],
            "round1_gross_bp_per_pair": r1[k]["per_pair"]["gross_bp"]["mean_bp"],
            "round2_gross_bp_per_pair": report["H1"][k]["gross_bp_per_pair"],
            "round1_net_bp_per_pair": r1[k]["per_pair"]["net_bp"]["mean_bp"],
            "round2_net_bp_per_pair": report["H1"][k]["net_bp_per_pair_desk"],
            "round1_tick_net_bp_per_pair": r1[k]["per_pair"]["stress_net_bp"]["mean_bp"],
            "round2_tick_net_bp_per_pair": report["H1"][k]["net_bp_per_pair_tick"],
            "round1_nw_t_days_with_pair": r1[k]["per_day_net"]["nw_t"],
            "round1_days_with_pair": r1[k]["operation_days"],
            "round2_nw_t_all_eligible_days": report["H1"][k]["nw_t_daily_desk"],
            "round2_eligible_days": report["H1"][k]["eligible_days"],
            "note": "round 1 computed t on days with a pair; Amendment 2 counts every eligible "
            "operation day (flat days zero); pairs, gross, net and tick-v1 are identical",
        }
        for k in ("development", "validation")
    }
    checks = causality_checks(inp)
    results: Json = {
        "study": "OPS-1",
        "researcher": "claude",
        "round": 2,
        "run_id": RUN_ID,
        "code_sha256": code,
        "cost_id": "desk-v1",
        "stress_id": "tick-v1",
        "decision_size": "USD 3k DV01 per order; one unit = USD 3k DV01 per leg",
        "units": "yield bp per unit; per day = sum over the day's pairs on every eligible "
        "operation day (flat days zero); USD = bp x 3000",
        "windows": {k: [str(a), str(b)] for k, (a, b) in win.items()},
        "selection_rule": select.__doc__,
        "selection": choice,
        "variants": report,
        "construction_notes": notes,
        "h1_reconciliation_with_round1": recon,
        "causality_check": checks,
        "n_trials_for_deflation": 15,
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=str) + "\n")
    recs = trial_records(report, code)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))

    hdr = f"{'':4} {'devN':>5} {'dev gross':>9} {'dev net':>8} {'dev t':>6} {'dev tick':>8}"
    print(hdr + f" {'valN':>5} {'val net':>8} {'val t':>6} {'val tick':>8} {'-5d t':>6} loyo")
    for k, v in report.items():
        d, va, dg = v["development"], v["validation"], v["diagnostics_development"]
        lo = dg["leave_one_year_out"]
        print(
            f"{k:4} {d['pairs']:5d} {d['gross_bp_per_pair']:9.3f} {d['net_bp_per_pair_desk']:8.3f}"
            f" {d['nw_t_daily_desk']:6.2f} {d['net_bp_per_pair_tick']:8.3f} {va['pairs']:5d}"
            f" {va['net_bp_per_pair_desk']:8.3f} {va['nw_t_daily_desk']:6.2f}"
            f" {va['net_bp_per_pair_tick']:8.3f}"
            f" {dg['without_best5_days']['nw_t_daily_desk']:6.2f}"
            f" {lo['nw_t_min']:.2f}..{lo['nw_t_max']:.2f}"
        )
    print(json.dumps({k: v for k, v in choice.items() if k != "deflated_sharpe_development"}))
    print(json.dumps(notes, default=str))


if __name__ == "__main__":
    main()
