#!/usr/bin/env python3
"""CYCLE-1 study (Claude, round 1): the Cieslak-Povala cycle and next-month ZF, as registered.

Usage (from the worktree root)::

    USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/CYCLE-1/claude/study.py

Reads only ``ustalpha.studies.cycle1`` (futures bars to 2022-12-31, GSW rows available before 2023,
core CPI observation months to 2022-11). Steps:

1. Marks (``PROCESS.md`` 2b, C1): per root, session and contract, the close of the last 1-minute bar
   starting 14:00-14:59 New York on the session's own day. Grid = sessions whose front has a mark.
   Daily single-contract returns in yield bp per unit DV01, ``1e4 (P_d / P_prev - 1) / D`` in d's
   front (D = 4.1 ZF, 6.3 ZN). The position held over (a, next a] is in the front of the next grid
   session, so it rolls at 15:00 on the session before the switch; no return spans two contracts.
2. Decisions: the last grid session of each month, 15:00 New York. History months 1971-08 .. the
   decision: before 2010-06 the month-end is the last GSW observation date with a fit in the month.
   Each month-end uses the latest GSW row with ``available_at`` <= 15:00 New York that day and core
   CPI through the previous month.
3. Signal: pi_m = 100 ln(CPI_m / CPI_m-12); tau_M = sum_{i<120} nu^i pi_{M-1-i} / sum nu^i
   (nu = 0.9868); at decision M, OLS of y5 on tau over history months up to and including M;
   z = residual at M / sd of the residuals (ddof 2); H1 weight clip(z, -1, 1) units of ZF.
4. Costs: |dw| orders at a decision, |w_old| + |w_new| at a roll mark (2|w| when unchanged); each
   order pays the desk's per-order cost at USD 3k DV01 (``desk-v1``); stress ``tick-v1``.
5. Statistics per month, development and validation separately; two benchmarks; diagnostics; the
   four development-only secondary tests with Holm; deflated Sharpe; kill criteria; a causality
   self-check that corrupts every price after, every GSW row and every CPI value not usable at, each
   decision. Writes ``results.json`` and ``trials.jsonl`` next to this file; never writes the
   desk-cost parameters, any result at another order size, or any price, yield or CPI value.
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
from numpy.lib.stride_tricks import sliding_window_view
from scipy import stats

from ustalpha.data.gsw import zero_yield
from ustalpha.eval import desk_cost
from ustalpha.studies import cycle1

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
NU: Final = 0.9868
NU_S4: Final = 0.98
TREND_MONTHS: Final = 120
HISTORY_START: Final = pd.Period("1971-08", freq="M")
STUDY_START: Final = pd.Period("2010-06", freq="M")
H1_MATURITY: Final = 5
CF_MATURITIES: Final = (1, 2, 5, 7, 10)
YIELD_MATURITIES: Final = (1, 2, 4, 5, 6, 7, 9, 10)
PARAMS: Final = ("BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2")
MOM_LOOKBACK: Final = 21
EOM_DAYS: Final = 3
WINDOWS: Final = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
COEF_DATES: Final = ("2010-06", "2012-12", "2014-12", "2016-12", "2018-12", "2020-12", "2022-11")
RUN_ID: Final = "claude-r1-20261204"
COST_ID: Final = "desk-v1"
SEED: Final = 20261204


# ----------------------------------------------------------------------------------------- data
@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Everything the pipeline reads; the causality check passes corrupted copies."""

    bars: Mapping[str, pd.DataFrame]  # mark-window bars per root (session, symbol, id, close, ...)
    fronts: Mapping[str, pd.Series]  # extract front symbol per session (metadata, no prices)
    gsw: pd.DataFrame
    cpi: pd.DataFrame
    calendar: Sequence[dt.date]


def prepare_bars(root: str) -> tuple[pd.DataFrame, pd.Series]:
    """Mark-window bars (14:00-14:59 New York, same day) and the extract's front per session.

    Only the mark-window bars ever enter a return; every other bar is dropped here, so corrupting
    this frame corrupts every price the pipeline can read.
    """
    raw = cycle1.bars_1m(root)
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


def marks_of(bars: pd.DataFrame) -> pd.DataFrame:
    """Mark per (session, symbol): close, minute and instrument id of the last 14:00-14:59 bar."""
    cols = ["session", "symbol", "instrument_id", "close", "minute"]
    return bars[cols].groupby(["session", "symbol"], sort=True).last()


type TickBook = Mapping[tuple[int, str], list[tuple[dt.date, dt.date, float]]]


def load_ticks(ids: set[int]) -> TickBook:
    """Minimum price increment (points) per (instrument id, symbol) with its definition dates."""
    table = pq.read_table(
        cycle1.study_dir() / "instruments.parquet",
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
    """Month-end decisions and the first and fourth-last grid sessions of each month."""

    month_end: list[dt.date]
    first: dict[pd.Period, dt.date]
    fourth_last: dict[pd.Period, dt.date]


def schedule(grid: Sequence[dt.date]) -> Schedule:
    """Last, first and fourth-last grid session of each month."""
    by: dict[pd.Period, list[dt.date]] = {}
    for d in grid:
        by.setdefault(pd.Period(d, freq="M"), []).append(d)
    return Schedule(
        month_end=[v[-1] for v in by.values()],
        first={k: v[0] for k, v in by.items()},
        fourth_last={k: v[-4] for k, v in by.items() if len(v) >= 5},
    )


def decision_utc(day: dt.date, minute: int = DECISION_MINUTE) -> pd.Timestamp:
    """``minute`` after midnight New York on ``day``, as a tz-aware UTC timestamp."""
    t = dt.datetime.combine(day, dt.time(minute // 60, minute % 60))
    return pd.Timestamp(t, tz=NY).tz_convert("UTC")


# -------------------------------------------------------------------------------------- signals
def inflation_trend(cpi: pd.DataFrame, nu: float) -> pd.Series:
    """tau_M by month M: discounted 120-month mean of yoy core inflation through month M - 1.

    pi_m = 100 ln(CPI_m / CPI_m-12); tau_M = sum_{i<120} nu^i pi_{M-1-i} / sum nu^i. The value at
    M uses CPI observation months <= M - 1 only (month m is usable at the end of month m + 1).
    """
    s = pd.Series(
        cpi["core_cpi"].to_numpy(dtype=float), index=pd.PeriodIndex(cpi["date"], freq="M")
    ).sort_index()
    full = pd.period_range(s.index[0], s.index[-1], freq="M")
    if len(full) != len(s):
        msg = "core CPI has a missing observation month"
        raise ValueError(msg)
    pi = 100 * np.log(s / s.shift(12))
    wts = nu_powers(nu)
    vals = pi.to_numpy()
    tau = np.full(len(vals) + 1, np.nan)  # tau for months index[0] .. index[-1] + 1
    if len(vals) >= TREND_MONTHS:
        win = sliding_window_view(vals, TREND_MONTHS)[:, ::-1]  # newest first
        tau[TREND_MONTHS:] = win @ wts / wts.sum()
    idx = pd.period_range(s.index[0], s.index[-1] + 1, freq="M")
    return pd.Series(tau, index=idx)


def nu_powers(nu: float) -> np.ndarray:
    """Weights nu^0 .. nu^119."""
    return nu ** np.arange(TREND_MONTHS, dtype=float)


def history(month_ends: pd.DataFrame, gsw: pd.DataFrame, cpi: pd.DataFrame) -> pd.DataFrame:
    """Per history month: curve date, the GSW zero yields (percent) and tau (nu and nu_S4).

    ``month_ends`` has ``month`` (Period) and ``date``; each month uses the latest GSW row with a
    fit and ``available_at`` <= 15:00 New York on its month-end date.
    """
    usable = gsw.dropna(subset=list(PARAMS)).rename(columns={"date": "curve_date"})
    usable = usable.sort_values("available_at", ignore_index=True)
    left = month_ends.assign(ts=[decision_utc(d) for d in month_ends["date"]])
    left = left.assign(ts=pd.to_datetime(left["ts"]).astype(usable["available_at"].dtype))
    curve = pd.merge_asof(left, usable, left_on="ts", right_on="available_at", direction="backward")
    out = pd.DataFrame(
        {"month": month_ends["month"].to_numpy(), "date": month_ends["date"].to_numpy()}
    )
    out = out.assign(curve_date=curve["curve_date"].dt.date.to_numpy())
    for n in YIELD_MATURITIES:
        out[f"y{n}"] = zero_yield(curve, float(n)).to_numpy()
    out["y5_published"] = curve["SVENY05"].to_numpy()
    idx = pd.PeriodIndex(out["month"], freq="M")
    out["tau"] = inflation_trend(cpi, NU).reindex(idx).to_numpy()
    out["tau_s4"] = inflation_trend(cpi, NU_S4).reindex(idx).to_numpy()
    cols = [f"y{n}" for n in YIELD_MATURITIES] + ["tau", "tau_s4"]
    if out[cols].isna().any().any():
        msg = "a history month has no usable yield or trend inflation"
        raise ValueError(msg)
    return out


def ols(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """OLS of y on [1, x]; returns (coefficients, residuals)."""
    xm = np.column_stack([np.ones(len(y)), x])
    beta = np.linalg.lstsq(xm, y, rcond=None)[0]
    return beta, y - xm @ beta


def excess_returns(hist: pd.DataFrame) -> np.ndarray:
    """Average over CF_MATURITIES of the realised 12-month log excess return from each month.

    rx^(n)_t = n y_n(t) - (n - 1) y_{n-1}(t + 12) - y_1(t) (percent; identically 0 for n = 1).
    The value at row t needs the curve of month t + 12; NaN for the last 12 rows.
    """
    k = len(hist)
    acc = np.zeros(k)
    for n in CF_MATURITIES:
        if n == 1:
            continue
        rx = np.full(k, np.nan)
        y_n, y_1, y_m = (hist[f"y{m}"].to_numpy() for m in (n, 1, n - 1))
        rx[: k - 12] = n * y_n[: k - 12] - (n - 1) * y_m[12:] - y_1[: k - 12]
        acc += rx
    return acc / len(CF_MATURITIES)


@dataclass(frozen=True, slots=True, kw_only=True)
class SignalRow:
    """Signals at one decision (z-scores and regression coefficients; no yields)."""

    z_h1: float
    a_h1: float
    b_h1: float
    r2_h1: float
    z_lv: float
    z_s4: float
    b_s4: float
    z_s1: float
    cf_coef: tuple[float, ...]
    n_hist: int
    n_rx: int


def signal_at(hist: pd.DataFrame, rx: np.ndarray, k: int) -> SignalRow:
    """All signals at history row ``k`` from rows 0..k only (rx only where t + 12 <= k)."""
    sub = hist.iloc[: k + 1]
    y5 = sub[f"y{H1_MATURITY}"].to_numpy()
    beta, res = ols(sub["tau"].to_numpy(), y5)
    z_h1 = res[-1] / res.std(ddof=2)
    r2 = 1 - float(res @ res) / float(((y5 - y5.mean()) ** 2).sum())
    z_lv = (y5[-1] - y5.mean()) / y5.std(ddof=1)
    beta4, res4 = ols(sub["tau_s4"].to_numpy(), y5)
    z_s4 = res4[-1] / res4.std(ddof=2)
    tau = sub["tau"].to_numpy()
    cyc = np.column_stack([ols(tau, sub[f"y{n}"].to_numpy())[1] for n in CF_MATURITIES])
    m = k + 1 - 12  # rows t <= k - 12 have a realised 12-month return ending at or before k
    xm = np.column_stack([np.ones(k + 1), cyc])
    gamma = np.linalg.lstsq(xm[:m], rx[:m], rcond=None)[0]
    fit = xm @ gamma
    return SignalRow(
        z_h1=float(z_h1),
        a_h1=float(beta[0]),
        b_h1=float(beta[1]),
        r2_h1=r2,
        z_lv=float(z_lv),
        z_s4=float(z_s4),
        b_s4=float(beta4[1]),
        z_s1=float(fit[-1] / fit.std(ddof=1)),
        cf_coef=tuple(float(g) for g in gamma),
        n_hist=k + 1,
        n_rx=m,
    )


def month_end_table(gsw: pd.DataFrame, decisions: Sequence[dt.date]) -> pd.DataFrame:
    """History month-ends 1971-08 .. last decision month.

    Before 2010-06: the last GSW observation date with a fit in the month (a dates-only calendar,
    no values). From 2010-06: the study's decision session.
    """
    fitted = gsw.dropna(subset=list(PARAMS))
    dates = pd.Series(fitted["date"].dt.date.to_numpy())
    months = pd.PeriodIndex(fitted["date"].dt.tz_localize(None), freq="M")
    pre = dates.groupby(months).max()
    dec = {pd.Period(d, freq="M"): d for d in decisions}
    rows = []
    for mth in pd.period_range(HISTORY_START, pd.Period(decisions[-1], freq="M"), freq="M"):
        if mth >= STUDY_START:
            if mth not in dec:
                msg = f"no decision in study month {mth}"
                raise ValueError(msg)
            rows.append((mth, dec[mth]))
        else:
            rows.append((mth, pre[mth]))
    return pd.DataFrame(rows, columns=["month", "date"])


def signals(gsw: pd.DataFrame, cpi: pd.DataFrame, decisions: Sequence[dt.date]) -> pd.DataFrame:
    """Signals at every decision from the expanding history (index = decision date)."""
    me = month_end_table(gsw, decisions)
    hist = history(me, gsw, cpi)
    rx = excess_returns(hist)
    pos = {d: i for i, d in enumerate(hist["date"])}
    rows = {d: signal_at(hist, rx, pos[d]) for d in decisions}
    out = pd.DataFrame(
        {
            f: [getattr(r, f) for r in rows.values()]
            for f in SignalRow.__dataclass_fields__
            if f != "cf_coef"
        },
        index=pd.Index(list(rows)),
    )
    out["cf_coef"] = [r.cf_coef for r in rows.values()]
    out["curve_date"] = [hist["curve_date"].iloc[pos[d]] for d in decisions]
    return out


# ------------------------------------------------------------------------------------- variants
@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One evaluated rule: root, decisions, decision weights and the grid weight path."""

    name: str
    candidate_id: str
    root: str
    decisions: list[dt.date]
    z: pd.Series  # signal z at each decision
    weight: pd.Series  # target weight decided at each decision
    path: pd.Series  # weight held over (a, next a] at every grid session a


def path_from_decisions(grid: Sequence[dt.date], w: pd.Series) -> pd.Series:
    """Weight path: the decision weight from its 15:00 mark to the next decision; 0 at the end."""
    p = pd.Series(np.nan, index=pd.Index(grid))
    p.loc[list(w.index)] = w.to_numpy()
    p = p.ffill().fillna(0.0)
    p.iloc[-1] = 0.0
    return p


def path_s3(grid: Sequence[dt.date], sch: Schedule, w: pd.Series) -> pd.Series:
    """S3: weight from decision M held from the first to the fourth-last grid session of M + 1."""
    p = pd.Series(0.0, index=pd.Index(grid))
    for d, x in w.items():
        nxt = pd.Period(d, freq="M") + 1
        if nxt in sch.first and nxt in sch.fourth_last:
            sel = (p.index >= sch.first[nxt]) & (p.index < sch.fourth_last[nxt])
            p.loc[sel] = x
    return p


def all_variants(
    series: Mapping[str, RootSeries], sch: Mapping[str, Schedule], sig: pd.DataFrame
) -> dict[str, Variant]:
    """H1, S1-S4 and the two benchmarks."""
    dec = sch["ZF"].month_end
    zf, zn = series["ZF"].grid, series["ZN"].grid

    def mk(name: str, cid: str, root: str, z: pd.Series, *, s3: bool = False) -> Variant:
        w = z.clip(-1.0, 1.0)
        grid = zf if root == "ZF" else zn
        path = path_s3(grid, sch[root], w) if s3 else path_from_decisions(grid, w)
        return Variant(
            name=name, candidate_id=cid, root=root, decisions=dec, z=z, weight=w, path=path
        )

    ones = pd.Series(1.0, index=sig.index)
    return {
        "H1": mk("H1", "CYCLE-1/H1/base", "ZF", sig["z_h1"]),
        "S1_cf": mk("S1_cf", "CYCLE-1/S1/cf", "ZF", sig["z_s1"]),
        "S2_zn": mk("S2_zn", "CYCLE-1/S2/zn", "ZN", sig["z_h1"]),
        "S3_noeom": mk("S3_noeom", "CYCLE-1/S3/noeom", "ZF", sig["z_h1"], s3=True),
        "S4_nu098": mk("S4_nu098", "CYCLE-1/S4/nu098", "ZF", sig["z_s4"]),
        "B_always_long": mk("B_always_long", "CYCLE-1/B/always-long", "ZF", ones),
        "B_level_value": mk("B_level_value", "CYCLE-1/B/level-value", "ZF", sig["z_lv"]),
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class Pipeline:
    """Everything derived from the inputs."""

    series: dict[str, RootSeries]
    sch: dict[str, Schedule]
    sig: pd.DataFrame
    variants: dict[str, Variant]


def run_pipeline(inp: Inputs, ticks: TickBook) -> Pipeline:
    """Marks -> returns -> schedule -> signals -> target weights."""
    series = {
        r: build_root(r, marks_of(inp.bars[r]), inp.fronts[r], inp.calendar, ticks) for r in ROOTS
    }
    sch = {r: schedule(series[r].grid) for r in ROOTS}
    if sch["ZF"].month_end != sch["ZN"].month_end:
        msg = "ZF and ZN month-end decision sessions differ"
        raise ValueError(msg)
    sig = signals(inp.gsw, inp.cpi, sch["ZF"].month_end)
    return Pipeline(series=series, sch=sch, sig=sig, variants=all_variants(series, sch, sig))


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
            "roll": rs.roll.to_numpy(),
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


def periods(path: pd.DataFrame, v: Variant) -> pd.DataFrame:
    """Aggregate the grid path into decision months [D_k, D_k+1).

    The last decision has no next 15:00 mark inside the extract: it is listed, and the orders that
    close the previous month's position at its mark are charged to the previous month.
    """
    dec = np.array(v.decisions, dtype="datetime64[D]")
    grid = np.array(path.index, dtype="datetime64[D]")
    k = np.searchsorted(dec, grid, side="right") - 1
    df = path.assign(k=k)
    df = df.loc[df["k"] >= 0]
    pos_in = df.groupby("k").cumcount(ascending=False).to_numpy()  # 0 = last session of month k
    df = df.assign(eom=np.where(pos_in < EOM_DAYS, df["gross"], 0.0))
    agg = df.groupby("k").agg(
        gross=("gross", "sum"),
        desk=("desk", "sum"),
        stress=("stress", "sum"),
        orders=("orders", "sum"),
        ret_sum=("ret", "sum"),
        gross_eom=("eom", "sum"),
        roll=("roll", "any"),
    )
    out = pd.DataFrame(
        {"decision": v.decisions, "weight": v.weight.to_numpy(), "z": v.z.to_numpy()}
    ).join(agg)
    last = len(out) - 1
    for col in ("desk", "stress"):
        out.loc[last - 1, col] += out.loc[last, col]
    out = out.assign(
        prev_weight=out["weight"].shift(1, fill_value=0.0),
        next_decision=[*v.decisions[1:], None],
    )
    out = out.iloc[:last].reset_index(drop=True)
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
    """Best and worst month, mean without each, leave-one-year-out NW t range."""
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


def summarize(p: pd.DataFrame) -> dict[str, object]:
    """Headline statistics of one window's months (net at desk-v1, USD 3k DV01 per order)."""
    net, gross, ns = (p[c].to_numpy(dtype=float) for c in ("net", "gross", "net_stress"))
    m, sd = float(net.mean()), float(net.std(ddof=1))
    w = p["weight"].to_numpy()
    by_year = {
        str(y): {
            "months": len(g),
            "mean_net_bp": float(g["net"].mean()),
            "mean_gross_bp": float(g["gross"].mean()),
            "mean_w": float(g["weight"].mean()),
            "share_long": float((g["weight"] > 0).mean()),
        }
        for y, g in p.groupby("year")
    }
    return {
        "months": len(p),
        "mean_abs_w": float(np.abs(w).mean()),
        "mean_w": float(w.mean()),
        "share_long": float((w > 0).mean()),
        "share_short": float((w < 0).mean()),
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
        "by_year": by_year,
    }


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


# ----------------------------------------------------------------------------------- causality
def corrupt(inp: Inputs, cut: dt.date, rng: np.random.Generator) -> Inputs:
    """Inputs with every value not usable at 15:00 New York on ``cut`` replaced by noise.

    Bars starting at or after 15:00 New York on ``cut``; GSW rows with ``available_at`` after that
    time (fit parameters and published yields); CPI observation months >= the cutoff month.
    """
    cut_utc = decision_utc(cut)
    cut_naive = cut_utc.tz_localize(None).to_datetime64()
    bars = {}
    for r, fr in inp.bars.items():
        after = fr["ts"].to_numpy() >= cut_naive
        close = fr["close"].to_numpy().copy()
        close[after] = rng.uniform(50.0, 200.0, size=int(after.sum()))
        bars[r] = fr.assign(close=close)
    g = inp.gsw.copy()
    bad = (g["available_at"] > cut_utc).to_numpy()
    vcols = [*PARAMS, "SVENY05"]
    g.loc[bad, vcols] = rng.uniform(0.1, 9.0, size=(int(bad.sum()), len(vcols)))
    c = inp.cpi.copy()
    bad_c = np.asarray(pd.PeriodIndex(c["date"], freq="M") >= pd.Period(cut, freq="M"))
    c.loc[bad_c, "core_cpi"] = rng.uniform(10.0, 900.0, size=int(bad_c.sum()))
    return Inputs(bars=bars, fronts=inp.fronts, gsw=g, cpi=c, calendar=inp.calendar)


def causality_check(inp: Inputs, ticks: TickBook, base: Pipeline) -> dict[str, object]:
    """Corrupt everything not usable at each decision; every earlier signal and weight must hold.

    Positive controls: corrupting the GSW row usable at a decision, or the CPI of month M - 1, must
    change z at that decision, so the check can fail.
    """
    rng = np.random.default_rng(SEED)
    dec = base.sch["ZF"].month_end
    zcols = ["z_h1", "z_lv", "z_s4", "z_s1"]
    n_cmp = 0
    for cut in dec:
        new = run_pipeline(corrupt(inp, cut, rng), ticks)
        k = sum(1 for d in dec if d <= cut)
        if new.sch["ZF"].month_end[:k] != dec[:k]:
            msg = f"causality: decisions changed at cutoff {cut}"
            raise AssertionError(msg)
        a = base.sig[zcols].to_numpy()[:k]
        b = new.sig[zcols].to_numpy()[:k]
        if not np.array_equal(a, b):
            msg = f"causality violated: signals at cutoff {cut}"
            raise AssertionError(msg)
        for name, v in base.variants.items():
            nv = new.variants[name]
            if not np.array_equal(v.weight.to_numpy()[:k], nv.weight.to_numpy()[:k]):
                msg = f"causality violated: {name} weight at cutoff {cut}"
                raise AssertionError(msg)
            pv = v.path.loc[v.path.index <= cut].to_numpy()[:-1]  # path up to the cutoff session
            pn = nv.path.loc[nv.path.index <= cut].to_numpy()[:-1]
            if not np.array_equal(pv, pn):
                msg = f"causality violated: {name} position path at cutoff {cut}"
                raise AssertionError(msg)
            n_cmp += k
    controls = dec[::24]
    for cut in controls:
        i = dec.index(cut)
        g = inp.gsw.copy()
        usable = g.loc[g["available_at"] <= decision_utc(cut)].dropna(subset=list(PARAMS))
        g.loc[usable.index[-1], list(PARAMS)] = rng.uniform(0.1, 9.0, size=len(PARAMS))
        c = inp.cpi.copy()
        prev = np.asarray(pd.PeriodIndex(c["date"], freq="M") == pd.Period(cut, freq="M") - 1)
        c.loc[prev, "core_cpi"] = c.loc[prev, "core_cpi"] * 1.5
        for gg, cc, what in ((g, inp.cpi, "gsw"), (inp.gsw, c, "cpi")):
            z = signals(gg, cc, dec)["z_h1"].iloc[i]
            if z == base.sig["z_h1"].iloc[i]:
                msg = f"positive control ({what}) failed at {cut}"
                raise AssertionError(msg)
    return {
        "cutoffs": len(dec),
        "values_compared": n_cmp,
        "passed": True,
        "corrupted": "ZF and ZN bar closes from 15:00 NY on the cutoff; GSW rows with "
        "available_at after 15:00 NY on the cutoff; CPI observation months >= cutoff month",
        "compared": "z of H1, S1, S4 and level value, every variant's decision weight and grid "
        "position path, at every decision on or before the cutoff",
        "positive_control_cutoffs": len(controls),
        "positive_control": "corrupting the GSW row usable at the decision, or the CPI of month "
        "M - 1, changes H1's z at that decision: passed",
    }


# ------------------------------------------------------------------------------------ reporting
def diagnostics(
    per: Mapping[str, pd.DataFrame], zf: RootSeries, dec: Sequence[dt.date]
) -> dict[str, object]:
    """Momentum correlation, EOM-1 overlap, and the link between z and next-month ZF return."""
    mom = zf.ret_bp.rolling(MOM_LOOKBACK, min_periods=MOM_LOOKBACK).sum().reindex(dec)
    h1 = per["H1"]
    sign_mom = np.sign(mom.reindex(h1["decision"]).to_numpy())
    out: dict[str, object] = {}
    for w in WINDOWS:
        m = (h1["window"] == w).to_numpy()
        hw = h1.loc[m]
        wt = hw["weight"].to_numpy()
        long_ = wt > 0
        out[w] = {
            "corr_w_vs_sign_zf_21_session_momentum": corr(wt, sign_mom[m]),
            "months_with_defined_momentum": int(np.isfinite(sign_mom[m]).sum()),
            "share_months_momentum_sign_agrees": float(
                (np.sign(wt) == sign_mom[m])[(wt != 0) & np.isfinite(sign_mom[m])].mean()
            ),
            "share_months_long_while_eom1_active": float(long_.mean()),
            "eom1_note": "EOM-1 is a calendar rule active in the last 3 sessions of every month, "
            "which lie inside every H1 holding month",
            "h1_gross_in_eom1_window_bp": float(hw["gross_eom"].mean()),
            "h1_gross_outside_eom1_window_bp": float((hw["gross"] - hw["gross_eom"]).mean()),
            "corr_z_vs_next_month_zf_return": corr(hw["z"].to_numpy(), hw["ret_sum"].to_numpy()),
            "mean_z": float(hw["z"].mean()),
            "sd_z": float(hw["z"].std(ddof=1)),
            "share_abs_z_above_1": float((hw["z"].abs() > 1).mean()),
        }
    return out


def secondary_tests(per: Mapping[str, pd.DataFrame]) -> dict[str, dict[str, object]]:
    """Development-only tests: one-sided NW p of mean net > 0, Holm across the four."""
    out: dict[str, dict[str, object]] = {}
    for name in ("S1_cf", "S2_zn", "S3_noeom", "S4_nu098"):
        p = per[name]
        s = summarize(p.loc[p["window"] == "development"])
        s["p_one_sided"] = float(1 - stats.norm.cdf(num(s, "nw_t_net")))
        out[name] = s
    adj = holm([num(v, "p_one_sided") for v in out.values()])
    for v, a in zip(out.values(), adj, strict=True):
        v["holm_p"] = a
        v["pass_holm_5pct"] = bool(a < 0.05 and num(v, "mean_net_bp") > 0)
    return out


NOTES: Final = {
    "H1": "clip(z) units of ZF, z = 5-year cycle residual / residual sd; desk net at 3k per order",
    "S1_cf": "z = fitted average 12-month excess return on cycles c1..c10 / expanding sd",
    "S2_zn": "ZN instead of ZF (D = 6.3), same 5-year cycle z",
    "S3_noeom": "hold from the first to the fourth-last session of the month (no EOM-1 overlap)",
    "S4_nu098": "trend inflation with nu = 0.98",
    "B_always_long": "benchmark, not a test: always long ZF one unit, rolls only",
    "B_level_value": "benchmark, not a test: z = (y5 - expanding mean) / expanding sd",
}


def trial_rows(
    per: Mapping[str, pd.DataFrame], variants: Mapping[str, Variant], code: str
) -> list[dict[str, object]]:
    """One record per evaluated candidate, window and metric (``trials.jsonl``)."""
    rows: list[dict[str, object]] = []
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
                        "run_id": RUN_ID,
                        "sample": w,
                        "metric": metric,
                        "value": value,
                        "unit": unit,
                        "n_obs": len(x),
                        "cost_id": COST_ID,
                        "code": code,
                        "status": "ok",
                        "note": NOTES[name],
                    }
                )
    return rows


def month_table(per: Mapping[str, pd.DataFrame]) -> list[dict[str, object]]:
    """Monthly H1 table: dates, z, positions, derived returns only (no prices or yields)."""
    h1 = per["H1"]
    t = pd.DataFrame(
        {
            "decision": h1["decision"].astype("str"),
            "next_decision": h1["next_decision"].astype("str"),
            "window": h1["window"],
            "z": h1["z"].round(3),
            "w": h1["weight"].round(3),
            "roll_in_month": h1["roll"],
            "h1_gross_bp": h1["gross"].round(3),
            "h1_net_bp": h1["net"].round(3),
            "h1_net_stress_bp": h1["net_stress"].round(3),
        }
    )
    for name in ("B_always_long", "B_level_value", "S1_cf", "S2_zn", "S3_noeom", "S4_nu098"):
        t[f"{name}_net_bp"] = per[name]["net"].round(3).to_numpy()
    t["level_value_w"] = per["B_level_value"]["weight"].round(3).to_numpy()
    t["s1_w"] = per["S1_cf"]["weight"].round(3).to_numpy()
    t["s4_w"] = per["S4_nu098"]["weight"].round(3).to_numpy()
    return t.to_dict(orient="records")


def coefficients(sig: pd.DataFrame) -> dict[str, dict[str, object]]:
    """Regression coefficients at a few decisions (a in percent, b per percent of tau)."""
    out = {}
    months = {str(pd.Period(d, freq="M")): d for d in sig.index}
    for m in COEF_DATES:
        r = sig.loc[months[m]]
        out[m] = {
            "decision": str(months[m]),
            "h1_a_pct": round(float(r["a_h1"]), 4),
            "h1_b": round(float(r["b_h1"]), 4),
            "h1_r2": round(float(r["r2_h1"]), 4),
            "history_months": int(r["n_hist"]),
            "s4_b": round(float(r["b_s4"]), 4),
            "s1_gamma_const_c1_c2_c5_c7_c10": [round(x, 4) for x in r["cf_coef"]],
            "s1_return_months": int(r["n_rx"]),
            "z_h1": round(float(r["z_h1"]), 3),
        }
    return out


# ---------------------------------------------------------------------------------------- main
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
    """Month identity, listed exclusions, rolls, marks, curve age and GSW consistency."""
    zf = pipe.series["ZF"]
    dec = pipe.sch["ZF"].month_end
    cal_months = sorted({pd.Period(d, freq="M") for d in inp.calendar})
    h1 = per["H1"]
    listed = [str(dec[-1])]
    if len(cal_months) != len(h1) + len(listed) or len(dec) != len(cal_months):
        msg = "a month was dropped silently"
        raise AssertionError(msg)
    cal_last = {}
    for d in inp.calendar:
        cal_last[pd.Period(d, freq="M")] = d
    differ = [str(d) for d in dec if cal_last[pd.Period(d, freq="M")] != d]
    me = month_end_table(inp.gsw, dec)
    hist = history(me, inp.gsw, inp.cpi)
    age = np.array(
        [(a - b).days for a, b in zip(hist["date"], hist["curve_date"], strict=True)], dtype=float
    )
    study = np.asarray(pd.PeriodIndex(hist["month"], freq="M") >= STUDY_START)
    y5_gap = (hist["y5"] - hist["y5_published"]).abs().to_numpy() * 100
    mins = zf.minute.reindex(dec).to_numpy()
    comp = compounding_gap(zf, per["B_always_long"], marks_of(inp.bars["ZF"]))
    return {
        "month_identity": f"{len(cal_months)} calendar months 2010-06..2022-12 = "
        f"{int((h1['window'] == 'development').sum())} development + "
        f"{int((h1['window'] == 'validation').sum())} validation + {len(listed)} listed",
        "months_listed": {"last_decision_no_next_mark_in_extract": listed},
        "decisions_not_last_calendar_session": differ,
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
        "history_months": len(hist),
        "history_first_month": str(hist["month"].iloc[0]),
        "curve_age_days_study_decisions": {
            "median": float(np.median(age[study])),
            "max": float(age[study].max()),
        },
        "curve_age_days_pre_2010_history": {
            "median": float(np.median(age[~study])),
            "max": float(age[~study].max()),
        },
        "gsw_y5_from_parameters_vs_published_max_abs_bp": float(np.nanmax(y5_gap)),
        "monthly_sum_of_daily_vs_compounded_no_roll_months_bp": comp,
        "ticks_used_32nds_zf": sorted({round(float(t) * 32, 4) for t in zf.tick.dropna()}),
        "ticks_used_32nds_zn": sorted(
            {round(float(t) * 32, 4) for t in pipe.series["ZN"].tick.dropna()}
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


def main() -> None:
    """Run the study and write results.json and trials.jsonl."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    calendar = sorted(cycle1.sessions()["session_date"].tolist())
    prepared = {r: prepare_bars(r) for r in ROOTS}
    inp = Inputs(
        bars={r: b[0] for r, b in prepared.items()},
        fronts={r: b[1] for r, b in prepared.items()},
        gsw=cycle1.gsw(),
        cpi=cycle1.core_cpi(),
        calendar=calendar,
    )
    ids = {int(i) for b in inp.bars.values() for i in b["instrument_id"].unique()}
    ticks = load_ticks(ids)
    table = desk_cost.load(cycle1.study_dir() / "desk_cost.toml")
    cost = {r: table[r].order_cost_bp(SIZE_K) for r in ROOTS}  # never written out
    pipe = run_pipeline(inp, ticks)
    per = {
        name: periods(simulate(pipe.series[v.root], v.path, cost[v.root]), v)
        for name, v in pipe.variants.items()
    }
    rep = per_window(per["H1"])
    sec = secondary_tests(per)
    dev = {n: p.loc[p["window"] == "development", "net"].to_numpy() for n, p in per.items()}
    trial_srs = [float(x.mean() / x.std(ddof=1)) for x in dev.values()]
    results = {
        "study": "CYCLE-1",
        "researcher": "claude",
        "round": 1,
        "run_id": RUN_ID,
        "code_sha256": code,
        "cost_id": COST_ID,
        "stress_cost_id": "tick-v1",
        "units": "per month: yield bp per unit (one unit = USD 3k DV01; x 3,000 = USD); net = "
        "gross - desk-v1 cost at USD 3k DV01 per order",
        "h1": rep,
        "benchmark_always_long": per_window(per["B_always_long"]),
        "benchmark_level_value": per_window(per["B_level_value"]),
        "h1_minus_level_value": difference(per["H1"], per["B_level_value"]),
        "h1_minus_always_long": difference(per["H1"], per["B_always_long"]),
        "diagnostics": diagnostics(per, pipe.series["ZF"], pipe.sch["ZF"].month_end),
        "secondary_development": sec,
        "deflated_sharpe_h1_development": deflated_sharpe(dev["H1"], trial_srs),
        "regression_coefficients": coefficients(pipe.sig),
        "kill_criteria": kill_criteria(rep),
        "n_variants_evaluated": len(per),
        "causality_check": causality_check(inp, ticks, pipe),
        "data_checks": data_checks(pipe, per, inp),
        "months": month_table(per),
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=float) + "\n")
    rows = trial_rows(per, pipe.variants, code)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    keys = ("months", "mean_abs_w", "share_long", "share_short", "mean_gross_bp", "mean_net_bp")
    bench = {b: per_window(per[b]) for b in ("B_always_long", "B_level_value")}
    brief = {
        "h1": {w: {k: rep[w][k] for k in (*keys, "nw_t_net")} for w in WINDOWS},
        "benchmarks": {
            b: {w: (s[w]["mean_net_bp"], s[w]["nw_t_net"]) for w in WINDOWS}
            for b, s in bench.items()
        },
        "minus_level_value": difference(per["H1"], per["B_level_value"]),
        "kill": kill_criteria(rep)["overall"],
        "secondary": {
            k: (num(v, "mean_net_bp"), num(v, "nw_t_net"), num(v, "holm_p")) for k, v in sec.items()
        },
    }
    print(json.dumps(brief, indent=1, default=float))


if __name__ == "__main__":
    main()
