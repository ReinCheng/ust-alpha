#!/usr/bin/env python3
"""TAIL-1 study (Claude, round 1): ES option-implied left-tail risk and next-month ZN.

Usage (from the worktree root)::

    USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/TAIL-1/claude/study.py

Reads only ``ustalpha.studies.tail1`` (ZF and ZN 1-minute bars to 2022-12-31, the monthly ES option
tail table for month ends before 2023, the instrument table and the desk cost table of the extract).
Steps (pre-registration ``research/signals/TAIL-1/README.md`` with Amendment 1):

1. Marks (``PROCESS.md`` 2b, C1): per root, session and contract, the close of the last 1-minute bar
   starting 14:00-14:59 New York on the session's own day. Grid = sessions whose front has a mark.
   Daily single-contract returns in yield bp per unit DV01, ``1e4 (P_d / P_prev - 1) / D`` in d's
   front (D = 4.1 ZF, 6.3 ZN). The position held over (a, next a] is in the front of the next grid
   session, so it rolls at 15:00 on the session before the switch; no return spans two contracts.
2. Decisions: the first grid session of each month, 15:00 New York. The ES tail row of month end m
   (settlement-based, ``available_at`` 17:00 Chicago on the month end) is the latest row usable at
   the decision in month m + 1; the position is held to the 15:00 mark of the next decision.
3. Signal: z_m = (x_m - mean of x over earlier valid month ends) / their sd (ddof 1), at least 12
   earlier valid month ends; x = LJV (H1), ATM IV (benchmark b), 25-delta put skew (S3). A month end
   without a valid value gives no new signal: the previous target is kept for one month, then flat.
   H1 target w = clip(z, -1, 1) units of ZN (one unit = USD 3k DV01); S4 w = +1 if LJV_m is above
   the median of earlier valid month ends, else -1.
4. Costs: |dw| orders at a decision, |w_old| + |w_new| at a roll mark (2|w| when unchanged); each
   order pays the desk's per-order cost at USD 3k DV01 (``desk-v1``); stress ``tick-v1``.
5. Statistics per month, development and validation separately; two benchmarks; diagnostics; the
   development-only secondary family with Holm; deflated Sharpe; kill criteria; the Amendment 1
   tenor cuts; a causality self-check that corrupts every price after, and every ES tail row not
   usable at, each decision. Writes ``results.json`` and ``trials.jsonl`` next to this file; never
   writes the desk-cost parameters, a result at another order size, or any price or option level.
"""

import datetime as dt
import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import tail1

HERE: Final = Path(__file__).resolve().parent
NY: Final = ZoneInfo("America/New_York")
ROOTS: Final = ("ZF", "ZN")
DURATION: Final = {"ZF": 4.1, "ZN": 6.3}  # pre-registered fixed duration proxies
FACE: Final = {"ZF": 100_000, "ZN": 100_000}  # contract face value, USD
SIZE_K: Final = 3.0  # USD k DV01 per order: the only order size whose desk results are written
USD_PER_BP: Final = 1000 * SIZE_K
STRESS_FEE_USD: Final = 2.50  # per contract per round trip
MARK_FIRST_MINUTE: Final = 14 * 60
MARK_LAST_MINUTE: Final = 14 * 60 + 59  # the bar starting 14:59 completes at 15:00
DECISION_MINUTE: Final = 15 * 60
MIN_EARLIER: Final = 12  # earlier valid month ends needed for a z-score
SHORT_TENOR_MAX: Final = 45  # Amendment 1 cut: chosen expiry 8-45 days
TENOR_RANGE: Final = (8, 100)  # Amendment 1 window, inclusive calendar days
MEASURES: Final = {  # signal -> (es_tail column, tenor column prefix)
    "ljv": ("ljv_30d", "ljv"),
    "atm": ("atm_iv_30d_ann", "atm"),
    "skew": ("put25_skew_30d_iv_ann", "put25"),
}
WINDOWS: Final = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
RUN_ID: Final = "claude-r1-20261205"
COST_ID: Final = "desk-v1"
SEED: Final = 20261205


# ----------------------------------------------------------------------------------------- data
@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Everything the pipeline reads; the causality check passes corrupted copies."""

    bars: Mapping[str, pd.DataFrame]  # mark-window bars per root (session, symbol, id, close, ...)
    fronts: Mapping[str, pd.Series]  # extract front symbol per session (metadata, no prices)
    es: pd.DataFrame  # the monthly ES option tail table
    calendar: Sequence[dt.date]


def prepare_bars(root: str) -> tuple[pd.DataFrame, pd.Series]:
    """Mark-window bars (14:00-14:59 New York, same day) and the extract's front per session.

    Only the mark-window bars ever enter a return; every other bar is dropped here, so corrupting
    this frame corrupts every price the pipeline can read.
    """
    raw = tail1.bars_1m(root)
    if not raw["ts"].is_monotonic_increasing:
        msg = f"{root}: bars are not sorted by time"
        raise ValueError(msg)
    ny = raw["ts"].dt.tz_convert(NY)
    minute = (ny.dt.hour * 60 + ny.dt.minute).to_numpy()
    same_day = ny.dt.date.to_numpy() == raw["session_date"].to_numpy()
    keep = same_day & (minute >= MARK_FIRST_MINUTE) & (minute <= MARK_LAST_MINUTE)
    frame = pd.DataFrame(
        {
            "session": raw["session_date"].to_numpy()[keep],
            "symbol": raw["symbol"].to_numpy()[keep],
            "instrument_id": raw["instrument_id"].to_numpy()[keep],
            "close": raw["close"].to_numpy(dtype=float)[keep],
            "minute": minute[keep],
            "ts": raw["ts"].dt.tz_localize(None).to_numpy()[keep],  # naive UTC
        }
    )
    f = raw.loc[raw["is_front"], ["session_date", "symbol"]].drop_duplicates()
    if f["session_date"].duplicated().any():
        msg = f"{root}: more than one front contract in a session"
        raise ValueError(msg)
    fronts = f.set_index("session_date")["symbol"].sort_index()
    return frame, fronts


def load_es() -> pd.DataFrame:
    """The ES tail table by month end, checked for shape and the Amendment 1 tenor window."""
    es = tail1.es_tail().sort_values("trade_date", ignore_index=True)
    es = es.assign(trade_date=pd.to_datetime(es["trade_date"].astype("str")).dt.date)
    months = pd.PeriodIndex([pd.Period(d, freq="M") for d in es["trade_date"]])
    if months.duplicated().any() or len(months) != months[-1].ordinal - months[0].ordinal + 1:
        msg = "the ES tail table is not one row per consecutive month"
        raise ValueError(msg)
    for col, pre in MEASURES.values():
        ok = np.isfinite(es[col].to_numpy(dtype=float))
        lo = es.loc[ok, f"{pre}_tenor_low_days"].astype("float").to_numpy()
        hi = es.loc[ok, f"{pre}_tenor_high_days"].astype("float").to_numpy()
        if not ((lo >= TENOR_RANGE[0]) & (hi <= TENOR_RANGE[1]) & (lo <= hi)).all():
            msg = f"{col}: a valid month end uses an expiry outside {TENOR_RANGE} days"
            raise ValueError(msg)
    if not (es.loc[np.isfinite(es["ljv_30d"].to_numpy(dtype=float)), "ljv_30d"] > 0).all():
        msg = "a valid LJV is not positive"
        raise ValueError(msg)
    return es


def marks_of(bars: pd.DataFrame) -> pd.DataFrame:
    """Mark per (session, symbol): close, minute and instrument id of the last 14:00-14:59 bar."""
    cols = ["session", "symbol", "instrument_id", "close", "minute"]
    return bars[cols].groupby(["session", "symbol"], sort=True).last()


type TickBook = Mapping[tuple[int, str], list[tuple[dt.date, dt.date, float]]]


def load_ticks(ids: set[int]) -> TickBook:
    """Minimum price increment (points) per (instrument id, symbol) with its definition dates."""
    table = pq.read_table(
        tail1.study_dir() / "instruments.parquet",
        columns=["instrument_id", "raw_symbol", "min_price_increment", "first_seen", "last_seen"],
        filters=[("instrument_id", "in", sorted(ids))],
    ).to_pandas()
    book: dict[tuple[int, str], list[tuple[dt.date, dt.date, float]]] = {}
    for row in table.itertuples(index=False):
        key = (int(row.instrument_id), str(row.raw_symbol))
        span = (pd.Timestamp(row.first_seen).date(), pd.Timestamp(row.last_seen).date())
        book.setdefault(key, []).append((*span, float(row.min_price_increment)))
    return book


def tick_of(book: TickBook, iid: int, symbol: str, day: dt.date) -> float:
    """Tick of contract ``symbol`` (id ``iid``) on ``day``: id, symbol and date together."""
    rows = book.get((iid, symbol))
    if not rows:
        msg = f"no instrument definition for {symbol} ({iid})"
        raise KeyError(msg)

    def gap(r: tuple[dt.date, dt.date, float]) -> int:
        return max((r[0] - day).days, (day - r[1]).days, 0)

    best = min(rows, key=gap)
    if gap(best) > 400:
        msg = f"{symbol} ({iid}): no definition within 400 days of {day}"
        raise KeyError(msg)
    return best[2]


@dataclass(frozen=True, slots=True, kw_only=True)
class RootSeries:
    """One root on its grid of marked sessions (index = grid session)."""

    root: str
    grid: list[dt.date]
    front: pd.Series
    ret_bp: pd.Series  # r_d over (previous grid session, d] in d's front; NaN at the first
    ret_fwd_bp: pd.Series  # return over (a, next grid session] of the contract held from a
    held: pd.Series
    roll: pd.Series  # the position changes contract at a's mark
    span: pd.Series  # calendar sessions covered by r_d
    stress_order_bp: pd.Series  # half of one tick + USD 2.50 per contract, bp per unit DV01
    tick: pd.Series
    minute: pd.Series  # minute of the front's mark
    no_mark: list[dt.date]


def build_root(
    root: str, marks: pd.DataFrame, fronts: pd.Series, calendar: Sequence[dt.date], ticks: TickBook
) -> RootSeries:
    """Grid, single-contract daily returns, held contract, rolls and stress cost of one root."""
    close: dict[tuple[dt.date, str], float] = marks["close"].to_dict()
    iid: dict[tuple[dt.date, str], int] = marks["instrument_id"].to_dict()
    mins: dict[tuple[dt.date, str], int] = marks["minute"].to_dict()
    front = fronts.to_dict()
    grid = [s for s in calendar if s in front and (s, front[s]) in close]
    on_grid = set(grid)
    no_mark = [s for s in calendar if s not in on_grid]
    pos = {s: i for i, s in enumerate(calendar)}
    f = [front[s] for s in grid]
    n = len(grid)
    dur = DURATION[root]
    r = np.full(n, np.nan)
    span = np.zeros(n, dtype=int)
    for i in range(1, n):
        p0 = close.get((grid[i - 1], f[i]))  # same contract at the previous grid mark
        if p0 is not None:
            r[i] = 1e4 * (close[grid[i], f[i]] / p0 - 1) / dur
        span[i] = pos[grid[i]] - pos[grid[i - 1]]
    held = [*f[1:], f[-1]]
    stress = np.full(n, np.nan)
    tick_held = np.full(n, np.nan)
    for i in range(n):
        key = (grid[i], held[i])
        if key in close:
            p = close[key]
            tick = tick_of(ticks, int(iid[key]), key[1], key[0])
            tick_held[i] = tick
            stress[i] = 1e4 * (tick / p + STRESS_FEE_USD / (p / 100 * FACE[root])) / dur / 2
    idx = pd.Index(grid)
    return RootSeries(
        root=root,
        grid=grid,
        front=pd.Series(f, index=idx),
        ret_bp=pd.Series(r, index=idx),
        ret_fwd_bp=pd.Series([*r[1:], np.nan], index=idx),
        held=pd.Series(held, index=idx),
        roll=pd.Series([held[i] != f[i] for i in range(n)], index=idx),
        span=pd.Series(span, index=idx),
        stress_order_bp=pd.Series(stress, index=idx),
        tick=pd.Series(tick_held, index=idx),
        minute=pd.Series([mins[s, fr] for s, fr in zip(grid, f, strict=True)], index=idx),
        no_mark=no_mark,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Schedule:
    """First grid session of each month (the decisions) and the fourth-last session."""

    first: list[dt.date]
    fourth_last: dict[pd.Period, dt.date]


def schedule(grid: Sequence[dt.date]) -> Schedule:
    """First and fourth-last grid session of each month."""
    by: dict[pd.Period, list[dt.date]] = {}
    for d in grid:
        by.setdefault(pd.Period(d, freq="M"), []).append(d)
    return Schedule(
        first=[v[0] for v in by.values()],
        fourth_last={k: v[-4] for k, v in by.items() if len(v) >= 5},
    )


def decision_utc(day: dt.date, minute: int = DECISION_MINUTE) -> pd.Timestamp:
    """``minute`` after midnight New York on ``day``, as a tz-aware UTC timestamp."""
    t = dt.datetime.combine(day, dt.time(minute // 60, minute % 60))
    return pd.Timestamp(t, tz=NY).tz_convert("UTC")


# -------------------------------------------------------------------------------------- signals
def chosen_tenor(low: float, high: float) -> float:
    """The input tenor closest to 30 days (shorter on a tie), as in the data report's tenor bins."""
    if not (np.isfinite(low) and np.isfinite(high)):
        return math.nan
    return float(min((low, high), key=lambda d: (abs(d - 30), d)))


def measure_signals(es: pd.DataFrame, decisions: Sequence[dt.date], name: str) -> pd.DataFrame:
    """Per decision: the source month end and its z and median sign from usable rows only.

    At decision D only rows with ``available_at`` <= 15:00 New York on D are read; the newest must
    be the month end of the month before D. z uses the earlier valid month ends (mean, sd ddof 1),
    at least ``MIN_EARLIER`` of them; the sign is +1 above their median, else -1.
    """
    col, pre = MEASURES[name]
    avail = es["available_at"]
    rows = []
    for d in decisions:
        usable = es.loc[avail <= decision_utc(d)]
        rec: dict[str, object] = {
            "decision": d,
            "source": None,
            "valid": False,
            "n_earlier": 0,
            "z": math.nan,
            "sign": math.nan,
            "tenor": math.nan,
            "bracketed": False,
        }
        if len(usable):
            src = usable.iloc[-1]
            if pd.Period(src["trade_date"], freq="M") != pd.Period(d, freq="M") - 1:
                msg = f"{name}: the newest usable row at {d} is not the previous month end"
                raise ValueError(msg)
            x = usable[col].to_numpy(dtype=float)
            ok = np.isfinite(x)
            earlier = x[:-1][ok[:-1]]
            lo = float(src[f"{pre}_tenor_low_days"]) if ok[-1] else math.nan
            hi = float(src[f"{pre}_tenor_high_days"]) if ok[-1] else math.nan
            rec |= {
                "source": src["trade_date"],
                "valid": bool(ok[-1]),
                "n_earlier": len(earlier),
                "tenor": chosen_tenor(lo, hi),
                "bracketed": bool(ok[-1] and lo != hi),
            }
            if ok[-1] and len(earlier) >= MIN_EARLIER:
                rec["z"] = float((x[-1] - earlier.mean()) / earlier.std(ddof=1))
                rec["sign"] = 1.0 if x[-1] > float(np.median(earlier)) else -1.0
        rows.append(rec)
    return pd.DataFrame(rows).set_index("decision")


@dataclass(frozen=True, slots=True, kw_only=True)
class Targets:
    """Target weights per decision with the state that produced them."""

    w: pd.Series
    z: pd.Series  # the signal value behind w (carried with it); NaN when flat
    status: pd.Series  # burn-in | new | carried | flat
    tenor: pd.Series  # chosen tenor of the month end behind w
    bracketed: pd.Series


def targets(sig: pd.DataFrame, rule: str) -> Targets:
    """Apply the registered rule: a new signal, else carry a new signal one month, else flat."""
    new = sig["z"].clip(-1.0, 1.0) if rule == "clip" else sig["sign"]
    w, z, status, tenor, br = [], [], [], [], []
    seen = False
    for i, (d, x) in enumerate(new.items()):
        if np.isfinite(x):
            seen = True
            w.append(float(x))
            z.append(float(sig.loc[d, "z"]))
            status.append("new")
            tenor.append(float(sig.loc[d, "tenor"]))
            br.append(bool(sig.loc[d, "bracketed"]))
        elif i > 0 and status[-1] == "new":
            w.append(w[-1])
            z.append(z[-1])
            status.append("carried")
            tenor.append(tenor[-1])
            br.append(br[-1])
        else:
            w.append(0.0)
            z.append(math.nan)
            status.append("flat" if seen else "burn-in")
            tenor.append(math.nan)
            br.append(False)
    idx = sig.index
    return Targets(
        w=pd.Series(w, index=idx),
        z=pd.Series(z, index=idx),
        status=pd.Series(status, index=idx),
        tenor=pd.Series(tenor, index=idx),
        bracketed=pd.Series(br, index=idx),
    )


# ------------------------------------------------------------------------------------- variants
@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One evaluated rule: root, targets and the grid weight path."""

    name: str
    candidate_id: str
    root: str
    t: Targets
    path: pd.Series  # weight held over (a, next a] at every grid session a


def build_path(
    grid: Sequence[dt.date],
    decisions: Sequence[dt.date],
    w: pd.Series,
    scored: range,
    fourth_last: Mapping[pd.Period, dt.date] | None = None,
) -> pd.Series:
    """Weight path on the grid: each scored decision's target, 0 outside the scored months.

    The target is held from the decision's mark to the next decision's, or to the fourth-last
    session of the decision month when ``fourth_last`` is given (S2). The last decision is never
    traded: the path is 0 from it, so the orders at its mark close the last scored month.
    """
    g = np.array(grid, dtype="datetime64[D]")
    dec = np.array(decisions, dtype="datetime64[D]")
    k = np.searchsorted(dec, g, side="right") - 1
    wv = w.to_numpy(dtype=float)
    inside = (k >= scored.start) & (k < scored.stop)
    p = np.where(inside, wv[np.clip(k, 0, len(wv) - 1)], 0.0)
    if fourth_last is not None:
        stop = np.array(
            [fourth_last[pd.Period(decisions[j], freq="M")] if j >= 0 else grid[0] for j in k],
            dtype="datetime64[D]",
        )
        p = np.where(g < stop, p, 0.0)
    return pd.Series(p, index=pd.Index(grid))


@dataclass(frozen=True, slots=True, kw_only=True)
class Pipeline:
    """Everything derived from the inputs."""

    series: dict[str, RootSeries]
    sch: dict[str, Schedule]
    decisions: list[dt.date]
    scored: range
    sig: dict[str, pd.DataFrame]
    variants: dict[str, Variant]


SPECS: Final = {  # name -> (candidate id, root, measure, rule, hold)
    "H1": ("TAIL-1/H1/base", "ZN", "ljv", "clip", "month"),
    "S1_zf": ("TAIL-1/S1/zf", "ZF", "ljv", "clip", "month"),
    "S2_noeom": ("TAIL-1/S2/noeom", "ZN", "ljv", "clip", "noeom"),
    "S3_skew": ("TAIL-1/S3/skew", "ZN", "skew", "clip", "month"),
    "S4_sign": ("TAIL-1/S4/sign", "ZN", "ljv", "sign", "month"),
    "B_always_long": ("TAIL-1/B/always-long", "ZN", "ljv", "one", "month"),
    "B_atm_iv": ("TAIL-1/B/atm-iv", "ZN", "atm", "clip", "month"),
}
SECONDARY: Final = ("S1_zf", "S2_noeom", "S3_skew", "S4_sign", "S5_safehaven")


def run_pipeline(inp: Inputs, ticks: TickBook) -> Pipeline:
    """Marks -> returns -> schedule -> signals -> target weights -> grid paths."""
    series = {
        r: build_root(r, marks_of(inp.bars[r]), inp.fronts[r], inp.calendar, ticks) for r in ROOTS
    }
    sch = {r: schedule(series[r].grid) for r in ROOTS}
    if sch["ZF"].first != sch["ZN"].first:
        msg = "ZF and ZN decision sessions differ"
        raise ValueError(msg)
    dec = sch["ZN"].first
    sig = {m: measure_signals(inp.es, dec, m) for m in MEASURES}
    tg = {
        name: targets(sig[meas], "sign" if rule == "sign" else "clip")
        for name, (_, _, meas, rule, _) in SPECS.items()
    }
    status = tg["H1"].status.to_numpy()
    first = int(np.argmax(status != "burn-in"))
    if status[first] == "burn-in":
        msg = "H1 never produces a signal"
        raise ValueError(msg)
    scored = range(first, len(dec) - 1)  # the last decision has no next 15:00 mark in the extract
    ones = Targets(
        w=pd.Series(1.0, index=sig["ljv"].index),
        z=pd.Series(math.nan, index=sig["ljv"].index),
        status=pd.Series("new", index=sig["ljv"].index),
        tenor=pd.Series(math.nan, index=sig["ljv"].index),
        bracketed=pd.Series(False, index=sig["ljv"].index),
    )
    variants = {}
    for name, (cid, root, _, rule, hold) in SPECS.items():
        t = ones if rule == "one" else tg[name]
        fl = sch[root].fourth_last if hold == "noeom" else None
        path = build_path(series[root].grid, dec, t.w, scored, fl)
        variants[name] = Variant(name=name, candidate_id=cid, root=root, t=t, path=path)
    return Pipeline(
        series=series, sch=sch, decisions=dec, scored=scored, sig=sig, variants=variants
    )


# ------------------------------------------------------------------------------------ simulation
def simulate(rs: RootSeries, path: pd.Series, order_cost_bp: float) -> pd.DataFrame:
    """Grid-level P&L: weight held over (a, next a], orders, desk and stress cost at a."""
    w = path.to_numpy()
    prev = np.concatenate([[0.0], w[:-1]])
    n = np.where(rs.roll.to_numpy(), np.abs(prev) + np.abs(w), np.abs(w - prev))
    held_pnl = w * rs.ret_fwd_bp.to_numpy()
    bad = (w != 0) & ~np.isfinite(held_pnl)
    if bad.any():
        msg = f"{rs.root}: a held interval has no return ({rs.ret_bp.index[bad][:3].tolist()})"
        raise ValueError(msg)
    stress = n * rs.stress_order_bp.to_numpy()
    if not np.isfinite(stress[n > 0]).all():
        msg = f"{rs.root}: an order has no stress price"
        raise ValueError(msg)
    return pd.DataFrame(
        {
            "w": w,
            "gross": np.nan_to_num(held_pnl),
            "orders": n,
            "desk": n * order_cost_bp,
            "stress": np.where(n > 0, stress, 0.0),
            "ret": np.nan_to_num(rs.ret_fwd_bp.to_numpy()),
            "roll": rs.roll.to_numpy() & (w != 0),
        },
        index=rs.ret_bp.index,
    )


def window_of(d: dt.date) -> str:
    """Window of a decision date."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    msg = f"decision {d} outside the windows"
    raise ValueError(msg)


def periods(
    sim: pd.DataFrame, v: Variant, decisions: Sequence[dt.date], scored: range
) -> pd.DataFrame:
    """Aggregate the grid P&L into decision months [D_k, D_k+1) for the scored k.

    Orders at the last decision's mark (closing the last scored month) are charged to that month;
    every other unscored month must carry no orders.
    """
    dec = np.array(decisions, dtype="datetime64[D]")
    grid = np.array(sim.index, dtype="datetime64[D]")
    k = np.searchsorted(dec, grid, side="right") - 1
    agg = (
        sim.assign(k=k)
        .groupby("k")
        .agg(
            gross=("gross", "sum"),
            desk=("desk", "sum"),
            stress=("stress", "sum"),
            orders=("orders", "sum"),
            ret_sum=("ret", "sum"),
            roll=("roll", "any"),
        )
    )
    outside = [j for j in agg.index if j not in scored and j != scored.stop]
    if (agg.loc[outside, "orders"] != 0).any():
        msg = f"{v.name}: orders outside the scored months"
        raise AssertionError(msg)
    idx = list(scored)
    out = agg.loc[idx].copy()
    for col in ("desk", "stress", "orders"):
        out.loc[idx[-1], col] += agg.loc[scored.stop, col]
    days = [decisions[j] for j in idx]
    return out.reset_index(drop=True).assign(
        decision=days,
        next_decision=[decisions[j + 1] for j in idx],
        weight=v.t.w.to_numpy()[idx],
        z=v.t.z.to_numpy()[idx],
        status=v.t.status.to_numpy()[idx],
        tenor=v.t.tenor.to_numpy()[idx],
        bracketed=v.t.bracketed.to_numpy()[idx],
        net=lambda x: x["gross"] - x["desk"],
        net_stress=lambda x: x["gross"] - x["stress"],
        window=[window_of(d) for d in days],
        year=[d.year for d in days],
    )


# ------------------------------------------------------------------------------------ statistics
def nw_lag(n: int) -> int:
    """Pre-registered Newey-West lag: max(floor(4 (T/100)^(2/9)), 2)."""
    return max(math.floor(4 * (n / 100) ** (2 / 9)), 2)


def nw_t(x: np.ndarray) -> float:
    """Newey-West (Bartlett) t of the mean; NaN under 10 observations."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    lag = nw_lag(n)
    e = v - v.mean()
    s = float(e @ e) / n
    for j in range(1, lag + 1):
        s += 2 * (1 - j / (lag + 1)) * float(e[j:] @ e[:-j]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def concentration(x: np.ndarray, years: np.ndarray) -> dict[str, float]:
    """Best and worst month, mean without each, leave-one-year-out NW t range."""
    i_best, i_worst = int(np.argmax(x)), int(np.argmin(x))
    loyo = [nw_t(x[years != y]) for y in np.unique(years)]
    finite = [t for t in loyo if np.isfinite(t)]
    return {
        "best_bp": float(x[i_best]),
        "worst_bp": float(x[i_worst]),
        "mean_without_best_bp": float(np.delete(x, i_best).mean()),
        "mean_without_worst_bp": float(np.delete(x, i_worst).mean()),
        "loyo_nw_t_min": min(finite) if finite else math.nan,
        "loyo_nw_t_max": max(finite) if finite else math.nan,
    }


def summarize(p: pd.DataFrame, *, by_year: bool = True) -> dict[str, object]:
    """Headline statistics of one set of months (net at desk-v1, USD 3k DV01 per order)."""
    net, gross, ns = (p[c].to_numpy(dtype=float) for c in ("net", "gross", "net_stress"))
    if len(net) < 2:
        return {"months": len(net), "note": "fewer than 2 months"}
    m, sd = float(net.mean()), float(net.std(ddof=1))
    w = p["weight"].to_numpy(dtype=float)
    out: dict[str, object] = {
        "months": len(p),
        "status_counts": {str(k): int(c) for k, c in p["status"].value_counts().items()},
        "mean_abs_w": float(np.abs(w).mean()),
        "mean_w": float(w.mean()),
        "share_long": float((w > 0).mean()),
        "share_short": float((w < 0).mean()),
        "share_flat": float((w == 0).mean()),
        "share_at_cap": float((np.abs(w) >= 1).mean()),
        "sign_changes": int((np.sign(w[1:]) * np.sign(w[:-1]) < 0).sum()),
        "orders_per_month": float(p["orders"].mean()),
        "mean_gross_bp": float(gross.mean()),
        "nw_t_gross": nw_t(gross),
        "mean_net_bp": m,
        "nw_t_net": nw_t(net),
        "nw_lag": nw_lag(len(net)),
        "sd_net_bp": sd,
        "sharpe_annual_net": m / sd * math.sqrt(12) if sd > 0 else math.nan,
        "hit_rate_net": float((net > 0).mean()),
        "mean_net_stress_bp": float(ns.mean()),
        "nw_t_net_stress": nw_t(ns),
        "usd_per_month_3k": m * USD_PER_BP,
        **concentration(net, p["year"].to_numpy()),
    }
    if by_year:
        out["by_year"] = {
            str(y): {
                "months": len(g),
                "mean_net_bp": float(g["net"].mean()),
                "mean_gross_bp": float(g["gross"].mean()),
                "mean_w": float(g["weight"].mean()),
                "share_long": float((g["weight"] > 0).mean()),
            }
            for y, g in p.groupby("year")
        }
    return out


def per_window(p: pd.DataFrame) -> dict[str, dict[str, object]]:
    """``summarize`` per window (never pooled)."""
    return {w: summarize(p.loc[p["window"] == w]) for w in WINDOWS}


def num(d: Mapping[str, object], key: str) -> float:
    """A numeric field of a statistics dict, as float."""
    v = d[key]
    if not isinstance(v, int | float):
        msg = f"{key} is not numeric"
        raise TypeError(msg)
    return float(v)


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


def deflated_sharpe(x: np.ndarray, trial_srs: Sequence[float]) -> dict[str, float]:
    """Bailey and Lopez de Prado (2014) on per-month Sharpe across this study's candidates."""
    n, trials = len(x), len(trial_srs)
    sr = float(x.mean() / x.std(ddof=1))
    var = float(np.var(trial_srs, ddof=1))
    emc = 0.5772156649
    sr0 = math.sqrt(var) * (
        (1 - emc) * stats.norm.ppf(1 - 1 / trials) + emc * stats.norm.ppf(1 - 1 / (trials * math.e))
    )
    sk, ku = float(stats.skew(x)), float(stats.kurtosis(x, fisher=False))
    den = math.sqrt(max(1 - sk * sr + (ku - 1) / 4 * sr**2, 1e-12))
    return {
        "sr_month": sr,
        "sr0_month": sr0,
        "trials": trials,
        "dsr": float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den)),
    }


def corr(x: np.ndarray, y: np.ndarray) -> float | None:
    """Pearson correlation over pairs where both are finite; None when either is constant."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    ok = np.isfinite(x) & np.isfinite(y)
    if ok.sum() < 3 or np.std(x[ok]) == 0 or np.std(y[ok]) == 0:
        return None
    return float(np.corrcoef(x[ok], y[ok])[0, 1])


def difference(a: pd.DataFrame, b: pd.DataFrame) -> dict[str, dict[str, float | None]]:
    """Per window: mean and NW t of the monthly net difference a - b, and their correlation."""
    if a["decision"].tolist() != b["decision"].tolist():
        msg = "months differ between the two rules"
        raise AssertionError(msg)
    out = {}
    for w in WINDOWS:
        m = a["window"] == w
        d = (a.loc[m, "net"] - b.loc[m, "net"]).to_numpy()
        out[w] = {
            "months": len(d),
            "mean_bp": float(d.mean()),
            "nw_t": nw_t(d),
            "usd_per_month_3k": float(d.mean()) * USD_PER_BP,
            "corr_net": corr(a.loc[m, "net"].to_numpy(), b.loc[m, "net"].to_numpy()),
            "corr_weight": corr(a.loc[m, "weight"].to_numpy(), b.loc[m, "weight"].to_numpy()),
        }
    return out


def tenor_cuts(h1: pd.DataFrame) -> dict[str, object]:
    """Amendment 1: H1 on month ends whose chosen expiry is 8-45 days, and by tenor tercile.

    The tenor is that of the month end behind the target (a carried target keeps its source's
    tenor); flat months have none and are left out. Terciles split each window's months with a
    tenor into three groups of near-equal size by rank (ties broken by date).
    """
    out: dict[str, object] = {}
    for w in WINDOWS:
        p = h1.loc[(h1["window"] == w) & np.isfinite(h1["tenor"].to_numpy(dtype=float))]
        short = p.loc[p["tenor"] <= SHORT_TENOR_MAX]
        rank = p["tenor"].rank(method="first").to_numpy()
        group = np.ceil(rank * 3 / len(p)).astype(int)
        terc = {}
        for g in (1, 2, 3):
            q = p.loc[group == g]
            terc[f"tercile_{g}"] = {
                "tenor_days_min": float(q["tenor"].min()),
                "tenor_days_max": float(q["tenor"].max()),
                **summarize(q, by_year=False),
            }
        out[w] = {
            "months_with_tenor": len(p),
            "short_tenor_8_45": summarize(short, by_year=False),
            "longer_tenor_46_100": summarize(p.loc[p["tenor"] > SHORT_TENOR_MAX], by_year=False),
            "terciles": terc,
            "bracketed": summarize(p.loc[p["bracketed"]], by_year=False),
            "single_expiry": summarize(p.loc[~p["bracketed"].astype(bool)], by_year=False),
        }
    return out


# ----------------------------------------------------------------------------------- causality
def corrupt(inp: Inputs, cut: dt.date, rng: np.random.Generator) -> Inputs:
    """Inputs with every value not usable at 15:00 New York on ``cut`` replaced by noise.

    Bars starting at or after 15:00 New York on ``cut``; ES tail rows with ``available_at`` after
    that time (the three measures, their tenors and validity: a valid value may become missing).
    """
    cut_utc = decision_utc(cut)
    cut_naive = cut_utc.tz_localize(None).to_datetime64()
    bars = {}
    for r, fr in inp.bars.items():
        after = fr["ts"].to_numpy() >= cut_naive
        close = fr["close"].to_numpy().copy()
        close[after] = rng.uniform(50.0, 200.0, size=int(after.sum()))
        bars[r] = fr.assign(close=close)
    es = inp.es.copy()
    bad = (es["available_at"] > cut_utc).to_numpy()
    nb = int(bad.sum())
    for col, pre in MEASURES.values():
        vals = rng.lognormal(-6.0, 1.5, size=nb)
        vals[rng.uniform(size=nb) < 0.3] = np.nan
        es.loc[bad, col] = vals
        for side in ("low", "high"):
            es.loc[bad, f"{pre}_tenor_{side}_days"] = rng.integers(8, 101, size=nb)
    return Inputs(bars=bars, fronts=inp.fronts, es=es, calendar=inp.calendar)


def causality_check(inp: Inputs, ticks: TickBook, base: Pipeline) -> dict[str, object]:
    """Corrupt everything not usable at each decision; every earlier signal and weight must hold.

    Positive control: corrupting the LJV of the month end usable at a decision must change H1's z
    there, so the check can fail.
    """
    rng = np.random.default_rng(SEED)
    dec = base.decisions
    n_cmp = 0
    for cut in dec:
        new = run_pipeline(corrupt(inp, cut, rng), ticks)
        k = sum(1 for d in dec if d <= cut)
        if new.decisions[:k] != dec[:k]:
            msg = f"causality: decisions changed at cutoff {cut}"
            raise AssertionError(msg)
        for m in MEASURES:
            a = base.sig[m][["z", "sign", "tenor"]].to_numpy()[:k]
            b = new.sig[m][["z", "sign", "tenor"]].to_numpy()[:k]
            if not np.array_equal(a, b, equal_nan=True):
                msg = f"causality violated: {m} signals at cutoff {cut}"
                raise AssertionError(msg)
        for name, v in base.variants.items():
            nv = new.variants[name]
            if not np.array_equal(v.t.w.to_numpy()[:k], nv.t.w.to_numpy()[:k]):
                msg = f"causality violated: {name} weight at cutoff {cut}"
                raise AssertionError(msg)
            pv = v.path.loc[v.path.index <= cut].to_numpy()
            pn = nv.path.loc[nv.path.index <= cut].to_numpy()
            if not np.array_equal(pv, pn):
                msg = f"causality violated: {name} position path at cutoff {cut}"
                raise AssertionError(msg)
            n_cmp += k
    status = base.variants["H1"].t.status
    news = [d for d in dec if status[d] == "new"]
    controls = news[::12]
    for cut in controls:
        es = inp.es.copy()
        src = base.sig["ljv"].loc[cut, "source"]
        row = es.index[es["trade_date"] == src]
        es.loc[row, "ljv_30d"] = es.loc[row, "ljv_30d"] * 1.5
        z = measure_signals(es, [cut], "ljv")["z"].iloc[0]
        if z == base.sig["ljv"].loc[cut, "z"]:
            msg = f"positive control failed at {cut}"
            raise AssertionError(msg)
    return {
        "cutoffs": len(dec),
        "values_compared": n_cmp,
        "passed": True,
        "corrupted": "ZF and ZN bar closes from 15:00 NY on the cutoff; every ES tail row with "
        "available_at after 15:00 NY on the cutoff (LJV, ATM IV, skew, their tenors; 30% set "
        "missing)",
        "compared": "z, median sign and tenor of LJV, ATM IV and skew; every variant's decision "
        "weight and grid position path, at every decision and session on or before the cutoff",
        "positive_control_cutoffs": len(controls),
        "positive_control": "scaling the LJV of the month end usable at the decision changes H1's "
        "z there: passed",
    }


# ------------------------------------------------------------------------------------ reporting
def diagnostics(per: Mapping[str, pd.DataFrame], pipe: Pipeline) -> dict[str, object]:
    """Registered diagnostics that the extract supports, plus descriptive links (not tests)."""
    h1, atm, skew = per["H1"], per["B_atm_iv"], per["S3_skew"]
    out: dict[str, object] = {
        "not_computable": {
            "corr_w_vs_xmom1_12m_es_sign": "the extract has no ES futures returns",
            "corr_w_vs_cycle1_z": "the extract has no core CPI (CYCLE-1's input)",
            "trailing_63_session_es_zn_correlation_by_year": "the extract has no ES futures "
            "returns",
        }
    }
    for w in WINDOWS:
        m = (h1["window"] == w).to_numpy()
        hw = h1.loc[m]
        new = (hw["status"] == "new").to_numpy()
        za = pipe.sig["atm"]["z"].reindex(hw["decision"]).to_numpy()
        zl = pipe.sig["ljv"]["z"].reindex(hw["decision"]).to_numpy()
        out[w] = {
            "corr_z_ljv_vs_next_month_zn_return": corr(
                hw["z"].to_numpy()[new], hw["ret_sum"].to_numpy()[new]
            ),
            "corr_w_h1_vs_next_month_zn_return": corr(
                hw["weight"].to_numpy(), hw["ret_sum"].to_numpy()
            ),
            "corr_z_ljv_vs_z_atm_iv": corr(zl, za),
            "corr_w_h1_vs_w_atm_iv": corr(hw["weight"].to_numpy(), atm.loc[m, "weight"].to_numpy()),
            "corr_w_h1_vs_w_skew": corr(hw["weight"].to_numpy(), skew.loc[m, "weight"].to_numpy()),
            "corr_z_ljv_vs_chosen_tenor": corr(zl, hw["tenor"].to_numpy()),
            "mean_z_ljv_new_months": float(np.nanmean(hw["z"].to_numpy()[new])),
            "sd_z_ljv_new_months": float(np.nanstd(hw["z"].to_numpy()[new], ddof=1)),
            "share_abs_z_above_1": float((np.abs(hw["z"].to_numpy()[new]) > 1).mean()),
            "share_bracketed_source": float(hw["bracketed"].astype(bool).mean()),
        }
    return out


def secondary_tests(per: Mapping[str, pd.DataFrame]) -> dict[str, object]:
    """Development-only tests: one-sided NW p of mean net > 0; Holm across the registered family.

    S5 cannot be run (no ES returns in the extract). The primary Holm keeps the registered family
    of five with S5 at p = 1; Holm over the four run tests is shown beside it.
    """
    tests: dict[str, dict[str, object]] = {}
    for name in SECONDARY[:4]:
        p = per[name]
        s = summarize(p.loc[p["window"] == "development"])
        s["p_one_sided"] = float(1 - stats.norm.cdf(num(s, "nw_t_net")))
        tests[name] = s
    tests["S5_safehaven"] = {
        "status": "failed",
        "reason": "not run: the extract provides no ES futures returns for the trailing "
        "63-session ES-ZN correlation (never fetched)",
        "p_one_sided": 1.0,
    }
    adj5 = holm([num(v, "p_one_sided") for v in tests.values()])
    adj4 = holm([num(tests[n], "p_one_sided") for n in SECONDARY[:4]])
    for (name, v), a in zip(tests.items(), adj5, strict=True):
        v["holm_p_family5"] = a
        if name != "S5_safehaven":
            v["holm_p_run4"] = adj4[SECONDARY.index(name)]
            v["pass_holm_5pct"] = bool(a < 0.05 and num(v, "mean_net_bp") > 0)
    return {"family_size_registered": 5, "tests_run": 4, "tests": tests}


NOTES: Final = {
    "H1": "clip(z) units of ZN, z = LJV vs earlier valid month ends; desk net at 3k per order",
    "S1_zf": "ZF instead of ZN (D = 4.1), same LJV z",
    "S2_noeom": "hold from the first to the fourth-last session of the month (no EOM-1 overlap)",
    "S3_skew": "z of the 25-delta put skew at 30 days instead of LJV",
    "S4_sign": "w = +1 if LJV above the median of earlier valid month ends, else -1",
    "B_always_long": "benchmark, not a test: always long ZN one unit, rolls only",
    "B_atm_iv": "benchmark, not a test: the same rule on ATM implied volatility at 30 days",
}


def trial_rows(
    per: Mapping[str, pd.DataFrame], variants: Mapping[str, Variant], code: str
) -> list[dict[str, object]]:
    """One record per evaluated candidate, window and metric (``trials.jsonl``)."""
    rows: list[dict[str, object]] = []
    base = {"run_id": RUN_ID, "cost_id": COST_ID, "code": code}
    for name, p in per.items():
        wins = ("development",) if name.startswith("S") else tuple(WINDOWS)
        for w in wins:
            x = p.loc[p["window"] == w, "net"].to_numpy()
            for metric, value, unit in (
                ("net_bp_per_month", float(x.mean()), "bp"),
                ("nw_t", nw_t(x), "t"),
            ):
                rows.append(
                    {
                        "candidate_id": variants[name].candidate_id,
                        **base,
                        "sample": w,
                        "metric": metric,
                        "value": value,
                        "unit": unit,
                        "n_obs": len(x),
                        "status": "ok",
                        "note": NOTES[name],
                    }
                )
    for metric, unit in (("net_bp_per_month", "bp"), ("nw_t", "t")):
        rows.append(
            {
                "candidate_id": "TAIL-1/S5/safehaven",
                **base,
                "sample": "development",
                "metric": metric,
                "value": None,
                "unit": unit,
                "n_obs": 0,
                "status": "failed",
                "note": "not run: no ES futures returns in the extract (never fetched)",
            }
        )
    return rows


def month_table(per: Mapping[str, pd.DataFrame]) -> list[dict[str, object]]:
    """Monthly H1 table: dates, z, positions, tenors, derived returns only (no levels or prices)."""
    h1 = per["H1"]
    t = pd.DataFrame(
        {
            "decision": h1["decision"].astype("str"),
            "next_decision": h1["next_decision"].astype("str"),
            "window": h1["window"],
            "status": h1["status"],
            "z": h1["z"].round(3),
            "w": h1["weight"].round(3),
            "tenor_days": h1["tenor"],
            "bracketed": h1["bracketed"],
            "roll_in_month": h1["roll"],
            "h1_gross_bp": h1["gross"].round(3),
            "h1_net_bp": h1["net"].round(3),
            "h1_net_stress_bp": h1["net_stress"].round(3),
        }
    )
    t["atm_iv_w"] = per["B_atm_iv"]["weight"].round(3).to_numpy()
    t["skew_w"] = per["S3_skew"]["weight"].round(3).to_numpy()
    t["sign_w"] = per["S4_sign"]["weight"].round(3).to_numpy()
    for name in ("B_always_long", "B_atm_iv", "S1_zf", "S2_noeom", "S3_skew", "S4_sign"):
        t[f"{name}_net_bp"] = per[name]["net"].round(3).to_numpy()
    return t.to_dict(orient="records")


def compounding_gap(rs: RootSeries, al: pd.DataFrame, marks: pd.DataFrame) -> dict[str, float]:
    """Always-long months without a roll: compounded month return minus sum of daily returns."""
    close: dict[tuple[dt.date, str], float] = marks["close"].to_dict()
    gaps = []
    for d0, d1, roll, gross in zip(
        al["decision"], al["next_decision"], al["roll"], al["gross"], strict=True
    ):
        if not roll:
            c = rs.held[d0]
            ret = 1e4 * (close[d1, c] / close[d0, c] - 1) / DURATION[rs.root]
            gaps.append(ret - gross)
    g = np.array(gaps)
    return {"months": len(g), "mean": float(g.mean()), "max_abs": float(np.abs(g).max())}


def data_checks(pipe: Pipeline, per: Mapping[str, pd.DataFrame], inp: Inputs) -> dict[str, object]:
    """Month identity, listed exclusions, rolls, marks and ES tail coverage."""
    zn = pipe.series["ZN"]
    dec = pipe.decisions
    cal_months = sorted({pd.Period(d, freq="M") for d in inp.calendar})
    h1 = per["H1"]
    burn = [str(d) for d in dec[: pipe.scored.start]]
    last = [str(dec[-1])]
    n_dev = int((h1["window"] == "development").sum())
    n_val = int((h1["window"] == "validation").sum())
    if len(cal_months) != len(dec) or len(dec) != len(burn) + n_dev + n_val + len(last):
        msg = "a month was dropped silently"
        raise AssertionError(msg)
    cal_first: dict[pd.Period, dt.date] = {}
    for d in inp.calendar:
        cal_first.setdefault(pd.Period(d, freq="M"), d)
    differ = [str(d) for d in dec if cal_first[pd.Period(d, freq="M")] != d]
    mins = zn.minute.reindex(dec).to_numpy()
    es = inp.es
    validity = {}
    for w, (a, b) in WINDOWS.items():
        src_months = [pd.Period(d, freq="M") - 1 for d in h1.loc[h1["window"] == w, "decision"]]
        sub = es.loc[[pd.Period(d, freq="M") in set(src_months) for d in es["trade_date"]]]
        validity[w] = {
            "source_month_ends": len(sub),
            **{
                f"valid_{m}": int(np.isfinite(sub[col].to_numpy(dtype=float)).sum())
                for m, (col, _) in MEASURES.items()
            },
            "decision_dates": f"{a}..{b}",
        }
    comp = compounding_gap(zn, per["B_always_long"], marks_of(inp.bars["ZN"]))
    return {
        "month_identity": f"{len(cal_months)} calendar months 2010-06..2022-12 = {len(burn)} "
        f"burn-in + {n_dev} development + {n_val} validation + {len(last)} listed",
        "months_listed": {
            "burn_in_fewer_than_12_earlier_valid_month_ends": burn,
            "last_decision_no_next_15_00_mark_in_extract": last,
        },
        "decisions_not_first_calendar_session": differ,
        "decision_marks_not_14_59": [
            str(d) for d, m in zip(dec, mins, strict=True) if m != MARK_LAST_MINUTE
        ],
        "sessions_without_mark": {r: len(pipe.series[r].no_mark) for r in ROOTS},
        "returns_spanning_an_unmarked_session": {
            r: int((pipe.series[r].span > 1).sum()) for r in ROOTS
        },
        "returns_missing_inside_grid": {
            r: int(pipe.series[r].ret_bp.iloc[1:].isna().sum()) for r in ROOTS
        },
        "rolls": {r: int(pipe.series[r].roll.sum()) for r in ROOTS},
        "months_with_a_roll_h1": int(h1["roll"].sum()),
        "es_tail_rows": len(es),
        "es_tail_validity_of_scored_source_month_ends": validity,
        "es_available_hours_after_valuation": sorted(
            {float(x) for x in (es["available_at"] - es["valuation_at"]).dt.total_seconds() / 3600}
        ),
        "monthly_sum_of_daily_vs_compounded_no_roll_months_bp": comp,
        "ticks_used_32nds_zn": sorted({round(float(t) * 32, 4) for t in zn.tick.dropna()}),
        "ticks_used_32nds_zf": sorted(
            {round(float(t) * 32, 4) for t in pipe.series["ZF"].tick.dropna()}
        ),
    }


def kill_criteria(rep: Mapping[str, Mapping[str, object]]) -> dict[str, object]:
    """Pre-registered kill criteria 1-2 (3 is procedural)."""
    dv, va = rep["development"], rep["validation"]
    k1 = not (num(dv, "mean_net_bp") <= 0 or num(dv, "nw_t_net") < 1.5)
    k2 = num(va, "mean_net_bp") > 0
    return {
        "1_development": {
            "rule": "mean monthly net <= 0 or NW t < 1.5 -> reject",
            "mean_net_bp": dv["mean_net_bp"],
            "nw_t": dv["nw_t_net"],
            "verdict": "pass" if k1 else "reject",
        },
        "2_validation": {
            "rule": "mean monthly net <= 0 -> reject",
            "mean_net_bp": va["mean_net_bp"],
            "nw_t": va["nw_t_net"],
            "verdict": "pass" if k2 else "reject",
        },
        "3_l1_to_l2": "only if 1 and 2 pass: Grok and Antigravity blind studies, then one holdout",
        "overall": "pass development and validation (L1 -> L2)" if k1 and k2 else "reject",
    }


# ---------------------------------------------------------------------------------------- main
def clean(x: object) -> object:
    """JSON-safe copy: numpy scalars to Python, NaN and infinities to None, dates to ISO text."""
    match x:
        case dict():
            out: object = {str(k): clean(v) for k, v in x.items()}
        case list() | tuple():
            out = [clean(v) for v in x]
        case np.bool_() | np.integer():
            out = x.item()
        case float() | np.floating():
            out = float(x) if math.isfinite(x) else None
        case dt.date():
            out = x.isoformat()
        case _:
            out = x
    return out


def main() -> None:
    """Run the study and write results.json and trials.jsonl."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    calendar = sorted(tail1.sessions()["session_date"].tolist())
    prepared = {r: prepare_bars(r) for r in ROOTS}
    inp = Inputs(
        bars={r: b[0] for r, b in prepared.items()},
        fronts={r: b[1] for r, b in prepared.items()},
        es=load_es(),
        calendar=calendar,
    )
    ids = {int(i) for b in inp.bars.values() for i in b["instrument_id"].unique()}
    ticks = load_ticks(ids)
    table = desk_cost.load(tail1.study_dir() / "desk_cost.toml")
    cost = {r: table[r].order_cost_bp(SIZE_K) for r in ROOTS}  # never written out
    pipe = run_pipeline(inp, ticks)
    per = {
        name: periods(
            simulate(pipe.series[v.root], v.path, cost[v.root]), v, pipe.decisions, pipe.scored
        )
        for name, v in pipe.variants.items()
    }
    rep = per_window(per["H1"])
    sec = secondary_tests(per)
    dev = {n: p.loc[p["window"] == "development", "net"].to_numpy() for n, p in per.items()}
    trial_srs = [float(x.mean() / x.std(ddof=1)) for x in dev.values()]
    results = {
        "study": "TAIL-1",
        "researcher": "claude",
        "round": 1,
        "run_id": RUN_ID,
        "code_sha256": code,
        "cost_id": COST_ID,
        "stress_cost_id": "tick-v1",
        "units": "per month: yield bp per unit (one unit = USD 3k DV01; x 3,000 = USD); net = "
        "gross - desk-v1 cost at USD 3k DV01 per order",
        "h1": rep,
        "h1_tenor_cuts_amendment_1": tenor_cuts(per["H1"]),
        "benchmark_always_long": per_window(per["B_always_long"]),
        "benchmark_atm_iv": per_window(per["B_atm_iv"]),
        "h1_minus_atm_iv": difference(per["H1"], per["B_atm_iv"]),
        "h1_minus_always_long": difference(per["H1"], per["B_always_long"]),
        "diagnostics": diagnostics(per, pipe),
        "secondary_development": sec,
        "deflated_sharpe_h1_development": deflated_sharpe(dev["H1"], trial_srs),
        "kill_criteria": kill_criteria(rep),
        "n_variants_evaluated": len(per),
        "n_variants_registered_not_run": 1,
        "causality_check": causality_check(inp, ticks, pipe),
        "data_checks": data_checks(pipe, per, inp),
        "months": month_table(per),
    }
    (HERE / "results.json").write_text(json.dumps(clean(results), indent=1, allow_nan=False) + "\n")
    rows = trial_rows(per, pipe.variants, code)
    (HERE / "trials.jsonl").write_text(
        "".join(json.dumps(clean(r), allow_nan=False) + "\n" for r in rows)
    )
    keys = ("months", "mean_abs_w", "share_long", "share_short", "mean_gross_bp", "mean_net_bp")
    bench = {b: per_window(per[b]) for b in ("B_always_long", "B_atm_iv")}
    tests = sec["tests"]
    if not isinstance(tests, dict):
        msg = "secondary tests missing"
        raise TypeError(msg)
    brief = {
        "h1": {w: {k: rep[w][k] for k in (*keys, "nw_t_net")} for w in WINDOWS},
        "benchmarks": {
            b: {w: (s[w]["mean_net_bp"], s[w]["nw_t_net"]) for w in WINDOWS}
            for b, s in bench.items()
        },
        "minus_atm_iv": difference(per["H1"], per["B_atm_iv"]),
        "kill": kill_criteria(rep)["overall"],
        "secondary": {
            k: (v.get("mean_net_bp"), v.get("nw_t_net"), v["holm_p_family5"])
            for k, v in tests.items()
        },
    }
    print(json.dumps(brief, indent=1, default=float))


if __name__ == "__main__":
    main()
