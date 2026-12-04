#!/usr/bin/env python3
"""HLW-1 study (Claude, round 1): fade the long end's excess sensitivity to short-rate moves.

Usage (from the worktree root)::

    USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/HLW-1/claude/study.py

Implements ``research/signals/HLW-1/README.md`` (marks and returns from TSM-1 section 1). Reads
only ``ustalpha.studies.hlw1`` and ``configs/calendars/fomc_dates.csv``. Steps:

1. Marks: per root and contract, the close of the last 1-minute bar starting 14:00..14:59 New York
   on the session's calendar day (14:59 when present). Grid = sessions where ZT, ZF and ZN all have
   a front mark; other sessions are listed.
2. Returns: the return over (grid session i-1, i] is measured in the extract's front at i, so the
   position rolls at the mark of the last grid session before the front switches and no return
   spans two contracts. r = (P_i / P_{i-1} - 1) * 1e4 / D (yield bp per unit long DV01).
3. Decisions: the 10th grid session of each calendar month, 15:00 New York. Delta-L (bp, + = the
   2-year rose) = -sum of the last 126 ZT returns. H1 holds +1 (flattener: long ZN DV01, short ZT
   DV01) when Delta-L > 0, -1 when < 0, 0 otherwise, to the next decision.
4. P&L per month in yield bp per USD 3k DV01 per leg (legs summed); desk cost per order at USD 3k
   DV01 per leg (reversal 2, entry or exit 1, roll 2 orders per leg); the tick + fee stress.
5. Statistics per window, the static flattener benchmark, three diagnostics, the seven secondary
   tests (development, Holm), kill criteria, a causality self-check. Writes ``results.json``,
   ``trials.jsonl`` and ``months.csv`` next to this file. No price, yield or cost parameter is
   written or printed: only signs, z-scores and derived returns.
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
import numpy.typing as npt
import pandas as pd
import pyarrow.parquet as pq
from scipy import stats

from ustalpha.data.gsw import zero_yield
from ustalpha.eval import desk_cost
from ustalpha.studies import hlw1

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

HERE: Final = Path(__file__).resolve().parent
REPO: Final = HERE.parents[3]
FOMC_CSV: Final = REPO / "configs" / "calendars" / "fomc_dates.csv"
NY: Final = ZoneInfo("America/New_York")
ROOTS: Final = ("ZT", "ZF", "ZN")
DURATION: Final = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3}  # project duration proxies (TSM-1 section 1)
FACE: Final = {"ZT": 200_000, "ZF": 100_000, "ZN": 100_000}
SIZE_K: Final = 3.0  # USD k DV01 per order per leg: the only public desk size
USD_PER_BP: Final = 1000 * SIZE_K
STRESS_FEE_USD: Final = 2.50  # per contract per round trip
MARK_FIRST: Final = 14 * 60  # a session with no bar starting 14:00..14:59 New York has no mark
MARK_LAST: Final = 14 * 60 + 59  # the 14:59 bar completes at 15:00
DECISION_SESSION: Final = 10
LOOKBACK: Final = 126
IMPULSE_WINDOW: Final = 252
IMPULSE_Q: Final = 0.9
IMPULSE_HOLD: Final = 20
WINDOWS: Final = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
SEED: Final = 20261204
RUN_ID: Final = "claude-r1-20261204"
COST_ID: Final = "desk-v1"
GSW_PARAMS: Final = ("BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2")

# variant name -> (long-end root, short-end root); weight +1 = flattener (long the long-end DV01)
MONTHLY: Final = {
    "H1": ("ZN", "ZT"),
    "S1_lookback21": ("ZN", "ZT"),
    "S2_lookback63": ("ZN", "ZT"),
    "S3_lookback252": ("ZN", "ZT"),
    "S4_zf": ("ZF", "ZT"),
    "S5_scaled": ("ZN", "ZT"),
    "S7_gsw1y": ("ZN", "ZT"),
    "D1_ex_fomc": ("ZN", "ZT"),
    "B_static_flattener": ("ZN", "ZT"),
}
SECONDARY: Final = (
    "S1_lookback21",
    "S2_lookback63",
    "S3_lookback252",
    "S4_zf",
    "S5_scaled",
    "S6_impulse",
    "S7_gsw1y",
)
CANDIDATE: Final = {
    "H1": "HLW-1/H1/base",
    "S1_lookback21": "HLW-1/S1/lookback21",
    "S2_lookback63": "HLW-1/S2/lookback63",
    "S3_lookback252": "HLW-1/S3/lookback252",
    "S4_zf": "HLW-1/S4/zf",
    "S5_scaled": "HLW-1/S5/scaled",
    "S6_impulse": "HLW-1/S6/impulse",
    "S7_gsw1y": "HLW-1/S7/gsw1y",
    "D1_ex_fomc": "HLW-1/D1/ex-fomc",
    "B_static_flattener": "HLW-1/B/static-flattener",
}


# ------------------------------------------------------------------------------------------ data
@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Per-root arrays on the grid (index i = grid session i)."""

    sessions: list[dt.date]
    ret: dict[str, FloatArray]  # yield bp per unit long DV01 over (i-1, i]; ret[0] is NaN
    roll: dict[str, BoolArray]  # the leg rolls at session i's mark (front(i+1) != front(i))
    stress_order_bp: dict[str, FloatArray]  # half of one tick + fee round trip, at session i


def load_marks(root: str) -> pd.DataFrame:
    """15:00 New York marks per (session_date, symbol): close, instrument id, bar minute (NY)."""
    bars = hlw1.bars_1m(root)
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
    rolls = pd.read_parquet(hlw1.study_dir() / "rolls.parquet")
    rolls = rolls.assign(session=rolls["session_date"].dt.date)
    return rolls.pivot_table(
        index="session", columns="root", values="front_symbol", aggfunc="first"
    )


def load_ticks() -> dict[int, float]:
    """Minimum price increment (points) per futures instrument id."""
    table = pq.read_table(
        hlw1.study_dir() / "instruments.parquet",
        columns=["instrument_id", "min_price_increment"],
    ).to_pandas()
    return table.groupby("instrument_id")["min_price_increment"].first().to_dict()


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


def build_market(
    marks: Mapping[str, pd.DataFrame],
    fronts: pd.DataFrame,
    grid: list[dt.date],
    ticks: Mapping[int, float],
) -> Market:
    """Single-contract returns, roll flags and stress cost per root on the grid."""
    ret, roll, stress = {}, {}, {}
    n = len(grid)
    for r in ROOTS:
        front = fronts.loc[grid, r].astype("str").to_list()
        p_end = lookup(marks[r], "close", grid, front)
        p_start = np.full(n, np.nan)
        p_start[1:] = lookup(marks[r], "close", grid[:-1], front[1:])
        if not np.isfinite(p_start[1:]).all() or not np.isfinite(p_end).all():
            msg = (
                f"{r}: a held contract lacks a mark at an interval end (return would cross a roll)"
            )
            raise ValueError(msg)
        ret[r] = 1e4 * (p_end / p_start - 1.0) / DURATION[r]
        held_after = [*front[1:], front[-1]]
        roll[r] = np.array([a != b for a, b in zip(front, held_after, strict=True)])
        p_after = lookup(marks[r], "close", grid, held_after)
        iid = lookup(marks[r], "instrument_id", grid, held_after)
        tick = np.array([ticks[int(i)] for i in iid], dtype=float)
        rt = 1e4 * (tick / p_after + STRESS_FEE_USD / (p_after / 100 * FACE[r])) / DURATION[r]
        stress[r] = rt / 2.0
    return Market(sessions=grid, ret=ret, roll=roll, stress_order_bp=stress)


def corrupt_marks(
    marks: Mapping[str, pd.DataFrame], cut: dt.date, rng: np.random.Generator
) -> dict[str, pd.DataFrame]:
    """Copies of the marks with every close of a session after ``cut`` replaced at random."""
    out = {}
    for r, m in marks.items():
        fut = np.array([d > cut for d in m.index.get_level_values(0)])
        close = m["close"].to_numpy(copy=True)
        close[fut] = rng.uniform(50.0, 200.0, size=int(fut.sum()))
        out[r] = m.assign(close=close)
    return out


def ny_1500_utc(days: Sequence[dt.date]) -> pd.Series:
    """15:00 New York on each date, as UTC timestamps."""
    local = pd.to_datetime([str(d) for d in days]) + pd.Timedelta(hours=15)
    return pd.Series(local.tz_localize(NY).tz_convert("UTC"))


# -------------------------------------------------------------------------------------- signals
@dataclass(frozen=True, slots=True, kw_only=True)
class Decisions:
    """Monthly decisions: grid index, date, month label and window ('' before the scored set)."""

    idx: IntArray
    date: list[dt.date]
    month: list[str]


def decisions_of(grid: list[dt.date]) -> Decisions:
    """The 10th grid session of every calendar month in the grid."""
    s = pd.Series(range(len(grid)), index=pd.to_datetime([str(d) for d in grid]))
    idx = []
    for _, g in s.groupby([s.index.year, s.index.month]):
        if len(g) < DECISION_SESSION:
            msg = f"month {g.index[0]:%Y-%m} has fewer than {DECISION_SESSION} grid sessions"
            raise ValueError(msg)
        idx.append(int(g.iloc[DECISION_SESSION - 1]))
    arr = np.array(idx, dtype=np.int64)
    return Decisions(idx=arr, date=[grid[i] for i in arr], month=[f"{grid[i]:%Y-%m}" for i in arr])


def trailing_sum(x: FloatArray, n: int) -> FloatArray:
    """Sum of ``x[i-n+1..i]``; NaN unless all n values exist (uses data <= i only)."""
    ok = np.isfinite(x)
    c = np.concatenate([[0.0], np.cumsum(np.where(ok, x, 0.0))])
    k = np.concatenate([[0], np.cumsum(ok)])
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        i = np.arange(n - 1, len(x))
        s = c[i + 1] - c[i + 1 - n]
        full = (k[i + 1] - k[i + 1 - n]) == n
        out[i] = np.where(full, s, np.nan)
    return out


def sign_weight(x: FloatArray) -> FloatArray:
    """+1 if x > 0, -1 if x < 0, 0 if x == 0 or missing."""
    return np.sign(np.nan_to_num(x, nan=0.0))


def expanding_z(x: FloatArray, min_prior: int = 2) -> FloatArray:
    """x_k / sd(x_j, j < k), ddof 1, finite earlier values; NaN with < ``min_prior`` of them."""
    out = np.full(len(x), np.nan)
    for k in range(len(x)):
        prior = x[:k][np.isfinite(x[:k])]
        if len(prior) >= min_prior and np.isfinite(x[k]):
            sd = float(np.std(prior, ddof=1))
            out[k] = x[k] / sd if sd > 0 else np.nan
    return out


def gsw_change_bp(
    gsw: pd.DataFrame, grid: list[dt.date], dec: Decisions, maturity: float = 1.0
) -> FloatArray:
    """GSW zero change (bp, default 1-year): row usable at 15:00 of t minus that at t - 126."""
    usable = gsw.dropna(subset=list(GSW_PARAMS)).sort_values("available_at", ignore_index=True)
    y1 = usable.assign(y1=zero_yield(usable, maturity))[["available_at", "y1"]]

    def at(days: Sequence[dt.date]) -> FloatArray:
        left = pd.DataFrame({"ts": ny_1500_utc(days), "k": range(len(days))})
        m = pd.merge_asof(
            left.sort_values("ts"), y1, left_on="ts", right_on="available_at", direction="backward"
        )
        return m.sort_values("k")["y1"].to_numpy(dtype=float)

    ok = dec.idx >= LOOKBACK
    out = np.full(len(dec.idx), np.nan)
    now = at([grid[i] for i in dec.idx[ok]])
    then = at([grid[i - LOOKBACK] for i in dec.idx[ok]])
    out[ok] = 100.0 * (now - then)
    return out


def fomc_sessions(grid: list[dt.date]) -> BoolArray:
    """Grid sessions whose 15:00-to-15:00 return contains an FOMC statement (scheduled or not)."""
    cal = pd.read_csv(FOMC_CSV)
    days = pd.to_datetime(cal.loc[cal["kind"].str.contains("statement"), "date"]).dt.date
    g = np.array(grid, dtype="datetime64[D]")
    pos = np.searchsorted(g, np.array(sorted(days), dtype="datetime64[D]"), side="left")
    mask = np.zeros(len(grid), dtype=bool)
    mask[pos[pos < len(grid)]] = True
    return mask


@dataclass(frozen=True, slots=True, kw_only=True)
class Signals:
    """Per-decision Delta-L (bp) and weights per monthly variant; impulse trades for S6."""

    dl: dict[str, FloatArray]
    weight: dict[str, FloatArray]
    z126: FloatArray
    first_scored: int  # position in Decisions of the first decision with 126 returns
    trades: list[tuple[int, int, int, float]]  # (impulse session, entry, exit, +1 flattener)


def impulse_trades(ret_zt: FloatArray, start: int) -> list[tuple[int, int, int, float]]:
    """S6: 2-session ZT-implied 2-year change above the trailing 90th percentile of |change|.

    The change at i uses returns i-1 and i; the threshold uses the 252 changes at i-252..i-1.
    Entry at i+1's mark, exit at i+21's (truncated at the last grid session); impulses at sessions
    where a position is open (entry <= session < exit) are skipped; impulses before ``start`` too.
    """
    n = len(ret_zt)
    c2 = -trailing_sum(ret_zt, 2)
    a = np.abs(c2)
    trades = []
    free_from = start
    for i in range(max(start, IMPULSE_WINDOW + 2), n - 1):
        if i < free_from:
            continue
        prev = a[i - IMPULSE_WINDOW : i]
        if not (np.isfinite(prev).all() and np.isfinite(a[i])):
            continue
        if a[i] > np.quantile(prev, IMPULSE_Q):
            entry, exit_ = i + 1, min(i + 1 + IMPULSE_HOLD, n - 1)
            trades.append((i, entry, exit_, float(np.sign(c2[i]))))
            free_from = exit_
    return trades


def make_signals(
    mkt: Market, dec: Decisions, gsw: pd.DataFrame, fomc: BoolArray
) -> Signals:  # fmt: skip
    """Per-decision weight of every variant (+1 flattener); data usable at each decision only."""
    zt = mkt.ret["ZT"]
    dl = {
        "H1": -trailing_sum(zt, LOOKBACK)[dec.idx],
        "S1_lookback21": -trailing_sum(zt, 21)[dec.idx],
        "S2_lookback63": -trailing_sum(zt, 63)[dec.idx],
        "S3_lookback252": -trailing_sum(zt, 252)[dec.idx],
        "S7_gsw1y": gsw_change_bp(gsw, mkt.sessions, dec),
    }
    ex = np.where(fomc, 0.0, zt)
    ex[~np.isfinite(zt)] = np.nan
    dl["D1_ex_fomc"] = -trailing_sum(ex, LOOKBACK)[dec.idx]
    valid = np.flatnonzero(np.isfinite(dl["H1"]))
    first = int(valid[0])
    z = expanding_z(dl["H1"])
    w = {k: sign_weight(v) for k, v in dl.items()}
    w["S4_zf"] = w["H1"].copy()
    w["S5_scaled"] = np.clip(np.nan_to_num(z, nan=0.0), -1.0, 1.0)
    w["B_static_flattener"] = np.ones(len(dec.idx))
    for v in w.values():
        v[:first] = 0.0  # every variant starts at H1's first scored decision
    trades = impulse_trades(zt, int(dec.idx[first]))
    return Signals(dl=dl, weight=w, z126=z, first_scored=first, trades=trades)


def path_monthly(weights: FloatArray, dec: Decisions, n: int) -> FloatArray:
    """Position after each grid session's mark: the latest decision's weight; 0 at the end."""
    w = np.zeros(n)
    ends = [*dec.idx[1:].tolist(), n - 1]
    for k, (a, b) in enumerate(zip(dec.idx.tolist(), ends, strict=True)):
        w[a:b] = weights[k]
    w[n - 1] = 0.0
    return w


def path_trades(trades: Sequence[tuple[int, int, int, float]], n: int) -> FloatArray:
    """Position after each grid session's mark for the impulse trades."""
    w = np.zeros(n)
    for _, entry, exit_, sgn in trades:
        w[entry:exit_] = sgn
    return w


def all_paths(sig: Signals, dec: Decisions, n: int) -> dict[str, FloatArray]:
    """Position paths of every variant (+1 = one unit flattener after the mark)."""
    out = {k: path_monthly(v, dec, n) for k, v in sig.weight.items()}
    out["S6_impulse"] = path_trades(sig.trades, n)
    return out


# ----------------------------------------------------------------------------------- simulation
@dataclass(frozen=True, slots=True, kw_only=True)
class Pnl:
    """Per-session P&L of one variant (bp per USD 3k DV01 per leg, legs summed)."""

    gross: FloatArray  # over (i-1, i], from the position held after i-1
    desk: FloatArray  # orders at session i's mark
    stress: FloatArray
    curve: FloatArray  # unit flattener return r_long - r_short over (i-1, i]
    long_ret: FloatArray


def simulate(
    w: FloatArray, long_r: str, short_r: str, mkt: Market, cost: Mapping[str, float]
) -> Pnl:
    """Hold ``w`` between marks; orders: |dw| per leg, or |w_old| + |w_new| at the leg's roll."""
    curve = mkt.ret[long_r] - mkt.ret[short_r]
    prev = np.concatenate([[0.0], w[:-1]])
    gross = np.zeros(len(w))
    gross[1:] = prev[1:] * curve[1:]
    if not np.isfinite(gross).all():
        msg = "missing return while a position is open"
        raise ValueError(msg)
    desk = np.zeros(len(w))
    stress = np.zeros(len(w))
    for r in (long_r, short_r):
        orders = np.where(mkt.roll[r], np.abs(prev) + np.abs(w), np.abs(w - prev))
        desk += orders * cost[r]
        stress += orders * mkt.stress_order_bp[r]
    return Pnl(gross=gross, desk=desk, stress=stress, curve=curve, long_ret=mkt.ret[long_r])


def window_of(d: dt.date) -> str:
    """Window of a decision date."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    msg = f"date {d} outside the windows"
    raise ValueError(msg)


def monthly(p: Pnl, dec: Decisions, first: int, weights: FloatArray) -> pd.DataFrame:
    """P&L per scored month k: returns over (D_k, D_k+1], orders at [D_k, D_k+1).

    The last month ends at the last grid session, where the position is closed (its exit orders
    included): the extract holds no later mark.
    """
    n = len(p.gross)
    starts = dec.idx[first:]
    ends = [*starts[1:].tolist(), n - 1]
    rows = []
    for k, (a, b) in enumerate(zip(starts.tolist(), ends, strict=True)):
        c_end = b + 1 if k == len(starts) - 1 else b
        rows.append(
            {
                "decision": dec.date[first + k],
                "month": dec.month[first + k],
                "window": window_of(dec.date[first + k]),
                "weight": float(weights[first + k]),
                "sessions": b - a,
                "gross": float(p.gross[a + 1 : b + 1].sum()),
                "desk": float(p.desk[a:c_end].sum()),
                "stress": float(p.stress[a:c_end].sum()),
                "curve": float(p.curve[a + 1 : b + 1].sum()),
                "d10y_proxy": float(-p.long_ret[a + 1 : b + 1].sum()),
                "truncated": k == len(starts) - 1,
            }
        )
    out = pd.DataFrame(rows)
    out = out.assign(net=out["gross"] - out["desk"], net_stress=out["gross"] - out["stress"])
    first_i = int(starts[0])
    if not (
        math.isclose(out["gross"].sum(), p.gross[first_i + 1 :].sum(), abs_tol=1e-9)
        and math.isclose(out["desk"].sum(), p.desk[first_i:].sum(), abs_tol=1e-9)
        and p.desk[:first_i].sum() == 0.0
    ):
        msg = "monthly P&L does not reconcile with the session P&L"
        raise AssertionError(msg)
    return out


def per_trade(
    p: Pnl, trades: Sequence[tuple[int, int, int, float]], grid: list[dt.date]
) -> pd.DataFrame:
    """P&L per impulse trade: returns over (entry, exit], orders at [entry, exit]."""
    rows = [
        {
            "impulse": grid[i],
            "window": window_of(grid[i]),
            "sign": sgn,
            "sessions": b - a,
            "gross": float(p.gross[a + 1 : b + 1].sum()),
            "desk": float(p.desk[a : b + 1].sum()),
            "stress": float(p.stress[a : b + 1].sum()),
        }
        for i, a, b, sgn in trades
    ]
    out = pd.DataFrame(rows)
    return out.assign(net=out["gross"] - out["desk"], net_stress=out["gross"] - out["stress"])


# ----------------------------------------------------------------------------------- statistics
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


def nw_slope(x: FloatArray, y: FloatArray) -> dict[str, float]:
    """OLS y = a + b x with a Newey-West (Bartlett, pre-registered lag) t of b."""
    ok = np.isfinite(x) & np.isfinite(y)
    xv, yv = x[ok], y[ok]
    n = len(xv)
    design = np.column_stack([np.ones(n), xv])
    xtx_inv = np.linalg.inv(design.T @ design)
    beta = xtx_inv @ design.T @ yv
    u = yv - design @ beta
    g = design * u[:, None]
    s = g.T @ g
    lag = nw_lag(n)
    for j in range(1, lag + 1):
        gj = g[j:].T @ g[:-j]
        s += (1 - j / (lag + 1)) * (gj + gj.T)
    cov = xtx_inv @ s @ xtx_inv
    r2 = 1 - float(u @ u) / float(((yv - yv.mean()) ** 2).sum())
    return {"slope": float(beta[1]), "nw_t": float(beta[1] / math.sqrt(cov[1, 1])),
            "r2": r2, "months": n, "nw_lag": lag}  # fmt: skip


def concentration(x: FloatArray, years: FloatArray) -> dict[str, float]:
    """Best and worst observation, mean without each, leave-one-year-out NW t range."""
    i_best, i_worst = int(np.argmax(x)), int(np.argmin(x))
    loyo = [nw_t(x[years != y]) for y in np.unique(years)]
    return {"best_bp": float(x[i_best]), "worst_bp": float(x[i_worst]),
            "mean_without_best_bp": float(np.delete(x, i_best).mean()),
            "mean_without_worst_bp": float(np.delete(x, i_worst).mean()),
            "loyo_nw_t_min": float(np.nanmin(loyo)),
            "loyo_nw_t_max": float(np.nanmax(loyo))}  # fmt: skip


def core_stats(
    net: FloatArray, gross: FloatArray, stress: FloatArray, per_year: float
) -> dict[str, float]:
    """Mean, NW t, Sharpe and hit rate of net, gross and stressed net."""
    sd = float(np.std(net, ddof=1))
    sd_g = float(np.std(gross, ddof=1))
    m = float(np.mean(net))
    return {"n": len(net), "mean_gross_bp": float(np.mean(gross)), "nw_t_gross": nw_t(gross),
            "mean_net_bp": m, "nw_t_net": nw_t(net), "nw_lag": nw_lag(len(net)),
            "sd_net_bp": sd,
            "sharpe_annual_gross": float(np.mean(gross)) / sd_g * math.sqrt(per_year),
            "sharpe_annual_net": m / sd * math.sqrt(per_year) if sd > 0 else math.nan,
            "hit_rate_net": float(np.mean(net > 0)),
            "mean_net_stress_bp": float(np.mean(stress)), "nw_t_net_stress": nw_t(stress),
            "usd_per_obs_3k": m * USD_PER_BP}  # fmt: skip


def position_counts(w: FloatArray, w_prev: FloatArray) -> dict[str, float]:
    """Months in each position and position changes (reversals, entries, exits)."""
    return {
        "months_flattener": int((w > 0).sum()),
        "months_steepener": int((w < 0).sum()),
        "months_flat": int((w == 0).sum()),
        "share_flattener": float((w > 0).mean()),
        "reversals": int((np.sign(w) * np.sign(w_prev) < 0).sum()),
        "entries_from_flat": int(((w_prev == 0) & (w != 0)).sum()),
        "exits_to_flat": int(((w_prev != 0) & (w == 0)).sum()),
        "mean_abs_weight": float(np.abs(w).mean()),
    }


def window_report(mo: pd.DataFrame, name: str) -> dict[str, object]:
    """Full monthly statistics of one window (headline, concentration, positions, by year)."""
    sel = mo.loc[mo["window"] == name]
    years = pd.to_datetime(sel["decision"].astype("str")).dt.year.to_numpy()
    net = sel["net"].to_numpy()
    st = core_stats(net, sel["gross"].to_numpy(), sel["net_stress"].to_numpy(), 12.0)
    st["months"] = st.pop("n")
    st["usd_per_month_3k"] = st.pop("usd_per_obs_3k")
    st["usd_per_day_3k"] = st["usd_per_month_3k"] / float(sel["sessions"].mean())
    st["sessions_per_month"] = float(sel["sessions"].mean())
    w_all = mo["weight"].to_numpy()
    w_prev = np.concatenate([[0.0], w_all[:-1]])[(mo["window"] == name).to_numpy()]
    st |= position_counts(sel["weight"].to_numpy(), w_prev)
    st |= concentration(net, years)
    st["truncated_last_month_included"] = bool(sel["truncated"].any())
    if st["truncated_last_month_included"]:
        full = sel.loc[~sel["truncated"], "net"].to_numpy()
        st["mean_net_bp_without_truncated_month"] = float(full.mean())
        st["nw_t_net_without_truncated_month"] = nw_t(full)
    by_year = {}
    for y in np.unique(years):
        g = sel.loc[years == y]
        by_year[str(y)] = {"months": len(g), "mean_net_bp": float(g["net"].mean()),
                           "mean_gross_bp": float(g["gross"].mean()),
                           "nw_t_net": nw_t(g["net"].to_numpy()),
                           "share_flattener": float((g["weight"] > 0).mean())}  # fmt: skip
    st["by_year"] = by_year
    return st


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


def deflated_sharpe(
    x: FloatArray, trial_sr_annual: Sequence[float], per_year: float
) -> dict[str, float]:
    """Bailey and Lopez de Prado (2014): H1's monthly Sharpe against the trials' maximum."""
    n, trials = len(x), len(trial_sr_annual)
    sr = float(x.mean() / x.std(ddof=1))
    sd_trials = float(np.std(trial_sr_annual, ddof=1)) / math.sqrt(per_year)
    emc = 0.5772156649
    sr0 = sd_trials * ((1 - emc) * stats.norm.ppf(1 - 1 / trials)
                       + emc * stats.norm.ppf(1 - 1 / (trials * math.e)))  # fmt: skip
    sk, ku = float(stats.skew(x)), float(stats.kurtosis(x, fisher=False))
    den = math.sqrt(max(1 - sk * sr + (ku - 1) / 4 * sr**2, 1e-12))
    return {"sr_month": sr, "sr0_month": sr0, "trials": trials,
            "dsr": float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den))}  # fmt: skip


# ------------------------------------------------------------------------------------ causality
def causality_check(
    marks: Mapping[str, pd.DataFrame],
    *,
    fronts: pd.DataFrame,
    grid: list[dt.date],
    ticks: Mapping[int, float],
    gsw: pd.DataFrame,
    base: Mapping[str, FloatArray],
) -> dict[str, object]:
    """Corrupt every mark after a decision's session and every GSW row not usable at its 15:00.

    The decision schedule, signals and the position path of every variant up to and including that
    session must be unchanged. Repeated for every monthly decision.
    """
    rng = np.random.default_rng(SEED)
    dec = decisions_of(grid)
    fomc = fomc_sessions(grid)
    cut_ts = ny_1500_utc(dec.date)
    compared = 0
    for k, cut in enumerate(dec.date):
        bad_marks = corrupt_marks(marks, cut, rng)
        g = gsw.copy()
        bad = (g["available_at"] > cut_ts.iloc[k]).to_numpy()
        g.loc[bad, list(GSW_PARAMS)] = rng.uniform(0.1, 9.0, size=(int(bad.sum()), len(GSW_PARAMS)))
        mkt = build_market(bad_marks, fronts, grid, ticks)
        new = all_paths(make_signals(mkt, dec, g, fomc), dec, len(grid))
        i = int(dec.idx[k])
        for name, w in base.items():
            if not np.array_equal(w[: i + 1], new[name][: i + 1]):
                msg = f"causality violated: {name} at {cut}"
                raise AssertionError(msg)
            compared += i + 1
    return {"cutoffs": len(dec.date), "position_values_compared": compared, "passed": True,
            "corrupted": "every 15:00 mark of a later session (all ZT/ZF/ZN contracts) and the "
                         "Svensson parameters of GSW rows with available_at after it"}  # fmt: skip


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


def years_of(days: pd.Series) -> npt.NDArray[np.int64]:
    """Calendar year of each date."""
    return pd.to_datetime(days.astype("str")).dt.year.to_numpy()


def secondary_family(
    mo: Mapping[str, pd.DataFrame], trades: pd.DataFrame, first_impulse: dt.date
) -> dict[str, dict[str, object]]:
    """The seven development tests: net statistics, one-sided p from the NW t, Holm."""
    h1, bench = mo["H1"], mo["B_static_flattener"]
    dev = (h1["window"] == "development").to_numpy()
    sec: dict[str, dict[str, object]] = {}
    for k in SECONDARY:
        if k == "S6_impulse":
            tdev = trades.loc[trades["window"] == "development"]
            dev_years = (WINDOWS["development"][1] - first_impulse).days / 365.25
            x = tdev["net"].to_numpy()
            s = core_stats(x, tdev["gross"].to_numpy(), tdev["net_stress"].to_numpy(),
                           len(tdev) / dev_years)  # fmt: skip
            s["trades"] = s.pop("n")
            s["usd_per_trade_3k"] = s.pop("usd_per_obs_3k")
            s |= {"share_flattener": float((tdev["sign"] > 0).mean()),
                  "trades_per_year": len(tdev) / dev_years, "first_impulse": str(first_impulse),
                  "mean_sessions_held": float(tdev["sessions"].mean())}  # fmt: skip
            s |= concentration(x, years_of(tdev["impulse"]))
            sec[k] = s
            continue
        m = mo[k]
        x = m.loc[dev, "net"].to_numpy()
        s = core_stats(x, m.loc[dev, "gross"].to_numpy(), m.loc[dev, "net_stress"].to_numpy(), 12.0)
        s["months"] = s.pop("n")
        s["usd_per_month_3k"] = s.pop("usd_per_obs_3k")
        w_all = m["weight"].to_numpy()
        s |= position_counts(w_all[dev], np.concatenate([[0.0], w_all[:-1]])[dev])
        s |= concentration(x, years_of(m.loc[dev, "decision"]))
        s["months_same_sign_as_h1"] = int(
            (np.sign(w_all[dev]) == np.sign(h1.loc[dev, "weight"].to_numpy())).sum()
        )
        if MONTHLY[k] == ("ZN", "ZT"):
            b = bench.loc[dev, "net"].to_numpy()
            s["minus_static_mean_bp"] = float((x - b).mean())
            s["minus_static_nw_t"] = nw_t(x - b)
        sec[k] = s
    p = [float(1 - stats.norm.cdf(float(v["nw_t_net"]))) for v in sec.values()]
    for v, pi, a in zip(sec.values(), p, holm(p), strict=True):
        v["p_one_sided"] = pi
        v["holm_p"] = a
        v["pass_holm_5pct"] = bool(a < 0.05 and float(v["mean_net_bp"]) > 0)
    return sec


def diagnostics(mo: Mapping[str, pd.DataFrame], dl_scored: FloatArray) -> dict[str, object]:
    """(i) H1 with Delta-L excluding FOMC statement sessions; (ii) correlations; (iii) slope."""
    h1, bench, d1 = mo["H1"], mo["B_static_flattener"], mo["D1_ex_fomc"]
    keys = ("months", "mean_gross_bp", "mean_net_bp", "nw_t_net", "sharpe_annual_net",
            "share_flattener", "reversals")  # fmt: skip
    out_i, out_ii, out_iii = {}, {}, {}
    for w in WINDOWS:
        m = (h1["window"] == w).to_numpy()
        r = window_report(d1, w)
        out_i[w] = {k: r[k] for k in keys}
        out_i[w]["months_same_position_as_h1"] = int(
            (d1.loc[m, "weight"].to_numpy() == h1.loc[m, "weight"].to_numpy()).sum()
        )
        net = h1.loc[m, "net"].to_numpy()
        out_ii[w] = {
            "corr_h1_net_vs_10y_yield_proxy_change": float(
                np.corrcoef(net, h1.loc[m, "d10y_proxy"].to_numpy())[0, 1]
            ),
            "corr_h1_net_vs_static_flattener_net": float(
                np.corrcoef(net, bench.loc[m, "net"].to_numpy())[0, 1]
            ),
            "months": int(m.sum()),
        }
        out_iii[w] = nw_slope(dl_scored[m], h1.loc[m, "curve"].to_numpy())
    return {
        "i_ex_fomc_delta_l": out_i,
        "ii_correlations": out_ii,
        "iii_local_projection_curve_on_delta_l": out_iii,
        "iii_unit": "bp of next-month unit-flattener return (r_ZN - r_ZT) per bp of Delta-L, gross",
        "iii_sign": "positive = the curve flattens after the 2-year rose (the paper's direction)",
        "ii_proxy": "monthly change in the 10-year yield proxy = -sum of r_ZN over the month",
    }


def kill_criteria(h1_rep: Mapping[str, Mapping[str, object]]) -> dict[str, object]:
    """Pre-registered kill criteria 1-2 (3 is the holdout, not run here)."""
    dv, va = h1_rep["development"], h1_rep["validation"]
    m_dev, t_dev = float(dv["mean_net_bp"]), float(dv["nw_t_net"])
    m_val = float(va["mean_net_bp"])
    k1 = m_dev > 0 and t_dev >= 1.5
    k2 = m_val > 0
    return {
        "1_development": {"rule": "mean monthly net <= 0 or NW t < 1.5 -> reject",
                          "mean_net_bp": m_dev, "nw_t": t_dev,
                          "verdict": "pass" if k1 else "reject"},
        "2_validation": {"rule": "mean monthly net <= 0 -> reject", "mean_net_bp": m_val,
                         "nw_t": va["nw_t_net"], "verdict": "pass" if k2 else "reject"},
        "3_holdout": "not run (Claude runs it once, after all four studies, only if 1-2 pass)",
        "overall": "proceed to holdout" if (k1 and k2) else "reject",
    }  # fmt: skip


def check_months(h1: pd.DataFrame, dec: Decisions, first: int, all_months: list[str]) -> str:
    """Assert months = flattener + steepener + flat + listed warm-up, overall and per window."""
    if all_months != sorted(dec.month):
        msg = "a calendar month has no decision"
        raise AssertionError(msg)
    w = h1["weight"]
    n_f, n_s, n_0 = int((w > 0).sum()), int((w < 0).sum()), int((w == 0).sum())
    if n_f + n_s + n_0 + first != len(all_months):
        msg = "months do not add up"
        raise AssertionError(msg)
    for name in WINDOWS:
        n_w = sum(window_of(d) == name for d in dec.date)
        n_listed = sum(window_of(d) == name for d in dec.date[:first])
        if int((h1["window"] == name).sum()) + n_listed != n_w:
            msg = f"{name}: months do not add up"
            raise AssertionError(msg)
    return (f"{len(all_months)} calendar months = {n_f} flattener + {n_s} steepener + {n_0} flat "
            f"+ {first} warm-up listed")  # fmt: skip


def data_checks(
    mkt: Market, marks: Mapping[str, pd.DataFrame], dec: Decisions, sess: pd.DataFrame
) -> dict[str, object]:
    """Listed sessions, rolls, decision-day shifts and mark-minute counts."""
    grid_set = set(mkt.sessions)
    s_all = pd.Series(pd.to_datetime([str(d) for d in sess["session_date"]]))
    tenth = {
        f"{g.iloc[0]:%Y-%m}": g.iloc[DECISION_SESSION - 1].date()
        for _, g in s_all.groupby([s_all.dt.year, s_all.dt.month])
        if len(g) >= DECISION_SESSION
    }
    return {
        "grid_sessions": len(mkt.sessions),
        "extract_sessions": len(sess),
        "sessions_without_a_common_15h_mark_listed": [
            str(d) for d in sess["session_date"] if d not in grid_set
        ],
        "rolls_per_root": {r: int(mkt.roll[r].sum()) for r in ROOTS},
        "decision_months_where_10th_grid_session_is_not_10th_extract_session": [
            m for m, d in zip(dec.month, dec.date, strict=True) if tenth.get(m) != d
        ],
        "mark_rows_not_from_the_14_59_bar_all_contracts": {
            r: int((marks[r]["minute"] < MARK_LAST).sum()) for r in ROOTS
        },
        "mark_rows_all_contracts": {r: len(marks[r]) for r in ROOTS},
    }


def zt_vs_gsw2y(
    sig: Signals, gsw: pd.DataFrame, grid: list[dt.date], dec: Decisions
) -> dict[str, object]:
    """Unregistered check (signal only, no P&L): ZT-implied Delta-L against the GSW 2-year change.

    Chained single-contract ZT returns include the held note's roll-down and carry, which a
    constant-maturity yield change does not. Aggregates only (bp, correlation, sign agreement).
    """
    f = sig.first_scored
    zt = sig.dl["H1"][f:]
    g2 = gsw_change_bp(gsw, grid, dec, 2.0)[f:]
    out: dict[str, object] = {}
    for w in WINDOWS:
        m = np.array([window_of(d) == w for d in dec.date[f:]])
        out[w] = {"months": int(m.sum()), "mean_dl_zt_bp": float(zt[m].mean()),
                  "mean_dl_gsw2y_bp": float(g2[m].mean()),
                  "mean_difference_bp": float((zt[m] - g2[m]).mean()),
                  "correlation": float(np.corrcoef(zt[m], g2[m])[0, 1]),
                  "months_same_sign": int((np.sign(zt[m]) == np.sign(g2[m])).sum())}  # fmt: skip
    return out


def write_trials(
    mo: Mapping[str, pd.DataFrame], sec: Mapping[str, Mapping[str, object]], code: str
) -> None:
    """trials.jsonl: one record per evaluated variant, window and metric."""
    notes = {"H1": "primary", "D1_ex_fomc": "diagnostic (i), not a test",
             "B_static_flattener": "benchmark, not a test"}  # fmt: skip
    recs = []
    for k, note in notes.items():
        for w in WINDOWS:
            r = window_report(mo[k], w)
            n_obs = int(r["months"])
            for metric, key, unit in (("net_bp_per_month", "mean_net_bp", "bp"),
                                      ("nw_t", "nw_t_net", "t")):  # fmt: skip
                recs.append(trial(CANDIDATE[k], w, metric, float(r[key]), unit=unit,
                                  n_obs=n_obs, code=code, note=note))  # fmt: skip
    for k, v in sec.items():
        per = "net_bp_per_trade" if k == "S6_impulse" else "net_bp_per_month"
        n_obs = int(v["trades"] if k == "S6_impulse" else v["months"])
        note = (f"secondary (development only); one-sided p {float(v['p_one_sided']):.4f}, "
                f"Holm p {float(v['holm_p']):.4f}")  # fmt: skip
        for metric, key, unit in ((per, "mean_net_bp", "bp"), ("nw_t", "nw_t_net", "t")):
            recs.append(trial(CANDIDATE[k], "development", metric, float(v[key]), unit=unit,
                              n_obs=n_obs, code=code, note=note))  # fmt: skip
    (HERE / "trials.jsonl").write_text("".join(json.dumps(clean(r)) + "\n" for r in recs))


def write_months(mo: Mapping[str, pd.DataFrame], sig: Signals) -> None:
    """months.csv: dates, positions, signal signs and z-scores, derived returns only."""
    h1, first = mo["H1"], sig.first_scored
    monthly_sec = [k for k in SECONDARY if k != "S6_impulse"]
    rows = pd.DataFrame({
        "decision_date": h1["decision"].astype("str"), "window": h1["window"],
        "h1_position": h1["weight"].astype(int),
        "delta_l_sign": np.sign(np.nan_to_num(sig.dl["H1"][first:])).astype(int),
        "delta_l_z_expanding": np.round(sig.z126[first:], 2),
        "sessions": h1["sessions"], "truncated_at_extract_end": h1["truncated"],
        "h1_gross_bp": h1["gross"].round(3), "h1_net_bp": h1["net"].round(3),
        "h1_net_stress_bp": h1["net_stress"].round(3),
        "static_flattener_net_bp": mo["B_static_flattener"]["net"].round(3),
        "unit_flattener_return_bp": h1["curve"].round(3),
        "D1_ex_fomc_position": mo["D1_ex_fomc"]["weight"].astype(int),
        "D1_ex_fomc_net_bp": mo["D1_ex_fomc"]["net"].round(3),
        **{f"{k}_position": mo[k]["weight"].round(3) for k in monthly_sec},
        **{f"{k}_net_bp": mo[k]["net"].round(3) for k in monthly_sec},
    })  # fmt: skip
    rows.to_csv(HERE / "months.csv", index=False)


def main() -> None:
    """Run the study and write results.json, trials.jsonl and months.csv."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    gsw = hlw1.gsw()
    fronts = load_fronts()
    marks = {r: load_marks(r) for r in ROOTS}
    grid = build_grid(marks, fronts)
    ticks = load_ticks()
    mkt = build_market(marks, fronts, grid, ticks)
    table = desk_cost.load(hlw1.study_dir() / "desk_cost.toml")
    cost = {r: table[r].order_cost_bp(SIZE_K) for r in ROOTS}  # never written out
    dec = decisions_of(grid)
    sig = make_signals(mkt, dec, gsw, fomc_sessions(grid))
    first = sig.first_scored
    paths = all_paths(sig, dec, len(grid))
    sess = hlw1.sessions()

    mo = {
        k: monthly(simulate(paths[k], *MONTHLY[k], mkt, cost), dec, first, sig.weight[k])
        for k in MONTHLY
    }
    h1, bench = mo["H1"], mo["B_static_flattener"]
    identity = check_months(h1, dec, first, sorted({f"{d:%Y-%m}" for d in sess["session_date"]}))
    h1_rep = {w: window_report(h1, w) for w in WINDOWS}
    bench_rep = {w: window_report(bench, w) for w in WINDOWS}
    diff = {}
    for w in WINDOWS:
        m = (h1["window"] == w).to_numpy()
        d = h1.loc[m, "net"].to_numpy() - bench.loc[m, "net"].to_numpy()
        diff[w] = {"months": len(d), "mean_bp": float(d.mean()), "nw_t": nw_t(d),
                   "usd_per_month_3k": float(d.mean()) * USD_PER_BP}  # fmt: skip

    trades = per_trade(simulate(paths["S6_impulse"], "ZN", "ZT", mkt, cost), sig.trades, grid)
    sec = secondary_family(mo, trades, grid[sig.trades[0][0]])
    dev = (h1["window"] == "development").to_numpy()
    srs = [float(h1_rep["development"]["sharpe_annual_net"])]
    srs += [float(v["sharpe_annual_net"]) for v in sec.values()]
    srs.append(float(window_report(mo["D1_ex_fomc"], "development")["sharpe_annual_net"]))
    dsr = deflated_sharpe(h1.loc[dev, "net"].to_numpy(), srs, 12.0)
    kill = kill_criteria(h1_rep)
    causal = causality_check(marks, fronts=fronts, grid=grid, ticks=ticks, gsw=gsw, base=paths)

    checks = data_checks(mkt, marks, dec, sess)
    checks |= {
        "month_identity": identity,
        "warmup_months_listed": dec.month[:first],
        "last_month_truncated_at_extract_end": f"{h1['month'].iloc[-1]}, "
        f"{int(h1['sessions'].iloc[-1])} sessions",
        "fomc_statement_sessions_on_grid": int(fomc_sessions(grid).sum()),
        "s6_trades_total": len(sig.trades),
        "unregistered_dl_zt_vs_gsw2y": zt_vs_gsw2y(sig, gsw, grid, dec),
        "flat_months_development": {k: int((mo[k].loc[dev, "weight"] == 0).sum()) for k in MONTHLY},
    }
    results = {
        "study": "HLW-1", "researcher": "claude", "round": 1, "run_id": RUN_ID,
        "code_sha256": code, "cost_id": COST_ID, "stress_id": "tick-v1",
        "units": ("monthly P&L in yield bp per USD 3k DV01 per leg (legs summed); USD at USD 3k "
                  "DV01 per leg; S6 per trade"),
        "h1": h1_rep,
        "benchmark_static_flattener": bench_rep,
        "h1_minus_static_flattener": diff,
        "diagnostics": diagnostics(mo, sig.dl["H1"][first:]),
        "secondary_development": sec,
        "deflated_sharpe_h1_development": dsr,
        "kill_criteria": kill,
        "n_variants_evaluated": len(MONTHLY) + 1,
        "n_signal_rules_in_deflated_sharpe": len(srs),
        "causality_check": causal,
        "data_checks": checks,
    }  # fmt: skip
    (HERE / "results.json").write_text(json.dumps(clean(results), indent=1) + "\n")
    write_trials(mo, sec, code)
    write_months(mo, sig)

    keys = ("months", "mean_gross_bp", "mean_net_bp", "nw_t_net", "share_flattener", "reversals")
    summary = {
        "h1": {w: {k: v[k] for k in keys} for w, v in h1_rep.items()},
        "bench": {w: (v["mean_net_bp"], v["nw_t_net"]) for w, v in bench_rep.items()},
        "diff": diff, "kill": kill["overall"],
        "secondary": {k: (v["mean_net_bp"], v["nw_t_net"], v["holm_p"]) for k, v in sec.items()},
        "dsr": dsr, "causality": causal["passed"],
    }  # fmt: skip
    print(json.dumps(clean(summary), indent=1))


if __name__ == "__main__":
    main()
