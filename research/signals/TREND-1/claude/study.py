"""TREND-1, Claude's independent study: daily multi-speed trend following in ZN and TN (UXY).

Implements ``research/signals/TREND-1/README.md`` (the pre-registration) on the TREND-1 study
extract (sessions 2010-06-07..2022-12-30), read only through ``ustalpha.studies.trend1``.

Clock and contracts (PROCESS 2b):

- Mark of session t: the close of the 14:59 New York bar of the contract held into t (fallback:
  the last bar 14:00-14:59 of the same session and contract). Fill of session t: the close of the
  15:00 bar (one minute later). Both read only bars that end by 15:01 New York on t.
- Held contract: ``rolls()`` front of the NEXT session, i.e. the position rolls at the 15:00 fill
  of the session before ``front_id`` changes. If the old or new contract lacks a mark or fill on
  that session the roll moves to the latest earlier session where both have them (counted).
- Every return is measured inside one contract: the return into session t uses the contract held
  after the previous valid session's fill at both ends. Returns are yield bp,
  ``(P_t / P_t' - 1) x 1e4 / D`` with the project's fixed duration proxy D.
- A session with no mark (holidays, early closes) is skipped: the next return spans it. A session
  with a mark but no 15:00 fill computes the forecast but does not trade (position carried).

Run (from the worktree root)::

    USTALPHA_DATA_DIR=<extract dir> uv run --locked python research/signals/TREND-1/claude/study.py

Writes ``results.json``, ``trials.jsonl`` and two figures beside this file. It prints and writes
no prices and no desk-cost parameter; tables carry dates, forecasts, positions and derived returns.
"""

import hashlib
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Final

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats as sps

from ustalpha.eval import desk_cost
from ustalpha.studies import trend1
from ustalpha.units import TREASURY_FUTURES

type Arr = npt.NDArray[np.float64]

HERE: Final = Path(__file__).resolve().parent
NY: Final = "America/New_York"
MARK_MIN: Final = 14 * 60 + 59  # NY minute of the bar whose close is the mark
MARK_FALLBACK_FROM: Final = 14 * 60  # fallback: last bar 14:00-14:59
FILL_MIN: Final = 15 * 60  # NY minute of the bar whose close is the fill
RATES: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
DURATION: Final = {"ZT": 1.9, "ZF": 4.4, "ZN": 6.3, "TN": 8.0, "ZB": 15.0, "UB": 22.0}
ROOT_START: Final = {"TN": date(2016, 1, 11)}  # older TN rows are a different contract
DEV: Final = (date(2010, 6, 7), date(2018, 12, 31))
VAL: Final = (date(2019, 1, 1), date(2022, 12, 31))
TN_SCALE: Final = (date(2016, 1, 11), date(2018, 12, 31))
SPEEDS: Final = ((8, 32), (16, 64), (32, 128), (64, 256))
VOL_SPAN: Final = 36
FLOOR_WIN: Final = 252
FLOOR_FRAC: Final = 0.5
CAP_F: Final = 2.0
DIV_MULT: Final = 1.2
POS_CAP: Final = 3.0
BUFFER: Final = 0.5
WARMUP: Final = 256
CONFIRM: Final = 5
DONCHIAN: Final = ((20, 10), (55, 20))
NW_LAG: Final = 10
NW_LAG_ALT: Final = 20
DAYS: Final = 252
DECISION_K: Final = 3.0  # USD k DV01 per order and per unit
USD_PER_UNIT_BP: Final = 1000.0 * DECISION_K
FEE_RT_USD: Final = 2.50  # stress: per contract per round trip, on top of one tick
GRIDS: Final = (32, 64, 128, 256)  # candidate tick denominators (points)
IMPULSE: Final = 60
REGIMES: Final = {
    "2010-15": (date(2010, 6, 7), date(2015, 12, 31)),
    "2016-18": (date(2016, 1, 1), date(2018, 12, 31)),
    "2019-21": (date(2019, 1, 1), date(2021, 12, 31)),
    "2022": (date(2022, 1, 1), date(2022, 12, 31)),
}
WINDOWS: Final = {"development": DEV, "validation": VAL}
CAUSAL_CUTS: Final = (
    date(2012, 3, 14),
    date(2014, 10, 15),
    date(2016, 11, 9),
    date(2018, 12, 28),
    date(2020, 3, 9),
    date(2022, 6, 14),
)
SEED: Final = 20261207


# ---------------------------------------------------------------- data: marks, fills, rolls


def session_prices(bars: pd.DataFrame) -> pd.DataFrame:
    """Mark and fill of every contract and session (native points; internal only).

    Args:
        bars: 1-minute bars of one root (UTC bar starts), every listed contract.

    Returns:
        Index (session_date, instrument_id); columns ``mark`` (close of the 14:59 bar, else the
        last 14:00-14:59 bar), ``mark_fallback`` (bool), ``fill`` (close of the 15:00 bar or NaN),
        ``symbol``. Uses only bars that start by 15:00 New York on the session.
    """
    ny = bars["ts"].dt.tz_convert(NY)
    mod = ny.dt.hour * 60 + ny.dt.minute
    keep = (mod >= MARK_FALLBACK_FROM) & (mod <= FILL_MIN)
    sub = bars.loc[keep, ["ts", "session_date", "instrument_id", "symbol", "close"]].assign(
        mod=mod[keep], nyd=ny[keep].dt.date
    )
    if not (sub["nyd"] == sub["session_date"]).all():
        msg = "a 14:00-15:00 bar falls outside its session date"
        raise ValueError(msg)
    if sub.duplicated(["session_date", "instrument_id", "mod"]).any():
        msg = "duplicate bars for one contract and minute"
        raise ValueError(msg)
    pre = sub.loc[sub["mod"] < FILL_MIN].sort_values("ts")
    marks = pre.groupby(["session_date", "instrument_id"]).agg(
        mark=("close", "last"), mark_min=("mod", "last"), symbol=("symbol", "last")
    )
    marks = marks.assign(mark_fallback=marks["mark_min"] != MARK_MIN).drop(columns="mark_min")
    fills = sub.loc[sub["mod"] == FILL_MIN].set_index(["session_date", "instrument_id"])
    out = marks.join(fills["close"].rename("fill"), how="outer")
    sym = fills["symbol"].reindex(out.index)
    res: pd.DataFrame = out.assign(symbol=out["symbol"].fillna(sym))
    return res


def contract_ticks(bars: pd.DataFrame, front: pd.Series) -> dict[tuple[int, str], float]:
    """Outright tick (points) of each contract, measured on its front sessions.

    The tick is the coarsest grid 1/32..1/256 that holds at least 99% of the contract's 1-minute
    closes on the sessions it is the front (deferred months print spread-implied prices on finer
    grids, so only front sessions are read). Keyed by (instrument_id, symbol); the session date
    enters through the front sessions.
    """
    f = front.rename("front_id")
    b = bars[["session_date", "instrument_id", "symbol", "close"]].merge(
        f, left_on="session_date", right_index=True
    )
    b = b.loc[b["instrument_id"] == b["front_id"]]
    out: dict[tuple[int, str], float] = {}
    for key, g in b.groupby(["instrument_id", "symbol"]):
        k0, k1 = key  # (instrument_id, symbol)
        iid, sym = int(str(k0)), str(k1)
        x = g["close"].to_numpy()
        tick = math.nan
        for den in GRIDS:
            on = np.abs(x * den - np.round(x * den)) < 1e-6
            if on.mean() >= 0.99:
                tick = 1.0 / den
                break
        out[iid, sym] = tick
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Clock:
    """One root's valid sessions with the held contract and within-contract returns.

    ``frame`` columns: ``session_date``; ``hold`` (contract held after the 15:00 fill),
    ``prev`` (contract held into the session); ``roll`` (bool); ``has_fill``; ``r_mark_bp``
    (mark-to-mark return into the session, yield bp, in ``prev``); ``r_fill_bp`` (fill-to-fill
    return from the previous fill session, NaN on non-fill sessions); ``px_hold``, ``px_prev``
    (fill prices, internal, used only for the stress tick conversion); ``tick_hold``,
    ``tick_prev`` (points).
    """

    root: str
    frame: pd.DataFrame
    counts: dict[str, Any] = field(default_factory=dict)


def front_schedule(root: str, rolls_all: pd.DataFrame, bar_sessions: set[date]) -> pd.Series:
    """Front contract per session (``rolls()``), with the root's start and extra bar sessions.

    Bar sessions before the first ``rolls()`` row take the first row's front (2010-06-07, a
    session the roll table starts after). Any other bar session missing from ``rolls()`` raises.
    """
    r = rolls_all.loc[rolls_all["root"] == root, ["session_date", "front_id"]].copy()
    r["session_date"] = pd.to_datetime(r["session_date"]).dt.date
    start = ROOT_START.get(root)
    if start is not None:
        r = r.loc[r["session_date"] >= start]
        bar_sessions = {s for s in bar_sessions if s >= start}
    front = r.set_index("session_date")["front_id"].astype("int64").sort_index()
    extra = sorted(bar_sessions - set(front.index))
    first = front.index[0]
    early = [s for s in extra if s < first]
    late = [s for s in extra if s >= first]
    if late:
        msg = f"{root}: bar sessions missing from rolls(): {late[:5]}"
        raise ValueError(msg)
    if early:
        front = pd.concat([pd.Series(front.iloc[0], index=early), front]).sort_index()
    return front


def adjust_rolls(
    root: str, sessions: list[date], hold: npt.NDArray[np.int64], ok_both: set[tuple[date, int]]
) -> int:
    """Move each roll to the latest session (<= planned) where both contracts mark and fill.

    Mutates ``hold`` in place (a local array of ``build_clock``); returns the number moved.
    """
    moved = 0
    last_change = 0
    for i in range(1, len(sessions)):
        if hold[i] == hold[i - 1]:
            continue
        a, b = hold[i - 1], hold[i]
        j = i
        while j > last_change and not ((sessions[j], a) in ok_both and (sessions[j], b) in ok_both):
            j -= 1
        if j <= last_change:
            msg = f"{root}: no session to roll {a}->{b} before {sessions[i]}"
            raise ValueError(msg)
        if j != i:
            moved += 1
            hold[j:i] = b
        last_change = j
    return moved


def build_clock(
    root: str, prices: pd.DataFrame, front: pd.Series, ticks: Mapping[tuple[int, str], float]
) -> Clock:
    """Valid sessions, held contracts, roll sessions and within-contract returns of one root."""
    sessions = list(front.index)
    f = front.to_numpy()
    hold = np.append(f[1:], f[-1])  # roll at the fill of the session before front changes
    have = prices.index
    mk = prices["mark"].notna()
    fl = prices["fill"].notna()
    ok_mark = set(have[mk])
    ok_both = set(have[mk & fl])

    moved = adjust_rolls(root, sessions, hold, ok_both)
    prev_hold = np.concatenate([[hold[0]], hold[:-1]])
    rows = []
    for s, h, p in zip(sessions, hold, prev_hold, strict=True):
        roll = bool(h != p)
        valid = (s, h) in ok_mark and (not roll or (s, p) in ok_mark)
        rows.append(
            {"session_date": s, "hold": int(h), "prev": int(p), "roll": roll, "valid": valid}
        )
    sched = pd.DataFrame(rows)
    n_all = len(sched)
    skipped = sched.loc[~sched["valid"], "session_date"]
    sched = sched.loc[sched["valid"]].reset_index(drop=True)
    # the held-into contract of a valid session is the previous valid session's hold
    sched["prev"] = sched["hold"].shift(1).fillna(sched["hold"].iloc[0]).astype("int64")
    sched["roll"] = sched["hold"] != sched["prev"]

    def look(col: str, cid: pd.Series) -> npt.NDArray[np.float64]:
        idx = pd.MultiIndex.from_arrays([sched["session_date"], cid])
        return prices[col].reindex(idx).to_numpy(dtype=float)

    mark_prev = look("mark", sched["prev"])
    mark_hold = look("mark", sched["hold"])
    fill_prev = look("fill", sched["prev"])
    fill_hold = look("fill", sched["hold"])
    if np.isnan(mark_prev).any() or np.isnan(mark_hold).any():
        msg = f"{root}: a valid session lacks a mark"
        raise ValueError(msg)
    d = DURATION[root]
    r_mark = (mark_prev[1:] / mark_hold[:-1] - 1.0) * 1e4 / d
    has_fill = ~np.isnan(fill_hold) & ~np.isnan(fill_prev)
    if not has_fill[sched["roll"].to_numpy()].all():
        msg = f"{root}: a roll session lacks a fill"
        raise ValueError(msg)
    r_fill = np.full(len(sched), np.nan)
    last = -1
    for i in map(int, np.flatnonzero(has_fill)):
        if last >= 0:
            r_fill[i] = (fill_prev[i] / fill_hold[last] - 1.0) * 1e4 / d
        last = i
    sym = prices["symbol"]

    def tick_of(cid: pd.Series) -> npt.NDArray[np.float64]:
        idx = pd.MultiIndex.from_arrays([sched["session_date"], cid])
        s = sym.reindex(idx).to_numpy()
        return np.array(
            [ticks.get((int(c), str(x)), math.nan) for c, x in zip(cid, s, strict=True)]
        )

    frame = sched.drop(columns="valid").assign(
        has_fill=has_fill,
        r_mark_bp=np.concatenate([[np.nan], r_mark]),
        r_fill_bp=r_fill,
        px_hold=fill_hold,
        px_prev=fill_prev,
        tick_hold=tick_of(sched["hold"]),
        tick_prev=tick_of(sched["prev"]),
    )
    fb = prices["mark_fallback"].reindex(
        pd.MultiIndex.from_arrays([sched["session_date"], sched["hold"]])
    )
    counts = {
        "sessions_in_schedule": n_all,
        "valid_sessions": len(frame),
        "skipped_no_mark": len(skipped),
        "skipped_by_year": {
            str(k): int(v)
            for k, v in skipped.map(lambda x: x.year).value_counts().sort_index().items()
        },
        "mark_fallback_used": int(fb.eq(True).sum()),
        "valid_without_fill": int((~frame["has_fill"]).sum()),
        "rolls": int(frame["roll"].sum()),
        "rolls_moved_earlier": moved,
        "first_session": str(frame["session_date"].iloc[0]),
        "last_session": str(frame["session_date"].iloc[-1]),
    }
    return Clock(root=root, frame=frame, counts=counts)


# ---------------------------------------------------------------- signal


@dataclass(frozen=True, slots=True, kw_only=True)
class Signal:
    """Forecast inputs on a root's valid sessions (index = position in the clock)."""

    sigma: pd.Series  # floored EWMA sd of daily yield-bp returns, uses returns <= t
    raw: dict[str, pd.Series]  # (EMA_f - EMA_s)(X) / sigma, unscaled


def signal_inputs(r_mark_bp: pd.Series) -> Signal:
    """Volatility and unscaled speed forecasts from mark returns (value at t uses r <= t)."""
    r = r_mark_bp.fillna(0.0)
    x = r.cumsum()
    sd = r.ewm(span=VOL_SPAN, adjust=False, min_periods=VOL_SPAN).std()
    floor = FLOOR_FRAC * sd.rolling(FLOOR_WIN, min_periods=1).median()
    sigma = sd.where(sd >= floor, floor)
    raw = {
        f"ewmac{f}_{s}": (x.ewm(span=f, adjust=False).mean() - x.ewm(span=s, adjust=False).mean())
        / sigma
        for f, s in SPEEDS
    }
    return Signal(sigma=sigma, raw=raw)


@dataclass(frozen=True, slots=True, kw_only=True)
class Scalars:
    """Development-only scalars (frozen): k per speed and the reference volatility."""

    k: dict[str, float]
    sigma_ref: float


def fit_scalars(sig: Signal, dates: pd.Series) -> Scalars:
    """k_fs = 1 / mean|F_fs| and sigma_ref = median sigma on live development sessions."""
    live = (np.arange(len(dates)) >= WARMUP) & dates.between(*DEV).to_numpy()
    k = {n: float(1.0 / s[live].abs().mean()) for n, s in sig.raw.items()}
    return Scalars(k=k, sigma_ref=float(sig.sigma[live].median()))


def scaled_speeds(sig: Signal, sc: Scalars) -> dict[str, pd.Series]:
    """Each speed scaled by its development k and capped at +-2."""
    return {n: (sc.k[n] * s).clip(-CAP_F, CAP_F) for n, s in sig.raw.items()}


def h1_forecast(sig: Signal, sc: Scalars) -> pd.Series:
    """``F = 1.2 x mean of the four scaled speeds``, capped at +-2."""
    sp = scaled_speeds(sig, sc)
    return (DIV_MULT * pd.concat(sp, axis=1).mean(axis=1)).clip(-CAP_F, CAP_F)


def vol_target(forecast: pd.Series, sig: Signal, sigma_ref: float) -> pd.Series:
    """Target units ``F x sigma_ref / sigma``, capped at +-3 (NaN where sigma is undefined)."""
    return (forecast * sigma_ref / sig.sigma).clip(-POS_CAP, POS_CAP)


def buffered(target: pd.Series, tradable: npt.NDArray[np.bool_], buffer: float) -> Arr:
    """Positions after the fill: trade to the target only when it moves more than ``buffer``.

    ``target`` NaN means no trade that session; the first ``WARMUP`` sessions are flat; sessions
    without a fill carry the previous position.
    """
    t = target.to_numpy(dtype=float)
    w = np.zeros(len(t))
    cur = 0.0
    for i in range(len(t)):
        if i >= WARMUP and tradable[i] and np.isfinite(t[i]) and abs(t[i] - cur) > buffer:
            cur = float(t[i])
        w[i] = cur if i >= WARMUP else 0.0
        cur = w[i]
    return w


def donchian_target(x: pd.Series, entry: int, exit_: int) -> pd.Series:
    """One-unit breakout state on the cumulative return index X (marks <= t).

    Long when X_t exceeds the max of the previous ``entry`` marks, short below their min; a long
    exits when X_t falls below the min of the previous ``exit_`` marks (short: above the max).
    """
    hi_e = x.shift(1).rolling(entry).max()
    lo_e = x.shift(1).rolling(entry).min()
    hi_x = x.shift(1).rolling(exit_).max()
    lo_x = x.shift(1).rolling(exit_).min()
    xv, he, le, hx, lx = (s.to_numpy(dtype=float) for s in (x, hi_e, lo_e, hi_x, lo_x))
    state = np.zeros(len(xv))
    cur = 0.0
    for i in range(len(xv)):
        if np.isfinite(he[i]):
            if (cur > 0 and xv[i] < lx[i]) or (cur < 0 and xv[i] > hx[i]):
                cur = 0.0
            if xv[i] > he[i]:
                cur = 1.0
            elif xv[i] < le[i]:
                cur = -1.0
        state[i] = cur
    return pd.Series(state, index=x.index)


def confirm_target(f: pd.Series, target: pd.Series, n: int) -> pd.Series:
    """Target only where F has kept one sign for ``n`` sessions (t-n+1..t); else no trade."""
    sg = np.sign(f.fillna(0.0))
    same = sg.rolling(n).apply(lambda v: float(np.all(v == v[-1]) and v[-1] != 0), raw=True)
    return target.where(same == 1.0)


# ---------------------------------------------------------------- P&L


def pnl(clock: Clock, w: Arr, order_bp: float, lag: int = 0) -> pd.DataFrame:
    """Daily P&L on fill sessions, per unit of USD 3k DV01 (yield bp).

    ``w`` are positions after each valid session's fill; ``lag = 1`` executes every position one
    fill session later. Gross on fill session u_k is ``w(u_{k-1}) x r_fill``. Cost: desk cost per
    unit traded; a roll closes |w_prev| in the old contract and opens |w_new| in the new one
    (2|w| when the position does not change). Stress: one tick + USD 2.50 per contract per round
    trip, converted to yield bp per unit with the leg's own tick and price.
    """
    fr = clock.frame
    fill = fr["has_fill"].to_numpy()
    sub = fr.loc[fill].reset_index(drop=True)
    wf = w[fill]
    if lag:
        wf = np.concatenate([np.zeros(lag), wf[:-lag]])
    w_prev = np.concatenate([[0.0], wf[:-1]])
    roll = sub["roll"].to_numpy()
    traded = np.where(roll, 0.0, np.abs(wf - w_prev))
    roll_units = np.where(roll, np.abs(w_prev) + np.abs(wf), 0.0)
    gross = w_prev * sub["r_fill_bp"].fillna(0.0).to_numpy()
    cost = (traded + roll_units) * order_bp
    spec = TREASURY_FUTURES[clock.root]
    d = DURATION[clock.root]

    def stress_bp(tick: Arr, px: Arr) -> Arr:
        pts = (tick + FEE_RT_USD / spec.point_usd) / 2.0  # one order = half a round trip
        out: Arr = pts / px * 1e4 / d
        return out

    s_hold = stress_bp(sub["tick_hold"].to_numpy(), sub["px_hold"].to_numpy())
    s_prev = stress_bp(sub["tick_prev"].to_numpy(), sub["px_prev"].to_numpy())
    stress = np.where(roll, np.abs(w_prev) * s_prev + np.abs(wf) * s_hold, traded * s_hold)
    return pd.DataFrame(
        {
            "session_date": sub["session_date"],
            "w_prev": w_prev,
            "w": wf,
            "r_bp": sub["r_fill_bp"].fillna(0.0).to_numpy(),
            "gross_bp": gross,
            "cost_bp": cost,
            "stress_cost_bp": stress,
            "net_bp": gross - cost,
            "net_literal_roll_bp": gross
            - (np.abs(wf - w_prev) + np.where(roll, 2.0 * np.abs(w_prev), 0.0)) * order_bp,
            "stress_net_bp": gross - stress,
            "traded_units": traded,
            "roll_units": roll_units,
        }
    )


# ---------------------------------------------------------------- statistics


def nw_t(x: Arr, lag: int) -> float:
    """Newey-West (Bartlett) t of the mean with a fixed lag; NaN under 30 observations."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 30:
        return math.nan
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def sharpe(x: Arr) -> float:
    """Annualised Sharpe of a daily series (sqrt 252)."""
    sd = float(np.std(x, ddof=1)) if len(x) > 1 else math.nan
    return float(np.mean(x) / sd * math.sqrt(DAYS)) if sd > 0 else math.nan


def alpha_vs(y: Arr, x: Arr, lag: int) -> dict[str, float]:
    """OLS ``y = a + b x`` with Newey-West (Bartlett) standard errors; a in bp a day."""
    n = len(y)
    xm = np.column_stack([np.ones(n), x])
    xtx_inv = np.linalg.inv(xm.T @ xm)
    beta = xtx_inv @ xm.T @ y
    u = y - xm @ beta
    g = xm * u[:, None]
    s = g.T @ g
    for k in range(1, lag + 1):
        gk = g[k:].T @ g[:-k]
        s += (1 - k / (lag + 1)) * (gk + gk.T)
    cov = xtx_inv @ s @ xtx_inv
    se = np.sqrt(np.diag(cov))
    return {
        "alpha_bp_per_day": float(beta[0]),
        "alpha_nw_t": float(beta[0] / se[0]),
        "beta": float(beta[1]),
        "beta_nw_t": float(beta[1] / se[1]),
        "n": n,
    }


def max_drawdown(x: Arr) -> float:
    """Largest peak-to-trough fall of the cumulative sum (bp per unit, positive)."""
    c = np.concatenate([[0.0], np.cumsum(x)])
    return float(np.max(np.maximum.accumulate(c) - c))


def basic(x: Arr) -> dict[str, float]:
    """Mean, NW t (lag 10 and 20), Sharpe of a daily bp series."""
    return {
        "n": len(x),
        "mean_bp": float(np.mean(x)) if len(x) else math.nan,
        "sum_bp": float(np.sum(x)),
        "nw_t": nw_t(x, NW_LAG),
        "nw_t_lag20": nw_t(x, NW_LAG_ALT),
        "sharpe": sharpe(x) if len(x) > 1 else math.nan,
    }


def window_stats(p: pd.DataFrame) -> dict[str, Any]:
    """Registered statistics of one window of daily P&L rows (live sessions only)."""
    net = p["net_bp"].to_numpy()
    gross = p["gross_bp"].to_numpy()
    years = len(p) / DAYS
    wp = p["w_prev"].to_numpy()
    blocks = [net[i : i + 20].sum() for i in range(0, len(net) - 19, 20)]
    roll20 = pd.Series(net).rolling(20).sum()
    tot_cost = float(p["cost_bp"].sum())
    tot_gross = float(gross.sum())
    out: dict[str, Any] = {
        "sessions": len(p),
        "first": str(p["session_date"].iloc[0]),
        "last": str(p["session_date"].iloc[-1]),
        "share_long": float((wp > 0).mean()),
        "share_short": float((wp < 0).mean()),
        "share_flat": float((wp == 0).mean()),
        "mean_abs_units": float(np.abs(wp).mean()),
        "turnover_units_per_year": float(p["traded_units"].sum() / years),
        "roll_units_per_year": float(p["roll_units"].sum() / years),
        "net": basic(net),
        "gross": basic(gross),
        "net_literal_roll_cost": basic(p["net_literal_roll_bp"].to_numpy()),
        "stress_net": basic(p["stress_net_bp"].to_numpy()),
        "net_usd_per_day": float(net.mean() * USD_PER_UNIT_BP),
        "gross_usd_per_day": float(gross.mean() * USD_PER_UNIT_BP),
        "stress_net_usd_per_day": float(p["stress_net_bp"].mean() * USD_PER_UNIT_BP),
        "net_usd_per_year": float(net.mean() * USD_PER_UNIT_BP * DAYS),
        "hit_rate_20_session_holds": float(np.mean(np.array(blocks) > 0)) if blocks else math.nan,
        "max_drawdown_bp": max_drawdown(net),
        "worst_20_sessions_bp": float(roll20.min()),
        "cost_share_of_gross": tot_cost / tot_gross if tot_gross > 0 else math.nan,
        "long_sessions_net": basic(net[wp > 0]),
        "short_sessions_net": basic(net[wp < 0]),
    }
    return out


def by_year(p: pd.DataFrame) -> dict[str, dict[str, float]]:
    """Net statistics by calendar year."""
    yr = p["session_date"].map(lambda d: d.year)
    out = {}
    for y, g in p.groupby(yr):
        b = basic(g["net_bp"].to_numpy())
        b["gross_mean_bp"] = float(g["gross_bp"].mean())
        out[str(y)] = b
    return out


def concentration(p: pd.DataFrame) -> dict[str, Any]:
    """Best day, best month, leave-one-year-out and the mean without the best 1% of days."""
    net = p["net_bp"].to_numpy()
    tot = float(net.sum())
    month = p["session_date"].map(lambda d: f"{d.year}-{d.month:02d}")
    mon = p.groupby(month)["net_bp"].sum()
    yr = p["session_date"].map(lambda d: d.year)
    yrs = p.groupby(yr)["net_bp"].sum()
    loyo = {str(y): float(p.loc[yr != y, "net_bp"].mean()) for y in yrs.index}
    k = max(1, round(0.01 * len(net)))
    trimmed = np.sort(net)[:-k]
    return {
        "total_net_bp": tot,
        "best_day_bp": float(net.max()),
        "best_day_share": float(net.max() / tot) if tot > 0 else math.nan,
        "best_month": str(mon.idxmax()),
        "best_month_share": float(mon.max() / tot) if tot > 0 else math.nan,
        "year_sums_bp": {str(y): float(v) for y, v in yrs.items()},
        "largest_year_share": float(yrs.max() / tot) if tot > 0 else math.nan,
        "leave_one_year_out_mean_bp": loyo,
        "without_best_1pct_days": {
            "dropped": k,
            "mean_bp": float(trimmed.mean()),
            "nw_t": nw_t(trimmed, NW_LAG),
        },
    }


def in_window(p: pd.DataFrame, win: tuple[date, date], live_from: date) -> pd.DataFrame:
    """Rows of ``p`` inside ``win`` and after the root's warm-up."""
    d = p["session_date"]
    return p.loc[d.between(*win) & (d > live_from)].reset_index(drop=True)


def holm(pvals: Mapping[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (k, p) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def p_one_sided(t: float) -> float:
    """One-sided p of a positive mean from a NW t (normal)."""
    return float(sps.norm.sf(t)) if np.isfinite(t) else 1.0


# ---------------------------------------------------------------- 2c


def impulse_path(r_mark: pd.Series, f: pd.Series, dates: pd.Series) -> dict[str, Any]:
    """Mean cumulative mark return (signed by the new forecast sign) around sign changes.

    Event t: sign(F_t) != sign(F_{t-1}), both nonzero, after the warm-up, with 60 sessions of
    data on each side. path(k) for k > 0 sums r_{t+1..t+k}; for k < 0 it is minus the sum of
    r_{t+k+1..t}; path(0) = 0. Bands are 1.96 standard errors across events (events overlap:
    the bands are too narrow).
    """
    r = r_mark.fillna(0.0).to_numpy()
    s = np.sign(f.fillna(0.0).to_numpy())
    c = np.concatenate([[0.0], np.cumsum(r)])  # c[i] = sum r[0..i-1]
    out: dict[str, Any] = {}
    ks = np.arange(-IMPULSE, IMPULSE + 1)
    for name, win in WINDOWS.items():
        paths = []
        for t in range(max(WARMUP, IMPULSE) + 1, len(r) - IMPULSE):
            if s[t] == 0 or s[t - 1] == 0 or s[t] == s[t - 1]:
                continue
            if not (win[0] <= dates.iloc[t] <= win[1]):
                continue
            base = c[t + 1]
            paths.append(s[t] * (c[t + 1 + ks] - base))
        a = np.array(paths)
        mean = a.mean(axis=0)
        se = a.std(axis=0, ddof=1) / math.sqrt(len(a))
        out[name] = {
            "events": len(a),
            "k": ks.tolist(),
            "mean_bp": mean.round(4).tolist(),
            "lo_bp": (mean - 1.96 * se).round(4).tolist(),
            "hi_bp": (mean + 1.96 * se).round(4).tolist(),
        }
    return out


def regime_table(p: pd.DataFrame, live_from: date) -> dict[str, dict[str, float]]:
    """Net statistics by the pre-registered regimes."""
    return {n: basic(in_window(p, w, live_from)["net_bp"].to_numpy()) for n, w in REGIMES.items()}


# ---------------------------------------------------------------- per-root pipeline


@dataclass(frozen=True, slots=True, kw_only=True)
class Root:
    """Everything one root needs: its clock, signal inputs and costs."""

    clock: Clock
    sig: Signal
    order_bp: float
    dates: pd.Series

    @property
    def live_from(self) -> date:
        """First session with a live position; P&L counts from the next fill session."""
        d: date = self.dates.iloc[WARMUP]
        return d


def load_root(root: str, rolls_all: pd.DataFrame, table: Mapping[str, Any]) -> Root:
    """Read one root's bars, build its clock and signal inputs."""
    bars = trend1.bars_1m(root)
    start = ROOT_START.get(root)
    if start is not None:
        bars = bars.loc[bars["session_date"] >= start]
    front = front_schedule(root, rolls_all, set(bars["session_date"]))
    prices = session_prices(bars)
    ticks = contract_ticks(bars, front)
    clock = build_clock(root, prices, front, ticks)
    return root_from_clock(clock, table)


def root_from_clock(clock: Clock, table: Mapping[str, Any]) -> Root:
    """Signal inputs and cost of a built clock."""
    fr = clock.frame
    return Root(
        clock=clock,
        sig=signal_inputs(fr["r_mark_bp"]),
        order_bp=float(table[clock.root].order_cost_bp(DECISION_K)),
        dates=fr["session_date"],
    )


def tradable(rt: Root) -> npt.NDArray[np.bool_]:
    """Sessions on which a trade can fill."""
    return rt.clock.frame["has_fill"].to_numpy()


def h1_positions(rt: Root, sc: Scalars, sigma_ref: float) -> tuple[pd.Series, Arr]:
    """H1 forecast and buffered positions of a root."""
    f = h1_forecast(rt.sig, sc)
    return f, buffered(vol_target(f, rt.sig, sigma_ref), tradable(rt), BUFFER)


def sigma_ratio(a: Root, b: Root, win: tuple[date, date]) -> float:
    """Median sigma of ``a`` over its live sessions in ``win`` / that of ``b`` on common dates."""

    def med(rt: Root) -> pd.Series:
        live = np.arange(len(rt.dates)) >= WARMUP
        s = pd.Series(rt.sig.sigma.to_numpy(), index=rt.dates.to_numpy())
        return s[live & rt.dates.between(*win).to_numpy()]

    sa, sb = med(a), med(b)
    common = sa.index.intersection(sb.index)
    return float(sa[common].median() / sb[common].median())


# ---------------------------------------------------------------- causality self-check


def causality_check(
    root: str, rolls_all: pd.DataFrame, table: Mapping[str, Any], sc: Scalars, sigma_ref: float
) -> dict[str, Any]:
    """Corrupt every price after each cut session's 15:00 fill; F and w up to it must not move."""
    bars = trend1.bars_1m(root)
    start = ROOT_START.get(root)
    if start is not None:
        bars = bars.loc[bars["session_date"] >= start]
    front = front_schedule(root, rolls_all, set(bars["session_date"]))
    ticks = contract_ticks(bars, front)
    base = root_from_clock(build_clock(root, session_prices(bars), front, ticks), table)
    f0, w0 = h1_positions(base, sc, sigma_ref)
    rng = np.random.default_rng(SEED)
    out = []
    for cut in (c for c in CAUSAL_CUTS if c > base.live_from):
        t_cut = pd.Timestamp(f"{cut} 15:00", tz=NY).tz_convert("UTC")
        after = bars["ts"] > t_cut
        noise = rng.uniform(0.9, 1.1, size=int(after.sum()))
        bad = bars.copy()
        for c in ("open", "high", "low", "close"):
            bad.loc[after, c] = bad.loc[after, c].to_numpy() * noise
        rt = root_from_clock(build_clock(root, session_prices(bad), front, ticks), table)
        f1, w1 = h1_positions(rt, sc, sigma_ref)
        upto = (base.dates <= cut).to_numpy()
        changed_after = bool(not np.allclose(w0[~upto], w1[~upto]))
        out.append(
            {
                "cut_session": str(cut),
                "sessions_checked": int(upto.sum()),
                "forecast_max_abs_diff": float(
                    np.max(np.abs(np.nan_to_num(f0[upto]) - np.nan_to_num(f1[upto])))
                ),
                "forecast_nan_pattern_equal": bool((f0[upto].isna() == f1[upto].isna()).all()),
                "position_max_abs_diff": float(np.max(np.abs(w0[upto] - w1[upto]))),
                "later_positions_changed": changed_after,
            }
        )
    ok = all(
        c["forecast_max_abs_diff"] == 0
        and c["position_max_abs_diff"] == 0
        and c["forecast_nan_pattern_equal"]
        and c["later_positions_changed"]
        for c in out
    )
    if not ok:
        msg = f"{root}: causality self-check failed: {out}"
        raise AssertionError(msg)
    return {"root": root, "passed": ok, "cuts": out}


def roll_timing_check(root: str, rt: Root) -> dict[str, Any]:
    """Share of roll sessions on which the new contract out-traded the old by 15:00 already.

    ``rolls()`` ranks contracts by session volume; rolling at the 15:00 fill of the session
    before the switch is causal only if the switch is knowable then. Reported, not used.
    """
    bars = trend1.bars_1m(root)
    fr = rt.clock.frame
    rolls_ = fr.loc[fr["roll"], ["session_date", "prev", "hold"]]
    ny = bars["ts"].dt.tz_convert(NY)
    before = (ny.dt.hour * 60 + ny.dt.minute) <= FILL_MIN
    v = (
        bars.loc[before & bars["session_date"].isin(set(rolls_["session_date"]))]
        .groupby(["session_date", "instrument_id"])["volume"]
        .sum()
    )
    new_leads = [
        v.get((s, h), 0) > v.get((s, p), 0) for s, p, h in rolls_.itertuples(index=False, name=None)
    ]
    return {
        "root": root,
        "rolls": len(new_leads),
        "new_contract_leads_by_1500": int(sum(new_leads)),
    }


# ---------------------------------------------------------------- figures


def fig_equity(series: Mapping[str, pd.DataFrame], path: Path) -> None:
    """Cumulative net bp per unit by window (development | validation)."""
    colors = {"H1 ZN": "#257de0", "S1 TN": "#f47230", "always long ZN": "#8c8c8c"}
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=False)
    for ax, (wname, _) in zip(axes, WINDOWS.items(), strict=True):
        for name, p in series.items():
            q = p.loc[p["window"] == wname]
            if q.empty:
                continue
            ax.plot(
                pd.to_datetime(q["session_date"]),
                q["net_bp"].cumsum(),
                lw=1.6,
                color=colors[name],
                label=name,
            )
        ax.axhline(0, color="#bbbbbb", lw=0.8)
        ax.xaxis.set_major_locator(mdates.YearLocator())
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
        ax.set_title(f"{wname}: cumulative net, desk cost at USD 3k DV01")
        ax.set_ylabel("bp of yield per unit (x USD 3k = USD)")
        ax.grid(alpha=0.25)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    axes[0].legend(frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def fig_impulse(imp: Mapping[str, Any], path: Path) -> None:
    """Mean signed cumulative ZN return around H1 forecast sign changes, by window."""
    colors = {"development": "#257de0", "validation": "#f47230"}
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    for name, d in imp.items():
        k = np.array(d["k"])
        ax.fill_between(k, d["lo_bp"], d["hi_bp"], color=colors[name], alpha=0.15, lw=0)
        ax.plot(k, d["mean_bp"], color=colors[name], lw=2, label=f"{name} ({d['events']} events)")
    ax.axvline(0, color="#999999", lw=0.8)
    ax.axhline(0, color="#999999", lw=0.8)
    ax.set_title("ZN around H1 forecast sign changes (signed by the new sign)")
    ax.set_xlabel("sessions from the sign change (0 = the 15:00 decision)")
    ax.set_ylabel("mean cumulative return, bp of yield")
    ax.grid(alpha=0.25)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


# ---------------------------------------------------------------- main


def evaluate(p: pd.DataFrame, live_from: date) -> dict[str, Any]:
    """Window statistics, by year and regimes of one daily P&L frame."""
    out: dict[str, Any] = {}
    for wname, win in WINDOWS.items():
        q = in_window(p, win, live_from)
        out[wname] = window_stats(q) if len(q) > 30 else {"sessions": len(q)}
    return out


def trial_rows(
    *, cid: str, res: Mapping[str, Any], code: str, run_id: str, status: str, note: str
) -> list[dict[str, Any]]:
    """trials.jsonl rows of one variant: four metrics per window."""
    rows = []
    for wname in WINDOWS:
        w = res[wname]
        if "net" not in w:
            continue
        for metric, val, unit in (
            ("net_bp_per_day", w["net"]["mean_bp"], "bp/day per USD 3k DV01"),
            ("gross_bp_per_day", w["gross"]["mean_bp"], "bp/day per USD 3k DV01"),
            ("nw_t", w["net"]["nw_t"], "t (NW lag 10, net)"),
            ("sharpe", w["net"]["sharpe"], "annualised (net)"),
        ):
            rows.append(
                {
                    "candidate_id": cid,
                    "run_id": run_id,
                    "sample": wname,
                    "metric": metric,
                    "value": round(float(val), 6),
                    "unit": unit,
                    "n_obs": int(w["sessions"]),
                    "cost_id": "desk-v1",
                    "code": code,
                    "status": status,
                    "note": note,
                }
            )
    return rows


def main() -> None:  # noqa: PLR0915
    """Run the study and write results.json, trials.jsonl and the figures."""
    plt.switch_backend("Agg")
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    run_id = "claude-r1-20261207"
    table = desk_cost.load(trend1.study_dir() / "desk_cost.toml")
    rolls_all = trend1.rolls()
    roots = {r: load_root(r, rolls_all, table) for r in RATES}
    zn = roots["ZN"]
    sc = fit_scalars(zn.sig, zn.dates)
    sigma_ref = {"ZN": sc.sigma_ref}
    ratio = {"TN": sigma_ratio(roots["TN"], zn, TN_SCALE)}
    for r in ("ZT", "ZF", "ZB", "UB"):
        ratio[r] = sigma_ratio(roots[r], zn, DEV)
    for r, x in ratio.items():
        sigma_ref[r] = sc.sigma_ref * x

    variants: dict[str, pd.DataFrame] = {}
    live: dict[str, date] = {}

    def add(cid: str, root: str, w: Arr, lag: int = 0) -> None:
        rt = roots[root]
        variants[cid] = pnl(rt.clock, w, rt.order_bp, lag=lag)
        live[cid] = rt.live_from

    f_zn, w_zn = h1_positions(zn, sc, sc.sigma_ref)
    add("TREND-1/H1/zn", "ZN", w_zn)
    add("TREND-1/2c/zn_exec_next_session", "ZN", w_zn, lag=1)
    al = np.ones(len(zn.dates))
    variants["TREND-1/B/always_long"] = pnl(zn.clock, al, zn.order_bp)
    live["TREND-1/B/always_long"] = zn.live_from
    tn = roots["TN"]
    _, w_tn = h1_positions(tn, sc, sigma_ref["TN"])
    add("TREND-1/S1/tn", "TN", w_tn)
    variants["TREND-1/B/always_long_tn"] = pnl(tn.clock, np.ones(len(tn.dates)), tn.order_bp)
    live["TREND-1/B/always_long_tn"] = tn.live_from
    add("TREND-1/2c/tn_exec_next_session", "TN", w_tn, lag=1)
    for name, s in scaled_speeds(zn.sig, sc).items():
        add(
            f"TREND-1/S2/{name}",
            "ZN",
            buffered(vol_target(s, zn.sig, sc.sigma_ref), tradable(zn), BUFFER),
        )
    x_zn = zn.clock.frame["r_mark_bp"].fillna(0.0).cumsum()
    for e, x in DONCHIAN:
        add(
            f"TREND-1/S3/donchian{e}_{x}",
            "ZN",
            buffered(donchian_target(x_zn, e, x), tradable(zn), BUFFER),
        )
    add(
        "TREND-1/S4/longonly",
        "ZN",
        buffered(vol_target(f_zn.clip(lower=0.0), zn.sig, sc.sigma_ref), tradable(zn), BUFFER),
    )
    add(
        "TREND-1/S6/confirm5",
        "ZN",
        buffered(
            confirm_target(f_zn, vol_target(f_zn, zn.sig, sc.sigma_ref), CONFIRM),
            tradable(zn),
            BUFFER,
        ),
    )
    breadth: dict[str, pd.DataFrame] = {
        "ZN": variants["TREND-1/H1/zn"],
        "TN": variants["TREND-1/S1/tn"],
    }
    for r in ("ZT", "ZF", "ZB", "UB"):
        _, w = h1_positions(roots[r], sc, sigma_ref[r])
        add(f"TREND-1/S5/{r.lower()}", r, w)
        breadth[r] = variants[f"TREND-1/S5/{r.lower()}"]
    # equal-risk average: each root's P&L scaled to ZN's reference risk, averaged over live roots
    cols = [
        "gross_bp",
        "cost_bp",
        "stress_cost_bp",
        "net_bp",
        "net_literal_roll_bp",
        "stress_net_bp",
        "traded_units",
        "roll_units",
        "w_prev",
        "w",
    ]
    scaled = []
    for r, p in breadth.items():
        q = p.loc[p["session_date"] > roots[r].live_from].copy()
        q[cols] = q[cols] * (sc.sigma_ref / sigma_ref[r])
        scaled.append(q.assign(root=r))
    allp = pd.concat(scaled)
    eq = allp.groupby("session_date")[[*cols, "r_bp"]].mean().reset_index()
    variants["TREND-1/S5/equal_risk"] = eq
    live["TREND-1/S5/equal_risk"] = max(roots[r].live_from for r in ("ZT", "ZF", "ZN", "ZB", "UB"))

    results: dict[str, Any] = {k: evaluate(p, live[k]) for k, p in variants.items()}
    h1 = results["TREND-1/H1/zn"]
    zp = variants["TREND-1/H1/zn"]
    bp = variants["TREND-1/B/always_long"]
    for wname, win in WINDOWS.items():
        q = in_window(zp, win, zn.live_from)
        b = in_window(bp, win, zn.live_from)
        if not (q["session_date"].to_numpy() == b["session_date"].to_numpy()).all():
            msg = "H1 and benchmark sessions disagree"
            raise ValueError(msg)
        h1[wname]["alpha_vs_always_long"] = alpha_vs(
            q["net_bp"].to_numpy(), b["gross_bp"].to_numpy(), NW_LAG
        )
        h1[wname]["alpha_vs_always_long_lag20"] = alpha_vs(
            q["net_bp"].to_numpy(), b["gross_bp"].to_numpy(), NW_LAG_ALT
        )
        h1[wname]["by_year"] = by_year(q)
        h1[wname]["correlation_with_always_long"] = float(
            np.corrcoef(q["net_bp"], b["gross_bp"])[0, 1]
        )
    tq = in_window(variants["TREND-1/S1/tn"], VAL, tn.live_from)
    tb = in_window(variants["TREND-1/B/always_long_tn"], VAL, tn.live_from)
    tqd = in_window(variants["TREND-1/S1/tn"], DEV, tn.live_from)
    tbd = in_window(variants["TREND-1/B/always_long_tn"], DEV, tn.live_from)
    results["TREND-1/S1/tn"]["development"]["alpha_vs_always_long_tn"] = alpha_vs(
        tqd["net_bp"].to_numpy(), tbd["gross_bp"].to_numpy(), NW_LAG
    )
    results["TREND-1/S1/tn"]["validation"]["alpha_vs_always_long_tn"] = alpha_vs(
        tq["net_bp"].to_numpy(), tb["gross_bp"].to_numpy(), NW_LAG
    )
    results["TREND-1/S1/tn"]["validation"]["by_year"] = by_year(tq)
    results["TREND-1/S1/tn"]["development"]["by_year"] = by_year(tqd)
    val_no22 = in_window(zp, (VAL[0], date(2021, 12, 31)), zn.live_from)
    h1["validation_without_2022"] = window_stats(val_no22)
    tn_no22 = in_window(variants["TREND-1/S1/tn"], (VAL[0], date(2021, 12, 31)), tn.live_from)
    results["TREND-1/S1/tn"]["validation_without_2022"] = window_stats(tn_no22)
    dv = pd.concat([in_window(zp, DEV, zn.live_from), in_window(zp, VAL, zn.live_from)])
    h1["concentration_dev_val"] = concentration(dv.reset_index(drop=True))
    h1["concentration"] = {
        w: concentration(in_window(zp, win, zn.live_from)) for w, win in WINDOWS.items()
    }
    h1["regimes"] = regime_table(zp, zn.live_from)
    results["TREND-1/S1/tn"]["regimes"] = regime_table(variants["TREND-1/S1/tn"], tn.live_from)
    h1["dev_val_pooled_for_book_gate_only"] = basic(dv["net_bp"].to_numpy())

    # secondary family: Holm across six tests on development (one-sided NW p, lag 10)
    def pv(cid: str) -> float:
        return p_one_sided(results[cid]["development"]["net"]["nw_t"])

    speeds = [f"TREND-1/S2/ewmac{f}_{s}" for f, s in SPEEDS]
    donch = [f"TREND-1/S3/donchian{e}_{x}" for e, x in DONCHIAN]
    family_p = {
        "S1 TN": pv("TREND-1/S1/tn"),
        "S2 speeds (Bonferroni of 4)": min(1.0, 4 * min(pv(c) for c in speeds)),
        "S3 Donchian (Bonferroni of 2)": min(1.0, 2 * min(pv(c) for c in donch)),
        "S4 long-only": pv("TREND-1/S4/longonly"),
        "S5 equal-risk breadth": pv("TREND-1/S5/equal_risk"),
        "S6 confirm5": pv("TREND-1/S6/confirm5"),
    }
    all_sec = [c for c in variants if c.split("/")[1].startswith("S")]
    family = {
        "rule": (
            "one-sided p from the development net NW t (lag 10, normal); a multi-variant test "
            "takes the Bonferroni-adjusted minimum p of its variants (S2: 4, S3: 2); S5 is "
            "the equal-risk average (its roots are reported, not counted); Holm across the six"
        ),
        "p_raw": family_p,
        "p_holm": holm(family_p),
        "sensitivity_holm_all_variants": holm({c: pv(c) for c in all_sec}),
        "development_net": {
            c: {
                "mean_bp": results[c]["development"]["net"]["mean_bp"],
                "nw_t": results[c]["development"]["net"]["nw_t"],
                "sharpe": results[c]["development"]["net"]["sharpe"],
                "gross_mean_bp": results[c]["development"]["gross"]["mean_bp"],
                "gross_nw_t": results[c]["development"]["gross"]["nw_t"],
            }
            for c in all_sec
        },
        "validation_net": {
            c: {
                "mean_bp": results[c]["validation"]["net"]["mean_bp"],
                "nw_t": results[c]["validation"]["net"]["nw_t"],
                "sharpe": results[c]["validation"]["net"]["sharpe"],
            }
            for c in all_sec
            if "net" in results[c]["validation"]
        },
    }

    # kill criteria
    dnet = h1["development"]["net"]
    vnet = h1["validation"]["net"]
    alpha_dev = h1["development"]["alpha_vs_always_long"]["alpha_bp_per_day"]
    k1 = dnet["mean_bp"] > 0 and dnet["nw_t"] >= 1.0
    k2 = alpha_dev > 0
    k3 = vnet["mean_bp"] > 0 and h1["validation_without_2022"]["net"]["mean_bp"] > 0
    share = h1["concentration_dev_val"]["largest_year_share"]
    k4 = bool(np.isfinite(share) and share <= 0.5)
    kills = {
        "1_development": {
            "value": {"mean_net_bp": dnet["mean_bp"], "nw_t": dnet["nw_t"]},
            "rule": "reject if mean daily net <= 0 or NW t < 1.0",
            "verdict": "pass" if k1 else "reject",
        },
        "2_alpha_vs_always_long": {
            "value": alpha_dev,
            "rule": "reject if development alpha <= 0",
            "verdict": "pass" if k2 else "reject",
        },
        "3_validation": {
            "value": {
                "mean_net_bp": vnet["mean_bp"],
                "mean_net_bp_without_2022": h1["validation_without_2022"]["net"]["mean_bp"],
            },
            "rule": "reject if validation net <= 0 or validation net without 2022 <= 0",
            "verdict": "pass" if k3 else "reject",
        },
        "4_concentration": {
            "value": share,
            "rule": "reject if more than half of dev+val net comes from one calendar year "
            "(NaN when the dev+val total is not positive: no share to concentrate)",
            "verdict": "pass" if k4 else "reject",
        },
    }
    verdict = "pass (book sleeve candidate)" if all((k1, k2, k3, k4)) else "reject"

    imp = impulse_path(zn.clock.frame["r_mark_bp"], f_zn, zn.dates)
    causal = [
        causality_check("ZN", rolls_all, table, sc, sc.sigma_ref),
        causality_check("TN", rolls_all, table, sc, sigma_ref["TN"]),
    ]
    roll_check = [roll_timing_check(r, roots[r]) for r in ("ZN", "TN")]

    # figures
    def tag(p: pd.DataFrame, lf: date) -> pd.DataFrame:
        parts = [in_window(p, w, lf).assign(window=n) for n, w in WINDOWS.items()]
        return pd.concat(parts)

    fig_equity(
        {
            "H1 ZN": tag(zp, zn.live_from),
            "S1 TN": tag(variants["TREND-1/S1/tn"], tn.live_from),
            "always long ZN": tag(bp, zn.live_from),
        },
        HERE / "fig_equity.png",
    )
    fig_impulse(imp, HERE / "fig_impulse.png")

    # forecast / position table (no prices)
    fr = zn.clock.frame
    table_out = pd.DataFrame(
        {
            "session_date": fr["session_date"].astype(str),
            "forecast": f_zn.round(4),
            "sigma_bp": zn.sig.sigma.round(4),
            "position_units": np.round(w_zn, 4),
        }
    )
    month_end = table_out.groupby(table_out["session_date"].str[:7]).tail(1)

    n_variants = len([k for k in variants if not k.startswith("TREND-1/B/")]) + 2
    out: dict[str, Any] = {
        "study": "TREND-1 round 1, Claude",
        "run_id": run_id,
        "code_sha256": code,
        "cost_id": "desk-v1 at USD 3k DV01 per order (decision); tick-v1 stress",
        "units": "yield bp per unit of USD 3k DV01 per session; USD = bp x 3000",
        "windows": {k: [str(a), str(b)] for k, (a, b) in WINDOWS.items()},
        "scalars_fitted_on_development": {
            "k_fs": sc.k,
            "sigma_ref_bp": dict(sigma_ref),
            "sigma_ratio_to_zn": ratio,
            "fit_sessions": "ZN valid sessions 2010-06-07..2018-12-31 after the 256-session "
            "warm-up",
            "tn_ratio_window": [str(TN_SCALE[0]), str(TN_SCALE[1])],
        },
        "live_from": {r: str(roots[r].live_from) for r in RATES},
        "data": {r: roots[r].clock.counts for r in RATES},
        "tick_points_used": {
            r: {
                str(k): int(v)
                for k, v in (1.0 / roots[r].clock.frame["tick_hold"]).round().value_counts().items()
            }
            for r in RATES
        },
        "H1_zn": h1,
        "benchmark_always_long_zn": results["TREND-1/B/always_long"],
        "S1_tn": results["TREND-1/S1/tn"],
        "benchmark_always_long_tn": results["TREND-1/B/always_long_tn"],
        "secondary": {
            k: v
            for k, v in results.items()
            if k.split("/")[1].startswith("S") and k != "TREND-1/S1/tn"
        },
        "secondary_family": family,
        "kill_criteria": kills,
        "verdict": verdict,
        "two_c": {
            "impulse_path_zn": imp,
            "gross_register": {
                c: {
                    w: {
                        "gross_mean_bp": results[c][w]["gross"]["mean_bp"],
                        "gross_nw_t": results[c][w]["gross"]["nw_t"],
                        "gross_over_cost": (
                            results[c][w]["gross"]["sum_bp"]
                            / (results[c][w]["gross"]["sum_bp"] - results[c][w]["net"]["sum_bp"])
                            if results[c][w]["gross"]["sum_bp"] != results[c][w]["net"]["sum_bp"]
                            else math.nan
                        ),
                    }
                    for w in WINDOWS
                    if "gross" in results[c][w]
                }
                for c in results
            },
            "exposure": "outright ZN and TN: the P&L is the level; no pair or curve exposure "
            "to strip",
            "concentration": h1["concentration"],
            "regimes": h1["regimes"],
            "execution_one_session_later": {
                "zn": results["TREND-1/2c/zn_exec_next_session"],
                "tn": results["TREND-1/2c/tn_exec_next_session"],
            },
            "normalisers": "EWMA volatility (span 36) with a trailing 252-session median floor; "
            "scalars frozen on development; no expanding z-score",
        },
        "causality_self_check": causal,
        "roll_timing_check": roll_check,
        "zn_month_end_forecasts_positions": month_end.to_dict(orient="records"),
        "n_variants_evaluated": n_variants,
    }
    (HERE / "results.json").write_text(json.dumps(out, indent=1, default=float) + "\n")

    rows: list[dict[str, Any]] = []
    for cid, res in results.items():
        if cid.startswith("TREND-1/2c/") or cid == "TREND-1/B/always_long_tn":
            continue
        status = {"TREND-1/H1/zn": verdict}.get(cid, "reported")
        note = "H1 decision" if cid.endswith("H1/zn") else "secondary or benchmark (desk-v1, 3k)"
        rows.extend(
            trial_rows(cid=cid, res=res, code=code, run_id=run_id, status=status, note=note)
        )
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))

    def show(n: str, d: Mapping[str, Any]) -> None:
        cells = [
            f"{w[:3]} net {d[w]['net']['mean_bp']:+.4f} t {d[w]['net']['nw_t']:+.2f} "
            f"SR {d[w]['net']['sharpe']:+.2f}"
            for w in WINDOWS
            if "net" in d[w]
        ]
        print(f"{n:34s} " + " | ".join(cells))

    for cid, res in results.items():
        show(cid, res)
    print("verdict", verdict, {k: v["verdict"] for k, v in kills.items()})


if __name__ == "__main__":
    main()
