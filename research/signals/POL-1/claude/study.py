#!/usr/bin/env python3
"""POL-1 study (Claude, round 1): government policy uncertainty and the ZT-ZN curve.

Usage (from the worktree root)::

    USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/POL-1/claude/study.py

Implements ``research/signals/POL-1/README.md``. Reads only ``ustalpha.studies.pol1``. Steps:

1. Marks (``PROCESS.md`` 2b, C1): per root and contract, the close of the last 1-minute bar starting
   14:00..14:59 New York on the session's calendar day (14:59 when present). Grid = sessions where
   ZT, ZF, ZN and ZB all have a mark of the extract's front; other sessions are listed.
2. Returns over (grid session i-1, i] in the extract's front at i (so a leg rolls at the mark of the
   last grid session before its front switches; no return spans two contracts):
   r = (P_i / P_{i-1} - 1) * 1e4 / D, yield bp per unit long DV01.
3. Decisions: the last grid session of each calendar month, 15:00 New York. GPU_{m-1} (observation
   month before the decision month) -> expanding z of log GPU from 1985-01 -> target
   clip(z, -1, 1) units -> trade only when |target - held| >= 0.25.
4. Monthly P&L per unit (one unit = USD 3k DV01 per leg), legs summed; desk cost per order at USD 3k
   DV01 per leg (|dw| orders per leg per change; |w_old| + |w_new| orders per leg at a roll); the
   tick + fee stress.
5. Statistics per window, two benchmarks (static curve, VIX rule), diagnostics, the six secondary
   tests (development, Holm), deflated Sharpe, kill criteria, a causality self-check.

Writes ``results.json`` and ``trials.jsonl`` next to this file. No price, index value or cost
parameter is written or printed: only dates, positions, z-scores and derived returns.
"""

import bisect
import datetime as dt
import hashlib
import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar
from scipy import stats

from ustalpha.data.gsw import zero_yield
from ustalpha.eval import desk_cost
from ustalpha.studies import pol1

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

HERE: Final = Path(__file__).resolve().parent
NY: Final = ZoneInfo("America/New_York")
ROOTS: Final = ("ZT", "ZF", "ZN", "ZB")
DURATION: Final = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "ZB": 11.5}  # project duration proxies
FACE: Final = {"ZT": 200_000, "ZF": 100_000, "ZN": 100_000, "ZB": 100_000}
SIZE_K: Final = 3.0  # USD k DV01 per order per leg: the only public desk size
USD_PER_BP: Final = 1000 * SIZE_K
STRESS_FEE_USD: Final = 2.50  # per contract per round trip
MARK_FIRST: Final = 14 * 60
MARK_LAST: Final = 14 * 60 + 59  # the 14:59 bar completes at 15:00
BAND: Final = 0.25
TRAIL_MONTHS: Final = 60
DAILY_SESSIONS: Final = 21
EPU_START: Final = pd.Timestamp("1985-01-01")
VIX_START: Final = pd.Timestamp("1990-01-01")
HLW_SESSION: Final = 10
HLW_LOOKBACK: Final = 126
CARRY_H: Final = 1 / 12
CARRY_MAT: Final = {"ZT": 1.9, "ZN": 7.0}
GSW_PARAMS: Final = ("BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2")
GPU_WEIGHTS: Final = {
    "Fiscal Policy (Taxes OR Spending)": 0.5,
    "3. Taxes": 0.25,
    "4. Government spending": 0.25,
}
MPU_COLUMN: Final = "2. Monetary policy"
WINDOWS: Final = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
SEED: Final = 20261204
RUN_ID: Final = "claude-r1-20261204"
COST_ID: Final = "desk-v1"

CURVE: Final = {"ZN": 1.0, "ZT": -1.0}  # +1 unit = long ZN DV01, short ZT DV01
# variant -> (legs: root -> sign per unit, signal key)
VARIANTS: Final[dict[str, tuple[dict[str, float], str]]] = {
    "H1": (CURVE, "gpu"),
    "S1_monetary": (CURVE, "mpu"),
    "S2_daily": (CURVE, "daily"),
    "S3_zt": ({"ZT": 1.0}, "gpu"),
    "S4_zn": ({"ZN": 1.0}, "gpu"),
    "S5_zfzb": ({"ZB": 1.0, "ZF": -1.0}, "gpu"),
    "S6_z60": (CURVE, "gpu60"),
    "B_static": (CURVE, "static"),
    "B_vix": (CURVE, "vix"),
}
SECONDARY: Final = ("S1_monetary", "S2_daily", "S3_zt", "S4_zn", "S5_zfzb", "S6_z60")
CANDIDATE: Final = {
    "H1": "POL-1/H1/base",
    "S1_monetary": "POL-1/S1/monetary",
    "S2_daily": "POL-1/S2/daily",
    "S3_zt": "POL-1/S3/zt",
    "S4_zn": "POL-1/S4/zn",
    "S5_zfzb": "POL-1/S5/zfzb",
    "S6_z60": "POL-1/S6/z60",
    "B_static": "POL-1/B/static-curve",
    "B_vix": "POL-1/B/vix",
}


# ------------------------------------------------------------------------------------------ data
@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Every input series the signals read (the causality check corrupts copies of these)."""

    marks: dict[str, pd.DataFrame]
    categorical: pd.DataFrame
    daily: pd.DataFrame
    vix: pd.DataFrame
    gsw: pd.DataFrame
    effr: pd.DataFrame


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Per-root arrays on the grid (index i = grid session i)."""

    sessions: list[dt.date]
    ret: dict[str, FloatArray]  # yield bp per unit long DV01 over (i-1, i]; ret[0] is NaN
    roll: dict[str, BoolArray]  # the leg rolls at session i's mark (front(i+1) != front(i))
    stress_old_bp: dict[str, FloatArray]  # half a stress round trip in the contract held into i
    stress_new_bp: dict[str, FloatArray]  # half a stress round trip in the contract held after i


def load_marks(root: str) -> pd.DataFrame:
    """15:00 New York marks per (session_date, symbol): close, instrument id, bar minute (NY)."""
    bars = pol1.bars_1m(root)
    ny = bars["ts"].dt.tz_convert(NY)
    day = pd.to_datetime(bars["session_date"].astype("str"))
    minute = ny.dt.hour * 60 + ny.dt.minute
    keep = (ny.dt.tz_localize(None).dt.normalize() == day) & minute.between(MARK_FIRST, MARK_LAST)
    sub = bars.loc[keep, ["session_date", "symbol", "instrument_id", "close"]].assign(
        minute=minute[keep]
    )
    return sub.groupby(["session_date", "symbol"], sort=True).last()


def load_fronts() -> pd.DataFrame:
    """The extract's front symbol per session (rows, ``datetime.date``) and root (columns)."""
    rolls = pd.read_parquet(pol1.study_dir() / "rolls.parquet")
    rolls = rolls.assign(session=rolls["session_date"].dt.date)
    return rolls.pivot_table(
        index="session", columns="root", values="front_symbol", aggfunc="first"
    )


def load_ticks() -> pd.DataFrame:
    """Tick (points), activation and expiration per (instrument id, symbol) of the four roots."""
    cols = ["instrument_id", "raw_symbol", "activation", "expiration", "min_price_increment"]
    t = pd.read_parquet(
        pol1.study_dir() / "instruments.parquet", columns=cols, filters=[("root", "in", ROOTS)]
    )
    t = t.assign(instrument_id=t["instrument_id"].astype("int64"))
    if t.duplicated(["instrument_id", "raw_symbol"]).any():
        msg = "an (instrument id, symbol) pair has two definitions"
        raise ValueError(msg)
    return t.set_index(["instrument_id", "raw_symbol"])


def tick_of(ticks: pd.DataFrame, iid: int, sym: str, day: dt.date) -> float:
    """Tick of a contract looked up by instrument id, symbol and date together (C1 rule)."""
    try:
        row = ticks.loc[(iid, sym)]
    except KeyError as e:
        e.add_note(f"no definition for {sym} ({iid})")
        raise
    if not row["activation"].date() <= day <= row["expiration"].date():
        msg = f"{sym} ({iid}) is not live on {day}"
        raise ValueError(msg)
    return float(row["min_price_increment"])


def lookup(
    marks: pd.DataFrame, col: str, days: Sequence[dt.date], syms: Sequence[str]
) -> FloatArray:
    """``marks[col]`` at (day, symbol) pairs; NaN where absent."""
    key = pd.MultiIndex.from_arrays([list(days), list(syms)])
    return marks[col].reindex(key).to_numpy(dtype=float)


def build_grid(marks: Mapping[str, pd.DataFrame], fronts: pd.DataFrame) -> list[dt.date]:
    """Sessions where every root has a mark of its extract front."""
    days = list(fronts.index)
    ok = np.ones(len(days), dtype=bool)
    for r in ROOTS:
        ok &= np.isfinite(lookup(marks[r], "close", days, list(fronts[r].astype("str"))))
    return [d for d, k in zip(days, ok, strict=True) if k]


def half_stress_bp(tick: FloatArray, price: FloatArray, root: str) -> FloatArray:
    """Half of one tick + fee round trip, yield bp per unit DV01."""
    rt = 1e4 * (tick / price + STRESS_FEE_USD / (price / 100 * FACE[root])) / DURATION[root]
    return rt / 2.0


def build_market(
    marks: Mapping[str, pd.DataFrame],
    fronts: pd.DataFrame,
    grid: list[dt.date],
    ticks: pd.DataFrame,
) -> Market:
    """Single-contract returns, roll flags and stress costs per root on the grid."""
    ret, roll, s_old, s_new = {}, {}, {}, {}
    n = len(grid)
    for r in ROOTS:
        front = fronts.loc[grid, r].astype("str").to_list()
        p_end = lookup(marks[r], "close", grid, front)
        p_start = np.full(n, np.nan)
        p_start[1:] = lookup(marks[r], "close", grid[:-1], front[1:])
        if not (np.isfinite(p_start[1:]).all() and np.isfinite(p_end).all()):
            msg = f"{r}: a held contract lacks a mark at an interval end (would cross a roll)"
            raise ValueError(msg)
        ret[r] = 1e4 * (p_end / p_start - 1.0) / DURATION[r]
        after = [*front[1:], front[-1]]
        roll[r] = np.array([a != b for a, b in zip(front, after, strict=True)])
        legs = {}
        for name, syms in (("old", front), ("new", after)):
            price = lookup(marks[r], "close", grid, syms)
            iid = lookup(marks[r], "instrument_id", grid, syms)
            tick = np.array(
                [tick_of(ticks, int(i), s, d) for i, s, d in zip(iid, syms, grid, strict=True)]
            )
            legs[name] = half_stress_bp(tick, price, r)
        s_old[r], s_new[r] = legs["old"], legs["new"]
    return Market(sessions=grid, ret=ret, roll=roll, stress_old_bp=s_old, stress_new_bp=s_new)


def ny_1500_utc(days: Sequence[dt.date]) -> pd.Series:
    """15:00 New York on each date, as UTC timestamps."""
    local = pd.to_datetime([str(d) for d in days]) + pd.Timedelta(hours=15)
    return pd.Series(local.tz_localize(NY).tz_convert("UTC"))


# -------------------------------------------------------------------------------------- signals
@dataclass(frozen=True, slots=True, kw_only=True)
class Decisions:
    """Monthly decisions: grid index, date and month label (``YYYY-MM``)."""

    idx: IntArray
    date: list[dt.date]
    month: list[str]


def decisions_of(grid: list[dt.date]) -> Decisions:
    """The last grid session (a session with a 15:00 mark) of every calendar month."""
    s = pd.Series(range(len(grid)), index=pd.to_datetime([str(d) for d in grid]))
    idx = [int(g.iloc[-1]) for _, g in s.groupby([s.index.year, s.index.month])]
    arr = np.array(idx, dtype=np.int64)
    return Decisions(idx=arr, date=[grid[i] for i in arr], month=[f"{grid[i]:%Y-%m}" for i in arr])


def expanding_z(x: FloatArray) -> FloatArray:
    """(x_j - mean(x_0..x_j)) / sd(x_0..x_j), ddof 1, over finite values; NaN with < 2."""
    out = np.full(len(x), np.nan)
    for j in range(len(x)):
        v = x[: j + 1][np.isfinite(x[: j + 1])]
        if len(v) >= 2 and np.isfinite(x[j]):
            sd = float(np.std(v, ddof=1))
            out[j] = (x[j] - float(v.mean())) / sd if sd > 0 else np.nan
    return out


def trailing_z(x: FloatArray, n: int) -> FloatArray:
    """(x_j - mean(x_{j-n+1}..x_j)) / their sd (ddof 1); NaN unless all n values are finite."""
    out = np.full(len(x), np.nan)
    for j in range(n - 1, len(x)):
        v = x[j - n + 1 : j + 1]
        if np.isfinite(v).all():
            sd = float(np.std(v, ddof=1))
            out[j] = (x[j] - float(v.mean())) / sd if sd > 0 else np.nan
    return out


def month_series(cat: pd.DataFrame, weights: Mapping[str, float]) -> pd.Series:
    """Log of a weighted index by observation month (``YYYY-MM``) from 1985-01; contiguous."""
    c = cat.loc[cat["date"] >= EPU_START].sort_values("date")
    idx = sum(w * c[k].astype(float) for k, w in weights.items())
    if not (np.isfinite(idx).all() and (idx > 0).all()):
        msg = "index has a non-positive or missing month"
        raise ValueError(msg)
    months = pd.PeriodIndex(c["date"], freq="M")
    if not (np.diff(months.asi8) == 1).all():
        msg = "observation months are not contiguous"
        raise ValueError(msg)
    return pd.Series(np.log(idx.to_numpy(dtype=float)), index=months.strftime("%Y-%m"))


def prev_month(m: str) -> str:
    """The calendar month before ``YYYY-MM``."""
    return (pd.Period(m, freq="M") - 1).strftime("%Y-%m")


def z_of_observations(
    log_idx: pd.Series, dec_months: Sequence[str], how: str
) -> FloatArray:  # fmt: skip
    """The z of observation month m-1 for each decision month m (expanding or trailing 60)."""
    z = (
        expanding_z(log_idx.to_numpy())
        if how == "expanding"
        else trailing_z(log_idx.to_numpy(), TRAIL_MONTHS)
    )
    zs = pd.Series(z, index=log_idx.index)
    out = zs.reindex([prev_month(m) for m in dec_months]).to_numpy(dtype=float)
    if not np.isfinite(out).all():
        msg = f"a decision has no usable observation month ({how})"
        raise ValueError(msg)
    return out


def presample_calendar(first_session: dt.date, all_sessions: Sequence[dt.date]) -> list[dt.date]:
    """Weekdays from 1984-12-01 to the day before the extract, then the extract's sessions."""
    pre = pd.bdate_range("1984-12-01", first_session - dt.timedelta(days=1)).date.tolist()
    return [*pre, *all_sessions]


def month_end_dates(
    cal: Sequence[dt.date], dec: Decisions, start: pd.Timestamp
) -> tuple[list[str], list[dt.date]]:  # fmt: skip
    """Decision dates by month: the last calendar day before the extract, then the grid's."""
    first = dec.date[0]
    s = pd.Series(list(cal), index=pd.to_datetime([str(d) for d in cal]))
    s = s.loc[(s.index >= start) & (s.index < pd.Timestamp(first.replace(day=1)))]
    pre = [(f"{g.index[-1]:%Y-%m}", g.iloc[-1]) for _, g in s.groupby(s.index.to_period("M"))]
    months = [m for m, _ in pre] + dec.month
    days = [d for _, d in pre] + dec.date
    return months, days


def daily_signal(
    daily: pd.DataFrame, cal: Sequence[dt.date], dec: Decisions
) -> FloatArray:  # fmt: skip
    """S2: log of the mean daily EPU over the 21 sessions before each month's decision; expanding z.

    Day d is usable from the next session, so the sessions t-21..t-1 are all usable at t.
    """
    val = pd.Series(daily["epu_daily"].to_numpy(dtype=float), index=daily["date"].dt.date)
    months, days = month_end_dates(cal, dec, EPU_START)
    pos = {d: i for i, d in enumerate(cal)}
    x = np.full(len(days), np.nan)
    for k, t in enumerate(days):
        i = pos[t]
        if i < DAILY_SESSIONS:
            continue
        v = val.reindex(cal[i - DAILY_SESSIONS : i]).to_numpy(dtype=float)
        if np.isfinite(v).all() and (v > 0).all():
            x[k] = math.log(float(v.mean()))
    z = expanding_z(x)
    out = z[len(months) - len(dec.month) :]
    if not np.isfinite(out).all():
        msg = "S2 undefined at a decision"
        raise ValueError(msg)
    return out


def vix_signal(vix: pd.DataFrame, dec: Decisions) -> FloatArray:
    """Benchmark (c): log VIX, the last close dated before the decision; expanding z from 1990.

    Before the extract the decision is proxied by the month's last VIX date.
    """
    v = vix.sort_values("date")
    dates = v["date"].dt.date.to_numpy()
    months, days = month_end_dates(list(dates), dec, VIX_START)
    pos = np.searchsorted(dates, np.array(days), side="left") - 1
    x = np.where(pos >= 0, np.log(v["vix"].to_numpy(dtype=float)[np.maximum(pos, 0)]), np.nan)
    z = expanding_z(x)
    out = z[len(months) - len(dec.month) :]
    if not np.isfinite(out).all():
        msg = "VIX rule undefined at a decision"
        raise ValueError(msg)
    return out


def band_path(target: FloatArray) -> FloatArray:
    """Held weight per decision: move to the target only when it is >= 0.25 away (start flat)."""
    held = np.zeros(len(target))
    w = 0.0
    for k, t in enumerate(target):
        if abs(t - w) >= BAND:
            w = float(t)
        held[k] = w
    return held


@dataclass(frozen=True, slots=True, kw_only=True)
class Signals:
    """Per-decision z (NaN for the static benchmark), target and held weight per variant."""

    z: dict[str, FloatArray]
    target: dict[str, FloatArray]
    held: dict[str, FloatArray]


def make_signals(inp: Inputs, cal: Sequence[dt.date], dec: Decisions, static_w: float) -> Signals:
    """Signals of every variant; each uses only data usable at its decision.

    ``static_w`` (benchmark b's constant weight, the development mean |w| of H1) is the one
    quantity fixed from later data; it is excluded from the causality comparison.
    """
    gpu = month_series(inp.categorical, GPU_WEIGHTS)
    mpu = month_series(inp.categorical, {MPU_COLUMN: 1.0})
    z = {
        "gpu": z_of_observations(gpu, dec.month, "expanding"),
        "gpu60": z_of_observations(gpu, dec.month, "trailing"),
        "mpu": z_of_observations(mpu, dec.month, "expanding"),
        "daily": daily_signal(inp.daily, cal, dec),
        "vix": vix_signal(inp.vix, dec),
    }
    zz, tgt, held = {}, {}, {}
    for name, (_, key) in VARIANTS.items():
        if key == "static":
            zz[name] = np.full(len(dec.idx), np.nan)
            tgt[name] = np.full(len(dec.idx), static_w)
            held[name] = tgt[name].copy()
            continue
        zz[name] = z[key]
        tgt[name] = np.clip(z[key], -1.0, 1.0)
        held[name] = band_path(tgt[name])
    return Signals(z=zz, target=tgt, held=held)


def path_of(held: FloatArray, dec: Decisions, n: int) -> FloatArray:
    """Position after each grid session's mark: the latest decision's held weight (0 before)."""
    w = np.zeros(n)
    ends = [*dec.idx[1:].tolist(), n]
    for k, (a, b) in enumerate(zip(dec.idx.tolist(), ends, strict=True)):
        w[a:b] = held[k]
    return w


# ------------------------------------------------------------------------- comparison positions
def hlw1_positions(mkt: Market, dec: Decisions) -> FloatArray:
    """HLW-1 H1 rebuilt on this grid: sign of -sum of the last 126 ZT returns at the 10th session.

    Returns the HLW-1 position in force at each POL-1 decision (decided earlier the same month;
    +1 = flattener = long ZN DV01 short ZT DV01, the same orientation as POL-1's +1).
    """
    zt = mkt.ret["ZT"]
    s = pd.Series(range(len(mkt.sessions)), index=pd.to_datetime([str(d) for d in mkt.sessions]))
    tenth = {
        f"{g.index[0]:%Y-%m}": int(g.iloc[HLW_SESSION - 1])
        for _, g in s.groupby([s.index.year, s.index.month])
        if len(g) >= HLW_SESSION
    }
    out = np.zeros(len(dec.idx))
    for k, m in enumerate(dec.month):
        i = tenth.get(m)
        if i is None or i < HLW_LOOKBACK:
            continue
        window = zt[i - HLW_LOOKBACK + 1 : i + 1]
        if np.isfinite(window).all():
            out[k] = float(np.sign(-window.sum()))
    return out


def next_fed_bday(dates: pd.Series) -> npt.NDArray[np.datetime64]:
    """The next Federal Reserve business day after each date."""
    hol = USFederalHolidayCalendar().holidays("1999-01-01", "2024-12-31").to_numpy("datetime64[D]")
    d = pd.to_datetime(dates).to_numpy("datetime64[D]")
    return np.busday_offset(d, 1, roll="forward", holidays=hol)


def carry_bp(curve: pd.DataFrame, maturity: float, funding_pct: FloatArray) -> FloatArray:
    """CARRY-1 leg carry per unit DV01 over one month (bp), EFFR funding."""
    y_t = zero_yield(curve, maturity).to_numpy(dtype=float)
    y_roll = zero_yield(curve, maturity - CARRY_H).to_numpy(dtype=float)
    return 100 * (CARRY_H * (y_t - funding_pct) + (maturity - CARRY_H) * (y_t - y_roll)) / maturity


def carry1_positions(
    grid: list[dt.date], dec: Decisions, gsw: pd.DataFrame, effr: pd.DataFrame
) -> FloatArray:  # fmt: skip
    """CARRY-1 H1 rebuilt: the weekly 2s10s slope-carry sign in force at each POL-1 decision.

    Weekly decisions are the last grid session of each ISO week; GSW rows usable from
    ``available_at``, EFFR from the next Federal Reserve business day; +1 = flattener (C > 0).
    """
    g = pd.Series(grid, index=pd.to_datetime([str(d) for d in grid]))
    iso = g.index.isocalendar()
    weekly = g.groupby([iso["year"].to_numpy(), iso["week"].to_numpy()]).last().sort_values()
    wk: list[dt.date] = sorted(weekly.tolist())
    in_force = [wk[bisect.bisect_right(wk, d) - 1] for d in dec.date]
    days = pd.to_datetime([str(d) for d in in_force]).astype("datetime64[us]")
    left = pd.DataFrame({"ts": ny_1500_utc(in_force), "day": days})
    usable = gsw.dropna(subset=list(GSW_PARAMS)).sort_values("available_at", ignore_index=True)
    curve = pd.merge_asof(
        left, usable[["available_at", *GSW_PARAMS]], left_on="ts", right_on="available_at"
    )
    e = effr.dropna(subset=["effr"]).assign(usable=next_fed_bday(effr["date"].dropna()))
    e = e.assign(usable=pd.to_datetime(e["usable"]).astype("datetime64[us]"))
    e = e.sort_values("usable", ignore_index=True)
    fund = pd.merge_asof(left, e[["usable", "effr"]], left_on="day", right_on="usable")
    r = fund["effr"].to_numpy(dtype=float)
    c = carry_bp(curve, CARRY_MAT["ZN"], r) - carry_bp(curve, CARRY_MAT["ZT"], r)
    if not np.isfinite(c).all():
        msg = "CARRY-1 carry undefined at a decision"
        raise ValueError(msg)
    return np.where(c > 0, 1.0, -1.0)


# ----------------------------------------------------------------------------------- simulation
@dataclass(frozen=True, slots=True, kw_only=True)
class Pnl:
    """Per-session P&L of one variant (bp per unit, legs summed) and per-leg gross."""

    gross: FloatArray  # over (i-1, i], from the position held after i-1
    desk: FloatArray  # orders at session i's mark
    stress: FloatArray
    leg_gross: dict[str, FloatArray]


def simulate(
    w: FloatArray, legs: Mapping[str, float], mkt: Market, cost: Mapping[str, float]
) -> Pnl:  # fmt: skip
    """Hold ``w`` between marks; orders per leg: |dw|, or |w_old| + |w_new| at the leg's roll."""
    prev = np.concatenate([[0.0], w[:-1]])
    n = len(w)
    gross, desk, stress = np.zeros(n), np.zeros(n), np.zeros(n)
    leg_gross = {}
    for r, sgn in legs.items():
        g = np.zeros(n)
        g[1:] = sgn * prev[1:] * mkt.ret[r][1:]
        if not np.isfinite(g).all():
            msg = "missing return while a position is open"
            raise ValueError(msg)
        leg_gross[r] = g
        gross += g
        rolls = mkt.roll[r]
        orders = np.where(rolls, np.abs(prev) + np.abs(w), np.abs(w - prev))
        desk += orders * cost[r]
        stress += np.where(
            rolls,
            np.abs(prev) * mkt.stress_old_bp[r] + np.abs(w) * mkt.stress_new_bp[r],
            np.abs(w - prev) * mkt.stress_new_bp[r],
        )
    return Pnl(gross=gross, desk=desk, stress=stress, leg_gross=leg_gross)


def window_of(d: dt.date) -> str:
    """Window of a decision date."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    msg = f"date {d} outside the windows"
    raise ValueError(msg)


def monthly(p: Pnl, dec: Decisions, sig_held: FloatArray, mkt: Market) -> pd.DataFrame:
    """P&L per scored month k: returns over (D_k, D_k+1], orders at [D_k, D_k+1).

    The last decision has no later mark in the extract: it is not scored (listed by the caller).
    """
    rows = []
    for k in range(len(dec.idx) - 1):
        a, b = int(dec.idx[k]), int(dec.idx[k + 1])
        rows.append(
            {
                "decision": dec.date[k],
                "month": dec.month[k],
                "window": window_of(dec.date[k]),
                "weight": float(sig_held[k]),
                "sessions": b - a,
                "gross": float(p.gross[a + 1 : b + 1].sum()),
                "desk": float(p.desk[a:b].sum()),
                "stress": float(p.stress[a:b].sum()),
                **{f"gross_{r}": float(g[a + 1 : b + 1].sum()) for r, g in p.leg_gross.items()},
                "zt_return": float(mkt.ret["ZT"][a + 1 : b + 1].sum()),
            }
        )
    out = pd.DataFrame(rows)
    out = out.assign(net=out["gross"] - out["desk"], net_stress=out["gross"] - out["stress"])
    first, last = int(dec.idx[0]), int(dec.idx[-1])
    if not (
        math.isclose(out["gross"].sum(), p.gross[first + 1 : last + 1].sum(), abs_tol=1e-9)
        and math.isclose(out["desk"].sum(), p.desk[first:last].sum(), abs_tol=1e-9)
        and p.desk[:first].sum() == 0.0
        and p.gross[: first + 1].sum() == 0.0
    ):
        msg = "monthly P&L does not reconcile with the session P&L"
        raise AssertionError(msg)
    return out


# ----------------------------------------------------------------------------------- statistics
def num(o: object) -> float:
    """A statistic stored as ``object`` back as a float (raises on a non-number)."""
    if isinstance(o, int | float | np.integer | np.floating):
        return float(o)
    msg = f"not a number: {o!r}"
    raise TypeError(msg)


def nw_lag(n: int) -> int:
    """Pre-registered Newey-West lag max(floor(4 (T/100)^(2/9)), 2)."""
    return max(math.floor(4 * (n / 100) ** (2 / 9)), 2)


def nw_t(x: FloatArray) -> float:
    """Newey-West (Bartlett) t of the mean; NaN under 6 observations."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 6:
        return math.nan
    lag = min(nw_lag(n), n - 1)
    e = v - v.mean()
    s = float(e @ e) / n
    for j in range(1, lag + 1):
        s += 2 * (1 - j / (lag + 1)) * float(e[j:] @ e[:-j]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def concentration(x: FloatArray, years: IntArray) -> dict[str, float]:
    """Best and worst month, mean without each, leave-one-year-out NW t range."""
    i_best, i_worst = int(np.argmax(x)), int(np.argmin(x))
    loyo = [nw_t(x[years != y]) for y in np.unique(years)]
    return {"best_bp": float(x[i_best]), "worst_bp": float(x[i_worst]),
            "mean_without_best_bp": float(np.delete(x, i_best).mean()),
            "mean_without_worst_bp": float(np.delete(x, i_worst).mean()),
            "loyo_nw_t_min": float(np.nanmin(loyo)),
            "loyo_nw_t_max": float(np.nanmax(loyo))}  # fmt: skip


def core_stats(net: FloatArray, gross: FloatArray, stress: FloatArray) -> dict[str, float]:
    """Monthly mean, NW t, Sharpe and hit rate of net, gross and stressed net."""
    sd, sd_g = float(np.std(net, ddof=1)), float(np.std(gross, ddof=1))
    m = float(np.mean(net))
    return {"months": len(net), "mean_gross_bp": float(np.mean(gross)),
            "nw_t_gross": nw_t(gross), "mean_net_bp": m, "nw_t_net": nw_t(net),
            "nw_lag": nw_lag(len(net)), "sd_net_bp": sd,
            "sharpe_annual_gross": float(np.mean(gross)) / sd_g * math.sqrt(12) if sd_g > 0
            else math.nan,
            "sharpe_annual_net": m / sd * math.sqrt(12) if sd > 0 else math.nan,
            "hit_rate_net": float(np.mean(net > 0)),
            "mean_net_stress_bp": float(np.mean(stress)), "nw_t_net_stress": nw_t(stress),
            "usd_per_month_3k": m * USD_PER_BP}  # fmt: skip


def years_of(days: pd.Series) -> IntArray:
    """Calendar year of each date."""
    return pd.to_datetime(days.astype("str")).dt.year.to_numpy().astype(np.int64)


def window_report(mo: pd.DataFrame, name: str) -> dict[str, object]:
    """Full monthly statistics of one window (headline, concentration, positions, by year)."""
    m = (mo["window"] == name).to_numpy()
    sel = mo.loc[m]
    years = years_of(sel["decision"])
    net = sel["net"].to_numpy()
    st: dict[str, object] = dict(
        core_stats(net, sel["gross"].to_numpy(), sel["net_stress"].to_numpy())
    )
    w = sel["weight"].to_numpy()
    w_all = mo["weight"].to_numpy()
    dw = np.abs(w_all - np.concatenate([[0.0], w_all[:-1]]))[m]
    st |= {
        "mean_abs_w": float(np.abs(w).mean()),
        "share_long_curve": float((w > 0).mean()),
        "share_short_curve": float((w < 0).mean()),
        "share_flat": float((w == 0).mean()),
        "trades": int((dw > 0).sum()),
        "mean_abs_dw_per_month": float(dw.mean()),
        "usd_per_day_3k": float(net.mean()) * USD_PER_BP / float(sel["sessions"].mean()),
        "first_decision": str(sel["decision"].iloc[0]),
        "last_decision": str(sel["decision"].iloc[-1]),
    }
    st |= concentration(net, years)
    st["by_year"] = {
        str(y): {
            "months": int((years == y).sum()),
            "mean_net_bp": float(net[years == y].mean()),
            "mean_gross_bp": float(sel["gross"].to_numpy()[years == y].mean()),
            "mean_w": float(w[years == y].mean()),
        }
        for y in np.unique(years)
    }
    return st


def diff_report(a: pd.DataFrame, b: pd.DataFrame) -> dict[str, dict[str, float]]:
    """Monthly net of ``a`` minus ``b`` per window: mean, NW t, USD."""
    out = {}
    for w in WINDOWS:
        m = (a["window"] == w).to_numpy()
        d = a.loc[m, "net"].to_numpy() - b.loc[m, "net"].to_numpy()
        out[w] = {"months": len(d), "mean_bp": float(d.mean()), "nw_t": nw_t(d),
                  "usd_per_month_3k": float(d.mean()) * USD_PER_BP}  # fmt: skip
    return out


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


def deflated_sharpe(x: FloatArray, trial_sr_annual: Sequence[float]) -> dict[str, float]:
    """Bailey and Lopez de Prado (2014): H1's monthly Sharpe against the trials' maximum."""
    n, trials = len(x), len(trial_sr_annual)
    sr = float(x.mean() / x.std(ddof=1))
    sd_trials = float(np.std(trial_sr_annual, ddof=1)) / math.sqrt(12)
    emc = 0.5772156649
    sr0 = sd_trials * ((1 - emc) * stats.norm.ppf(1 - 1 / trials)
                       + emc * stats.norm.ppf(1 - 1 / (trials * math.e)))  # fmt: skip
    sk, ku = float(stats.skew(x)), float(stats.kurtosis(x, fisher=False))
    den = math.sqrt(max(1 - sk * sr + (ku - 1) / 4 * sr**2, 1e-12))
    return {"sr_month": sr, "sr0_month": float(sr0), "trials": trials,
            "dsr": float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den))}  # fmt: skip


def secondary_family(mo: Mapping[str, pd.DataFrame]) -> dict[str, dict[str, object]]:
    """The six development tests: net statistics, one-sided p from the NW t, Holm."""
    h1 = mo["H1"]
    dev = (h1["window"] == "development").to_numpy()
    sec: dict[str, dict[str, object]] = {}
    for k in SECONDARY:
        rep = window_report(mo[k], "development")
        rep.pop("by_year")
        rep["months_same_sign_as_h1"] = int(
            (np.sign(mo[k].loc[dev, "weight"]) == np.sign(h1.loc[dev, "weight"])).sum()
        )
        rep["corr_w_with_h1"] = float(
            np.corrcoef(mo[k].loc[dev, "weight"], h1.loc[dev, "weight"])[0, 1]
        )
        sec[k] = rep
    p = [float(1 - stats.norm.cdf(num(v["nw_t_net"]))) for v in sec.values()]
    for v, pi, a in zip(sec.values(), p, holm(p), strict=True):
        v["p_one_sided"] = pi
        v["holm_p"] = a
        v["pass_holm_5pct"] = bool(a < 0.05)
    return sec


def diagnostics(
    mo: Mapping[str, pd.DataFrame], hlw: FloatArray, carry: FloatArray
) -> dict[str, object]:  # fmt: skip
    """Position correlations with HLW-1 and CARRY-1, ZN versus ZT leg shares, the ZLB share."""
    h1 = mo["H1"]
    n = len(h1)
    corr, legs = {}, {}
    for w in WINDOWS:
        m = (h1["window"] == w).to_numpy()
        hw = h1.loc[m, "weight"].to_numpy()
        corr[w] = {
            "months": int(m.sum()),
            "corr_w_vs_hlw1_position": float(np.corrcoef(hw, hlw[:n][m])[0, 1]),
            "share_same_sign_as_hlw1": float((np.sign(hw) == hlw[:n][m]).mean()),
            "corr_w_vs_carry1_position": float(np.corrcoef(hw, carry[:n][m])[0, 1]),
            "share_same_sign_as_carry1": float((np.sign(hw) == carry[:n][m]).mean()),
            "corr_net_vs_static_curve_net": float(
                np.corrcoef(h1.loc[m, "net"], mo["B_static"].loc[m, "net"])[0, 1]
            ),
            "corr_net_vs_vix_rule_net": float(
                np.corrcoef(h1.loc[m, "net"], mo["B_vix"].loc[m, "net"])[0, 1]
            ),
        }
        g_zn, g_zt = h1.loc[m, "gross_ZN"].to_numpy(), h1.loc[m, "gross_ZT"].to_numpy()
        tot = float(g_zn.sum() + g_zt.sum())
        legs[w] = {
            "mean_gross_zn_leg_bp": float(g_zn.mean()),
            "mean_gross_zt_leg_bp": float(g_zt.mean()),
            "nw_t_zn_leg": nw_t(g_zn),
            "nw_t_zt_leg": nw_t(g_zt),
            "share_of_gross_from_zn_leg": float(g_zn.sum()) / tot if tot != 0 else math.nan,
            "share_of_gross_from_zt_leg": float(g_zt.sum()) / tot if tot != 0 else math.nan,
        }
    years = years_of(h1["decision"])
    small = np.abs(h1["zt_return"].to_numpy()) < 1.0
    zlb = {str(y): float(small[years == y].mean()) for y in np.unique(years)}
    return {
        "position_correlations": corr,
        "position_note": ("HLW-1 and CARRY-1 H1 rebuilt from their READMEs on this extract (HLW-1: "
                          "sign of -sum of 126 ZT returns at the 10th session; CARRY-1: weekly "
                          "sign of GSW/EFFR 2s10s slope carry); the position in force at each "
                          "POL-1 decision; +1 = long ZN DV01 short ZT DV01 for all three"),
        "leg_attribution_h1": legs,
        "leg_note": "gross bp per month per unit; ZN leg = w r_ZN, ZT leg = -w r_ZT",
        "share_of_months_zt_moved_less_than_1bp_by_year": zlb,
    }  # fmt: skip


def kill_criteria(
    h1_rep: Mapping[str, Mapping[str, object]], vs_static: Mapping[str, Mapping[str, float]]
) -> dict[str, object]:
    """Pre-registered kill criteria 1-2 (3 is the L2 holdout, not run at L1)."""
    dv, va = h1_rep["development"], h1_rep["validation"]
    m_dev, t_dev = num(dv["mean_net_bp"]), num(dv["nw_t_net"])
    m_val = num(va["mean_net_bp"])
    k1 = m_dev > 0 and t_dev >= 1.5
    k2 = m_val > 0
    return {
        "1_development": {"rule": "mean monthly net <= 0 or NW t < 1.5 -> reject",
                          "mean_net_bp": m_dev, "nw_t": t_dev,
                          "verdict": "pass" if k1 else "reject"},
        "2_validation": {"rule": "mean monthly net <= 0 -> reject", "mean_net_bp": m_val,
                         "nw_t": va["nw_t_net"], "verdict": "pass" if k2 else "reject"},
        "3_l1_to_l2": "not reached" if not (k1 and k2) else "Grok and Antigravity study blind, "
                      "then one holdout run by Claude",
        "card_falsifier_gain_over_static_not_a_kill_criterion": dict(vs_static),
        "overall": "proceed to L2" if (k1 and k2) else "reject",
    }  # fmt: skip


# ------------------------------------------------------------------------------------ causality
def corrupt(inp: Inputs, cut: dt.date, rng: np.random.Generator) -> Inputs:
    """Copies of the inputs with everything not usable at 15:00 New York on ``cut`` randomised.

    Marks of later sessions; categorical observation months from the decision month on (month m is
    usable only at the end of m + 1); daily EPU and VIX dated on or after ``cut``; GSW rows with
    ``available_at`` after the cutoff; EFFR dated on or after ``cut`` (usable the next business
    day).
    """
    marks = {}
    for r, m in inp.marks.items():
        fut = np.array([d > cut for d in m.index.get_level_values(0)])
        close = m["close"].to_numpy(copy=True)
        close[fut] = rng.uniform(50.0, 200.0, size=int(fut.sum()))
        marks[r] = m.assign(close=close)
    cat = inp.categorical.copy()
    bad = (cat["date"] >= pd.Timestamp(cut.replace(day=1))).to_numpy()
    num = [c for c in cat.columns if c != "date"]
    cat.loc[bad, num] = rng.uniform(1.0, 900.0, size=(int(bad.sum()), len(num)))
    daily = inp.daily.copy()
    bad = (daily["date"].dt.date >= cut).to_numpy()
    daily.loc[bad, "epu_daily"] = rng.uniform(1.0, 900.0, size=int(bad.sum()))
    vix = inp.vix.copy()
    bad = (vix["date"].dt.date >= cut).to_numpy()
    vix.loc[bad, "vix"] = rng.uniform(5.0, 90.0, size=int(bad.sum()))
    gsw = inp.gsw.copy()
    bad = (gsw["available_at"] > ny_1500_utc([cut]).iloc[0]).to_numpy()
    gsw.loc[bad, list(GSW_PARAMS)] = rng.uniform(0.1, 9.0, size=(int(bad.sum()), len(GSW_PARAMS)))
    effr = inp.effr.copy()
    bad = (effr["date"].dt.date >= cut).to_numpy()
    effr.loc[bad, "effr"] = rng.uniform(-5.0, 20.0, size=int(bad.sum()))
    return Inputs(marks=marks, categorical=cat, daily=daily, vix=vix, gsw=gsw, effr=effr)


@dataclass(frozen=True, slots=True, kw_only=True)
class Built:
    """Everything derived from the inputs that the causality check compares."""

    mkt: Market
    sig: Signals
    paths: dict[str, FloatArray]
    hlw: FloatArray
    carry: FloatArray


def build(
    inp: Inputs,
    *,
    fronts: pd.DataFrame,
    grid: list[dt.date],
    ticks: pd.DataFrame,
    cal: Sequence[dt.date],
    dec: Decisions,
    static_w: float,
) -> Built:
    """Market, signals, position paths and comparison positions from one set of inputs."""
    mkt = build_market(inp.marks, fronts, grid, ticks)
    sig = make_signals(inp, cal, dec, static_w)
    paths = {k: path_of(v, dec, len(grid)) for k, v in sig.held.items()}
    return Built(mkt=mkt, sig=sig, paths=paths, hlw=hlw1_positions(mkt, dec),
                 carry=carry1_positions(grid, dec, inp.gsw, inp.effr))  # fmt: skip


def causality_check(
    inp: Inputs, base: Built, rebuild: Callable[[Inputs], Built], dec: Decisions
) -> dict[str, object]:  # fmt: skip
    """Corrupt everything not usable at each decision; signals and positions must not change."""
    rng = np.random.default_rng(SEED)
    compared = 0
    for k, cut in enumerate(dec.date):
        new = rebuild(corrupt(inp, cut, rng))
        i = int(dec.idx[k])
        for name in VARIANTS:
            if name == "B_static":
                continue
            same = (
                np.array_equal(base.paths[name][: i + 1], new.paths[name][: i + 1])
                and np.array_equal(base.sig.held[name][: k + 1], new.sig.held[name][: k + 1])
                and np.array_equal(
                    base.sig.z[name][: k + 1], new.sig.z[name][: k + 1], equal_nan=True
                )
            )
            if not same:
                msg = f"causality violated: {name} at {cut}"
                raise AssertionError(msg)
            compared += i + 1
        if not (
            np.array_equal(base.hlw[: k + 1], new.hlw[: k + 1])
            and np.array_equal(base.carry[: k + 1], new.carry[: k + 1])
        ):
            msg = f"causality violated: comparison positions at {cut}"
            raise AssertionError(msg)
    return {"cutoffs": len(dec.date), "position_values_compared": compared, "passed": True,
            "corrupted": ("every 15:00 mark of a later session (all contracts of the four roots); "
                          "categorical EPU observation months >= the decision month; daily EPU and "
                          "VIX dated on or after the decision date; GSW rows with available_at "
                          "after 15:00 NY; EFFR dated on or after the decision date"),
            "excluded": "B_static (its constant weight is the development mean |w|, by design)",
            "also_checked": "HLW-1 and CARRY-1 comparison positions"}  # fmt: skip


# ----------------------------------------------------------------------------------------- main
def clean(o: object) -> object:
    """JSON-safe copy: NaN and inf become None, numpy scalars become Python numbers."""
    match o:
        case dict():
            return {str(k): clean(v) for k, v in o.items()}
        case list() | tuple():
            return [clean(v) for v in o]
        case np.generic():
            return clean(o.item())
        case float() if not math.isfinite(o):
            return None
        case _:
            return o


def trial(
    cid: str, sample: str, metric: str, value: float, *, unit: str, n_obs: int, code: str, note: str
) -> dict[str, object]:
    """One trials.jsonl record."""
    ok = math.isfinite(value)
    return {"candidate_id": cid, "run_id": RUN_ID, "sample": sample, "metric": metric,
            "value": value if ok else None, "unit": unit, "n_obs": n_obs, "cost_id": COST_ID,
            "code": code, "status": "ok" if ok else "failed", "note": note}  # fmt: skip


def write_trials(
    reps: Mapping[str, Mapping[str, Mapping[str, object]]],
    sec: Mapping[str, Mapping[str, object]],
    code: str,
) -> int:
    """trials.jsonl: one record per evaluated variant, window and metric; returns the count."""
    recs = []
    notes = {"H1": "primary", "B_static": "benchmark (b), not a test",
             "B_vix": "benchmark (c), not a test"}  # fmt: skip
    metrics = (("net_bp_per_month", "mean_net_bp", "bp"), ("nw_t", "nw_t_net", "t"))
    for k, note in notes.items():
        for w in WINDOWS:
            r = reps[k][w]
            for metric, key, unit in metrics:
                recs.append(
                    trial(
                        CANDIDATE[k],
                        w,
                        metric,
                        num(r[key]),
                        unit=unit,
                        n_obs=int(num(r["months"])),
                        code=code,
                        note=note,
                    )
                )
    for k, v in sec.items():
        note = (
            f"secondary (development only); one-sided p {num(v['p_one_sided']):.4f}, "
            f"Holm p {num(v['holm_p']):.4f}"
        )
        for metric, key, unit in metrics:
            recs.append(trial(CANDIDATE[k], "development", metric, num(v[key]), unit=unit,
                              n_obs=int(num(v["months"])), code=code, note=note))  # fmt: skip
    (HERE / "trials.jsonl").write_text("".join(json.dumps(clean(r)) + "\n" for r in recs))
    return len(recs)


def h1_month_table(mo: pd.DataFrame, sig: Signals) -> list[dict[str, object]]:
    """Per scored month: date, window, z, target, held weight and derived returns (bp per unit)."""
    n = len(mo)
    return [
        {
            "decision": str(r.decision),
            "window": r.window,
            "z": round(float(z), 2),
            "target_w": round(float(t), 3),
            "held_w": round(num(r.weight), 3),
            "gross_bp": round(num(r.gross), 3),
            "net_bp": round(num(r.net), 3),
            "net_stress_bp": round(num(r.net_stress), 3),
        }
        for r, z, t in zip(mo.itertuples(), sig.z["H1"][:n], sig.target["H1"][:n], strict=True)
    ]


def main() -> None:
    """Run the study and write results.json and trials.jsonl."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    inp = Inputs(
        marks={r: load_marks(r) for r in ROOTS},
        categorical=pol1.epu_categorical(),
        daily=pol1.epu_daily(),
        vix=pol1.vix(),
        gsw=pol1.gsw(),
        effr=pol1.effr(),
    )
    fronts = load_fronts()
    grid = build_grid(inp.marks, fronts)
    ticks = load_ticks()
    dec = decisions_of(grid)
    if dec.idx[-1] != len(grid) - 1:
        msg = "the extract has marks after the last decision: the final month would be partial"
        raise AssertionError(msg)
    sess = pol1.sessions()
    cal = presample_calendar(sess["session_date"].iloc[0], list(sess["session_date"]))
    table = desk_cost.load(pol1.study_dir() / "desk_cost.toml")
    cost = {r: table[r].order_cost_bp(SIZE_K) for r in ROOTS}  # never written out

    # benchmark (b)'s weight: H1's development mean |w| (static_w does not affect H1 itself)
    pre = build(inp, fronts=fronts, grid=grid, ticks=ticks, cal=cal, dec=dec, static_w=0.0)
    scored = np.array([window_of(d) == "development" for d in dec.date[:-1]])
    static_w = float(np.abs(pre.sig.held["H1"][:-1][scored]).mean())
    base = build(inp, fronts=fronts, grid=grid, ticks=ticks, cal=cal, dec=dec, static_w=static_w)
    mkt, sig = base.mkt, base.sig

    mo = {
        k: monthly(simulate(base.paths[k], legs, mkt, cost), dec, sig.held[k], mkt)
        for k, (legs, _) in VARIANTS.items()
    }
    h1 = mo["H1"]
    all_months = sorted({f"{d:%Y-%m}" for d in sess["session_date"]})
    if dec.month != all_months:
        msg = "a calendar month of the extract has no decision"
        raise AssertionError(msg)
    excluded = {dec.month[-1]: "last decision: no later 15:00 mark in the extract (2023 removed)"}
    if len(h1) + len(excluded) != len(all_months):
        msg = "months != scored + listed exclusions"
        raise AssertionError(msg)

    reps = {k: {w: window_report(mo[k], w) for w in WINDOWS} for k in ("H1", "B_static", "B_vix")}
    vs_static, vs_vix = diff_report(h1, mo["B_static"]), diff_report(h1, mo["B_vix"])
    sec = secondary_family(mo)
    dev = (h1["window"] == "development").to_numpy()
    srs = [num(reps[k]["development"]["sharpe_annual_net"]) for k in ("H1", "B_static", "B_vix")]
    srs += [num(v["sharpe_annual_net"]) for v in sec.values()]
    dsr = deflated_sharpe(h1.loc[dev, "net"].to_numpy(), srs)
    kill = kill_criteria(reps["H1"], vs_static)

    def rebuild(x: Inputs) -> Built:
        return build(x, fronts=fronts, grid=grid, ticks=ticks, cal=cal, dec=dec, static_w=static_w)

    causal = causality_check(inp, base, rebuild, dec)
    grid_set = set(grid)
    last_ext = {
        f"{g.iloc[-1]:%Y-%m}": g.iloc[-1].date()
        for _, g in pd.Series(pd.to_datetime([str(d) for d in sess["session_date"]])).groupby(
            lambda i: f"{sess['session_date'].iloc[i]:%Y-%m}"
        )
    }
    checks = {
        "grid_sessions": len(grid),
        "extract_sessions": len(sess),
        "sessions_without_a_common_15h_mark_listed": [
            str(d) for d in sess["session_date"] if d not in grid_set
        ],
        "decision_months_where_last_marked_session_is_not_last_extract_session": {
            m: str(d) for m, d in zip(dec.month, dec.date, strict=True) if last_ext[m] != d
        },
        "rolls_per_root": {r: int(mkt.roll[r].sum()) for r in ROOTS},
        "rolls_on_decision_sessions": {r: int(mkt.roll[r][dec.idx].sum()) for r in ROOTS},
        "mark_rows_not_from_the_14_59_bar": {
            r: int((inp.marks[r]["minute"] < MARK_LAST).sum()) for r in ROOTS
        },
        "month_identity": (
            f"{len(all_months)} calendar months = {len(h1)} scored + {len(excluded)} listed"
        ),
        "excluded_months": excluded,
        "static_benchmark_weight": static_w,
        "epu_vintage": "download of 2026-12-04 (indices are revised; vintage per manifest)",
        "categorical_last_observation_month": f"{inp.categorical['date'].max():%Y-%m}",
        "h1_z_range_scored": [float(sig.z["H1"][:-1].min()), float(sig.z["H1"][:-1].max())],
        "h1_months_at_clip": int((np.abs(sig.z["H1"][:-1]) >= 1.0).sum()),
    }
    results = {
        "study": "POL-1", "researcher": "claude", "round": 1, "run_id": RUN_ID,
        "code_sha256": code, "cost_id": COST_ID, "stress_id": "tick-v1",
        "units": ("monthly P&L in yield bp per unit (one unit = USD 3k DV01 per leg; legs summed); "
                  "USD at one unit"),
        "h1": reps["H1"],
        "benchmark_b_static_curve": reps["B_static"],
        "h1_minus_static_curve": vs_static,
        "benchmark_c_vix_rule": reps["B_vix"],
        "h1_minus_vix_rule": vs_vix,
        "diagnostics": diagnostics(mo, base.hlw, base.carry),
        "secondary_development": sec,
        "deflated_sharpe_h1_development": dsr,
        "kill_criteria": kill,
        "n_variants_evaluated": len(VARIANTS),
        "causality_check": causal,
        "data_checks": checks,
        "h1_months": h1_month_table(h1, sig),
    }  # fmt: skip
    n_trials = write_trials(reps, sec, code)
    results["trials_records"] = n_trials
    (HERE / "results.json").write_text(json.dumps(clean(results), indent=1) + "\n")

    keys = ("months", "mean_gross_bp", "mean_net_bp", "nw_t_net", "mean_net_stress_bp",
            "sharpe_annual_net", "mean_abs_w", "share_long_curve")  # fmt: skip
    summary = {
        "h1": {w: {k: v[k] for k in keys} for w, v in reps["H1"].items()},
        "static": {w: (v["mean_net_bp"], v["nw_t_net"]) for w, v in reps["B_static"].items()},
        "vix": {w: (v["mean_net_bp"], v["nw_t_net"]) for w, v in reps["B_vix"].items()},
        "h1_minus_static": vs_static, "h1_minus_vix": vs_vix, "kill": kill["overall"],
        "secondary": {k: (v["mean_net_bp"], v["nw_t_net"], v["holm_p"]) for k, v in sec.items()},
        "dsr": dsr, "causality": causal["passed"],
    }  # fmt: skip
    print(json.dumps(clean(summary), indent=1))


if __name__ == "__main__":
    main()
