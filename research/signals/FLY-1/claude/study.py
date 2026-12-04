#!/usr/bin/env python3
"""FLY-1 study (Claude, round 1): ZT-ZF-ZN futures butterfly on GSW curvature value and carry.

Usage (from the worktree root)::

    USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/FLY-1/claude/study.py

Reads only ``ustalpha.studies.fly1`` (the CARRY-1 extract: futures sessions 2010-06-07..2022-12-30,
GSW rows available before 2023, EFFR before 2023) and ``configs/calendars/`` (diagnostics only).

1. Marks (``PROCESS.md`` 2b, C1): per root, session and contract, the close of the last 1-minute bar
   starting 14:00-14:59 New York on the session's own day (normally the 14:59 bar, which completes
   at 15:00). The fly grid is the set of sessions on which every leg's front has a mark; returns of
   each leg run from the previous grid mark to this one inside this session's front contract, in
   yield bp per unit DV01, ``1e4 (P_d / P_prev - 1) / D`` (D = 1.9, 4.1, 6.3, 13.5). The contract
   held over (a, next a] is the front of the next grid session, so a leg rolls at 15:00 on the
   session before the extract's front switches; no return spans two contracts.
2. Curve inputs at 15:00 New York on each decision: the latest GSW row with ``available_at`` at or
   before the decision, ``zero_yield`` at the fixed maturity proxies (ZT 1.9, ZF 4.2, ZN 7.0,
   ZB 17); the latest EFFR usable at the decision (the observation's next Fed business day).
   F = 2 y(belly) - y(short wing) - y(long wing) in bp; C = 2 c(belly) - c(short) - c(long) with
   c(T) = 100 [h (y(T) - r) + (T - h)(y(T) - y(T - h))] / T, h = 1/12 (CARRY-1 section 1 item 1).
3. Value V_t = F_t - mean of F over the 260 weekly decisions ending at t (at least 104). z_V and z_C
   divide V and C by their standard deviation over strictly earlier decisions (at least 104 values).
   S = (z_V + z_C)/2; target clip(S, -1, 1); the held weight moves to the target only when the gap
   is at least 0.25. Weekly decisions: the last grid session of each ISO week.
4. Costs: per leg, orders = |pos_new - pos_old| (or |pos_old| + |pos_new| when the leg rolls at that
   mark), in units of a USD 3k DV01 order (the belly counts two per fly unit); each order pays the
   desk's per-order cost at USD 3k DV01 (``desk-v1``); the stress ``tick-v1`` pays half of one tick
   plus USD 2.50 per contract per order.
5. Statistics per week (S5 per month), development and validation separately; static long-belly
   benchmark; diagnostics; the six development-only secondary tests with Holm; deflated Sharpe;
   kill criteria; a causality self-check (every price after each decision's 15:00 mark, every GSW
   row and EFFR value not yet usable at it are corrupted; signals and positions must not change).

Writes ``results.json``, ``weeks.csv`` and ``trials.jsonl`` next to this file. Never writes the
desk-cost parameters, any result at another order size, or any raw price, yield or curve value.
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
from pandas.tseries.holiday import USFederalHolidayCalendar
from scipy import stats

from ustalpha.data.gsw import zero_yield
from ustalpha.eval import desk_cost
from ustalpha.studies import fly1

HERE: Final = Path(__file__).resolve().parent
REPO: Final = HERE.parents[3]
NY: Final = ZoneInfo("America/New_York")
ROOTS: Final = ("ZT", "ZF", "ZN", "ZB")
DURATION: Final = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "ZB": 13.5}  # pre-registered, for returns
MATURITY: Final = {"ZT": 1.9, "ZF": 4.2, "ZN": 7.0, "ZB": 17.0}  # pre-registered GSW proxies
FACE: Final = {"ZT": 200_000, "ZF": 100_000, "ZN": 100_000, "ZB": 100_000}  # USD per contract
FLY_ROOTS: Final = {"ZT_ZF_ZN": ("ZT", "ZF", "ZN"), "ZF_ZN_ZB": ("ZF", "ZN", "ZB")}
UNIT: Final = np.array([-1.0, 2.0, -1.0])  # short wing, belly, long wing per fly unit
SIZE_K: Final = 3.0  # USD k DV01 per order: the only order size whose desk results are written
USD_PER_BP: Final = 1000 * SIZE_K
STRESS_FEE_USD: Final = 2.50  # per contract per round trip
MARK_FIRST_MINUTE: Final = 14 * 60
MARK_LAST_MINUTE: Final = 14 * 60 + 59
H_YEARS: Final = 1 / 12
VALUE_WINDOW: Final = 260
MIN_HIST: Final = 104
BAND: Final = 0.25
PCA_WEEKS: Final = 52
MOM_WEEKS: Final = 12
GSW_PARAMS: Final = ["BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2"]
PRESAMPLE_START: Final = dt.date(2000, 7, 3)  # first EFFR observation in the extract
WINDOWS: Final = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
FOMC_KINDS: Final = ("statement", "unscheduled_statement")
RUN_ID: Final = "claude-r1-20261204"
COST_ID: Final = "desk-v1"
SEED: Final = 20261204
SECONDARY: Final = ("S1_value", "S2_carry", "S3_znbelly", "S4_pca", "S5_monthly", "S6_futvalue")


# ----------------------------------------------------------------------------------------- data
@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """The price input of the pipeline: per root, the 14:00-14:59 bars and the front table."""

    window_bars: dict[str, pd.DataFrame]  # session, symbol, instrument_id, close, minute, ts
    fronts: dict[str, pd.Series]  # front symbol per session (from ``is_front``, no prices)


def prepare_root(root: str) -> tuple[pd.DataFrame, pd.Series]:
    """Bars of ``root`` starting 14:00-14:59 New York on the session's day, and its front table.

    Marks are read only from these bars, so they are the whole price input of the study.
    """
    raw = fly1.bars_1m(root)
    if not raw["ts"].is_monotonic_increasing:
        msg = f"{root}: bars are not sorted by time"
        raise ValueError(msg)
    ny = raw["ts"].dt.tz_convert(NY)
    minute = (ny.dt.hour * 60 + ny.dt.minute).to_numpy()
    same_day = ny.dt.date.to_numpy() == raw["session_date"].to_numpy()
    keep = same_day & (minute >= MARK_FIRST_MINUTE) & (minute <= MARK_LAST_MINUTE)
    window = pd.DataFrame(
        {
            "session": raw["session_date"].to_numpy()[keep],
            "symbol": raw["symbol"].to_numpy()[keep],
            "instrument_id": raw["instrument_id"].to_numpy()[keep].astype(np.int64),
            "close": raw["close"].to_numpy(dtype=float)[keep],
            "minute": minute[keep],
            "ts": raw["ts"].dt.tz_convert("UTC").dt.tz_localize(None).to_numpy()[keep],
        }
    )
    f = raw.loc[raw["is_front"], ["session_date", "symbol"]].drop_duplicates()
    if f["session_date"].duplicated().any():
        msg = f"{root}: more than one front contract in a session"
        raise ValueError(msg)
    return window, f.set_index("session_date")["symbol"].sort_index()


def marks_of(window_bars: pd.DataFrame) -> pd.DataFrame:
    """Mark per (session, symbol): close, minute and instrument id of the last 14:00-14:59 bar."""
    cols = ["session", "symbol", "instrument_id", "close", "minute"]
    return window_bars[cols].groupby(["session", "symbol"], sort=True).last()


type TickBook = Mapping[tuple[int, str], list[tuple[dt.date, dt.date, float]]]


def load_ticks(ids: set[int]) -> TickBook:
    """Minimum price increment per (instrument id, symbol) with its definition dates (C1 ticks)."""
    table = pq.read_table(
        fly1.study_dir() / "instruments.parquet",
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
    """Tick of contract ``symbol`` (id ``iid``) on ``day``: the definition nearest that date."""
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


# ------------------------------------------------------------------------------------- the fly
@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """One leg on its fly's grid (arrays aligned with the grid)."""

    root: str
    front: list[str]
    held: list[str]  # contract held from grid i's mark to grid i+1's mark
    ret_bp: np.ndarray  # return of grid i's front from grid i-1's mark; NaN at 0 or if missing
    ret_fwd_bp: np.ndarray  # return over (grid i, grid i+1] of the held contract
    roll: np.ndarray  # bool: the held contract changes at grid i's mark
    stress_order_bp: np.ndarray  # half of one tick + USD 2.50 per contract, bp per unit DV01
    tick: np.ndarray  # minimum price increment (points) of the held contract


@dataclass(frozen=True, slots=True, kw_only=True)
class Fly:
    """A three-leg fly on its common grid, with its decision schedules."""

    name: str
    roots: tuple[str, str, str]  # short wing, belly, long wing
    grid: list[dt.date]
    legs: tuple[Leg, Leg, Leg]
    weekly: list[dt.date]
    monthly: list[dt.date]
    weeks_without_mark: list[str]
    off_grid: dict[str, list[dt.date]]  # calendar sessions off the grid, by leg lacking a mark
    week_ret: np.ndarray  # (weeks, 3) leg returns over (previous decision, decision]
    index_bp: np.ndarray  # cumulative long-belly fly return at each weekly decision


def build_leg(
    root: str,
    grid: Sequence[dt.date],
    marks: pd.DataFrame,
    fronts: Mapping[dt.date, str],
    ticks: TickBook,
) -> Leg:
    """Single-contract returns, held contract, rolls and stress cost of one leg on ``grid``."""
    close: dict[tuple[dt.date, str], float] = marks["close"].to_dict()
    iid: dict[tuple[dt.date, str], int] = marks["instrument_id"].to_dict()
    f = [fronts[s] for s in grid]
    n = len(grid)
    r = np.full(n, np.nan)
    for i in range(1, n):
        p0 = close.get((grid[i - 1], f[i]))
        if p0 is not None:
            r[i] = 1e4 * (close[grid[i], f[i]] / p0 - 1) / DURATION[root]
    held = [*f[1:], f[-1]]
    stress = np.full(n, np.nan)
    tk = np.full(n, np.nan)
    for i in range(n):
        key = (grid[i], held[i])
        if key in close:
            p = close[key]
            tk[i] = tick_of(ticks, int(iid[key]), key[1], key[0])
            rt = 1e4 * (tk[i] / p + STRESS_FEE_USD / (p / 100 * FACE[root])) / DURATION[root]
            stress[i] = rt / 2
    return Leg(
        root=root,
        front=f,
        held=held,
        ret_bp=r,
        ret_fwd_bp=np.append(r[1:], np.nan),
        roll=np.array([held[i] != f[i] for i in range(n)]),
        stress_order_bp=stress,
        tick=tk,
    )


def iso_weeks(days: Sequence[dt.date]) -> list[tuple[int, int]]:
    """ISO (year, week) of each date."""
    return [(d.isocalendar()[0], d.isocalendar()[1]) for d in days]


def build_fly(
    name: str,
    marks: Mapping[str, pd.DataFrame],
    fronts: Mapping[str, pd.Series],
    calendar: Sequence[dt.date],
    ticks: TickBook,
) -> Fly:
    """Common grid, legs, weekly and monthly decisions, weekly leg returns and the fly index."""
    roots = FLY_ROOTS[name]
    has: dict[str, set[dt.date]] = {}
    for r in roots:
        fr = fronts[r].to_dict()
        keys = set(marks[r].index)
        has[r] = {s for s in calendar if s in fr and (s, fr[s]) in keys}
    grid = [s for s in calendar if all(s in has[r] for r in roots)]
    off = {r: [s for s in calendar if s not in has[r]] for r in roots}
    legs = (
        build_leg(roots[0], grid, marks[roots[0]], fronts[roots[0]].to_dict(), ticks),
        build_leg(roots[1], grid, marks[roots[1]], fronts[roots[1]].to_dict(), ticks),
        build_leg(roots[2], grid, marks[roots[2]], fronts[roots[2]].to_dict(), ticks),
    )
    weekly = sorted({max(d for d in grid if iso_weeks([d])[0] == w) for w in set(iso_weeks(grid))})
    monthly = sorted(
        {max(d for d in grid if (d.year, d.month) == m) for m in {(d.year, d.month) for d in grid}}
    )
    missing = sorted(f"{a}-W{b:02d}" for a, b in set(iso_weeks(calendar)) - set(iso_weeks(grid)))
    g = np.array(grid, dtype="datetime64[D]")
    dec = np.array(weekly, dtype="datetime64[D]")
    k = np.searchsorted(dec, g, side="left")  # grid session s belongs to the first decision >= s
    ret = np.column_stack([np.nan_to_num(leg.ret_bp) for leg in legs])
    week_ret = np.zeros((len(weekly), 3))
    np.add.at(week_ret, k, ret)
    index_bp = np.cumsum(week_ret @ UNIT)
    return Fly(
        name=name,
        roots=roots,
        grid=grid,
        legs=legs,
        weekly=weekly,
        monthly=monthly,
        weeks_without_mark=missing,
        off_grid=off,
        week_ret=week_ret,
        index_bp=index_bp,
    )


# -------------------------------------------------------------------------------- curve inputs
def fed_holidays() -> np.ndarray:
    """Federal Reserve holidays 1999-2024 (datetime64[D])."""
    hol = USFederalHolidayCalendar().holidays("1999-01-01", "2024-12-31")
    return hol.to_numpy("datetime64[D]")


def next_bday(days: np.ndarray) -> np.ndarray:
    """The next Federal Reserve business day strictly after each date (datetime64[D])."""
    hol = fed_holidays()
    fwd = np.busday_offset(days, 0, roll="forward", holidays=hol)
    return np.where(np.is_busday(days, holidays=hol), np.busday_offset(fwd, 1, holidays=hol), fwd)


def decision_ts(days: Sequence[dt.date]) -> pd.Series:
    """15:00 New York on each date, as UTC timestamps."""
    local = pd.to_datetime(pd.Series([str(d) for d in days])) + pd.Timedelta(hours=15)
    return local.dt.tz_localize(NY).dt.tz_convert("UTC")


def leg_carry_bp(curve: pd.DataFrame, maturity: float, funding_pct: pd.Series) -> pd.Series:
    """One-month carry and roll-down per unit DV01 (bp), CARRY-1 section 1 item 1, EFFR funding."""
    y_t = zero_yield(curve, maturity)
    y_roll = zero_yield(curve, maturity - H_YEARS)
    return 100 * (H_YEARS * (y_t - funding_pct) + (maturity - H_YEARS) * (y_t - y_roll)) / maturity


@dataclass(frozen=True, slots=True, kw_only=True)
class Curve:
    """F and C (bp) at a list of decision dates, with the dates of the inputs used."""

    days: list[dt.date]
    f_bp: np.ndarray
    c_bp: np.ndarray
    curve_date: np.ndarray  # datetime64[D] of the GSW row used
    effr_date: np.ndarray  # datetime64[D] of the EFFR observation used


def curve_at(
    days: Sequence[dt.date], roots: tuple[str, str, str], gsw: pd.DataFrame, effr: pd.DataFrame
) -> Curve:
    """Fly yield F and fly carry C at 15:00 New York on ``days`` from inputs usable then."""
    usable = gsw.dropna(subset=GSW_PARAMS).rename(columns={"date": "curve_date"})
    usable = usable.sort_values("available_at", ignore_index=True)
    left = pd.DataFrame({"day": list(days), "ts": decision_ts(days)})
    if not left["ts"].is_monotonic_increasing:
        msg = "decision dates must be sorted"
        raise ValueError(msg)
    curve = pd.merge_asof(left, usable, left_on="ts", right_on="available_at", direction="backward")
    e = effr.dropna(subset=["effr"])
    obs = e["date"].to_numpy("datetime64[D]")
    e = pd.DataFrame(
        {
            "usable": next_bday(obs).astype("datetime64[ns]"),
            "effr": e["effr"].to_numpy(),
            "effr_date": obs.astype("datetime64[ns]"),
        }
    ).sort_values("usable", ignore_index=True)
    lk = pd.DataFrame(
        {"day_ts": np.array(list(days), dtype="datetime64[D]").astype("datetime64[ns]")}
    )
    fund = pd.merge_asof(lk, e, left_on="day_ts", right_on="usable", direction="backward")
    lo, mid, hi = (MATURITY[r] for r in roots)
    y = {m: zero_yield(curve, m) for m in (lo, mid, hi)}
    f_bp = 100 * (2 * y[mid] - y[lo] - y[hi])
    rate = fund["effr"]
    c_bp = (
        2 * leg_carry_bp(curve, mid, rate)
        - leg_carry_bp(curve, lo, rate)
        - leg_carry_bp(curve, hi, rate)
    )
    if f_bp.isna().any() or c_bp.isna().any():
        msg = "curve inputs missing at a decision"
        raise ValueError(msg)
    return Curve(
        days=list(days),
        f_bp=f_bp.to_numpy(),
        c_bp=c_bp.to_numpy(),
        curve_date=curve["curve_date"].dt.tz_localize(None).to_numpy("datetime64[D]"),
        effr_date=fund["effr_date"].to_numpy("datetime64[D]"),
    )


# --------------------------------------------------------------------------------------- signal
def trailing_value(hist: np.ndarray) -> np.ndarray:
    """V_j = x_j - mean of x over the 260 values ending at j (at least 104; else NaN)."""
    out = np.full(len(hist), np.nan)
    for j in range(MIN_HIST - 1, len(hist)):
        out[j] = hist[j] - hist[max(0, j + 1 - VALUE_WINDOW) : j + 1].mean()
    return out


def zscore(
    eval_days: Sequence[dt.date],
    eval_x: np.ndarray,
    hist_days: Sequence[dt.date],
    hist_x: np.ndarray,
    *,
    value: bool,
) -> np.ndarray:
    """Z-score of the value (``value``) or level of x at ``eval_days`` against the weekly history.

    Value: V_t = x_t - mean of the 260 most recent weekly x dated on or before t (at least 104).
    The scale is the standard deviation (ddof 1) of the weekly V (or x) dated strictly before t,
    with at least 104 defined values. Only history dated at or before t is read.
    """
    hd = np.array(hist_days, dtype="datetime64[D]")
    ed = np.array(eval_days, dtype="datetime64[D]")
    upto = np.searchsorted(hd, ed, side="right")
    before = np.searchsorted(hd, ed, side="left")
    base = trailing_value(hist_x) if value else hist_x
    z = np.full(len(ed), np.nan)
    for i in range(len(ed)):
        k, m = int(upto[i]), int(before[i])
        if value:
            if k < MIN_HIST:
                continue
            num_ = eval_x[i] - hist_x[max(0, k - VALUE_WINDOW) : k].mean()
        else:
            num_ = eval_x[i]
        past = base[:m]
        past = past[np.isfinite(past)]
        if len(past) < MIN_HIST:
            continue
        z[i] = num_ / past.std(ddof=1)
    return z


def band_weights(signal: np.ndarray, start: int) -> np.ndarray:
    """Held weight: from ``start``, move to clip(S, -1, 1) only when the gap is at least 0.25."""
    w = np.zeros(len(signal))
    held = 0.0
    for i in range(start, len(signal)):
        if not np.isfinite(signal[i]):
            msg = f"signal undefined at decision {i} after the start"
            raise ValueError(msg)
        target = float(np.clip(signal[i], -1.0, 1.0))
        if abs(target - held) >= BAND:
            held = target
        w[i] = held
    return w


def pca_multipliers(week_ret: np.ndarray, weight: np.ndarray) -> np.ndarray:
    """Leg multipliers neutral to the top two PCs of the 52 weekly leg returns ending at a trade.

    The belly multiplier is 2 (USD 6k DV01 per unit); the wings solve E' a = 0 for the top two
    eigenvectors E of the 3x3 covariance of the weekly returns over the 52 weeks ending at the
    decision (all realised by its 15:00 mark). Multipliers change only when the fly trades.
    """
    n = len(weight)
    mult = np.tile(UNIT, (n, 1))
    cur = UNIT.copy()
    prev_w = 0.0
    for i in range(n):
        if weight[i] != prev_w:
            if i < PCA_WEEKS:
                msg = "PCA needs 52 weekly returns before the first trade"
                raise ValueError(msg)
            block = week_ret[i - PCA_WEEKS + 1 : i + 1]
            _, vec = np.linalg.eigh(np.cov(block.T))
            e = vec[:, -2:]
            wings = np.linalg.solve(e[[0, 2], :].T, -2.0 * e[1, :])
            cur = np.array([wings[0], 2.0, wings[1]])
        mult[i] = cur
        prev_w = weight[i]
    return mult


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One evaluated rule: decisions, signal, held weights and leg multipliers."""

    name: str
    candidate_id: str
    fly: str
    freq: str  # week | month
    decisions: list[dt.date]
    signal: np.ndarray  # S (NaN where undefined)
    z_value: np.ndarray
    z_carry: np.ndarray
    weight: np.ndarray  # held fly units after the band; 0 before ``start``
    mult: np.ndarray  # (decisions, 3) leg multipliers per fly unit
    start: int  # first scored decision
    note: str


def make_variant(
    name: str,
    candidate_id: str,
    fly: Fly,
    decisions: list[dt.date],
    signal: np.ndarray,
    *,
    z_value: np.ndarray,
    z_carry: np.ndarray,
    note: str,
    freq: str = "week",
    start: int | None = None,
    pca: bool = False,
    constant: bool = False,
) -> Variant:
    """Held weights from ``signal`` (first finite decision, or ``start``) and leg multipliers."""
    if start is None:
        finite = np.isfinite(signal)
        if not finite.any():
            msg = f"{name}: the signal is never defined"
            raise ValueError(msg)
        start = int(np.argmax(finite))
    if constant:
        w = np.where(np.arange(len(decisions)) >= start, 1.0, 0.0)
    else:
        w = band_weights(signal, start)
    mult = pca_multipliers(fly.week_ret, w) if pca else np.tile(UNIT, (len(decisions), 1))
    return Variant(
        name=name,
        candidate_id=candidate_id,
        fly=fly.name,
        freq=freq,
        decisions=decisions,
        signal=signal,
        z_value=z_value,
        z_carry=z_carry,
        weight=w,
        mult=mult,
        start=start,
        note=note,
    )


def presample_days(first: dt.date) -> list[dt.date]:
    """Last Federal Reserve business day of each ISO week from 2000-07-03 to before ``first``."""
    hol = USFederalHolidayCalendar().holidays("1999-01-01", "2024-12-31")
    bd = pd.offsets.CustomBusinessDay(holidays=hol)
    days = [d.date() for d in pd.date_range(PRESAMPLE_START, first - dt.timedelta(days=1), freq=bd)]
    weeks: dict[tuple[int, int], dt.date] = {}
    for d in days:
        weeks[d.isocalendar()[0], d.isocalendar()[1]] = d
    first_week = (first.isocalendar()[0], first.isocalendar()[1])
    return sorted(d for w, d in weeks.items() if w != first_week)


def all_variants(
    flies: Mapping[str, Fly], gsw: pd.DataFrame, effr: pd.DataFrame
) -> dict[str, Variant]:
    """H1, the six secondary rules, the presample sensitivity and the static benchmark."""
    h = flies["ZT_ZF_ZN"]
    wk = h.weekly
    cw = curve_at(wk, h.roots, gsw, effr)
    zv = zscore(wk, cw.f_bp, wk, cw.f_bp, value=True)
    zc = zscore(wk, cw.c_bp, wk, cw.c_bp, value=False)
    s_h1 = (zv + zc) / 2
    h1 = make_variant(
        "H1",
        "FLY-1/H1/base",
        h,
        wk,
        s_h1,
        z_value=zv,
        z_carry=zc,
        note="(z_V + z_C)/2 of the GSW 2s5s10s fly; band 0.25",
    )
    out = {"H1": h1}
    out["S1_value"] = make_variant(
        "S1_value", "FLY-1/S1/value", h, wk, zv, z_value=zv, z_carry=zc, note="S = z_V"
    )
    out["S2_carry"] = make_variant(
        "S2_carry", "FLY-1/S2/carry", h, wk, zc, z_value=zv, z_carry=zc, note="S = z_C"
    )
    b = flies["ZF_ZN_ZB"]
    cb = curve_at(b.weekly, b.roots, gsw, effr)
    zvb = zscore(b.weekly, cb.f_bp, b.weekly, cb.f_bp, value=True)
    zcb = zscore(b.weekly, cb.c_bp, b.weekly, cb.c_bp, value=False)
    out["S3_znbelly"] = make_variant(
        "S3_znbelly",
        "FLY-1/S3/znbelly",
        b,
        b.weekly,
        (zvb + zcb) / 2,
        z_value=zvb,
        z_carry=zcb,
        note="ZF-ZN-ZB fly, belly ZN; maturities 4.2, 7.0, 17",
    )
    out["S4_pca"] = make_variant(
        "S4_pca",
        "FLY-1/S4/pca",
        h,
        wk,
        s_h1,
        z_value=zv,
        z_carry=zc,
        pca=True,
        note="H1 signal; wings neutral to the top two PCs of the trailing 52 weekly leg returns, "
        "recomputed at each trade; belly USD 6k",
    )
    mo = h.monthly
    cm = curve_at(mo, h.roots, gsw, effr)
    zvm = zscore(mo, cm.f_bp, wk, cw.f_bp, value=True)
    zcm = zscore(mo, cm.c_bp, wk, cw.c_bp, value=False)
    out["S5_monthly"] = make_variant(
        "S5_monthly",
        "FLY-1/S5/monthly",
        h,
        mo,
        (zvm + zcm) / 2,
        z_value=zvm,
        z_carry=zcm,
        freq="month",
        note="last session of the month; same signal against the weekly history",
    )
    neg_index = -h.index_bp  # a fly that fell below its mean is cheap: long the belly
    zvf = zscore(wk, neg_index, wk, neg_index, value=True)
    out["S6_futvalue"] = make_variant(
        "S6_futvalue",
        "FLY-1/S6/futvalue",
        h,
        wk,
        (zvf + zc) / 2,
        z_value=zvf,
        z_carry=zc,
        note="value from the cumulative weekly futures fly return index (sign: cheap = fell)",
    )
    pre = presample_days(wk[0])
    cp = curve_at(pre, h.roots, gsw, effr)
    hist = [*pre, *wk]
    hf, hc = np.concatenate([cp.f_bp, cw.f_bp]), np.concatenate([cp.c_bp, cw.c_bp])
    zvp = zscore(wk, cw.f_bp, hist, hf, value=True)
    zcp = zscore(wk, cw.c_bp, hist, hc, value=False)
    out["H1_presample"] = make_variant(
        "H1_presample",
        "FLY-1/H1/presample-sens",
        h,
        wk,
        (zvp + zcp) / 2,
        z_value=zvp,
        z_carry=zcp,
        start=MIN_HIST,
        note="sensitivity, not a test: H1 with GSW/EFFR weekly history from 2000-07 before the "
        "futures sample, scored from the 105th futures decision (the pre-registration's stated "
        "start, about 2012-06)",
    )
    out["B_static"] = make_variant(
        "B_static",
        "FLY-1/B/static-long-belly",
        h,
        wk,
        s_h1,
        z_value=zv,
        z_carry=zc,
        start=h1.start,
        constant=True,
        note="benchmark, not a test: long one unit, rolls only",
    )
    return out


# ------------------------------------------------------------------------------------ simulation
def simulate(fly: Fly, v: Variant, cost: Mapping[str, float]) -> pd.DataFrame:
    """Grid path: leg positions held over (a, next a], gross, orders, desk and stress cost at a.

    The weight changes only at decisions and is closed at the last grid session (no next mark).
    """
    n = len(fly.grid)
    at = {d: i for i, d in enumerate(fly.grid)}
    idx = np.array([at[d] for d in v.decisions])
    w = np.full(n, np.nan)
    w[idx] = v.weight
    mult = np.full((n, 3), np.nan)
    mult[idx] = v.mult
    w = pd.Series(w).ffill().fillna(0.0).to_numpy()
    mult = pd.DataFrame(mult).ffill().fillna(1.0).to_numpy()
    pos = w[:, None] * mult
    pos[-1] = 0.0
    prev = np.vstack([np.zeros((1, 3)), pos[:-1]])
    gross = np.zeros(n)
    desk = np.zeros(n)
    stress = np.zeros(n)
    orders = np.zeros(n)
    for j, leg in enumerate(fly.legs):
        o = np.where(
            leg.roll, np.abs(prev[:, j]) + np.abs(pos[:, j]), np.abs(pos[:, j] - prev[:, j])
        )
        pnl = pos[:, j] * leg.ret_fwd_bp
        if ((pos[:, j] != 0) & ~np.isfinite(pnl)).any():
            msg = f"{v.name}: a held interval of {leg.root} has no return"
            raise ValueError(msg)
        if ((o > 0) & ~np.isfinite(leg.stress_order_bp)).any():
            msg = f"{v.name}: an order in {leg.root} has no stress price"
            raise ValueError(msg)
        gross += np.nan_to_num(pnl)
        desk += o * cost[leg.root]
        stress += np.where(o > 0, o * np.nan_to_num(leg.stress_order_bp), 0.0)
        orders += o
    rolls_held = np.zeros(n, dtype=bool)
    for j, leg in enumerate(fly.legs):
        rolls_held |= leg.roll & (pos[:, j] != 0)
    return pd.DataFrame(
        {
            "w": w,
            "gross": gross,
            "desk": desk,
            "stress": stress,
            "orders": orders,
            "roll_held": rolls_held,
            **{f"r_{leg.root}": np.nan_to_num(leg.ret_fwd_bp) for leg in fly.legs},
        },
        index=pd.Index(fly.grid),
    )


def window_of(d: dt.date) -> str:
    """Window of a decision date."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    msg = f"decision {d} outside the windows"
    raise ValueError(msg)


def periods(path: pd.DataFrame, v: Variant) -> pd.DataFrame:
    """Aggregate the path into decision periods [D_k, D_k+1), scored from ``v.start``.

    The last decision has no next mark inside the extract: it is listed, and the orders that close
    the position at its mark are charged to the previous period.
    """
    dec = np.array(v.decisions, dtype="datetime64[D]")
    grid = np.array(path.index, dtype="datetime64[D]")
    k = np.searchsorted(dec, grid, side="right") - 1
    rcols = [c for c in path.columns if c.startswith("r_")]
    frame = path.assign(k=k).loc[k >= 0]
    agg = frame.groupby("k").agg(
        gross=("gross", "sum"),
        desk=("desk", "sum"),
        stress=("stress", "sum"),
        orders=("orders", "sum"),
        roll=("roll_held", "any"),
        **{c: (c, "sum") for c in rcols},
    )
    out = pd.DataFrame({"decision": v.decisions, "weight": v.weight}).join(agg)
    last = len(out) - 1
    for col in ("desk", "stress", "orders"):
        out.loc[last - 1, col] += out.loc[last, col]
    out = out.assign(
        prev_weight=np.append(0.0, v.weight[:-1]),
        next_decision=[*v.decisions[1:], None],
        signal=v.signal,
        z_value=v.z_value,
        z_carry=v.z_carry,
        mult_short=v.mult[:, 0],
        mult_long=v.mult[:, 2],
    )
    out = out.iloc[v.start : last].reset_index(drop=True)
    return out.assign(
        net=out["gross"] - out["desk"],
        net_stress=out["gross"] - out["stress"],
        window=[window_of(d) for d in out["decision"]],
        year=[d.year for d in out["decision"]],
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
    """Best and worst period, mean without each, leave-one-year-out NW t range."""
    i_best, i_worst = int(np.argmax(x)), int(np.argmin(x))
    loyo = [nw_t(x[years != y]) for y in np.unique(years)]
    return {
        "best_bp": float(x[i_best]),
        "worst_bp": float(x[i_worst]),
        "mean_without_best_bp": float(np.delete(x, i_best).mean()),
        "mean_without_worst_bp": float(np.delete(x, i_worst).mean()),
        "loyo_nw_t_min": float(np.nanmin(loyo)),
        "loyo_nw_t_max": float(np.nanmax(loyo)),
    }


def summarize(p: pd.DataFrame, per_year: float) -> dict[str, object]:
    """Headline statistics of one window's periods (net at desk-v1, USD 3k DV01 per order)."""
    net, gross, ns = (p[c].to_numpy(dtype=float) for c in ("net", "gross", "net_stress"))
    m, sd = float(net.mean()), float(net.std(ddof=1))
    w, pw = p["weight"].to_numpy(), p["prev_weight"].to_numpy()
    years = len(p) / per_year
    by_year = {
        str(y): {
            "periods": len(g),
            "mean_net_bp": float(g["net"].mean()),
            "mean_gross_bp": float(g["gross"].mean()),
            "nw_t_net": nw_t(g["net"].to_numpy()),
            "mean_abs_w": float(g["weight"].abs().mean()),
            "share_long": float((g["weight"] > 0).mean()),
        }
        for y, g in p.groupby("year")
    }
    return {
        "periods": len(p),
        "first_decision": str(p["decision"].iloc[0]),
        "last_decision": str(p["decision"].iloc[-1]),
        "mean_abs_w": float(np.abs(w).mean()),
        "turnover_units_per_year": float(np.abs(w - pw).sum() / years),
        "trades": int((w != pw).sum()),
        "share_long": float((w > 0).mean()),
        "share_short": float((w < 0).mean()),
        "share_flat": float((w == 0).mean()),
        "mean_gross_bp": float(gross.mean()),
        "nw_t_gross": nw_t(gross),
        "mean_net_bp": m,
        "nw_t_net": nw_t(net),
        "nw_lag": nw_lag(len(net)),
        "sd_net_bp": sd,
        "sharpe_annual_net": m / sd * math.sqrt(per_year) if sd > 0 else math.nan,
        "hit_rate_net": float((net > 0).mean()),
        "mean_net_stress_bp": float(ns.mean()),
        "nw_t_net_stress": nw_t(ns),
        "usd_per_period_one_unit": m * USD_PER_BP,
        "usd_per_year_one_unit": m * USD_PER_BP * per_year,
        **concentration(net, p["year"].to_numpy()),
        "by_year": by_year,
    }


def per_window(p: pd.DataFrame, per_year: float) -> dict[str, dict[str, object]]:
    """``summarize`` per window (never pooled)."""
    return {w: summarize(p.loc[p["window"] == w], per_year) for w in WINDOWS}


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
    """Bailey and Lopez de Prado (2014) on per-week Sharpe across this study's trials."""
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
        "sr_week": sr,
        "sr0_week": sr0,
        "trials": trials,
        "dsr": float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den)),
    }


# ----------------------------------------------------------------------------------- pipeline
@dataclass(frozen=True, slots=True, kw_only=True)
class Pipeline:
    """Flies and variants derived from the market, GSW and EFFR inputs."""

    flies: dict[str, Fly]
    variants: dict[str, Variant]


def run_pipeline(
    market: Market,
    calendar: Sequence[dt.date],
    ticks: TickBook,
    gsw: pd.DataFrame,
    effr: pd.DataFrame,
) -> Pipeline:
    """Marks -> fly returns -> curve inputs -> signals -> held weights, for every variant."""
    marks = {r: marks_of(market.window_bars[r]) for r in ROOTS}
    flies = {n: build_fly(n, marks, market.fronts, calendar, ticks) for n in FLY_ROOTS}
    return Pipeline(flies=flies, variants=all_variants(flies, gsw, effr))


def mark_utc(day: dt.date, minute: int) -> np.datetime64:
    """``minute`` (minutes after midnight New York) on ``day`` as a naive UTC datetime64."""
    t = dt.datetime.combine(day, dt.time(minute // 60, minute % 60))
    return pd.Timestamp(t, tz=NY).tz_convert("UTC").tz_localize(None).to_datetime64()


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Everything the pipeline reads."""

    market: Market
    calendar: list[dt.date]
    ticks: TickBook
    gsw: pd.DataFrame
    effr: pd.DataFrame


def corrupted(
    inp: Inputs,
    cut: dt.date,
    rng: np.random.Generator,
    *,
    price_minute: int = 15 * 60,
    gsw_from_latest: bool = False,
    effr_from_latest: bool = False,
) -> tuple[Market, pd.DataFrame, pd.DataFrame]:
    """Copies with random values for every input not usable at 15:00 New York on ``cut``.

    Prices of bars starting at or after ``price_minute`` on ``cut``; GSW parameters of rows with
    ``available_at`` after the decision; EFFR values usable after ``cut``. The ``*_from_latest``
    flags also corrupt the latest usable GSW row or EFFR value (positive controls).
    """
    cut_bar = mark_utc(cut, price_minute)
    bars = {}
    for r, fr in inp.market.window_bars.items():
        after = fr["ts"].to_numpy() >= cut_bar
        close = fr["close"].to_numpy().copy()
        close[after] = rng.uniform(50.0, 200.0, size=int(after.sum()))
        bars[r] = fr.assign(close=close)
    cut_ts = decision_ts([cut]).iloc[0]
    g = inp.gsw.copy()
    bad = (g["available_at"] > cut_ts).to_numpy()
    if gsw_from_latest:
        ok = g.dropna(subset=GSW_PARAMS)
        latest = ok.loc[ok["available_at"] <= cut_ts, "available_at"].max()
        bad = bad | (g["available_at"] >= latest).to_numpy()
    g.loc[bad, GSW_PARAMS] = rng.uniform(0.1, 9.0, size=(int(bad.sum()), len(GSW_PARAMS)))
    e = inp.effr.copy()
    usable = next_bday(e["date"].to_numpy("datetime64[D]"))
    cut64 = np.datetime64(cut, "D")
    bad_e = usable > cut64
    if effr_from_latest:
        bad_e = bad_e | (usable >= usable[usable <= cut64].max())
    e.loc[bad_e, "effr"] = rng.uniform(-5.0, 20.0, size=int(bad_e.sum()))
    return Market(window_bars=bars, fronts=inp.market.fronts), g, e


def same_upto(a: Variant, b: Variant, cut: dt.date) -> int:
    """Number of decisions <= ``cut`` compared; raises if any signal, weight or leg differs."""
    k = sum(1 for d in a.decisions if d <= cut)
    if b.decisions[:k] != a.decisions[:k]:
        msg = f"causality: {a.name} decisions changed at cutoff {cut}"
        raise AssertionError(msg)
    pairs = (
        (a.signal, b.signal),
        (a.z_value, b.z_value),
        (a.z_carry, b.z_carry),
        (a.weight, b.weight),
        (a.mult, b.mult),
    )
    if not all(np.array_equal(x[:k], y[:k], equal_nan=True) for x, y in pairs):
        msg = f"causality violated: {a.name} at cutoff {cut}"
        raise AssertionError(msg)
    return k


def causality_check(inp: Inputs, base: Pipeline, step: int = 1) -> dict[str, object]:
    """Corrupt everything not usable at each decision; earlier signals and positions must hold.

    Cutoffs are every decision of every variant. Positive controls show that the check can fail:
    corrupting the latest usable GSW row changes H1's S; the latest usable EFFR value changes S2's
    S; prices from the 14:59 bar on change S6's S.
    """
    rng = np.random.default_rng(SEED)
    cutoffs = sorted({d for v in base.variants.values() for d in v.decisions})[::step]
    n_cmp = 0
    for cut in cutoffs:
        mk, g, e = corrupted(inp, cut, rng)
        new = run_pipeline(mk, inp.calendar, inp.ticks, g, e)
        for name, v in base.variants.items():
            n_cmp += same_upto(v, new.variants[name], cut)
    h1 = base.variants["H1"]
    controls = h1.decisions[h1.start :: 40]
    changed = {"gsw_latest_row_H1": 0, "effr_latest_S2": 0, "price_14_59_S6": 0}
    for cut in controls:
        i = h1.decisions.index(cut)
        runs = {
            "gsw_latest_row_H1": ("H1", corrupted(inp, cut, rng, gsw_from_latest=True)),
            "effr_latest_S2": ("S2_carry", corrupted(inp, cut, rng, effr_from_latest=True)),
            "price_14_59_S6": (
                "S6_futvalue",
                corrupted(inp, cut, rng, price_minute=MARK_LAST_MINUTE),
            ),
        }
        for key, (name, (mk, g, e)) in runs.items():
            new = run_pipeline(mk, inp.calendar, inp.ticks, g, e)
            if new.variants[name].signal[i] != base.variants[name].signal[i]:
                changed[key] += 1
    if any(c != len(controls) for c in changed.values()):
        msg = f"positive control failed: {changed} of {len(controls)}"
        raise AssertionError(msg)
    return {
        "cutoffs": len(cutoffs),
        "decision_values_compared": n_cmp,
        "compared": "S, z_V, z_C, held weight and leg multipliers of every variant",
        "corrupted": "every 14:00-14:59 bar close (the only price input) starting at or after "
        "15:00 NY on the cutoff; GSW parameters of rows available after the decision; EFFR values "
        "usable after the cutoff date",
        "passed": True,
        "positive_controls": {k: f"{c}/{len(controls)} changed" for k, c in changed.items()},
    }


# ----------------------------------------------------------------------------------- reporting
def event_flag(p: pd.DataFrame, dates: Sequence[dt.date]) -> np.ndarray:
    """True when an event date lies in (D_k, D_k+1] (events precede the 15:00 mark)."""
    x = np.array(sorted(dates), dtype="datetime64[D]")
    a = np.array(p["decision"], dtype="datetime64[D]")
    b = np.array(p["next_decision"], dtype="datetime64[D]")
    return np.searchsorted(x, b, side="right") > np.searchsorted(x, a, side="right")


def calendar_dates() -> dict[str, list[dt.date]]:
    """FOMC statement dates and nominal 5-year note auction dates (project calendars)."""
    f = pd.read_csv(REPO / "configs" / "calendars" / "fomc_dates.csv")
    f = f.loc[f["kind"].isin(FOMC_KINDS)]
    a = pd.read_csv(REPO / "configs" / "calendars" / "treasury_auctions_notes_bonds.csv")
    a = a.loc[(a["security_term"] == "5-Year") & (a["inflation_index_security"] == "No")]
    return {
        "fomc": sorted(pd.to_datetime(f["date"]).dt.date.tolist()),
        "auction_5y": sorted(pd.to_datetime(a["auction_date"]).dt.date.tolist()),
    }


def split_stats(net: np.ndarray, flag: np.ndarray) -> dict[str, object]:
    """Mean net and NW t inside and outside flagged weeks, and the correlation with the flag."""
    return {
        "weeks_flagged": int(flag.sum()),
        "mean_net_bp_flagged": float(net[flag].mean()),
        "nw_t_flagged": nw_t(net[flag]),
        "mean_net_bp_other": float(net[~flag].mean()),
        "nw_t_other": nw_t(net[~flag]),
        "corr_net_vs_flag": float(np.corrcoef(net, flag.astype(float))[0, 1]),
    }


def diagnostics(
    h1: pd.DataFrame,
    flags: Mapping[str, np.ndarray],
    mom_by_decision: Mapping[dt.date, float],
    fly_next: Mapping[dt.date, float],
) -> dict[str, object]:
    """Correlations with 2y and 2s10s changes, FOMC and 5y auction weeks, 12-week F momentum."""
    out: dict[str, object] = {}
    for w in WINDOWS:
        m = (h1["window"] == w).to_numpy()
        g = h1.loc[m]
        net = g["net"].to_numpy()
        dy2 = -g["r_ZT"].to_numpy()
        d2s10s = (g["r_ZT"] - g["r_ZN"]).to_numpy()
        mom = np.array([mom_by_decision[d] for d in g["decision"]])
        nxt = np.array([fly_next[d] for d in g["decision"]])
        mom_w = -np.sign(mom)  # F rose (belly cheapened) -> momentum shorts the belly
        out[w] = {
            "corr_net_vs_weekly_2y_yield_change_proxy": float(np.corrcoef(net, dy2)[0, 1]),
            "corr_net_vs_weekly_2s10s_change_proxy": float(np.corrcoef(net, d2s10s)[0, 1]),
            "fomc_weeks": split_stats(net, flags["fomc"][m]),
            "auction_5y_weeks": split_stats(net, flags["auction_5y"][m]),
            "momentum_12w_of_F": {
                "corr_mom_vs_next_week_long_belly_return": float(np.corrcoef(mom, nxt)[0, 1]),
                "gross_mean_bp_momentum_rule": float((mom_w * nxt).mean()),
                "nw_t_gross_momentum_rule": nw_t(mom_w * nxt),
                "corr_mom_vs_h1_net": float(np.corrcoef(mom, net)[0, 1]),
                "rule": "w = -sign(F_t - F_t-12) one unit, gross, no band (diagnostic only)",
            },
        }
    return out


def secondary_tests(per: Mapping[str, pd.DataFrame]) -> dict[str, dict[str, object]]:
    """The six development-only tests: one-sided NW p of mean net > 0, Holm across the six."""
    out: dict[str, dict[str, object]] = {}
    for name in SECONDARY:
        p = per[name]
        s = summarize(p.loc[p["window"] == "development"], 12.0 if name == "S5_monthly" else 52.0)
        s["p_one_sided"] = float(1 - stats.norm.cdf(num(s, "nw_t_net")))
        out[name] = s
    adj = holm([num(v, "p_one_sided") for v in out.values()])
    for v, a in zip(out.values(), adj, strict=True):
        v["holm_p"] = a
        v["pass_holm_5pct"] = bool(a < 0.05 and num(v, "mean_net_bp") > 0)
    return out


def trial_rows(
    per: Mapping[str, pd.DataFrame], variants: Mapping[str, Variant], code: str
) -> list[dict[str, object]]:
    """One record per evaluated candidate, window and metric (``trials.jsonl``)."""
    rows: list[dict[str, object]] = []
    for name, p in per.items():
        v = variants[name]
        wins = ("development",) if name in SECONDARY else tuple(WINDOWS)
        unit_metric = "net_bp_per_month" if v.freq == "month" else "net_bp_per_week"
        for w in wins:
            x = p.loc[p["window"] == w, "net"].to_numpy()
            for metric, value, unit in (
                (unit_metric, float(x.mean()), "bp"),
                ("nw_t", nw_t(x), "t"),
            ):
                rows.append(
                    {
                        "candidate_id": v.candidate_id,
                        "run_id": RUN_ID,
                        "sample": w,
                        "metric": metric,
                        "value": value,
                        "unit": unit,
                        "n_obs": len(x),
                        "cost_id": COST_ID,
                        "code": code,
                        "status": "ok",
                        "note": v.note,
                    }
                )
    return rows


def weeks_table(per: Mapping[str, pd.DataFrame], flags: Mapping[str, np.ndarray]) -> pd.DataFrame:
    """Weekly H1 table: dates, weights, z-scores, flags and derived returns only (no prices)."""
    h1 = per["H1"]
    out = pd.DataFrame(
        {
            "decision_date": h1["decision"].astype("str"),
            "next_decision_date": h1["next_decision"].astype("str"),
            "window": h1["window"],
            "z_value": h1["z_value"].round(3),
            "z_carry": h1["z_carry"].round(3),
            "signal_s": h1["signal"].round(3),
            "h1_weight": h1["weight"].round(4),
            "fomc_week": flags["fomc"],
            "auction_5y_week": flags["auction_5y"],
            "roll_in_week": h1["roll"],
            "long_belly_fly_return_bp": (2 * h1["r_ZF"] - h1["r_ZT"] - h1["r_ZN"]).round(3),
            "zt_yield_change_proxy_bp": (-h1["r_ZT"]).round(3),
            "h1_gross_bp": h1["gross"].round(3),
            "h1_net_bp": h1["net"].round(3),
            "h1_net_stress_bp": h1["net_stress"].round(3),
        }
    )
    for name in (
        "B_static",
        "H1_presample",
        "S1_value",
        "S2_carry",
        "S3_znbelly",
        "S4_pca",
        "S6_futvalue",
    ):
        s = per[name].set_index(per[name]["decision"].astype("str"))
        out[f"{name}_net_bp"] = s["net"].reindex(out["decision_date"]).round(3).to_numpy()
    return out


def data_checks(inp: Inputs, pipe: Pipeline, per: Mapping[str, pd.DataFrame]) -> dict[str, object]:
    """Week identity, listed exclusions, grid gaps, rolls, input ages and mark timing."""
    h = pipe.flies["ZT_ZF_ZN"]
    v = pipe.variants["H1"]
    scored = len(per["H1"])
    warm = [str(d) for d in h.weekly[: v.start]]
    n_cal_weeks = len(set(iso_weeks(inp.calendar)))
    listed = len(warm) + 1 + len(h.weeks_without_mark)
    if n_cal_weeks != scored + listed:
        msg = "a week was dropped silently"
        raise AssertionError(msg)
    cw = curve_at(h.weekly, h.roots, inp.gsw, inp.effr)
    dec = np.array(h.weekly, dtype="datetime64[D]")
    marks = {r: marks_of(inp.market.window_bars[r]) for r in ROOTS}
    rolls = {}
    for name, fly in pipe.flies.items():
        for leg in fly.legs:
            mins = marks[leg.root]["minute"].to_dict()
            roll_days = [d for d, x in zip(fly.grid, leg.roll, strict=True) if x]
            sw = np.array(
                [i > 0 and leg.front[i] != leg.front[i - 1] for i in range(len(fly.grid))]
            )
            absr = np.abs(leg.ret_bp)
            rolls[f"{name}/{leg.root}"] = {
                "rolls": len(roll_days),
                "new_contract_mark_not_14_59_on_roll_sessions": sum(
                    1
                    for d, i in zip(fly.grid, range(len(fly.grid)), strict=True)
                    if leg.roll[i] and mins[d, leg.held[i]] != MARK_LAST_MINUTE
                ),
                "median_abs_return_bp_switch_sessions": float(np.nanmedian(absr[sw])),
                "median_abs_return_bp_other_sessions": float(np.nanmedian(absr[~sw])),
                "returns_missing_inside_grid": int(np.isnan(leg.ret_bp[1:]).sum()),
                "ticks_32nds_by_year": {
                    str(y): sorted(
                        {
                            round(float(t) * 32, 4)
                            for t, d in zip(leg.tick, fly.grid, strict=True)
                            if d.year == y and np.isfinite(t)
                        }
                    )
                    for y in sorted({d.year for d in fly.grid})
                },
            }
    h1_marks = {r: marks[r]["minute"].to_dict() for r in h.roots}
    early = [
        str(d)
        for d in h.weekly
        if any(
            h1_marks[leg.root][d, leg.front[h.grid.index(d)]] != MARK_LAST_MINUTE for leg in h.legs
        )
    ]
    return {
        "calendar_sessions": len(inp.calendar),
        "weeks_identity": f"{n_cal_weeks} calendar weeks = {scored} scored + {len(warm)} warm-up "
        f"+ 1 last decision (no next mark in the extract) + {len(h.weeks_without_mark)} without a "
        "common mark",
        "weeks_listed": {
            "warm_up_first_and_last": [warm[0], warm[-1]],
            "warm_up_count": len(warm),
            "last_decision_no_next_mark": str(h.weekly[-1]),
            "calendar_weeks_without_common_mark": h.weeks_without_mark,
        },
        "sessions_off_grid_by_missing_leg": {
            f"{n}/{r}": [str(d) for d in days]
            for n, f in pipe.flies.items()
            for r, days in f.off_grid.items()
        },
        "grid_sessions": {n: len(f.grid) for n, f in pipe.flies.items()},
        "decisions_not_friday": [str(d) for d in h.weekly if d.weekday() != 4],
        "decisions_with_a_leg_mark_not_14_59": early,
        "max_gsw_row_age_days_at_decision": int((dec - cw.curve_date).astype(int).max()),
        "max_effr_age_days_at_decision": int((dec - cw.effr_date).astype(int).max()),
        "min_gsw_row_age_days_at_decision": int((dec - cw.curve_date).astype(int).min()),
        "legs": rolls,
    }


# ---------------------------------------------------------------------------------------- main
def load_inputs() -> Inputs:
    """Read bars, sessions, ticks, GSW and EFFR from the extract."""
    calendar = sorted(fly1.sessions()["session_date"].tolist())
    prepared = {r: prepare_root(r) for r in ROOTS}
    market = Market(
        window_bars={r: p[0] for r, p in prepared.items()},
        fronts={r: p[1] for r, p in prepared.items()},
    )
    ids = {int(i) for b in market.window_bars.values() for i in b["instrument_id"].unique()}
    return Inputs(
        market=market, calendar=calendar, ticks=load_ticks(ids), gsw=fly1.gsw(), effr=fly1.effr()
    )


def benchmark_diff(h1: pd.DataFrame, bench: pd.DataFrame) -> dict[str, object]:
    """H1 minus the static long-belly fly, per window, with its NW t."""
    if h1["decision"].tolist() != bench["decision"].tolist():
        msg = "benchmark weeks differ from H1 weeks"
        raise AssertionError(msg)
    out: dict[str, object] = {}
    for w in WINDOWS:
        m = h1["window"] == w
        d = (h1.loc[m, "net"] - bench.loc[m, "net"]).to_numpy()
        out[w] = {
            "weeks": len(d),
            "mean_bp": float(d.mean()),
            "nw_t": nw_t(d),
            "corr_h1_vs_static": float(np.corrcoef(h1.loc[m, "net"], bench.loc[m, "net"])[0, 1]),
        }
    return out


def kill_criteria(dv: Mapping[str, object], va: Mapping[str, object]) -> dict[str, object]:
    """Pre-registered kill criteria 1 and 2 (3 is the holdout, run by Claude later)."""
    k1 = num(dv, "mean_net_bp") > 0 and num(dv, "nw_t_net") >= 1.5
    k2 = num(va, "mean_net_bp") > 0
    return {
        "1_development": {
            "rule": "mean weekly net <= 0 or NW t < 1.5 -> reject",
            "mean_net_bp": dv["mean_net_bp"],
            "nw_t": dv["nw_t_net"],
            "verdict": "pass" if k1 else "reject",
        },
        "2_validation": {
            "rule": "mean weekly net <= 0 -> reject",
            "mean_net_bp": va["mean_net_bp"],
            "nw_t": va["nw_t_net"],
            "verdict": "pass" if k2 else "reject",
        },
        "3_holdout": "not run (Claude, after four studies, only if 1 and 2 pass)",
        "overall": "reject" if not (k1 and k2) else "pass development and validation",
    }


def main() -> None:
    """Run the study and write results.json, weeks.csv and trials.jsonl."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    inp = load_inputs()
    table = desk_cost.load(fly1.study_dir() / "desk_cost.toml")
    cost = {r: table[r].order_cost_bp(SIZE_K) for r in ROOTS}  # never written out
    pipe = run_pipeline(inp.market, inp.calendar, inp.ticks, inp.gsw, inp.effr)
    per = {n: periods(simulate(pipe.flies[v.fly], v, cost), v) for n, v in pipe.variants.items()}
    h1 = per["H1"]
    cal = calendar_dates()
    flags = {k: event_flag(h1, d) for k, d in cal.items()}
    h = pipe.flies["ZT_ZF_ZN"]
    f_bp = curve_at(h.weekly, h.roots, inp.gsw, inp.effr).f_bp
    mom = {
        d: float(f_bp[i] - f_bp[i - MOM_WEEKS]) if i >= MOM_WEEKS else math.nan
        for i, d in enumerate(h.weekly)
    }
    fly_week = h.week_ret @ UNIT
    fly_next = {
        d: float(fly_week[i + 1]) if i + 1 < len(h.weekly) else math.nan
        for i, d in enumerate(h.weekly)
    }

    h1_rep = per_window(h1, 52.0)
    sec = secondary_tests(per)
    dev = h1["window"] == "development"
    trial_srs = [float(h1.loc[dev, "net"].mean() / h1.loc[dev, "net"].std(ddof=1))]
    trial_srs += [num(s, "sharpe_annual_net") / math.sqrt(52) for s in sec.values()]
    pre = per["H1_presample"]
    pre_dev = pre.loc[pre["window"] == "development", "net"]
    trial_srs.append(float(pre_dev.mean() / pre_dev.std(ddof=1)))
    pca = pipe.variants["S4_pca"]
    traded = pca.weight != np.append(0.0, pca.weight[:-1])
    results = {
        "study": "FLY-1",
        "researcher": "claude",
        "round": 1,
        "run_id": RUN_ID,
        "code_sha256": code,
        "cost_id": COST_ID,
        "stress_cost_id": "tick-v1",
        "units": "per decision period, yield bp per fly unit (long belly USD 6k DV01 as two USD 3k "
        "orders, short each wing USD 3k DV01); x 3,000 = USD; net = gross - desk-v1 cost at USD 3k "
        "DV01 per order on every leg",
        "h1": h1_rep,
        "benchmark_static_long_belly": per_window(per["B_static"], 52.0),
        "h1_minus_static": benchmark_diff(h1, per["B_static"]),
        "diagnostics": diagnostics(h1, flags, mom, fly_next),
        "secondary_development": sec,
        "sensitivity_presample_history": per_window(pre, 52.0),
        "deflated_sharpe_h1_development": deflated_sharpe(h1.loc[dev, "net"].to_numpy(), trial_srs),
        "kill_criteria": kill_criteria(h1_rep["development"], h1_rep["validation"]),
        "n_variants_evaluated": len(trial_srs),
        "n_variants_note": "H1, S1-S6 and the presample sensitivity (deflated-Sharpe trials); the "
        "static benchmark is reported, not a trial",
        "first_scored_decision": {n: str(v.decisions[v.start]) for n, v in pipe.variants.items()},
        "s4_pca_wing_multipliers_at_trades": {
            "short_wing_mean": float(pca.mult[traded, 0].mean()),
            "short_wing_range": [
                float(pca.mult[traded, 0].min()),
                float(pca.mult[traded, 0].max()),
            ],
            "long_wing_mean": float(pca.mult[traded, 2].mean()),
            "long_wing_range": [float(pca.mult[traded, 2].min()), float(pca.mult[traded, 2].max())],
        },
        "causality_check": causality_check(inp, pipe),
        "data_checks": data_checks(inp, pipe, per),
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=float) + "\n")
    weeks_table(per, flags).to_csv(HERE / "weeks.csv", index=False)
    rows = trial_rows(per, pipe.variants, code)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    keys = (
        "periods",
        "mean_abs_w",
        "turnover_units_per_year",
        "mean_gross_bp",
        "mean_net_bp",
        "nw_t_net",
    )
    brief = {
        "h1": {w: {k: h1_rep[w][k] for k in keys} for w in WINDOWS},
        "kill": results["kill_criteria"],
        "secondary": {
            k: (
                round(num(v, "mean_net_bp"), 3),
                round(num(v, "nw_t_net"), 2),
                round(num(v, "holm_p"), 3),
            )
            for k, v in sec.items()
        },
    }
    print(json.dumps(brief, indent=1, default=float))


if __name__ == "__main__":
    main()
