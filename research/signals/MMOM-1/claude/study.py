"""MMOM-1 round 1 (Claude): cross-tenor (maturity) momentum on ZT, ZF, ZN, ZB and UB futures.

Implements ``research/signals/MMOM-1/README.md`` (the pre-registration) as the brief
``research/briefs/signal_mmom1_study.md`` asks: the ZN session grid G and 15:00 New York C1 marks,
the chained yield-equivalent index X_k with carried values at unmarked sessions, roll marks with one
contract per return step, H1 (Durham's raw-return ranking over grid sessions i-252..i-21), the
turnover-based desk cost at USD 3k DV01 per order (``desk-v1``) and the ``tick-v1`` stress,
statistics by exit window, benchmarks (a)-(e), the diagnostics, the six secondary tests with Holm,
kill criteria 1-7, the deflated Sharpe, and three causality self-checks.

Run from the worktree root::

    USTALPHA_DATA_DIR=<extract> uv run --locked python research/signals/MMOM-1/claude/study.py

Writes ``results.json``, ``months.csv`` and ``trials.jsonl`` next to this file. Deterministic (fixed
seeds). No raw price or volume is written; the desk's cost per order is never written or printed.
Units: ``_bp`` yield bp per unit of USD 3k DV01 (P&L), ``_pbps`` price bps (H1 scores).
"""

import datetime as dt
import hashlib
import json
import logging
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar
from pandas.tseries.offsets import CustomBusinessDay
from scipy import stats as sps

from ustalpha.data.gsw import zero_yield
from ustalpha.eval import desk_cost
from ustalpha.studies import mmom1

log = logging.getLogger("mmom1.claude")

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
ROOTS: tuple[str, ...] = ("ZT", "ZF", "ZN", "ZB", "UB")
NR = len(ROOTS)
RIX = {r: k for k, r in enumerate(ROOTS)}
DUR = np.array([1.9, 4.1, 6.3, 13.5, 18.5])  # pre-registration definition 2
POINT_USD = np.array([2000.0, 1000.0, 1000.0, 1000.0, 1000.0])  # USD per point (tick-v1)
FEE_USD = 2.50  # per contract per round trip (tick-v1)
CARRY_MAT = np.array([1.9, 4.2, 7.0, 17.0, 25.0])  # years, benchmark (d)
CARRY_H = 1.0 / 12.0
UNIT_USD = 3000.0  # USD per yield bp per unit (USD 3k DV01)
DECISION_K = 3.0
MARK_MINUTE = 14 * 60 + 59
FIRST_FALLBACK_MINUTE = 14 * 60
LOOKBACK, SKIP, HALF_YEAR = 252, 21, 126
DECISION_RANK = 10
DEV_END = dt.date(2018, 12, 31)
VAL_START, VAL_END = dt.date(2019, 1, 1), dt.date(2022, 12, 31)
FOMC_KINDS = ("statement", "unscheduled_statement")
RUN_ID = "claude-r1-20261205"
COST_ID = "desk-v1"
SEED = 20261205
WINDOWS = ("development", "validation")

type FloatArr = npt.NDArray[np.float64]


# --------------------------------------------------------------------------------------------
# Marks and the session grid
# --------------------------------------------------------------------------------------------


def load_bars(root: str) -> pd.DataFrame:
    """All 1-minute bars of ``root`` with price-independent timing columns.

    Returns columns ``ts_ns`` (bar start, UTC ns), ``session`` (CME session date), ``sym``,
    ``iid``, ``close`` (contract points), ``is_front``, ``minute`` (New York minute of day of the
    bar start) and ``same_day`` (the bar's New York date equals its session date).
    """
    b = mmom1.bars_1m(root)
    ny = b["ts"].dt.tz_convert(NY)
    session = pd.to_datetime(b["session_date"].astype(str)).dt.date
    return pd.DataFrame(
        {
            "ts_ns": b["ts"].astype("int64").to_numpy(),
            "session": session.to_numpy(),
            "sym": b["symbol"].astype(str).to_numpy(),
            "iid": b["instrument_id"].astype("int64").to_numpy(),
            "close": b["close"].astype(float).to_numpy(),
            "is_front": b["is_front"].to_numpy(),
            "minute": (ny.dt.hour * 60 + ny.dt.minute).astype("int16").to_numpy(),
            "same_day": (ny.dt.date == session).to_numpy(),
        }
    )


def marks_from_bars(bars: pd.DataFrame) -> pd.DataFrame:
    """C1 marks of every contract and session (PROCESS.md 2b; pre-registration definition 1).

    The close of the bar starting 14:59 New York; fallback, the close of the last bar starting
    14:00-14:58 of the same session and contract. Uses only bars that close by 15:00 New York.
    Returns columns ``session``, ``sym``, ``iid``, ``close``, ``fallback``.
    """
    w = bars.loc[
        bars["same_day"]
        & (bars["minute"] >= FIRST_FALLBACK_MINUTE)
        & (bars["minute"] <= MARK_MINUTE),
        ["ts_ns", "session", "sym", "iid", "close", "minute"],
    ].sort_values("ts_ns", kind="stable")
    g = w.groupby(["session", "sym"], sort=True).agg(
        close=("close", "last"),
        minute=("minute", "last"),
        iid=("iid", "last"),
        n_iid=("iid", "nunique"),
    )
    if (g["n_iid"] > 1).any():
        msg = "a symbol maps to two instrument ids inside one session"
        raise ValueError(msg)
    return (
        g.assign(fallback=g["minute"] != MARK_MINUTE)
        .drop(columns=["minute", "n_iid"])
        .reset_index()
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class RollMark:
    """One roll of one root: the grid index of the roll mark R and the two contracts."""

    j: int  # grid index of R
    switch: dt.date  # session on which the extract's front switches
    old: str
    new: str


@dataclass(frozen=True, slots=True, kw_only=True)
class RootPath:
    """One root on the grid: held contract, marks, the chained index X and its rolls."""

    held: list[str]  # contract held at each grid session (steps ending there use it)
    mark: list[float]  # C1 mark of the held contract (NaN when unmarked)
    fallback: npt.NDArray[np.bool_]
    x: FloatArr  # chained yield-equivalent index, yield bp, carried at unmarked sessions
    first_j: int  # grid index of the first C1 mark
    rolls: list[RollMark]
    new_mark_at_roll: dict[int, float]  # new contract's mark at each roll mark
    iid: list[int]  # instrument id of the held contract (from its marks; -1 before any mark)
    new_iid_at_roll: dict[int, int]
    n_steps: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Panel:
    """Everything the rules need: the grid, five root paths, decisions and the stress ticks."""

    grid: list[dt.date]
    paths: dict[str, RootPath]
    x: FloatArr  # (n_grid, 5)
    dec: npt.NDArray[np.int64]  # grid indices of the decision sessions
    ticks: dict[tuple[str, dt.date], float] = field(default_factory=dict)


def front_by_session(rolls: pd.DataFrame, root: str) -> pd.Series:
    """The extract's front contract symbol of ``root`` by session (``rolls()``)."""
    r = rolls.loc[rolls["root"] == root].sort_values("session_date")
    return pd.Series(
        r["front_symbol"].astype(str).to_numpy(),
        index=pd.to_datetime(r["session_date"]).dt.date.to_numpy(),
    )


def session_grid(zn_marks: pd.DataFrame, zn_front: pd.Series) -> list[dt.date]:
    """Grid G: sessions on which the ZN contract that is front has a C1 mark."""
    have = set(zip(zn_marks["session"], zn_marks["sym"], strict=True))
    return [s for s, c in zip(zn_front.index, zn_front.to_numpy(), strict=True) if (s, c) in have]


def roll_marks(
    grid: list[dt.date], front: pd.Series, have: set[tuple[dt.date, str]]
) -> list[RollMark]:
    """Roll marks (definition 3): last grid session before each front switch with both marks."""
    out: list[RollMark] = []
    sessions = list(front.index)
    syms = list(front.to_numpy())
    grid_arr = np.array(grid, dtype=object)
    lower = sessions[0]
    for a, b in zip(range(len(sessions) - 1), range(1, len(sessions)), strict=True):
        if syms[a] == syms[b]:
            continue
        old, new, switch = syms[a], syms[b], sessions[b]
        cand = [
            j
            for j in np.flatnonzero((grid_arr < switch) & (grid_arr >= lower))
            if (grid[j], old) in have and (grid[j], new) in have and (not out or j > out[-1].j)
        ]
        if not cand:
            msg = f"no roll mark for {old}->{new} before {switch}"
            raise ValueError(msg)
        out.append(RollMark(j=int(cand[-1]), switch=switch, old=old, new=new))
        lower = switch
    return out


def held_contracts(n: int, first_front: str, rolls: Sequence[RollMark]) -> list[str]:
    """Contract held at each grid index: steps ending at or before a roll mark use the old one."""
    held: list[str] = []
    seg = 0
    for j in range(n):
        while seg < len(rolls) and j > rolls[seg].j:
            seg += 1
        held.append(first_front if seg == 0 else rolls[seg - 1].new)
    return held


def root_path(grid: list[dt.date], marks: pd.DataFrame, front: pd.Series, d: float) -> RootPath:
    """The chained index X of one root on the grid (definition 4), one contract per step."""
    have_map = {
        (s, c): (p, fb, i)
        for s, c, p, fb, i in zip(
            marks["session"],
            marks["sym"],
            marks["close"],
            marks["fallback"],
            marks["iid"],
            strict=True,
        )
    }
    rolls = roll_marks(grid, front, set(have_map))
    n = len(grid)
    held = held_contracts(n, str(front.iloc[0]), rolls)
    roll_at = {r.j: r for r in rolls}
    x = np.full(n, np.nan)
    mark = [math.nan] * n
    fallback = np.zeros(n, dtype=bool)
    base_p: float | None = None
    base_c: str | None = None
    xv = math.nan
    first_j = -1
    n_steps = 0
    new_at_roll: dict[int, float] = {}
    iid = [-1] * n
    new_iid: dict[int, int] = {}
    cur_iid = -1
    for j, s in enumerate(grid):
        c = held[j]
        hit = have_map.get((s, c))
        if hit is not None:
            p, fb = float(hit[0]), bool(hit[1])
            mark[j], fallback[j] = p, fb
            if base_c == c and cur_iid not in {-1, int(hit[2])}:
                msg = f"{c} changes instrument id inside one contract segment at {s}"
                raise AssertionError(msg)
            cur_iid = int(hit[2])
            if base_p is None:
                xv, first_j = 0.0, j
            else:
                if base_c != c:
                    msg = f"step would span {base_c} -> {c} at {s}"
                    raise AssertionError(msg)
                xv += 1e4 * (p - base_p) / base_p / d
                n_steps += 1
            base_p, base_c = p, c
        x[j] = xv
        iid[j] = cur_iid
        if j in roll_at:
            r = roll_at[j]
            if r.old != c or hit is None:
                msg = f"roll mark {s} inconsistent with held contract"
                raise AssertionError(msg)
            base_p, base_c = float(have_map[(s, r.new)][0]), r.new
            cur_iid = int(have_map[(s, r.new)][2])
            new_at_roll[j], new_iid[j] = base_p, cur_iid
    return RootPath(
        held=held,
        mark=mark,
        fallback=fallback,
        x=x,
        first_j=first_j,
        rolls=rolls,
        new_mark_at_roll=new_at_roll,
        iid=iid,
        new_iid_at_roll=new_iid,
        n_steps=n_steps,
    )


def decision_indices(grid: list[dt.date]) -> npt.NDArray[np.int64]:
    """Grid indices of the 10th grid session of each month with index >= 252 (definition 5)."""
    months = pd.Series([(s.year, s.month) for s in grid])
    rank = months.groupby(months).cumcount() + 1
    idx = np.flatnonzero((rank.to_numpy() == DECISION_RANK) & (np.arange(len(grid)) >= LOOKBACK))
    return idx.astype(np.int64)


def build_panel(bars: Mapping[str, pd.DataFrame], rolls: pd.DataFrame) -> Panel:
    """The grid, the five root paths and the decisions, from raw bars and the roll table."""
    marks = {r: marks_from_bars(bars[r]) for r in ROOTS}
    fronts = {r: front_by_session(rolls, r) for r in ROOTS}
    grid = session_grid(marks["ZN"], fronts["ZN"])
    paths = {r: root_path(grid, marks[r], fronts[r], float(DUR[RIX[r]])) for r in ROOTS}
    x = np.column_stack([paths[r].x for r in ROOTS])
    return Panel(grid=grid, paths=paths, x=x, dec=decision_indices(grid))


# --------------------------------------------------------------------------------------------
# Signals and weights
# --------------------------------------------------------------------------------------------


def eligible(panel: Panel, i: int, roots: Sequence[str] = ROOTS) -> npt.NDArray[np.bool_]:
    """Roots whose first C1 mark is at or before G[i-252] (definition 5)."""
    return np.array([r in roots and 0 <= panel.paths[r].first_j <= i - LOOKBACK for r in ROOTS])


def linear_weights(score: FloatArr, ok: npt.NDArray[np.bool_]) -> FloatArr:
    """Definition 7: w = 2 s / sum|s| with s = score - cross-sectional mean (eligible roots)."""
    w = np.zeros(NR)
    if ok.sum() < 3:
        return w
    s = score[ok] - score[ok].mean()
    tot = np.abs(s).sum()
    if tot > 0:
        w[ok] = 2.0 * s / tot
    return w


def top_bottom_weights(score: FloatArr, ok: npt.NDArray[np.bool_]) -> FloatArr:
    """Secondary 6: +1 unit in the highest score, -1 in the lowest (eligible roots)."""
    w = np.zeros(NR)
    if ok.sum() < 3:
        return w
    idx = np.flatnonzero(ok)
    sc = score[idx]
    if np.ptp(sc) == 0:
        return w
    w[idx[int(np.argmax(sc))]] = 1.0
    w[idx[int(np.argmin(sc))]] = -1.0
    return w


def raw_score(panel: Panel, i: int, start: int, end: int) -> FloatArr:
    """D_k (X_k(G[i-end]) - X_k(G[i-start])): summed one-step price returns, price bps."""
    out: FloatArr = DUR * (panel.x[i - end] - panel.x[i - start])
    return out


def ex_fomc_score(panel: Panel, i: int, fomc: set[dt.date]) -> FloatArr:
    """Secondary 5: H1's raw score with steps ending on FOMC statement sessions set to zero."""
    lo, hi = i - LOOKBACK, i - SKIP
    dx = np.diff(panel.x[lo : hi + 1], axis=0)  # steps ending at G[lo+1..hi]
    keep = np.array([panel.grid[j] not in fomc for j in range(lo + 1, hi + 1)])
    return DUR * np.nansum(dx[keep], axis=0)


type ScoreFn = Callable[[Panel, int], tuple[FloatArr, FloatArr]]


def h1_weights(panel: Panel, i: int) -> tuple[FloatArr, FloatArr]:
    """H1: raw-return ranking over grid sessions i-252..i-21; returns (score s_k, w_k)."""
    ok = eligible(panel, i)
    r = raw_score(panel, i, LOOKBACK, SKIP)
    return _rel(r, ok), linear_weights(r, ok)


def _rel(score: FloatArr, ok: npt.NDArray[np.bool_]) -> FloatArr:
    out = np.full(NR, np.nan)
    out[ok] = score[ok] - score[ok].mean()
    return out


def rule_weights(panel: Panel, fomc: set[dt.date]) -> dict[str, tuple[FloatArr, FloatArr]]:
    """Scores and weights of H1 and secondaries S1-S6 at every decision: name -> (S, W)."""
    out: dict[str, tuple[list[FloatArr], list[FloatArr]]] = {
        k: ([], []) for k in ("H1", "S1", "S2", "S3", "S4", "S5", "S6")
    }
    no_ub = tuple(r for r in ROOTS if r != "UB")
    for i in panel.dec:
        ok = eligible(panel, int(i))
        ok4 = eligible(panel, int(i), no_ub)
        h1 = raw_score(panel, int(i), LOOKBACK, SKIP)
        cases = {
            "H1": (h1, ok, linear_weights),
            "S1": (raw_score(panel, int(i), SKIP, 0), ok, linear_weights),
            "S2": (raw_score(panel, int(i), HALF_YEAR, SKIP), ok, linear_weights),
            "S3": (h1, ok4, linear_weights),
            "S4": (h1 / DUR, ok, linear_weights),
            "S5": (ex_fomc_score(panel, int(i), fomc), ok, linear_weights),
            "S6": (h1, ok, top_bottom_weights),
        }
        for k, (sc, el, fn) in cases.items():
            out[k][0].append(_rel(sc, el))
            out[k][1].append(fn(sc, el))
    return {k: (np.array(s), np.array(w)) for k, (s, w) in out.items()}


# --------------------------------------------------------------------------------------------
# Benchmarks (d) and (e): GSW carry, prior curve rules
# --------------------------------------------------------------------------------------------


def decision_utc(day: dt.date) -> pd.Timestamp:
    """15:00 New York on ``day`` as a UTC timestamp."""
    return pd.Timestamp(dt.datetime(day.year, day.month, day.day, 15, 0, tzinfo=NY)).tz_convert(
        "UTC"
    )


def effr_usable_from(dates: pd.Series) -> pd.Series:
    """EFFR of date d is usable from the next New York business day (federal holidays)."""
    bday = CustomBusinessDay(calendar=USFederalHolidayCalendar())
    return pd.Series(
        [(d + bday).date() for d in pd.to_datetime(dates)], index=dates.index, dtype=object
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class CarryInputs:
    """GSW rows and EFFR with their usable-from times."""

    gsw: pd.DataFrame  # BETA0..TAU2, date, available_at (UTC)
    effr: pd.DataFrame  # date, effr, usable (date)


def carry_inputs(gsw: pd.DataFrame, effr: pd.DataFrame) -> CarryInputs:
    """Prepare the curve inputs (no value is used before its usable time)."""
    g = gsw.dropna(subset=["BETA0", "BETA1", "BETA2", "TAU1"]).sort_values(
        "date", ignore_index=True
    )
    e = effr.dropna(subset=["effr"]).sort_values("date", ignore_index=True)
    return CarryInputs(gsw=g, effr=e.assign(usable=effr_usable_from(e["date"])))


@dataclass(frozen=True, slots=True, kw_only=True)
class CarryAt:
    """Carry per root at one decision and the rows it used."""

    carry_bp: FloatArr
    gsw_date: pd.Timestamp
    gsw_available_at: pd.Timestamp
    effr_date: pd.Timestamp
    effr_usable: dt.date


def carry_at(ci: CarryInputs, day: dt.date) -> CarryAt:
    """CARRY-1 definition 1 at 15:00 New York on ``day``: one-month carry per DV01, yield bp."""
    t = decision_utc(day)
    g = ci.gsw.loc[ci.gsw["available_at"] <= t]
    e = ci.effr.loc[ci.effr["usable"] <= day]
    if g.empty or e.empty:
        msg = f"no usable GSW or EFFR at {day}"
        raise ValueError(msg)
    row = g.iloc[[-1]]
    er = e.iloc[-1]
    r = float(er["effr"])
    y = {m: float(zero_yield(row, m).iloc[0]) for m in (*CARRY_MAT, *(CARRY_MAT - CARRY_H))}
    c = np.array(
        [
            100.0 * (CARRY_H * (y[m] - r) + (m - CARRY_H) * (y[m] - y[m - CARRY_H])) / m
            for m in CARRY_MAT
        ]
    )
    return CarryAt(
        carry_bp=c,
        gsw_date=row["date"].iloc[0],
        gsw_available_at=row["available_at"].iloc[0],
        effr_date=pd.Timestamp(er["date"]),
        effr_usable=er["usable"],
    )


def benchmark_weights(
    panel: Panel, carries: list[CarryAt], h1_w: FloatArr, dev_mask: npt.NDArray[np.bool_]
) -> dict[str, FloatArr]:
    """Weights per decision of benchmarks (b)-(e) (units of USD 3k DV01)."""
    nd = len(panel.dec)
    zt, zf, zn = RIX["ZT"], RIX["ZF"], RIX["ZN"]
    flat = np.zeros(NR)
    flat[[zt, zn]] = [-1.0, 1.0]
    fly = np.zeros(NR)
    fly[[zt, zf, zn]] = [-0.5, 1.0, -0.5]
    out: dict[str, FloatArr] = {}
    out["static-basket"] = np.tile(h1_w[dev_mask].mean(axis=0), (nd, 1))
    out["equal-weight-level"] = np.array(
        [
            np.where(ok := eligible(panel, int(i)), 2.0 / max(int(ok.sum()), 1), 0.0)
            for i in panel.dec
        ]
    )
    out["carry-basket"] = np.array(
        [
            linear_weights(c.carry_bp, eligible(panel, int(i)))
            for c, i in zip(carries, panel.dec, strict=True)
        ]
    )
    hlw, car, tsm = np.zeros((nd, NR)), np.zeros((nd, NR)), np.zeros((nd, NR))
    for h, i in enumerate(panel.dec):
        dl = -(panel.x[i, zt] - panel.x[i - HALF_YEAR, zt])  # ZT-implied 2-year change, bp
        hlw[h] = np.sign(dl) * flat
        slope_carry = carries[h].carry_bp[zn] - carries[h].carry_bp[zt]  # CARRY-1 def. 3
        car[h] = flat if slope_carry > 0 else -flat
        tsm[h, zt] = np.sign(panel.x[i, zt] - panel.x[i - SKIP, zt])
    out |= {"hlw1": hlw, "carry1": car, "tsm1": tsm}
    out["static-flattener"] = np.tile(flat, (nd, 1))
    out["static-fly"] = np.tile(fly, (nd, 1))
    return out


# --------------------------------------------------------------------------------------------
# Book: P&L, orders, costs
# --------------------------------------------------------------------------------------------


def tick_table(instr: pd.DataFrame) -> pd.DataFrame:
    """Futures outrights of the five roots: id, symbol, life (dates) and tick (points)."""
    pat = r"^(ZT|ZF|ZN|ZB|UB)[FGHJKMNQUVXZ]\d$"
    f = instr.loc[instr["raw_symbol"].astype(str).str.match(pat)]
    return pd.DataFrame(
        {
            "iid": f["instrument_id"].astype("int64").to_numpy(),
            "sym": f["raw_symbol"].astype(str).to_numpy(),
            "start": pd.to_datetime(f["activation"]).dt.date.to_numpy(),
            "end": pd.to_datetime(f["expiration"]).dt.date.to_numpy(),
            "tick": f["min_price_increment"].astype(float).to_numpy(),
        }
    )


def lookup_tick(tt: pd.DataFrame, iid: int, sym: str, day: dt.date) -> float:
    """Tick by instrument id, symbol and date together (PROCESS.md 2b)."""
    m = tt.loc[(tt["iid"] == iid) & (tt["sym"] == sym) & (tt["start"] <= day) & (tt["end"] >= day)]
    ticks = m["tick"].unique()
    if len(ticks) != 1:
        msg = f"tick lookup for {sym} id {iid} on {day}: {len(ticks)} matches"
        raise ValueError(msg)
    return float(ticks[0])


@dataclass(frozen=True, slots=True, kw_only=True)
class CostModel:
    """Per-root desk cost per order at USD 3k DV01 (private, never written) and stress inputs."""

    desk_bp: FloatArr
    stress_unit_bp: Callable[
        [int, int, str, int, float], float
    ]  # (root, iid, sym, j, P) -> bp/unit


def stress_unit_factory(
    panel: Panel, tt: pd.DataFrame
) -> Callable[[int, int, str, int, float], float]:
    """tick-v1 cost of one unit order: 0.5 (10^4 tick / P + 10^4 2.50 / (M P)) / D, yield bp."""
    cache: dict[tuple[int, str, int], float] = {}

    def f(k: int, iid: int, sym: str, j: int, price: float) -> float:
        key = (k, sym, j)
        if key not in cache:
            day = panel.grid[j]
            tick = lookup_tick(tt, iid, sym, day)
            cache[key] = (
                0.5 * (1e4 * tick / price + 1e4 * FEE_USD / (POINT_USD[k] * price)) / DUR[k]
            )
        return cache[key]

    return f


def last_mark(path: RootPath, j: int) -> float:
    """The held contract's mark at grid index j, or its last earlier mark in the same contract."""
    c = path.held[j]
    for q in range(j, -1, -1):
        if path.held[q] != c:
            break
        if not math.isnan(path.mark[q]):
            return path.mark[q]
    msg = f"no mark of {c} at or before grid index {j}"
    raise ValueError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class Book:
    """Per-hold results of one weight path (rows = holds that exit inside the extract)."""

    holds: pd.DataFrame
    roll_detail: list[dict[str, list[str]]]


def run_book(panel: Panel, w: FloatArr, cm: CostModel) -> Book:
    """Simulate holds decision -> next decision with turnover-based orders (definitions 8-9)."""
    rows: list[dict[str, Any]] = []
    detail: list[dict[str, list[str]]] = []
    roll_j = {r: {rm.j: rm for rm in panel.paths[r].rolls} for r in ROOTS}
    w_prev = np.zeros(NR)
    for h in range(len(panel.dec) - 1):
        i0, i1 = int(panel.dec[h]), int(panel.dec[h + 1])
        wn = w[h]
        if np.any(np.abs(wn) > 1 + 1e-12):
            msg = "a weight above one unit: an order would exceed USD 3k DV01"
            raise AssertionError(msg)
        gross = float(np.nansum(wn * (panel.x[i1] - panel.x[i0])))
        units = np.zeros(NR)
        tickets = np.zeros(NR)
        roll_units = np.zeros(NR)
        stress = 0.0
        rolls_in: dict[str, list[str]] = {}
        for k, r in enumerate(ROOTS):
            p = panel.paths[r]
            wo, wk = float(w_prev[k]), float(wn[k])
            if i0 in roll_j[r]:  # roll mark on the decision session: close old, open new
                rm = roll_j[r][i0]
                units[k] += abs(wo) + abs(wk)
                tickets[k] += (wo != 0) + (wk != 0)
                stress += abs(wo) * cm.stress_unit_bp(k, p.iid[i0], rm.old, i0, p.mark[i0])
                stress += abs(wk) * cm.stress_unit_bp(
                    k, p.new_iid_at_roll[i0], rm.new, i0, p.new_mark_at_roll[i0]
                )
            elif wo != wk:
                dw = abs(wk - wo)
                units[k] += dw
                tickets[k] += 2 if wo * wk < 0 else 1
                stress += dw * cm.stress_unit_bp(k, p.iid[i0], p.held[i0], i0, last_mark(p, i0))
            for j in sorted(q for q in roll_j[r] if i0 < q < i1):
                rm = roll_j[r][j]
                rolls_in.setdefault(r, []).append(panel.grid[j].isoformat())
                if wk != 0:
                    units[k] += 2 * abs(wk)
                    roll_units[k] += 2 * abs(wk)
                    tickets[k] += 2
                    stress += abs(wk) * cm.stress_unit_bp(k, p.iid[j], rm.old, j, p.mark[j])
                    stress += abs(wk) * cm.stress_unit_bp(
                        k, p.new_iid_at_roll[j], rm.new, j, p.new_mark_at_roll[j]
                    )
        cost = float(units @ cm.desk_bp)
        rows.append(
            {
                "h": h,
                "decision": panel.grid[i0],
                "exit": panel.grid[i1],
                "gross_bp": gross,
                "cost_bp": cost,
                "net_bp": gross - cost,
                "stress_cost_bp": stress,
                "stress_net_bp": gross - stress,
                "turnover": float(np.abs(wn - w_prev).sum()),
                "order_units": float(units.sum()),
                "tickets": int(tickets.sum()),
                "roll_units": float(roll_units.sum()),
            }
        )
        detail.append(rolls_in)
        w_prev = wn
    holds = pd.DataFrame(rows)
    holds["window"] = [window_of(e) for e in holds["exit"]]
    return Book(holds=holds, roll_detail=detail)


def window_of(exit_day: dt.date) -> str:
    """Window of a hold by its EXIT session (pre-registration section 2)."""
    if exit_day <= DEV_END:
        return "development"
    if VAL_START <= exit_day <= VAL_END:
        return "validation"
    return "holdout"


# --------------------------------------------------------------------------------------------
# Statistics
# --------------------------------------------------------------------------------------------


def nw_lag(n: int) -> int:
    """Newey-West lag max(floor(4 (T/100)^(2/9)), 2) (the brief)."""
    return max(math.floor(4 * math.pow(n / 100, 2 / 9)), 2)


def hac_ols(y: FloatArr, x: FloatArr | None = None) -> dict[str, Any]:
    """OLS of y on [1, x] with Newey-West (Bartlett) standard errors at ``nw_lag``.

    With ``x`` None this is the NW t of the mean. Returns coefficients, NW t, R² and n.
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    xm = np.ones((n, 1)) if x is None else np.column_stack([np.ones(n), np.asarray(x, dtype=float)])
    xtx_inv = np.linalg.inv(xm.T @ xm)
    b = xtx_inv @ xm.T @ y
    u = y - xm @ b
    sc = xm * u[:, None]
    lag = nw_lag(n)
    s = sc.T @ sc
    for q in range(1, lag + 1):
        g = sc[q:].T @ sc[:-q]
        s += (1 - q / (lag + 1)) * (g + g.T)
    v = xtx_inv @ s @ xtx_inv
    se = np.sqrt(np.diag(v))
    tss = float(((y - y.mean()) ** 2).sum())
    return {
        "coef": b.tolist(),
        "nw_t": (b / se).tolist(),
        "n": n,
        "lag": lag,
        "r2": float(1 - (u @ u) / tss) if x is not None and tss > 0 else None,
    }


def nw_t(v: FloatArr) -> float:
    """NW t of the mean of a monthly series ordered by exit date."""
    v = np.asarray(v, dtype=float)
    if len(v) < 3 or np.allclose(v, v[0]):
        return math.nan
    return float(hac_ols(v)["nw_t"][0])


def leave_one_year_out(net: FloatArr, years: npt.NDArray[np.int64]) -> dict[str, Any]:
    """NW t of the mean after dropping each exit year in turn."""
    ts = {int(y): nw_t(net[years != y]) for y in np.unique(years)}
    return {"min": min(ts.values()), "max": max(ts.values()), "by_dropped_year": ts}


def window_stats(holds: pd.DataFrame) -> dict[str, Any]:
    """Statistics of one window's monthly series (pre-registration section 3)."""
    if holds.empty:
        return {"n": 0}
    net = holds["net_bp"].to_numpy(float)
    gross = holds["gross_bp"].to_numpy(float)
    years = np.array([d.year for d in holds["exit"]])
    sd = float(net.std(ddof=1))
    t = nw_t(net)
    lag = nw_lag(len(net))
    se = float(net.mean()) / t if t and not math.isnan(t) else math.nan
    ib, iw = int(np.argmax(net)), int(np.argmin(net))
    by_year = (
        holds.assign(year=years)
        .groupby("year")
        .agg(
            n=("net_bp", "size"),
            mean_net_bp=("net_bp", "mean"),
            sum_net_bp=("net_bp", "sum"),
            mean_gross_bp=("gross_bp", "mean"),
        )
    )
    return {
        "n": len(net),
        "nw_lag": lag,
        "mean_gross_bp": float(gross.mean()),
        "nw_t_gross": nw_t(gross),
        "mean_cost_bp": float(holds["cost_bp"].mean()),
        "mean_net_bp": float(net.mean()),
        "nw_t": t,
        "ci95_net_bp": [float(net.mean()) - 1.96 * se, float(net.mean()) + 1.96 * se],
        "one_sided_upper95_net_bp": float(net.mean()) + 1.645 * se,
        "usd_per_month": float(net.mean()) * UNIT_USD,
        "usd_per_day": float(net.mean()) * UNIT_USD / 21,
        "median_net_bp": float(np.median(net)),
        "sd_net_bp": sd,
        "hit_rate": float((net > 0).mean()),
        "skew": float(sps.skew(net)),
        "kurtosis": float(sps.kurtosis(net, fisher=False)),
        "sharpe_annual": float(net.mean()) / sd * math.sqrt(12) if sd > 0 else math.nan,
        "best": {
            "exit": str(holds["exit"].iloc[ib]),
            "net_bp": float(net[ib]),
            "mean_without": float(np.delete(net, ib).mean()),
        },
        "worst": {
            "exit": str(holds["exit"].iloc[iw]),
            "net_bp": float(net[iw]),
            "mean_without": float(np.delete(net, iw).mean()),
        },
        "leave_one_year_out_t": leave_one_year_out(net, years),
        "by_year": {str(y): r for y, r in by_year.to_dict(orient="index").items()},
        "stress_mean_net_bp": float(holds["stress_net_bp"].mean()),
        "stress_nw_t": nw_t(holds["stress_net_bp"].to_numpy(float)),
        "stress_mean_cost_bp": float(holds["stress_cost_bp"].mean()),
        "mean_turnover": float(holds["turnover"].mean()),
        "mean_order_units": float(holds["order_units"].mean()),
        "mean_tickets": float(holds["tickets"].mean()),
        "mean_roll_units": float(holds["roll_units"].mean()),
    }


def split(holds: pd.DataFrame, window: str) -> pd.DataFrame:
    """Rows of one window, ordered by exit."""
    return holds.loc[holds["window"] == window].sort_values("exit", ignore_index=True)


def dev_halves(holds: pd.DataFrame) -> dict[str, Any]:
    """Development split by exit year: 2011-2014 and 2015-2018 (reported, not a gate)."""
    d = split(holds, "development")
    yrs = np.array([e.year for e in d["exit"]])
    return {
        "2011-2014": window_stats(d.loc[yrs <= 2014].reset_index(drop=True)),
        "2015-2018": window_stats(d.loc[yrs >= 2015].reset_index(drop=True)),
    }


PHASES = {
    "zlb_2011_2015": (dt.date(2011, 1, 1), dt.date(2015, 12, 31)),
    "hikes_2016_2018": (dt.date(2016, 1, 1), dt.date(2018, 12, 31)),
    "cuts_2019_2020q1": (dt.date(2019, 1, 1), dt.date(2020, 3, 31)),
    "zlb_2020q2_2021": (dt.date(2020, 4, 1), dt.date(2021, 12, 31)),
    "hikes_2022": (dt.date(2022, 1, 1), dt.date(2022, 12, 31)),
}


def by_phase(holds: pd.DataFrame) -> dict[str, Any]:
    """Mean net and NW t by policy phase (exit dates; diagnostic 4)."""
    out = {}
    for k, (a, b) in PHASES.items():
        m = holds.loc[(holds["exit"] >= a) & (holds["exit"] <= b), "net_bp"].to_numpy(float)
        out[k] = {"n": len(m), "mean_net_bp": float(m.mean()) if len(m) else None, "nw_t": nw_t(m)}
    return out


def deflated_sharpe(r: FloatArr, srs: Sequence[float]) -> dict[str, float]:
    """Deflated Sharpe (Bailey and Lopez de Prado 2014) of monthly series r among ``srs`` trials."""
    n = len(r)
    sr = float(r.mean() / r.std(ddof=1))
    g3 = float(sps.skew(r))
    g4 = float(sps.kurtosis(r, fisher=False))
    nt = len(srs)
    sd = float(np.std(srs, ddof=1))
    em = 0.5772156649015329
    sr0 = sd * ((1 - em) * sps.norm.ppf(1 - 1 / nt) + em * sps.norm.ppf(1 - 1 / (nt * math.e)))
    den = math.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr**2)
    return {
        "n_trials": nt,
        "sr_monthly": sr,
        "sr_trials_sd": sd,
        "sr0_monthly": float(sr0),
        "psr_vs_0": float(sps.norm.cdf(sr * math.sqrt(n - 1) / den)),
        "dsr": float(sps.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den)),
    }


def holm(p: Sequence[float]) -> list[float]:
    """Holm step-down adjusted p-values."""
    pv = np.asarray(p, dtype=float)
    m = len(pv)
    order = np.argsort(pv)
    adj = np.maximum.accumulate(np.minimum(1.0, (m - np.arange(m)) * pv[order]))
    out = np.empty(m)
    out[order] = adj
    return out.tolist()


# --------------------------------------------------------------------------------------------
# Causality self-checks
# --------------------------------------------------------------------------------------------


def corrupt_after(
    bars: Mapping[str, pd.DataFrame], cut_ns: int, rng: np.random.Generator
) -> dict[str, pd.DataFrame]:
    """Copies of the bars with every close of a bar starting at or after ``cut_ns`` scrambled."""
    out = {}
    for r, b in bars.items():
        m = b["ts_ns"].to_numpy() >= cut_ns
        c = b["close"].to_numpy().copy()
        c[m] = c[m] * rng.uniform(0.5, 1.5, m.sum()) + rng.normal(0, 3, m.sum())
        out[r] = b.assign(close=c)
    return out


def causality_prices(
    bars: Mapping[str, pd.DataFrame],
    rolls: pd.DataFrame,
    panel: Panel,
    *,
    fomc: set[dt.date],
    base: dict[str, tuple[FloatArr, FloatArr]],
    carry_ci: CarryInputs,
) -> dict[str, Any]:
    """Checks 1 and 2 of the brief on every decision.

    1. Every bar starting at or after 15:00 New York of the decision session is scrambled: the
       weights of H1, S1-S6 and benchmark (e) rules at that decision are unchanged.
    2. Every bar starting at or after 15:00 of G[i-21] (the 21 most recent grid sessions and the
       decision session) is scrambled: the weights of H1, S2, S3, S4, S5 and S6 are unchanged.
    """
    rng = np.random.default_rng(SEED)
    n1 = n2 = 0
    bad1: list[str] = []
    bad2: list[str] = []
    skip_rules = ("H1", "S2", "S3", "S4", "S5", "S6")
    for h, i_dec in enumerate(panel.dec):
        i = int(i_dec)
        for check, cut_j, rules in ((1, i, tuple(base)), (2, i - SKIP, skip_rules)):
            cut = int(decision_utc(panel.grid[cut_j]).value)
            p2 = build_panel(corrupt_after(bars, cut, rng), rolls)
            h2 = int(np.flatnonzero(p2.dec == i)[0]) if i in p2.dec else -1
            same_grid = p2.grid[: i + 1] == panel.grid[: i + 1]
            ok = h2 == h and same_grid
            if ok:
                rw = rule_weights_at(p2, i, fomc)
                ok = all(np.allclose(rw[k], base[k][1][h], atol=1e-12, rtol=0) for k in rules)
                if check == 1:
                    ca = carry_at(carry_ci, panel.grid[i])
                    ok = ok and np.array_equal(
                        prior_rule_weights(p2, i, ca), prior_rule_weights(panel, i, ca)
                    )
            if check == 1:
                n1 += 1
                if not ok:
                    bad1.append(str(panel.grid[i]))
            else:
                n2 += 1
                if not ok:
                    bad2.append(str(panel.grid[i]))
    return {
        "check1_after_decision_mark": {
            "decisions": n1,
            "failures": bad1,
            "passed": not bad1,
            "rules": [*base, "hlw1", "carry1", "tsm1"],
        },
        "check2_skip_month": {
            "decisions": n2,
            "failures": bad2,
            "passed": not bad2,
            "rules": list(skip_rules),
        },
    }


def rule_weights_at(panel: Panel, i: int, fomc: set[dt.date]) -> dict[str, FloatArr]:
    """Weights of H1 and S1-S6 at one decision grid index (for the causality checks)."""
    one = Panel(grid=panel.grid, paths=panel.paths, x=panel.x, dec=np.array([i], dtype=np.int64))
    return {k: w[0] for k, (_, w) in rule_weights(one, fomc).items()}


def prior_rule_weights(panel: Panel, i: int, ca: CarryAt) -> FloatArr:
    """HLW-1, CARRY-1 and TSM-1 weights at one decision, stacked (causality check 1)."""
    one = Panel(grid=panel.grid, paths=panel.paths, x=panel.x, dec=np.array([i], dtype=np.int64))
    bw = benchmark_weights(one, [ca], np.zeros((1, NR)), np.array([True]))
    return np.concatenate([bw["hlw1"][0], bw["carry1"][0], bw["tsm1"][0]])


def causality_curve(ci: CarryInputs, days: Sequence[dt.date]) -> dict[str, Any]:
    """Check 3: benchmark (d) uses no GSW row or EFFR value before it is usable.

    (a) Every GSW row with ``available_at`` after the decision and every EFFR value usable after
    the decision date is scrambled: the carries are unchanged. (b) Every ``available_at`` and EFFR
    date is shifted one day later: each carry then uses only rows usable under the shifted times.
    """
    rng = np.random.default_rng(SEED + 1)
    base = [carry_at(ci, d) for d in days]
    bad_a: list[str] = []
    for d, b in zip(days, base, strict=True):
        t = decision_utc(d)
        g = ci.gsw.copy()
        late = (g["available_at"] > t).to_numpy()
        for c in ("BETA0", "BETA1", "BETA2", "BETA3"):
            g.loc[late, c] = g.loc[late, c] + rng.normal(0, 2, late.sum())
        e = ci.effr.copy()
        elate = (e["usable"] > d).to_numpy()
        e.loc[elate, "effr"] = e.loc[elate, "effr"] + rng.normal(0, 2, elate.sum())
        if not np.array_equal(carry_at(CarryInputs(gsw=g, effr=e), d).carry_bp, b.carry_bp):
            bad_a.append(str(d))
    shifted_g = ci.gsw.assign(available_at=ci.gsw["available_at"] + pd.Timedelta(days=1))
    shifted_e = ci.effr.assign(date=ci.effr["date"] + pd.Timedelta(days=1))
    shifted = CarryInputs(
        gsw=shifted_g, effr=shifted_e.assign(usable=effr_usable_from(shifted_e["date"]))
    )
    bad_b: list[str] = []
    changed = 0
    for d, b in zip(days, base, strict=True):
        s = carry_at(shifted, d)
        if s.gsw_available_at > decision_utc(d) or s.effr_usable > d:
            bad_b.append(str(d))
        changed += int(not np.array_equal(s.carry_bp, b.carry_bp))
    return {
        "scramble_unusable_rows": {"decisions": len(days), "failures": bad_a, "passed": not bad_a},
        "shift_one_day": {
            "decisions": len(days),
            "failures": bad_b,
            "passed": not bad_b,
            "decisions_whose_carry_changed": changed,
        },
        "max_gsw_age_days": max(
            (decision_utc(d) - b.gsw_date).days for d, b in zip(days, base, strict=True)
        ),
    }


# --------------------------------------------------------------------------------------------
# Diagnostics
# --------------------------------------------------------------------------------------------


def weight_diagnostics(w: FloatArr, holds: pd.DataFrame) -> dict[str, Any]:
    """Diagnostic 1: mean weight by root, share long, months with UB the largest |w|."""
    out: dict[str, Any] = {}
    for win in ("development", "validation"):
        m = (holds["window"] == win).to_numpy()
        ww = w[: len(holds)][m]
        out[win] = {
            "mean_w": dict(zip(ROOTS, ww.mean(axis=0).round(4).tolist(), strict=True)),
            "share_long": dict(zip(ROOTS, (ww > 0).mean(axis=0).round(4).tolist(), strict=True)),
            "months_ub_largest_abs_w": int((np.argmax(np.abs(ww), axis=1) == RIX["UB"]).sum()),
            "share_long_end_net_long": float(((ww[:, RIX["ZB"]] + ww[:, RIX["UB"]]) > 0).mean()),
            "mean_turnover": float(holds.loc[m, "turnover"].mean()),
            "mean_roll_units": float(holds.loc[m, "roll_units"].mean()),
        }
    return out


def curve_decomposition(panel: Panel, w: FloatArr, holds: pd.DataFrame) -> dict[str, Any]:
    """Diagnostic 2: H1 gross on 2s10s and 10s30s hold returns; long-end weight vs ZN lookback."""
    zt, zn, zb, ub = RIX["ZT"], RIX["ZN"], RIX["ZB"], RIX["UB"]
    out: dict[str, Any] = {}
    for win in ("development", "validation"):
        hs = holds.loc[holds["window"] == win, "h"].to_numpy()
        i0 = panel.dec[hs]
        i1 = panel.dec[hs + 1]
        dx = panel.x[i1] - panel.x[i0]
        s210 = dx[:, zn] - dx[:, zt]
        s1030 = dx[:, ub] - dx[:, zn]
        g = holds.set_index("h").loc[hs, "gross_bp"].to_numpy(float)
        reg = hac_ols(g, np.column_stack([s210, s1030]))
        lb_zn = panel.x[i0 - SKIP, zn] - panel.x[i0 - LOOKBACK, zn]
        long_end = w[hs, zb] + w[hs, ub]
        out[win] = {
            "beta_2s10s": reg["coef"][1],
            "t_2s10s": reg["nw_t"][1],
            "beta_10s30s": reg["coef"][2],
            "t_10s30s": reg["nw_t"][2],
            "r2": reg["r2"],
            "intercept_bp": reg["coef"][0],
            "intercept_t": reg["nw_t"][0],
            "corr_longend_weight_vs_zn_lookback": float(np.corrcoef(long_end, lb_zn)[0, 1]),
        }
    return out


def persistence(scores: FloatArr, holds: pd.DataFrame) -> dict[str, float]:
    """Diagnostic 5: mean Spearman correlation of s across consecutive decisions."""
    out = {}
    for win in ("development", "validation"):
        hs = holds.loc[holds["window"] == win, "h"].to_numpy()
        rho = []
        for h in hs:
            if h == 0:
                continue
            a, b = scores[h - 1], scores[h]
            ok = np.isfinite(a) & np.isfinite(b)
            rho.append(sps.spearmanr(a[ok], b[ok]).statistic)
        out[win] = float(np.mean(rho))
    return out


def mark_quality(panel: Panel, sessions: list[dt.date]) -> dict[str, Any]:
    """Diagnostic 6: fallback share, grid sessions without a mark, off-pattern roll marks."""
    out: dict[str, Any] = {}
    sess_idx = {s: k for k, s in enumerate(sessions)}
    for r in ROOTS:
        p = panel.paths[r]
        live = np.arange(len(panel.grid)) >= p.first_j
        marked = ~np.isnan(np.array(p.mark))
        off = []
        for rm in p.rolls:
            prev = sessions[sess_idx[rm.switch] - 1] if rm.switch in sess_idx else None
            if panel.grid[rm.j] != prev:
                last_grid = max(j for j, g in enumerate(panel.grid) if g < rm.switch)
                off.append(
                    {
                        "roll_mark": str(panel.grid[rm.j]),
                        "switch": str(rm.switch),
                        "old": rm.old,
                        "new": rm.new,
                        "session_before_switch": str(prev),
                        "session_before_switch_in_grid": prev in set(panel.grid),
                        "roll_mark_is_last_grid_session_before_switch": rm.j == last_grid,
                    }
                )
        dec_unmarked = [str(panel.grid[i]) for i in panel.dec if not marked[i]]
        out[r] = {
            "first_mark": str(panel.grid[p.first_j]),
            "grid_sessions_live": int(live.sum()),
            "grid_sessions_without_mark": int((live & ~marked).sum()),
            "share_marks_from_fallback": float(p.fallback[marked].mean()),
            "n_rolls": len(p.rolls),
            "roll_marks_not_session_before_switch": off,
            "decision_sessions_without_mark": dec_unmarked,
            "n_steps": p.n_steps,
        }
    return out


SPIKE_TICK = np.array([1 / 128, 1 / 128, 1 / 64, 1 / 32, 1 / 32])  # coarse ticks (ZT: pre-2015)


def mark_spikes(bars: Mapping[str, pd.DataFrame], panel: Panel) -> dict[str, Any]:
    """Data check: 14:59 closes that stand out from both the 14:58 and the 15:00 close.

    A spike is a held-contract mark that differs from both neighbours in the same direction by at
    least 3 coarse ticks (an isolated print; the MDP 2 era before 2015-11-19 can carry spread-leg
    prints in OHLCV bars). Reports counts and the dates that are signal endpoints (G[i-252],
    G[i-126], G[i-21], decision sessions) or roll marks. Dates and tick counts only.
    """
    ends: dict[int, str] = {}
    for i in panel.dec:
        for lag, lab in (
            (LOOKBACK, "i-252"),
            (HALF_YEAR, "i-126"),
            (SKIP, "i-21"),
            (0, "decision"),
        ):
            ends[int(i) - lag] = lab
    gidx = {s: j for j, s in enumerate(panel.grid)}
    out: dict[str, Any] = {}
    for k, r in enumerate(ROOTS):
        b = bars[r]
        w = b.loc[
            b["same_day"] & b["minute"].isin([MARK_MINUTE - 1, MARK_MINUTE, MARK_MINUTE + 1]),
            ["session", "sym", "minute", "close"],
        ]
        pv = w.pivot_table(
            index=["session", "sym"], columns="minute", values="close", aggfunc="last"
        )
        pv = pv.dropna()
        a = (pv[MARK_MINUTE] - pv[MARK_MINUTE - 1]) / SPIKE_TICK[k]
        c = (pv[MARK_MINUTE] - pv[MARK_MINUTE + 1]) / SPIKE_TICK[k]
        sp = pv.index[((a >= 3) & (c >= 3)) | ((a <= -3) & (c <= -3))]
        path = panel.paths[r]
        rolls_j = {rm.j for rm in path.rolls}
        held = [(sess, sym) for sess, sym in sp if sess in gidx and path.held[gidx[sess]] == sym]
        hits = [
            {
                "session": str(sess),
                "use": ends.get(gidx[sess], "roll mark" if gidx[sess] in rolls_j else ""),
            }
            for sess, _ in held
            if gidx[sess] in ends or gidx[sess] in rolls_j
        ]
        out[r] = {
            "held_contract_spikes": len(held),
            "pre_2015_11_19": sum(1 for sess, _ in held if sess < dt.date(2015, 11, 19)),
            "on_signal_endpoints_or_rolls": hits,
        }
    return out


def degraded_sessions(panel: Panel) -> dict[str, Any]:
    """Data check: vendor-degraded dates (dataset_condition) used as decision or signal dates."""
    d = pd.read_parquet(mmom1.study_dir() / "dataset_condition.parquet")
    d = d.loc[(d["date"] < "2023-01-01") & (d["condition"] != "available")]
    days = {dt.date.fromisoformat(x) for x in d["date"]}
    use: dict[str, str] = {}
    for i in panel.dec:
        for lag, lab in ((LOOKBACK, "i-252"), (SKIP, "i-21"), (0, "decision")):
            if panel.grid[int(i) - lag] in days:
                use[str(panel.grid[int(i) - lag])] = lab
    return {"degraded_dates": sorted(str(x) for x in days), "used_as": use}


def big_steps(panel: Panel) -> dict[str, Any]:
    """Data check: one-step yield-equivalent moves above 8 standard deviations (dates only)."""
    out = {}
    for k, r in enumerate(ROOTS):
        dx = np.diff(panel.x[:, k])
        sd = np.nanstd(dx)
        j = np.flatnonzero(np.abs(np.nan_to_num(dx)) > 8 * sd) + 1
        out[r] = [
            {
                "session": str(panel.grid[q]),
                "step_bp": round(float(dx[q - 1]), 2),
                "sd_bp": round(float(sd), 2),
            }
            for q in j
        ]
    return out


# --------------------------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------------------------


def plot_cumulative(series: Mapping[str, pd.DataFrame], path: Path) -> None:
    """Cumulative monthly net (yield bp per unit) of H1 and two static benchmarks, by exit date."""
    import matplotlib as mpl  # noqa: PLC0415

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    colors = ("#257de0", "#f47230", "#00b894")  # fixed categorical order (dataviz default)
    fig, ax = plt.subplots(figsize=(9, 4.6), dpi=130)
    for (name, h), col in zip(series.items(), colors, strict=False):
        d = h.loc[h["window"] != "holdout"].sort_values("exit")
        x = pd.Series([e.year + (e.timetuple().tm_yday - 1) / 365.25 for e in d["exit"]])
        y = d["net_bp"].cumsum().to_numpy()
        ax.plot(x, y, color=col, lw=2, label=name)
        ax.annotate(
            f"{name} {y[-1]:+.0f}",
            (x.iloc[-1], y[-1]),
            xytext=(6, 0),
            textcoords="offset points",
            va="center",
            fontsize=8,
            color="#191919",
        )
    ax.axvline(2019.0, color="#666666", lw=1, ls="--")
    ax.text(
        2019.08,
        ax.get_ylim()[1],
        "validation",
        va="top",
        fontsize=8,
        color="#666666",
    )
    ax.text(
        2011.6,
        ax.get_ylim()[1],
        "development",
        va="top",
        fontsize=8,
        color="#666666",
    )
    ax.axhline(0, color="#999999", lw=0.8)
    ax.grid(axis="y", color="#e5e5e5", lw=0.6)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.set_title(
        "MMOM-1 H1 vs static curve positions: cumulative net P&L (desk-v1, USD 3k DV01 per order)",
        fontsize=10,
    )
    ax.set_xlabel("hold exit date (year)")
    ax.set_ylabel("cumulative net, yield bp per unit (x USD 3,000)")
    ax.legend(frameon=False, fontsize=8, loc="lower left")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def jsonable(o: Any) -> Any:  # noqa: PLR0911 (one return per type case)
    """Convert numpy, pandas and date values for JSON (NaN -> None)."""
    match o:
        case dict():
            return {str(k): jsonable(v) for k, v in o.items()}
        case list() | tuple():
            return [jsonable(v) for v in o]
        case np.ndarray():
            return jsonable(o.tolist())
        case np.integer():
            return int(o)
        case float() | np.floating():
            f = float(o)
            return None if not math.isfinite(f) else round(f, 6)
        case dt.date() | pd.Timestamp():
            return o.isoformat()
        case _:
            return o


def months_table(
    panel: Panel, book: Book, s: FloatArr, w: FloatArr, last_listed: dt.date
) -> pd.DataFrame:
    """One row per decision: dates, window, scores, weights, contracts, rolls, orders and P&L."""
    rows = []
    for h, i_dec in enumerate(panel.dec):
        i = int(i_dec)
        row: dict[str, Any] = {"decision": panel.grid[i]}
        hold = book.holds.iloc[h] if h < len(book.holds) else None
        row["exit"] = hold["exit"] if hold is not None else ""
        row["window"] = hold["window"] if hold is not None else "holdout (exit after 2022; listed)"
        row["eligible"] = ";".join(r for k, r in enumerate(ROOTS) if np.isfinite(s[h, k]))
        for k, r in enumerate(ROOTS):
            row[f"s_{r}_pbps"] = round(float(s[h, k]), 3)
        for k, r in enumerate(ROOTS):
            row[f"w_{r}"] = round(float(w[h, k]), 5)
        for r in ROOTS:
            row[f"contract_{r}"] = panel.paths[r].held[i]
        for r in ROOTS:
            row[f"rolls_{r}"] = ";".join(book.roll_detail[h].get(r, [])) if hold is not None else ""
        if hold is not None:
            for c in (
                "turnover",
                "order_units",
                "tickets",
                "gross_bp",
                "cost_bp",
                "net_bp",
                "stress_cost_bp",
                "stress_net_bp",
            ):
                v = hold[c]
                row[c] = round(float(v), 5) if c != "tickets" else int(v)
        rows.append(row)
    out = pd.DataFrame(rows)
    if str(out["decision"].iloc[-1]) != str(last_listed):
        msg = "the listed decision is not the last one"
        raise AssertionError(msg)
    return out


def trial_rows(name: str, holds: pd.DataFrame, code: str, note: str) -> list[dict[str, Any]]:
    """trials.jsonl records of one candidate: net, gross and NW t per window."""
    out = []
    for win in ("development", "validation"):
        d = split(holds, win)
        n = len(d)
        vals = {
            "net_bp_per_month": (float(d["net_bp"].mean()), "bp/month per unit (USD 3k DV01)"),
            "gross_bp_per_month": (float(d["gross_bp"].mean()), "bp/month per unit (USD 3k DV01)"),
            "nw_t": (nw_t(d["net_bp"].to_numpy(float)), "t (net, NW)"),
        }
        for metric, (v, unit) in vals.items():
            out.append(
                {
                    "candidate_id": name,
                    "run_id": RUN_ID,
                    "sample": win,
                    "metric": metric,
                    "value": round(v, 6) if math.isfinite(v) else None,
                    "unit": unit,
                    "n_obs": n,
                    "cost_id": COST_ID,
                    "code": code,
                    "status": "ok",
                    "note": note,
                }
            )
    return out


# --------------------------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------------------------


def month_accounting(h1: pd.DataFrame, panel: Panel) -> dict[str, Any]:
    """Decisions = scored holds + listed holds per window, with the reason for each listed one."""
    nd = len(panel.dec)
    dec_days = [panel.grid[int(i)] for i in panel.dec]
    acct: dict[str, Any] = {"decisions": nd}
    for win in ("development", "validation"):
        acct[f"scored_{win}"] = int((h1["window"] == win).sum())
    listed = [
        {"decision": str(dec_days[h]), "reason": "exit after 2022-12-31 (holdout); not computed"}
        for h in range(len(h1), nd)
    ]
    listed += [
        {"decision": str(d), "exit": str(e), "reason": "exit in holdout window"}
        for d, e, wn in zip(h1["decision"], h1["exit"], h1["window"], strict=True)
        if wn == "holdout"
    ]
    acct["listed"] = listed
    if acct["scored_development"] + acct["scored_validation"] + len(listed) != nd:
        msg = "decisions != scored holds + listed holds"
        raise AssertionError(msg)
    per_month = pd.Series([f"{s.year}-{s.month:02d}" for s in panel.grid]).value_counts()
    acct["months_with_fewer_than_10_grid_sessions"] = sorted(
        str(ym) for ym, c in per_month.items() if c < DECISION_RANK
    )
    return acct


def h1_results(h1: pd.DataFrame) -> dict[str, Any]:
    """H1 statistics per window, halves, phases, five best and worst, one-sided p-values."""
    out: dict[str, Any] = {win: window_stats(split(h1, win)) for win in WINDOWS}
    out["development_halves"] = dev_halves(h1)
    out["by_phase"] = by_phase(h1.loc[h1["window"] != "holdout"])
    for win in WINDOWS:
        d = split(h1, win)[["exit", "net_bp"]].astype({"exit": str})
        out[win]["five_best"] = d.nlargest(5, "net_bp").to_dict("records")
        out[win]["five_worst"] = d.nsmallest(5, "net_bp").to_dict("records")
        t = out[win]["nw_t"]
        out[win]["p_momentum_one_sided"] = float(1 - sps.norm.cdf(t))
        out[win]["p_reversal_one_sided"] = float(sps.norm.cdf(t))
    return out


def reg_summary(reg: dict[str, Any]) -> dict[str, Any]:
    """Alpha, beta and their NW t from ``hac_ols`` with one regressor."""
    return {
        "alpha_bp": reg["coef"][0],
        "alpha_nw_t": reg["nw_t"][0],
        "beta": reg["coef"][1],
        "beta_nw_t": reg["nw_t"][1],
        "r2": reg["r2"],
        "n": reg["n"],
    }


CORR_NAMES = (
    "carry-basket", "hlw1", "carry1", "tsm1", "static-flattener", "static-fly", "static-basket",
    "equal-weight-level",
)  # fmt: skip


def benchmark_results(
    panel: Panel, h1: pd.DataFrame, bbooks: Mapping[str, Book], bw: Mapping[str, FloatArr]
) -> dict[str, Any]:
    """Benchmarks (b)-(e): statistics, H1 - (b), level and carry regressions, correlations."""
    bres: dict[str, Any] = {
        k: {win: window_stats(split(b.holds, win)) for win in WINDOWS} for k, b in bbooks.items()
    }
    w_b = bw["static-basket"][0]
    bres["static-basket"]["weights"] = dict(zip(ROOTS, w_b.round(5).tolist(), strict=True))
    bres["static-basket"]["gross_weight"] = float(np.abs(w_b).sum())
    bres["carry_basket_share_long_ub"] = float((bw["carry-basket"][:, RIX["UB"]] > 0).mean())
    bres["correlation_matrix_net"] = {}
    for win in WINDOWS:
        a = split(h1, win)
        y = a["net_bp"].to_numpy(float)
        b = {k: split(bbooks[k].holds, win) for k in CORR_NAMES}
        diff = y - b["static-basket"]["net_bp"].to_numpy(float)
        bres["static-basket"][win]["h1_minus_static"] = {
            "mean_bp": float(diff.mean()),
            "nw_t": nw_t(diff),
            "n": len(diff),
            "hit_rate": float((diff > 0).mean()),
        }
        hs = a["h"].to_numpy()
        zn = panel.x[panel.dec[hs + 1], RIX["ZN"]] - panel.x[panel.dec[hs], RIX["ZN"]]
        lvl = bres["equal-weight-level"][win]
        lvl["h1_on_level"] = reg_summary(hac_ols(y, b["equal-weight-level"]["gross_bp"].to_numpy()))
        lvl["h1_on_zn"] = reg_summary(hac_ols(y, zn))
        cb = b["carry-basket"]["net_bp"].to_numpy(float)
        bres["carry-basket"][win]["corr_with_h1_net"] = float(np.corrcoef(y, cb)[0, 1])
        bres["carry-basket"][win]["h1_on_carry_basket"] = reg_summary(hac_ols(y, cb))
        fl = b["static-flattener"]["gross_bp"].to_numpy(float)
        bres["static-flattener"][win]["h1_on_static_flattener_gross"] = reg_summary(hac_ols(y, fl))
        mat = np.column_stack([y] + [b[n]["net_bp"].to_numpy(float) for n in CORR_NAMES])
        bres["correlation_matrix_net"][win] = {
            "names": ["H1", *CORR_NAMES],
            "matrix": np.round(np.corrcoef(mat.T), 4).tolist(),
        }
    return bres


SECONDARY = ("S1", "S2", "S3", "S4", "S5", "S6")


def secondary_results(books: Mapping[str, Book]) -> dict[str, Any]:
    """The six secondary tests: statistics per window, one-sided p (dev) and Holm."""
    sec: dict[str, Any] = {}
    pvals = []
    for k in SECONDARY:
        sec[k] = {win: window_stats(split(books[k].holds, win)) for win in WINDOWS}
        t = sec[k]["development"]["nw_t"]
        sec[k]["p_momentum_one_sided_dev"] = float(1 - sps.norm.cdf(t))
        sec[k]["p_reversal_one_sided_dev"] = float(sps.norm.cdf(t))
        pvals.append(sec[k]["p_momentum_one_sided_dev"])
    for k, ph in zip(SECONDARY, holm(pvals), strict=True):
        sec[k]["holm_p_dev"] = ph
    return sec


def dev_sharpe(b: Book) -> float:
    """Monthly (per-hold) Sharpe of the development net series."""
    v = split(b.holds, "development")["net_bp"]
    return float(v.mean() / v.std(ddof=1))


def deflated_results(books: Mapping[str, Book], bbooks: Mapping[str, Book]) -> dict[str, Any]:
    """Deflated Sharpe of H1 among the 7 rules and among all 15 evaluated series."""
    dev_sr = {k: dev_sharpe(b) for k, b in books.items()}
    dev_all = dev_sr | {f"B/{k}": dev_sharpe(b) for k, b in bbooks.items()}
    h1dev = split(books["H1"].holds, "development")["net_bp"].to_numpy(float)
    return {
        "rules_H1_S1_S6": deflated_sharpe(h1dev, list(dev_sr.values())),
        "all_15_evaluated": deflated_sharpe(h1dev, list(dev_all.values())),
        "dev_monthly_sharpe_by_candidate": dev_all,
    }


def kill_criteria(res: Mapping[str, Any]) -> dict[str, Any]:
    """Kill criteria 1-7 of the pre-registration (section 7) and the round-1 verdict."""
    dv, vl = res["H1"]["development"], res["H1"]["validation"]
    k2 = res["benchmarks"]["static-basket"]["development"]["h1_minus_static"]
    k3 = res["benchmarks"]["equal-weight-level"]["development"]["h1_on_level"]
    kc: dict[str, Any] = {
        "1_development": {
            "mean_net_bp": dv["mean_net_bp"],
            "nw_t": dv["nw_t"],
            "reject": dv["mean_net_bp"] <= 0 or dv["nw_t"] < 1.5,
        },
        "2_h1_minus_static_dev": {
            "mean_bp": k2["mean_bp"],
            "nw_t": k2["nw_t"],
            "reject": k2["mean_bp"] <= 0,
        },
        "3_level_alpha_dev": {
            "alpha_bp": k3["alpha_bp"],
            "nw_t": k3["alpha_nw_t"],
            "reject": k3["alpha_bp"] <= 0,
        },
        "4_validation": {
            "mean_net_bp": vl["mean_net_bp"],
            "nw_t": vl["nw_t"],
            "reject": vl["mean_net_bp"] <= 0,
        },
    }
    pass14 = not any(v["reject"] for v in kc.values())
    kc["5_stress"] = {
        "dev_stress_mean_net_bp": dv["stress_mean_net_bp"],
        "applies": pass14,
        "cap_at_watch": pass14 and dv["stress_mean_net_bp"] <= 0,
    }
    se = dv["mean_net_bp"] / dv["nw_t"]
    kc["6_level"] = {
        "study_level": "L1",
        "holdout_run": False,
        "dev_se_mean_bp": se,
        "mde_t1p5_bp": 1.5 * se,
        "dev_one_sided_upper95_bp": dv["one_sided_upper95_net_bp"],
    }
    s4t = res["secondary"]["S4"]["development"]["nw_t"]
    kc["7_reversal"] = {
        "h1_dev_nw_t": dv["nw_t"],
        "h1_reversal_reading": dv["nw_t"] <= -1.5,
        "s4_dev_nw_t": s4t,
        "s4_reversal_reading": s4t <= -1.5,
    }
    rejected = [k for k, v in kc.items() if v.get("reject")]
    if dv["nw_t"] <= -1.5:
        rejected.append("7_reversal")
    if rejected:
        verdict = "rejected"
    elif kc["5_stress"]["cap_at_watch"]:
        verdict = "watch"
    else:
        verdict = "passes kill criteria 1-4 (L1; may be raised to L2)"
    kc["verdict_round1"] = verdict
    kc["rejected_by"] = rejected
    return kc


TRIAL_NAMES = {
    "H1": "MMOM-1/H1/base",
    "S1": "MMOM-1/S1/lookback1",
    "S2": "MMOM-1/S2/lookback6-1",
    "S3": "MMOM-1/S3/no-ub",
    "S4": "MMOM-1/S4/duration-adjusted-rank",
    "S5": "MMOM-1/S5/ex-fomc",
    "S6": "MMOM-1/S6/top-bottom",
}


def write_trials(books: Mapping[str, Book], bbooks: Mapping[str, Book], code: str) -> None:
    """trials.jsonl: one record per candidate, window and metric."""
    trials: list[dict[str, Any]] = []
    for k, b in books.items():
        note = "rule; desk-v1 at USD 3k DV01 per order"
        trials += trial_rows(TRIAL_NAMES[k], b.holds, code, note)
    for k, b in bbooks.items():
        trials += trial_rows(f"MMOM-1/B/{k}", b.holds, code, "benchmark; same book and costs")
    (HERE / "trials.jsonl").write_text("".join(json.dumps(t) + "\n" for t in trials))


def front_flag_mismatch(bars: Mapping[str, pd.DataFrame], rolls: pd.DataFrame) -> dict[str, int]:
    """Bars whose ``is_front`` disagrees with the roll table's front symbol (data check)."""
    out = {}
    for r in ROOTS:
        front = bars[r]["session"].map(front_by_session(rolls, r).to_dict())
        out[r] = int((bars[r]["is_front"] != (bars[r]["sym"] == front)).sum())
    return out


def main() -> None:
    """Run the study and write results.json, months.csv, trials.jsonl and the figure."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    bars = {r: load_bars(r) for r in ROOTS}
    rolls = mmom1.rolls()
    panel = build_panel(bars, rolls)
    fomc_df = mmom1.fomc_dates()
    fomc = {dt.date.fromisoformat(d) for d in fomc_df.loc[fomc_df["kind"].isin(FOMC_KINDS), "date"]}
    ci = carry_inputs(mmom1.gsw(), mmom1.effr())
    costs = desk_cost.load(mmom1.study_dir() / "desk_cost.toml")
    cm = CostModel(
        desk_bp=np.array([costs[r].order_cost_bp(DECISION_K) for r in ROOTS]),
        stress_unit_bp=stress_unit_factory(panel, tick_table(mmom1.instruments())),
    )
    dec_days = [panel.grid[int(i)] for i in panel.dec]
    log.info("grid %d sessions, %d decisions", len(panel.grid), len(dec_days))

    rules = rule_weights(panel, fomc)
    s_h1, w_h1 = rules["H1"]
    books = {k: run_book(panel, w, cm) for k, (_, w) in rules.items()}
    h1 = books["H1"].holds
    dev_mask = np.array([*(h1["window"] == "development").to_numpy(), False])
    bw = benchmark_weights(panel, [carry_at(ci, d) for d in dec_days], w_h1, dev_mask)
    bbooks = {k: run_book(panel, w, cm) for k, w in bw.items()}

    res: dict[str, Any] = {
        "study": "MMOM-1",
        "researcher": "claude",
        "run_id": RUN_ID,
        "code_sha256": code,
        "cost_id": COST_ID,
        "stress_id": "tick-v1",
        "order_size": "USD 3k DV01 per order (decision size)",
        "month_accounting": month_accounting(h1, panel),
        "H1": h1_results(h1),
        "benchmarks": benchmark_results(panel, h1, bbooks, bw),
        "secondary": secondary_results(books),
        "deflated_sharpe": deflated_results(books, bbooks),
        "n_variants_evaluated": {"rules": 7, "benchmarks": 8, "total": 15},
    }
    w_s4 = rules["S4"][1]
    res["diagnostics"] = {
        "weights": weight_diagnostics(w_h1, h1),
        "curve_decomposition": curve_decomposition(panel, w_h1, h1),
        "persistence_spearman": persistence(s_h1, h1),
        "s4_weights": weight_diagnostics(w_s4, books["S4"].holds),
        "s4_curve_decomposition": curve_decomposition(panel, w_s4, books["S4"].holds),
        "corr_h1_s4_weights_dev": float(
            np.corrcoef(w_h1[dev_mask].ravel(), w_s4[dev_mask].ravel())[0, 1]
        ),
        "mark_quality": mark_quality(panel, list(front_by_session(rolls, "ZN").index)),
        "front_flag_mismatch_bars": front_flag_mismatch(bars, rolls),
        "large_steps": big_steps(panel),
        "mark_spikes": mark_spikes(bars, panel),
        "degraded_sessions": degraded_sessions(panel),
    }
    res["kill_criteria"] = kill_criteria(res)
    log.info("causality checks (rebuilds the panel twice per decision) ...")
    res["causality"] = causality_prices(bars, rolls, panel, fomc=fomc, base=rules, carry_ci=ci)
    res["causality"]["curve_inputs"] = causality_curve(ci, dec_days)
    res["causality"]["no_step_spans_two_contracts"] = "asserted in root_path for every step"
    (HERE / "results.json").write_text(json.dumps(jsonable(res), indent=1) + "\n")

    plot_cumulative(
        {
            "H1": h1,
            "(b) static basket": bbooks["static-basket"].holds,
            "static ZT-ZN flattener": bbooks["static-flattener"].holds,
        },
        HERE / "cumulative_net.png",
    )
    months_table(panel, books["H1"], s_h1, w_h1, dec_days[-1]).to_csv(
        HERE / "months.csv", index=False
    )
    write_trials(books, bbooks, code)
    dv, vl = res["H1"]["development"], res["H1"]["validation"]
    log.info(
        "H1 dev net %.3f (t %.2f, n %d); val net %.3f (t %.2f, n %d); verdict %s",
        dv["mean_net_bp"],
        dv["nw_t"],
        dv["n"],
        vl["mean_net_bp"],
        vl["nw_t"],
        vl["n"],
        res["kill_criteria"]["verdict_round1"],
    )


if __name__ == "__main__":
    main()
